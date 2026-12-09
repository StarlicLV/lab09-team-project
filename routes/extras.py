"""Частина учасника 2: каталог меню (пошук, фільтри, сортування, пагінація),
статистика в адмінці, експорт замовлень у CSV, улюблені товари.

Адреси /admin/* закриваються входом глобальним before_request з auth.py,
тому окремий декоратор тут не потрібен.
"""

import csv
import io
import re
import sqlite3
from math import ceil
from datetime import date

from flask import (Blueprint, Response, abort, jsonify, render_template,
                   request, session)

from models import ORDER_STATUSES, get_db, query_db

bp = Blueprint('extras', __name__)

DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
FAVORITES_LIMIT = 100
# Скасовані замовлення не рахуємо у виторгу.
REVENUE_STATUSES = ('new', 'preparing', 'delivering', 'done')


def _valid_date(value):
    """'2026-12-06' -> рядок або None; перевіряє, що така дата існує."""
    if not value or not DATE_RE.match(value):
        return None
    try:
        date.fromisoformat(value)
    except ValueError:
        return None
    return value


def _csv_safe(value):
    """Захист від CSV-ін’єкції: клітинки на =, +, -, @ Excel виконав би як формулу."""
    text = '' if value is None else str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


# ---------- Меню: фільтри, сортування, пагінація ----------

PER_PAGE = 8
MAX_PAGE_SIZE = 50

# Ключ у URL -> фрагмент ORDER BY. Користувацький текст у SQL не потрапляє.
SORTS = {
    'name': 'p.name COLLATE NOCASE ASC',
    'price_asc': 'p.price ASC, p.name COLLATE NOCASE ASC',
    'price_desc': 'p.price DESC, p.name COLLATE NOCASE ASC',
    'rating': 'avg_rating DESC, rating_count DESC, p.name COLLATE NOCASE ASC',
    'new': 'p.id DESC',
}
DEFAULT_SORT = 'name'


def _to_float(value):
    """Повертає невід’ємне число або None (порожньо, текст, nan, inf, мінус)."""
    try:
        number = float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')) or number < 0:
        return None
    return number


def _to_page(value):
    try:
        page = int(value)
    except (TypeError, ValueError):
        return 1
    return min(max(page, 1), 100000)


def parse_filters(args):
    """Нормалізує параметри запиту. Некоректні значення мовчки замінюються типовими."""
    sort = args.get('sort', DEFAULT_SORT)
    if sort not in SORTS:
        sort = DEFAULT_SORT
    min_price = _to_float(args.get('min_price'))
    max_price = _to_float(args.get('max_price'))
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price, max_price = max_price, min_price  # поміняли місцями, а не віддали порожньо
    return {
        'q': (args.get('q') or '').strip()[:80],
        'category': (args.get('category') or '').strip()[:60],
        'min_price': min_price,
        'max_price': max_price,
        'only_available': args.get('only_available') in ('1', 'on', 'true'),
        'sort': sort,
        'page': _to_page(args.get('page')),
    }


def _ulower(value):
    """lower() для Unicode: вбудований в SQLite працює лише з латиницею."""
    return value.lower() if isinstance(value, str) else ''


def _like(text):
    """Екранує % і _ , щоб пошук «50%» не працював як шаблон."""
    escaped = text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{escaped.lower()}%'


