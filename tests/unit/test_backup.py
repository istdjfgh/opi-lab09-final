"""Unit тести scripts/backup_db.py — резервні копії SQLite бази для сервісу backup."""
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'scripts'))

import backup_db  # noqa: E402

pytestmark = pytest.mark.unit


def make_db(path, names):
    """Маленька база з таблицею products, як у застосунку."""
    with closing(sqlite3.connect(path)) as conn:
        conn.execute('CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT)')
        conn.executemany('INSERT INTO products (name) VALUES (?)', [(n,) for n in names])
        conn.commit()


def names_in(path):
    with closing(sqlite3.connect(path)) as conn:
        return [row[0] for row in conn.execute('SELECT name FROM products ORDER BY id')]


@pytest.fixture
def database(tmp_path):
    path = tmp_path / 'database.db'
    make_db(path, ['Каркасон', 'Пандемія'])
    return str(path)


def test_backup_contains_same_data(database, tmp_path):
    # Act
    target = backup_db.make_backup(database, str(tmp_path / 'backups'), keep=7)
    # Assert
    assert names_in(target) == ['Каркасон', 'Пандемія']


def test_backup_name_contains_timestamp(database, tmp_path):
    # Act
    target = backup_db.make_backup(database, str(tmp_path / 'b'), keep=7, now=datetime(2026, 12, 8, 14, 5, 9))
    # Assert
    assert os.path.basename(target) == 'kubyk-20261208-140509.sqlite'


def test_rotation_keeps_only_newest_copies(database, tmp_path):
    # Arrange
    backups = str(tmp_path / 'b')
    # Act: 5 копій у різні дні, зберігати 3
    for day in range(1, 6):
        backup_db.make_backup(database, backups, keep=3, now=datetime(2026, 12, day))
    # Assert
    kept = [os.path.basename(p) for p in backup_db.list_backups(backups)]
    assert kept == ['kubyk-20261205-000000.sqlite', 'kubyk-20261204-000000.sqlite', 'kubyk-20261203-000000.sqlite']


def test_foreign_files_are_not_touched_by_rotation(database, tmp_path):
    # Arrange
    backups = tmp_path / 'b'
    backups.mkdir()
    (backups / 'notes.txt').write_text('не копія', encoding='utf-8')
    # Act
    backup_db.make_backup(database, str(backups), keep=1, now=datetime(2029, 1, 1))
    backup_db.make_backup(database, str(backups), keep=1, now=datetime(2030, 1, 1))
    # Assert
    assert (backups / 'notes.txt').exists()
    assert len(backup_db.list_backups(str(backups))) == 1


def test_list_of_missing_directory_is_empty(tmp_path):
    assert backup_db.list_backups(str(tmp_path / 'nothing')) == []


def test_backup_of_missing_database_fails_clearly(tmp_path):
    with pytest.raises(FileNotFoundError, match='Базу даних не знайдено'):
        backup_db.make_backup(str(tmp_path / 'none.db'), str(tmp_path / 'b'), keep=7)


def test_restore_brings_back_deleted_data(database, tmp_path):
    # Arrange: копія з двома товарами, потім один товар видалили
    copy = backup_db.make_backup(database, str(tmp_path / 'b'), keep=7)
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("DELETE FROM products WHERE name = 'Пандемія'")
        conn.commit()
    # Act
    backup_db.restore_backup(copy, database)
    # Assert
    assert names_in(database) == ['Каркасон', 'Пандемія']


def test_restore_rejects_file_that_is_not_our_database(database, tmp_path):
    # Arrange: SQLite-файл без таблиці products
    alien = tmp_path / 'alien.sqlite'
    with closing(sqlite3.connect(alien)) as conn:
        conn.execute('CREATE TABLE other (x)')
    # Act / Assert: робоча база не перезаписується чужим файлом
    with pytest.raises(sqlite3.OperationalError):
        backup_db.restore_backup(str(alien), database)
    assert names_in(database) == ['Каркасон', 'Пандемія']


def test_restore_of_missing_copy_fails_clearly(database, tmp_path):
    with pytest.raises(FileNotFoundError, match='Копію не знайдено'):
        backup_db.restore_backup(str(tmp_path / 'none.sqlite'), database)


def test_settings_read_from_environment():
    # Arrange
    env = {'DATABASE_PATH': '/d/db', 'BACKUP_DIR': '/b', 'BACKUP_KEEP': '3', 'BACKUP_INTERVAL_HOURS': '0.5'}
    # Act / Assert
    assert backup_db.settings(env) == {'database': '/d/db', 'backup_dir': '/b', 'keep': 3, 'interval_hours': 0.5}


def test_settings_defaults_match_dockerfile():
    assert backup_db.settings({}) == {'database': '/app/data/database.db', 'backup_dir': '/backups',
                                      'keep': 7, 'interval_hours': 24.0}


def test_loop_makes_copy_each_interval_and_survives_errors(database, tmp_path):
    # Arrange: друга ітерація — база зникла (помилка не має зупинити сервіс)
    cfg = {'database': database, 'backup_dir': str(tmp_path / 'b'), 'keep': 7, 'interval_hours': 2}
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        cfg['database'] = str(tmp_path / 'gone.db')

    # Act
    backup_db.run_loop(cfg, sleep=fake_sleep, iterations=2)
    # Assert
    assert sleeps == [7200, 7200]
    assert len(backup_db.list_backups(cfg['backup_dir'])) == 1


def test_cli_once_list_and_restore(database, tmp_path, monkeypatch, capsys):
    # Arrange
    monkeypatch.setenv('DATABASE_PATH', database)
    monkeypatch.setenv('BACKUP_DIR', str(tmp_path / 'b'))
    # Act: одна копія, перелік, відновлення
    assert backup_db.main([]) == 0
    created = capsys.readouterr().out.strip()
    assert backup_db.main(['--list']) == 0
    listed = capsys.readouterr().out
    assert backup_db.main(['--restore', created]) == 0
    # Assert
    assert created.endswith('.sqlite') and created in listed
    assert names_in(database) == ['Каркасон', 'Пандемія']


def test_cli_loop_mode(monkeypatch):
    # Arrange: run_loop підмінено, щоб тест не чекав 24 години
    calls = []
    monkeypatch.setattr(backup_db, 'run_loop', lambda cfg: calls.append(cfg['interval_hours']))
    monkeypatch.setenv('BACKUP_INTERVAL_HOURS', '6')
    # Act / Assert
    assert backup_db.main(['--loop']) == 0
    assert calls == [6.0]
