"""Supplier document upload, page images and link proposals (BL-003; product F8, BR3; ADR 009, 011).

- The type comes from the file's magic bytes, never its name or Content-Type: PNG, JPEG or PDF only.
- Caps: 10 MB and 5 pages. Same bytes (sha256) return the existing document (`deduplicated: true`).
- Pages are stored as PNG: PDF pages rendered at 150 dpi with pypdfium2, images re-encoded with Pillow (EXIF
  orientation applied), so the model and the UI read the same bytes.
- Proposals posted by the agents replace the document's undecided ones (`proposed`, `needs_clarification`) in one
  transaction, so a retry never duplicates; decided rows (`approved`, `rejected`) are never touched. A proposal is
  never a confirmed link (BR3): only an approval (BL-005) writes an edge.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import uuid

from ag_common.models import Document, LinkProposal, Node
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.schemas.documents import DocumentMeta, DocumentProposals, ProposalBatch, ProposalOut, UploadResult
from app.services.storage import Storage

log = logging.getLogger(__name__)

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 5
DPI = 150
UNDECIDED = ("proposed", "needs_clarification")
WHAT_WORKS = "Upload a PNG, JPEG or PDF of at most 10 MB and 5 pages."
_EXT = {"image/png": "png", "image/jpeg": "jpg", "application/pdf": "pdf"}


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def unsupported(detail: str = "This file type isn't supported.") -> ApiError:
    return ApiError(422, f"{detail} {WHAT_WORKS}", code="unsupported_file")


def too_large() -> ApiError:
    return ApiError(422, f"The file is larger than 10 MB. {WHAT_WORKS}", code="too_large")


def empty_file() -> ApiError:
    return ApiError(422, f"The file is empty. {WHAT_WORKS}", code="empty_file")


def _too_many_pages(n: int) -> ApiError:
    return ApiError(
        422,
        f"The PDF has {n} pages; at most {MAX_PAGES} are read. Upload the pages that matter as a PDF of at most "
        f"{MAX_PAGES} pages, or as PNG or JPEG images.",
        code="too_many_pages",
    )


def clean_filename(name: str | None) -> str | None:
    if not name:
        return None
    base = re.split(r"[\\/]", name)[-1].strip()
    base = re.sub(r"[\x00-\x1f\x7f]", "", base)
    return base[:200] or None


def render_pages(data: bytes, mime: str) -> list[bytes]:
    """PNG bytes per page. Blocking (CPU): call it in a worker thread."""
    from PIL import Image, ImageOps

    if mime == "application/pdf":
        import pypdfium2 as pdfium

        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            raise unsupported("This PDF can't be read (damaged or password-protected).") from exc
        try:
            n = len(pdf)
            if n == 0:
                raise empty_file()
            if n > MAX_PAGES:
                raise _too_many_pages(n)
            pages = []
            for i in range(n):
                image = pdf[i].render(scale=DPI / 72).to_pil()
                buf = io.BytesIO()
                image.save(buf, format="PNG", optimize=True)
                pages.append(buf.getvalue())
            return pages
        finally:
            pdf.close()

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            image = ImageOps.exif_transpose(image)
            if image.mode not in ("RGB", "RGBA", "L", "LA"):
                image = image.convert("RGB")
            buf = io.BytesIO()
            image.save(buf, format="PNG", optimize=True)
            return [buf.getvalue()]
    except (OSError, Image.DecompressionBombError, ValueError) as exc:
        raise unsupported("This image can't be read (damaged or too many pixels).") from exc


def _key(doc_id: uuid.UUID, name: str = "") -> str:
    return f"documents/{doc_id}/{name}".rstrip("/")


async def upload(
    session: AsyncSession, storage: Storage, data: bytes, filename: str | None
) -> tuple[UploadResult, bool]:
    """Returns the result and whether a new document was created."""
    if not data:
        raise empty_file()
    if len(data) > MAX_BYTES:
        raise too_large()
    mime = sniff(data)
    if mime is None:
        raise unsupported()
    sha = hashlib.sha256(data).hexdigest()

    existing = await session.scalar(select(Document).where(Document.sha256 == sha))
    if existing:
        return _dedup(existing), False

    pages = await asyncio.to_thread(render_pages, data, mime)
    doc_id = uuid.uuid4()
    await storage.put(_key(doc_id, f"original.{_EXT[mime]}"), data, mime)
    for n, png in enumerate(pages, start=1):
        await storage.put(_key(doc_id, f"pages/{n}.png"), png, "image/png")

    doc = Document(id=doc_id, gcs_uri=storage.uri(_key(doc_id, f"original.{_EXT[mime]}")), sha256=sha, mime=mime,
                   page_count=len(pages), filename=clean_filename(filename))
    session.add(doc)
    try:
        await session.commit()
    except IntegrityError:
        # The same bytes were uploaded concurrently: keep the first, drop this copy's files.
        await session.rollback()
        await delete_files(storage, [doc_id])
        existing = await session.scalar(select(Document).where(Document.sha256 == sha))
        if existing is None:
            raise
        return _dedup(existing), False
    log.info("document uploaded", extra={"document_id": str(doc_id), "mime": mime, "pages": len(pages)})
    return UploadResult(id=doc_id, filename=doc.filename, mime=mime, page_count=len(pages), deduplicated=False), True


def _dedup(doc: Document) -> UploadResult:
    return UploadResult(id=doc.id, filename=doc.filename, mime=doc.mime, page_count=doc.page_count or 0,
                        deduplicated=True)


def _parse_id(document_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(document_id)
    except ValueError as exc:
        raise ApiError(404, "Document not found.", code="document_not_found") from exc


async def _document(session: AsyncSession, document_id: str, *, lock: bool = False) -> Document:
    stmt = select(Document).where(Document.id == _parse_id(document_id))
    doc = await session.scalar(stmt.with_for_update() if lock else stmt)
    if doc is None:
        raise ApiError(404, "Document not found.", code="document_not_found")
    return doc


async def get_meta(session: AsyncSession, document_id: str) -> DocumentMeta:
    return DocumentMeta.model_validate(await _document(session, document_id))


async def get_page(session: AsyncSession, storage: Storage, document_id: str, n: int) -> bytes:
    doc = await _document(session, document_id)
    data = await storage.get(_key(doc.id, f"pages/{n}.png")) if 1 <= n <= (doc.page_count or 0) else None
    if data is None:
        raise ApiError(404, f"Page {n} not found.", code="not_found")
    return data


async def replace_proposals(session: AsyncSession, document_id: str, batch: ProposalBatch) -> list[ProposalOut]:
    doc = await _document(session, document_id, lock=True)  # serializes concurrent retries for one document
    for item in batch.items:
        if item.page_no is not None and item.page_no > (doc.page_count or 0):
            raise ApiError(422, f"page_no {item.page_no}: the document has {doc.page_count} pages.")
    node_ids = {i for item in batch.items for i in (item.src_id, item.dst_id, item.part_id) if i}
    if node_ids:
        found = set((await session.scalars(select(Node.id).where(Node.id.in_(node_ids)))).all())
        if unknown := node_ids - found:
            raise ApiError(422, f"Unknown node ids: {', '.join(sorted(map(str, unknown)))}.")

    await session.execute(
        delete(LinkProposal).where(LinkProposal.document_id == doc.id, LinkProposal.status.in_(UNDECIDED))
    )
    rows = []
    for item in batch.items:
        fields = item.model_dump(exclude={"candidates"})
        rows.append(LinkProposal(document_id=doc.id, candidates=[c.model_dump(mode="json") for c in item.candidates],
                                 **fields))
    session.add_all(rows)
    await session.commit()
    for row in rows:
        await session.refresh(row)
    return [ProposalOut.model_validate(r) for r in rows]


async def list_proposals(session: AsyncSession, document_id: str) -> DocumentProposals:
    doc = await _document(session, document_id)
    rows = (
        await session.scalars(
            select(LinkProposal)
            .where(LinkProposal.document_id == doc.id)
            .order_by(LinkProposal.page_no.nulls_last(), LinkProposal.created_at, LinkProposal.id)
        )
    ).all()
    return DocumentProposals(document_id=doc.id, items=[ProposalOut.model_validate(r) for r in rows])


async def delete_files(storage: Storage, document_ids: list[uuid.UUID]) -> None:
    """Best effort: a failure is logged, never raised (demo reset and upload races call it after the DB work)."""
    for doc_id in document_ids:
        try:
            await storage.delete_prefix(_key(doc_id))
        except Exception:
            log.warning("document files not deleted", extra={"document_id": str(doc_id)}, exc_info=True)
