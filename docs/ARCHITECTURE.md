# Архітектура «Кубика»

Технічний опис для розробника: з чого складається застосунок, як компоненти взаємодіють, як влаштовані база даних і production-середовище, чому прийнято саме такі рішення.

## 1. Огляд

«Кубик» — класичний трирівневий вебзастосунок:

1. **Клієнт** — HTML-сторінки (Jinja2) і JavaScript-модулі без фреймворків. Уся робота з каталогом іде через `fetch()` до REST API, сторінка не перезавантажується.
2. **Сервер** — Flask 3 (фабрика `create_app()`), два blueprint-и: `pages` (HTML) і `api` (JSON). У production його запускає gunicorn за nginx.
3. **Дані** — SQLite у режимі WAL: таблиці `products` і `reviews`.

```mermaid
flowchart LR
    U(["Користувач<br/>браузер, телефон"]) -->|"HTTP :8899"| N["nginx<br/>статика, gzip, ліміт змін"]
    N -->|"/static/*"| S[("static/<br/>CSS, JS, SVG")]
    N -->|"proxy_pass 127.0.0.1:8095"| G["gunicorn<br/>2 процеси × 4 потоки"]
    G --> F["Flask create_app()"]
    F --> P["pages_bp<br/>/, /api-demo, /about"]
    F --> A["api_bp<br/>/api/*"]
    A --> V["validation.py<br/>перевірка JSON і параметрів"]
    A --> ST["stats.py<br/>статистика"]
    A --> M["models.py<br/>SQL, з'єднання"]
    M --> T["text_utils.py<br/>uk_lower(), COLLATE UK"]
    M --> D[("SQLite, WAL<br/>products, reviews")]
```

## 2. Компоненти

### 2.1 Сервер (Python)

| Модуль | Рядків | Відповідальність |
|--------|-------:|------------------|
| [`app.py`](../app.py) | 176 | фабрика застосунку: конфігурація зі змінних середовища, `ProxyFix`, CORS для `/api/*`, ініціалізація бази і демо-даних, заголовки безпеки, rate limiting, `/health`, обробники помилок 404/405/500, логування |
| [`routes/api.py`](../routes/api.py) | 227 | 12 JSON-ендпоінтів, єдиний формат помилок, ETag/304, пагінація з `X-Total-Count`, експорт CSV/JSON |
| [`routes/pages.py`](../routes/pages.py) | 20 | три HTML-сторінки |
| [`models.py`](../models.py) | 249 | з'єднання з SQLite (одне на запит, у `flask.g`), схема й індекси, WAL, усі SQL-запити (лише параметризовані) |
| [`validation.py`](../validation.py) | 206 | перевірка тіла `POST`/`PUT`, відгуків і параметрів рядка запиту; спільні з клієнтом обмеження `LIMITS` |
| [`stats.py`](../stats.py) | 49 | чиста функція статистики (без Flask і бази — зручно тестувати) |
| [`text_utils.py`](../text_utils.py) | 50 | український текст у SQLite: пошук без урахування регістру, сортування за абеткою, екранування `%` і `_` |
| [`rate_limit.py`](../rate_limit.py) | 39 | обмеження частоти змін: фіксоване вікно, потокобезпечний лічильник з очищенням старих записів |
| [`seed_data.py`](../seed_data.py) | 61 | демо-каталог (6 ігор, 6 відгуків) для порожньої бази; безпечний при одночасному старті кількох воркерів |
| [`scripts/backup_db.py`](../scripts/backup_db.py) | 124 | резервні копії через SQLite backup API, ротація, відновлення |
| [`gunicorn.conf.py`](../gunicorn.conf.py) | 27 | налаштування WSGI-сервера зі змінних середовища |

### 2.2 Клієнт (JavaScript, ES-модулі)

