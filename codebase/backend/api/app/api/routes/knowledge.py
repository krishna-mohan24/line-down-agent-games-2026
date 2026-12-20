from __future__ import annotations

from fastapi import APIRouter, Query, status

from app.api.deps import EmbedderDep, PublisherDep, SessionDep, SettingsDep
from app.schemas.knowledge import Article, ArticleCreate, ArticleList, SearchRequest, SearchResponse
from app.services import knowledge

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/articles", response_model=ArticleList)
async def list_articles(
    session: SessionDep, q: str | None = Query(default=None, max_length=200), limit: int = Query(50, ge=1, le=200)
) -> ArticleList:
    return ArticleList(items=await knowledge.list_articles(session, q, limit))


@router.get("/articles/{id_or_slug}", response_model=Article)
async def get_article(id_or_slug: str, session: SessionDep) -> Article:
    return await knowledge.get_article(session, id_or_slug)


@router.post("/articles", response_model=Article, status_code=status.HTTP_201_CREATED)
async def create_article(body: ArticleCreate, session: SessionDep, publisher: PublisherDep) -> Article:
    return await knowledge.create_article(session, publisher, body)


@router.post("/search", response_model=SearchResponse)
async def search(
    body: SearchRequest, session: SessionDep, embedder: EmbedderDep, settings: SettingsDep
) -> SearchResponse:
    min_score = body.min_score if body.min_score is not None else settings.search_min_score
    return await knowledge.search(session, embedder, body.query, body.top_k, min_score)
