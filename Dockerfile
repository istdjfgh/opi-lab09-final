# syntax=docker/dockerfile:1
# «Кубик» — Flask + SQLite. Багатоетапна збірка на slim-образі.

# ---------------------------------------------------------------- етап 1: залежності
FROM python:3.13-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Окреме віртуальне середовище: у фінальний образ копіюємо лише його, без pip-кешу і збірочних файлів
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Спочатку лише список залежностей: поки requirements.txt не змінився,
# цей шар береться з кешу і `pip install` не виконується при кожній зміні коду
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------------------------------------------------------------- етап 2: фінальний образ
FROM python:3.13-slim AS runtime

LABEL org.opencontainers.image.title="kubyk-web" \
      org.opencontainers.image.description="Магазин настільних ігор «Кубик»: Flask + SQLite + REST API"

# Непривілейований користувач. Директорії для бази і копій належать йому, тому
# новий named volume, змонтований у /app/data чи /backups, отримує ті самі права.
ARG APP_UID=10001
RUN useradd --uid "${APP_UID}" --no-create-home --shell /usr/sbin/nologin app \
 && mkdir -p /app/data /backups \
 && chown app:app /app/data /backups

COPY --from=builder /opt/venv /opt/venv

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_PATH=/app/data/database.db \
    BACKUP_DIR=/backups \
    LOG_LEVEL=INFO

WORKDIR /app

# Код — останнім шаром (змінюється найчастіше). Власник root: користувач app може лише читати код.
COPY . .

USER app

EXPOSE 5000

# У slim-образі немає curl/wget, тому перевірка — стандартною бібліотекою Python
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2).status == 200 else 1)"]

# Production: WSGI-сервер gunicorn замість вбудованого сервера Flask
CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:create_app()"]
