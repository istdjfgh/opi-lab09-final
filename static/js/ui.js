// ============================================================
// ВІДОБРАЖЕННЯ: повідомлення, індикатор завантаження, картки товарів,
// статистика і діаграма категорій.
// Дані від користувача вставляються лише через textContent —
// HTML-код, введений у форму, ніколи не виконається на сторінці (захист від XSS).
// ============================================================

const MESSAGE_TIMEOUT_MS = 5000;
const priceFormat = new Intl.NumberFormat('uk-UA', { style: 'currency', currency: 'UAH', maximumFractionDigits: 2 });

export const formatPrice = (value) => priceFormat.format(value);

const pluralRules = new Intl.PluralRules('uk-UA');
const PLURAL_INDEX = { one: 0, few: 1, many: 2, other: 2 };
const REVIEW_FORMS = ['відгук', 'відгуки', 'відгуків'];

/** Українська форма слова: pluralize(3, ['відгук', 'відгуки', 'відгуків']) -> 'відгуки'. */
export const pluralize = (count, forms) => forms[PLURAL_INDEX[pluralRules.select(count)]];

/** «★★★★☆» для оцінки (округлення до цілої зірки). */
export function starsText(rating) {
    const full = Math.round(rating);
    return '★'.repeat(full) + '☆'.repeat(5 - full);
}

/** «4.5 з 5 · 3 відгуки» для товару з відгуками. */
export const reviewsSummary = (product) =>
    `${product.rating} з 5 · ${product.reviews_count} ${pluralize(product.reviews_count, REVIEW_FORMS)}`;

/** Створює елемент з класом і текстом (текст — завжди через textContent). */
export function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

// ------------------------------------------------------------ повідомлення

/**
 * Показує спливне повідомлення.
 * type: 'success' | 'error' | 'info'. Зникає через 5 с або після натискання ✕.
 */
export function showMessage(text, type = 'info') {
    const region = document.getElementById('message');
    const toast = el('div', `toast ${type}`);
    toast.setAttribute('role', type === 'error' ? 'alert' : 'status');

    const icon = { success: '✅', error: '❌', info: 'ℹ️' }[type] || 'ℹ️';
    const close = el('button', 'toast-close', '✕');
    close.type = 'button';
    close.setAttribute('aria-label', 'Закрити повідомлення');

    toast.append(el('span', 'toast-icon', icon), el('span', 'toast-text', text), close);
    region.append(toast);
    requestAnimationFrame(() => toast.classList.add('show'));

    const remove = () => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 250);
    };
    close.addEventListener('click', remove);
    setTimeout(remove, MESSAGE_TIMEOUT_MS);
}

export function showLoading(show) {
    document.getElementById('loading').classList.toggle('show', show);
    document.getElementById('dataList').setAttribute('aria-busy', String(show));
}

export function setApiStatus(state, text) {
    const status = document.getElementById('apiStatus');
    status.dataset.state = state; // online | offline | checking
    status.querySelector('.api-status-text').textContent = text;
}

// ------------------------------------------------------------ помилки полів

/** Поле форми або, для групи радіокнопок (оцінка-зірки), їхній fieldset. */
function fieldTarget(form, field) {
    const input = form.elements.namedItem(field);
    if (input instanceof RadioNodeList) return input[0]?.closest('fieldset') || null;
    return input;
}

export function setFieldErrors(form, errors) {
    form.querySelectorAll('.field-error').forEach((node) => { node.textContent = ''; });
    form.querySelectorAll('[aria-invalid]').forEach((node) => node.removeAttribute('aria-invalid'));

    Object.entries(errors).forEach(([field, text]) => {
        const target = fieldTarget(form, field);
        const holder = form.querySelector(`#${field}-error`);
        if (target) target.setAttribute('aria-invalid', 'true');
        if (holder) holder.textContent = text;
    });

    const first = Object.keys(errors).map((field) => fieldTarget(form, field)).find(Boolean);
    if (first) (first.matches('fieldset') ? first.querySelector('input') : first).focus();
}

// ------------------------------------------------------------ список товарів

function smallButton(className, text, label, onClick) {
    const button = el('button', `btn btn-small ${className}`, text);
    button.type = 'button';
    button.setAttribute('aria-label', label);
    button.addEventListener('click', onClick);
    return button;
}

function ratingButton(product, onReviews) {
    const rated = product.reviews_count > 0;
    const text = rated ? `${starsText(product.rating)} ${reviewsSummary(product)}` : '☆ Оцінити першим';
    const button = smallButton('rating-btn', text, `Відгуки про «${product.name}»`, () => onReviews(product));
    button.classList.toggle('rated', rated);
    return button;
}

