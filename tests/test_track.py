"""Тести учасника 1: відстеження замовлення /track і «Повторити замовлення» (схема AAA)."""
import pytest

import models
from routes import track
from routes.track import MSG_NOT_FOUND, build_progress, parse_order_number, phone_key
from tests.helpers import create_order

PHONE = '+380501112233'     # клієнт №1 із тестових даних (Олена Коваль)


@pytest.fixture(autouse=True)
def clean_failures():
    """Лічильник невдалих спроб глобальний, тому очищаємо його до і після кожного тесту."""
    track.reset_failures()
    yield
    track.reset_failures()


def lookup(client, order_number='1', phone=PHONE):
    return client.post('/track', data={'order_number': order_number, 'phone': phone})


def set_status(app, order_id, status):
    with app.app_context():
        models.execute_db('UPDATE orders SET status = ? WHERE id = ?', (status, order_id))


# ---------- unit: допоміжні функції ----------

def test_parse_order_number_accepts_plain_and_prefixed_numbers():
    # Arrange
    raw_values = ['12', '#12', '№ 12', ' 12 ']
    # Act
    results = [parse_order_number(raw) for raw in raw_values]
    # Assert
    assert results == [12, 12, 12, 12]


@pytest.mark.parametrize('raw', ['', 'abc', '1.5', '-3', '1' * 10, '12abc'])
def test_parse_order_number_rejects_invalid_values(raw):
    # Arrange
    # Act
    result = parse_order_number(raw)
    # Assert
    assert result is None


def test_phone_key_ignores_formatting_and_country_code():
    # Arrange
    variants = ['+380501112233', '380501112233', '0501112233', '+38 (050) 111-22-33']
    # Act
    keys = {phone_key(value) for value in variants}
    # Assert
    assert keys == {'501112233'}


def test_build_progress_marks_steps_before_current_as_done():
    # Arrange
    # Act
    steps = build_progress('delivering')
    # Assert
    assert [s['state'] for s in steps] == ['done', 'done', 'current', 'todo']


def test_build_progress_marks_everything_done_for_finished_order():
    # Arrange
    # Act
    steps = build_progress('done')
    # Assert
    assert [s['state'] for s in steps] == ['done', 'done', 'done', 'done']


def test_build_progress_is_empty_for_cancelled_order():
    # Arrange
    # Act
    steps = build_progress('cancelled')
    # Assert
    assert steps == []


# ---------- сторінка /track ----------

def test_track_form_is_shown(anonymous_client):
    # Arrange
    # Act
    response = anonymous_client.get('/track')
    # Assert
    assert response.status_code == 200
    assert 'Номер замовлення' in response.get_data(as_text=True)


def test_track_shows_status_progress_and_items(anonymous_client):
    # Arrange
    create_order(anonymous_client)
    # Act
    response = lookup(anonymous_client)
    # Assert
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Замовлення №1' in html
    assert 'Нове' in html
    assert 'Чізкейк' in html
    assert 'Етапи виконання замовлення' in html


def test_track_accepts_phone_in_another_format(anonymous_client):
    # Arrange
    create_order(anonymous_client)
    # Act
    response = lookup(anonymous_client, phone='050 111 22 33')
    # Assert
    assert 'Замовлення №1' in response.get_data(as_text=True)


def test_track_wrong_phone_and_unknown_order_give_the_same_message(anonymous_client):
    # Arrange
    create_order(anonymous_client)
    # Act
    wrong_phone = lookup(anonymous_client, '1', '+380679998877')
    unknown_order = lookup(anonymous_client, '999', PHONE)
    # Assert
    assert wrong_phone.status_code == unknown_order.status_code == 404
    assert MSG_NOT_FOUND in wrong_phone.get_data(as_text=True)
    assert MSG_NOT_FOUND in unknown_order.get_data(as_text=True)


def test_track_does_not_reveal_order_details_on_wrong_phone(anonymous_client):
    # Arrange
    create_order(anonymous_client)
    # Act
    response = lookup(anonymous_client, '1', '+380679998877')
    # Assert
    assert 'Чізкейк' not in response.get_data(as_text=True)


