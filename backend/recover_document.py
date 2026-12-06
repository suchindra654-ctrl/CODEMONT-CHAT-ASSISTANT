
import json
import numpy as np

from app.database.connection import SessionLocal
from app.database.models import Document, DocumentChunk

DOCUMENT_ID = 1
EXPECTED_DIMENSION = 384

db = SessionLocal()

try:
    document = (
        db.query(Document)
        .filter(Document.id == DOCUMENT_ID)
        .first()
    )

    if document is None:
        raise ValueError("Document not found.")

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == DOCUMENT_ID)
        .all()
    )

    if not chunks:
        raise ValueError("No stored chunks found.")

    for chunk in chunks:
        if not chunk.content or not chunk.content.strip():
            raise ValueError(f"Chunk {chunk.id} has empty content.")

        if not chunk.embedding:
            raise ValueError(f"Chunk {chunk.id} has no embedding.")

        embedding = np.asarray(
            json.loads(chunk.embedding),
            dtype=np.float32
        )

        if embedding.shape != (EXPECTED_DIMENSION,):
            raise ValueError(f"Chunk {chunk.id} has invalid dimensions.")

        if not np.isfinite(embedding).all():
            raise ValueError(f"Chunk {chunk.id} has invalid values.")

        if np.linalg.norm(embedding) == 0:
            raise ValueError(f"Chunk {chunk.id} has a zero embedding.")

    document.status = "completed"
    db.commit()

    print("Document recovery successful!")
    print("Document ID:", document.id)
    print("Filename:", document.original_filename)
    print("Status:", document.status)
    print("Validated chunks:", len(chunks))

except Exception as error:
    db.rollback()
    print("Recovery failed:", error)

finally:
    db.close()
