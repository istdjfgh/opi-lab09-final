"""Обмеження частоти змінюючих запитів до API (rate limiting).

Алгоритм — фіксоване вікно: на кожну IP-адресу не більше `limit` запитів
за `window` секунд. Лічильники зберігаються в пам'яті процесу, тому в gunicorn
з кількома воркерами ліміт діє на кожен воркер окремо; спільний для всіх
ліміт у production дає nginx (limit_req у nginx/nginx.conf). Тут — другий
рубіж, який працює і без nginx (PythonAnywhere, Render, локальний запуск).
"""
import math
import threading
import time

MAX_TRACKED_KEYS = 10_000  # захист пам'яті: старі записи прибираються, коли їх стає забагато


class RateLimiter:
    def __init__(self, limit, window=60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self._clock = clock
        self._hits = {}  # ключ -> (початок вікна, кількість запитів у ньому)
        self._lock = threading.Lock()  # воркер gunicorn обслуговує кілька потоків

    def hit(self, key):
        """Рахує запит. Повертає (дозволено, через скільки секунд можна повторити)."""
        now = self._clock()
        with self._lock:
            start, count = self._hits.get(key, (now, 0))
            if now - start >= self.window:
                start, count = now, 0
            if count >= self.limit:
                return False, max(1, math.ceil(start + self.window - now))
            self._hits[key] = (start, count + 1)
            if len(self._hits) > MAX_TRACKED_KEYS:
                self._forget_expired(now)
        return True, 0

    def _forget_expired(self, now):
        self._hits = {key: value for key, value in self._hits.items() if now - value[0] < self.window}
