import re
from collections import Counter


# ============================================================
# STOPWORDS
# ============================================================

STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and", "or",
    "of", "to", "in", "on", "for", "with", "that", "this",
    "these", "those", "it", "its", "as", "at", "by", "from",
    "be", "been", "being", "has", "have", "had", "will",
    "would", "can", "could", "should", "may", "might",
    "i", "you", "he", "she", "we", "they", "them", "their",
    "our", "your", "my", "me", "his", "her", "which", "who",
    "what", "when", "where", "why", "how", "than", "then",
    "also", "very", "just", "into", "about", "after", "before",
    "there", "here", "have", "having", "been", "being",
    "were", "because", "while", "where", "which", "through"
}


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_text(text):
    """
    Clean basic formatting without changing the meaning.
    """

    if not text:
        return ""

    text = str(text)

    # Remove Whisper timestamps
    text = re.sub(
        r"\[\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}\.\d{3}\]",
        " ",
        text
    )

    # Remove common timestamp formats
    text = re.sub(
        r"\d{1,2}:\d{2}:\d{2}",
        " ",
        text
    )

    # Normalize whitespace
    text = re.sub(
        r"[ \t]+",
        " ",
        text
    )

    text = re.sub(
        r"\n+",
        "\n",
        text
    )

    return text.strip()


# ============================================================
# SENTENCE SPLITTING
# ============================================================

def split_sentences(text):
    """
    Split text into readable sentences.

    Supports:
    English punctuation
    Hindi/Devanagari danda
    Basic Urdu punctuation
    """

    text = normalize_text(text)

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?।؟])\s+",
        text
    )

    result = []

    for sentence in sentences:

        sentence = sentence.strip()

        if not sentence:
            continue

        # Ignore extremely tiny fragments
        if len(sentence) < 15:
            continue

        result.append(sentence)

    return result


# ============================================================
# WORD EXTRACTION
# ============================================================

def extract_words(text):
    """
    Extract words while supporting English and Unicode text.
    """

    return re.findall(
        r"[^\W\d_][\w'-]{2,}",
        text.lower(),
        flags=re.UNICODE
    )


# ============================================================
# KEYWORDS
# ============================================================

def extract_keywords(text, limit=10):

    text = normalize_text(text)

    if not text:
        return []

    words = extract_words(text)

    filtered = []

    for word in words:

        if word in STOPWORDS:
            continue

        if len(word) < 3:
            continue

        filtered.append(word)

    counts = Counter(filtered)

    return [
        word
        for word, _ in counts.most_common(limit)
    ]


# ============================================================
# SENTENCE SCORING
# ============================================================

def score_sentences(sentences, keywords):

    keyword_set = set(
        word.lower()
        for word in keywords
    )

    scored = []

    for index, sentence in enumerate(sentences):

        words = extract_words(sentence)

        score = 0

        for word in words:

            if word in keyword_set:
                score += 1

        # Prefer moderately detailed sentences
        word_count = len(words)

        if 8 <= word_count <= 40:
            score += 1

        # Slight preference for early explanatory content
        if index < 3:
            score += 0.5

        scored.append(
            (
                score,
                index,
                sentence
            )
        )

    return scored


# ============================================================
# REMOVE DUPLICATES
# ============================================================

def remove_duplicate_sentences(sentences):

    result = []

    seen = set()

    for sentence in sentences:

        normalized = re.sub(
            r"\s+",
            " ",
            sentence.lower()
        ).strip()

        if normalized in seen:
            continue

        seen.add(normalized)

        result.append(sentence)

    return result


# ============================================================
# SUMMARY
# ============================================================

def generate_summary(
    text,
    max_sentences=6
):

    text = normalize_text(text)

    if not text:
        return "No transcript available for summary."

    sentences = split_sentences(text)

    if not sentences:
        return text[:1000]

    sentences = remove_duplicate_sentences(
        sentences
    )

    keywords = extract_keywords(
        text,
        limit=20
    )

    scored = score_sentences(
        sentences,
        keywords
    )

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    selected = scored[
        :max_sentences
    ]

    # Restore original order
    selected.sort(
        key=lambda item: item[1]
    )

    summary = " ".join(
        sentence
        for _, _, sentence in selected
    )

    return summary.strip()


# ============================================================
# KEY POINTS
# ============================================================

def generate_key_points(
    text,
    limit=8
):

    text = normalize_text(text)

    if not text:
        return []

    sentences = split_sentences(text)

    if not sentences:
        return []

    sentences = remove_duplicate_sentences(
        sentences
    )

    keywords = extract_keywords(
        text,
        limit=20
    )

    scored = score_sentences(
        sentences,
        keywords
    )

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    points = []

    for _, _, sentence in scored:

        sentence = sentence.strip()

        if not sentence:
            continue

        if sentence in points:
            continue

        points.append(sentence)

        if len(points) >= limit:
            break

    return points


# ============================================================
# IMPORTANT TOPICS
# ============================================================

# ============================================================
# IMPORTANT TOPICS
# ============================================================

