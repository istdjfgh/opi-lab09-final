"""Браузерні (E2E) тести сторінки /api-demo через Playwright.

Перевіряють увесь ланцюжок: HTML -> JavaScript -> fetch() -> Flask API -> SQLite -> відображення.
Запуск: python -m pytest -m e2e (за замовчуванням e2e пропускаються, див. pytest.ini)
"""
import contextlib

import pytest

playwright_api = pytest.importorskip('playwright.sync_api')
expect = playwright_api.expect  # чекає на стан сторінки без eval (сторінка працює під суворою CSP)

from factories import VALID_PRODUCT  # noqa: E402
from live_server import LiveServer, launch_browser  # noqa: E402

pytestmark = pytest.mark.e2e

SECOND_PRODUCT = {**VALID_PRODUCT, 'name': 'Пандемія', 'category': 'Кооперативні', 'price': 1490,
                  'description': 'Командою зупиніть епідемію.'}


@pytest.fixture
def server(tmp_path):
    live = LiveServer(str(tmp_path / 'e2e.sqlite'), [VALID_PRODUCT, SECOND_PRODUCT]).start()
    yield live
    with contextlib.suppress(OSError):  # сервер уже могли зупинити в самому тесті
        live.stop()


@pytest.fixture
def page(server):
    with playwright_api.sync_playwright() as p:
        browser = launch_browser(p)
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(server.url + '/api-demo')
        page.wait_for_selector('.product')
        yield page
        assert errors == [], f'JavaScript-помилки на сторінці: {errors}'
        browser.close()


def card_titles(page):
    return page.locator('.product-title').all_inner_texts()


def test_list_is_loaded_from_api(page):
    assert sorted(card_titles(page)) == ['Каркасон', 'Пандемія']
    assert page.locator('#statTotal').inner_text() == '2'
    assert page.locator('#apiStatus').get_attribute('data-state') == 'online'


def test_client_validation_blocks_bad_form(page):
    page.fill('#name', 'А')
    page.fill('#price', '-5')
    page.click('#submitBtn')

    assert 'щонайменше 2' in page.locator('#name-error').inner_text()
    assert 'від 0' in page.locator('#price-error').inner_text()
    assert page.locator('#category-error').inner_text() == 'Оберіть категорію.'
    assert page.locator('#name').get_attribute('aria-invalid') == 'true'
    assert page.locator('.toast.error').count() == 1
    assert len(card_titles(page)) == 2  # нічого не відправлено


def test_add_product_shows_success_and_new_card(page):
    page.fill('#name', 'Доббль')
    page.fill('#price', '420')
    page.select_option('#category', 'Дитячі')
    page.fill('#players', '2–8')
    page.fill('#description', 'Гра на уважність')
    page.click('#submitBtn')

    page.wait_for_selector('.toast.success')
    assert 'успішно додано' in page.locator('.toast.success').inner_text()
    expect(page.locator('.product')).to_have_count(3)
    assert card_titles(page)[0] == 'Доббль'  # сортування «спочатку нові»
    assert page.locator('#name').input_value() == ''  # форму очищено


def test_edit_product(page):
    page.locator('.product', has_text='Каркасон').get_by_role('button', name='Редагувати «Каркасон»').click()
    assert page.locator('#formTitle').inner_text() == 'Редагування: Каркасон'
    page.fill('#price', '999')
    page.click('#submitBtn')

    page.wait_for_selector('.toast.success')
    card = page.locator('.product', has_text='Каркасон')
    assert '999' in card.locator('.price').inner_text()
    assert page.locator('#formTitle').inner_text() == 'Додати гру'


def test_delete_product_with_confirmation(page):
    page.get_by_role('button', name='Видалити «Пандемія»').click()
    assert page.locator('#confirmDialog').is_visible()
    page.click('#confirmYes')

    page.wait_for_selector('.toast.success')
    expect(page.locator('.product')).to_have_count(1)
    assert card_titles(page) == ['Каркасон']


def test_search_filters_list(page):
    page.fill('#searchInput', 'епідем')
    expect(page.locator('.product')).to_have_count(1)
    assert card_titles(page) == ['Пандемія']
    assert page.locator('#resultInfo').inner_text() == 'Знайдено: 1'

    page.fill('#searchInput', 'немає такої гри')
    page.wait_for_selector('.empty-state')
    assert 'нічого не знайдено' in page.locator('.empty-state').inner_text()


def test_user_input_is_not_executed_as_html(page):
    page.fill('#name', '<img src=x onerror="window.hacked=1">')
    page.fill('#price', '100')
    page.select_option('#category', 'Вечірки')
    page.click('#submitBtn')

    page.wait_for_selector('.toast.success')
    assert page.locator('.product-title', has_text='<img').count() == 1
    assert page.evaluate('window.hacked') is None


def test_server_down_shows_clear_error(page, server):
    server.stop()
    page.click('#refreshBtn')

    page.wait_for_selector('.error-state')
    assert 'Перевірте, чи запущено API' in page.locator('.error-state').inner_text()
    assert page.locator('#apiStatus').get_attribute('data-state') == 'offline'
    assert page.locator('.toast.error').count() >= 1


