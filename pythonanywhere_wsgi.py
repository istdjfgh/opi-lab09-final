"""WSGI-файл для PythonAnywhere (вкладка Web -> WSGI configuration file).

Скопіюйте вміст цього файлу у /var/www/<логін>_pythonanywhere_com_wsgi.py
і замініть <логін> на своє ім'я користувача. Докладно: docs/DEPLOY.md.
"""
import os
import sys

PROJECT_DIR = '/home/<логін>/opi-lab09-final'

if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

# Змінні середовища (на PythonAnywhere немає вкладки Environment для безкоштовного плану)
os.environ.setdefault('SECRET_KEY', 'замініть-на-випадковий-рядок')
os.environ.setdefault('DATABASE_PATH', os.path.join(PROJECT_DIR, 'data', 'database.db'))
os.environ.setdefault('SEED_DEMO', '1')

from app import configure_logging, create_app  # noqa: E402

configure_logging()
application = create_app()
