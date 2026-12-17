// ============================================================
// ОБРАНЕ: номери товарів у localStorage браузера.
// Сервер про обране не знає — список показується через
// GET /api/products?ids=1,5,9 (параметр ids).
// ============================================================

export const FAVORITES_KEY = 'kubyk:favorites';

/** Читає обране; зіпсований або чужий вміст сховища перетворюється на порожній список. */
export function loadFavorites(storage = window.localStorage) {
    try {
        const ids = JSON.parse(storage.getItem(FAVORITES_KEY) || '[]');
        return Array.isArray(ids) ? ids.filter(Number.isInteger) : [];
    } catch {
        return [];
    }
}

/** Новий масив: товар додано, якщо його не було, або прибрано, якщо був (вхідний масив не змінюється). */
export function toggleFavorite(ids, id) {
    return ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id];
}

/** Зберігає обране. Приватний режим або повне сховище не мають ламати сторінку. */
export function saveFavorites(ids, storage = window.localStorage) {
    try {
        storage.setItem(FAVORITES_KEY, JSON.stringify(ids));
        return true;
    } catch (error) {
        console.warn('Не вдалося зберегти обране:', error);
        return false;
    }
}
