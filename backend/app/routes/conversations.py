
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database.connection import get_db
from datetime import datetime, timezone
from io import BytesIO

from app.database.models import Conversation, ChatMessage
from app.export.conversation_pdf import create_conversation_pdf

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/conversations",
    tags=["Conversations"]
)


class ConversationCreate(BaseModel):
    title: str = Field(default="New Chat", min_length=1, max_length=255)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class MessageCreate(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1)
    metadata_json: str | None = None


@router.post("/")
def create_conversation(
    request: ConversationCreate,
    db: Session = Depends(get_db)
):
    conversation = Conversation(title=request.title.strip())

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return {
        "message": "Conversation created successfully",
        "conversation": {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at
        }
    }


@router.get("/")
def list_conversations(db: Session = Depends(get_db)):
    conversations = (
        db.query(Conversation)
        .order_by(desc(Conversation.updated_at))
        .all()
    )

    return {
        "total": len(conversations),
        "conversations": [
            {
                "id": item.id,
                "title": item.title,
                "created_at": item.created_at,
                "updated_at": item.updated_at
            }
            for item in conversations
        ]
    }


@router.patch("/{conversation_id}")
def rename_conversation(
    conversation_id: int,
    request: ConversationUpdate,
    db: Session = Depends(get_db)
):
    title = request.title.strip()
    if not title:
        raise HTTPException(
            status_code=422,
            detail="Conversation name cannot be blank."
        )

    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    conversation.title = title
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conversation)

    return {
        "message": "Conversation renamed successfully",
        "conversation": {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at
        }
    }


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )

    return {
        "conversation": {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at
        },
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "metadata_json": message.metadata_json,
                "created_at": message.created_at
            }
            for message in messages
        ]
    }


@router.post("/{conversation_id}/messages")
def add_message(
    conversation_id: int,
    request: MessageCreate,
    db: Session = Depends(get_db)
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    now = datetime.now(timezone.utc)

    message = ChatMessage(
        conversation_id=conversation_id,
        role=request.role,
        content=request.content,
        metadata_json=request.metadata_json,
        created_at=now
    )

    db.add(message)
    conversation.updated_at = now

    db.commit()
    db.refresh(message)
    db.refresh(conversation)


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    db.query(ChatMessage).filter(
        ChatMessage.conversation_id == conversation_id
    ).delete(synchronize_session=False)

    db.delete(conversation)
    db.commit()

    return {
        "message": "Conversation and its messages deleted successfully"
    }


@router.get("/{conversation_id}/export")
def export_conversation_pdf(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )

    pdf = create_conversation_pdf(conversation, messages)
    filename = f"conversation_{conversation_id}.pdf"
    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
