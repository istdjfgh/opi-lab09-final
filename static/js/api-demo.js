// ============================================================
// СТОРІНКА /api-demo — головна логіка клієнтської частини.
// Список з фільтрами і довантаженням сторінок (GET), додавання (POST),
// редагування (PUT), копіювання і видалення (DELETE) товарів,
// обране (localStorage), відгуки, статистика, вивантаження CSV/JSON.
// ============================================================
import { api, ApiError } from './api-client.js';
import { loadFavorites, saveFavorites, toggleFavorite } from './favorites.js';
import { initReviews } from './reviews.js';
import { DEFAULT_LIMITS, toPayload, validateProduct } from './validation.js';
import {
    fillSelect, renderCategoryChart, renderLoadError, renderProducts, renderStats,
    setApiStatus, setFieldErrors, showLoading, showMessage,
} from './ui.js';

const SEARCH_DEBOUNCE_MS = 300;
const PAGE_SIZE = 12;
const COPY_SUFFIX = ' (копія)';

const form = document.getElementById('addForm');
const submitBtn = document.getElementById('submitBtn');
const cancelEditBtn = document.getElementById('cancelEditBtn');
const formTitle = document.getElementById('formTitle');
const searchInput = document.getElementById('searchInput');
const categoryFilter = document.getElementById('categoryFilter');
const sortSelect = document.getElementById('sortSelect');
const minPriceInput = document.getElementById('minPrice');
const maxPriceInput = document.getElementById('maxPrice');
const inStockOnly = document.getElementById('inStockOnly');
const favoritesOnlyBtn = document.getElementById('favoritesOnly');
const resetFiltersBtn = document.getElementById('resetFilters');
const exportCsv = document.getElementById('exportCsv');
const exportJson = document.getElementById('exportJson');
const loadMoreBtn = document.getElementById('loadMoreBtn');
const resultInfo = document.getElementById('resultInfo');
const descriptionInput = document.getElementById('description');
const descriptionCounter = document.getElementById('description-counter');
const confirmDialog = document.getElementById('confirmDialog');

// Стан сторінки. Змінюється лише через присвоєння нових об'єктів.
let state = {
    categories: [],
    limits: DEFAULT_LIMITS,
    editingId: null,
    favorites: loadFavorites(),
    favoritesOnly: false,
    page: 0,
    shown: 0,
    total: 0,
    requestNo: 0, // захист від «гонки» запитів: показуємо лише відповідь на останній
};
const setState = (changes) => { state = { ...state, ...changes }; };

/** Фільтри з панелі над списком (порожні значення api-client не передає). */
function currentFilters() {
    return {
        search: searchInput.value.trim(),
        category: categoryFilter.value,
        sort: sortSelect.value,
        min_price: minPriceInput.value.trim(),
        max_price: maxPriceInput.value.trim(),
        in_stock: inStockOnly.checked ? 1 : '',
        ids: state.favoritesOnly ? state.favorites : undefined,
    };
}

const isFiltered = (filters) => Boolean(filters.search || filters.category || filters.min_price
    || filters.max_price || filters.in_stock || filters.ids);

const handlers = {
    onEdit: (product) => fillForm(product, { editing: true }),
    onCopy: (product) => fillForm(product, { editing: false }),
    onDelete: confirmDelete,
    onReviews: (product) => openReviews(product),
    onFavorite: switchFavorite,
    isFavorite: (id) => state.favorites.includes(id),
};

const openReviews = initReviews({
    getLimits: () => state.limits,
    onChanged: () => Promise.all([loadData(), loadStats()]),
});

// ------------------------------------------------------------ завантаження

/** Довідники з /api/meta: категорії, варіанти сортування, обмеження полів. */
async function loadMeta() {
    try {
        const meta = await api.meta();
        setState({ categories: meta.categories, limits: meta.limits });
        const categoryOptions = meta.categories.map((name) => ({ value: name, label: name }));
        fillSelect(document.getElementById('category'), categoryOptions);
        fillSelect(categoryFilter, categoryOptions);
        fillSelect(sortSelect, meta.sort_options, { keepFirst: false });
        descriptionCounter.textContent = `0 / ${meta.limits.description_max}`;
        setApiStatus('online', 'API працює');
        return true;
    } catch (error) {
        // Повідомлення користувачу покаже loadData(), щоб не дублювати дві однакові помилки
        console.error('Помилка завантаження довідників:', error);
        setApiStatus('offline', 'API недоступне');
        return false;
    }
}

/** Статистика і діаграма — по всьому каталогу, незалежно від фільтрів. */
async function loadStats() {
    try {
        const stats = await api.stats();
        renderStats(stats);
        renderCategoryChart(stats.by_category, state.categories);
    } catch (error) {
        console.error('Помилка статистики:', error);
    }
}

