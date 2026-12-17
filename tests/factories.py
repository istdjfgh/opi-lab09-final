"""Тестові дані, спільні для unit, integration та e2e тестів.

Окремий модуль (а не conftest.py), щоб його можна було імпортувати з будь-якої
піддиректорії tests/: шлях до tests/ додано в pytest.ini (pythonpath).
"""

VALID_PRODUCT = {
    'name': 'Каркасон',
    'price': 1150,
    'category': 'Сімейні',
    'players': '2–5',
    'description': 'Гра про будівництво середньовічних міст.',
    'in_stock': True,
}


def make_product(**overrides):
    """Коректний товар із заміною окремих полів: make_product(price=0, name='Го')."""
    return {**VALID_PRODUCT, **overrides}
