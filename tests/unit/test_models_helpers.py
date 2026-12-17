"""Unit тести допоміжних функцій models.py, які не потребують Flask-контексту."""
import re
import sqlite3
from contextlib import closing

import pytest

import models

pytestmark = pytest.mark.unit


def make_row(**values):
    """Справжній sqlite3.Row у пам'яті — такий самий тип, який повертає база."""
    columns = ', '.join(f'? AS {name}' for name in values)
    with closing(sqlite3.connect(':memory:')) as conn:  # з'єднання закривається одразу
        conn.row_factory = sqlite3.Row
        return conn.execute(f'SELECT {columns}', list(values.values())).fetchone()


@pytest.mark.parametrize('stored, expected', [(1, True), (0, False)])
def test_row_to_dict_turns_in_stock_into_bool(stored, expected):
    # Arrange
    row = make_row(id=1, name='Доббль', in_stock=stored)
    # Act
    result = models.row_to_dict(row)
    # Assert
    assert result == {'id': 1, 'name': 'Доббль', 'in_stock': expected}
    assert type(result['in_stock']) is bool


def test_now_returns_database_timestamp_format():
    # Act
    stamp = models.now()
    # Assert
    assert re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', stamp)


def test_sort_options_contain_only_safe_sql_fragments():
    # Assert: значення з запиту ніколи не потрапляє в SQL — лише ці фрагменти з білого списку
    part = re.compile(r'^(p\.)?[a-z_]+( IS NULL)?( COLLATE UK)? (ASC|DESC)$')
    for key, fragment in models.SORT_OPTIONS.items():
        assert all(part.match(piece) for piece in fragment.split(', ')), key


def test_every_sort_option_ends_with_unique_tiebreaker():
    # Однакові ціни/назви не мають міняти порядок між сторінками (page=1, page=2)
    for key, fragment in models.SORT_OPTIONS.items():
        assert fragment.split(', ')[-1] in ('p.id ASC', 'p.id DESC'), key


def test_categories_have_no_duplicates():
    assert len(models.CATEGORIES) == len(set(models.CATEGORIES))


class FakeConnection:
    """Підставне з'єднання: перші `failures` запитів падають з OperationalError(`error`)."""

    def __init__(self, failures, error='database is locked'):
        self.failures = failures
        self.error = error
        self.calls = 0

    def execute(self, sql):
        self.calls += 1
        if self.calls <= self.failures:
            raise sqlite3.OperationalError(self.error)
        return self

    def fetchone(self):
        return ('wal',)


def test_enable_wal_retries_while_new_database_is_locked():
    # Arrange: кілька воркерів одночасно перемикають НОВУ базу у WAL — двом першим спробам «зайнято»
    db = FakeConnection(failures=2)
    pauses = []
    # Act
    mode = models.enable_wal(db, retries=5, delay=0.1, sleep=pauses.append)
    # Assert
    assert mode == 'wal'
    assert db.calls == 3
    assert pauses == [0.1, 0.1]


def test_enable_wal_gives_up_after_last_attempt():
    # Arrange
    db = FakeConnection(failures=10)
    # Act / Assert: після останньої спроби помилка не ховається
    with pytest.raises(sqlite3.OperationalError, match='locked'):
        models.enable_wal(db, retries=3, delay=0, sleep=lambda _: None)
    assert db.calls == 3


def test_enable_wal_does_not_retry_other_errors():
    # Arrange: інша помилка (диск, права) — повтор не допоможе
    db = FakeConnection(failures=1, error='disk I/O error')
    # Act / Assert
    with pytest.raises(sqlite3.OperationalError, match='disk I/O'):
        models.enable_wal(db, sleep=lambda _: None)
    assert db.calls == 1