function updateResultInfo(filters) {
    const counted = isFiltered(filters) ? `Знайдено: ${state.total}` : `Усього ігор: ${state.total}`;
    resultInfo.textContent = state.shown < state.total ? `${counted} · показано ${state.shown}` : counted;
    loadMoreBtn.hidden = state.shown >= state.total;
}

function updateExportLinks(filters) {
    exportCsv.href = api.exportUrl(filters, 'csv');
    exportJson.href = api.exportUrl(filters, 'json');
}

/**
 * Завантажує першу сторінку списку (append: false) або наступну («Показати ще»).
 * Після змін у каталозі перезавантажуються всі вже показані картки, щоб список не «стрибав».
 */
async function loadData({ append = false } = {}) {
    const requestNo = state.requestNo + 1;
    setState({ requestNo });
    const filters = currentFilters();
    // Перезавантаження бере стільки ж сторінок, скільки вже показано, ОДНИМ запитом:
    // розмір кратний PAGE_SIZE, тож наступна сторінка (page + 1) починається рівно після них.
    const pagesShown = Math.max(1, Math.ceil(state.shown / PAGE_SIZE));
    const page = append ? state.page + 1 : 1;
    const perPage = append ? PAGE_SIZE : pagesShown * PAGE_SIZE;
    updateExportLinks(filters);

    try {
        showLoading(true);
        loadMoreBtn.disabled = true;
        const { items, total } = await api.listPage(filters, page, perPage);
        if (requestNo !== state.requestNo) return; // прийшла застаріла відповідь

        renderProducts(items, handlers, { filtered: isFiltered(filters), append });
        const shown = (append ? state.shown : 0) + items.length;
        setState({ total, shown, page: append ? page : pagesShown });
        updateResultInfo(filters);
        setApiStatus('online', 'API працює');
    } catch (error) {
        if (requestNo !== state.requestNo) return;
        console.error('Помилка завантаження:', error);
        setApiStatus('offline', 'API недоступне');
        resultInfo.textContent = '';
        loadMoreBtn.hidden = true;
        if (!append) renderLoadError(error.message, loadAll);
        showMessage(`Помилка завантаження: ${error.message}`, 'error');
    } finally {
        if (requestNo === state.requestNo) {
            showLoading(false);
            loadMoreBtn.disabled = false;
        }
    }
}

/** Новий запит з першої сторінки (змінилися фільтри). */
function reloadFromStart() {
    setState({ shown: 0, page: 0 });
    return loadData();
}

async function loadAll() {
    if (!state.categories.length) await loadMeta();
    await Promise.all([reloadFromStart(), loadStats()]);
}

// ------------------------------------------------------------ форма

function readForm() {
    return {
        name: form.elements.name.value,
        price: form.elements.price.value,
        category: form.elements.category.value,
        players: form.elements.players.value,
        description: form.elements.description.value,
        in_stock: form.elements.in_stock.checked,
    };
}

function setFormMode(title, buttonText, highlighted) {
    formTitle.textContent = title;
    submitBtn.textContent = buttonText;
    cancelEditBtn.hidden = !highlighted;
    form.closest('.form-card').classList.toggle('editing', highlighted);
}

function resetForm() {
    form.reset();
    setFieldErrors(form, {});
    setState({ editingId: null });
    setFormMode('Додати гру', 'Додати', false);
    updateCounter();
}

/** Назва копії вкладається в ліміт довжини: «Довга назв… (копія)». */
function copyName(name) {
    const room = state.limits.name_max - COPY_SUFFIX.length;
    return (name.length > room ? name.slice(0, room - 1) + '…' : name) + COPY_SUFFIX;
}

/** Заповнює форму товаром: редагування (PUT) або нова гра на його основі (POST). */
function fillForm(product, { editing }) {
    setState({ editingId: editing ? product.id : null });
    form.elements.name.value = editing ? product.name : copyName(product.name);
    form.elements.price.value = product.price;
    form.elements.category.value = product.category;
    form.elements.players.value = product.players;
    form.elements.description.value = product.description;
    form.elements.in_stock.checked = product.in_stock;
    setFieldErrors(form, {});
    if (editing) setFormMode(`Редагування: ${product.name}`, 'Зберегти зміни', true);
    else setFormMode(`Нова гра на основі «${product.name}»`, 'Додати копію', true);
    updateCounter();
    form.scrollIntoView({ behavior: 'smooth', block: 'start' });
    form.elements.name.focus({ preventScroll: true });
}

