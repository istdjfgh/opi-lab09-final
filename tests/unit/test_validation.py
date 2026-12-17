"""Unit тести модуля validation.py.

Функція validate_product працює без бази даних і без Flask: отримує словник,
повертає (очищені дані, помилки). Тому тут немає жодних фікстур застосунку.
Кожен тест оформлено за схемою AAA: Arrange (дані) -> Act (виклик) -> Assert (перевірка).
"""
import pytest

from factories import make_product
from validation import LIMITS, validate_product

pytestmark = pytest.mark.unit


# ------------------------------------------------------------ позитивні сценарії

def test_valid_product_has_no_errors():
    # Arrange
    data = make_product()
    # Act
    clean, errors = validate_product(data)
    # Assert
    assert errors == {}
    assert clean['name'] == 'Каркасон'


def test_spaces_are_trimmed_in_text_fields():
    # Arrange
    data = make_product(name='  Доббль  ', players=' 2–8 ', description='  Гра на уважність.  ')
    # Act
    clean, _ = validate_product(data)
    # Assert
    assert (clean['name'], clean['players'], clean['description']) == ('Доббль', '2–8', 'Гра на уважність.')


def test_price_is_rounded_to_two_decimals_and_becomes_float():
    # Arrange
    data = make_product(price=499.999)
    # Act
    clean, _ = validate_product(data)
    # Assert
    assert clean['price'] == 500.0
    assert isinstance(clean['price'], float)


def test_optional_fields_get_default_values():
    # Arrange: лише обов'язкові поля
    data = {'name': 'Шахи', 'price': 300, 'category': 'Стратегії'}
    # Act
    clean, errors = validate_product(data)
    # Assert
    assert errors == {}
    assert (clean['players'], clean['description'], clean['in_stock']) == ('', '', True)


# --------------------------------------------- граничні значення (мають проходити)

@pytest.mark.parametrize('field, value', [
    ('name', 'Го'),                                        # рівно мінімальна довжина (2)
    ('name', 'Г' * LIMITS['name_max']),                    # рівно максимальна довжина (80)
    ('price', 0),                                          # безкоштовна гра — нуль дозволено
    ('price', LIMITS['price_max']),                        # верхня межа ціни
    ('price', 0.01),
    ('players', 'x' * LIMITS['players_max']),
    ('description', ''),                                   # порожній опис дозволено
    ('description', 'о' * LIMITS['description_max']),
    ('in_stock', False),
])
def test_boundary_values_are_accepted(field, value):
    # Arrange
    data = make_product(**{field: value})
    # Act
    _, errors = validate_product(data)
    # Assert
    assert errors == {}


# ---------------------------------------------- негативні сценарії (мають падати)

@pytest.mark.parametrize('field, value, message_part', [
    ('name', '', 'Вкажіть назву'),
    ('name', '   ', 'Вкажіть назву'),                      # лише пробіли = порожньо
    ('name', 'Г', 'щонайменше'),                           # на 1 символ менше мінімуму
    ('name', 'Г' * (LIMITS['name_max'] + 1), 'не більше'),  # на 1 символ більше максимуму
    ('name', None, 'Вкажіть назву'),
    ('price', -0.01, 'від 0'),
    ('price', LIMITS['price_max'] + 0.01, 'від 0'),
    ('price', 10 ** 12, 'від 0'),                          # дуже велике значення
    ('price', '100', 'числом'),                            # число рядком не приймаємо
    ('price', True, 'числом'),                             # bool — підклас int, але це не ціна
    ('price', None, 'числом'),
    ('category', 'Невідома', 'категорію'),
    ('category', '', 'категорію'),
    ('players', 123, 'рядком'),
    ('players', 'x' * (LIMITS['players_max'] + 1), 'не більше'),
    ('description', 'о' * (LIMITS['description_max'] + 1), 'не більше'),
    ('in_stock', 'так', 'true або false'),
    ('in_stock', 1, 'true або false'),
])
def test_invalid_field_returns_error_for_that_field(field, value, message_part):
    # Arrange
    data = make_product(**{field: value})
    # Act
    clean, errors = validate_product(data)
    # Assert
    assert clean is None
    assert list(errors) == [field]                         # помилка лише в зіпсованому полі
    assert message_part in errors[field]


def test_all_errors_are_reported_at_once():
    # Arrange: зіпсовано три поля одночасно
    data = make_product(name='', price='дорого', category='Інше')
    # Act
    _, errors = validate_product(data)
    # Assert: користувач бачить усі помилки форми, а не лише першу
    assert set(errors) == {'name', 'price', 'category'}


@pytest.mark.parametrize('body', [None, [], 'рядок', 42])
def test_body_that_is_not_json_object_is_rejected(body):
    # Act
    clean, errors = validate_product(body)
    # Assert
    assert clean is None
    assert 'JSON' in errors['_']
