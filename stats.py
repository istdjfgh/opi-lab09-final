"""Статистика каталогу: чиста функція без бази даних і Flask.

Використовується в GET /api/stats. Через те, що функція отримує
звичайний список словників і повертає словник, її зручно покривати unit тестами.
"""
from text_utils import uk_sort_key


def compute_stats(products):
    """Підсумки каталогу: кількість, наявність, ціни та розподіл за категоріями.

    products — список словників з ключами 'price', 'category', 'in_stock'
    (і, якщо є відгуки, 'rating', 'reviews_count', 'id', 'name').
    Для порожнього каталогу ціни дорівнюють None, а не 0, щоб не вводити в оману.
    """
    total = len(products)
    in_stock = sum(1 for item in products if item['in_stock'])
    prices = [item['price'] for item in products]

    by_category = {}
    for item in products:
        by_category[item['category']] = by_category.get(item['category'], 0) + 1

    return {
        'total': total,
        'in_stock': in_stock,
        'out_of_stock': total - in_stock,
        'min_price': min(prices) if prices else None,
        'max_price': max(prices) if prices else None,
        'avg_price': round(sum(prices) / total, 2) if total else None,
        'stock_value': round(sum(item['price'] for item in products if item['in_stock']), 2),
        'by_category': dict(sorted(by_category.items(), key=lambda pair: uk_sort_key(pair[0]))),
        **rating_stats(products),
    }


def rating_stats(products):
    """Відгуки: скільки всього, середня оцінка оцінених товарів і найкращий товар.

    Ключі rating/reviews_count необов'язкові: без відгуків товар просто не враховується.
    """
    rated = [item for item in products if item.get('rating') is not None]
    best = max(rated, key=lambda item: (item['rating'], item.get('reviews_count', 0)), default=None)
    return {
        'reviews_total': sum(item.get('reviews_count', 0) for item in products),
        'rated_products': len(rated),
        'avg_rating': round(sum(item['rating'] for item in rated) / len(rated), 1) if rated else None,
        'top_rated': {'id': best['id'], 'name': best['name'], 'rating': best['rating']} if best else None,
    }
