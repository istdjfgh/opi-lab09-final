#!/usr/bin/env bash
# Викладка нового релізу «Кубика» на VPS (Ubuntu 24.04, запуск від root):
#   git archive --format=tar.gz -o kubyk.tar.gz HEAD
#   scp kubyk.tar.gz root@СЕРВЕР:/tmp/
#   ssh root@СЕРВЕР 'bash -s /tmp/kubyk.tar.gz' < deploy/vps/release.sh
#
# Кожен реліз — окрема тека /opt/kubyk/releases/<час>, посилання /opt/kubyk/current
# вказує на робочий. Якщо новий реліз не відповідає на /health, скрипт сам повертає попередній
# і завершується з кодом 1. Ручний відкат: ln -sfn <попередній реліз> /opt/kubyk/current && systemctl restart kubyk
set -euo pipefail

ARCHIVE=${1:?вкажіть шлях до архіву з кодом}
BASE=/opt/kubyk
RELEASE=$BASE/releases/$(date +%Y%m%d-%H%M%S)
ENV_FILE=/etc/kubyk/kubyk.env

# 1. Окремий системний користувач без входу в систему
id kubyk >/dev/null 2>&1 || useradd --system --home-dir /var/lib/kubyk --shell /usr/sbin/nologin kubyk

# 2. Код релізу: власник root, застосунок може лише читати
install -d -m 755 "$BASE" "$BASE/releases"
mkdir -p "$RELEASE"
tar -xzf "$ARCHIVE" -C "$RELEASE"
chown -R root:root "$RELEASE"
chmod -R go-w "$RELEASE"

# 3. Віртуальне оточення і залежності (лише production, без pytest і playwright)
[ -x "$BASE/venv/bin/python" ] || python3 -m venv "$BASE/venv"
"$BASE/venv/bin/pip" install --quiet --disable-pip-version-check -r "$RELEASE/requirements.txt"

# 4. Змінні оточення: створюються один раз, SECRET_KEY генерується на сервері й не потрапляє в Git
install -d -m 750 -o root -g kubyk /etc/kubyk
if [ ! -f "$ENV_FILE" ]; then
    umask 027
    {
        echo "SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
        echo "DATABASE_PATH=/var/lib/kubyk/kubyk.sqlite"
        echo "SEED_DEMO=1"
        echo "PROXY_FIX=1"
        echo "RATE_LIMIT_WRITES=60"
        echo "FLASK_DEBUG=0"
        echo "LOG_LEVEL=INFO"
        echo "GUNICORN_WORKERS=2"
        echo "GUNICORN_THREADS=4"
    } > "$ENV_FILE"
    chgrp kubyk "$ENV_FILE"
fi

# 5. Перемикання на новий реліз, служба systemd і сайт nginx
PREVIOUS=$(readlink -f "$BASE/current" 2>/dev/null || true)
ln -sfn "$RELEASE" "$BASE/current"
install -m 644 "$RELEASE/deploy/vps/kubyk.service" /etc/systemd/system/kubyk.service
install -m 644 "$RELEASE/deploy/vps/nginx-kubyk.conf" /etc/nginx/sites-available/kubyk
ln -sfn /etc/nginx/sites-available/kubyk /etc/nginx/sites-enabled/kubyk
systemctl daemon-reload
systemctl enable kubyk >/dev/null 2>&1
systemctl restart kubyk
nginx -t
systemctl reload nginx

# 6. Перевірка: застосунок відповідає через nginx (до 20 с на старт gunicorn)
healthy() {
    for _ in $(seq 1 20); do
        curl -fsS -A "Mozilla/5.0 (release check)" http://127.0.0.1:8899/health && return 0
        sleep 1
    done
    return 1
}
if healthy; then
    echo
    echo "Реліз $RELEASE працює"
else
    # Новий реліз не піднявся — автоматично повертаємо попередній, щоб сайт не лежав
    echo "Реліз $RELEASE не відповідає на /health" >&2
    if [ -n "$PREVIOUS" ] && [ "$PREVIOUS" != "$RELEASE" ]; then
        ln -sfn "$PREVIOUS" "$BASE/current"
        systemctl restart kubyk
        echo "Повернуто попередній реліз $PREVIOUS" >&2
    fi
    exit 1
fi

# 7. Зберігаємо три останні релізи для відкату
find "$BASE/releases" -mindepth 1 -maxdepth 1 -type d | sort -r | tail -n +4 | xargs -r rm -rf
