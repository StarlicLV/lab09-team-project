"""Спільні fixtures для pytest (підключаються автоматично).

Кожен тест, який «замовляє» fixture app або client, працює з ВЛАСНОЮ порожньою тимчасовою базою
даних у директорії tmp_path. Робоча база (data/database.db) під час тестів не змінюється.
"""
import pytest
from werkzeug.security import generate_password_hash

import auth
import models
from app import app as flask_app

ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'test-password-123'
ADMIN_PASSWORD_HASH = generate_password_hash(ADMIN_PASSWORD)   # один раз на весь запуск (хешування повільне)


@pytest.fixture
def app(tmp_path):
    """Застосунок, підключений до тимчасової БД (таблиці та тестові дані створює models.init_db)."""
    original = {key: flask_app.config.get(key)
                for key in ('DATABASE', 'ADMIN_USERNAME', 'ADMIN_PASSWORD_HASH')}
    flask_app.config.update(
        TESTING=True,
        DATABASE=str(tmp_path / 'test.sqlite'),
        ADMIN_USERNAME=ADMIN_USERNAME,
        ADMIN_PASSWORD_HASH=ADMIN_PASSWORD_HASH,
    )
    auth.reset_attempts()
    with flask_app.app_context():
        models.init_db()
    yield flask_app
    flask_app.config.update(original)
    auth.reset_attempts()


@pytest.fixture
def anonymous_client(app):
    """Тестовий клієнт без входу: бачить лише публічні сторінки."""
    return app.test_client()


@pytest.fixture
def client(app):
    """Тестовий клієнт, який уже увійшов як адміністратор (щоб тести адмінки не вводили пароль кожного разу).
    Для перевірки захисту використовуйте anonymous_client."""
    admin_client = app.test_client()
    with admin_client.session_transaction() as session:
        session['admin'] = True
    return admin_client
