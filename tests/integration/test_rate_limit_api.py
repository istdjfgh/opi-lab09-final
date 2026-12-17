"""Integration тести обмеження частоти змін через API (429 Too Many Requests)."""
import pytest

from app import create_app
from factories import VALID_PRODUCT

pytestmark = pytest.mark.integration


@pytest.fixture
def limited_client(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'rl.sqlite'), 'RATE_LIMIT_WRITES': 2})
    return app.test_client()


def test_third_write_in_a_minute_gets_429(limited_client):
    # Act
    codes = [limited_client.post('/api/products', json=VALID_PRODUCT).status_code for _ in range(3)]
    # Assert
    assert codes == [201, 201, 429]


def test_429_has_json_error_and_retry_after(limited_client):
    for _ in range(2):
        limited_client.post('/api/products', json=VALID_PRODUCT)
    response = limited_client.post('/api/products', json=VALID_PRODUCT)
    assert 'Забагато змін' in response.get_json()['error']
    assert 1 <= int(response.headers['Retry-After']) <= 60


def test_reading_is_not_limited(limited_client):
    for _ in range(2):
        limited_client.post('/api/products', json=VALID_PRODUCT)
    assert all(limited_client.get('/api/products').status_code == 200 for _ in range(10))


def test_zero_disables_limit(tmp_path):
    client = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'x.sqlite'),
                         'RATE_LIMIT_WRITES': 0}).test_client()
    codes = {client.post('/api/products', json=VALID_PRODUCT).status_code for _ in range(5)}
    assert codes == {201}


def test_proxy_fix_takes_client_ip_from_forwarded_header(tmp_path, monkeypatch):
    # Arrange: за nginx усі запити приходять з однієї адреси, різняться лише X-Forwarded-For
    monkeypatch.setenv('PROXY_FIX', '1')
    client = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'p.sqlite'),
                         'RATE_LIMIT_WRITES': 1}).test_client()

    def post(ip):
        return client.post('/api/products', json=VALID_PRODUCT, headers={'X-Forwarded-For': ip}).status_code

    # Act / Assert: ліміт рахується для кожного клієнта окремо
    assert [post('10.0.0.1'), post('10.0.0.2'), post('10.0.0.1')] == [201, 201, 429]
