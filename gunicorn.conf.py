"""Налаштування gunicorn (production-сервер у контейнері). Значення можна змінити змінними середовища."""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '5000')}"

# SQLite дозволяє лише одного записувача одночасно, тому небагато процесів і кілька потоків у кожному.
workers = int(os.environ.get('GUNICORN_WORKERS', '2'))
threads = int(os.environ.get('GUNICORN_THREADS', '4'))
timeout = int(os.environ.get('GUNICORN_TIMEOUT', '30'))

# Файлова система контейнера доступна лише для читання (read_only у compose.yaml), тому все,
# що gunicorn створює під час роботи, — у пам'яті:
worker_tmp_dir = '/dev/shm'               # файли «серцебиття» воркерів
control_socket = '/tmp/gunicorn.ctl'      # сокет керування gunicornc (gunicorn >= 25), /tmp — tmpfs

# Логи у stdout/stderr — їх збирає Docker (docker compose logs web)
accesslog = '-'
errorlog = '-'
loglevel = os.environ.get('LOG_LEVEL', 'info').lower()
# %(h)s — адреса Nginx, справжню адресу клієнта Nginx передає в заголовку X-Forwarded-For
access_log_format = '%({x-forwarded-for}i)s via %(h)s "%(r)s" %(s)s %(b)s %(M)sms "%(a)s"'
forwarded_allow_ips = '*'


def on_starting(server):  # pragma: no cover — викликається лише gunicorn
    from app import configure_logging
    configure_logging()
