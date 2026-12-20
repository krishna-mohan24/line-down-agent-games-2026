"""Demo administration. Behind the access gate like every route (not in PUBLIC_PATHS)."""

from __future__ import annotations

from ag_common.models import Document, Edge, LinkProposal, ModelCall, Node, NoticeDraft
from fastapi import APIRouter, Response, status
from sqlalchemy import delete, exists, select

from app.api.deps import SessionDep, StorageDep
from app.services.documents import delete_files

router = APIRouter(tags=["admin"])


@router.post("/admin/demo-reset", status_code=status.HTTP_204_NO_CONTENT)
async def demo_reset(session: SessionDep, storage: StorageDep) -> Response:
    """Planned operator reset (architecture, BL-008): drop document-sourced links, proposals, the nodes created
    from them, and documents, in one transaction. It loads no data: reload the client data pack with
    scripts/load_dataset.py. The stored files go after the commit, best effort (failures are logged)."""
    document_ids = list((await session.scalars(select(Document.id))).all())
    await session.execute(delete(Edge).where(Edge.source == "document"))
    await session.execute(delete(LinkProposal))
    # Nodes an approval created from a document go too, once no link (of any source) still uses them.
    await session.execute(
        delete(Node).where(
            Node.attrs.has_key("created_from_proposal"),  # noqa: W601
            ~exists().where((Edge.src_id == Node.id) | (Edge.dst_id == Node.id)),
        )
    )
    await session.execute(delete(NoticeDraft))
    await session.execute(delete(ModelCall))
    await session.execute(delete(Document))
    await session.commit()
    await delete_files(storage, document_ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
