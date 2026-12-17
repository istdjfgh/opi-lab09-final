"""Робота з базою даних SQLite: підключення, схема і функції доступу до даних.

З'єднання створюється один раз на запит, зберігається в `g`
і закривається автоматично (див. `close_db`, реєструється в app.py).
Усі SQL-запити параметризовані (`?`), тому SQL-ін'єкції неможливі.
"""
import sqlite3
import time
from datetime import datetime

from flask import current_app, g

from text_utils import LIKE_ESCAPE, like_pattern, uk_collate, uk_lower

# Категорії товарів. Список віддається клієнту через GET /api/meta,
# тому фронтенд не дублює його у своєму коді.
CATEGORIES = ['Стратегії', 'Сімейні', 'Вечірки', 'Кооперативні', 'Карткові', 'Дитячі']

# Дозволені варіанти сортування: ключ із запиту -> безпечний фрагмент SQL.
# Значення з запиту ніколи не підставляється в SQL напряму.
SORT_OPTIONS = {
    'newest': 'p.id DESC',
    'oldest': 'p.id ASC',
    'name': 'p.name COLLATE UK ASC, p.id DESC',
    'price_asc': 'p.price ASC, p.id DESC',
    'price_desc': 'p.price DESC, p.id DESC',
    'rating': 'rating IS NULL ASC, rating DESC, reviews_count DESC, p.id DESC',
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    price       REAL    NOT NULL CHECK (price >= 0),
    category    TEXT    NOT NULL,
    players     TEXT    NOT NULL DEFAULT '',
    description TEXT    NOT NULL DEFAULT '',
    in_stock    INTEGER NOT NULL DEFAULT 1 CHECK (in_stock IN (0, 1)),
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id  INTEGER NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    author      TEXT    NOT NULL,
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    text        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL
);

-- Індекси під фільтри каталогу і вибірку відгуків одного товару
CREATE INDEX IF NOT EXISTS idx_products_category ON products (category);
CREATE INDEX IF NOT EXISTS idx_products_price ON products (price);
CREATE INDEX IF NOT EXISTS idx_reviews_product ON reviews (product_id);
"""

PRODUCT_FIELDS = ('name', 'price', 'category', 'players', 'description', 'in_stock')

WAL_RETRIES = 50        # спроб увімкнути WAL на новій базі (разом до ~5 с)
WAL_RETRY_DELAY = 0.1   # секунд між спробами

# Товар разом із середньою оцінкою і кількістю відгуків
PRODUCT_SELECT = """
SELECT p.*, ROUND(AVG(r.rating), 1) AS rating, COUNT(r.id) AS reviews_count
FROM products AS p
LEFT JOIN reviews AS r ON r.product_id = p.id
"""


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


# ---------------------------------------------------------------- з'єднання

def connect(path, timeout=5):
    """З'єднання з усім, що потрібно запитам: Row, зовнішні ключі, uk_lower(), COLLATE UK."""
    # timeout: якщо інший процес (gunicorn-воркер, backup) саме пише, чекаємо до 5 с, а не падаємо
    db = sqlite3.connect(path, timeout=timeout)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')  # у SQLite вимкнено за замовчуванням; потрібно для CASCADE
    db.create_function('uk_lower', 1, uk_lower, deterministic=True)
    db.create_collation('UK', uk_collate)
    return db


def get_db():
    """Повертає з'єднання для поточного запиту (створює, якщо його ще немає)."""
    if 'db' not in g:
        g.db = connect(current_app.config['DATABASE'])
    return g.db


