import pytest
import pymupdf as fitz

from app import create_app, db


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
            "JWT_SECRET_KEY": "pytest-signing-key-with-more-than-32-bytes",
            "UPLOAD_DIR": str(tmp_path / "uploads"),
            "TEST_LOGIN_ENABLED": True,
            "MAX_UPLOAD_SIZE": 1024,
        }
    )
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_headers(client):
    result = client.post("/api/v1/auth/test-login", json={"nickname": "学习者"})
    assert result.status_code == 201
    token = result.get_json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def pdf_bytes():
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "PDF learning content")
    data = pdf.tobytes()
    pdf.close()
    return data
