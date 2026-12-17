"""Перевірка JSON товару, що приходить у POST/PUT запитах.

Ті самі обмеження (LIMITS) сервер віддає клієнту через GET /api/meta,
тому валідація у браузері і на сервері завжди збігається.
Помилки повертаються словником {поле: текст}, щоб фронтенд
міг показати повідомлення біля конкретного поля форми.
"""
from models import CATEGORIES

LIMITS = {
    'name_min': 2,
    'name_max': 80,
    'price_min': 0,
    'price_max': 100000,
    'players_max': 20,
    'description_max': 500,
    'author_min': 2,
    'author_max': 40,
    'review_max': 500,
    'rating_min': 1,
    'rating_max': 5,
    'per_page_max': 100,
    'ids_max': 100,
    'search_max': 80,
}


def _is_number(value):
    # bool у Python — підклас int, тому True/False явно відкидаємо
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_name(value):
    if not isinstance(value, str) or not value.strip():
        return 'Вкажіть назву гри.'
    length = len(value.strip())
    if length < LIMITS['name_min']:
        return f'Назва має містити щонайменше {LIMITS["name_min"]} символи.'
    if length > LIMITS['name_max']:
        return f'Назва може містити не більше {LIMITS["name_max"]} символів.'
    return None


def _check_price(value):
    if not _is_number(value):
        return 'Ціна має бути числом.'
    if not LIMITS['price_min'] <= value <= LIMITS['price_max']:
        return f'Ціна має бути від {LIMITS["price_min"]} до {LIMITS["price_max"]} грн.'
    return None


def _check_category(value):
    if value not in CATEGORIES:
        return 'Оберіть категорію зі списку.'
    return None


def _check_text(value, limit, label):
    if not isinstance(value, str):
        return f'Поле «{label}» має бути рядком.'
    if len(value.strip()) > limit:
        return f'Поле «{label}» може містити не більше {limit} символів.'
    return None


def validate_product(data):
    """Повертає (очищені дані, словник помилок). Якщо помилок немає — словник порожній."""
    if not isinstance(data, dict):
        return None, {'_': 'Тіло запиту має бути JSON-об\'єктом.'}

    players = data.get('players', '')
    description = data.get('description', '')
    in_stock = data.get('in_stock', True)

    errors = {
        'name': _check_name(data.get('name')),
        'price': _check_price(data.get('price')),
        'category': _check_category(data.get('category')),
        'players': _check_text(players, LIMITS['players_max'], 'Кількість гравців'),
        'description': _check_text(description, LIMITS['description_max'], 'Опис'),
        'in_stock': None if isinstance(in_stock, bool) else 'Поле in_stock має бути true або false.',
    }
    errors = {field: text for field, text in errors.items() if text}
    if errors:
        return None, errors

    clean = {
        'name': data['name'].strip(),
        'price': round(float(data['price']), 2),
        'category': data['category'],
        'players': players.strip(),
        'description': description.strip(),
        'in_stock': in_stock,
    }
    return clean, {}


# ------------------------------------------------------------------ відгуки

def validate_review(data):
    """Відгук: {author, rating 1–5, text}. Повертає (очищені дані, помилки) як validate_product."""
    if not isinstance(data, dict):
        return None, {'_': 'Тіло запиту має бути JSON-об\'єктом.'}

    author = data.get('author')
    rating = data.get('rating')
    text = data.get('text', '')

    errors = {}
    if not isinstance(author, str) or len(author.strip()) < LIMITS['author_min']:
        errors['author'] = f'Вкажіть ім\'я (щонайменше {LIMITS["author_min"]} символи).'
    elif len(author.strip()) > LIMITS['author_max']:
        errors['author'] = f'Ім\'я може містити не більше {LIMITS["author_max"]} символів.'
    if not isinstance(rating, int) or isinstance(rating, bool) \
            or not LIMITS['rating_min'] <= rating <= LIMITS['rating_max']:
        errors['rating'] = f'Оцінка — ціле число від {LIMITS["rating_min"]} до {LIMITS["rating_max"]}.'
    text_error = _check_text(text, LIMITS['review_max'], 'Відгук')
    if text_error:
        errors['text'] = text_error
    if errors:
        return None, errors

    return {'author': author.strip(), 'rating': rating, 'text': text.strip()}, {}


# ------------------------------------------------- параметри списку товарів

class FilterError(ValueError):
    """Неправильний параметр рядка запиту (?min_price=abc тощо) -> 400."""


def _price_arg(args, name):
    raw = args.get(name, '').strip()
    if not raw:
        return None
    try:
        value = float(raw.replace(',', '.'))
    except ValueError:
        raise FilterError(f'Параметр {name} має бути числом.') from None
    if not LIMITS['price_min'] <= value <= LIMITS['price_max']:
        raise FilterError(f'Параметр {name} має бути від {LIMITS["price_min"]} до {LIMITS["price_max"]}.')
    return value


def _positive_int_arg(args, name, default, maximum=None):
    raw = args.get(name, '').strip()
    if not raw:
        return default
    if not raw.isdigit() or int(raw) < 1:
        raise FilterError(f'Параметр {name} має бути цілим числом від 1.')
    value = int(raw)
    if maximum is not None and value > maximum:
        raise FilterError(f'Параметр {name} може бути не більше {maximum}.')
    return value


def _ids_arg(args):
    raw = args.get('ids')
    if raw is None:
        return None
    parts = [part.strip() for part in raw.split(',') if part.strip()]
    if not all(part.isdigit() for part in parts):
        raise FilterError('Параметр ids — номери товарів через кому.')
    if len(parts) > LIMITS['ids_max']:
        raise FilterError(f'У ids може бути не більше {LIMITS["ids_max"]} номерів.')
    return sorted({int(part) for part in parts})


def parse_list_args(args, categories, sort_options):
    """Рядок запиту GET /api/products -> словник фільтрів для models.list_products.

    Кидає FilterError з текстом для користувача, якщо параметр неправильний.
    """
    category = args.get('category', '').strip()
    if category and category not in categories:
        raise FilterError('Невідома категорія')
    sort = args.get('sort', 'newest')
    if sort not in sort_options:
        raise FilterError('Невідомий спосіб сортування')

    min_price, max_price = _price_arg(args, 'min_price'), _price_arg(args, 'max_price')
    if min_price is not None and max_price is not None and min_price > max_price:
        raise FilterError('min_price не може бути більшим за max_price.')

    in_stock = args.get('in_stock', '').strip().lower()
    if in_stock not in ('', '0', '1', 'true', 'false'):
        raise FilterError('Параметр in_stock має бути 1 або 0.')

    return {
        'search': args.get('search', '').strip()[:LIMITS['search_max']],
        'category': category,
        'sort': sort,
        'min_price': min_price,
        'max_price': max_price,
        'in_stock': in_stock in ('1', 'true'),
        'ids': _ids_arg(args),
    }


def parse_page_args(args):
    """?page=&per_page= -> (page, per_page) або (None, None), якщо пагінацію не просили."""
    if 'page' not in args and 'per_page' not in args:
        return None, None
    page = _positive_int_arg(args, 'page', 1)
    per_page = _positive_int_arg(args, 'per_page', 12, LIMITS['per_page_max'])
    return page, per_page
