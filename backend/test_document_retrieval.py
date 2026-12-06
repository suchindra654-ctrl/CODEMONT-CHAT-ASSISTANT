
from app.database.connection import SessionLocal
from app.ingestion.vector_store import search_document_chunks

db = SessionLocal()

try:
    results = search_document_chunks(
        db,
        "What is the latest return window for Gold customers?",
        top_k=5
    )

    for result in results:
        print("\nFilename:", result["filename"])
        print("Similarity:", result["similarity"])
        print("Page:", result["page_number"])
        print("Content:", result["content"])

finally:
    db.close()
