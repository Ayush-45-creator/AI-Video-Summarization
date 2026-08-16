import re
import unicodedata


def clean_text(text):

    if not text:
        return ""

    # -------------------------------------------------------
    # Unicode normalization
    # -------------------------------------------------------

    text = unicodedata.normalize(
        "NFC",
        text
    )

    # Remove replacement character
    text = text.replace(
        "\ufffd",
        ""
    )

    # -------------------------------------------------------
    # Remove Whisper timestamp format
    # Example:
    # [00:00.000 --> 00:04.500]
    # -------------------------------------------------------

    text = re.sub(
        r"\[\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*"
        r"\d{1,2}:\d{2}(?:\.\d+)?\]",
        "",
        text
    )

    # -------------------------------------------------------
    # Remove common Whisper artifacts
    # -------------------------------------------------------

    unwanted = [
        "[BLANK_AUDIO]",
        "[blank_audio]",
        "[MUSIC]",
        "[Music]",
        "(music)",
        "(Music)"
    ]

    for item in unwanted:
        text = text.replace(
            item,
            ""
        )

    # -------------------------------------------------------
    # Normalize line endings
    # -------------------------------------------------------

    text = text.replace(
        "\r\n",
        "\n"
    )

    text = text.replace(
        "\r",
        "\n"
    )

    # -------------------------------------------------------
    # Clean each line
    # -------------------------------------------------------

    cleaned_lines = []

    for line in text.split("\n"):

        line = line.strip()

        if not line:
            continue

        # Normalize spaces but DO NOT remove Unicode
        line = re.sub(
            r"[ \t]+",
            " ",
            line
        )

        cleaned_lines.append(
            line
        )

    text = "\n".join(
        cleaned_lines
    )

    # -------------------------------------------------------
    # Remove extreme repeated punctuation
    # -------------------------------------------------------

    text = re.sub(
        r"([.!?,।!?])\1{2,}",
        r"\1",
        text
    )

    # -------------------------------------------------------
    # Remove extreme repeated words
    #
    # Example:
    # "hello hello hello hello"
    #
    # becomes:
    # "hello hello"
    #
    # We keep TWO repetitions because legitimate speech
    # can repeat words.
    # -------------------------------------------------------

    def remove_repeated_words(match):

        word = match.group(1)

        return (
            word + " " + word
        )

    text = re.sub(
        r"\b(\S+)(?:\s+\1){2,}",
        remove_repeated_words,
        text,
        flags=re.IGNORECASE
    )

    # -------------------------------------------------------
    # Final cleanup
    # -------------------------------------------------------

    text = re.sub(
        r"\n{3,}",
        "\n\n",
        text
    )

    text = text.strip()

    return text