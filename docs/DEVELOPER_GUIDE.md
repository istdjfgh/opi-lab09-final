# Інструкція розробника «Кубика»

Як запустити проєкт локально, як він влаштований і як додавати нові можливості, не зламавши наявні.

## 1. Вимоги

| Що | Версія | Навіщо |
|----|--------|--------|
| Python | 3.12+ (рекомендовано 3.13, як у Docker-образі та CI) | застосунок і тести |
| Git | будь-яка сучасна | контроль версій |
| Google Chrome або `playwright install chromium` | — | E2E тести і скриншоти |
| Docker Desktop | необов'язково | запуск у контейнерах (лаб. 08) |

Node.js і збірка фронтенду **не потрібні**: клієнт — нативні ES-модулі.

## 2. Швидкий старт

```bash
git clone https://github.com/istdjfgh/opi-lab09-final.git
cd opi-lab09-final
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # Linux/macOS: cp .env.example .env  (необов'язково)
python seed_data.py               # демо-каталог: 6 ігор і 6 відгуків
python app.py                     # http://127.0.0.1:5000/api-demo
```

`python app.py` запускає вбудований сервер Flask лише для розробки; режим налагодження з автоперезапуском — `FLASK_DEBUG=1`. У production застосунок запускає gunicorn (див. [DEPLOY.md](DEPLOY.md)). Розробка в контейнері з автоперезапуском: `docker compose -f compose.dev.yaml up --build` → http://localhost:5000.

## 3. Структура проєкту

```
opi-lab09-final/
├── app.py                  # фабрика create_app(): конфігурація, безпека, помилки, /health
├── models.py               # SQLite: з'єднання, схема, WAL, усі SQL-запити
├── validation.py           # перевірка тіла запитів і параметрів, LIMITS
├── stats.py                # статистика каталогу (чиста функція)
├── text_utils.py           # український текст у SQLite: uk_lower(), COLLATE UK
├── rate_limit.py           # обмеження частоти змін
├── seed_data.py            # демо-каталог
├── routes/
│   ├── api.py              # REST API /api/*
│   └── pages.py            # HTML-сторінки
├── templates/              # base.html, home.html, api-demo.html, about.html, error.html
├── static/
│   ├── css/style.css       # стилі, світла й темна теми
│   ├── js/                 # api-client, api-demo, ui, validation, reviews, favorites
│   └── img/favicon.svg
├── tests/
│   ├── unit/               # 140 тестів
│   ├── integration/        # 82 тести
│   ├── e2e/                # 16 тестів Playwright + live_server.py
│   ├── conftest.py         # фікстури: app, client, product, catalog
│   └── factories.py        # make_product(), VALID_PRODUCT
├── scripts/
│   ├── backup_db.py        # резервні копії
│   ├── docker_smoke.sh     # перевірка контейнерів (CI)
│   └── make_screenshots.py # скриншоти для docs/
├── deploy/vps/             # release.sh, kubyk.service, nginx-kubyk.conf
├── nginx/nginx.conf        # nginx для Docker Compose
├── docs/                   # документація і скриншоти
├── Dockerfile, compose.yaml, compose.dev.yaml, .dockerignore
├── render.yaml, pythonanywhere_wsgi.py, gunicorn.conf.py
├── requirements.txt        # production-залежності (точні версії)
├── requirements-dev.txt    # + pytest, pytest-cov, playwright, ruff
├── pytest.ini, .coveragerc, ruff.toml
├── .env.example            # шаблон змінних середовища
└── .github/workflows/tests.yml
```

## 4. Як проходить запит

`браузер → api-client.js (fetch, тайм-аут) → [nginx] → gunicorn → Flask: before_request (rate limit) → routes/api.py → validation.py → models.py → SQLite → after_request (заголовки безпеки) → JSON`.

Докладно, з діаграмами — в [ARCHITECTURE.md](ARCHITECTURE.md).

## 5. Правила коду

| Правило | Як дотримуватись |
|---------|------------------|
| Стиль Python | `ruff check .` без попереджень (правила E, F, W, B, UP, SIM, I; рядок до 120 символів; налаштування в `ruff.toml`) |
| SQL | **лише** параметри `?`; назви колонок і порядок сортування — тільки з констант (`SORT_OPTIONS`) |
| Помилки API | через `error()` / `invalid()` у `routes/api.py`: `{"error": …, "fields": …}` |
| Обмеження полів | лише в `validation.LIMITS` — клієнт отримує їх через `/api/meta`, дублювати в JS не можна |
| DOM | дані користувача — лише через `textContent` / `el()` з `ui.js`, не `innerHTML` (інакше XSS і порушення CSP) |
| Скрипти й стилі | лише файли в `static/`: CSP забороняє inline `<script>` і `style="…"` з даними |
| Стан у JS | не змінювати об'єкти, а створювати нові: `setState({...})`, `toggleFavorite()` повертає новий масив |
| Константи | без «магічних чисел»: `REQUEST_TIMEOUT_MS`, `PAGE_SIZE`, `SEARCH_DEBOUNCE_MS`, `WAL_RETRIES` |
| Налагодження | жодних `print()` / `console.log()`; помилки — `log.error()` на сервері, `console.error()` у клієнті |
| Тексти | українською, зрозумілі користувачу; технічні подробиці — лише в лог |