# ---------------------------------------------------------------- лаб. 09

def test_new_stats_and_category_chart(page):
    assert page.locator('#statRating').inner_text() == '—'  # відгуків ще немає
    page.click('.chart-card summary')
    rows = page.locator('#categoryChart .bar-row')
    expect(rows).to_have_count(6)  # усі категорії з /api/meta, навіть порожні
    assert rows.filter(has_text='Сімейні').locator('.bar-value').inner_text() == '1'


def test_favorites_filter_and_survive_reload(page):
    page.get_by_role('button', name='Додати «Каркасон» в обране').click()
    favorite = page.get_by_role('button', name='Прибрати «Каркасон» з обраного')
    expect(favorite).to_have_attribute('aria-pressed', 'true')

    page.click('#favoritesOnly')
    expect(page.locator('.product')).to_have_count(1)
    assert card_titles(page) == ['Каркасон']

    page.reload()  # обране зберігається в localStorage
    page.wait_for_selector('.product')
    expect(page.locator('#favoritesOnly')).to_have_text('♥ Обране (1)')


def test_review_dialog_validates_and_updates_rating(page):
    page.get_by_role('button', name='Відгуки про «Пандемія»').click()
    expect(page.locator('#reviewsDialog')).to_be_visible()
    expect(page.locator('#reviewsSummary')).to_contain_text('Відгуків ще немає')

    page.click('#reviewSubmit')  # порожня форма — помилки біля полів, запит не надсилається
    expect(page.locator('#author-error')).to_contain_text("Вкажіть ім'я")
    expect(page.locator('#rating-error')).to_contain_text('Оберіть оцінку')

    page.fill('#author', 'Оксана')
    page.click('label[for="star4"]')
    page.fill('#text', 'Грали вчотирьох, сподобалось')
    page.click('#reviewSubmit')

    expect(page.locator('#reviewsList .review')).to_have_count(1)
    expect(page.locator('#reviewsSummary')).to_contain_text('4 з 5 · 1 відгук')
    page.click('#reviewsClose')
    card = page.locator('.product', has_text='Пандемія')
    expect(card.locator('.rating-btn')).to_contain_text('★★★★☆ 4 з 5 · 1 відгук')
    expect(page.locator('#statRating')).to_have_text('4 ★')


def test_price_and_stock_filters(page):
    page.fill('#minPrice', '1200')
    expect(page.locator('.product')).to_have_count(1)
    assert card_titles(page) == ['Пандемія']
    page.click('#resetFilters')
    expect(page.locator('.product')).to_have_count(2)


def test_copy_creates_new_product_from_existing(page):
    page.get_by_role('button', name='Створити копію «Каркасон»').click()
    assert page.locator('#name').input_value() == 'Каркасон (копія)'
    assert page.locator('#formTitle').inner_text() == 'Нова гра на основі «Каркасон»'
    page.click('#submitBtn')
    expect(page.locator('.product')).to_have_count(3)
    assert card_titles(page)[0] == 'Каркасон (копія)'


def test_export_links_follow_filters(page):
    page.select_option('#categoryFilter', 'Кооперативні')
    expect(page.locator('.product')).to_have_count(1)
    href = page.locator('#exportCsv').get_attribute('href')
    assert href.startswith('/api/products/export?')
    assert 'format=csv' in href and 'category=' in href


@pytest.fixture
def big_catalog_page(tmp_path):
    """Каталог з 15 товарів — більше, ніж одна сторінка (12)."""
    products = [{**VALID_PRODUCT, 'name': f'Гра номер {n:02d}', 'price': 100 + n} for n in range(1, 16)]
    live = LiveServer(str(tmp_path / 'big.sqlite'), products).start()
    with playwright_api.sync_playwright() as p:
        browser = launch_browser(p)
        page = browser.new_page()
        page.goto(live.url + '/api-demo')
        page.wait_for_selector('.product')
        yield page
        browser.close()
    live.stop()


def test_load_more_appends_next_page(big_catalog_page):
    page = big_catalog_page
    expect(page.locator('.product')).to_have_count(12)
    expect(page.locator('#resultInfo')).to_have_text('Усього ігор: 15 · показано 12')

    page.click('#loadMoreBtn')

    expect(page.locator('.product')).to_have_count(15)
    expect(page.locator('#loadMoreBtn')).to_be_hidden()
    assert card_titles(page)[-1] == 'Гра номер 01'  # «спочатку нові» — перша додана остання


def test_load_more_still_works_after_adding_product(big_catalog_page):
    # Регресія: після «Показати ще» і додавання гри наступна сторінка приходила порожньою
    page = big_catalog_page
    page.click('#loadMoreBtn')
    expect(page.locator('.product')).to_have_count(15)

    page.fill('#name', 'Шістнадцята гра')
    page.fill('#price', '300')
    page.select_option('#category', 'Сімейні')
    page.click('#submitBtn')

    expect(page.locator('.product')).to_have_count(16)
    expect(page.locator('#resultInfo')).to_have_text('Усього ігор: 16')
    expect(page.locator('#loadMoreBtn')).to_be_hidden()
