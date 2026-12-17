"""Точка входу: магазин настільних ігор «Кубик» (Flask + SQLite + REST API + клієнт на fetch).

Локальний запуск:      python app.py                 ->  http://127.0.0.1:5000/api-demo
У контейнері (prod):   gunicorn "app:create_app()"   (див. Dockerfile, gunicorn.conf.py)

Уся конфігурація береться зі змінних середовища (див. .env.example),
тому той самий образ працює і в development, і в production.
"""
import logging
import os
import sqlite3
from datetime import datetime

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix

import models
from rate_limit import RateLimiter
from routes import api_bp, pages_bp

API_ERROR_MESSAGES = {
    404: 'Ресурс не знайдено',
    405: 'Метод не дозволений для цієї адреси',
    500: 'Внутрішня помилка сервера. Спробуйте пізніше.',
}
WRITE_METHODS = ('POST', 'PUT', 'PATCH', 'DELETE')
DEFAULT_WRITE_LIMIT = 60  # змінюючих запитів за хвилину з однієї IP-адреси

# Заголовки безпеки для кожної відповіді. CSP дозволяє лише власні скрипти й стилі:
# у шаблонах немає inline-скриптів, тож XSS через вставлений <script> не виконається.
SECURITY_HEADERS = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'same-origin',
    'Content-Security-Policy': ("default-src 'self'; img-src 'self' data:; object-src 'none'; "
                                "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"),
}
TRUE_VALUES = ('1', 'true', 'yes')

LOG_FORMAT = '%(asctime)s %(levelname)s [%(name)s] %(message)s'

log = logging.getLogger('kubyk')


def default_database_path(root):
    """DATABASE_PATH (основна назва) -> DATABASE (стара назва з лаб. 05–07) -> data/database.db."""
    return (os.environ.get('DATABASE_PATH')
            or os.environ.get('DATABASE')
            or os.path.join(root, 'data', 'database.db'))


def configure_logging():
    """Логи — у stdout: Docker збирає їх сам (docker compose logs), файли в контейнері не потрібні."""
    level = os.environ.get('LOG_LEVEL', 'INFO').upper()
    logging.basicConfig(level=level, format=LOG_FORMAT, force=True)
    log.setLevel(level)


def create_app(config=None):
    """Фабрика застосунку: у тестах можна передати власний шлях до БД."""
    app = Flask(__name__)
    app.config['DATABASE'] = default_database_path(app.root_path)
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
    app.config['RATE_LIMIT_WRITES'] = int(os.environ.get('RATE_LIMIT_WRITES', DEFAULT_WRITE_LIMIT))
    if config:
        app.config.update(config)

    # За nginx / Render справжня IP-адреса клієнта — у X-Forwarded-For (інакше всі «приходять» з проксі)
    if os.environ.get('PROXY_FIX', '').lower() in TRUE_VALUES:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    # Кирилиця в JSON без \uXXXX, порядок ключів як у коді
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    # CORS лише для /api/*: потрібен, якщо клієнт відкривають не з цього сервера
    # (наприклад, через Live Server на порту 5500). Сама /api-demo працює і без нього.
    CORS(app, resources={r'/api/*': {'origins': '*'}})

    # Директорія для БД може ще не існувати (новий volume або перший локальний запуск)
    os.makedirs(os.path.dirname(os.path.abspath(app.config['DATABASE'])), exist_ok=True)
    app.teardown_appcontext(models.close_db)
    app.config.setdefault('SEED_DEMO', os.environ.get('SEED_DEMO', '').lower() in TRUE_VALUES)
    with app.app_context():
        models.init_db()
        if app.config['SEED_DEMO']:
            seed_demo_data()
    log.info('База даних: %s', app.config['DATABASE'])

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)
    register_health_check(app)
    register_error_handlers(app)
    register_security_headers(app)
    register_rate_limit(app)

    @app.context_processor
    def inject_globals():
        return {'current_year': datetime.now().year}

    return app


def seed_demo_data():
    """SEED_DEMO=1: порожня база на хостингу одразу отримує демо-каталог (див. seed_data.py)."""
    from seed_data import seed_database  # seed_data імпортує app лише в CLI, циклу немає

    added = seed_database()
    if added:
        log.info('Додано демо-товарів: %s', added)


def register_rate_limit(app):
    """429 Too Many Requests, якщо з однієї адреси забагато POST/PUT/DELETE за хвилину. 0 — вимкнено."""
    limit = app.config['RATE_LIMIT_WRITES']
    if limit <= 0:
        return
    limiter = RateLimiter(limit, window=60)

    @app.before_request
    def check_rate_limit():
        if request.method not in WRITE_METHODS or not request.path.startswith('/api/'):
            return None
        allowed, retry_after = limiter.hit(request.remote_addr or 'unknown')
        if allowed:
            return None
        log.warning('Rate limit: %s %s з %s', request.method, request.path, request.remote_addr)
        response = jsonify({'error': f'Забагато змін за хвилину. Спробуйте через {retry_after} с.'})
        response.headers['Retry-After'] = str(retry_after)
        return response, 429


def register_security_headers(app):
    @app.after_request
    def add_security_headers(response):
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response


def register_health_check(app):
    """GET /health — для HEALTHCHECK у Dockerfile і compose: перевіряє ще й доступність бази."""

    @app.get('/health')
    def health():
        try:
            models.get_db().execute('SELECT 1').fetchone()
        except sqlite3.Error as exc:
            # подробиці (шлях, текст помилки SQLite) — лише в лог, назовні вони не потрібні
            log.error('Health check: база даних недоступна: %s', exc)
            return jsonify({'status': 'unhealthy', 'database': 'error'}), 500
        return jsonify({'status': 'healthy', 'database': 'connected'}), 200


def register_error_handlers(app):
    """Для /api/... помилки віддаються JSON-ом, для сайту — HTML-сторінкою."""

    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(500)
    def handle_error(err):
        code = getattr(err, 'code', 500) or 500
        if code == 500:
            log.error('Помилка 500 на %s %s: %s', request.method, request.path, err)
        if request.path.startswith('/api/'):
            return jsonify({'error': API_ERROR_MESSAGES.get(code, 'Помилка')}), code
        return render_template('error.html', code=code), code


if __name__ == '__main__':  # pragma: no cover — вбудований сервер лише для розробки
    configure_logging()
    # 0.0.0.0 — щоб сервер у контейнері приймав з'єднання ззовні (127.0.0.1 — лише зсередини)
    create_app().run(host=os.environ.get('HOST', '0.0.0.0'),
                     port=int(os.environ.get('PORT', '5000')),
                     debug=os.environ.get('FLASK_DEBUG') == '1')
