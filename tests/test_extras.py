"""Integration tests for Lab 9 catalog, favorites, statistics and export."""
from flask import current_app
import models

def test_catalog_search_filters_and_sorting(anonymous_client):
    response = anonymous_client.get('/catalog?min_price=60&max_price=80&sort=price_desc')
    assert response.status_code == 200
    assert '\u0424\u043b\u0435\u0442-\u0432\u0430\u0439\u0442'.encode() in response.data
    assert '\u0415\u0441\u043f\u0440\u0435\u0441\u043e</h3>'.encode() not in response.data

def test_catalog_searches_english_fields(anonymous_client, app):
    with app.app_context():
        models.execute_db('UPDATE products SET name_en = ?, description_en = ? WHERE id = 1',
                          ('Espresso', 'Strong coffee'))
    with anonymous_client.session_transaction() as session:
        session['locale'] = 'en'
    response = anonymous_client.get('/catalog?q=espresso')
    assert response.status_code == 200
    assert b'Espresso' in response.data

def test_favorites_toggle_and_listing(anonymous_client):
    response = anonymous_client.post('/favorites/toggle/1')
    assert response.status_code == 200
    assert response.get_json() == {'active': True, 'count': 1}
    favorites = anonymous_client.get('/favorites')
    assert favorites.status_code == 200
    assert '\u0415\u0441\u043f\u0440\u0435\u0441\u043e</h3>'.encode() in favorites.data
    response = anonymous_client.post('/favorites/toggle/1')
    assert response.get_json() == {'active': False, 'count': 0}

def test_stats_is_admin_only_and_csv_has_utf8_bom(anonymous_client, client):
    assert anonymous_client.get('/admin/stats').status_code == 302
    stats = client.get('/admin/stats')
    assert stats.status_code == 200
    assert b'revenue-chart' in stats.data
    assert b'status-chart' in stats.data
    csv_response = client.get('/admin/orders/export.csv')
    assert csv_response.status_code == 200
    assert csv_response.data.startswith(b'\xef\xbb\xbf')
    assert b'ID;' in csv_response.data

def test_csv_rejects_invalid_date(client):
    assert client.get('/admin/orders/export.csv?from=2026-99-99').status_code == 400

def test_free_delivery_progress_is_shown(anonymous_client):
    with anonymous_client.session_transaction() as session:
        session['cart'] = {'1': 1}
    response = anonymous_client.get('/cart')
    assert response.status_code == 200
    assert b'role="progressbar"' in response.data
    assert b'455' in response.data
