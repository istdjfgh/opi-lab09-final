"""Integration тести нових можливостей каталогу (лаб. 09): фільтри, сторінки, ETag, експорт."""
import csv
import io

import pytest

from factories import make_product

pytestmark = pytest.mark.integration

BOM = '\ufeff'


def names(response):
    return [item['name'] for item in response.get_json()]


@pytest.fixture
def shelf(client):
    """Сім товарів з різними цінами, категоріями й наявністю, назви зі «складними» літерами."""
    items = [
        ('Якудза', 300, 'Карткові', True), ('Їжак у тумані', 450, 'Дитячі', True),
        ('Ґрунт', 900, 'Стратегії', False), ('Єнот-крадій', 150, 'Дитячі', True),
        ('Азул', 1200, 'Сімейні', True), ('Інтрига', 600, 'Вечірки', False),
        ('Бруно 100%', 800, 'Вечірки', True),
    ]
    return [client.post('/api/products', json=make_product(name=n, price=p, category=c, in_stock=s)).get_json()
            for n, p, c, s in items]


def test_search_is_case_insensitive_for_cyrillic(client, shelf):
    assert names(client.get('/api/products?search=ЇЖАК')) == ['Їжак у тумані']


def test_search_treats_percent_literally(client, shelf):
    assert names(client.get('/api/products?search=%25')) == ['Бруно 100%']


def test_sort_by_name_follows_ukrainian_alphabet(client, shelf):
    assert names(client.get('/api/products?sort=name')) == [
        'Азул', 'Бруно 100%', 'Ґрунт', 'Єнот-крадій', 'Інтрига', 'Їжак у тумані', 'Якудза']


def test_price_range_and_stock_filters_combine(client, shelf):
    response = client.get('/api/products?min_price=300&max_price=900&in_stock=1&sort=price_asc')
    assert names(response) == ['Якудза', 'Їжак у тумані', 'Бруно 100%']


def test_ids_filter_returns_only_favorites(client, shelf):
    ids = f"{shelf[0]['id']},{shelf[4]['id']}"
    assert sorted(names(client.get(f'/api/products?ids={ids}'))) == ['Азул', 'Якудза']


def test_empty_ids_returns_nothing(client, shelf):
    assert client.get('/api/products?ids=').get_json() == []


def test_bad_filter_gives_400_with_message(client):
    response = client.get('/api/products?min_price=abc')
    assert response.status_code == 400
    assert 'числом' in response.get_json()['error']


def test_pagination_returns_slice_and_total_header(client, shelf):
    # Act
    first = client.get('/api/products?sort=price_asc&page=1&per_page=3')
    third = client.get('/api/products?sort=price_asc&page=3&per_page=3')
    # Assert
    assert first.headers['X-Total-Count'] == '7'
    assert names(first) == ['Єнот-крадій', 'Якудза', 'Їжак у тумані']
    assert names(third) == ['Азул']
    assert 'X-Total-Count' in first.headers['Access-Control-Expose-Headers']


def test_total_count_respects_filters(client, shelf):
    response = client.get('/api/products?category=Дитячі&page=1&per_page=1')
    assert response.headers['X-Total-Count'] == '2'
    assert len(response.get_json()) == 1


def test_page_after_end_is_empty_not_error(client, shelf):
    response = client.get('/api/products?page=99&per_page=10')
    assert response.status_code == 200
    assert response.get_json() == []


def test_etag_gives_304_when_nothing_changed(client, shelf):
    # Arrange
    etag = client.get('/api/products').headers['ETag']
    # Act
    response = client.get('/api/products', headers={'If-None-Match': etag})
    # Assert
    assert response.status_code == 304
    assert response.data == b''


def test_etag_changes_after_update(client, shelf):
    # Arrange
    etag = client.get('/api/products').headers['ETag']
    client.put(f"/api/products/{shelf[0]['id']}", json=make_product(name='Нова назва'))
    # Act
    response = client.get('/api/products', headers={'If-None-Match': etag})
    # Assert
    assert response.status_code == 200
    assert response.headers['ETag'] != etag


def read_csv(response):
    text = response.data.decode('utf-8')
    assert text.startswith(BOM)  # щоб Excel відкрив кирилицю правильно
    return list(csv.reader(io.StringIO(text[1:]), delimiter=';'))


def test_csv_export_has_header_and_filtered_rows(client, shelf):
    # Act
    response = client.get('/api/products/export?category=Вечірки&sort=name')
    # Assert
    assert response.status_code == 200
    assert response.mimetype == 'text/csv'
    assert 'attachment; filename="kubyk-products-' in response.headers['Content-Disposition']
    rows = read_csv(response)
    assert rows[0][:4] == ['Номер', 'Назва', 'Категорія', 'Ціна, грн']
    assert [row[1] for row in rows[1:]] == ['Бруно 100%', 'Інтрига']
    assert [row[5] for row in rows[1:]] == ['так', 'ні']


def test_csv_export_neutralizes_formulas(client):
    # Arrange: назва, яку Excel виконав би як формулу
    client.post('/api/products', json=make_product(name='=HYPERLINK("http://x")'))
    # Act
    rows = read_csv(client.get('/api/products/export'))
    # Assert
    assert rows[1][1] == "'=HYPERLINK(\"http://x\")"


def test_json_export(client, shelf):
    response = client.get('/api/products/export?format=json&ids=' + str(shelf[1]['id']))
    assert response.mimetype == 'application/json'
    assert [item['name'] for item in response.get_json()] == ['Їжак у тумані']


def test_unknown_export_format(client):
    assert client.get('/api/products/export?format=xml').status_code == 400


def test_export_rejects_bad_filters(client):
    assert client.get('/api/products/export?sort=bad').status_code == 400


def test_meta_contains_rating_sort_and_review_limits(client):
    body = client.get('/api/meta').get_json()
    assert 'rating' in [option['value'] for option in body['sort_options']]
    assert body['limits']['rating_max'] == 5


def test_security_headers_on_pages_and_api(client):
    for url in ('/', '/api/products'):
        headers = client.get(url).headers
        assert headers['X-Content-Type-Options'] == 'nosniff'
        assert headers['X-Frame-Options'] == 'DENY'
        assert "default-src 'self'" in headers['Content-Security-Policy']


def test_csv_numbers_use_decimal_comma_for_excel(client):
    # Arrange
    created = client.post('/api/products', json=make_product(name='Дробова ціна', price=449.5)).get_json()
    client.post(f"/api/products/{created['id']}/reviews", json={'author': 'Оля', 'rating': 4})
    client.post('/api/products', json=make_product(name='Ціла ціна', price=100))
    # Act
    rows = {row[1]: row for row in read_csv(client.get('/api/products/export'))[1:]}
    # Assert: ціна і оцінка — з комою, ціле число — без «,0»
    assert (rows['Дробова ціна'][3], rows['Дробова ціна'][6]) == ('449,5', '4')
    assert rows['Ціла ціна'][3] == '100'
    assert rows['Ціла ціна'][6] == ''  # без відгуків оцінки немає
