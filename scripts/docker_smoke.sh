#!/usr/bin/env bash
# Перевірка контейнерного середовища «з нуля» (запускається в GitHub Actions, можна й локально).
# Сценарій: збірка -> запуск -> healthy -> CRUD через Nginx -> down/up (дані збереглися)
#           -> резервна копія і відновлення -> dev-конфігурація -> прибирання.
set -euo pipefail

BASE="http://localhost:${HTTP_PORT:-80}"
step() { printf '\n========== %s ==========\n' "$*"; }

wait_for() {  # wait_for URL — до 60 с чекає відповідь 200
  for _ in $(seq 1 60); do
    if curl -fsS "$1" > /dev/null 2>&1; then return 0; fi
    sleep 1
  done
  echo "Немає відповіді від $1" >&2
  return 1
}

count_products() {
  curl -fsS "$BASE/api/products" | python3 -c 'import json, sys; print(len(json.load(sys.stdin)))'
}

step "Підготовка .env"
[ -f .env ] || cp .env.example .env
sed -i "s/^SECRET_KEY=.*/SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')/" .env
docker compose down -v --remove-orphans > /dev/null 2>&1 || true

step "docker compose build"
docker compose build
# для порівняння: «наївний» одноетапний образ на повному python:3.13 без оптимізацій
docker build --quiet -t kubyk-web:naive -f - . > /dev/null <<'NAIVE'
FROM python:3.13
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD ["python", "app.py"]
NAIVE
docker images kubyk-web --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}'
docker image history kubyk-web:latest --format 'table {{.CreatedBy}}\t{{.Size}}' | head -15

step "docker compose up -d --wait"
docker compose up -d --wait
docker compose ps

step "Health checks"
curl -fsS "$BASE/health"; echo
curl -fsS "$BASE/nginx-health"
docker inspect --format '{{json .State.Health.Status}}' kubyk_web
docker inspect --format '{{json .State.Health.Log}}' kubyk_web | python3 -c 'import json, sys; print(json.load(sys.stdin)[-1])'

step "Застосунок через Nginx"
curl -fsS -o /dev/null -w 'GET /api-demo -> %{http_code}\n' "$BASE/api-demo"
curl -fsS -o /dev/null -w 'GET /static/css/style.css -> %{http_code}, %{size_download} байт\n' "$BASE/static/css/style.css"
curl -fsS -X POST "$BASE/api/products" -H 'Content-Type: application/json' \
  -d '{"name":"Каркасон","price":1150,"category":"Сімейні","players":"2–5","in_stock":true}'; echo
curl -fsS -X POST "$BASE/api/products" -H 'Content-Type: application/json' \
  -d '{"name":"Пандемія","price":1490,"category":"Кооперативні","players":"2–4","in_stock":true}'; echo
echo "Товарів у базі: $(count_products)"

step "Збереження даних: docker compose down && docker compose up"
docker compose down
docker volume ls --filter name=kubyk
docker compose up -d --wait
AFTER=$(count_products)
echo "Товарів після перезапуску: $AFTER"
[ "$AFTER" -eq 2 ] || { echo "ДАНІ ВТРАЧЕНО" >&2; exit 1; }

step "Права доступу у volume"
docker compose exec web id
docker compose exec web ls -la /app/data

step "Резервна копія і відновлення"
docker compose exec backup python scripts/backup_db.py
docker compose exec backup python scripts/backup_db.py --list
BACKUP=$(docker compose exec -T backup python scripts/backup_db.py --list | head -1 | awk '{print $2}')
ID=$(curl -fsS "$BASE/api/products" | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["id"])')
curl -fsS -o /dev/null -w "DELETE /api/products/$ID -> %{http_code}\n" -X DELETE "$BASE/api/products/$ID"
echo "Товарів після видалення: $(count_products)"
docker compose stop web
docker compose run --rm --no-deps backup python scripts/backup_db.py --restore "$BACKUP"
docker compose start web
docker compose up -d --wait
RESTORED=$(count_products)
echo "Товарів після відновлення з копії: $RESTORED"
[ "$RESTORED" -eq 2 ] || { echo "ВІДНОВЛЕННЯ НЕ СПРАЦЮВАЛО" >&2; exit 1; }

step "Лаб. 09: нові можливості через Nginx"
curl -fsS -D - -o /dev/null "$BASE/api/products" | grep -iE '^(content-security-policy|x-frame-options|x-content-type-options):'
curl -fsS -D - -o /dev/null "$BASE/api/products?page=1&per_page=1" | grep -i '^x-total-count:'
ETAG=$(curl -fsS -D - -o /dev/null "$BASE/api/products" | awk 'tolower($1) == "etag:" {print $2}' | tr -d '\r')
NOT_MODIFIED=$(curl -s -o /dev/null -w '%{http_code}' -H "If-None-Match: $ETAG" "$BASE/api/products")
echo "ETag $ETAG, повторний запит -> $NOT_MODIFIED"
[ "$NOT_MODIFIED" = "304" ] || { echo "ETAG НЕ ПРАЦЮЄ" >&2; exit 1; }
ID=$(curl -fsS "$BASE/api/products" | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["id"])')
curl -fsS -X POST "$BASE/api/products/$ID/reviews" -H 'Content-Type: application/json' \
  -d '{"author":"CI","rating":5,"text":"Перевірка з контейнера"}' | python3 -c 'import json, sys; p = json.load(sys.stdin)["product"]; print("Відгук додано, оцінка", p["rating"])'
curl -fsS "$BASE/api/products/export?format=csv" | head -2

step "Лаб. 09: rate limiting у Nginx (limit_req)"
CODES=$(for i in $(seq 1 25); do
  curl -s -o /dev/null -w '%{http_code}\n' -X POST "$BASE/api/products/999999/reviews" \
    -H 'Content-Type: application/json' -d '{"author":"CI","rating":5}'
done | sort | uniq -c)
echo "$CODES"
echo "$CODES" | grep -q ' 429$' || { echo "RATE LIMIT НЕ СПРАЦЮВАВ" >&2; exit 1; }
curl -s -X POST "$BASE/api/products/999999/reviews" -H 'Content-Type: application/json' -d '{}'; echo
curl -fsS -o /dev/null -w 'GET /api/products під час ліміту -> %{http_code}\n' "$BASE/api/products"

step "Restart policy: процес у контейнері впав -> Docker перезапускає"
docker compose exec web sh -c 'kill 1' || true
sleep 3
docker compose up -d --wait
docker inspect --format 'RestartCount={{.RestartCount}} Status={{.State.Status}}' kubyk_web

step "Логи"
docker compose logs --tail 15 web
docker compose logs --tail 5 backup nginx
docker inspect --format '{{.HostConfig.LogConfig}}' kubyk_web
if docker compose logs web backup | grep -E '\[ERROR\]| ERROR '; then
  echo "У ЛОГАХ Є ПОМИЛКИ" >&2
  exit 1
fi
echo "Помилок у логах немає"

step "Development-конфігурація"
docker compose down
docker compose -f compose.dev.yaml up -d --build
HTTP_PORT=5000 BASE="http://localhost:5000"
wait_for "$BASE/health"
curl -fsS "$BASE/health"; echo
docker compose -f compose.dev.yaml logs --tail 8 web
docker compose -f compose.dev.yaml down -v

step "Прибирання"
docker compose down -v
docker image rm kubyk-web:naive > /dev/null
echo "УСІ ПЕРЕВІРКИ ПРОЙДЕНО"