def close_db(exception=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def enable_wal(db, retries=WAL_RETRIES, delay=WAL_RETRY_DELAY, sleep=time.sleep):
    """Вмикає WAL-журнал і повертає назву режиму ('wal').

    Коли кілька воркерів gunicorn одночасно відкривають НОВУ базу, SQLite частині з них
    одразу (busy timeout тут не діє) відповідає «database is locked» — тоді пробуємо ще раз.
    """
    attempt = 1
    while True:
        try:
            return db.execute('PRAGMA journal_mode=WAL').fetchone()[0]
        except sqlite3.OperationalError as exc:
            if 'locked' not in str(exc) or attempt >= retries:
                raise
        attempt += 1
        sleep(delay)


def init_db():
    """Створює таблиці й індекси, якщо їх ще немає. Безпечно викликати повторно.

    WAL-журнал: читання не блокуються записом, а резервна копія (scripts/backup_db.py)
    знімається, поки застосунок працює. Режим зберігається у файлі бази.
    """
    db = get_db()
    enable_wal(db)
    db.executescript(SCHEMA)


def row_to_dict(row):
    """Рядок БД -> словник для JSON (in_stock як справжній bool)."""
    product = dict(row)
    product['in_stock'] = bool(product['in_stock'])
    return product


# ------------------------------------------------------------------- товари

def _where(filters):
    """WHERE-частина і параметри для фільтрів каталогу. Ключі filters — див. routes/api.py."""
    clauses, params = [], []
    if filters.get('search'):
        clauses.append(f"(uk_lower(p.name) LIKE ? ESCAPE '{LIKE_ESCAPE}' "
                       f"OR uk_lower(p.description) LIKE ? ESCAPE '{LIKE_ESCAPE}')")
        pattern = like_pattern(filters['search'])
        params += [pattern, pattern]
    if filters.get('category'):
        clauses.append('p.category = ?')
        params.append(filters['category'])
    if filters.get('min_price') is not None:
        clauses.append('p.price >= ?')
        params.append(filters['min_price'])
    if filters.get('max_price') is not None:
        clauses.append('p.price <= ?')
        params.append(filters['max_price'])
    if filters.get('in_stock'):
        clauses.append('p.in_stock = 1')
    if filters.get('ids') is not None:
        ids = list(filters['ids'])
        clauses.append(f"p.id IN ({', '.join('?' * len(ids)) or 'NULL'})")
        params += ids
    return (' WHERE ' + ' AND '.join(clauses)) if clauses else '', params


def list_products(search='', category='', sort='newest', *, limit=None, offset=0, **filters):
    """Список товарів з пошуком, фільтрами, сортуванням і (необов'язково) сторінками."""
    where, params = _where({'search': search, 'category': category, **filters})
    sql = (PRODUCT_SELECT + where + ' GROUP BY p.id ORDER BY '
           + SORT_OPTIONS.get(sort, SORT_OPTIONS['newest']))
    if limit is not None:
        sql += ' LIMIT ? OFFSET ?'
        params += [limit, offset]
    return [row_to_dict(row) for row in get_db().execute(sql, params).fetchall()]


def count_products(search='', category='', **filters):
    """Скільки товарів відповідає фільтрам (для пагінації, заголовок X-Total-Count)."""
    where, params = _where({'search': search, 'category': category, **filters})
    return get_db().execute('SELECT COUNT(*) FROM products AS p' + where, params).fetchone()[0]


def get_product(product_id):
    row = get_db().execute(PRODUCT_SELECT + ' WHERE p.id = ? GROUP BY p.id', (product_id,)).fetchone()
    return row_to_dict(row) if row else None


def insert_product(db, data):
    """INSERT товару без commit — для транзакції з кількох записів (seed_data.py). Повертає id."""
    stamp = now()
    cur = db.execute(
        'INSERT INTO products (name, price, category, players, description, in_stock, '
        'created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (*(data[field] for field in PRODUCT_FIELDS), stamp, stamp),
    )
    return cur.lastrowid


def create_product(data):
    """Додає товар і повертає створений запис (з id і датами)."""
    db = get_db()
    with db:  # commit при успіху, rollback при помилці
        product_id = insert_product(db, data)
    return get_product(product_id)


def update_product(product_id, data):
    db = get_db()
    with db:
        db.execute(
            'UPDATE products SET name = ?, price = ?, category = ?, players = ?, '
            'description = ?, in_stock = ?, updated_at = ? WHERE id = ?',
            (*(data[field] for field in PRODUCT_FIELDS), now(), product_id),
        )
    return get_product(product_id)


def delete_product(product_id):
    """Видаляє товар; його відгуки видаляє база (ON DELETE CASCADE)."""
    db = get_db()
    with db:
        db.execute('DELETE FROM products WHERE id = ?', (product_id,))


# ------------------------------------------------------------------ відгуки

REVIEW_COLUMNS = 'id, product_id, author, rating, text, created_at'


def list_reviews(product_id):
    """Відгуки товару, нові першими."""
    rows = get_db().execute(f'SELECT {REVIEW_COLUMNS} FROM reviews WHERE product_id = ? ORDER BY id DESC',
                            (product_id,)).fetchall()
    return [dict(row) for row in rows]


def insert_review(db, product_id, data):
    """INSERT відгуку без commit (як insert_product). Повертає id."""
    cur = db.execute(
        'INSERT INTO reviews (product_id, author, rating, text, created_at) VALUES (?, ?, ?, ?, ?)',
        (product_id, data['author'], data['rating'], data['text'], now()),
    )
    return cur.lastrowid


def create_review(product_id, data):
    """Додає відгук і повертає його."""
    db = get_db()
    with db:
        review_id = insert_review(db, product_id, data)
    return dict(db.execute(f'SELECT {REVIEW_COLUMNS} FROM reviews WHERE id = ?', (review_id,)).fetchone())
