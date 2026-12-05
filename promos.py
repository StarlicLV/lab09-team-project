"""Промокоди: одна спільна перевірка для сайту (routes/orders.py) і REST API (api/v1/orders.py).

Промокод може мати обмеження (стовпці з MIGRATIONS у models.py):
    is_active        вимкнений код не діє;
    expires_at       останній день дії у форматі РРРР-ММ-ДД (включно); порожнє значення = без терміну;
    max_uses         скільки разів код можна використати; порожнє значення = без ліміту;
    used_count       скільки разів код уже використано;
    min_order_total  мінімальна сума замовлення (до знижки); 0 = без обмеження.

Порядок використання при оформленні замовлення:
    1. validate_promo(code, subtotal)  - повертає (промокод, None) або (None, текст помилки);
    2. calc_discount(subtotal, promo)  - сума знижки;
    3. reserve_promo_use(db, promo)    - у тій самій транзакції, що й INSERT замовлення, збільшує used_count.
       Умова «used_count < max_uses» перевіряється в самому UPDATE, тому два одночасні замовлення
       не можуть використати останнє використання двічі.
"""
from datetime import date

from models import query_db

MSG_NOT_FOUND = 'Промокод не існує або вимкнений.'
MSG_EXPIRED = 'Термін дії промокоду минув.'
MSG_EXHAUSTED = 'Ліміт використань цього промокоду вичерпано.'
MSG_UNAVAILABLE = 'Промокод більше не можна використати.'   # його вимкнули або ліміт вичерпався під час оформлення


class PromoError(ValueError):
    """Промокод не можна застосувати (наприклад, ліміт вичерпався під час оформлення)."""


def find_active_promo(code):
    """Повертає активний промокод (рядок БД) або None. Код порівнюється без урахування регістру."""
    return query_db(
        'SELECT * FROM promo_codes WHERE code = ? AND is_active = 1',
        (code.strip().upper(),), one=True)


def min_total_message(min_order_total):
    return f'Мінімальна сума замовлення для цього промокоду — {min_order_total:.2f} грн.'


def promo_problem(promo, subtotal=None, today=None):
    """Перевіряє обмеження вже знайденого промокоду. Повертає текст помилки або None, якщо код підходить.

    subtotal - сума замовлення до знижки; якщо None, мінімальну суму не перевіряємо.
    today - дата для перевірки терміну (для тестів); за замовчуванням сьогодні.
    """
    expires_at = promo['expires_at']
    if expires_at:
        try:
            last_day = date.fromisoformat(str(expires_at)[:10])
        except ValueError:
            return MSG_EXPIRED      # зіпсована дата: безпечніше вважати код недійсним
        if (today or date.today()) > last_day:
            return MSG_EXPIRED

    max_uses = promo['max_uses']
    if max_uses is not None and promo['used_count'] >= max_uses:
        return MSG_EXHAUSTED

    min_total = promo['min_order_total'] or 0
    if subtotal is not None and subtotal < min_total:
        return min_total_message(min_total)
    return None


def validate_promo(code, subtotal=None, finder=None, today=None):
    """Повна перевірка коду. Повертає (promo, None) або (None, повідомлення про помилку).

    finder - функція пошуку промокоду за кодом (за замовчуванням find_active_promo);
    параметр потрібен, щоб перевірку можна було тестувати без бази даних.
    """
    promo = (finder or find_active_promo)(code)
    if promo is None:
        return None, MSG_NOT_FOUND
    problem = promo_problem(promo, subtotal, today)
    if problem:
        return None, problem
    return promo, None


def calc_discount(subtotal, promo):
    """Сума знижки в гривнях (0, якщо промокоду немає)."""
    if not promo:
        return 0
    return round(subtotal * promo['discount_percent'] / 100, 2)


def reserve_promo_use(db, promo):
    """Займає одне використання промокоду. Викликається в транзакції створення замовлення.

    Повертає False, якщо за цей час код вимкнули або ліміт вичерпався (тоді замовлення треба скасувати).
    """
    cursor = db.execute(
        'UPDATE promo_codes SET used_count = used_count + 1 '
        'WHERE id = ? AND is_active = 1 AND (max_uses IS NULL OR used_count < max_uses)',
        (promo['id'],))
    return cursor.rowcount == 1
