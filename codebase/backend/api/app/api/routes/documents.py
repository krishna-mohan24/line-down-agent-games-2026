"""Supplier documents (BL-003). Behind the access gate like every route; proposals are posted by the agents service."""

from __future__ import annotations

from fastapi import APIRouter, Path, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile

from app.api.deps import SessionDep, StorageDep
from app.core.errors import ApiError
from app.schemas.documents import DocumentMeta, DocumentProposals, ProposalBatch, ProposalList, UploadResult
from app.services import documents

router = APIRouter(prefix="/documents", tags=["documents"])

_MULTIPART_OVERHEAD = 64 * 1024  # boundaries and part headers around the file


@router.post(
    "",
    response_model=UploadResult,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": UploadResult, "description": "Same bytes already uploaded (deduplicated)"}},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {"type": "object", "required": ["file"],
                               "properties": {"file": {"type": "string", "format": "binary"}}}
                }
            },
        }
    },
)
async def upload_document(request: Request, session: SessionDep, storage: StorageDep) -> JSONResponse:
    """Upload one PNG, JPEG or PDF (at most 10 MB and 5 pages) in the multipart field `file`."""
    # Refuse an oversized body before parsing it, when the client says how big it is.
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > documents.MAX_BYTES + _MULTIPART_OVERHEAD:
        raise documents.too_large()
    try:
        form = await request.form(max_files=1, max_fields=5)
    except Exception as exc:  # not multipart, or a malformed body
        raise ApiError(422, "file: send one file in the multipart field 'file'.", code="invalid_request") from exc
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise ApiError(422, "file: send one file in the multipart field 'file'.", code="invalid_request")
        data = await file.read(documents.MAX_BYTES + 1)
        result, created = await documents.upload(session, storage, data, file.filename)
    finally:
        await form.close()
    return JSONResponse(result.model_dump(mode="json"), status_code=201 if created else 200)


@router.get("/{document_id}", response_model=DocumentMeta)
async def get_document(document_id: str, session: SessionDep) -> DocumentMeta:
    return await documents.get_meta(session, document_id)


@router.get(
    "/{document_id}/pages/{n}",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "The page as PNG"}},
)
async def get_page(document_id: str, session: SessionDep, storage: StorageDep, n: int = Path(ge=1, le=100)) -> Response:
    png = await documents.get_page(session, storage, document_id, n)
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/{document_id}/proposals", response_model=ProposalList)
async def post_proposals(document_id: str, body: ProposalBatch, session: SessionDep) -> ProposalList:
    """Replace the document's undecided proposals with this batch (idempotent); decided ones are kept."""
    return ProposalList(items=await documents.replace_proposals(session, document_id, body))


@router.get("/{document_id}/proposals", response_model=DocumentProposals)
async def list_proposals(document_id: str, session: SessionDep) -> DocumentProposals:
    return await documents.list_proposals(session, document_id)
