"""Тести учасника 1: обмеження промокодів (термін, ліміт, мінімальна сума) на сайті й в API (схема AAA)."""
from datetime import date

import models
from promos import (MSG_EXHAUSTED, MSG_EXPIRED, MSG_NOT_FOUND, calc_discount, promo_problem,
                    validate_promo)
from tests.helpers import assert_api_error, create_order

TODAY = date(2026, 12, 3)


def make_promo(**overrides):
    promo = {'id': 1, 'code': 'TEST', 'discount_percent': 10, 'is_active': 1,
             'expires_at': None, 'max_uses': None, 'used_count': 0, 'min_order_total': 0}
    promo.update(overrides)
    return promo


def add_promo(app, code='LIMITED', percent=10, **fields):
    """Додає промокод у тимчасову БД тесту; fields: expires_at, max_uses, used_count, min_order_total."""
    columns = ['code', 'discount_percent'] + list(fields)
    values = [code, percent] + list(fields.values())
    with app.app_context():
        models.execute_db(
            f'INSERT INTO promo_codes ({", ".join(columns)}) VALUES ({", ".join("?" * len(values))})', values)


def promo_row(app, code):
    with app.app_context():
        return models.query_db('SELECT * FROM promo_codes WHERE code = ?', (code,), one=True)


# ---------- unit: promos.py без бази ----------

def test_promo_without_limits_is_valid():
    # Arrange
    promo = make_promo()
    # Act
    problem = promo_problem(promo, 100, today=TODAY)
    # Assert
    assert problem is None


def test_promo_is_valid_on_its_last_day():
    # Arrange
    promo = make_promo(expires_at='2026-12-03')
    # Act
    problem = promo_problem(promo, 100, today=TODAY)
    # Assert
    assert problem is None


def test_promo_is_expired_the_day_after():
    # Arrange
    promo = make_promo(expires_at='2026-12-02')
    # Act
    problem = promo_problem(promo, 100, today=TODAY)
    # Assert
    assert problem == MSG_EXPIRED


def test_promo_with_broken_date_is_treated_as_expired():
    # Arrange
    promo = make_promo(expires_at='not-a-date')
    # Act
    problem = promo_problem(promo, 100, today=TODAY)
    # Assert
    assert problem == MSG_EXPIRED


def test_promo_with_used_up_limit_is_rejected():
    # Arrange
    promo = make_promo(max_uses=3, used_count=3)
    # Act
    problem = promo_problem(promo, 100, today=TODAY)
    # Assert
    assert problem == MSG_EXHAUSTED


def test_promo_below_minimum_total_is_rejected():
    # Arrange
    promo = make_promo(min_order_total=200)
    # Act
    problem = promo_problem(promo, 199.99, today=TODAY)
    # Assert
    assert 'Мінімальна сума' in problem and '200.00' in problem


def test_promo_at_minimum_total_is_accepted():
    # Arrange
    promo = make_promo(min_order_total=200)
    # Act
    problem = promo_problem(promo, 200, today=TODAY)
    # Assert
    assert problem is None


def test_validate_promo_unknown_code_returns_not_found_message():
    # Arrange
    # Act
    promo, problem = validate_promo('NOPE', 100, finder=lambda code: None)
    # Assert
    assert promo is None
    assert problem == MSG_NOT_FOUND


def test_calc_discount_rounds_to_kopecks():
    # Arrange
    promo = make_promo(discount_percent=15)
    # Act
    discount = calc_discount(33.33, promo)
    # Assert
    assert discount == 5.0


def test_calc_discount_without_promo_is_zero():
    # Arrange
    # Act
    discount = calc_discount(100, None)
    # Assert
    assert discount == 0


# ---------- API ----------

def test_api_rejects_expired_promo(app, client):
    # Arrange
    add_promo(app, 'OLD', expires_at='2020-01-01')
    # Act
    response = create_order(client, promo_code='old')
    # Assert
    body = assert_api_error(response, 400, 'promo_code')
    assert body['details']['promo_code'] == MSG_EXPIRED


def test_api_rejects_promo_below_minimum_total(app, client):
    # Arrange
    add_promo(app, 'BIG', min_order_total=1000)        # замовлення 2 × 95 = 190 грн
    # Act
    response = create_order(client, promo_code='BIG')
    # Assert
    body = assert_api_error(response, 400, 'promo_code')
    assert 'Мінімальна сума' in body['details']['promo_code']


def test_api_counts_promo_uses_and_stops_at_limit(app, client):
    # Arrange
    add_promo(app, 'ONCE', max_uses=1)
    # Act
    first = create_order(client, promo_code='ONCE')
    second = create_order(client, promo_code='ONCE')
    # Assert
    assert first.status_code == 201
    assert_api_error(second, 400, 'promo_code')
    assert promo_row(app, 'ONCE')['used_count'] == 1


