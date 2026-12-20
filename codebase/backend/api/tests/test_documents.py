"""Document upload, pages and proposals (BL-003, t11). Needs Postgres (see conftest.py).

Fixtures are small files generated here (never the eval samples). Each test starts from a clean test supply chain.
"""

import io
import os
import uuid
from pathlib import Path

from ag_common.models import LinkProposal
from PIL import Image
from sqlalchemy import update

from tests.support import run as _run
from tests.test_graph import seeded  # noqa: F401 (fixture)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), tuple(uuid.uuid4().bytes[:3])).save(buf, format="PNG")  # unique bytes per call
    return buf.getvalue()


def _pdf(pages: int) -> bytes:
    images = [Image.new("RGB", (200, 100), tuple(uuid.uuid4().bytes[:3])) for _ in range(pages)]
    buf = io.BytesIO()
    images[0].save(buf, format="PDF", save_all=True, append_images=images[1:])
    return buf.getvalue()


def _upload(client, data: bytes, name: str = "doc.pdf", content_type: str = "application/octet-stream"):
    return client.post("/api/documents", files={"file": (name, data, content_type)})


def _error(r) -> str:
    assert r.status_code == 422, r.text
    return r.json()["error"]["code"]


def test_caps_and_types_give_422(client, seeded):  # noqa: F811
    assert _error(_upload(client, b"")) == "empty_file"
    assert _error(_upload(client, PNG_MAGIC + b"\0" * (10 * 1024 * 1024))) == "too_large"
    r = _upload(client, _pdf(6))
    assert _error(r) == "too_many_pages" and "5 pages" in r.json()["error"]["message"]
    r = _upload(client, b"NorthRiver supplies Brightline", "links.txt", "text/plain")
    assert _error(r) == "unsupported_file" and "PNG, JPEG or PDF" in r.json()["error"]["message"]
    # The name and the declared type don't count, the bytes do.
    assert _error(_upload(client, b"plain text", "fake.pdf", "application/pdf")) == "unsupported_file"


def test_same_bytes_are_deduplicated(client, seeded):  # noqa: F811
    png = _png()
    first = _upload(client, png, "photo.png")
    assert first.status_code == 201, first.text
    assert first.json()["deduplicated"] is False and first.json()["mime"] == "image/png"
    again = _upload(client, png, "renamed.png")
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"] and again.json()["deduplicated"] is True


def test_pdf_pages_render_as_png(client, seeded):  # noqa: F811
    r = _upload(client, _pdf(2), "brightline-subtier.pdf")
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["mime"] == "application/pdf" and doc["page_count"] == 2 and doc["filename"] == "brightline-subtier.pdf"
    meta = client.get(f"/api/documents/{doc['id']}").json()
    assert meta["page_count"] == 2 and meta["created_at"]
    page = client.get(f"/api/documents/{doc['id']}/pages/2")
    assert page.status_code == 200
    assert page.headers["content-type"] == "image/png" and page.headers["cache-control"] == "private, max-age=3600"
    assert page.content.startswith(PNG_MAGIC)
    width, height = Image.open(io.BytesIO(page.content)).size  # 200 x 100 pt at 150 dpi
    assert abs(width - 200 * 150 / 72) <= 1 and abs(height - 100 * 150 / 72) <= 1
    assert client.get(f"/api/documents/{doc['id']}/pages/3").status_code == 404
    assert client.get(f"/api/documents/{uuid.uuid4()}").json()["error"]["code"] == "document_not_found"


def _batch(n: int) -> dict:
    return {"items": [{"page_no": 1, "kind": "supplies", "src_raw": f"NorthRiver Aluminum ({i})",
                       "dst_raw": "Brightline Stamping", "material": "aluminum sheet", "status": "proposed",
                       "evidence_quote": "NorthRiver Aluminum, Plant 2", "evidence_box": [120, 80, 180, 920],
                       "confidence": 0.9, "extracted_by_model": "test-model"} for i in range(n)]}


def test_proposals_replace_undecided_and_keep_decided(client, seeded):  # noqa: F811
    doc_id = _upload(client, _png(), "page.png").json()["id"]
    url = f"/api/documents/{doc_id}/proposals"
    first = client.post(url, json=_batch(2))
    assert first.status_code == 200, first.text
    assert len(first.json()["items"]) == 2 and all(p["id"] for p in first.json()["items"])
    assert len(client.post(url, json=_batch(2)).json()["items"]) == 2
    assert len(client.get(url).json()["items"]) == 2  # a retry replaced, didn't duplicate

    approved_id = client.get(url).json()["items"][0]["id"]

    async def approve(session):
        await session.execute(
            update(LinkProposal).where(LinkProposal.id == uuid.UUID(approved_id)).values(status="approved",
                                                                                         decided_by="test")
        )

    _run(approve)
    client.post(url, json=_batch(3))
    items = client.get(url).json()
    assert items["document_id"] == doc_id
    assert sorted(p["status"] for p in items["items"]) == ["approved", "proposed", "proposed", "proposed"]
    assert next(p for p in items["items"] if p["id"] == approved_id)["decided_by"] == "test"
    assert client.post(url, json={"items": []}).status_code == 422
    assert client.post(url, json={"items": [{**_batch(1)["items"][0], "page_no": 2}]}).status_code == 422


def test_demo_reset_deletes_stored_files(client, seeded):  # noqa: F811
    doc_id = _upload(client, _png(), "page.png").json()["id"]
    folder = Path(os.environ["DOCUMENTS_DIR"]) / "documents" / doc_id
    assert (folder / "pages" / "1.png").is_file() and (folder / "original.png").is_file()
    assert client.post("/api/admin/demo-reset").status_code == 204
    assert not folder.exists()


def test_document_routes_need_auth(anon_client):
    doc = uuid.uuid4()
    assert anon_client.post("/api/documents", files={"file": ("a.png", b"x")}).status_code == 401
    assert anon_client.get(f"/api/documents/{doc}").status_code == 401
    assert anon_client.get(f"/api/documents/{doc}/pages/1").status_code == 401
    assert anon_client.get(f"/api/documents/{doc}/proposals").status_code == 401
    assert anon_client.post(f"/api/documents/{doc}/proposals", json=_batch(1)).status_code == 401
