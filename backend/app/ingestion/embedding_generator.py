
from functools import lru_cache

from sentence_transformers import SentenceTransformer


MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384
DEFAULT_BATCH_SIZE = 32


@lru_cache(maxsize=1)
def get_embedding_model():
    """
    Load and cache the embedding model.
    """

    return SentenceTransformer(MODEL_NAME)


def generate_embeddings(texts, batch_size=DEFAULT_BATCH_SIZE):
    """
    Generate normalized semantic embeddings.

    Returns a list of 384-dimensional vectors.
    """

    if not isinstance(texts, (list, tuple)):
        raise ValueError("Input must be a list or tuple of strings.")

    if not texts:
        return []

    if not isinstance(batch_size, int) or isinstance(batch_size, bool):
        raise ValueError("Batch size must be an integer.")

    if batch_size <= 0:
        raise ValueError("Batch size must be positive.")

    for index, item in enumerate(texts):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(
                f"Text at position {index} must be a non-empty string."
            )

    model = get_embedding_model()

    embeddings = model.encode(
        list(texts),
        batch_size=batch_size,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    if embeddings.shape != (len(texts), EMBEDDING_DIMENSION):
        raise ValueError("Unexpected embedding dimensions.")

    return embeddings.tolist()


def generate_single_embedding(text):
    """
    Generate a normalized embedding for one query.
    """

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text cannot be empty.")

    embeddings = generate_embeddings([text])

    return embeddings[0]
