# Документація REST API «Кубика»

Базова адреса розгорнутого застосунку: **http://185.208.206.28:8899**
(локально — `http://127.0.0.1:5000`). Усі приклади нижче — справжні відповіді сервера на демо-даних (`SEED_DEMO=1`).

## Зміст

- [Загальні правила](#загальні-правила)
- [Перелік ендпоінтів](#перелік-ендпоінтів)
- [Модель даних](#модель-даних)
- Службові: [`GET /health`](#get-health) · [`GET /api/health`](#get-apihealth) · [`GET /api/meta`](#get-apimeta) · [`GET /api/stats`](#get-apistats)
- Товари: [`GET /api/products`](#get-apiproducts) · [`GET /api/products/export`](#get-apiproductsexport) · [`GET /api/products/{id}`](#get-apiproductsid) · [`POST /api/products`](#post-apiproducts) · [`PUT /api/products/{id}`](#put-apiproductsid) · [`DELETE /api/products/{id}`](#delete-apiproductsid)
- Відгуки: [`GET /api/products/{id}/reviews`](#get-apiproductsidreviews) · [`POST /api/products/{id}/reviews`](#post-apiproductsidreviews)
- [Помилки](#помилки) · [Обмеження частоти (429)](#обмеження-частоти-429) · [Кешування (ETag і 304)](#кешування-etag-і-304) · [Поради для curl у Windows](#поради-для-curl-у-windows)

## Загальні правила

| Що | Як |
|----|----|
| Формат | JSON у UTF-8; кирилиця без `\uXXXX`, порядок ключів як у коді |
| Тіло запиту | `Content-Type: application/json`, JSON-об'єкт; інший вміст → `400` |
| Успіх | `200 OK`, `201 Created` (з заголовком `Location`), `204 No Content` |
| Помилка | `{"error": "текст для користувача"}`; для помилок валідації ще й `"fields": {"поле": "текст"}` |
| Кешування | `GET` списку, товару і статистики віддають `ETag` і `Cache-Control: no-cache`; з `If-None-Match` → `304` без тіла |
| CORS | дозволено для `/api/*` з будь-якого origin — клієнт можна відкрити з іншого сервера (Live Server тощо) |
| Обмеження частоти | лише змінюючі запити: 60 за хвилину з IP у Flask (`RATE_LIMIT_WRITES`), а на сервері ще й nginx — 30 за хвилину і сплеск до 10; читання не обмежується |
| Безпека | на кожній відповіді `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` |
| Автентифікація | немає: це навчальний демо-магазин (див. «Можливості розвитку» в [README](../README.md)) |

## Перелік ендпоінтів

| # | Метод | Адреса | Призначення | Успіх | Помилки |
|---|-------|--------|-------------|-------|---------|
| 1 | GET | `/health` | стан застосунку **і бази** (моніторинг, Docker, перевірка релізу) | 200 | 500 |
| 2 | GET | `/api/health` | індикатор «API працює» на сторінці | 200 | — |
| 3 | GET | `/api/meta` | категорії, варіанти сортування, обмеження полів | 200 | — |
| 4 | GET | `/api/stats` | статистика каталогу і відгуків | 200, 304 | — |
| 5 | GET | `/api/products` | список: пошук, фільтри, сортування, сторінки | 200, 304 | 400 |
| 6 | GET | `/api/products/export` | вивантаження CSV (Excel) або JSON | 200 | 400 |
| 7 | GET | `/api/products/{id}` | один товар | 200, 304 | 404 |
| 8 | POST | `/api/products` | створити товар | 201 | 400, 429 |
| 9 | PUT | `/api/products/{id}` | повністю оновити товар | 200 | 400, 404, 429 |
| 10 | DELETE | `/api/products/{id}` | видалити товар разом з відгуками | 204 | 404, 429 |
| 11 | GET | `/api/products/{id}/reviews` | відгуки товару, нові першими | 200 | 404 |
| 12 | POST | `/api/products/{id}/reviews` | додати відгук з оцінкою 1–5 | 201 | 400, 404, 429 |

Невідома адреса під `/api/` → `404 {"error": "Ресурс не знайдено"}`, непідтримуваний метод → `405 {"error": "Метод не дозволений для цієї адреси"}`.

## Модель даних

### Товар

| Поле | Тип | Правила | Примітка |
|------|-----|---------|----------|
| `id` | integer | — | призначає сервер |
| `name` | string | обов'язкове, 2–80 символів | пробіли на краях обрізаються |
| `price` | number | обов'язкове, 0–100000 | округлюється до копійок; `true`/`"990"` не приймаються |
| `category` | string | обов'язкове, одна з `GET /api/meta` → `categories` | |
| `players` | string | до 20 символів | наприклад `"2–4"` |
| `description` | string | до 500 символів | |
| `in_stock` | boolean | лише `true` або `false` | якщо не передано — `true` |
| `created_at`, `updated_at` | string | `РРРР-ММ-ДД ГГ:ХХ:СС` | призначає сервер |
| `rating` | number \| null | середня оцінка з одним знаком після коми | `null`, поки відгуків немає |
| `reviews_count` | integer | | кількість відгуків |

### Відгук

| Поле | Тип | Правила |
|------|-----|---------|
| `id`, `product_id`, `created_at` | — | призначає сервер |
| `author` | string | обов'язкове, 2–40 символів |
| `rating` | integer | обов'язкове, ціле 1–5 (`4.5`, `true`, `"5"` не приймаються) |
| `text` | string | до 500 символів, можна порожній |

Ті самі обмеження сервер віддає в `GET /api/meta` → `limits`, тому перевірка у браузері (`static/js/validation.js`) і на сервері (`validation.py`) завжди збігається.

---

## Службові ендпоінти

### `GET /health`

Перевіряє, що застосунок працює **і** база відповідає (`SELECT 1`). Його викликають `HEALTHCHECK` у Dockerfile, compose і скрипт викладки `deploy/vps/release.sh`.

```bash
curl http://185.208.206.28:8899/health
```

```json
{"status": "healthy", "database": "connected"}
```

Якщо база недоступна — `500` і `{"status": "unhealthy", "database": "error"}`. Текст помилки SQLite пишеться лише в лог сервера, назовні він не віддається.

### `GET /api/health`

```json
{"status": "ok", "time": "2026-12-17 02:14:19"}
```

### `GET /api/meta`

Довідник для клієнта: з нього сторінка будує випадні списки і правила перевірки форм.

```json
{
  "categories": ["Стратегії", "Сімейні", "Вечірки", "Кооперативні", "Карткові", "Дитячі"],
  "sort_options": [
    {"value": "newest", "label": "Спочатку нові"},
    {"value": "oldest", "label": "Спочатку старі"},
    {"value": "name", "label": "За назвою (А–Я)"},
    {"value": "price_asc", "label": "Спочатку дешевші"},
    {"value": "price_desc", "label": "Спочатку дорожчі"},
    {"value": "rating", "label": "Найкраще оцінені"}
  ],
  "limits": {
    "name_min": 2, "name_max": 80, "price_min": 0, "price_max": 100000,
    "players_max": 20, "description_max": 500, "author_min": 2, "author_max": 40,
    "review_max": 500, "rating_min": 1, "rating_max": 5,
    "per_page_max": 100, "ids_max": 100, "search_max": 80
  }
}
```

### `GET /api/stats`

```bash
curl -i http://185.208.206.28:8899/api/stats
```

```
HTTP/1.1 200 OK
Content-Type: application/json
ETag: "5f7d1dc3a93505b3e922213337d89305bef19a30"
Cache-Control: no-cache
```

```json
{
  "total": 6,
  "in_stock": 5,
  "out_of_stock": 1,
  "min_price": 420.0,
  "max_price": 2350.0,
  "avg_price": 1108.33,
  "stock_value": 4300.0,
  "by_category": {"Вечірки": 1, "Дитячі": 1, "Карткові": 1, "Кооперативні": 1, "Сімейні": 1, "Стратегії": 1},
  "reviews_total": 6,
  "rated_products": 4,
  "avg_rating": 4.2,
  "top_rated": {"id": 2, "name": "Пандемія", "rating": 5.0}
}
```

| Поле | Значення |
|------|----------|
| `stock_value` | сумарна ціна товарів у наявності |
| `by_category` | кількість товарів за категоріями, у порядку українського алфавіту |
| `avg_rating` | середня оцінка серед товарів, що мають відгуки |
| `top_rated` | товар з найвищою оцінкою (за рівності — з більшою кількістю відгуків) |

Для порожнього каталогу ціни й оцінки дорівнюють `null`, а не `0`, щоб не вводити в оману.

---

## Товари

### `GET /api/products`

| Параметр | Приклад | Опис |
|----------|---------|------|
| `search` | `каркас` | підрядок у назві або описі; без урахування регістру **і для кирилиці**; `%` і `_` шукаються буквально; до 80 символів |
| `category` | `Сімейні` | одна з категорій; невідома → `400` |
| `sort` | `rating` | `newest` (за замовчуванням), `oldest`, `name` (український алфавіт), `price_asc`, `price_desc`, `rating` |
| `min_price`, `max_price` | `500`, `1500,50` | межі ціни включно; кома або крапка; `min_price > max_price` → `400` |
| `in_stock` | `1` | `1`/`true` — лише в наявності |
| `ids` | `1,3,5` | лише ці товари (обране); до 100 номерів; порожній `ids=` → `[]` |
| `page`, `per_page` | `2`, `12` | посторінково; `per_page` до 100 (за замовчуванням 12) |

Без `page`/`per_page` повертається весь список. З ними — один «зріз» і заголовки:

| Заголовок | Значення |
|-----------|----------|
| `X-Total-Count` | скільки всього товарів відповідає фільтрам |
| `X-Page`, `X-Per-Page` | номер і розмір сторінки |
| `Access-Control-Expose-Headers` | дозволяє `fetch()` з іншого origin прочитати ці заголовки |

Сторінка після останньої повертає `[]`, а не помилку. Кожне сортування закінчується унікальним `id`, тому товари з однаковою ціною не «перескакують» між сторінками.

```bash
curl -i "http://185.208.206.28:8899/api/products?page=1&per_page=2&sort=rating"
```

```
HTTP/1.1 200 OK
Content-Type: application/json
X-Total-Count: 6
X-Page: 1
X-Per-Page: 2
ETag: "959741cb09683a6c5abc3cb9d64a5ed16609e4a4"
Cache-Control: no-cache
```

```json
[
  {
    "id": 2,
    "name": "Пандемія",
    "price": 1490.0,
    "category": "Кооперативні",
    "players": "2–4",
    "description": "Командою зупиніть чотири хвороби, поки вони не охопили світ.",
    "in_stock": true,
    "created_at": "2026-12-17 02:14:19",
    "updated_at": "2026-12-17 02:14:19",
    "rating": 5.0,
    "reviews_count": 1
  },
  {
    "id": 3,
    "name": "Кодові імена",
    "price": 690.0,
    "category": "Вечірки",
    "players": "4–8",
    "description": "Капітани дають підказки одним словом, команди шукають своїх агентів.",
    "in_stock": true,
    "created_at": "2026-12-17 02:14:19",
    "updated_at": "2026-12-17 02:14:19",
    "rating": 4.5,
    "reviews_count": 2
  }
]
```

Інші приклади:

| Запит | Результат |
|-------|-----------|
| `?search=каркас` | `[Каркасон]` — малі літери знаходять «Каркасон» |
| `?category=Сімейні&min_price=500&max_price=1500&in_stock=1` | `[Каркасон]` |
| `?ids=1,3` | `[Кодові імена, Каркасон]` (порядок — за `sort`) |
| `?min_price=abc` | `400 {"error": "Параметр min_price має бути числом."}` |
| `?sort=random` | `400 {"error": "Невідомий спосіб сортування"}` |
| `?per_page=500` | `400 {"error": "Параметр per_page може бути не більше 100."}` |

### `GET /api/products/export`

Ті самі фільтри й сортування, що в списку (`search`, `category`, `sort`, `min_price`, `max_price`, `in_stock`, `ids`), плюс `format=csv` (за замовчуванням) або `format=json`. Відповідь завантажується як файл `kubyk-products-РРРРММДД-ГГХХ.csv|json`.

```bash
curl -OJ "http://185.208.206.28:8899/api/products/export?format=csv&category=Сімейні"
```

```
HTTP/1.1 200 OK
Content-Type: text/csv; charset=utf-8
Content-Disposition: attachment; filename="kubyk-products-20261217-0214.csv"

Номер;Назва;Категорія;Ціна, грн;Гравців;В наявності;Оцінка;Відгуків;Опис
1;Каркасон;Сімейні;1150;2–5;так;4,5;2;Викладайте плитки, будуйте міста й дороги середньовічної Франції.
```

CSV підготовлено саме для Excel з українськими регіональними налаштуваннями:

- **BOM** на початку файлу — кирилиця відкривається без «кракозябрів»;
- роздільник **`;`** — кожне поле потрапляє у свою колонку;
- **десяткова кома** (`4,5`, `1150,5`) — Excel читає числа як числа;
- `так`/`ні` замість `true`/`false`, порожня комірка замість `null`;
- **захист від CSV-ін'єкції**: значення, що починається з `=`, `+`, `-`, `@`, табуляції чи `\r`, отримує префікс `'` — Excel не виконає його як формулу.

`?format=xml` → `400 {"error": "Формат має бути csv або json"}`.

### `GET /api/products/{id}`

```bash
curl -i http://185.208.206.28:8899/api/products/1
```

```json
{
  "id": 1,
  "name": "Каркасон",
  "price": 1150.0,
  "category": "Сімейні",
  "players": "2–5",
  "description": "Викладайте плитки, будуйте міста й дороги середньовічної Франції.",
  "in_stock": true,
  "created_at": "2026-12-17 02:14:19",
  "updated_at": "2026-12-17 02:14:19",
  "rating": 4.5,
  "reviews_count": 2
}
```

Немає товару → `404 {"error": "Товар не знайдено"}`.

### `POST /api/products`

```bash
curl -i -X POST http://185.208.206.28:8899/api/products \
  -H "Content-Type: application/json" \
  -d '{"name": "Азул", "price": 1290, "category": "Сімейні", "players": "2–4",
       "description": "Викладайте візерунки з плиток.", "in_stock": true}'
```

```
HTTP/1.1 201 CREATED
Location: /api/products/7
```

```json
{
  "id": 7,
  "name": "Азул",
  "price": 1290.0,
  "category": "Сімейні",
  "players": "2–4",
  "description": "Викладайте візерунки з плиток.",
  "in_stock": true,
  "created_at": "2026-12-17 02:14:26",
  "updated_at": "2026-12-17 02:14:26",
  "rating": null,
  "reviews_count": 0
}
```

Помилки валідації повертаються **для всіх полів одразу**, щоб форма показала їх біля кожного поля:

```jsonc
// POST {"name": "А", "price": -5, "category": "Шахи", "in_stock": "так"}  →  400
{
  "error": "Назва має містити щонайменше 2 символи.",
  "fields": {
    "name": "Назва має містити щонайменше 2 символи.",
    "price": "Ціна має бути від 0 до 100000 грн.",
    "category": "Оберіть категорію зі списку.",
    "in_stock": "Поле in_stock має бути true або false."
  }
}
```

Тіло не JSON-об'єкт (порожнє, масив, текст) → `400 {"error": "Тіло запиту має бути JSON-об'єктом.", "fields": {"_": "…"}}`.

### `PUT /api/products/{id}`

Повне оновлення: передаються ті самі поля, що й у `POST` (правила ті самі). `updated_at` оновлюється, `created_at` — ні.

```bash
curl -X PUT http://185.208.206.28:8899/api/products/7 \
  -H "Content-Type: application/json" \
  -d '{"name": "Азул", "price": 1190, "category": "Сімейні", "players": "2–4",
       "description": "Нова ціна.", "in_stock": false}'
```

`200` і оновлений товар (`"price": 1190.0, "in_stock": false`). Немає товару → `404`, неправильні дані → `400` з `fields`.

### `DELETE /api/products/{id}`

```bash
curl -i -X DELETE http://185.208.206.28:8899/api/products/7
```

`204 No Content` без тіла. Відгуки товару видаляє сама база (`ON DELETE CASCADE`). Повторне видалення → `404`.

---

## Відгуки

### `GET /api/products/{id}/reviews`

```json
[
  {"id": 2, "product_id": 1, "author": "Максим", "rating": 4,
   "text": "Добре, але хочеться доповнень.", "created_at": "2026-12-17 02:14:26"},
  {"id": 1, "product_id": 1, "author": "Оксана", "rating": 5,
   "text": "Граємо всією родиною щовихідних.", "created_at": "2026-12-17 02:14:26"}
]
```

### `POST /api/products/{id}/reviews`

Відповідь містить і новий відгук, і товар **з уже перерахованою** середньою оцінкою — клієнту не потрібен ще один запит, щоб оновити картку.

```bash
curl -X POST http://185.208.206.28:8899/api/products/1/reviews \
  -H "Content-Type: application/json" \
  -d '{"author": "Ілля", "rating": 5, "text": "Чудова гра!"}'
```

```jsonc
// 201 Created, Location: /api/products/1/reviews
{
  "review": {"id": 7, "product_id": 1, "author": "Ілля", "rating": 5,
             "text": "Чудова гра!", "created_at": "2026-12-17 02:14:26"},
  "product": {"id": 1, "name": "Каркасон", "rating": 4.7, "reviews_count": 3, "...": "інші поля товару"}
}
```

```jsonc
// POST {"author": "І", "rating": 7}  →  400
{
  "error": "Вкажіть ім'я (щонайменше 2 символи).",
  "fields": {
    "author": "Вкажіть ім'я (щонайменше 2 символи).",
    "rating": "Оцінка — ціле число від 1 до 5."
  }
}
```

---

## Помилки

| Код | Коли | Тіло |
|-----|------|------|
| 400 | неправильні дані або параметри | `{"error": "…", "fields": {…}}` (fields — лише для форм) |
| 404 | немає товару або адреси | `{"error": "Товар не знайдено"}` / `{"error": "Ресурс не знайдено"}` |
| 405 | метод не підтримується (`PATCH /api/products/1`) | `{"error": "Метод не дозволений для цієї адреси"}` |
| 429 | забагато змін за хвилину | `{"error": "Забагато змін за хвилину. Спробуйте через N с."}` + `Retry-After` |
| 500 | внутрішня помилка | `{"error": "Внутрішня помилка сервера. Спробуйте пізніше."}` — подробиці лише в лозі |

Для звичайних сторінок сайту (не `/api/`) ті самі коди показуються HTML-сторінкою `templates/error.html`.

## Обмеження частоти (429)

Захищає від спаму і випадкових циклів у клієнті; **читання (GET) не обмежується**.

| Рівень | Ліміт | Де налаштовується |
|--------|-------|-------------------|
| Flask (`rate_limit.py`) | 60 змін за хвилину з IP, фіксоване вікно | `RATE_LIMIT_WRITES` (0 — вимкнено) |
| nginx (лише на сервері / в Docker) | 30 змін за хвилину з IP + сплеск 10 без затримки | `limit_req_zone` у `deploy/vps/nginx-kubyk.conf`, `nginx/nginx.conf` |

```
HTTP/1.1 429 TOO MANY REQUESTS
Retry-After: 37

{"error": "Забагато змін за хвилину. Спробуйте через 37 с."}
```

За nginx справжню адресу клієнта Flask бере з `X-Forwarded-For` (`PROXY_FIX=1`); nginx перезаписує цей заголовок, тож клієнт не може підробити свою адресу.

## Кешування (ETag і 304)

`GET /api/products`, `/api/products/{id}` і `/api/stats` повертають `ETag` — хеш вмісту відповіді. Браузер (або клієнт) надсилає його в `If-None-Match`, і якщо дані не змінилися, сервер відповідає `304 Not Modified` **без тіла**:

```bash
curl -i -H 'If-None-Match: "ab357c431da61e4bd84a4378febda497a5e19d65"' http://185.208.206.28:8899/api/products/1
# HTTP/1.1 304 NOT MODIFIED
```

`Cache-Control: no-cache` означає «зберігати можна, але щоразу перепитувати»: після будь-якої зміни ETag інший, і клієнт одразу отримує нові дані.

## Поради для curl у Windows

- У PowerShell пишіть `curl.exe`, а не `curl` (інакше викличеться `Invoke-WebRequest`).
- Адреси з `&` беріть у лапки.
- Кирилицю в тілі запиту передавайте з файлу в UTF-8 — у аргументі командного рядка Windows вона може зіпсуватися, і сервер відповість `400`:

```powershell
curl.exe -X POST http://185.208.206.28:8899/api/products -H "Content-Type: application/json" --data-binary "@product.json"
```
