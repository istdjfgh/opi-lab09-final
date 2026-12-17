# Розгортання «Кубика»

Робоча версія: **http://185.208.206.28:8899/** — власний VPS (Ubuntu 24.04 LTS), nginx + gunicorn + systemd.
Нижче — як підготувати production-конфігурацію і чотири способи розгортання: VPS (використано), Docker Compose, PythonAnywhere, Render.

## Зміст

1. [Production-чекліст](#1-production-чекліст)
2. [Змінні середовища](#2-змінні-середовища)
3. [VPS: systemd + nginx (використано)](#3-vps-systemd--nginx-використано)
4. [Docker Compose](#4-docker-compose)
5. [PythonAnywhere](#5-pythonanywhere)
6. [Render](#6-render)
7. [Порівняння платформ і вибір](#7-порівняння-платформ-і-вибір)
8. [Перевірка після розгортання](#8-перевірка-після-розгортання)

## 1. Production-чекліст

- [x] `FLASK_DEBUG=0`, застосунок запускає **gunicorn**, а не вбудований сервер Flask.
- [x] `SECRET_KEY` — випадковий рядок, згенерований на сервері; у Git лише шаблон [`.env.example`](../.env.example).
- [x] `.env`, база `*.sqlite`/`data/`, резервні копії — у `.gitignore` і `.dockerignore`.
- [x] За проксі увімкнено `PROXY_FIX=1`: IP клієнта береться з `X-Forwarded-For` (потрібно для rate limiting і логів).
- [x] Застосунок слухає лише `127.0.0.1`, назовні відкритий тільки nginx.
- [x] Логи: застосунок і gunicorn — у stdout (journald / `docker compose logs`), nginx — у `/var/log/nginx/kubyk.*.log`.
- [x] Помилки 500 і `/health` не показують технічних подробиць; подробиці — лише в логах.
- [x] Заголовки безпеки (CSP, `X-Frame-Options`, `nosniff`), обмеження частоти змін, ліміт розміру тіла запиту.
- [x] Резервна копія бази знімається командою без зупинки застосунку ([розділ 3.6](#36-резервні-копії)).
- [x] Лінтер (`ruff check .`) без попереджень, 222 автоматичні тести (100 % покриття) і 16 E2E — зелені, у коді немає `print`/`console.log` для налагодження.

## 2. Змінні середовища

| Змінна | За замовчуванням | Production на VPS | Призначення |
|--------|------------------|-------------------|-------------|
| `SECRET_KEY` | `dev-secret-key` | 64 випадкові hex-символи | секретний ключ Flask |
| `FLASK_DEBUG` | `0` | `0` | `1` — режим налагодження, **лише** для розробки |
| `DATABASE_PATH` | `data/database.db` | `/var/lib/kubyk/kubyk.sqlite` | шлях до файлу SQLite (тека створюється сама) |
| `SEED_DEMO` | `0` | `1` | заповнити **порожню** базу демо-каталогом під час старту (безпечно при кількох воркерах) |
| `PROXY_FIX` | `0` | `1` | застосунок за проксі: IP клієнта з `X-Forwarded-For` |
| `RATE_LIMIT_WRITES` | `60` | `60` | змін (POST/PUT/DELETE) за хвилину з однієї IP-адреси; `0` — без обмеження |
| `LOG_LEVEL` | `INFO` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `GUNICORN_WORKERS` | `2` | `2` | процеси gunicorn |
| `GUNICORN_THREADS` | `4` | `4` | потоки в кожному процесі |
| `GUNICORN_TIMEOUT` | `30` | `30` | секунд на запит, після яких воркер перезапускається |
| `PORT` | `5000` | — (адресу задає `--bind`) | порт gunicorn у контейнері / на Render |
| `HTTP_PORT` | `80` | — | порт nginx у Docker Compose |
| `BACKUP_DIR` | `/backups` | `/var/lib/kubyk/backups` | тека резервних копій |
| `BACKUP_KEEP` | `7` | `7` | скільки останніх копій зберігати |
| `BACKUP_INTERVAL_HOURS` | `24` | — | період копій для `backup_db.py --loop` (Docker) |

Згенерувати `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## 3. VPS: systemd + nginx (використано)

### 3.1 Що потрібно

- VPS з Ubuntu 22.04/24.04 (достатньо 1 ядра і 512 МБ пам'яті; застосунок займає ~110 МБ);
- доступ `root` по SSH;
- пакети: `sudo apt install -y python3-venv nginx curl`;
- відкритий у брандмауері порт сайту: `sudo ufw allow 8899/tcp`.

### 3.2 Файли

| Файл | Куди потрапляє на сервері | Що робить |
|------|---------------------------|-----------|
| [`deploy/vps/release.sh`](../deploy/vps/release.sh) | виконується через `ssh … bash -s` | викладає реліз: користувач, код, venv, `.env`, служба, nginx, перевірка, відкат |
| [`deploy/vps/kubyk.service`](../deploy/vps/kubyk.service) | `/etc/systemd/system/kubyk.service` | служба gunicorn від користувача `kubyk` з обмеженнями sandbox |
| [`deploy/vps/nginx-kubyk.conf`](../deploy/vps/nginx-kubyk.conf) | `/etc/nginx/sites-available/kubyk` | сайт на порту 8899: статика, gzip, `limit_req`, proxy до `127.0.0.1:8095` |

Структура на сервері:

```
/opt/kubyk/
├── current -> releases/20261217-012320     # робочий реліз (символьне посилання)
├── releases/                               # 3 останні релізи, код належить root, лише читання
└── venv/                                   # віртуальне оточення Python з requirements.txt
/etc/kubyk/kubyk.env                        # змінні середовища, права 640 root:kubyk
/var/lib/kubyk/kubyk.sqlite                 # база (StateDirectory служби)
/var/lib/kubyk/backups/                     # резервні копії
/var/log/nginx/kubyk.access.log, kubyk.error.log
```

### 3.3 Перша викладка і оновлення

Одна й та сама команда і для першого розгортання, і для кожного оновлення (з кореня репозиторію на своєму комп'ютері):

```bash
git archive --format=tar.gz -o kubyk.tar.gz HEAD
scp kubyk.tar.gz root@185.208.206.28:/tmp/
ssh root@185.208.206.28 'bash -s /tmp/kubyk.tar.gz' < deploy/vps/release.sh
```

Що робить `release.sh`:

1. створює системного користувача `kubyk` без входу в систему (один раз);
2. розпаковує код у нову теку `/opt/kubyk/releases/<дата-час>`, власник root, запис заборонено;
3. ставить залежності з `requirements.txt` у `/opt/kubyk/venv` (без pytest і Playwright);
4. **один раз** створює `/etc/kubyk/kubyk.env` і генерує `SECRET_KEY` на сервері;
5. перемикає `/opt/kubyk/current` на новий реліз, встановлює службу і сайт nginx, `systemctl restart kubyk`, `nginx -t`, `systemctl reload nginx`;
6. до 20 с чекає відповідь `/health` через nginx; **якщо реліз не відповів — сам повертає попередній і завершується з кодом 1**;
7. залишає 3 останні релізи.

Фрагмент виводу реальної викладки:

```
nginx: configuration file /etc/nginx/nginx.conf test is successful
curl: (22) The requested URL returned error: 502        ← gunicorn ще стартує
{"status":"healthy","database":"connected"}

Реліз /opt/kubyk/releases/20261217-012320 працює
```

### 3.4 Відкат вручну

```bash
ssh root@185.208.206.28
ls /opt/kubyk/releases                                   # доступні релізи
ln -sfn /opt/kubyk/releases/20261217-010753 /opt/kubyk/current
systemctl restart kubyk
curl -fsS http://127.0.0.1:8899/health
```

### 3.5 Логи і стан

```bash
systemctl status kubyk                     # стан служби, PID, пам'ять
journalctl -u kubyk -f                     # логи застосунку і gunicorn
journalctl -u kubyk -p warning             # лише попередження і помилки (у т. ч. 429)
tail -f /var/log/nginx/kubyk.access.log    # запити через nginx
```

### 3.6 Резервні копії

Копія знімається через SQLite backup API, тому застосунок зупиняти не потрібно:

```bash
runuser -u kubyk -- env DATABASE_PATH=/var/lib/kubyk/kubyk.sqlite BACKUP_DIR=/var/lib/kubyk/backups \
    /opt/kubyk/venv/bin/python /opt/kubyk/current/scripts/backup_db.py
# INFO [kubyk.backup] Створено копію /var/lib/kubyk/backups/kubyk-20261217-012728.sqlite (28672 байт), видалено старих: 0
```

Відновлення (службу на цей час зупиняємо):

```bash
systemctl stop kubyk
runuser -u kubyk -- env DATABASE_PATH=/var/lib/kubyk/kubyk.sqlite \
    /opt/kubyk/venv/bin/python /opt/kubyk/current/scripts/backup_db.py --restore /var/lib/kubyk/backups/kubyk-20261217-012728.sqlite
systemctl start kubyk
```

`--restore` перевіряє, що файл справді містить таблицю `products`.

### 3.7 HTTPS

Застосунок відкрито за IP-адресою без доменного імені, тому працює по HTTP. Якщо підключити домен, HTTPS вмикається двома командами (certbot сам змінить конфігурацію nginx і налаштує оновлення сертифіката):

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d kubyk.example.com
```

На PythonAnywhere і Render HTTPS є одразу.

## 4. Docker Compose

Повний опис — у README лабораторної 08; коротко:

```bash
cp .env.example .env                 # і змінити SECRET_KEY
docker compose up -d --build         # web (gunicorn) + nginx + backup
docker compose ps                    # web і nginx — (healthy)
```

Сайт: http://localhost/api-demo (порт змінюється `HTTP_PORT`). Образ `python:3.13-slim`, багатоетапна збірка, non-root користувач, файлова система лише для читання, база в named volume, автоматичні резервні копії. Повну перевірку контейнерів запускає [`scripts/docker_smoke.sh`](../scripts/docker_smoke.sh) у GitHub Actions на кожен push.

## 5. PythonAnywhere

Безкоштовний план підходить для Flask + SQLite без змін у коді.

1. Зареєструватися на https://www.pythonanywhere.com/ і відкрити **Bash console**.
2. Завантажити код і встановити залежності:

   ```bash
   git clone https://github.com/istdjfgh/opi-lab09-final.git
   cd opi-lab09-final
   python3.12 -m venv ~/.venvs/kubyk      # підійде будь-яка доступна версія 3.11+
   ~/.venvs/kubyk/bin/pip install -r requirements.txt
   ```

3. **Web → Add a new web app → Manual configuration** → та сама версія Python, що й у venv.
4. **Virtualenv**: `/home/<логін>/.venvs/kubyk`.
5. **WSGI configuration file**: замінити вміст файлом [`pythonanywhere_wsgi.py`](../pythonanywhere_wsgi.py), підставити свій `<логін>` і випадковий `SECRET_KEY`.
6. **Static files**: URL `/static/` → директорія `/home/<логін>/opi-lab09-final/static`.
7. **Reload** — сайт доступний за адресою `https://<логін>.pythonanywhere.com/`.

Обмеження: застосунок вимикається, якщо раз на місяць не продовжити його кнопкою «Run until … from today» на вкладці **Web**; доступ застосунку до зовнішніх сайтів обмежено (для «Кубика» це не важливо).

## 6. Render

Файл [`render.yaml`](../render.yaml) описує сервіс (Blueprint):

1. https://dashboard.render.com → **New → Blueprint** → обрати репозиторій.
2. Render збере образ з того самого `Dockerfile`, згенерує `SECRET_KEY` і запустить застосунок (`healthCheckPath: /health`).

Обмеження безкоштовного плану:

- після 15 хв без запитів застосунок «засинає», перший запит — до хвилини;
- **файлова система тимчасова: база SQLite очищується при кожному перезапуску і розгортанні**. Тому в `render.yaml` увімкнено `SEED_DEMO=1` — після кожного старту каталог знову заповнюється демо-даними, а додані користувачами ігри не зберігаються.

## 7. Порівняння платформ і вибір

| Критерій | VPS + systemd (обрано) | Docker Compose | PythonAnywhere | Render |
|----------|------------------------|----------------|----------------|--------|
| Збереження бази | так | так (volume) | так | **ні**, очищується |
| «Засинання» | ні | ні | ні (але треба продовжувати раз на місяць) | так, після 15 хв |
| HTTPS | з доменом (certbot) | з доменом | так | так |
| Обмеження частоти в nginx | так | так | ні (лише Flask) | ні (лише Flask) |
| Контроль над сервером | повний | повний | обмежений | мінімальний |
| Складність | середня (один скрипт) | середня | низька | низька |

VPS обрано, бо застосунок має працювати постійно і зберігати дані між перезапусками (у Render база стирається), а також тому, що на власному сервері можна повторити production-схему з лабораторної 08 — nginx перед gunicorn, обмеження частоти, непривілейований користувач — і додати sandbox systemd.

## 8. Перевірка після розгортання

Виконано 17.12.2026 на http://185.208.206.28:8899:

| Перевірка | Команда | Результат |
|-----------|---------|-----------|
| Здоров'я застосунку і бази | `curl -i /health` | `200 {"status":"healthy","database":"connected"}` |
| Сторінки | `curl -o /dev/null -w '%{http_code}' /`, `/api-demo`, `/about` | `200`, `200`, `200` |
| Статика з nginx | `curl -I /static/css/style.css` | `200`, gzip, `Cache-Control: public` |
| Каталог і пагінація | `curl -i '/api/products?page=1&per_page=3'` | `200`, `X-Total-Count: 6`, `ETag` |
| Кешування | повторний запит з `If-None-Match` | `304 Not Modified` |
| Заголовки безпеки | `curl -I /api/products` | CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy` |
| Створення / видалення | `POST` → `DELETE` → `GET` | `201` → `204` → `404` |
| Демо-дані | `GET /api/stats` | 6 ігор, 6 відгуків — без дублікатів при двох воркерах |
| Служба | `systemctl is-active kubyk` | `active`, 3 процеси gunicorn від `kubyk` |
| Вигляд | браузер, ширина 1920 і 390 px, світла й темна тема | усе на місці, помилок у консолі немає |
| Резервна копія | `backup_db.py` від `kubyk` | копія 28 КБ у `/var/lib/kubyk/backups` |
