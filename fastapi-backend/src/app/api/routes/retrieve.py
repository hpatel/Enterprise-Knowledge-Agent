"""Retrieval API routes: query → ranked evidence + conflicts."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.retrieval.conflict import ConflictEngine
from app.retrieval.evidence import EvidenceEngine
from app.retrieval.service import RetrievalService
from app.schemas.retrieval import RetrievalResponse, RetrieveRequest

router = APIRouter(tags=["retrieval"])


@router.post("/retrieve", response_model=RetrievalResponse)
async def retrieve(
    request: RetrieveRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> RetrievalResponse:
    """Retrieve ranked evidence for a query, with conflicts."""
    tenant_id = str(current_user.tenant_id)

    # 1. Search the vector store
    retrieval_service = RetrievalService()
    evidence = await retrieval_service.search(tenant_id, request, session)

    # 2. Score evidence
    evidence_engine = EvidenceEngine()
    evidence = evidence_engine.score(evidence, request.query)

    # 3. Detect conflicts
    conflicts = []
    if request.include_conflicts:
        conflict_engine = ConflictEngine()
        conflicts = await conflict_engine.detect(tenant_id, evidence, session)

    # 4. Get knowledge date
    knowledge_date = await retrieval_service.get_knowledge_date(tenant_id, session)

    return RetrievalResponse(
        query=request.query,
        evidence=evidence,
        conflicts=conflicts,
        knowledge_date=knowledge_date,
        total_evidence=len(evidence),
        truncated=len(evidence) >= request.top_k,
    )
