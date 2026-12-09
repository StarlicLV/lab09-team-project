"""Participant 3 language and image regression checks."""
from io import BytesIO
from pathlib import Path
import models

def test_accept_language_and_safe_language_switch(anonymous_client):
    english = anonymous_client.get('/', headers={'Accept-Language': 'en-US,en;q=0.9'})
    assert english.status_code == 200
    assert b'<html lang="en">' in english.data
    assert b'Home' in english.data
    response = anonymous_client.get('/lang/en?next=https://evil.example', follow_redirects=False)
    assert response.status_code == 302
    assert response.location == '/'
    with anonymous_client.session_transaction() as session:
        assert session['locale'] == 'en'

def test_unknown_language_falls_back_to_ukrainian(anonymous_client):
    response = anonymous_client.get('/lang/fr', follow_redirects=True)
    assert response.status_code == 200
    assert b'<html lang="uk">' in response.data

def test_admin_product_upload_and_english_fields(client, app):
    product_name = '\u0422\u0435\u0441\u0442\u043e\u0432\u0438\u0439 \u0434\u0435\u0441\u0435\u0440\u0442'
    response = client.post('/admin/products/add', data={
        'name': product_name, 'name_en': 'Test dessert',
        'description': '\u041e\u043f\u0438\u0441', 'description_en': 'Description',
        'price': '123', 'category': '\u0422\u0435\u0441\u0442\u0438', 'is_available': '1',
        'image': (BytesIO(b'\x89PNG\r\n\x1a\nimage-data'), 'cake.png'),
    }, content_type='multipart/form-data', follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        product = models.query_db('SELECT * FROM products WHERE name = ?', (product_name,), one=True)
    assert product['name_en'] == 'Test dessert'
    assert product['description_en'] == 'Description'
    assert product['image'].endswith('.png')
    upload = client.get('/uploads/' + product['image'])
    assert upload.status_code == 200
    assert upload.data.startswith(b'\x89PNG')
    assert (Path(app.config['DATABASE']).parent / 'uploads' / product['image']).is_file()

def test_invalid_upload_is_rejected(client, app):
    response = client.post('/admin/products/add', data={
        'name': 'Bad image', 'description': '', 'price': '1', 'category': 'x',
        'image': (BytesIO(b'not an image'), 'bad.png'),
    }, content_type='multipart/form-data')
    assert response.status_code == 200
    assert '\u0424\u0430\u0439\u043b \u043d\u0435 \u0441\u0445\u043e\u0436\u0438\u0439'.encode() in response.data
    with app.app_context():
        assert models.query_db('SELECT id FROM products WHERE name = ?', ('Bad image',), one=True) is None

def test_checkout_remembers_contact_between_validation_attempts(client):
    with client.session_transaction() as session:
        session['cart'] = {'1': 1}
    form = {'name': '\u041c\u0430\u043a\u0441\u0438\u043c', 'phone': '+380501112233',
            'email': '', 'address': '', 'comment': '', 'promo_code': ''}
    response = client.post('/checkout', data=form)
    assert response.status_code == 200
    with client.session_transaction() as session:
        assert session['checkout_contact']['name'] == form['name']
    assert form['name'].encode() in client.get('/checkout').data

def test_custom_404_and_mobile_css(anonymous_client):
    missing = anonymous_client.get('/this-page-does-not-exist')
    assert missing.status_code == 404
    assert '\u0421\u0442\u043e\u0440\u0456\u043d\u043a\u0443'.encode() in missing.data
    css = anonymous_client.get('/static/css/lab09.css')
    assert css.status_code == 200
    assert b'420px' in css.data
