"""Integration тести GET /api/stats: маршрут + база даних + функція compute_stats разом."""
import pytest

from factories import make_product

pytestmark = pytest.mark.integration


def test_stats_for_empty_database(client):
    # Act
    response = client.get('/api/stats')
    # Assert
    assert response.status_code == 200
    assert response.get_json()['total'] == 0
    assert response.get_json()['avg_price'] is None


def test_stats_reflect_products_in_database(client, catalog):
    # Act
    body = client.get('/api/stats').get_json()
    # Assert
    assert (body['total'], body['in_stock'], body['out_of_stock']) == (3, 2, 1)
    assert (body['min_price'], body['max_price']) == (1150, 2350)
    assert body['stock_value'] == 2640
    assert body['by_category'] == {'Кооперативні': 1, 'Сімейні': 1, 'Стратегії': 1}


def test_stats_change_after_delete(client, catalog):
    # Arrange
    expensive = max(catalog, key=lambda p: p['price'])
    # Act
    client.delete(f'/api/products/{expensive["id"]}')
    body = client.get('/api/stats').get_json()
    # Assert
    assert body['total'] == 2
    assert body['max_price'] == 1490


def test_stats_after_update_of_stock_flag(client, product):
    # Act
    client.put(f'/api/products/{product["id"]}', json=make_product(in_stock=False))
    body = client.get('/api/stats').get_json()
    # Assert
    assert (body['in_stock'], body['out_of_stock'], body['stock_value']) == (0, 1, 0)
