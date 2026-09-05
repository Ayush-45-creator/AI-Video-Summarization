"""
Phase 2 - AI Text Summarizer

Uses a free Hugging Face model locally.
No API key required.

CPU-friendly implementation.
"""

import re
from typing import List

from transformers import AutoTokenizer, AutoModelForSeq2SeqLM


# ---------------------------------------------------------
# MODEL CONFIGURATION
# ---------------------------------------------------------

MODEL_NAME = "sshleifer/distilbart-cnn-12-6"

_tokenizer = None
_model = None


# ---------------------------------------------------------
# MODEL LOADING
# ---------------------------------------------------------

def load_model():
    """
    Load the summarization model only once.
    """

    global _tokenizer, _model

    if _tokenizer is not None and _model is not None:
        return

    print("\n========================================")
    print("Loading Phase 2 summarization model...")
    print("========================================")

    try:
        _tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

        _model = AutoModelForSeq2SeqLM.from_pretrained(
            MODEL_NAME
        )

        _model.eval()

        print("Summarization model loaded successfully.")

    except Exception as e:
        print(f"Failed to load summarization model: {e}")
        raise


# ---------------------------------------------------------
# TEXT CLEANING
# ---------------------------------------------------------

def normalize_text(text: str) -> str:
    """
    Basic normalization before summarization.
    """

    if not text:
        return ""

    text = str(text)

    # Remove excessive whitespace
    text = re.sub(r"\s+", " ", text)

    # Remove repeated punctuation
    text = re.sub(r"\.{3,}", "...", text)

    return text.strip()


# ---------------------------------------------------------
# CHUNKING
# ---------------------------------------------------------

def split_into_chunks(
    text: str,
    max_words: int = 350
) -> List[str]:
    """
    Split long transcript into smaller chunks.

    DistilBART has a limited input length, so very long
    transcripts cannot be sent to the model at once.
    """

    text = normalize_text(text)

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?])\s+",
        text
    )

    chunks = []
    current_chunk = []
    current_words = 0

    for sentence in sentences:

        words = sentence.split()
        word_count = len(words)

        if (
            current_words + word_count > max_words
            and current_chunk
        ):
            chunks.append(
                " ".join(current_chunk)
            )

            current_chunk = []
            current_words = 0

        current_chunk.append(sentence)
        current_words += word_count

    if current_chunk:
        chunks.append(
            " ".join(current_chunk)
        )

    return chunks


# ---------------------------------------------------------
# SINGLE CHUNK SUMMARY
# ---------------------------------------------------------

def summarize_chunk(
    text: str,
    min_length: int = 30,
    max_length: int = 120
) -> str:

    load_model()

    text = normalize_text(text)

    if not text:
        return ""

    # Very short text doesn't need summarization
    if len(text.split()) < 40:
        return text

    inputs = _tokenizer(
        text,
        return_tensors="pt",
        truncation=True,
        max_length=1024
    )

    input_length = inputs["input_ids"].shape[1]

    # Make sure max_length is not too aggressive for short inputs
    calculated_max = min(
        max_length,
        max(40, input_length // 2)
    )

    calculated_min = min(
        min_length,
        max(10, calculated_max // 2)
    )

    try:

        output = _model.generate(
            **inputs,
            max_length=calculated_max,
            min_length=calculated_min,
            num_beams=4,
            length_penalty=1.0,
            no_repeat_ngram_size=3,
            early_stopping=True
        )

        summary = _tokenizer.decode(
            output[0],
            skip_special_tokens=True
        )

        return summary.strip()

    except Exception as e:

        print(
            f"Warning: summarization failed for chunk: {e}"
        )

        # Safe fallback
        sentences = re.split(
            r"(?<=[.!?])\s+",
            text
        )

        return " ".join(
            sentences[:5]
        ).strip()


# ---------------------------------------------------------
# COMPLETE SUMMARY
# ---------------------------------------------------------

def generate_summary(text: str) -> str:
    """
    Generate a summary from the complete transcript.

    Long transcripts are divided into chunks and each
    chunk is summarized independently.
    """

    print("\n========================================")
    print("PHASE 2: GENERATING SUMMARY")
    print("========================================")

    text = normalize_text(text)

    if not text:
        return "No text available for summarization."

    chunks = split_into_chunks(text)

    print(
        f"Text divided into {len(chunks)} chunks."
    )

    if not chunks:
        return "No text available for summarization."

    summaries = []

    for index, chunk in enumerate(chunks, start=1):

        print(
            f"Summarizing chunk {index}/{len(chunks)}..."
        )

        try:

            summary = summarize_chunk(chunk)

            if summary:
                summaries.append(summary)

        except Exception as e:

            print(
                f"Chunk {index} failed: {e}"
            )

    if not summaries:
        return (
            "Unable to generate summary. "
            "Please try again with more text."
        )

    final_summary = " ".join(summaries)

    print("\nSummary generated successfully.")

    return final_summary.strip()


# ---------------------------------------------------------
# ALIAS
# ---------------------------------------------------------

def summarize_text(text: str) -> str:
    """
    Alternative function name for compatibility.
    """

    return generate_summary(text)


# ---------------------------------------------------------
# TEST
# ---------------------------------------------------------

if __name__ == "__main__":

    sample_text = """
    Artificial intelligence is changing the way people learn
    and work. Machine learning allows computers to learn
    patterns from data. Natural language processing allows
    computers to understand human language. These technologies
    are increasingly being used in education, healthcare,
    finance and many other industries.
    """

    result = generate_summary(sample_text)

    print("\n========================================")
    print("SUMMARY")
    print("========================================")
    print(result)