async function saveProduct(payload) {
    const { editingId } = state;
    submitBtn.disabled = true;
    try {
        showLoading(true);
        const saved = editingId
            ? await api.updateProduct(editingId, payload)
            : await api.createProduct(payload);
        showMessage(editingId ? `Зміни в «${saved.name}» збережено.` : `Гру «${saved.name}» успішно додано!`, 'success');
        resetForm();
        await Promise.all([loadData(), loadStats()]);
    } catch (error) {
        console.error('Помилка збереження:', error);
        if (error instanceof ApiError && Object.keys(error.fields).length) {
            setFieldErrors(form, error.fields); // сервер підсвітив конкретні поля
        }
        if (error instanceof ApiError && error.status === 404) {
            resetForm();
            await loadData();
        }
        showMessage(`Помилка ${editingId ? 'збереження' : 'додавання'}: ${error.message}`, 'error');
    } finally {
        submitBtn.disabled = false;
        showLoading(false);
    }
}

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const values = readForm();
    const errors = validateProduct(values, state.categories, state.limits);
    setFieldErrors(form, errors);
    if (Object.keys(errors).length) {
        showMessage('Виправте помилки у формі — їх підсвічено червоним.', 'error');
        return;
    }
    await saveProduct(toPayload(values));
});

// Помилку поля прибираємо, щойно користувач почав його виправляти
form.addEventListener('input', (event) => {
    const field = event.target.name;
    const holder = field && document.getElementById(`${field}-error`);
    if (holder && holder.textContent) {
        holder.textContent = '';
        event.target.removeAttribute('aria-invalid');
    }
});

function updateCounter() {
    const max = state.limits.description_max;
    const length = descriptionInput.value.length;
    descriptionCounter.textContent = `${length} / ${max}`;
    descriptionCounter.classList.toggle('over', length > max);
}

descriptionInput.addEventListener('input', updateCounter);
cancelEditBtn.addEventListener('click', resetForm);

// ------------------------------------------------------------ видалення

function confirmDelete(product) {
    document.getElementById('confirmText').textContent =
        `«${product.name}» буде видалено з каталогу разом із відгуками. Цю дію не можна скасувати.`;
    confirmDialog.onclose = async () => {
        if (confirmDialog.returnValue === 'confirm') await removeProduct(product);
    };
    confirmDialog.showModal();
}

async function removeProduct(product) {
    try {
        showLoading(true);
        await api.deleteProduct(product.id);
        if (state.editingId === product.id) resetForm();
        if (state.favorites.includes(product.id)) storeFavorites(toggleFavorite(state.favorites, product.id));
        showMessage(`Гру «${product.name}» видалено.`, 'success');
    } catch (error) {
        console.error('Помилка видалення:', error);
        showMessage(`Помилка видалення: ${error.message}`, 'error');
    } finally {
        showLoading(false);
        await Promise.all([loadData(), loadStats()]);
    }
}

// ------------------------------------------------------------ обране

function storeFavorites(favorites) {
    setState({ favorites });
    saveFavorites(favorites);
    favoritesOnlyBtn.textContent = `♥ Обране (${favorites.length})`;
}

async function switchFavorite(product) {
    const added = !state.favorites.includes(product.id);
    storeFavorites(toggleFavorite(state.favorites, product.id));
    showMessage(added ? `«${product.name}» додано в обране.` : `«${product.name}» прибрано з обраного.`, 'info');
    await loadData(); // оновити сердечко (а в режимі «Обране» — прибрати картку)
}

favoritesOnlyBtn.addEventListener('click', () => {
    setState({ favoritesOnly: !state.favoritesOnly });
    favoritesOnlyBtn.setAttribute('aria-pressed', String(state.favoritesOnly));
    reloadFromStart();
});

// ------------------------------------------------------------ фільтри

let searchTimer;
const reloadLater = () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(reloadFromStart, SEARCH_DEBOUNCE_MS);
};
searchInput.addEventListener('input', reloadLater);
minPriceInput.addEventListener('input', reloadLater);
maxPriceInput.addEventListener('input', reloadLater);
categoryFilter.addEventListener('change', reloadFromStart);
sortSelect.addEventListener('change', reloadFromStart);
inStockOnly.addEventListener('change', reloadFromStart);
loadMoreBtn.addEventListener('click', () => loadData({ append: true }));
document.getElementById('refreshBtn').addEventListener('click', loadAll);

resetFiltersBtn.addEventListener('click', () => {
    [searchInput, minPriceInput, maxPriceInput].forEach((input) => { input.value = ''; });
    categoryFilter.value = '';
    sortSelect.value = 'newest';
    inStockOnly.checked = false;
    setState({ favoritesOnly: false });
    favoritesOnlyBtn.setAttribute('aria-pressed', 'false');
    reloadFromStart();
});

// ------------------------------------------------------------ ініціалізація

storeFavorites(state.favorites);
loadAll();
