"""Наповнює базу демонстраційними товарами й відгуками (лише якщо таблиця порожня).

Запуск вручну:          python seed_data.py
Автоматично на хостингу: змінна середовища SEED_DEMO=1 (див. app.py) — порожня база
на новому сервері одразу показує каталог, а не пустий список.
"""
import models

PRODUCTS = [
    {'name': 'Каркасон', 'price': 1150, 'category': 'Сімейні', 'players': '2–5',
     'description': 'Викладайте плитки, будуйте міста й дороги середньовічної Франції.', 'in_stock': True},
    {'name': 'Пандемія', 'price': 1490, 'category': 'Кооперативні', 'players': '2–4',
     'description': 'Командою зупиніть чотири хвороби, поки вони не охопили світ.', 'in_stock': True},
    {'name': 'Кодові імена', 'price': 690, 'category': 'Вечірки', 'players': '4–8',
     'description': 'Капітани дають підказки одним словом, команди шукають своїх агентів.', 'in_stock': True},
    {'name': 'Тераформування Марса', 'price': 2350, 'category': 'Стратегії', 'players': '1–5',
     'description': 'Корпорації змагаються за те, щоб зробити Марс придатним для життя.', 'in_stock': False},
    {'name': 'Доббль', 'price': 420, 'category': 'Дитячі', 'players': '2–8',
     'description': 'Швидка гра на уважність: знайдіть однаковий символ на двох картках.', 'in_stock': True},
    {'name': 'Вибухові кошенята', 'price': 550, 'category': 'Карткові', 'players': '2–5',
     'description': 'Карткова «російська рулетка» з котами, лазерами й козячими чарами.', 'in_stock': True},
]


REVIEWS = {
    'Каркасон': [('Оксана', 5, 'Граємо всією родиною щовихідних.'), ('Максим', 4, 'Добре, але хочеться доповнень.')],
    'Пандемія': [('Ірина', 5, 'Найкраща кооперативна гра, яку ми пробували.')],
    'Кодові імена': [('Андрій', 5, 'Ідеально для компанії 6–8 людей.'), ('Олена', 4, '')],
    'Доббль': [('Тарас', 3, 'Дітям подобається, дорослим швидко набридає.')],
}


def seed_database():
    """Додає демо-дані в базу поточного app context. Повертає кількість доданих товарів (0, якщо база не порожня).

    Перевірка «база порожня?» і вставка — одна транзакція BEGIN IMMEDIATE (блокування запису):
    воркери gunicorn стартують одночасно, і без блокування кожен бачив порожню базу
    й додавав демо-каталог ще раз. Тепер другий чекає, поки перший закінчить, і бачить товари.
    """
    db = models.get_db()
    with db:  # commit наприкінці (або rollback при помилці) знімає блокування
        db.execute('BEGIN IMMEDIATE')
        if models.count_products():
            return 0
        for product in PRODUCTS:
            product_id = models.insert_product(db, product)
            for author, rating, text in REVIEWS.get(product['name'], []):
                models.insert_review(db, product_id, {'author': author, 'rating': rating, 'text': text})
    return len(PRODUCTS)


def seed():
    from app import create_app  # тут, а не вгорі: app.py сам імпортує цей модуль при SEED_DEMO=1

    with create_app().app_context():
        added = seed_database()
    print(f'Додано товарів: {added}' if added else 'У базі вже є товари — пропускаю.')


if __name__ == '__main__':
    seed()
