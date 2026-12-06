
def chunk_text(text, chunk_size=1000, overlap=200):
    """
    Split text into overlapping chunks.

    Args:
        text: Input document text.
        chunk_size: Maximum characters per chunk.
        overlap: Approximate number of overlapping characters.

    Returns:
        List of text chunks.
    """

    if not isinstance(text, str):
        raise ValueError("Input text must be a string.")

    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool):
        raise ValueError("chunk_size must be an integer.")

    if not isinstance(overlap, int) or isinstance(overlap, bool):
        raise ValueError("overlap must be an integer.")

    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap must be non-negative and smaller than chunk_size."
        )

    # Normalize whitespace.
    text = " ".join(text.split())

    if not text:
        return []

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(start + chunk_size, text_length)

        # Prefer ending at a word boundary.
        if end < text_length:
            boundary = text.rfind(" ", start, end)

            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        # Start the next chunk with overlapping content.
        next_start = max(start + 1, end - overlap)

        # Avoid starting in the middle of a word.
        while next_start < text_length and text[next_start].isspace():
            next_start += 1

        start = next_start

    return chunks
