"""Query API routes: agent query with SSE streaming support."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import KnowledgeAgent
from app.core.security import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.query import AnswerResponse, QueryEvent, QueryRequest

router = APIRouter(tags=["query"])


async def _emit_event(
    events: list[QueryEvent],
    event: str,
    message: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    """Collect an event for SSE streaming."""
    events.append(QueryEvent(event=event, message=message, data=data or {}))


def _sse_format(event: QueryEvent) -> str:
    """Format a QueryEvent as an SSE data frame."""
    payload = json.dumps(event.model_dump(mode="json"))
    return f"data: {payload}\n\n"


async def _build_answer_response(result: dict[str, Any]) -> AnswerResponse:
    """Build an AnswerResponse from the agent result dict."""
    sources = result.get("sources") or []
    return AnswerResponse(
        answer=result["answer"],
        confidence=result["confidence"],
        confidence_score=result.get("confidence_score", 0.0),
        knowledge_date=result.get("knowledge_date"),
        sources=[s if isinstance(s, dict) else {} for s in sources],
        conflicts=result.get("conflicts") or [],
        evidence=result.get("evidence") or [],
        unresolved_questions=result.get("unresolved_questions") or [],
        verification_iterations=result.get("verification_iterations", 0),
        verification_feedback=result.get("verification_feedback") or [],
    )


@router.post("/query")
async def query_agent(
    request: QueryRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    stream: bool = Query(True, description="Set to false for JSON response"),
) -> Any:
    """Run the agent query. Returns SSE stream by default, JSON with ?stream=false."""
    tenant_id = str(current_user.tenant_id)
    events: list[QueryEvent] = []

    agent = KnowledgeAgent()

    async def emit(event: str, message: str, data: dict[str, Any]) -> None:
        await _emit_event(events, event, message, data)

    # Run the agent (collects events via emit)
    result = await agent.run(
        question=request.question,
        tenant_id=tenant_id,
        session=session,
        doc_types=request.doc_types,
        departments=request.departments,
        authorities=request.authorities,
        date_range=request.date_range,
        emit=emit,
    )

    answer_response = await _build_answer_response(result)

    if not stream:
        return JSONResponse(content=answer_response.model_dump(mode="json"))

    # Emit final complete event
    events.append(
        QueryEvent(
            event="complete",
            message="Answer complete.",
            data=answer_response.model_dump(mode="json"),
        )
    )

    async def event_generator():
        for event in events:
            yield _sse_format(event)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/query/sync", response_model=AnswerResponse)
async def query_agent_sync(
    request: QueryRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> AnswerResponse:
    """Run the agent query and return the final answer as JSON."""
    tenant_id = str(current_user.tenant_id)

    agent = KnowledgeAgent()
    result = await agent.run(
        question=request.question,
        tenant_id=tenant_id,
        session=session,
        doc_types=request.doc_types,
        departments=request.departments,
        authorities=request.authorities,
        date_range=request.date_range,
    )

    return await _build_answer_response(result)
