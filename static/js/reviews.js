// ============================================================
// ВІДГУКИ: діалог зі списком відгуків товару і формою оцінки.
// GET /api/products/<id>/reviews, POST /api/products/<id>/reviews.
// ============================================================
import { api, ApiError } from './api-client.js';
import { validateReview } from './validation.js';
import { el, reviewsSummary, setFieldErrors, showMessage, starsText } from './ui.js';

const dateFormat = new Intl.DateTimeFormat('uk-UA', { dateStyle: 'medium' });

/** Дата з бази ('2026-12-08 14:05:09') у вигляді «8 груд. 2026 р.». */
function formatDate(stamp) {
    const date = new Date(stamp.replace(' ', 'T'));
    return Number.isNaN(date.getTime()) ? stamp : dateFormat.format(date);
}

function reviewItem(review) {
    const item = el('li', 'review');
    const head = el('div', 'review-head');
    const stars = el('span', 'review-stars', starsText(review.rating));
    stars.setAttribute('aria-label', `Оцінка ${review.rating} з 5`);
    head.append(el('strong', null, review.author), stars, el('span', 'review-date', formatDate(review.created_at)));
    item.append(head);
    if (review.text) item.append(el('p', 'review-text', review.text));
    return item;
}

function renderSummary(holder, product) {
    holder.textContent = product.reviews_count
        ? `Середня оцінка ${reviewsSummary(product)}`
        : 'Відгуків ще немає — будьте першим!';
}

/**
 * Підключає діалог відгуків. getLimits() — актуальні обмеження з /api/meta,
 * onChanged(product) — викликається після нового відгуку (оновити картку й статистику).
 * Повертає функцію open(product).
 */
export function initReviews({ getLimits, onChanged }) {
    const dialog = document.getElementById('reviewsDialog');
    const title = document.getElementById('reviewsTitle');
    const summary = document.getElementById('reviewsSummary');
    const list = document.getElementById('reviewsList');
    const form = document.getElementById('reviewForm');
    const submit = document.getElementById('reviewSubmit');
    let current = null;

    async function loadList() {
        list.replaceChildren(el('li', 'review-empty', 'Завантаження…'));
        try {
            const reviews = await api.listReviews(current.id);
            list.replaceChildren(...(reviews.length ? reviews.map(reviewItem) : [el('li', 'review-empty', 'Тут поки порожньо.')]));
        } catch (error) {
            list.replaceChildren(el('li', 'review-empty error', `Не вдалося завантажити відгуки: ${error.message}`));
        }
    }

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const values = {
            author: form.elements.author.value,
            rating: form.elements.rating.value,
            text: form.elements.text.value,
        };
        const errors = validateReview(values, getLimits());
        setFieldErrors(form, errors);
        if (Object.keys(errors).length) return;

        submit.disabled = true;
        try {
            const { product } = await api.createReview(current.id, {
                author: values.author.trim(), rating: Number(values.rating), text: values.text.trim(),
            });
            current = product;
            form.reset();
            renderSummary(summary, product);
            await loadList();
            showMessage(`Дякуємо! Відгук про «${product.name}» додано.`, 'success');
            onChanged(product);
        } catch (error) {
            if (error instanceof ApiError && Object.keys(error.fields).length) setFieldErrors(form, error.fields);
            showMessage(`Помилка відгуку: ${error.message}`, 'error');
        } finally {
            submit.disabled = false;
        }
    });

    document.getElementById('reviewsClose').addEventListener('click', () => dialog.close());

    return function open(product) {
        current = product;
        title.textContent = `Відгуки: ${product.name}`;
        renderSummary(summary, product);
        form.reset();
        setFieldErrors(form, {});
        dialog.showModal();
        loadList();
    };
}
