"""Спільні фікстури pytest.

Кожен тест отримує власну тимчасову базу SQLite (tmp_path), тому тести
не змінюють робочу db.sqlite і не залежать один від одного.
Шляхи до кореня проєкту і до tests/ задає pytest.ini (pythonpath).
"""
import pytest

from app import create_app
from factories import VALID_PRODUCT, make_product

LONG_VALUE = 20  # довші рядки у назві тесту показуємо як «Г×81», а не цілком


def pytest_make_parametrize_id(config, val, argname):
    """Читабельні назви параметризованих тестів у виводі pytest -v."""
    if isinstance(val, str) and len(val) > LONG_VALUE:
        return f'{val[:1]}×{len(val)}'
    if isinstance(val, str) and not val.strip():
        return repr(val)  # '' і '   ' мають бути видні в назві
    return None  # решта — стандартна назва pytest


@pytest.fixture
def app(tmp_path):
    """Застосунок у режимі TESTING з окремою тестовою базою."""
    return create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'test.sqlite')})


@pytest.fixture
def client(app):
    """Тестовий клієнт: запити до Flask без запуску справжнього сервера."""
    return app.test_client()


@pytest.fixture
def product(client):
    """Товар, уже створений через API."""
    return client.post('/api/products', json=VALID_PRODUCT).get_json()


@pytest.fixture
def catalog(client):
    """Невеликий каталог із трьох товарів різних категорій і наявності."""
    items = [
        make_product(name='Каркасон', price=1150, category='Сімейні', in_stock=True),
        make_product(name='Пандемія', price=1490, category='Кооперативні', in_stock=True),
        make_product(name='Тераформування Марса', price=2350, category='Стратегії', in_stock=False),
    ]
    return [client.post('/api/products', json=item).get_json() for item in items]
