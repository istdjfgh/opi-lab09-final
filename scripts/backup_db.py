"""Резервні копії SQLite бази: створення, ротація, відновлення.

Використовується сервісом `backup` у compose.yaml (той самий образ, що й застосунок):

    python scripts/backup_db.py                 # одна копія зараз
    python scripts/backup_db.py --loop          # копія кожні BACKUP_INTERVAL_HOURS годин
    python scripts/backup_db.py --list          # перелік наявних копій
    python scripts/backup_db.py --restore FILE  # відновити базу з копії (зупиніть web!)

Копія робиться через sqlite3 backup API, а не `cp`: так файл узгоджений навіть тоді,
коли застосунок саме пише в базу (WAL-режим), і не потрібно зупиняти контейнер.
"""
import argparse
import logging
import os
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime

log = logging.getLogger('kubyk.backup')

PREFIX = 'kubyk-'
SUFFIX = '.sqlite'
HOUR = 3600


def settings(env=os.environ):
    """Параметри зі змінних середовища (ті самі назви, що в .env.example)."""
    return {
        'database': env.get('DATABASE_PATH', '/app/data/database.db'),
        'backup_dir': env.get('BACKUP_DIR', '/backups'),
        'keep': int(env.get('BACKUP_KEEP', '7')),
        'interval_hours': float(env.get('BACKUP_INTERVAL_HOURS', '24')),
    }


def copy_database(source, target):
    """Узгоджена копія source -> target через backup API (безпечно під час запису)."""
    with closing(sqlite3.connect(source, timeout=10)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def list_backups(backup_dir):
    """Копії від найновішої до найстарішої (ім'я містить дату, тому сортування за ім'ям коректне)."""
    if not os.path.isdir(backup_dir):
        return []
    names = [n for n in os.listdir(backup_dir) if n.startswith(PREFIX) and n.endswith(SUFFIX)]
    return [os.path.join(backup_dir, n) for n in sorted(names, reverse=True)]


def rotate(backup_dir, keep):
    """Залишає `keep` найновіших копій, решту видаляє. Повертає список видалених."""
    removed = list_backups(backup_dir)[keep:]
    for path in removed:
        os.remove(path)
    return removed


def make_backup(database, backup_dir, keep, now=None):
    """Створює копію з міткою часу і виконує ротацію. Повертає шлях до нової копії."""
    if not os.path.exists(database):
        raise FileNotFoundError(f'Базу даних не знайдено: {database}')
    os.makedirs(backup_dir, exist_ok=True)
    stamp = (now or datetime.now()).strftime('%Y%m%d-%H%M%S')
    target = os.path.join(backup_dir, f'{PREFIX}{stamp}{SUFFIX}')
    copy_database(database, target)
    removed = rotate(backup_dir, keep)
    log.info('Створено копію %s (%d байт), видалено старих: %d',
             target, os.path.getsize(target), len(removed))
    return target


def restore_backup(backup, database):
    """Відновлює базу з копії. Застосунок на час відновлення треба зупинити."""
    if not os.path.exists(backup):
        raise FileNotFoundError(f'Копію не знайдено: {backup}')
    with closing(sqlite3.connect(backup)) as check:
        check.execute('SELECT COUNT(*) FROM products').fetchone()  # це справді наша база
    copy_database(backup, database)
    log.info('Базу %s відновлено з %s', database, backup)


def run_loop(cfg, sleep=time.sleep, iterations=None):
    """Копія одразу після старту, далі — кожні interval_hours. iterations — лише для тестів."""
    done = 0
    while iterations is None or done < iterations:
        try:
            make_backup(cfg['database'], cfg['backup_dir'], cfg['keep'])
        except (OSError, sqlite3.Error) as exc:  # помилка однієї копії не зупиняє сервіс
            log.error('Не вдалося створити копію: %s', exc)
        done += 1
        sleep(cfg['interval_hours'] * HOUR)


def main(argv=None):
    logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO').upper(),
                        format='%(asctime)s %(levelname)s [%(name)s] %(message)s')
    parser = argparse.ArgumentParser(description='Резервні копії бази «Кубик»')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--loop', action='store_true', help='копіювати за розкладом')
    group.add_argument('--list', action='store_true', help='показати наявні копії')
    group.add_argument('--restore', metavar='FILE', help='відновити базу з копії')
    args = parser.parse_args(argv)
    cfg = settings()

    if args.list:
        for path in list_backups(cfg['backup_dir']):
            print(f'{os.path.getsize(path):>10}  {path}')
        return 0
    if args.restore:
        restore_backup(args.restore, cfg['database'])
        return 0
    if args.loop:
        log.info('Резервне копіювання кожні %s год, зберігається %d копій', cfg['interval_hours'], cfg['keep'])
        run_loop(cfg)
        return 0
    print(make_backup(cfg['database'], cfg['backup_dir'], cfg['keep']))
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