def get_menu_page(args, per_page=PER_PAGE):
    """Повертає dict: products, categories, filters, page, pages, total, per_page."""
    f = parse_filters(args)
    per_page = max(1, min(int(per_page), MAX_PAGE_SIZE))

    where, params = [], []
    if f['q']:
        get_db().create_function('ulower', 1, _ulower, deterministic=True)
        where.append(
            "(ulower(p.name) LIKE ? ESCAPE '\\' OR ulower(p.description) LIKE ? ESCAPE '\\' "
            "OR ulower(p.name_en) LIKE ? ESCAPE '\\' OR ulower(p.description_en) LIKE ? ESCAPE '\\')"
        )
        like = _like(f['q'])
        params += [like, like, like, like]
    if f['category']:
        where.append('p.category = ?')
        params.append(f['category'])
    if f['min_price'] is not None:
        where.append('p.price >= ?')
        params.append(f['min_price'])
    if f['max_price'] is not None:
        where.append('p.price <= ?')
        params.append(f['max_price'])
    if f['only_available']:
        where.append('p.is_available = 1')
    where_sql = ('WHERE ' + ' AND '.join(where)) if where else ''

    total = query_db(f'SELECT COUNT(*) AS n FROM products p {where_sql}', params, one=True)['n']
    pages = max(1, ceil(total / per_page))
    page = min(f['page'], pages)  # сторінка поза межами -> остання, а не порожня

    products = query_db(
        f'''SELECT p.*,
                   IFNULL(ROUND(AVG(r.rating), 1), 0) AS avg_rating,
                   COUNT(r.id) AS rating_count
            FROM products p
            LEFT JOIN product_ratings r ON r.product_id = p.id
            {where_sql}
            GROUP BY p.id
            ORDER BY {SORTS[f['sort']]}
            LIMIT ? OFFSET ?''',
        params + [per_page, (page - 1) * per_page],
    )
    categories = [r['category'] for r in query_db(
        'SELECT DISTINCT category FROM products ORDER BY category COLLATE NOCASE')]
    f['page'] = page
    return {'products': products, 'categories': categories, 'filters': f,
            'page': page, 'pages': pages, 'total': total, 'per_page': per_page}


def page_url_args(filters, **override):
    """Параметри для посилань пагінації: зберігає всі фільтри й міняє лише потрібне."""
    data = {k: v for k, v in filters.items()
            if v not in (None, '', False) and not (k == 'sort' and v == DEFAULT_SORT)}
    if data.get('only_available') is True:
        data['only_available'] = '1'
    data.update(override)
    if data.get('page') == 1:
        data.pop('page')
    return data


# ---------- Індекси (створюються самі, редагувати schema.sql не потрібно) ----------

INDEXES = (
    'CREATE INDEX IF NOT EXISTS idx_products_category ON products (category)',
    'CREATE INDEX IF NOT EXISTS idx_products_available ON products (is_available)',
    'CREATE INDEX IF NOT EXISTS idx_orders_created_at ON orders (created_at)',
    'CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status)',
    'CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items (order_id)',
    'CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items (product_id)',
)


@bp.before_app_request
def ensure_indexes():
    """Один раз за запуск додає індекси; IF NOT EXISTS робить це безпечним для наявної бази."""
    from flask import current_app
    if current_app.extensions.get('p2_indexes'):
        return
    try:
        db = get_db()
        for sql in INDEXES:
            db.execute(sql)
        db.commit()
        current_app.extensions['p2_indexes'] = True
    except sqlite3.Error:
        pass  # таблиць ще немає (init_db не виконано), спробуємо на наступному запиті


# ---------- Каталог з фільтрами ----------

@bp.route('/catalog')
def catalog():
    """Меню з пошуком, фільтрами, сортуванням і пагінацією (дані з БД)."""
    return render_template('catalog.html', menu=get_menu_page(request.args), favorites_mode=False)


# ---------- Статистика ----------

def collect_stats(days=30):
    placeholders = ','.join('?' * len(REVENUE_STATUSES))
    revenue = query_db(
        f'''SELECT date(created_at) AS day, ROUND(SUM(total), 2) AS revenue, COUNT(*) AS orders
            FROM orders
            WHERE status IN ({placeholders})
              AND date(created_at) >= date('now', ?)
            GROUP BY day ORDER BY day''',
        (*REVENUE_STATUSES, f'-{int(days)} days'))
    top = query_db(
        f'''SELECT p.name, SUM(oi.quantity) AS qty,
                   ROUND(SUM(oi.quantity * oi.price_at_order), 2) AS sum
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN products p ON p.id = oi.product_id
            WHERE o.status IN ({placeholders})
            GROUP BY p.id ORDER BY qty DESC, p.name LIMIT 5''', REVENUE_STATUSES)
    counts = {r['status']: r['n'] for r in query_db(
        'SELECT status, COUNT(*) AS n FROM orders GROUP BY status')}
    by_status = [{'key': k, 'label': label, 'count': counts.get(k, 0)}
                 for k, label in ORDER_STATUSES.items()]
    totals = query_db(
        f'''SELECT COUNT(*) AS orders, IFNULL(ROUND(SUM(total), 2), 0) AS revenue
            FROM orders WHERE status IN ({placeholders})''', REVENUE_STATUSES, one=True)
    return {'revenue': [dict(r) for r in revenue], 'top': [dict(r) for r in top],
            'by_status': by_status, 'orders': totals['orders'],
            'total_revenue': totals['revenue'], 'days': days}


