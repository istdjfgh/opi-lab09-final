"""REST API магазину настільних ігор «Кубик» (JSON).

| Метод  | Адреса                          | Призначення                                   |
|--------|---------------------------------|-----------------------------------------------|
| GET    | /api/health                     | перевірка, що сервер працює                   |
| GET    | /api/meta                       | категорії, сортування, обмеження             |
| GET    | /api/stats                      | статистика каталогу                           |
| GET    | /api/products                   | список з фільтрами і сторінками (див. нижче)  |
| GET    | /api/products/export            | вивантаження CSV (Excel) або JSON             |
| GET    | /api/products/<id>              | один товар                                    |
| POST   | /api/products                   | створити товар                                |
| PUT    | /api/products/<id>              | повністю оновити товар                        |
| DELETE | /api/products/<id>              | видалити товар (разом із відгуками)           |
| GET    | /api/products/<id>/reviews      | відгуки товару                                |
| POST   | /api/products/<id>/reviews      | додати відгук з оцінкою 1–5                   |

Параметри списку: search, category, sort, min_price, max_price, in_stock=1,
ids=1,2,3 (обране), page і per_page (тоді загальна кількість — у заголовку X-Total-Count).
Усі помилки мають один формат: {"error": "текст", "fields": {поле: текст}}.
"""
import csv
import io
import json
from datetime import datetime

from flask import Blueprint, Response, jsonify, request, url_for

import models
from stats import compute_stats
from validation import LIMITS, FilterError, parse_list_args, parse_page_args, validate_product, validate_review

api_bp = Blueprint('api', __name__, url_prefix='/api')

SORT_LABELS = {
    'newest': 'Спочатку нові',
    'oldest': 'Спочатку старі',
    'name': 'За назвою (А–Я)',
    'price_asc': 'Спочатку дешевші',
    'price_desc': 'Спочатку дорожчі',
    'rating': 'Найкраще оцінені',
}

EXPORT_COLUMNS = [
    ('id', 'Номер'), ('name', 'Назва'), ('category', 'Категорія'), ('price', 'Ціна, грн'),
    ('players', 'Гравців'), ('in_stock', 'В наявності'), ('rating', 'Оцінка'),
    ('reviews_count', 'Відгуків'), ('description', 'Опис'),
]
UTF8_BOM = '\ufeff'
# Комірку CSV, що починається з цих символів, Excel виконає як формулу (CSV injection)
FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')
PAGE_HEADERS = 'X-Total-Count, X-Page, X-Per-Page, ETag'


def error(message, status, fields=None):
    """Єдиний формат помилки для всього API."""
    body = {'error': message}
    if fields:
        body['fields'] = fields
    return jsonify(body), status


def invalid(errors):
    """400 з першою помилкою в `error` і всіма помилками полів у `fields`."""
    return error(next(iter(errors.values())), 400, errors)


def cacheable(response):
    """ETag за вмістом: повторний запит з If-None-Match отримає 304 без тіла."""
    response.add_etag()
    response.headers['Cache-Control'] = 'no-cache'  # кешувати можна, але щоразу перепитувати
    return response.make_conditional(request)


# ------------------------------------------------------------------ службові

@api_bp.get('/health')
def health():
    return jsonify({'status': 'ok', 'time': models.now()}), 200


@api_bp.get('/meta')
def meta():
    return jsonify({
        'categories': models.CATEGORIES,
        'sort_options': [{'value': key, 'label': label} for key, label in SORT_LABELS.items()],
        'limits': LIMITS,
    }), 200


@api_bp.get('/stats')
def stats():
    """Підсумки каталогу (кількість, наявність, ціни, категорії, оцінки) — див. stats.compute_stats."""
    return cacheable(jsonify(compute_stats(models.list_products())))


# -------------------------------------------------------------------- товари

