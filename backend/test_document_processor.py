
from app.ingestion.document_processor import (
    extract_document_text
)

sample_text = """
VoltKart Return Policy

Gold customers can return eligible products
within 30 days of purchase.
"""

result = extract_document_text(
    sample_text.encode("utf-8"),
    "sample_policy.txt"
)

print("Extracted sections:", len(result))
print("Extracted text:")
print(result[0]["text"])
print("Page number:", result[0]["page_number"])
