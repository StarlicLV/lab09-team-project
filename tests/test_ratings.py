"""Тести учасника 1: рейтинг товарів (схема AAA)."""
import sqlite3

import pytest

import models
from routes.ratings import parse_rating


def rating_rows(app):
    with app.app_context():
        return [tuple(r) for r in models.query_db('SELECT product_id, rating FROM product_ratings')]


# ---------- unit ----------

@pytest.mark.parametrize('raw, expected', [('1', 1), ('5', 5), (' 3', 3), (4, 4)])
def test_parse_rating_accepts_values_from_one_to_five(raw, expected):
    # Arrange
    # Act
    result = parse_rating(raw)
    # Assert
    assert result == expected


@pytest.mark.parametrize('raw', ['0', '6', '-1', '4.5', 'abc', '', None])
def test_parse_rating_rejects_everything_else(raw):
    # Arrange
    # Act
    result = parse_rating(raw)
    # Assert
    assert result is None


def test_database_rejects_rating_outside_range(app):
    # Arrange
    with app.app_context():
        db = models.get_db()
        # Act / Assert
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('INSERT INTO product_ratings (product_id, rating) VALUES (4, 6)')


# ---------- форма оцінки ----------

def test_menu_shows_no_ratings_message_at_first(anonymous_client):
    # Arrange
    # Act
    html = anonymous_client.get('/menu').get_data(as_text=True)
    # Assert
    assert 'Ще немає оцінок' in html
    assert 'name="rating"' in html


def test_rate_product_saves_rating_and_shows_average(app, anonymous_client):
    # Arrange
    # Act
    response = anonymous_client.post('/rate/4', data={'rating': '4'})
    # Assert
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/menu#rating-4')
    assert rating_rows(app) == [(4, 4)]
    html = anonymous_client.get('/menu').get_data(as_text=True)
    assert '4.0' in html
    assert 'Ваша оцінка' in html


def test_same_session_cannot_rate_product_twice(app, anonymous_client):
    # Arrange
    anonymous_client.post('/rate/4', data={'rating': '5'})
    # Act
    anonymous_client.post('/rate/4', data={'rating': '1'})
    # Assert
    assert rating_rows(app) == [(4, 5)]


def test_same_session_can_rate_different_products(app, anonymous_client):
    # Arrange
    # Act
    anonymous_client.post('/rate/4', data={'rating': '5'})
    anonymous_client.post('/rate/1', data={'rating': '3'})
    # Assert
    assert sorted(rating_rows(app)) == [(1, 3), (4, 5)]


def test_average_and_count_combine_ratings_from_different_sessions(app):
    # Arrange
    first, second = app.test_client(), app.test_client()
    first.post('/rate/4', data={'rating': '5'})
    second.post('/rate/4', data={'rating': '4'})
    # Act
    html = app.test_client().get('/menu').get_data(as_text=True)
    # Assert
    assert '4.5' in html
    assert '(2)' in html


@pytest.mark.parametrize('value', ['0', '6', 'abc', ''])
def test_invalid_rating_is_not_saved(app, anonymous_client, value):
    # Arrange
    # Act
    response = anonymous_client.post('/rate/4', data={'rating': value})
    # Assert
    assert response.status_code == 302
    assert rating_rows(app) == []


def test_missing_rating_field_is_not_saved(app, anonymous_client):
    # Arrange
    # Act
    anonymous_client.post('/rate/4', data={})
    # Assert
    assert rating_rows(app) == []


def test_rating_unknown_product_returns_404(anonymous_client):
    # Arrange
    # Act
    response = anonymous_client.post('/rate/9999', data={'rating': '5'})
    # Assert
    assert response.status_code == 404


def test_rate_requires_post(anonymous_client):
    # Arrange
    # Act
    response = anonymous_client.get('/rate/4')
    # Assert
    assert response.status_code == 405


def test_rate_returns_to_same_site_page_from_referrer(anonymous_client):
    # Arrange
    headers = {'Referer': 'http://localhost/menu?q=cake'}
    # Act
    response = anonymous_client.post('/rate/4', data={'rating': '5'}, headers=headers)
    # Assert
    assert response.headers['Location'].endswith('/menu?q=cake#rating-4')


@pytest.mark.parametrize('referrer', ['http://evil.example/steal', '//evil.example/x', 'https://localhost.evil.example/'])
def test_rate_does_not_redirect_outside_the_site(anonymous_client, referrer):
    # Arrange
    # Act
    response = anonymous_client.post('/rate/4', data={'rating': '5'}, headers={'Referer': referrer})
    # Assert
    assert 'evil.example' not in response.headers['Location']
    assert response.headers['Location'].endswith('/menu#rating-4')


def test_deleting_product_deletes_its_ratings(app, anonymous_client):
    # Arrange
    anonymous_client.post('/rate/8', data={'rating': '5'})
    # Act
    with app.app_context():
        models.execute_db('DELETE FROM products WHERE id = 8')
    # Assert
    assert rating_rows(app) == []
