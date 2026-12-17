"""Знімає скриншоти для посібника користувача (docs/USER_GUIDE.md) у docs/screenshots.

Запуск:  python scripts/make_screenshots.py
Сервер запускається з тимчасовою базою і демо-даними (SEED_DEMO=1),
тож ваша робоча база не змінюється.
"""
import os
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests', 'e2e'))

from live_server import LiveServer, launch_browser  # noqa: E402

OUT = os.path.join(ROOT, 'docs', 'screenshots')
DESKTOP = {'width': 1440, 'height': 1000}
MOBILE = {'width': 390, 'height': 844}
TOAST_GONE_MS = 8000

# Додаткові ігри, щоб каталог не вмістився на одну сторінку (кнопка «Показати ще»)
EXTRA = [
    ('Азул', 1290, 'Сімейні', '2–4', 'Викладайте візерунки з керамічних плиток для королівського палацу.'),
    ('Ґвинт', 640, 'Карткові', '2', 'Дуельна карткова гра у всесвіті «Відьмака».'),
    ('Єнот-крадій', 380, 'Дитячі', '2–4', 'Хто першим сховає всі смаколики в нору?'),
    ('Імаджинаріум', 990, 'Вечірки', '3–7', 'Асоціації за казковими картинками.'),
    ('Їжачок у тумані', 450, 'Дитячі', '2–5', 'Мемо-гра для найменших.'),
    ('Агрікола', 1850, 'Стратегії', '1–4', 'Розбудуйте ферму і прогодуйте родину.'),
    ('Саботер', 420, 'Карткові', '3–10', 'Гноми шукають золото, а серед них — шкідник.'),
    ('Лоскутне королівство', 980, 'Сімейні', '2–4', 'Збирайте землі з доміно-плиток.'),
]


def shot(page, name, full_page=False):
    path = os.path.join(OUT, name)
    page.screenshot(path=path, full_page=full_page)
    print('✓', os.path.relpath(path, ROOT))


def wait_toasts_gone(page):
    expect(page.locator('.toast')).to_have_count(0, timeout=TOAST_GONE_MS)


def fill_form(page, name, price, category, players='', description=''):
    page.fill('#name', name)
    page.fill('#price', str(price))
    if category:
        page.select_option('#category', category)
    page.fill('#players', players)
    page.fill('#description', description)


def show_all(page):
    """Натискає «Показати ще», доки всі картки не з'являться на сторінці."""
    while page.locator('#loadMoreBtn').is_visible():
        count = page.locator('.product').count()
        page.click('#loadMoreBtn')
        expect(page.locator('.product')).not_to_have_count(count)


def add_extra_products(server):
    import models
    with server.app.app_context():
        for name, price, category, players, description in EXTRA:
            models.create_product({'name': name, 'price': price, 'category': category, 'players': players,
                                   'description': description, 'in_stock': name != 'Агрікола'})


