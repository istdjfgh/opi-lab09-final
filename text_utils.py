"""Робота з українським текстом у SQLite.

Вбудовані LIKE і COLLATE NOCASE у SQLite не враховують регістр лише для латиниці:
пошук «каркасон» не знаходив «Каркасон», а сортування йшло за кодами Unicode —
«Є», «І», «Ї» опинялися перед «А», «Ґ» — після «Я», а назви з малої літери —
після всіх назв з великої. Тут — чисті функції, які models.py реєструє
в кожному з'єднанні як uk_lower() і COLLATE UK.
"""

UK_ALPHABET = 'абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'
_UK_POSITION = {letter: index for index, letter in enumerate(UK_ALPHABET)}

DIGIT, LATIN, CYRILLIC, OTHER = range(4)  # групи символів у порядку сортування
LIKE_ESCAPE = '\\'


def uk_lower(value):
    """Нижній регістр для будь-якої мови (str.casefold), None залишається None."""
    return value.casefold() if isinstance(value, str) else value


def _char_key(char):
    if char in _UK_POSITION:
        return (CYRILLIC, _UK_POSITION[char])
    if char.isdigit():
        return (DIGIT, ord(char))
    if 'a' <= char <= 'z':
        return (LATIN, ord(char))
    return (OTHER, ord(char))


def uk_sort_key(value):
    """Ключ сортування за українським алфавітом без урахування регістру: А < Б < … < Ґ … < Я."""
    folded = uk_lower(value or '')
    return tuple(_char_key(char) for char in folded), folded


def uk_collate(left, right):
    """Функція порівняння для sqlite3.Connection.create_collation('UK', …)."""
    a, b = uk_sort_key(left), uk_sort_key(right)
    return (a > b) - (a < b)


def like_pattern(text):
    """Підрядок для LIKE '…' ESCAPE '\\': % і _ від користувача шукаються буквально."""
    escaped = (uk_lower(text)
               .replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
               .replace('%', LIKE_ESCAPE + '%')
               .replace('_', LIKE_ESCAPE + '_'))
    return f'%{escaped}%'
