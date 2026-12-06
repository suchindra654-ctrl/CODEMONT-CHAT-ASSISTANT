
import json
import math

import numpy as np
from sqlalchemy.orm import Session

from app.database.models import Document, DocumentChunk
from app.ingestion.embedding_generator import (
    generate_embeddings,
    generate_single_embedding,
)
from app.ingestion.text_chunker import chunk_text


EMBEDDING_DIMENSION = 384
DEFAULT_MIN_SIMILARITY = 0.05


def store_document_chunks(
    db: Session,
    document_id: int,
    sections: list,
    chunk_size: int = 1000,
    overlap: int = 200,
):
    """
    Split document sections, generate embeddings in batches,
    and store chunks with globally unique indexes per document.

    Reprocessing a document replaces its existing chunks.
    """

    if not isinstance(document_id, int) or isinstance(document_id, bool):
        raise ValueError("Document ID must be an integer.")

    document = db.query(Document).filter(
        Document.id == document_id
    ).first()

    if document is None:
        raise ValueError(f"Document {document_id} does not exist.")

    if not isinstance(sections, list):
        raise ValueError("Sections must be provided as a list.")

    chunk_records = []

    for section_index, section in enumerate(sections):
        if not isinstance(section, dict):
            raise ValueError(
                f"Section {section_index} must be a dictionary."
            )

        text = section.get("text")

        if not isinstance(text, str):
            raise ValueError(
                f"Section {section_index} must contain text."
            )

        if not text.strip():
            continue

        chunks = chunk_text(
            text,
            chunk_size=chunk_size,
            overlap=overlap,
        )

        for chunk in chunks:
            chunk_records.append({
                "content": chunk,
                "page_number": section.get("page_number"),
            })

    if not chunk_records:
        raise ValueError("No usable text chunks were generated.")

    texts = [record["content"] for record in chunk_records]

    # Generate all document embeddings in one batch.
    embeddings = generate_embeddings(texts)

    if len(embeddings) != len(chunk_records):
        raise ValueError("Embedding count does not match chunk count.")

    new_chunks = []

    for index, (record, embedding) in enumerate(
        zip(chunk_records, embeddings)
    ):
        if len(embedding) != EMBEDDING_DIMENSION:
            raise ValueError("Unexpected embedding dimension.")

        new_chunks.append(
            DocumentChunk(
                document_id=document_id,
                chunk_index=index,
                content=record["content"],
                page_number=record["page_number"],
                embedding=json.dumps(embedding),
            )
        )

    try:
        # Remove old chunks so document reprocessing is safe.
        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete(synchronize_session=False)

        db.add_all(new_chunks)
        db.commit()

    except Exception:
        db.rollback()
        raise

    return len(new_chunks)


def search_document_chunks(
    db: Session,
    query: str,
    top_k: int = 5,
    document_id: int = None,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
):
    """
    Search completed documents using cosine similarity.

    Returns matching chunks with document and page metadata.
    """

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or not 1 <= top_k <= 20
    ):
        raise ValueError("top_k must be an integer between 1 and 20.")

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if (
        not isinstance(min_similarity, (int, float))
        or isinstance(min_similarity, bool)
        or not math.isfinite(min_similarity)
        or not -1 <= min_similarity <= 1
    ):
        raise ValueError("min_similarity must be between -1 and 1.")

    if document_id is not None:
        if (
            not isinstance(document_id, int)
            or isinstance(document_id, bool)
            or document_id <= 0
        ):
            raise ValueError("document_id must be a positive integer.")

    query_embedding = np.asarray(
        generate_single_embedding(query),
        dtype=np.float32,
    )

    if query_embedding.shape != (EMBEDDING_DIMENSION,):
        raise ValueError("Invalid query embedding dimension.")

    if not np.all(np.isfinite(query_embedding)):
        raise ValueError("Query embedding contains invalid values.")

    query_db = (
        db.query(DocumentChunk, Document)
        .join(
            Document,
            DocumentChunk.document_id == Document.id,
        )
        .filter(
            DocumentChunk.embedding.isnot(None),
            Document.status == "completed",
        )
    )

    if document_id is not None:
        query_db = query_db.filter(
            DocumentChunk.document_id == document_id
        )

    records = query_db.all()

    results = []

    for chunk, document in records:
        try:
            stored_values = json.loads(chunk.embedding)

            stored_embedding = np.asarray(
                stored_values,
                dtype=np.float32,
            )

            if stored_embedding.shape != query_embedding.shape:
                continue

            if not np.all(np.isfinite(stored_embedding)):
                continue

            similarity = float(
                np.dot(query_embedding, stored_embedding)
            )

            if not math.isfinite(similarity):
                continue

            if similarity < min_similarity:
                continue

            results.append({
           "chunk_id": chunk.id,
           "document_id": chunk.document_id,
           "filename": document.original_filename,
           "document_version": document.document_version,
           "document_date": (
             str(document.document_date)
              if document.document_date is not None
              else None
            ),
           "chunk_index": chunk.chunk_index,
           "page_number": chunk.page_number,
           "content": chunk.content,
           "similarity": round(similarity, 4),
  })

        except (ValueError, TypeError, json.JSONDecodeError):
            # Skip corrupted embedding records instead of
            # failing the entire retrieval operation.
            continue

    results.sort(
        key=lambda item: item["similarity"],
        reverse=True,
    )

    return results[:top_k]
