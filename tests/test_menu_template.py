"""Тести меню після виносу в шаблон menu.html (картка товару з частинами _card_*.html)."""
import pytest


def test_menu_has_single_route(app):
    rules = [rule for rule in app.url_map.iter_rules() if rule.rule == '/menu']

    assert len(rules) == 1
    assert rules[0].endpoint == 'shop.menu'


def test_menu_shows_products_from_database(client):
    html = client.get('/menu').get_data(as_text=True)

    assert 'Еспресо' in html
    assert 'Додати в кошик' in html


def test_new_product_appears_in_menu_with_database_price(client):
    client.post('/api/v1/products', json={'name': 'Новинка', 'price': 123.45, 'category': 'Кава'})

    html = client.get('/menu').get_data(as_text=True)

    assert 'Новинка' in html
    assert '123.45 ₴' in html


def test_unavailable_product_is_hidden_from_menu(client):
    created = client.post('/api/v1/products', json={'name': 'Прихований', 'price': 10, 'category': 'Кава',
                                                    'is_available': False}).get_json()

    html = client.get('/menu').get_data(as_text=True)

    assert created['name'] not in html


def test_product_name_is_escaped(client):
    client.post('/api/v1/products', json={'name': '<script>alert(1)</script>', 'price': 10, 'category': 'Кава'})

    html = client.get('/menu').get_data(as_text=True)

    assert '<script>alert(1)</script>' not in html
    assert '&lt;script&gt;' in html


def test_every_card_has_add_to_cart_form(client):
    html = client.get('/menu').get_data(as_text=True)

    assert html.count('action="/cart/add/') == html.count('<article')


@pytest.mark.parametrize('url', ['/menu', '/menu?q=кава', '/menu?category=Кава', '/menu?q=немає-такого'])
def test_menu_pages_open(client, url):
    assert client.get(url).status_code == 200
