"""Integration тести GET /health — його викликають HEALTHCHECK у Dockerfile і compose.yaml."""
import sqlite3

import pytest

import models

pytestmark = pytest.mark.integration


def test_health_reports_healthy_database(client):
    # Act
    response = client.get('/health')
    # Assert
    assert response.status_code == 200
    assert response.get_json() == {'status': 'healthy', 'database': 'connected'}


def test_health_returns_500_when_database_is_unavailable(client, monkeypatch, caplog):
    # Arrange: база недоступна (наприклад, volume змонтовано без прав на запис)
    def broken_db():
        raise sqlite3.OperationalError('unable to open database file')
    monkeypatch.setattr(models, 'get_db', broken_db)
    # Act
    with caplog.at_level('ERROR', logger='kubyk'):
        response = client.get('/health')
    # Assert: Docker побачить код 500 і позначить контейнер unhealthy
    assert response.status_code == 500
    assert response.get_json() == {'status': 'unhealthy', 'database': 'error'}
    # технічні подробиці — лише в логах сервера, у відповідь назовні вони не потрапляють
    assert 'unable to open' in caplog.text
    assert 'unable to open' not in response.get_data(as_text=True)


def test_api_health_is_kept_for_frontend(client):
    # Assert: індикатор стану API на сторінці /api-demo і далі працює
    assert client.get('/api/health').status_code == 200


def test_server_error_is_logged(app, client, caplog):
    # Arrange: маршрут, який падає з необробленим винятком
    app.config['PROPAGATE_EXCEPTIONS'] = False

    @app.get('/api/boom')
    def boom():
        raise RuntimeError('тестова помилка')

    # Act
    with caplog.at_level('ERROR', logger='kubyk'):
        response = client.get('/api/boom')
    # Assert: користувач бачить JSON, а в логах контейнера є запис про помилку
    assert response.status_code == 500
    assert response.get_json() == {'error': 'Внутрішня помилка сервера. Спробуйте пізніше.'}
    assert 'Помилка 500 на GET /api/boom' in caplog.text