## 6. Як додати новий ендпоінт

Приклад: `GET /api/products/{id}/similar` — ігри тієї самої категорії.

**1. Спочатку тест** (`tests/integration/test_similar.py`) — він має впасти:

```python
import pytest

from factories import make_product

pytestmark = pytest.mark.integration


def test_similar_returns_same_category_without_product_itself(client):
    # Arrange
    first = client.post('/api/products', json=make_product(name='Каркасон', category='Сімейні')).get_json()
    client.post('/api/products', json=make_product(name='Азул', category='Сімейні'))
    client.post('/api/products', json=make_product(name='Пандемія', category='Кооперативні'))
    # Act
    response = client.get(f'/api/products/{first["id"]}/similar')
    # Assert
    assert response.status_code == 200
    assert [item['name'] for item in response.get_json()] == ['Азул']


def test_similar_for_missing_product_gives_404(client):
    assert client.get('/api/products/999/similar').status_code == 404
```

**2. Доступ до даних** — у `models.py` (або повторно використати `list_products(category=…)`).

**3. Маршрут** — у `routes/api.py`:

```python
@api_bp.get('/products/<int:product_id>/similar')
def similar_products(product_id):
    product = models.get_product(product_id)
    if product is None:
        return error('Товар не знайдено', 404)
    items = [item for item in models.list_products(category=product['category'])
             if item['id'] != product_id]
    return cacheable(jsonify(items))
```

**4. Перевірити:** `pytest`, `pytest --cov` (покриття не має знизитися), `ruff check .`.

**5. Задокументувати:** таблиця в `docs/API.md` і на сторінці `templates/about.html`, запис у `CHANGELOG.md` (розділ «Невипущене»).

**6. Клієнт** (якщо потрібно): метод у `api-client.js` → виклик з `api-demo.js` → відображення в `ui.js`; сценарій — у `tests/e2e/test_e2e.py`.

## 7. Як змінити структуру бази

`init_db()` створює таблиці через `CREATE TABLE IF NOT EXISTS`, тому **нові колонки в наявній базі самі не з'являться**. Для нового поля (наприклад, `publisher`):

1. додати колонку в `SCHEMA` (для нових баз);
2. для наявних баз — одноразова міграція в `init_db()`:

   ```python
   columns = {row['name'] for row in db.execute('PRAGMA table_info(products)')}
   if 'publisher' not in columns:
       db.execute("ALTER TABLE products ADD COLUMN publisher TEXT NOT NULL DEFAULT ''")
   ```

3. додати поле в `PRODUCT_FIELDS`, `validate_product()`, `LIMITS`, форму, `EXPORT_COLUMNS`;
4. тести: валідація поля, збереження, міграція старої бази (створити базу без колонки → `init_db()` → колонка є);
5. перед викладкою — резервна копія (`scripts/backup_db.py`).

## 8. Тести і CI

```bash
pytest                         # 222 unit + integration
pytest --cov                   # з покриттям (поріг 80 %, зараз 100 %)
pytest -m e2e                  # 16 браузерних
ruff check .
```

Кожен push на GitHub запускає [`.github/workflows/tests.yml`](../.github/workflows/tests.yml): Ruff → pytest з покриттям → E2E → перевірка контейнерів. Подробиці — у [TESTING.md](TESTING.md).

## 9. Скриншоти для документації

```bash
python scripts/make_screenshots.py     # docs/screenshots/00–18: тимчасова база, демо-дані, Playwright
```

Скриншоти 19–20 (темна тема) знято з розгорнутого сервера з `color_scheme='dark'`.

## 10. Git і релізи

- Повідомлення комітів — [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`; текст українською, що і навіщо змінено.
- Секрети, база і `.env` не потрапляють у репозиторій (`.gitignore`).
- Перед релізом: усі тести зелені, `ruff` без попереджень, оновлено `CHANGELOG.md`.
- Реліз — тег з анотацією і запис у GitHub Releases:

  ```bash
  git tag -a v1.0.0 -m "Фінальна версія проєкту"
  git push origin v1.0.0
  ```

  Текст для GitHub Releases — [RELEASE_NOTES_v1.0.0.md](RELEASE_NOTES_v1.0.0.md).

## 11. Корисні команди

| Дія | Команда |
|-----|---------|
| Демо-дані в порожню базу | `python seed_data.py` |
| Резервна копія | `DATABASE_PATH=data/database.db BACKUP_DIR=backups python scripts/backup_db.py` |
| Перелік копій | `BACKUP_DIR=backups python scripts/backup_db.py --list` |
| Відновлення | `python scripts/backup_db.py --restore backups/kubyk-….sqlite` (сервер зупинити) |
| Звіт покриття в HTML | `pytest --cov --cov-report=html` → `htmlcov/index.html` |
| Запуск як у production | `gunicorn --config gunicorn.conf.py "app:create_app()"` (Linux, macOS, Docker) |
| Контейнери | `docker compose up -d --build`, `docker compose logs -f web` |
