
from app.ingestion.text_chunker import chunk_text

sample_text = """
VoltKart Return Policy.

Silver customers can return eligible products
within 15 days.

Gold customers can return eligible products
within 30 days.

Platinum customers can return eligible products
within 45 days.

Smartphones have a special return window
of 7 days for all customer tiers.
"""

chunks = chunk_text(
    sample_text,
    chunk_size=100,
    overlap=20
)

print("Total chunks:", len(chunks))

for index, chunk in enumerate(chunks, start=1):
    print(f"\nChunk {index}:")
    print(chunk)