def desktop_tour(page, url):
    page.goto(url + '/')
    shot(page, '00-home.png')

    page.goto(url + '/api-demo')
    page.wait_for_selector('.product')
    page.wait_for_timeout(400)
    shot(page, '01-catalog.png')

    page.click('.chart-card summary')
    page.wait_for_timeout(500)
    page.locator('.chart-card').screenshot(path=os.path.join(OUT, '02-category-chart.png'))
    print('✓ docs/screenshots/02-category-chart.png')
    page.click('.chart-card summary')

    # Фільтри: ціна від 500 до 1500, лише в наявності, за оцінкою
    page.fill('#minPrice', '500')
    page.fill('#maxPrice', '1500')
    page.check('#inStockOnly')
    page.select_option('#sortSelect', 'rating')
    page.wait_for_timeout(700)
    shot(page, '03-filters.png')
    page.click('#resetFilters')
    page.wait_for_timeout(500)

    # Показати ще
    page.locator('#loadMoreBtn').scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    shot(page, '04-load-more.png')
    page.click('#loadMoreBtn')
    page.wait_for_timeout(500)
    page.evaluate('window.scrollTo(0, 0)')

    # Валідація форми
    fill_form(page, 'А', '-10', '')
    page.click('#submitBtn')
    page.wait_for_timeout(350)
    shot(page, '05-validation-error.png')
    wait_toasts_gone(page)

    # Додавання
    fill_form(page, 'Каркасон: Мисливці', 1390, 'Сімейні', '2–5', 'Самостійна гра серії: ліси, річки й мамонти.')
    page.click('#submitBtn')
    page.wait_for_selector('.toast.success')
    page.wait_for_timeout(400)
    shot(page, '06-add-success.png')
    wait_toasts_gone(page)

    # Редагування
    page.get_by_role('button', name='Редагувати «Пандемія»').click()
    page.fill('#price', '1390')
    page.wait_for_timeout(300)
    shot(page, '07-edit.png')
    page.click('#submitBtn')
    page.wait_for_selector('.toast.success')
    wait_toasts_gone(page)

    # Копія
    page.get_by_role('button', name='Створити копію «Кодові імена»').click()
    page.wait_for_timeout(300)
    shot(page, '08-copy.png')
    page.click('#cancelEditBtn')

    # Відгуки (Каркасон — найстаріший, після додавання гри він на другій сторінці)
    show_all(page)
    page.get_by_role('button', name='Відгуки про «Каркасон»').click()
    page.fill('#author', 'Ілля')
    page.click('label[for="star5"]')
    page.fill('#text', 'Найкраща гра для першого знайомства з настолками.')
    page.wait_for_timeout(300)
    shot(page, '09-reviews-dialog.png')
    page.click('#reviewSubmit')
    expect(page.locator('#reviewsList .review')).to_have_count(3)
    page.wait_for_timeout(300)
    shot(page, '10-review-added.png')
    page.click('#reviewsClose')
    wait_toasts_gone(page)

    # Обране
    for name in ('Каркасон', 'Пандемія', 'Азул'):
        page.get_by_role('button', name=f'Додати «{name}» в обране').click()
    wait_toasts_gone(page)
    page.click('#favoritesOnly')
    expect(page.locator('.product')).to_have_count(3)
    page.wait_for_timeout(300)
    shot(page, '11-favorites.png')
    page.click('#favoritesOnly')

    # Видалення з підтвердженням
    page.get_by_role('button', name='Видалити «Доббль»').click()
    page.wait_for_timeout(300)
    shot(page, '12-delete-confirm.png')
    page.click('#confirmDialog button[value="cancel"]')

    # Сирий JSON: сторінка списку і відгуки (вивантаження /export браузер скачує файлом)
    page.goto(url + '/api/products?sort=rating&page=1&per_page=2')
    shot(page, '13-api-json.png')
    page.goto(url + '/api/products/1/reviews')
    shot(page, '14-api-reviews.png')


def mobile_tour(browser, url):
    page = browser.new_page(viewport=MOBILE, device_scale_factor=2, is_mobile=True, has_touch=True)
    page.goto(url + '/api-demo')
    page.wait_for_selector('.product')
    page.wait_for_timeout(400)
    shot(page, '15-mobile-top.png')
    page.locator('.list-section').scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    shot(page, '16-mobile-list.png')
    show_all(page)
    page.get_by_role('button', name='Відгуки про «Кодові імена»').click()
    page.wait_for_timeout(400)
    shot(page, '17-mobile-reviews.png')
    page.close()


def error_state(page, server, url):
    page.goto(url + '/api-demo')
    page.wait_for_selector('.product')
    server.stop()
    page.click('#refreshBtn')
    page.wait_for_selector('.error-state')
    page.wait_for_timeout(300)
    shot(page, '18-server-down.png')


def main():
    os.makedirs(OUT, exist_ok=True)
    os.environ['SEED_DEMO'] = '1'
    with tempfile.TemporaryDirectory() as tmp:
        server = LiveServer(os.path.join(tmp, 'shots.sqlite')).start()
        add_extra_products(server)
        with sync_playwright() as p:
            browser = launch_browser(p)
            page = browser.new_page(viewport=DESKTOP, device_scale_factor=1)
            desktop_tour(page, server.url)
            mobile_tour(browser, server.url)
            error_state(page, server, server.url)
            browser.close()


if __name__ == '__main__':
    main()
