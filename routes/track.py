"""Відстеження замовлення /track і кнопка «Повторити замовлення» (учасник 1).

Клієнт вводить номер замовлення і телефон. Якщо вони збігаються, показуємо статус із прогресом і позиції.
Помилка пошуку ЗАВЖДИ однакова («не знайдено»): так не можна дізнатися, чи існує замовлення з таким номером
і чи правильний телефон (інакше номери замовлень можна було б перебирати).
Додатково кількість невдалих спроб з однієї IP-адреси обмежена (MAX_FAILURES за WINDOW_SECONDS).

Після успішної перевірки id замовлення запамʼятовується в session['tracked_orders']; лише для таких
замовлень працює «Повторити замовлення» (POST /track/<id>/repeat), що додає ті самі позиції в кошик.
"""
import hmac
import re
import time

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from models import ORDER_STATUSES, query_db
from .cart import MAX_QUANTITY, save_cart
from .orders import normalize_phone

bp = Blueprint('track', __name__)

# Етапи виконання по порядку; «cancelled» у прогресі не показується, для нього окреме повідомлення.
PROGRESS_STEPS = ('new', 'preparing', 'delivering', 'done')

MSG_EMPTY = 'Введіть номер замовлення і номер телефону.'
MSG_BAD_FORMAT = 'Введіть номер замовлення цифрами і телефон у форматі +380501112233.'
MSG_NOT_FOUND = 'Замовлення з такими даними не знайдено. Перевірте номер замовлення і телефон.'
MSG_TOO_MANY = 'Забагато невдалих спроб. Спробуйте ще раз за кілька хвилин.'

MAX_FAILURES = 10
WINDOW_SECONDS = 300
MAX_REMEMBERED_ORDERS = 20

# ip -> час невдалих спроб (time.monotonic()). Зберігається в памʼяті процесу, як і в auth.py.
FAILED_LOOKUPS = {}


def reset_failures():
    FAILED_LOOKUPS.clear()


def _recent_failures(key):
    fresh = [t for t in FAILED_LOOKUPS.get(key, []) if time.monotonic() - t < WINDOW_SECONDS]
    FAILED_LOOKUPS[key] = fresh
    return fresh


def phone_key(phone):
    """Ключ для порівняння телефонів: лише цифри, останні 9. Тоді '0501112233', '380501112233' і
    '+38 (050) 111-22-33' вважаються одним номером."""
    return re.sub(r'\D', '', phone)[-9:]


def parse_order_number(raw):
    """'42', '#42' або '№42' -> 42; інакше None (не більше 9 цифр, щоб не переповнити INTEGER у SQLite)."""
    match = re.fullmatch(r'[#№]?\s*(\d{1,9})', raw.strip())
    return int(match.group(1)) if match else None


def build_progress(status):
    """Список етапів для шаблону: [{'key', 'label', 'state'}], state = done | current | todo.
    Для скасованого замовлення прогресу немає (повертає порожній список)."""
    if status not in PROGRESS_STEPS:
        return []
    current = PROGRESS_STEPS.index(status)
    steps = []
    for index, key in enumerate(PROGRESS_STEPS):
        if index < current or (key == status and key == 'done'):
            state = 'done'
        elif index == current:
            state = 'current'
        else:
            state = 'todo'
        steps.append({'key': key, 'label': ORDER_STATUSES[key], 'state': state})
    return steps


def find_order(order_number, phone):
    """Повертає замовлення, якщо номер і телефон збігаються, інакше None."""
    order = query_db(
        'SELECT o.id, o.status, o.address, o.comment, o.total, o.promo_code, o.discount, o.created_at, '
        'c.name AS customer_name, c.phone AS customer_phone '
        'FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = ?',
        (order_number,), one=True)
    if order is None:
        return None
    stored = phone_key(order['customer_phone']).encode()
    given = phone_key(phone).encode()
    return order if hmac.compare_digest(stored, given) else None


def load_order_items(order_id):
    return query_db(
        'SELECT oi.product_id, p.name, p.name_en, oi.quantity, oi.price_at_order, '
        'ROUND(oi.quantity * oi.price_at_order, 2) AS line_total '
        'FROM order_items oi JOIN products p ON p.id = oi.product_id '
        'WHERE oi.order_id = ? ORDER BY oi.id', (order_id,))


def remember_order(order_id):
    tracked = [i for i in session.get('tracked_orders', []) if i != order_id]
    tracked.append(order_id)
    session['tracked_orders'] = tracked[-MAX_REMEMBERED_ORDERS:]


def render_form(form, error=None, order=None, order_items=None, status_code=200):
    return render_template(
        'track.html', form=form, error=error, order=order, order_items=order_items or [],
        statuses=ORDER_STATUSES, progress=build_progress(order['status']) if order else [],
    ), status_code


@bp.route('/track', methods=['GET', 'POST'])
def track():
    form = {'order_number': '', 'phone': ''}
    if request.method == 'GET':
        return render_form(form)

    form = {key: request.form.get(key, '').strip() for key in form}
    if not form['order_number'] or not form['phone']:
        return render_form(form, MSG_EMPTY, status_code=400)

    order_number = parse_order_number(form['order_number'])
    phone_digits = re.sub(r'\D', '', form['phone'])
    if order_number is None or not 10 <= len(phone_digits) <= 13:
        return render_form(form, MSG_BAD_FORMAT, status_code=400)

    client_key = request.remote_addr or 'unknown'
    if len(_recent_failures(client_key)) >= MAX_FAILURES:
        return render_form(form, MSG_TOO_MANY, status_code=429)

    order = find_order(order_number, normalize_phone(form['phone']))
    if order is None:
        FAILED_LOOKUPS.setdefault(client_key, []).append(time.monotonic())
        return render_form(form, MSG_NOT_FOUND, status_code=404)

    remember_order(order['id'])
    return render_form(form, order=order, order_items=load_order_items(order['id']))


@bp.route('/track/<int:order_id>/repeat', methods=['POST'])
def repeat_order(order_id):
    """Додає позиції замовлення в кошик (до наявних). Лише для замовлень, які користувач уже відшукав у цій сесії."""
    if order_id not in session.get('tracked_orders', []):
        flash('Спочатку знайдіть замовлення за номером і телефоном.')
        return redirect(url_for('track.track'))

    cart = dict(session.get('cart', {}))
    added, unavailable = 0, []
    for item in load_order_items(order_id):
        product = query_db('SELECT id, name, is_available FROM products WHERE id = ?',
                           (item['product_id'],), one=True)
        if product is None or not product['is_available']:
            unavailable.append(item['name'])
            continue
        key = str(product['id'])
        cart[key] = min(int(cart.get(key, 0)) + item['quantity'], MAX_QUANTITY)
        added += 1

    if added:
        save_cart(cart)
        flash(f'Позиції із замовлення №{order_id} додано в кошик ({added}).')
    else:
        flash('Жодна позиція із цього замовлення зараз недоступна.')
    if unavailable:
        flash('Недоступні й не додані: ' + ', '.join(unavailable) + '.')
    return redirect(url_for('cart.view_cart') if added else url_for('track.track'))
