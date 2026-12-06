
from app.database.connection import SessionLocal
from app.database.models import Document
from app.ingestion.vector_store import (
    store_document_chunks,
    search_document_chunks
)

db = SessionLocal()

try:
    document = Document(
        original_filename="sample_policy.txt",
        stored_filename="sample_policy.txt",
        file_type="txt",
        file_size=250,
        document_version="1.0",
        status="processing"
    )

    db.add(document)
    db.commit()
    db.refresh(document)

    sections = [{
        "text": """
        VoltKart Return Policy.
        Silver customers can return eligible products within 15 days.
        Gold customers can return eligible products within 30 days.
        Platinum customers can return eligible products within 45 days.
        Smartphones have a 7-day return window for all tiers.
        """,
        "page_number": None
    }]

    count = store_document_chunks(
        db,
        document.id,
        sections
    )

    print("Stored chunks:", count)

    results = search_document_chunks(
        db,
        "How long can Gold customers return products?",
        top_k=3
    )

    print("\nSearch results:")

    for result in results:
        print("\nSimilarity:", result["similarity"])
        print("Content:", result["content"])

finally:
    db.close()
