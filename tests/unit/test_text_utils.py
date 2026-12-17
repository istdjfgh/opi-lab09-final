"""Unit тести text_utils: регістр і алфавітний порядок для українських назв."""
import pytest

from text_utils import like_pattern, uk_collate, uk_lower, uk_sort_key

pytestmark = pytest.mark.unit


@pytest.mark.parametrize('text, expected', [
    ('КАРКАСОН', 'каркасон'),
    ('Їжак Ґудзик Є', 'їжак ґудзик є'),
    ('Ticket to Ride', 'ticket to ride'),
    (None, None),
])
def test_uk_lower_handles_cyrillic_and_latin(text, expected):
    assert uk_lower(text) == expected


def test_sort_follows_ukrainian_alphabet_not_unicode_codes():
    # Arrange: у Unicode великі «Є», «І», «Ї» стоять перед «А», а «Ґ» — після «Я»,
    # тому звичайне sorted() ставить їх не на свої місця
    names = ['Якудза', 'Їжак', 'Ґанок', 'Інші', 'Єнот', 'Город', 'Дім', 'Жук', 'Ера', 'Ящірка']
    # Act
    result = sorted(names, key=uk_sort_key)
    # Assert
    assert result == ['Город', 'Ґанок', 'Дім', 'Ера', 'Єнот', 'Жук', 'Інші', 'Їжак', 'Якудза', 'Ящірка']


def test_digits_and_latin_go_before_cyrillic():
    assert sorted(['Пандемія', 'Azul', '7 чудес'], key=uk_sort_key) == ['7 чудес', 'Azul', 'Пандемія']


@pytest.mark.parametrize('left, right, expected', [('а', 'Б', -1), ('Б', 'а', 1), ('Гра', 'гРА', 0)])
def test_collate_returns_sign_like_cmp(left, right, expected):
    assert uk_collate(left, right) == expected


@pytest.mark.parametrize('text, expected', [
    ('Кар', '%кар%'),
    ('100%', r'%100\%%'),
    ('a_b', r'%a\_b%'),
    (r'back\slash', r'%back\\slash%'),
])
def test_like_pattern_escapes_wildcards(text, expected):
    assert like_pattern(text) == expected
