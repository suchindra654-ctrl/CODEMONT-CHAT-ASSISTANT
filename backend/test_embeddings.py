
from app.ingestion.embedding_generator import (
    generate_embeddings,
    generate_single_embedding
)

texts = [
    "Gold customers can return eligible products within 30 days.",
    "Platinum customers receive a 45-day return window.",
    "Smartphones have a 7-day return policy."
]

embeddings = generate_embeddings(texts)

print("Number of embeddings:", len(embeddings))
print("Embedding dimensions:", len(embeddings[0]))
print("First embedding sample:", embeddings[0][:5])

query_embedding = generate_single_embedding(
    "How many days can Gold customers return a product?"
)

print("Query embedding dimensions:", len(query_embedding))
