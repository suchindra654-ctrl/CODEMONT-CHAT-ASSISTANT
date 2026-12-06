
import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database.connection import Base, engine
from app.database.models import UploadedFile

from app.ingestion.document_recovery import recover_stuck_documents

from app.routes import schema
from app.routes import health, chat, upload
from app.routes import analytics

from app.routes.customer_analytics import (
    router as customer_analytics_router
)

from app.routes.return_analytics import (
    router as return_analytics_router
)

from app.routes.customer_segment_analytics import (
    router as customer_segment_router
)

from app.routes.refund_analytics import (
    router as refund_router
)

from app.routes.llm import router as llm_router
from app.routes.schema_context import router as schema_context_router
from app.routes.dynamic_query import router as dynamic_query_router

from app.routes.relationship_discovery import (
    router as relationship_discovery_router
)

from app.routes.documents import router as documents_router
from app.routes.conversations import router as conversations_router
from app.routes.document_chat import router as document_chat_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure database tables exist.
    Base.metadata.create_all(bind=engine)

    logger.info("Starting document recovery check.")

    try:
        recover_stuck_documents()
    except Exception:
        logger.exception("Document recovery startup check failed.")

    logger.info("Document recovery check completed.")

    yield


app = FastAPI(
    title="VoltKart Multi-Source AI Assistant",
    description="Multi-source AI assistant",
    version="1.0.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(document_chat_router)

app.include_router(health.router)
app.include_router(chat.router)
app.include_router(upload.router)
app.include_router(schema.router)
app.include_router(analytics.router)

app.include_router(customer_analytics_router)
app.include_router(return_analytics_router)
app.include_router(customer_segment_router)
app.include_router(refund_router)

app.include_router(llm_router)
app.include_router(schema_context_router)
app.include_router(dynamic_query_router)
app.include_router(relationship_discovery_router)

app.include_router(documents_router)
app.include_router(conversations_router)


@app.get("/")
def home():
    return {
        "application": "VoltKart AI Assistant",
        "status": "running",
    }
