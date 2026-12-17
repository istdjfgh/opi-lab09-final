"""Демо-дані (SEED_DEMO=1), коли кілька воркерів gunicorn стартують одночасно.

Регресійний тест: на сервері два воркери запустилися в ту саму секунду, обидва побачили
порожню базу й додали демо-каталог — кожна гра опинилася в каталозі двічі.
"""
import threading

import pytest

import models
import seed_data
from app import create_app

pytestmark = pytest.mark.integration

WAIT_SECONDS = 1  # скільки перший воркер чекає на другий у «небезпечному вікні»


def test_parallel_workers_seed_demo_catalog_only_once(tmp_path, monkeypatch):
    # Arrange: перший воркер зупиняється одразу після підрахунку товарів і чекає,
    # поки другий теж дійде до підрахунку, — саме в цьому вікні й з'являлися дублікати
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'race.sqlite')})
    original_count = models.count_products
    first_counted, second_counted = threading.Event(), threading.Event()

    def count_and_wait(*args, **kwargs):
        total = original_count(*args, **kwargs)
        if threading.current_thread().name == 'worker-1':
            first_counted.set()
            second_counted.wait(WAIT_SECONDS)  # з блокуванням другий сюди не дійде — чекаємо до тайм-ауту
        else:
            second_counted.set()
        return total

    monkeypatch.setattr(models, 'count_products', count_and_wait)
    added = {}

    def worker():
        with app.app_context():
            added[threading.current_thread().name] = seed_data.seed_database()

    first, second = (threading.Thread(target=worker, name=f'worker-{number}') for number in (1, 2))

    # Act: другий воркер стартує, коли перший уже перевірив базу, але ще нічого не додав
    first.start()
    assert first_counted.wait(WAIT_SECONDS * 5)
    second.start()
    first.join()
    second.join()

    # Assert: демо-каталог додано рівно один раз
    with app.app_context():
        assert original_count() == len(seed_data.PRODUCTS)
    assert sorted(added.values()) == [0, len(seed_data.PRODUCTS)]
