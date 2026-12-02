"""Тести входу в адмінку (auth.py): захист адрес /admin, форма входу, CSRF, redirect, обмеження спроб."""
import re
import time

import pytest

import auth
from tests.conftest import ADMIN_PASSWORD, ADMIN_USERNAME

PROTECTED_URLS = ['/admin/', '/admin/products', '/admin/customers', '/admin/orders', '/admin/feedback']


def get_csrf(client, url='/admin/login'):
    """Відкриває форму входу й дістає з неї CSRF-токен."""
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def post_login(client, username=ADMIN_USERNAME, password=ADMIN_PASSWORD, next_url=None, csrf=True):
    data = {'username': username, 'password': password}
    if csrf:
        data['csrf_token'] = get_csrf(client)
    if next_url is not None:
        data['next'] = next_url
    return client.post('/admin/login', data=data)


# ---------- захист адрес ----------

@pytest.mark.parametrize('url', PROTECTED_URLS)
def test_admin_pages_redirect_anonymous_to_login(anonymous_client, url):
    response = anonymous_client.get(url)

    assert response.status_code == 302
    assert response.headers['Location'].startswith('/admin/login')
    assert 'next=' in response.headers['Location']


def test_admin_post_without_login_is_rejected(anonymous_client):
    response = anonymous_client.post('/admin/products/add', data={'name': 'Хакер', 'price': '1'})

    assert response.status_code == 302
    assert response.headers['Location'].startswith('/admin/login')
    products = anonymous_client.get('/api/v1/products').get_json()['products']
    assert 'Хакер' not in [p['name'] for p in products]


@pytest.mark.parametrize('url', ['/', '/menu', '/about', '/delivery', '/feedback', '/cart',
                                 '/health', '/api/v1/products', '/admin/login'])
def test_public_pages_do_not_need_login(anonymous_client, url):
    response = anonymous_client.get(url)

    assert response.status_code == 200


def test_logged_in_client_can_open_admin(client):
    response = client.get('/admin/')

    assert response.status_code == 200


# ---------- вхід ----------

def test_login_with_correct_password(anonymous_client):
    response = post_login(anonymous_client)

    assert response.status_code == 302
    assert anonymous_client.get('/admin/').status_code == 200


def test_login_goes_to_requested_page(anonymous_client):
    response = post_login(anonymous_client, next_url='/admin/products')

    assert response.headers['Location'] == '/admin/products'


def test_wrong_password_is_rejected(anonymous_client):
    response = post_login(anonymous_client, password='wrong')

    assert response.status_code == 401
    assert 'Неправильний логін або пароль' in response.get_data(as_text=True)
    assert anonymous_client.get('/admin/').status_code == 302


def test_wrong_username_gives_same_message(anonymous_client):
    wrong_password = post_login(anonymous_client, password='wrong').get_data(as_text=True)
    wrong_username = post_login(anonymous_client, username='hacker').get_data(as_text=True)

    assert 'Неправильний логін або пароль' in wrong_username
    assert ('Неправильний логін або пароль' in wrong_password) == ('Неправильний логін або пароль' in wrong_username)


def test_login_without_csrf_token_is_rejected(anonymous_client):
    response = post_login(anonymous_client, csrf=False)

    assert response.status_code == 400
    assert anonymous_client.get('/admin/').status_code == 302


def test_login_is_disabled_when_password_not_configured(app, anonymous_client):
    app.config['ADMIN_PASSWORD_HASH'] = None

    response = post_login(anonymous_client)

    assert response.status_code == 503
    assert anonymous_client.get('/admin/').status_code == 302


def test_already_logged_in_user_is_redirected_from_login_page(client):
    response = client.get('/admin/login')

    assert response.status_code == 302


# ---------- безпечний next ----------

@pytest.mark.parametrize('target', [
    'https://evil.example/', 'http://evil.example', '//evil.example', '/\\evil.example',
    'javascript:alert(1)', '', 'admin/products', '/admin/login',
])
def test_unsafe_next_is_replaced_with_admin_index(anonymous_client, target):
    response = post_login(anonymous_client, next_url=target)

    assert response.status_code == 302
    assert response.headers['Location'] == '/admin/'


@pytest.mark.parametrize('target', ['/admin/products', '/admin/orders?status=new', '/menu'])
def test_local_next_is_kept(app, target):
    with app.test_request_context('/'):
        assert auth.safe_next(target) == target


def test_safe_next_handles_none(app):
    with app.test_request_context('/'):
        assert auth.safe_next(None) == '/admin/'


# ---------- вихід ----------

def test_logout_closes_session(client):
    token = get_csrf(client, '/admin/')   # токен є на будь-якій сторінці з кнопкою «Вийти» (client уже увійшов)

    response = client.post('/admin/logout', data={'csrf_token': token})

    assert response.status_code == 302
    assert client.get('/admin/').status_code == 302


def test_logout_without_csrf_keeps_session(client):
    response = client.post('/admin/logout', data={})

    assert response.status_code == 302
    assert client.get('/admin/').status_code == 200


def test_logout_by_get_is_not_allowed(client):
    response = client.get('/admin/logout')

    assert response.status_code == 405


def test_logout_button_is_visible_only_after_login(anonymous_client, client):
    assert 'Вийти' not in anonymous_client.get('/').get_data(as_text=True)
    assert 'Вийти' in client.get('/').get_data(as_text=True)


# ---------- обмеження кількості спроб ----------

def test_too_many_failed_attempts_lock_login(anonymous_client):
    for _ in range(auth.MAX_ATTEMPTS):
        assert post_login(anonymous_client, password='wrong').status_code == 401

    blocked = post_login(anonymous_client, password='wrong')
    correct_password = post_login(anonymous_client)

    assert blocked.status_code == 429
    assert correct_password.status_code == 429


def test_four_failed_attempts_do_not_lock(anonymous_client):
    for _ in range(auth.MAX_ATTEMPTS - 1):
        post_login(anonymous_client, password='wrong')

    assert post_login(anonymous_client).status_code == 302


def test_old_failed_attempts_are_forgotten(anonymous_client):
    long_ago = time.monotonic() - auth.WINDOW_SECONDS - 10
    auth.FAILED_ATTEMPTS['unknown'] = [long_ago] * auth.MAX_ATTEMPTS
    auth.FAILED_ATTEMPTS['127.0.0.1'] = [long_ago] * auth.MAX_ATTEMPTS

    response = post_login(anonymous_client)

    assert response.status_code == 302


def test_successful_login_resets_counter(anonymous_client):
    for _ in range(auth.MAX_ATTEMPTS - 1):
        post_login(anonymous_client, password='wrong')
    post_login(anonymous_client)
    anonymous_client.post('/admin/logout', data={'csrf_token': get_csrf(anonymous_client, '/admin/')})

    for _ in range(auth.MAX_ATTEMPTS - 1):
        assert post_login(anonymous_client, password='wrong').status_code == 401


# ---------- cookie сесії ----------

def test_session_cookie_has_security_flags(anonymous_client):
    response = post_login(anonymous_client)

    cookie = response.headers.get('Set-Cookie', '')
    assert 'HttpOnly' in cookie
    assert 'SameSite=Lax' in cookie