def test_api_failed_order_does_not_use_up_promo(app, client):
    # Arrange
    add_promo(app, 'ONCE', max_uses=1)
    # Act
    create_order(client, promo_code='ONCE', customer_id=999)      # клієнта немає -> 404
    # Assert
    assert promo_row(app, 'ONCE')['used_count'] == 0


def test_api_promo_without_limits_still_works(client):
    # Arrange
    # Act
    response = create_order(client, promo_code='sweet10')
    # Assert
    assert response.status_code == 201
    assert response.get_json()['discount'] == 19.0


# ---------- Сайт: оформлення замовлення ----------

CHECKOUT_FORM = {'name': 'Олена', 'phone': '+380501112233', 'email': '', 'address': 'Луцьк, вул. Лесі 1',
                 'comment': '', 'promo_code': ''}


def checkout(client, **overrides):
    client.post('/cart/add/4', data={'quantity': '2'})       # 2 × 95 = 190 грн
    return client.post('/checkout', data={**CHECKOUT_FORM, **overrides})


def test_checkout_rejects_expired_promo(app, anonymous_client):
    # Arrange
    add_promo(app, 'OLD', expires_at='2020-01-01')
    # Act
    response = checkout(anonymous_client, promo_code='OLD')
    # Assert
    assert response.status_code == 200
    assert MSG_EXPIRED in response.get_data(as_text=True)
    with app.app_context():
        assert models.query_db('SELECT COUNT(*) AS n FROM orders', one=True)['n'] == 0


def test_checkout_rejects_promo_below_minimum_total(app, anonymous_client):
    # Arrange
    add_promo(app, 'BIG', min_order_total=1000)
    # Act
    response = checkout(anonymous_client, promo_code='BIG')
    # Assert
    assert 'Мінімальна сума' in response.get_data(as_text=True)


def test_checkout_uses_promo_and_increments_counter(app, anonymous_client):
    # Arrange
    add_promo(app, 'ONCE', percent=20, max_uses=1, min_order_total=100)
    # Act
    response = checkout(anonymous_client, promo_code='once')
    # Assert
    assert response.status_code == 302
    with app.app_context():
        order = models.query_db('SELECT total, discount, promo_code FROM orders', one=True)
    assert (order['total'], order['discount'], order['promo_code']) == (152.0, 38.0, 'ONCE')
    assert promo_row(app, 'ONCE')['used_count'] == 1


def test_checkout_rejects_promo_when_limit_is_used_up(app, anonymous_client):
    # Arrange
    add_promo(app, 'ONCE', max_uses=1, used_count=1)
    # Act
    response = checkout(anonymous_client, promo_code='ONCE')
    # Assert
    assert MSG_EXHAUSTED in response.get_data(as_text=True)


# ---------- Адмінка ----------

def admin_add(client, **overrides):
    data = {'code': 'SUMMER20', 'discount_percent': '20', 'expires_at': '2026-12-31',
            'max_uses': '5', 'min_order_total': '150,50'}
    data.update(overrides)
    return client.post('/admin/promo/add', data=data)


def test_admin_adds_promo_with_limits(app, client):
    # Arrange
    # Act
    admin_add(client)
    # Assert
    row = promo_row(app, 'SUMMER20')
    assert (row['expires_at'], row['max_uses'], row['min_order_total'], row['used_count']) == \
           ('2026-12-31', 5, 150.5, 0)


def test_admin_adds_promo_without_limits(app, client):
    # Arrange
    # Act
    admin_add(client, expires_at='', max_uses='', min_order_total='')
    # Assert
    row = promo_row(app, 'SUMMER20')
    assert (row['expires_at'], row['max_uses'], row['min_order_total']) == (None, None, 0)


def test_admin_rejects_invalid_limits(app, client):
    # Arrange
    bad_values = [{'expires_at': '31.12.2026'}, {'expires_at': '2026-13-45'}, {'max_uses': '0'},
                  {'max_uses': 'many'}, {'min_order_total': '-5'}, {'min_order_total': 'nan'}]
    # Act
    for override in bad_values:
        admin_add(client, **override)
    # Assert
    assert promo_row(app, 'SUMMER20') is None


def test_admin_list_shows_limits_and_expired_status(app, client):
    # Arrange
    add_promo(app, 'OLD', expires_at='2020-01-01', max_uses=10, used_count=4, min_order_total=99)
    # Act
    html = client.get('/admin/promo').get_data(as_text=True)
    # Assert
    assert '2020-01-01' in html
    assert '4 / 10' in html
    assert 'Термін минув' in html
