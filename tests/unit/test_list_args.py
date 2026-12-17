"""Unit тести розбору рядка запиту GET /api/products (validation.parse_list_args / parse_page_args)."""
import pytest
from werkzeug.datastructures import MultiDict

import models
from validation import LIMITS, FilterError, parse_list_args, parse_page_args, validate_review

pytestmark = pytest.mark.unit


def parse(**args):
    return parse_list_args(MultiDict(args), models.CATEGORIES, models.SORT_OPTIONS)


def test_empty_query_gives_defaults():
    assert parse() == {'search': '', 'category': '', 'sort': 'newest', 'min_price': None,
                       'max_price': None, 'in_stock': False, 'ids': None}


def test_prices_accept_comma_as_decimal_separator():
    result = parse(min_price='99,50', max_price=' 1000 ')
    assert (result['min_price'], result['max_price']) == (99.5, 1000.0)


@pytest.mark.parametrize('args, message', [
    ({'min_price': 'дешево'}, 'числом'),
    ({'max_price': '-1'}, 'від 0'),
    ({'min_price': '500', 'max_price': '100'}, 'не може бути більшим'),
    ({'in_stock': 'так'}, 'in_stock'),
    ({'ids': '1,два'}, 'номери'),
    ({'category': 'Шахи'}, 'категорія'),
    ({'sort': 'random'}, 'сортування'),
])
def test_wrong_parameters_raise_filter_error(args, message):
    with pytest.raises(FilterError, match=message):
        parse(**args)


def test_ids_are_deduplicated_and_sorted():
    assert parse(ids='5, 2,5,,9')['ids'] == [2, 5, 9]


def test_empty_ids_means_empty_favorites_not_all_products():
    assert parse(ids='')['ids'] == []


def test_too_many_ids_rejected():
    with pytest.raises(FilterError):
        parse(ids=','.join(str(n) for n in range(LIMITS['ids_max'] + 1)))


def test_search_is_trimmed_to_limit():
    assert len(parse(search='я' * 500)['search']) == LIMITS['search_max']


@pytest.mark.parametrize('value', ['1', 'true', 'TRUE'])
def test_in_stock_true_values(value):
    assert parse(in_stock=value)['in_stock'] is True


def test_no_page_params_means_no_pagination():
    assert parse_page_args(MultiDict()) == (None, None)


def test_page_defaults_when_only_page_given():
    assert parse_page_args(MultiDict({'page': '3'})) == (3, 12)


@pytest.mark.parametrize('args', [{'page': '0'}, {'page': 'x'}, {'per_page': '101'}, {'per_page': '-5'}])
def test_bad_page_params_rejected(args):
    with pytest.raises(FilterError):
        parse_page_args(MultiDict(args))


# ------------------------------------------------------------------ відгуки

VALID_REVIEW = {'author': 'Оксана', 'rating': 5, 'text': '  Чудова гра  '}


def test_valid_review_is_cleaned():
    clean, errors = validate_review(VALID_REVIEW)
    assert errors == {}
    assert clean == {'author': 'Оксана', 'rating': 5, 'text': 'Чудова гра'}


def test_review_text_is_optional():
    clean, _ = validate_review({'author': 'Ян', 'rating': 1})
    assert clean['text'] == ''


@pytest.mark.parametrize('field, value', [
    ('author', ''), ('author', 'Я'), ('author', 'Я' * (LIMITS['author_max'] + 1)), ('author', 7),
    ('rating', 0), ('rating', 6), ('rating', 4.5), ('rating', True), ('rating', '5'),
    ('text', 'т' * (LIMITS['review_max'] + 1)), ('text', ['список']),
])
def test_invalid_review_fields(field, value):
    _, errors = validate_review({**VALID_REVIEW, field: value})
    assert field in errors


@pytest.mark.parametrize('body', [None, [], 'текст'])
def test_review_body_must_be_object(body):
    _, errors = validate_review(body)
    assert '_' in errors
