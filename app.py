import logging
import os
import sqlite3

from flask import Flask, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

import models
from api import register_api
from auth import init_auth
from routes import register_blueprints
from i18n import bp as language_bp, current_locale, translate

# Логи йдуть у stdout (їх видно в `docker compose logs`); рівень задається змінною LOG_LEVEL
log_level = logging.getLevelName(os.environ.get('LOG_LEVEL', 'INFO').upper())
logging.basicConfig(
    level=log_level if isinstance(log_level, int) else logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
)

app = Flask(__name__)
# Шлях до бази даних береться зі змінної середовища. У контейнері файл лежить у /app/data (це volume),
# а локально за замовчуванням створюється data/database.db поруч з app.py.
app.config['DATABASE'] = os.environ.get('DATABASE_PATH', os.path.join(app.root_path, 'data', 'database.db'))
# Потрібен для session (кошик) і flash-повідомлень. У робочому середовищі задається через змінну SECRET_KEY.
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-me')
app.config['MAX_IMAGE_BYTES'] = 5 * 1024 * 1024
app.config['MAX_CONTENT_LENGTH'] = 6 * 1024 * 1024

# За Nginx або іншим reverse proxy (TRUST_PROXY=1) беремо справжню IP-адресу клієнта із заголовків X-Forwarded-*.
# Вмикайте лише коли застосунок справді працює за довіреним проксі, інакше заголовки можна підробити.
if os.environ.get('TRUST_PROXY') == '1':
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Закриваємо з’єднання з БД після кожного запиту
app.teardown_appcontext(models.close_db)

# Підключаємо маршрути з папки routes/
register_blueprints(app)
app.register_blueprint(language_bp)
app.jinja_env.globals['t'] = translate
app.context_processor(lambda: {'locale': current_locale()})

# REST API (/api/v1, /api/v2) та JSON-обробники помилок для них
register_api(app)

# Вхід в адмінку: захищає всі адреси /admin/...
init_auth(app)

# Створюємо директорію для бази даних і таблиці при запуску (безпечно: використовується IF NOT EXISTS).
# Викликається на рівні модуля (а не в блоці __main__), щоб база створювалась і під gunicorn.
database_dir = os.path.dirname(app.config['DATABASE'])
if database_dir:
    os.makedirs(database_dir, exist_ok=True)
with app.app_context():
    models.init_db()
app.logger.info('База даних: %s', app.config['DATABASE'])

@app.route('/')
def home():
    return render_template('home.html')


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/delivery')
def delivery():
    return render_template('delivery.html')


@app.route('/api-demo')
def api_demo():
    # Демонстраційна сторінка лабораторної 6: працює з REST API через fetch (JavaScript)
    return render_template('api-demo.html')


@app.route('/health')
def health():
    # Перевірка працездатності для Docker health check: застосунок відповідає і база даних доступна
    try:
        models.get_db().execute('SELECT 1')
        return {'status': 'healthy', 'database': 'connected'}, 200
    except sqlite3.Error as error:
        app.logger.error('Health check не пройдено: %s', error)
        return {'status': 'unhealthy', 'error': str(error)}, 500


@app.errorhandler(404)
def page_not_found(error):
    if request.path.startswith('/api/'):
        return {'error': 'Не знайдено', 'status': 404, 'details': {}}, 404
    return render_template('404.html'), 404


if __name__ == '__main__':
    # host='0.0.0.0': приймати з'єднання ззовні контейнера (інакше сторінка в браузері не відкриється).
    # debug вмикається лише змінною FLASK_DEBUG=1 (автоперезапуск і детальні помилки, тільки для розробки).
    app.run(host='0.0.0.0', port=5000, debug=os.environ.get('FLASK_DEBUG') == '1')
