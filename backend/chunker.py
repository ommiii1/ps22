"""
Text Chunking Module
Splits cleaned text into semantically meaningful chunks of 150–300 words.
"""

import re
from typing import List


def split_into_sentences(text: str) -> List[str]:
    """Split text into sentences using regex-based rules."""
    # Split on sentence-ending punctuation followed by space + capital letter or end
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text)
    return [s.strip() for s in sentences if s.strip()]


def chunk_text(text: str, min_words: int = 150, max_words: int = 300) -> List[dict]:
    """
    Split text into chunks of 150–300 words.
    Tries to respect paragraph boundaries first, then sentence boundaries.
    
    Returns list of dicts with 'id', 'text', 'word_count'.
    """
    # First try splitting by paragraphs
    paragraphs = re.split(r'\n\s*\n', text)
    paragraphs = [p.strip() for p in paragraphs if p.strip()]

    # Merge very short paragraphs and split very long ones
    chunks = []
    current_chunk = []
    current_word_count = 0

    for para in paragraphs:
        para_words = len(para.split())

        if para_words == 0:
            continue

        # If adding this paragraph keeps us under max, add it
        if current_word_count + para_words <= max_words:
            current_chunk.append(para)
            current_word_count += para_words
        else:
            # If current chunk has enough words, save it
            if current_word_count >= min_words:
                chunks.append(" ".join(current_chunk))
                current_chunk = [para]
                current_word_count = para_words
            elif current_word_count + para_words <= max_words * 1.5:
                # Allow slightly larger chunk to avoid too-small chunks
                current_chunk.append(para)
                current_word_count += para_words
                chunks.append(" ".join(current_chunk))
                current_chunk = []
                current_word_count = 0
            else:
                # Current paragraph is very long — need to split by sentences
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                    current_chunk = []
                    current_word_count = 0

                # Split the large paragraph by sentences
                sentences = split_into_sentences(para)
                for sent in sentences:
                    sent_words = len(sent.split())
                    if current_word_count + sent_words <= max_words:
                        current_chunk.append(sent)
                        current_word_count += sent_words
                    else:
                        if current_word_count >= min_words:
                            chunks.append(" ".join(current_chunk))
                            current_chunk = [sent]
                            current_word_count = sent_words
                        else:
                            current_chunk.append(sent)
                            current_word_count += sent_words

    # Don't forget the last chunk
    if current_chunk:
        chunk_text_str = " ".join(current_chunk)
        if current_word_count >= min_words // 2:  # Keep if at least half min size
            chunks.append(chunk_text_str)
        elif chunks:
            # Merge with previous chunk if too small
            chunks[-1] = chunks[-1] + " " + chunk_text_str

    # If document too short, return as single chunk
    if not chunks:
        word_count = len(text.split())
        if word_count > 20:
            return [{"id": 0, "text": text.strip(), "word_count": word_count}]
        return []

    # Build output with metadata
    result = []
    for i, chunk in enumerate(chunks):
        result.append({
            "id": i,
            "text": chunk,
            "word_count": len(chunk.split())
        })

    return result