@api_bp.get('/products')
def list_products():
    try:
        filters = parse_list_args(request.args, models.CATEGORIES, models.SORT_OPTIONS)
        page, per_page = parse_page_args(request.args)
    except FilterError as exc:
        return error(str(exc), 400)

    if page is None:
        return cacheable(jsonify(models.list_products(**filters)))

    where_filters = {key: value for key, value in filters.items() if key != 'sort'}
    total = models.count_products(**where_filters)
    items = models.list_products(**filters, limit=per_page, offset=(page - 1) * per_page)
    response = jsonify(items)
    response.headers['X-Total-Count'] = str(total)
    response.headers['X-Page'] = str(page)
    response.headers['X-Per-Page'] = str(per_page)
    # без цього fetch() з іншого origin не побачить власні заголовки
    response.headers['Access-Control-Expose-Headers'] = PAGE_HEADERS
    return cacheable(response)


@api_bp.get('/products/export')
def export_products():
    """Ті самі фільтри, що й у списку; ?format=csv (за замовчуванням) або json."""
    try:
        filters = parse_list_args(request.args, models.CATEGORIES, models.SORT_OPTIONS)
    except FilterError as exc:
        return error(str(exc), 400)
    file_format = request.args.get('format', 'csv')
    if file_format not in ('csv', 'json'):
        return error('Формат має бути csv або json', 400)

    products = models.list_products(**filters)
    stamp = datetime.now().strftime('%Y%m%d-%H%M')
    if file_format == 'json':
        body, mimetype = json.dumps(products, ensure_ascii=False, indent=2), 'application/json'
    else:
        body, mimetype = products_to_csv(products), 'text/csv'
    return Response(body, mimetype=mimetype, headers={
        'Content-Disposition': f'attachment; filename="kubyk-products-{stamp}.{file_format}"',
    })


def csv_cell(value):
    """Значення для CSV: так/ні замість bool, кома в числах, порожньо замість None, захист від формул."""
    if isinstance(value, bool):
        return 'так' if value else 'ні'
    if value is None:
        return ''
    if isinstance(value, float):
        # Excel з українськими регіональними налаштуваннями чекає десяткову кому: 1150,00
        return f'{value:.2f}'.rstrip('0').rstrip('.').replace('.', ',')
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def products_to_csv(products):
    """CSV для Excel: BOM (щоб кирилиця відкрилася без «кракозябрів») і роздільник «;»."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';', lineterminator='\r\n')
    writer.writerow([title for _, title in EXPORT_COLUMNS])
    for product in products:
        writer.writerow([csv_cell(product[key]) for key, _ in EXPORT_COLUMNS])
    return UTF8_BOM + out.getvalue()


@api_bp.get('/products/<int:product_id>')
def get_product(product_id):
    product = models.get_product(product_id)
    if product is None:
        return error('Товар не знайдено', 404)
    return cacheable(jsonify(product))


@api_bp.post('/products')
def create_product():
    data, errors = validate_product(request.get_json(silent=True))
    if errors:
        return invalid(errors)

    product = models.create_product(data)
    location = url_for('api.get_product', product_id=product['id'])
    return jsonify(product), 201, {'Location': location}


@api_bp.put('/products/<int:product_id>')
def update_product(product_id):
    if models.get_product(product_id) is None:
        return error('Товар не знайдено', 404)

    data, errors = validate_product(request.get_json(silent=True))
    if errors:
        return invalid(errors)

    return jsonify(models.update_product(product_id, data)), 200


@api_bp.delete('/products/<int:product_id>')
def delete_product(product_id):
    if models.get_product(product_id) is None:
        return error('Товар не знайдено', 404)
    models.delete_product(product_id)
    return '', 204


# ------------------------------------------------------------------- відгуки

@api_bp.get('/products/<int:product_id>/reviews')
def list_reviews(product_id):
    if models.get_product(product_id) is None:
        return error('Товар не знайдено', 404)
    return jsonify(models.list_reviews(product_id)), 200


@api_bp.post('/products/<int:product_id>/reviews')
def create_review(product_id):
    """201: новий відгук і товар з уже перерахованою середньою оцінкою."""
    if models.get_product(product_id) is None:
        return error('Товар не знайдено', 404)

    data, errors = validate_review(request.get_json(silent=True))
    if errors:
        return invalid(errors)

    review = models.create_review(product_id, data)
    location = url_for('api.list_reviews', product_id=product_id)
    return jsonify({'review': review, 'product': models.get_product(product_id)}), 201, {'Location': location}
