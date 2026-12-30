from io import BytesIO
from uuid import uuid4

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from matcher import MAX_BYTES, app, compare, connect


def test_similarity():
    assert compare("Python SQL", "Python SQL")["similarity"] == 100
    assert compare("Python", "Java")["similarity"] == 0
    report = compare("Postgres sklearn JavaScript", "PostgreSQL scikit-learn Java")
    assert report["matched"] == ["PostgreSQL", "Scikit-learn"]
    assert report["missing"] == ["Java"]


@pytest.fixture
def client():
    with TestClient(app) as http:
        yield http


@pytest.mark.parametrize("kind", ["txt", "docx"])
def test_store_and_delete(client, kind):
    data = b"Python SQL"
    if kind == "docx":
        doc = Document()
        doc.add_paragraph(data.decode())
        stream = BytesIO()
        doc.save(stream)
        data = stream.getvalue()
    response = client.post("/api/matches", files={"resume": ("test." + kind, data)},
                           data={"job": "Python SQL Docker"})
    assert response.status_code == 201
    result = response.json()
    path = "/api/matches/" + result["id"]
    try:
        assert result["matched"] == ["Python", "SQL"]
        assert result["missing"] == ["Docker"]
        assert 0 < result["similarity"] < 100
        assert client.get(path).json() == result
        with connect() as db:
            assert db.execute("SELECT resume_text, job_text FROM resume_matches WHERE id=%s",
                              (result["id"],)).fetchone() == ("Python SQL", "Python SQL Docker")
    finally:
        assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_invalid_documents(client):
    pdf = PdfWriter()
    pdf.add_blank_page(width=300, height=300)
    buf = BytesIO()
    pdf.write(buf)
    for name, payload, status in [
        ("test.gif", b"GIF", 415), ("empty.pdf", buf.getvalue(), 422),
        ("broken.docx", b"oops", 422), ("large.txt", b"a" * (MAX_BYTES + 1), 413),
        ("empty.txt", b" ", 422)
    ]:
        response = client.post("/api/matches", files={"resume": (name, payload)},
                               data={"job": "Python developer"})
        assert response.status_code == status
    assert client.get("/api/matches/" + str(uuid4())).status_code == 404
