"""Вхід в адмінку: усі адреси /admin/... доступні лише після введення логіна й пароля.

Облікові дані адміністратора задаються змінними середовища (див. .env.example):
    ADMIN_USERNAME   логін (за замовчуванням admin)
    ADMIN_PASSWORD   пароль; якщо не задано, вхід вимкнено, а адмінка недоступна
Пароль із змінної одразу перетворюється на хеш і в такому вигляді зберігається в памʼяті застосунку.
Публічні сторінки й REST API (/api/...) входу не потребують.
"""
import hmac
import logging
import os
import secrets
import time
from datetime import timedelta
from urllib.parse import urlparse

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)

bp = Blueprint('auth', __name__, url_prefix='/admin')

MAX_ATTEMPTS = 5            # скільки невдалих спроб входу дозволено
WINDOW_SECONDS = 300        # за який час (5 хвилин); після цього спроби «забуваються»

# ip -> час невдалих спроб (time.monotonic()). Зберігається в памʼяті окремого процесу.
FAILED_ATTEMPTS = {}


def _now():
    return time.monotonic()


def reset_attempts():
    FAILED_ATTEMPTS.clear()


def _recent_failures(key):
    fresh = [t for t in FAILED_ATTEMPTS.get(key, []) if _now() - t < WINDOW_SECONDS]
    if fresh:
        FAILED_ATTEMPTS[key] = fresh
    else:
        FAILED_ATTEMPTS.pop(key, None)
    return fresh


def is_locked(key):
    return len(_recent_failures(key)) >= MAX_ATTEMPTS


def register_failure(key):
    FAILED_ATTEMPTS.setdefault(key, []).append(_now())


# ---------- CSRF-токен для форм входу й виходу ----------

def csrf_token():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_hex(16)
    return session['csrf']


def csrf_is_valid():
    expected = session.get('csrf', '')
    return bool(expected) and hmac.compare_digest(expected, request.form.get('csrf_token', ''))


# ---------- Безпечний перехід після входу ----------

def safe_next(target):
    """Повертає target лише якщо це шлях усередині сайту; інакше головна сторінка адмінки.
    Захист від open redirect: /admin/login?next=https://evil.example не має виводити користувача за межі сайту."""
    default = url_for('admin.index')
    if not target or not target.startswith('/') or target.startswith('//') or '\\' in target:
        return default
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or parsed.path.startswith('/admin/login'):
        return default
    return target


# ---------- Захист адресам /admin ----------

def require_admin():
    path = request.path
    if not (path == '/admin' or path.startswith('/admin/')):
        return None
    if request.endpoint in ('auth.login', 'auth.logout') or session.get('admin'):
        return None
    if request.method == 'GET':
        return redirect(url_for('auth.login', next=request.full_path.rstrip('?')))
    return redirect(url_for('auth.login'))


def _credentials_match(username, password):
    """Порівняння в сталий час; перевірка пароля виконується завжди, щоб не видати, чи існує логін."""
    password_hash = current_app.config.get('ADMIN_PASSWORD_HASH')
    password_ok = check_password_hash(password_hash, password)
    username_ok = hmac.compare_digest(username.encode(), str(current_app.config.get('ADMIN_USERNAME')).encode())
    return password_ok and username_ok


@bp.route('/login', methods=['GET', 'POST'])
def login():
    next_url = safe_next(request.values.get('next'))

    def page(error=None, status=200):
        return render_template('admin_login.html', error=error, next_url=next_url), status

    if request.method == 'GET':
        if session.get('admin'):
            return redirect(next_url)
        return page()

    if not csrf_is_valid():
        return page('Сесія застаріла, оновіть сторінку й спробуйте ще раз.', 400)
    if not current_app.config.get('ADMIN_PASSWORD_HASH'):
        return page('Вхід не налаштовано: адміністратор має задати змінну ADMIN_PASSWORD.', 503)

    key = request.remote_addr or 'unknown'
    if is_locked(key):
        minutes = WINDOW_SECONDS // 60
        return page(f'Забагато невдалих спроб. Спробуйте через {minutes} хв.', 429)

    username = request.form.get('username', '')
    password = request.form.get('password', '')
    if not _credentials_match(username, password):
        register_failure(key)
        logger.warning('Невдала спроба входу в адмінку з %s', key)
        return page('Неправильний логін або пароль.', 401)

    FAILED_ATTEMPTS.pop(key, None)
    session.pop('csrf', None)           # новий токен після входу
    session['admin'] = True
    session.permanent = True
    logger.info('Адміністратор увійшов з %s', key)
    return redirect(next_url)


@bp.route('/logout', methods=['POST'])
def logout():
    if csrf_is_valid():
        session.pop('admin', None)
    return redirect(url_for('home'))


def init_auth(app):
    password = os.environ.get('ADMIN_PASSWORD')
    app.config['ADMIN_USERNAME'] = os.environ.get('ADMIN_USERNAME', 'admin')
    app.config['ADMIN_PASSWORD_HASH'] = generate_password_hash(password) if password else None
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = os.environ.get('SESSION_COOKIE_SECURE') == '1'
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=8)

    if not password:
        app.logger.warning('ADMIN_PASSWORD не задано: вхід в адмінку вимкнено')
    elif password == 'change-me':
        app.logger.warning('ADMIN_PASSWORD має значення з .env.example: змініть його')

    app.register_blueprint(bp)
    app.before_request(require_admin)
    app.jinja_env.globals['csrf_token'] = csrf_token
