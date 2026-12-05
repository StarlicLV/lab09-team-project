"""Рейтинг товарів (учасник 1).

Оцінка від 1 до 5 зберігається в таблиці product_ratings. Захист від повторної оцінки: id оціненого
товару запамʼятовується в session['rated'] = {product_id: оцінка}, тому з одного браузера (сесії)
товар можна оцінити лише один раз.

Картка товару (templates/_card_rating.html) отримує дані через дві функції, доступні в усіх шаблонах:
    rating_summary(product_id)  ->  {'average': 4.3 або None, 'count': 12}
    my_rating(product_id)       ->  оцінка користувача (1-5) або None
Усі середні значення читаються одним запитом на сторінку, тому меню не робить окремий запит на кожну картку.
"""
from urllib.parse import urlsplit

from flask import Blueprint, abort, g, redirect, request, session, url_for

from models import execute_db, query_db

bp = Blueprint('ratings', __name__)

MIN_RATING = 1
MAX_RATING = 5


def load_rating_stats():
    """Повертає {product_id: (середня, кількість)} для всіх товарів; запит виконується раз на запит."""
    if 'rating_stats' not in g:
        rows = query_db(
            'SELECT product_id, COUNT(*) AS cnt, AVG(rating) AS avg_rating '
            'FROM product_ratings GROUP BY product_id')
        g.rating_stats = {row['product_id']: (round(row['avg_rating'], 1), row['cnt']) for row in rows}
    return g.rating_stats


@bp.app_template_global()
def rating_summary(product_id):
    average, count = load_rating_stats().get(product_id, (None, 0))
    return {'average': average, 'count': count}


@bp.app_template_global()
def my_rating(product_id):
    value = session.get('rated', {}).get(str(product_id))
    return value if isinstance(value, int) and MIN_RATING <= value <= MAX_RATING else None


def parse_rating(raw):
    """'4' -> 4; усе, що не є цілим числом від 1 до 5, -> None."""
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if MIN_RATING <= value <= MAX_RATING else None


def back_url(product_id):
    """Повертає користувача на сторінку, звідки він оцінював (лише в межах сайту), до потрібної картки."""
    target = url_for('shop.menu')
    referrer = request.referrer
    if referrer:
        parts = urlsplit(referrer)
        # приймаємо лише адреси цього ж сайту (захист від open redirect через підроблений Referer)
        if parts.netloc == request.host and parts.path.startswith('/') and not parts.path.startswith('//'):
            target = parts.path + (f'?{parts.query}' if parts.query else '')
    return f'{target}#rating-{product_id}'


@bp.route('/rate/<int:product_id>', methods=['POST'])
def rate_product(product_id):
    if query_db('SELECT id FROM products WHERE id = ?', (product_id,), one=True) is None:
        abort(404)

    rating = parse_rating(request.form.get('rating'))
    rated = dict(session.get('rated', {}))
    # Некоректну оцінку й повторну оцінку тихо ігноруємо: форма цього не дозволяє, лише ручний запит
    if rating is not None and str(product_id) not in rated:
        execute_db('INSERT INTO product_ratings (product_id, rating) VALUES (?, ?)', (product_id, rating))
        rated[str(product_id)] = rating
        session['rated'] = rated
    return redirect(back_url(product_id))