@bp.route('/admin/stats')
def admin_stats():
    return render_template('admin/stats.html', stats=collect_stats(), statuses=ORDER_STATUSES)


# ---------- Експорт CSV ----------

@bp.route('/admin/orders/export.csv')
def export_orders_csv():
    date_from = _valid_date(request.args.get('from'))
    date_to = _valid_date(request.args.get('to'))
    status = request.args.get('status', '')
    if request.args.get('from') and not date_from:
        abort(400, 'Некоректна дата "from", очікується РРРР-ММ-ДД')
    if request.args.get('to') and not date_to:
        abort(400, 'Некоректна дата "to", очікується РРРР-ММ-ДД')
    if date_from and date_to and date_from > date_to:
        abort(400, 'Дата "from" пізніша за "to"')
    if status and status not in ORDER_STATUSES:
        abort(400, 'Невідомий статус')

    where, params = [], []
    if date_from:
        where.append('date(o.created_at) >= ?'); params.append(date_from)
    if date_to:
        where.append('date(o.created_at) <= ?'); params.append(date_to)
    if status:
        where.append('o.status = ?'); params.append(status)
    where_sql = ('WHERE ' + ' AND '.join(where)) if where else ''

    rows = query_db(
        f'''SELECT o.id, o.created_at, c.name AS customer, c.phone, o.status,
                   o.total, o.discount, IFNULL(o.promo_code, '') AS promo_code, o.address
            FROM orders o JOIN customers c ON c.id = o.customer_id
            {where_sql} ORDER BY o.id''', params)

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=';')  # «;» Excel в укр. локалі відкриває без майстра
    writer.writerow(['ID', 'Дата', 'Клієнт', 'Телефон', 'Статус', 'Сума', 'Знижка',
                     'Промокод', 'Адреса'])
    for r in rows:
        writer.writerow([r['id'], r['created_at'], _csv_safe(r['customer']),
                         _csv_safe(r['phone']), ORDER_STATUSES.get(r['status'], r['status']),
                         r['total'], r['discount'], _csv_safe(r['promo_code']),
                         _csv_safe(r['address'])])
    body = '\ufeff' + buffer.getvalue()  # BOM, щоб Excel розпізнав UTF-8
    return Response(body, mimetype='text/csv; charset=utf-8', headers={
        'Content-Disposition': f'attachment; filename=orders_{date.today().isoformat()}.csv'})


# ---------- Улюблені (у сесії) ----------

def favorite_ids():
    ids = session.get('favorites', [])
    return [i for i in ids if isinstance(i, int)]


@bp.app_context_processor
def inject_favorites():
    """У шаблонах доступні favorite_ids (для сердечка) і favorites_count (для меню)."""
    ids = favorite_ids()
    return {'favorite_ids': ids, 'favorites_count': len(ids), 'page_args': page_url_args}


@bp.route('/favorites/toggle/<int:product_id>', methods=['POST'])
def toggle_favorite(product_id):
    if not query_db('SELECT 1 FROM products WHERE id = ?', (product_id,), one=True):
        return jsonify(error='Товар не знайдено'), 404
    ids = favorite_ids()
    if product_id in ids:
        ids.remove(product_id)
        active = False
    else:
        if len(ids) >= FAVORITES_LIMIT:
            return jsonify(error='Забагато улюблених товарів'), 400
        ids.append(product_id)
        active = True
    session['favorites'] = ids
    return jsonify(active=active, count=len(ids))


@bp.route('/favorites')
def favorites_page():
    ids = favorite_ids()
    products = []
    if ids:
        marks = ','.join('?' * len(ids))
        products = query_db(
            f'''SELECT p.*, IFNULL(ROUND(AVG(r.rating), 1), 0) AS avg_rating,
                       COUNT(r.id) AS rating_count
                FROM products p LEFT JOIN product_ratings r ON r.product_id = p.id
                WHERE p.id IN ({marks}) GROUP BY p.id ORDER BY p.name COLLATE NOCASE''', ids)
    return render_template('catalog.html', menu=None, products=products, favorites_mode=True)
      