| Модуль | Рядків | Відповідальність |
|--------|-------:|------------------|
| [`api-client.js`](../static/js/api-client.js) | 126 | **єдина точка** звернень до сервера: `request()` з тайм-аутом 8 с (`AbortController`), перевіркою `response.ok`, перетворенням мережевих помилок на зрозумілий текст, читанням `X-Total-Count` |
| [`api-demo.js`](../static/js/api-demo.js) | 368 | логіка сторінки `/api-demo`: стан (незмінні об'єкти через `setState`), фільтри з затримкою 300 мс, «Показати ще», форма додавання/редагування/копіювання, видалення з підтвердженням, обране, захист від «гонки» відповідей (`requestNo`) |
| [`ui.js`](../static/js/ui.js) | 232 | побудова DOM лише через `textContent` (без `innerHTML` з даними → немає XSS), картки, повідомлення-тости, індикатор завантаження, статистика, діаграма категорій, українські форми множини («1 відгук», «2 відгуки», «5 відгуків») |
| [`validation.js`](../static/js/validation.js) | 100 | перевірка форм у браузері за тими самими `limits`, що віддає `/api/meta` |
| [`reviews.js`](../static/js/reviews.js) | 99 | діалог відгуків: список, форма з зірками, оновлення картки після відгуку |
| [`favorites.js`](../static/js/favorites.js) | 33 | обране в `localStorage` (стійке до пошкоджених даних) |
| [`style.css`](../static/css/style.css) | 366 | дизайн-токени (CSS-змінні), світла і темна теми (`prefers-color-scheme`), адаптивна сітка, видимий фокус, `prefers-reduced-motion` |

## 3. Розгортання в production (VPS)

Застосунок працює на власному VPS (Ubuntu 24.04 LTS) за адресою **http://185.208.206.28:8899/**. Схема та сама, що й у Docker-варіанті з лабораторної 08 (nginx → gunicorn → Flask → SQLite), але без контейнерів: служба systemd з обмеженими правами.

```mermaid
flowchart TB
    subgraph Інтернет
        B(["Браузер"])
    end
    subgraph VPS["VPS · Ubuntu 24.04"]
        direction TB
        NG["nginx 1.24 · порт 8899<br/>gzip · статика з диска · limit_req 30/хв для змін<br/>client_max_body_size 64k · server_tokens off"]
        subgraph SD["systemd: kubyk.service · користувач kubyk"]
            GU["gunicorn 27 · 127.0.0.1:8095<br/>2 процеси × 4 потоки"]
        end
        ENV[/"/etc/kubyk/kubyk.env<br/>SECRET_KEY, налаштування · права 640"/]
        CODE[("/opt/kubyk/current → releases/РРРРММДД-ГГХХСС<br/>код лише для читання, 3 останні релізи")]
        DB[("/var/lib/kubyk/kubyk.sqlite<br/>WAL")]
    end
    B -->|"HTTP"| NG
    NG -->|"/static/* напряму"| CODE
    NG -->|"решта: proxy_pass"| GU
    ENV -.->|"EnvironmentFile"| GU
    GU -->|"читає код"| CODE
    GU -->|"читання/запис"| DB
```

| Що | Як зроблено | Навіщо |
|----|-------------|--------|
| Зовнішній порт | лише nginx на 8899; gunicorn слухає `127.0.0.1` | застосунок недоступний напряму з інтернету |
| Користувач | системний `kubyk` без входу в систему | компрометація застосунку не дає прав root |
| Обмеження systemd | `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`, `NoNewPrivileges`, порожній `CapabilityBoundingSet`, `RestrictAddressFamilies`, `MemoryMax=400M` | запис дозволено лише в `/var/lib/kubyk` |
| Код | власник root, `go-w`; кожен реліз — окрема тека | застосунок не може змінити власний код; відкат — перемкнути посилання |
| Секрети | `SECRET_KEY` генерується на сервері, файл `640 root:kubyk` | секрети не потрапляють у Git |
| Перезапуск | `Restart=on-failure` | процес, що впав, піднімається сам |
| Викладка | [`deploy/vps/release.sh`](../deploy/vps/release.sh) | новий реліз → перевірка `/health` → автоматичний відкат, якщо не відповідає |

Альтернативні способи розгортання (Docker Compose, PythonAnywhere, Render) описано в [DEPLOY.md](DEPLOY.md).

### Docker-варіант (з лабораторної 08)

```mermaid
flowchart LR
    U(["Браузер"]) -->|":80"| N["nginx<br/>nginx:1.27-alpine"]
    N -->|"/static/* з диска"| S[("./static<br/>bind mount :ro")]
    N -->|"proxy_pass web:5000"| W["web<br/>gunicorn + Flask<br/>non-root, read-only FS"]
    W --> D[("sqlite_data<br/>named volume")]
    BK["backup<br/>той самий образ<br/>backup_db.py --loop"] --> D
    BK --> K[("sqlite_backups<br/>named volume")]
```

## 4. Потоки даних

### 4.1 Додавання гри

```mermaid
sequenceDiagram
    autonumber
    actor К as Користувач
    participant UI as api-demo.js
    participant AC as api-client.js
    participant NX as nginx
    participant FL as Flask
    participant DB as SQLite
    К->>UI: заповнює форму, «Додати»
    UI->>UI: validateProduct() за limits з /api/meta
    alt помилки у формі
        UI-->>К: повідомлення біля полів, запит не надсилається
    else дані правильні
        UI->>AC: api.create(payload)
        AC->>NX: POST /api/products (JSON, тайм-аут 8 с)
        NX->>NX: limit_req: не більше 30 змін/хв з IP
        NX->>FL: proxy_pass (X-Forwarded-For = IP клієнта)
        FL->>FL: rate limit (60/хв), validate_product()
        FL->>DB: INSERT (параметризований), commit
        DB-->>FL: id
        FL-->>AC: 201 Created + Location + товар
        AC-->>UI: товар
        UI->>AC: перезавантажити показані сторінки і статистику
        UI-->>К: тост «Гру … успішно додано», нова картка
    end
```

Якщо сервер повернув `400` з `fields`, `api-client.js` перетворює відповідь на `ApiError` з полями, і форма показує текст сервера біля кожного поля. Якщо сервер не відповів за 8 с або мережа недоступна — зрозуміле повідомлення і кнопка «Спробувати знову».

### 4.2 Умовний GET (ETag → 304)

```mermaid
sequenceDiagram
    participant Б as Браузер
    participant FL as Flask
    Б->>FL: GET /api/products/1
    FL-->>Б: 200 + ETag: "ab35…" + Cache-Control: no-cache + JSON
    Note over Б: браузер зберігає відповідь
    Б->>FL: GET /api/products/1, If-None-Match: "ab35…"
    alt дані не змінились
        FL-->>Б: 304 Not Modified (без тіла)
    else товар змінили
        FL-->>Б: 200 + новий ETag + JSON
    end
```

### 4.3 Відгук і середня оцінка

Середня оцінка **не зберігається** в таблиці товарів, а рахується в запиті (`LEFT JOIN reviews … AVG(rating)`). Тому вона завжди узгоджена з відгуками: після `POST /api/products/{id}/reviews` сервер повертає вже оновлений товар, а видалення товару каскадно видаляє його відгуки.

## 5. База даних

```mermaid
erDiagram
    PRODUCTS ||--o{ REVIEWS : "має відгуки"
    PRODUCTS {
        INTEGER id PK "AUTOINCREMENT"
        TEXT name "NOT NULL, 2-80 символів"
        REAL price "NOT NULL, CHECK price >= 0"
        TEXT category "NOT NULL, індекс"
        TEXT players "до 20 символів"
        TEXT description "до 500 символів"
        INTEGER in_stock "0 або 1, CHECK"
        TEXT created_at "NOT NULL"
        TEXT updated_at "NOT NULL"
    }
    REVIEWS {
        INTEGER id PK "AUTOINCREMENT"
        INTEGER product_id FK "ON DELETE CASCADE, індекс"
        TEXT author "NOT NULL, 2-40 символів"
        INTEGER rating "CHECK 1-5"
        TEXT text "до 500 символів"
        TEXT created_at "NOT NULL"
    }
```

| Об'єкт | Призначення |
|--------|-------------|
| `idx_products_category` | фільтр за категорією |
| `idx_products_price` | фільтр і сортування за ціною |
| `idx_reviews_product` | відгуки одного товару і `LEFT JOIN` для середньої оцінки |
| `CHECK` у таблицях | друга лінія захисту після `validation.py`: навіть помилковий код не запише ціну < 0 чи оцінку 7 |
| `PRAGMA foreign_keys = ON` | у SQLite вимкнено за замовчуванням; без нього `ON DELETE CASCADE` не працював би |
| `PRAGMA journal_mode = WAL` | читання не блокуються записом; резервну копію можна знімати під час роботи |
| `timeout=5` | якщо інший процес саме пише, з'єднання чекає до 5 с, а не падає |
| функція `uk_lower()` | `LIKE` без урахування регістру для кирилиці (вбудований `lower()` знає лише латиницю) |
| `COLLATE UK` | сортування за українською абеткою: Г < Ґ < Д, Е < Є < Ж, И < І < Ї < Й |

Список товарів одним запитом разом з оцінками (без N+1 запитів на кожен товар):

```sql
SELECT p.*, ROUND(AVG(r.rating), 1) AS rating, COUNT(r.id) AS reviews_count
FROM products AS p
LEFT JOIN reviews AS r ON r.product_id = p.id
WHERE uk_lower(p.name) LIKE ? ESCAPE '\' AND p.price >= ? AND p.in_stock = 1
GROUP BY p.id
ORDER BY rating IS NULL ASC, rating DESC, reviews_count DESC, p.id DESC
LIMIT ? OFFSET ?
```

Значення з запиту ніколи не підставляються в SQL як текст: фільтри — через `?`, сортування — лише з білого списку `SORT_OPTIONS`.

## 6. Безпека

| Загроза | Захист |
|---------|--------|
| SQL-ін'єкція | лише параметризовані запити; сортування з білого списку; `%`/`_` у пошуку екрануються |
| XSS | дані вставляються в DOM через `textContent`; CSP `default-src 'self'` без inline-скриптів — навіть вставлений `<script>` не виконається (перевіряє E2E тест) |
| Clickjacking | `X-Frame-Options: DENY`, `frame-ancestors 'none'` |
| MIME sniffing | `X-Content-Type-Options: nosniff` |
| Спам і перевантаження | rate limiting у Flask (60/хв) і nginx (30/хв + сплеск 10); ліміт тіла 64 КБ |
| CSV-ін'єкція в Excel | префікс `'` для значень, що починаються з `= + - @` |
| Підробка IP для обходу ліміту | nginx перезаписує `X-Forwarded-For`, Flask довіряє лише одному проксі (`ProxyFix x_for=1`) |
| Витік технічних деталей | 500 і `/health` віддають загальний текст; подробиці — лише в лог |
| Секрети в Git | `.env` і база в `.gitignore`; на сервері `SECRET_KEY` генерується під час першої викладки |
| Наслідки зламу процесу | non-root користувач, код лише для читання, sandbox systemd, `MemoryMax` |
| Режим налагодження | `FLASK_DEBUG=0` у production; gunicorn замість вбудованого сервера |

## 7. Продуктивність

| Рівень | Техніка | Ефект |
|--------|---------|-------|
| База | індекси за категорією, ціною і `product_id` | фільтри й `JOIN` без повного перебору таблиць |
| База | один запит з `LEFT JOIN` + `GROUP BY` | немає N+1 запитів для оцінок |
| API | пагінація (`LIMIT/OFFSET`, `X-Total-Count`) | клієнт отримує 12 карток, а не весь каталог |
| API | `ETag` + `304 Not Modified` | повторні запити без тіла відповіді |
| Мережа | gzip у nginx для CSS, JS, JSON, SVG | менше трафіку |
| Мережа | статика напряму з nginx з `expires` | Python не витрачає час на файли |
| Клієнт | затримка пошуку 300 мс, скасування застарілих відповідей | не надсилається запит на кожну літеру |
| Клієнт | лише нативні ES-модулі, без фреймворків і збірки | ~1 000 рядків JS, швидке завантаження |
| Сервер | 2 процеси × 4 потоки gunicorn | паралельне читання; SQLite допускає одного записувача, тому процесів небагато |

## 8. Ключові рішення

| Рішення | Альтернативи | Чому саме так |
|---------|--------------|---------------|
| Flask + SQLite | Django, FastAPI; PostgreSQL | невеликий проєкт курсу: мінімум коду, база — один файл, без окремого сервера БД; перехід на PostgreSQL обмежиться `models.py` |
| JavaScript без фреймворків | React, Vue | достатньо для однієї інтерактивної сторінки, немає збірки; добре видно, як працюють `fetch`, DOM і стан |
| REST + JSON, єдиний формат помилок | GraphQL, HTML-форми | просто тестувати (curl, pytest), один обробник помилок у клієнті |
| Обмеження полів з сервера (`/api/meta`) | дублювати правила в JS | правила валідації в браузері й на сервері не можуть розійтися |
| Пагінація `page/per_page` + `X-Total-Count` | курсорна пагінація | простіше для каталогу з десятками записів; стабільність між сторінками дає унікальний `id` наприкінці кожного сортування |
| ETag замість серверного кешу | Redis, Flask-Caching | дані змінюються часто, а ETag завжди актуальний і не потребує інвалідації |
| Українське сортування у SQL (`COLLATE UK`) | сортувати в Python | сортування і пагінація залишаються в базі — сторінки узгоджені |
| Обране в `localStorage` | облікові записи | не потрібні реєстрація й паролі; обране — особиста річ браузера |
| Два рівні rate limiting | лише nginx або лише Flask | nginx — спільний ліміт для всіх воркерів; Flask — працює й без nginx (PythonAnywhere, Render) |
| VPS + systemd | PythonAnywhere, Render, Docker на VPS | не «засинає» (Render), база не стирається, не треба продовжувати раз на місяць (PythonAnywhere); повний контроль над nginx і правами |
