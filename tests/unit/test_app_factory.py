"""Unit тести фабрики create_app: конфігурація зі змінних середовища (як у контейнері)."""
import logging
import sqlite3

import pytest

import app as app_module
from app import create_app, default_database_path

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Тести не залежать від змінних середовища комп'ютера, на якому запускаються."""
    for name in ('DATABASE_PATH', 'DATABASE', 'SECRET_KEY', 'LOG_LEVEL'):
        monkeypatch.delenv(name, raising=False)


def test_database_path_comes_from_database_path_variable(monkeypatch, tmp_path):
    # Arrange: так шлях задають Dockerfile і compose.yaml
    path = str(tmp_path / 'from_env.sqlite')
    monkeypatch.setenv('DATABASE_PATH', path)
    # Act
    app = create_app()
    # Assert
    assert app.config['DATABASE'] == path
    assert (tmp_path / 'from_env.sqlite').exists()  # init_db створив файл і таблицю


def test_database_path_has_priority_over_old_variable(monkeypatch, tmp_path):
    # Arrange
    monkeypatch.setenv('DATABASE', str(tmp_path / 'old.sqlite'))
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'new.sqlite'))
    # Act / Assert
    assert default_database_path('/app') == str(tmp_path / 'new.sqlite')


def test_old_database_variable_still_works(monkeypatch, tmp_path):
    # Arrange: назва з лабораторних 05–07 не ламається
    monkeypatch.setenv('DATABASE', str(tmp_path / 'old.sqlite'))
    # Act / Assert
    assert default_database_path('/app') == str(tmp_path / 'old.sqlite')


def test_default_database_is_in_data_directory():
    # Act
    path = default_database_path('/project')
    # Assert: саме директорію data/ монтуємо як volume і виключаємо з Git та образу
    assert path.replace('\\', '/') == '/project/data/database.db'


def test_missing_database_directory_is_created(tmp_path):
    # Arrange: новий порожній volume або перший запуск — директорії ще немає
    path = tmp_path / 'nested' / 'data' / 'database.db'
    # Act
    create_app({'DATABASE': str(path)})
    # Assert
    assert path.exists()


def test_config_argument_overrides_environment(monkeypatch, tmp_path):
    # Arrange
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'env.sqlite'))
    explicit = str(tmp_path / 'explicit.sqlite')
    # Act
    app = create_app({'DATABASE': explicit})
    # Assert
    assert app.config['DATABASE'] == explicit


def test_secret_key_comes_from_environment(monkeypatch, tmp_path):
    # Arrange
    monkeypatch.setenv('SECRET_KEY', 'з-файлу-env')
    # Act
    app = create_app({'DATABASE': str(tmp_path / 'db.sqlite')})
    # Assert
    assert app.config['SECRET_KEY'] == 'з-файлу-env'


def test_secret_key_has_development_default(tmp_path):
    # Act
    app = create_app({'DATABASE': str(tmp_path / 'db.sqlite')})
    # Assert
    assert app.config['SECRET_KEY'] == 'dev-secret-key'


@pytest.mark.parametrize('value, expected', [('DEBUG', logging.DEBUG), ('warning', logging.WARNING)])
def test_log_level_comes_from_environment(monkeypatch, value, expected):
    # Arrange
    monkeypatch.setenv('LOG_LEVEL', value)
    # Act
    app_module.configure_logging()
    # Assert
    assert app_module.log.level == expected


def test_database_uses_wal_journal(tmp_path):
    # Arrange
    path = tmp_path / 'db.sqlite'
    # Act
    create_app({'DATABASE': str(path)})
    # Assert: WAL дозволяє робити резервну копію, поки застосунок працює
    conn = sqlite3.connect(path)
    try:
        assert conn.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
    finally:
        conn.close()