@pytest.mark.parametrize('order_number, phone', [('', PHONE), ('1', ''), ('', '')])
def test_track_requires_both_fields(anonymous_client, order_number, phone):
    # Arrange
    # Act
    response = lookup(anonymous_client, order_number, phone)
    # Assert
    assert response.status_code == 400
    assert 'Введіть номер замовлення і номер телефону' in response.get_data(as_text=True)


@pytest.mark.parametrize('order_number, phone', [('abc', PHONE), ('1', '123'), ("1' OR '1'='1", PHONE)])
def test_track_rejects_wrong_format(anonymous_client, order_number, phone):
    # Arrange
    # Act
    response = lookup(anonymous_client, order_number, phone)
    # Assert
    assert response.status_code == 400


def test_track_cancelled_order_shows_status_without_progress(app, anonymous_client):
    # Arrange
    create_order(anonymous_client)
    set_status(app, 1, 'cancelled')
    # Act
    html = lookup(anonymous_client).get_data(as_text=True)
    # Assert
    assert 'Скасовано' in html
    assert 'Етапи виконання замовлення' not in html


def test_track_blocks_after_too_many_failures(anonymous_client):
    # Arrange
    for _ in range(track.MAX_FAILURES):
        lookup(anonymous_client, '999', PHONE)
    # Act
    response = lookup(anonymous_client, '999', PHONE)
    # Assert
    assert response.status_code == 429


# ---------- «Повторити замовлення» ----------

def test_repeat_order_requires_prior_lookup(anonymous_client):
    # Arrange
    create_order(anonymous_client)
    # Act
    response = anonymous_client.post('/track/1/repeat')
    # Assert
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/track')
    with anonymous_client.session_transaction() as session:
        assert 'cart' not in session


def test_repeat_order_adds_same_items_to_cart(anonymous_client):
    # Arrange
    create_order(anonymous_client)          # 2 × Чізкейк (id 4)
    lookup(anonymous_client)
    # Act
    response = anonymous_client.post('/track/1/repeat')
    # Assert
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/cart')
    with anonymous_client.session_transaction() as session:
        assert session['cart'] == {'4': 2}


def test_repeat_order_adds_to_existing_cart_quantity(anonymous_client):
    # Arrange
    create_order(anonymous_client)
    lookup(anonymous_client)
    anonymous_client.post('/cart/add/4', data={'quantity': '1'})
    # Act
    anonymous_client.post('/track/1/repeat')
    # Assert
    with anonymous_client.session_transaction() as session:
        assert session['cart'] == {'4': 3}


def test_repeat_order_skips_unavailable_products(app, anonymous_client):
    # Arrange
    create_order(anonymous_client, items=[{'product_id': 4, 'quantity': 1}, {'product_id': 1, 'quantity': 2}])
    lookup(anonymous_client)
    with app.app_context():
        models.execute_db('UPDATE products SET is_available = 0 WHERE id = 4')
    # Act
    anonymous_client.post('/track/1/repeat')
    # Assert
    with anonymous_client.session_transaction() as session:
        assert session['cart'] == {'1': 2}


def test_repeat_order_with_nothing_available_returns_to_track(app, anonymous_client):
    # Arrange
    create_order(anonymous_client)
    lookup(anonymous_client)
    with app.app_context():
        models.execute_db('UPDATE products SET is_available = 0 WHERE id = 4')
    # Act
    response = anonymous_client.post('/track/1/repeat')
    # Assert
    assert response.headers['Location'].endswith('/track')
    with anonymous_client.session_transaction() as session:
        assert 'cart' not in session


def test_repeat_order_of_another_customer_is_not_allowed(anonymous_client):
    # Arrange
    create_order(anonymous_client)                          # замовлення №1 клієнта 1
    create_order(anonymous_client, customer_id=2)           # замовлення №2 клієнта 2
    lookup(anonymous_client, '1', PHONE)                    # користувач підтвердив лише №1
    # Act
    response = anonymous_client.post('/track/2/repeat')
    # Assert
    assert response.headers['Location'].endswith('/track')
    with anonymous_client.session_transaction() as session:
        assert 'cart' not in session
