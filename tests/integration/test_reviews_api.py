"""Integration тести відгуків: /api/products/<id>/reviews і середня оцінка в товарі."""
import pytest

import models
from app import create_app
from factories import make_product

pytestmark = pytest.mark.integration


def review(client, product_id, rating, author='Оксана', text='Гра супер'):
    return client.post(f'/api/products/{product_id}/reviews',
                       json={'author': author, 'rating': rating, 'text': text})


def test_new_product_has_no_rating(product):
    assert (product['rating'], product['reviews_count']) == (None, 0)


def test_create_review_returns_201_and_updated_product(client, product):
    # Act
    response = review(client, product['id'], 4)
    # Assert
    assert response.status_code == 201
    body = response.get_json()
    assert body['review']['author'] == 'Оксана'
    assert body['review']['product_id'] == product['id']
    assert (body['product']['rating'], body['product']['reviews_count']) == (4, 1)
    assert response.headers['Location'].endswith(f"/api/products/{product['id']}/reviews")


def test_average_rating_is_rounded_to_one_decimal(client, product):
    for rating in (5, 4, 4):
        review(client, product['id'], rating)
    assert client.get(f"/api/products/{product['id']}").get_json()['rating'] == 4.3


def test_reviews_listed_newest_first(client, product):
    review(client, product['id'], 3, author='Перший')
    review(client, product['id'], 5, author='Другий')
    authors = [item['author'] for item in client.get(f"/api/products/{product['id']}/reviews").get_json()]
    assert authors == ['Другий', 'Перший']


def test_invalid_review_gives_field_errors(client, product):
    response = review(client, product['id'], 9, author='')
    assert response.status_code == 400
    assert set(response.get_json()['fields']) == {'author', 'rating'}


@pytest.mark.parametrize('method', ['get', 'post'])
def test_reviews_of_missing_product_give_404(client, method):
    response = getattr(client, method)('/api/products/999/reviews', json={'author': 'Ян', 'rating': 5})
    assert response.status_code == 404


def test_deleting_product_deletes_its_reviews(client, app, product):
    # Arrange
    review(client, product['id'], 5)
    # Act
    client.delete(f"/api/products/{product['id']}")
    # Assert: ON DELETE CASCADE прибрав відгук з бази
    with app.app_context():
        count = models.get_db().execute('SELECT COUNT(*) FROM reviews').fetchone()[0]
    assert count == 0


def test_sort_by_rating_puts_unrated_last(client):
    # Arrange
    ids = {name: client.post('/api/products', json=make_product(name=name)).get_json()['id']
           for name in ('Без оцінки', 'Середня', 'Найкраща')}
    review(client, ids['Середня'], 3)
    review(client, ids['Найкраща'], 5)
    # Act
    order = [item['name'] for item in client.get('/api/products?sort=rating').get_json()]
    # Assert
    assert order == ['Найкраща', 'Середня', 'Без оцінки']


def test_stats_include_reviews(client, product):
    review(client, product['id'], 5)
    review(client, product['id'], 3)
    body = client.get('/api/stats').get_json()
    assert (body['reviews_total'], body['avg_rating']) == (2, 4.0)
    assert body['top_rated']['id'] == product['id']


def test_seed_demo_fills_empty_database_once(tmp_path):
    # Arrange
    config = {'TESTING': True, 'DATABASE': str(tmp_path / 'demo.sqlite'), 'SEED_DEMO': True}
    # Act: два запуски поспіль (як перезапуск сервера на хостингу)
    client = create_app(config).test_client()
    create_app(config)
    # Assert: каталог і відгуки є, а повторний запуск нічого не дублює
    assert len(client.get('/api/products').get_json()) == 6
    assert client.get('/api/stats').get_json()['reviews_total'] == 6


def test_seed_cli_fills_database_once(tmp_path, monkeypatch, capsys):
    # Arrange: python seed_data.py працює з базою з DATABASE_PATH
    import seed_data
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'cli.sqlite'))
    # Act
    seed_data.seed()
    first = capsys.readouterr().out
    seed_data.seed()
    second = capsys.readouterr().out
    # Assert
    assert first.strip() == f'Додано товарів: {len(seed_data.PRODUCTS)}'
    assert 'пропускаю' in second
