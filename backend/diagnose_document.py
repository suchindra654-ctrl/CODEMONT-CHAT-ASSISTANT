
import json
import numpy as np

from app.database.connection import SessionLocal
from app.database.models import Document, DocumentChunk

DOCUMENT_ID = 1
EXPECTED_DIMENSION = 384

db = SessionLocal()

try:
    document = db.query(Document).filter_by(
        id=DOCUMENT_ID
    ).first()

    if document is None:
        print("Document not found.")
        raise SystemExit(1)

    chunks = db.query(DocumentChunk).filter_by(
        document_id=DOCUMENT_ID
    ).all()

    print("\n========== DOCUMENT DIAGNOSTIC ==========")
    print("Document ID:", document.id)
    print("Filename:", document.original_filename)
    print("Status:", document.status)
    print("Stored chunks:", len(chunks))

    valid_chunks = 0

    for chunk in chunks:
        print(f"\n--- Chunk {chunk.chunk_index} ---")
        print("Content exists:", bool(chunk.content and chunk.content.strip()))
        print("Embedding exists:", bool(chunk.embedding))

        if not chunk.content or not chunk.content.strip():
            print("RESULT: Invalid - empty content")
            continue

        if not chunk.embedding:
            print("RESULT: Invalid - missing embedding")
            continue

        try:
            values = json.loads(chunk.embedding)
            embedding = np.asarray(values, dtype=np.float32)

            correct_shape = embedding.shape == (
                EXPECTED_DIMENSION,
            )
            finite = np.all(np.isfinite(embedding))
            nonzero = np.linalg.norm(embedding) > 0

            print("Embedding dimensions:", embedding.shape)
            print("Expected dimensions:", EXPECTED_DIMENSION)
            print("Correct dimensions:", correct_shape)
            print("All values finite:", finite)
            print("Non-zero embedding:", nonzero)

            if correct_shape and finite and nonzero:
                valid_chunks += 1
                print("RESULT: VALID")
            else:
                print("RESULT: INVALID")

        except (ValueError, TypeError, json.JSONDecodeError):
            print("RESULT: Invalid embedding format")

    print("\n========== SUMMARY ==========")
    print("Total chunks:", len(chunks))
    print("Valid chunks:", valid_chunks)

    if chunks and valid_chunks == len(chunks):
        print("Recovery candidate: YES")
    else:
        print("Recovery candidate: NO")

    print("No database records were modified.")

finally:
    db.close()
