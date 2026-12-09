"""Мінімальна двомовність публічної частини застосунку."""
from urllib.parse import urlsplit

from flask import Blueprint, redirect, request, session, url_for

bp = Blueprint('language', __name__)

MESSAGES = {
    'uk': {
        'home': 'Головна', 'menu': 'Асортимент', 'delivery': 'Доставка', 'about': 'Про нас',
        'cart': 'Кошик', 'track': 'Відстеження', 'feedback': "Зворотний зв’язок",
        'admin': 'Адмінпанель', 'logout': 'Вийти', 'login': 'Увійти',
        'add_cart': 'Додати в кошик', 'search': 'Пошук', 'search_name': 'Пошук за назвою...',
        'all_categories': 'Усі категорії', 'find': 'Знайти', 'reset': 'Скинути',
        'nothing_found': 'Нічого не знайдено.', 'available': 'Доступний',
        'loading': 'Завантаження…', 'not_found_title': 'Сторінку не знайдено',
        'not_found': 'Схоже, такої сторінки немає.', 'back_home': 'На головну',
        'free_delivery': 'До безкоштовної доставки залишилося', 'free_delivery_reached': 'Безкоштовна доставка!',
        'delivery_threshold': 'Безкоштовна доставка від', 'menu_title': 'Меню',
        'cart_title': 'Кошик', 'order': 'Оформити замовлення', 'continue': 'Продовжити вибір',
        'empty_cart': 'Ваш кошик порожній.', 'update': 'Оновити', 'remove': 'Видалити',
        'checkout': 'Оформлення замовлення', 'name': 'Ім’я', 'phone': 'Телефон',
        'email': 'Email (необов’язково)', 'address': 'Адреса доставки',
        'comment': 'Коментар до замовлення', 'promo': 'Промокод', 'confirm': 'Підтвердити замовлення',
        'your_order': 'Ваше замовлення', 'total': 'Разом', 'pay': 'До сплати',
        'product': 'Товар', 'quantity': 'Кількість', 'sum': 'Сума', 'footer': 'Наш проєкт',
        'theme': 'Перемкнути тему', 'open_menu': 'Відкрити меню', 'close_menu': 'Закрити меню',
        'track_title': 'Відстеження замовлення', 'order_no': 'Номер замовлення',
        'placed': 'Оформлено', 'status': 'Статус', 'steps': 'Етапи виконання замовлення',
        'repeat': 'Повторити замовлення',
        'min_price': 'Ціна від', 'max_price': 'Ціна до', 'sort_name': 'За назвою',
        'sort_low': 'Спочатку дешевші', 'sort_high': 'Спочатку дорожчі',
        'sort_rating': 'За рейтингом', 'sort_new': 'Новинки', 'only_available': 'Лише доступні',
        'apply': 'Застосувати', 'found': 'Знайдено', 'feedback_title': 'Зворотний зв’язок',
        'feedback_copy': 'Залиште відгук або запитання, ми обов’язково його прочитаємо.',
        'message': 'Повідомлення', 'send': 'Надіслати', 'step_new': 'Нове',
        'step_preparing': 'Готується', 'step_delivering': 'Доставляється', 'step_done': 'Виконано',
        'rating_average': 'Середня оцінка та кількість оцінок', 'no_ratings': 'Ще немає оцінок',
        'your_rating': 'Ваша оцінка', 'rate': 'Оцініть', 'out_of_5': 'з 5',
        'favorite_add': 'Додати в улюблене', 'favorite_remove': 'Прибрати з улюбленого',
        'unavailable': 'Немає в наявності', 'price': 'Ціна', 'promo_discount': 'знижка',
        'delivery_address': 'Адреса доставки', 'completed': 'виконано',
        'status_new': 'Нове', 'status_preparing': 'Готується', 'status_delivering': 'Доставляється',
        'status_done': 'Виконано', 'status_cancelled': 'Скасовано',
    },
    'en': {
        'home': 'Home', 'menu': 'Menu', 'delivery': 'Delivery', 'about': 'About us', 'cart': 'Cart',
        'track': 'Track order', 'feedback': 'Feedback', 'admin': 'Admin panel', 'logout': 'Log out',
        'login': 'Log in', 'add_cart': 'Add to cart', 'search': 'Search',
        'search_name': 'Search by name...', 'all_categories': 'All categories', 'find': 'Search',
        'reset': 'Reset', 'nothing_found': 'No results found.', 'available': 'Available',
        'loading': 'Loading…', 'not_found_title': 'Page not found',
        'not_found': 'Sorry, this page does not exist.', 'back_home': 'Back home',
        'free_delivery': 'Left to free delivery', 'free_delivery_reached': 'Free delivery unlocked!',
        'delivery_threshold': 'Free delivery from', 'menu_title': 'Menu', 'cart_title': 'Cart',
        'order': 'Checkout', 'continue': 'Continue shopping', 'empty_cart': 'Your cart is empty.',
        'update': 'Update', 'remove': 'Remove', 'checkout': 'Checkout', 'name': 'Name',
        'phone': 'Phone', 'email': 'Email (optional)', 'address': 'Delivery address',
        'comment': 'Order comment', 'promo': 'Promo code', 'confirm': 'Place order',
        'your_order': 'Your order', 'total': 'Subtotal', 'pay': 'Total due', 'product': 'Product',
        'quantity': 'Quantity', 'sum': 'Amount', 'footer': 'Our project', 'theme': 'Toggle theme',
        'open_menu': 'Open menu', 'close_menu': 'Close menu', 'track_title': 'Track your order',
        'order_no': 'Order number', 'placed': 'Placed', 'status': 'Status',
        'steps': 'Order progress', 'repeat': 'Order again',
        'min_price': 'Price from', 'max_price': 'Price to', 'sort_name': 'Name',
        'sort_low': 'Price: low to high', 'sort_high': 'Price: high to low',
        'sort_rating': 'Top rated', 'sort_new': 'Newest', 'only_available': 'Available only',
        'apply': 'Apply filters', 'found': 'Found', 'feedback_title': 'Feedback',
        'feedback_copy': 'Send a review or question and our team will read it.',
        'message': 'Message', 'send': 'Send', 'step_new': 'New',
        'step_preparing': 'Preparing', 'step_delivering': 'On the way', 'step_done': 'Completed',
        'rating_average': 'Average rating and number of reviews', 'no_ratings': 'No ratings yet',
        'your_rating': 'Your rating', 'rate': 'Rate this product', 'out_of_5': 'out of 5',
        'favorite_add': 'Add to favorites', 'favorite_remove': 'Remove from favorites',
        'unavailable': 'Unavailable', 'price': 'Price', 'promo_discount': 'discount',
        'delivery_address': 'Delivery address', 'completed': 'completed',
        'status_new': 'New', 'status_preparing': 'Preparing', 'status_delivering': 'On the way',
        'status_done': 'Completed', 'status_cancelled': 'Cancelled',
    },
}


def current_locale():
    # Admin tools and forms deliberately remain in Ukrainian.
    if request.path.startswith('/admin'):
        return 'uk'
    chosen = session.get('locale')
    if chosen in MESSAGES:
        return chosen
    return request.accept_languages.best_match(['uk', 'en']) or 'uk'


def translate(key):
    locale = current_locale()
    return MESSAGES[locale].get(key, MESSAGES['uk'].get(key, key))


@bp.route('/lang/<code>')
def set_language(code):
    session['locale'] = code if code in MESSAGES else 'uk'
    target = request.args.get('next') or request.referrer or url_for('home')
    parsed = urlsplit(target)
    # Redirect only to a same-host local URL; reject scheme-relative and backslash tricks.
    if parsed.scheme or parsed.netloc or not parsed.path.startswith('/') or parsed.path.startswith('//') or '\\' in parsed.path:
        target = url_for('home')
    return redirect(target)
