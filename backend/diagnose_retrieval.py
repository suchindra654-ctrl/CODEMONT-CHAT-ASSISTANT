
from app.database.connection import SessionLocal
from app.database.models import Document, DocumentChunk
from app.ingestion.vector_store import search_document_chunks

db = SessionLocal()

try:
    document = db.query(Document).filter_by(id=1).first()

    print("Document status:", document.status if document else "NOT FOUND")

    chunks = db.query(DocumentChunk).filter_by(document_id=1).all()
    print("Stored chunks:", len(chunks))

    for chunk in chunks:
        print("\nChunk ID:", chunk.id)
        print("Content:", chunk.content[:500])

    question = "What information is available in the sample policy document?"

    print("\n--- Retrieval with minimum similarity 0.0 ---")

    results = search_document_chunks(
        db,
        question,
        top_k=10,
        min_similarity=0.0,
        document_id=1
    )

    print("Retrieved chunks:", len(results))

    for result in results:
        print("\nResult:")
        print(result)

finally:
    db.close()
