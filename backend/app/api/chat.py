import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .repos import readable_by
from ..core.database import get_db
from ..core.security import get_current_user
from ..models.models import User, Repository, ChatSession, ChatMessage
from ..schemas.schemas import SessionOut, ChatRequest
from ..services.retrieval import list_files, retrieve_chunks
from ..services.generation import stream_response

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/stream")
def chat_stream(
    data: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = db.query(Repository).filter(
        Repository.id == data.repo_id,
        readable_by(current_user),
    ).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    if repo.status != "indexed":
        raise HTTPException(
            status_code=400,
            detail=f"Repository not ready — current status: {repo.status}",
        )

    # Resolve or create session
    if data.session_id:
        session = db.query(ChatSession).filter(
            ChatSession.id == data.session_id,
            ChatSession.user_id == current_user.id,
            ChatSession.repo_id == data.repo_id,
        ).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
    else:
        session = ChatSession(user_id=current_user.id, repo_id=data.repo_id)
        db.add(session)
        db.commit()
        db.refresh(session)

    # Build conversation history from DB
    past = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id
    ).order_by(ChatMessage.id).all()

    history = []
    # Only complete turns: a question whose answer failed has no assistant message
    for question, answer in zip(past, past[1:]):
        if question.role == "user" and answer.role == "assistant":
            history.append({"question": question.content, "answer": answer.content})

    chunks = retrieve_chunks(data.query, data.repo_id, k=5)
    file_list = list_files(data.repo_id)

    # Persist user message before streaming
    user_msg = ChatMessage(session_id=session.id, role="user", content=data.query, sources=[])
    db.add(user_msg)
    db.commit()

    session_id_header = str(session.id)

    def generate():
        full_response = ""
        captured_sources = []

        for event in stream_response(data.query, chunks, history, file_list):
            yield event
            if event.startswith("data: "):
                try:
                    payload = json.loads(event[6:])
                    if payload["type"] == "done":
                        full_response = payload["full_response"]
                    elif payload["type"] == "sources":
                        captured_sources = payload["sources"]
                except Exception:
                    pass

        if not full_response:
            return

        # Persist assistant reply after stream completes
        assistant_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=full_response,
            sources=captured_sources,
        )
        db.add(assistant_msg)
        db.commit()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "X-Session-Id": session_id_header,
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.get("/sessions/{repo_id}", response_model=List[SessionOut])
def get_sessions(
    repo_id: int,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(ChatSession).filter(
        ChatSession.repo_id == repo_id,
        ChatSession.user_id == current_user.id,
        ChatSession.messages.any(),
    ).order_by(ChatSession.id.desc()).limit(limit).all()


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id,
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.commit()