def generate_topics(text, limit=8):

    text = normalize_text(text)

    if not text:
        return []

    keywords = extract_keywords(
        text,
        limit=20
    )

    # Words that should never become topics
    invalid_topics = {
        "not",
        "need",
        "given",
        "built",
        "wait",
        "make",
        "feel",
        "move",
        "get",
        "help",
        "know",
        "want",
        "come",
        "like",
        "good",
        "thing",
        "time",
        "people",
        "something"
    }

    topics = []

    for keyword in keywords:

        keyword = keyword.strip().lower()

        if keyword in invalid_topics:
            continue

        if len(keyword) < 4:
            continue

        topic = keyword.title()

        if topic not in topics:
            topics.append(topic)

        if len(topics) >= limit:
            break

    return topics

# ============================================================
# IMPORTANT TERMS
# ============================================================

def generate_important_terms(
    text,
    limit=12
):

    return extract_keywords(
        text,
        limit=limit
    )


# ============================================================
# STUDY NOTES
# ============================================================

def generate_study_notes(text):

    text = normalize_text(text)

    if not text:

        return {
            "overview": "No content available.",
            "key_points": [],
            "important_terms": []
        }

    overview = generate_summary(
        text,
        max_sentences=4
    )

    key_points = generate_key_points(
        text,
        limit=8
    )

    important_terms = generate_important_terms(
        text,
        limit=12
    )

    return {
        "overview": overview,
        "key_points": key_points,
        "important_terms": important_terms
    }


# ============================================================
# QUIZ
# ============================================================

def generate_quiz(
    text,
    number_of_questions=5
):

    text = normalize_text(text)

    if not text:
        return []

    sentences = split_sentences(text)

    if not sentences:
        return []

    keywords = extract_keywords(
        text,
        limit=30
    )

    if len(keywords) < 4:
        return []

    questions = []

    used_answers = set()

    for index, sentence in enumerate(sentences):

        if len(questions) >= number_of_questions:
            break

        words = extract_words(sentence)

        candidates = []

        for word in words:

            if word in STOPWORDS:
                continue

            if len(word) < 4:
                continue

            if word in keywords:
                candidates.append(word)

        if not candidates:
            continue

        answer = None

        for candidate in candidates:

            if candidate not in used_answers:

                answer = candidate
                break

        if not answer:
            continue

        used_answers.add(answer)

        # Replace answer in original sentence
        question_text = re.sub(
            re.escape(answer),
            "_____",
            sentence,
            count=1,
            flags=re.IGNORECASE
        )

        wrong_answers = []

        for keyword in keywords:

            if keyword.lower() == answer.lower():
                continue

            if keyword.lower() in [
                x.lower()
                for x in wrong_answers
            ]:
                continue

            wrong_answers.append(
                keyword
            )

            if len(wrong_answers) == 3:
                break

        if len(wrong_answers) < 3:
            continue

        options = [
            answer,
            wrong_answers[0],
            wrong_answers[1],
            wrong_answers[2]
        ]

        # Rotate options
        rotation = index % 4

        options = (
            options[rotation:]
            + options[:rotation]
        )

        questions.append({

            "question": question_text,

            "options": options,

            "answer": answer

        })

    return questions


# ============================================================
# CONTENT STATISTICS
# ============================================================

def generate_statistics(text):

    text = normalize_text(text)

    words = extract_words(text)

    sentences = split_sentences(text)

    unique_words = set(words)

    return {
        "word_count": len(words),
        "sentence_count": len(sentences),
        "unique_word_count": len(unique_words),
        "reading_time_minutes": max(
            1,
            round(
                len(words) / 200
            )
        )
    }


# ============================================================
# COMPLETE PHASE 2 PROCESSING
# ============================================================

def process_with_ai(text):

    text = normalize_text(text)

    if not text:

        return {

            "summary":
                "No transcript available.",

            "key_points": [],

            "topics": [],

            "study_notes": {

                "overview":
                    "No transcript available.",

                "key_points": [],

                "important_terms": []

            },

            "quiz": [],

            "statistics": {

                "word_count": 0,

                "sentence_count": 0,

                "unique_word_count": 0,

                "reading_time_minutes": 0

            }

        }

    print()
    print("=" * 40)
    print("PHASE 2 AI PROCESSING")
    print("=" * 40)

    print("Generating summary...")

    summary = generate_summary(
        text
    )

    print("Generating key points...")

    key_points = generate_key_points(
        text
    )

    print("Extracting topics...")

    topics = generate_topics(
        text
    )

    print("Generating study notes...")

    study_notes = generate_study_notes(
        text
    )

    print("Generating quiz...")

    quiz = generate_quiz(
        text
    )

    print("Generating statistics...")

    statistics = generate_statistics(
        text
    )

    print("Phase 2 processing completed.")

    return {

        "summary": summary,

        "key_points": key_points,

        "topics": topics,

        "study_notes": study_notes,

        "quiz": quiz,

        "statistics": statistics

    }