function favoriteButton(product, isFavorite, onFavorite) {
    const button = smallButton('fav-btn', isFavorite ? '♥' : '♡',
        isFavorite ? `Прибрати «${product.name}» з обраного` : `Додати «${product.name}» в обране`,
        () => onFavorite(product));
    button.setAttribute('aria-pressed', String(isFavorite));
    button.title = isFavorite ? 'В обраному' : 'Додати в обране';
    return button;
}

function productCard(product, handlers) {
    const { onEdit, onDelete, onCopy, onReviews, onFavorite, isFavorite } = handlers;
    const card = el('article', 'product');
    card.dataset.id = product.id;

    const head = el('div', 'product-head');
    head.append(
        el('span', 'badge', product.category),
        el('span', `stock ${product.in_stock ? 'in' : 'out'}`, product.in_stock ? 'В наявності' : 'Немає'),
        favoriteButton(product, isFavorite(product.id), onFavorite),
    );

    const title = el('h3', 'product-title', product.name || 'Без назви');
    const description = el('p', 'product-desc', product.description || 'Опис ще не додано.');

    const meta = el('div', 'product-meta');
    meta.append(el('span', 'price', formatPrice(product.price)));
    if (product.players) meta.append(el('span', 'players', `👥 ${product.players}`));

    const actions = el('div', 'product-actions');
    actions.append(
        smallButton('btn-ghost', '✏️ Редагувати', `Редагувати «${product.name}»`, () => onEdit(product)),
        smallButton('btn-ghost', '⧉ Копія', `Створити копію «${product.name}»`, () => onCopy(product)),
        smallButton('btn-danger-ghost', '🗑 Видалити', `Видалити «${product.name}»`, () => onDelete(product)),
    );

    card.append(head, title, ratingButton(product, onReviews), description, meta, actions);
    return card;
}

function emptyState(filtered) {
    const empty = el('div', 'empty-state');
    empty.append(
        el('p', 'empty-icon', filtered ? '🔍' : '📭'),
        el('p', null, filtered
            ? 'За вашим запитом нічого не знайдено. Змініть пошук або фільтр.'
            : 'Даних поки немає. Додайте першу гру через форму!'),
    );
    return empty;
}

/**
 * Показує список товарів або «порожній стан», якщо їх немає.
 * append: true — дописати картки в кінець (кнопка «Показати ще»), а не замінити список.
 */
export function renderProducts(items, handlers, { filtered = false, append = false } = {}) {
    const container = document.getElementById('dataList');
    const cards = (items || []).map((product) => productCard(product, handlers));
    if (append) {
        container.append(...cards);
    } else {
        container.replaceChildren(...(cards.length ? cards : [emptyState(filtered)]));
    }
}

/** Стан помилки замість списку — з кнопкою повторної спроби. */
export function renderLoadError(message, onRetry) {
    const container = document.getElementById('dataList');
    const box = el('div', 'error-state');
    const retry = el('button', 'btn btn-primary', '↻ Спробувати знову');
    retry.type = 'button';
    retry.addEventListener('click', onRetry);
    box.append(el('p', 'empty-icon', '⚠️'), el('p', 'error-title', 'Не вдалося завантажити каталог'),
        el('p', null, message), retry);
    container.replaceChildren(box);
}

// ------------------------------------------------------------ статистика

/** Картки статистики з GET /api/stats (рахує сервер по всьому каталогу). */
export function renderStats(stats) {
    document.getElementById('statTotal').textContent = String(stats.total);
    document.getElementById('statInStock').textContent = String(stats.in_stock);
    document.getElementById('statAvg').textContent = stats.avg_price === null ? '—' : formatPrice(stats.avg_price);
    document.getElementById('statRating').textContent = stats.avg_rating === null ? '—' : `${stats.avg_rating} ★`;
}

/**
 * Горизонтальна діаграма «ігор у категорії». Порядок — як у довіднику категорій,
 * ширина смуги — частка від найбільшої категорії.
 */
export function renderCategoryChart(byCategory, categories) {
    const chart = document.getElementById('categoryChart');
    const names = categories.length ? categories : Object.keys(byCategory);
    const max = Math.max(1, ...names.map((name) => byCategory[name] || 0));

    const rows = names.map((name) => {
        const count = byCategory[name] || 0;
        const row = el('li', 'bar-row');
        const track = el('span', 'bar-track');
        const fill = el('span', 'bar-fill');
        fill.style.width = `${(count / max) * 100}%`; // CSSOM дозволено CSP, inline-атрибут style — ні
        track.setAttribute('aria-hidden', 'true');
        track.append(fill);
        row.append(el('span', 'bar-label', name), track, el('span', 'bar-value', String(count)));
        return row;
    });
    chart.replaceChildren(...rows);
}

export function fillSelect(select, options, { keepFirst = true } = {}) {
    const first = keepFirst ? select.options[0] : null;
    select.replaceChildren(...(first ? [first] : []));
    options.forEach(({ value, label }) => select.append(new Option(label, value)));
}
