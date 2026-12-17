"""Unit тести чистої функції stats.compute_stats (без бази даних і Flask)."""
import pytest

from stats import compute_stats

pytestmark = pytest.mark.unit


def item(price, category='Сімейні', in_stock=True):
    return {'price': price, 'category': category, 'in_stock': in_stock}


def test_empty_catalog_has_zero_counts_and_no_prices():
    # Act
    result = compute_stats([])
    # Assert: для порожнього каталогу немає «середньої ціни 0»
    assert result == {
        'total': 0, 'in_stock': 0, 'out_of_stock': 0,
        'min_price': None, 'max_price': None, 'avg_price': None,
        'stock_value': 0, 'by_category': {},
        'reviews_total': 0, 'rated_products': 0, 'avg_rating': None, 'top_rated': None,
    }


def test_counts_and_prices_for_mixed_catalog():
    # Arrange
    products = [item(100), item(300, 'Стратегії', in_stock=False), item(200, 'Сімейні')]
    # Act
    result = compute_stats(products)
    # Assert
    assert (result['total'], result['in_stock'], result['out_of_stock']) == (3, 2, 1)
    assert (result['min_price'], result['max_price'], result['avg_price']) == (100, 300, 200)


def test_stock_value_counts_only_items_in_stock():
    # Arrange
    products = [item(1150.5), item(2350, in_stock=False), item(420.25)]
    # Act
    result = compute_stats(products)
    # Assert
    assert result['stock_value'] == 1570.75


def test_categories_are_counted_and_sorted_by_name():
    # Arrange
    products = [item(1, 'Стратегії'), item(2, 'Вечірки'), item(3, 'Стратегії')]
    # Act
    result = compute_stats(products)
    # Assert
    assert list(result['by_category'].items()) == [('Вечірки', 1), ('Стратегії', 2)]


@pytest.mark.parametrize('prices, expected_avg', [
    ([10], 10),
    ([0, 0], 0),                     # безкоштовні ігри не ламають середнє
    ([1, 2], 1.5),
    ([0.1, 0.2], 0.15),              # округлення до копійок
    ([1, 1, 2], 1.33),
    ([100000, 100000], 100000),      # максимальні ціни
])
def test_average_price_is_rounded_to_two_decimals(prices, expected_avg):
    # Act
    result = compute_stats([item(p) for p in prices])
    # Assert
    assert result['avg_price'] == expected_avg


def test_input_list_is_not_modified():
    # Arrange
    products = [item(100), item(200)]
    snapshot = [dict(p) for p in products]
    # Act
    compute_stats(products)
    # Assert: функція не має побічних ефектів
    assert products == snapshot


def rated(product_id, rating, reviews_count, name='Гра'):
    return {**item(100), 'id': product_id, 'name': name, 'rating': rating, 'reviews_count': reviews_count}


def test_rating_stats_ignore_products_without_reviews():
    # Arrange: один товар без відгуків (rating = None, як повертає LEFT JOIN)
    products = [rated(1, 4.0, 2), rated(2, 5.0, 1), rated(3, None, 0)]
    # Act
    result = compute_stats(products)
    # Assert
    assert result['reviews_total'] == 3
    assert result['rated_products'] == 2
    assert result['avg_rating'] == 4.5


def test_top_rated_prefers_more_reviews_when_ratings_are_equal():
    # Arrange
    products = [rated(1, 5.0, 1, 'Один відгук'), rated(2, 5.0, 7, 'Сім відгуків'), rated(3, 4.9, 30)]
    # Act
    top = compute_stats(products)['top_rated']
    # Assert
    assert top == {'id': 2, 'name': 'Сім відгуків', 'rating': 5.0}


def test_categories_follow_ukrainian_alphabet():
    # Регресія: sorted() за кодами Unicode ставив «Стратегії» перед «Сімейні» (т < і в Unicode, але і < т в абетці)
    products = [item(1, 'Стратегії'), item(1, 'Сімейні'), item(1, 'Ігри слів'), item(1, 'Дитячі')]
    assert list(compute_stats(products)['by_category']) == ['Дитячі', 'Ігри слів', 'Сімейні', 'Стратегії']
