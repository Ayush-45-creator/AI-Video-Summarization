import re
from collections import Counter


# ============================================================
# TEXT UTILITIES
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
    "also", "very", "just", "into", "about", "after", "before"
}


# ============================================================
# NORMALIZE TEXT
# ============================================================

def normalize_text(text):
    """
    Normalize transcript before Phase 2 processing.
    """

    if not text:
        return ""

    text = str(text)

    # Remove excessive spaces
    text = re.sub(r"[ \t]+", " ", text)

    # Remove excessive blank lines
    text = re.sub(r"\n+", "\n", text)

    return text.strip()


# ============================================================
# SPLIT SENTENCES
# ============================================================

def split_sentences(text):
    """
    Split transcript into readable sentences.
    """

    text = normalize_text(text)

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?।])\s+",
        text
    )

    result = []

    for sentence in sentences:

        sentence = sentence.strip()

        if len(sentence) >= 20:
            result.append(sentence)

    return result


# ============================================================
# KEYWORD EXTRACTION
# ============================================================

def extract_keywords(text, limit=10):
    """
    Extract important words from transcript.
    """

    text = normalize_text(text)

    words = re.findall(
        r"\b[A-Za-z][A-Za-z0-9'-]{2,}\b",
        text.lower()
    )

    filtered = [
        word
        for word in words
        if word not in STOPWORDS
    ]

    counts = Counter(filtered)

    return [
        word
        for word, count in counts.most_common(limit)
    ]


# ============================================================
# SENTENCE SCORING
# ============================================================

def score_sentences(sentences, keywords):
    """
    Score sentences based on keyword frequency.
    """

    scored = []

    keyword_set = set(keywords)

    for index, sentence in enumerate(sentences):

        words = re.findall(
            r"\b[A-Za-z][A-Za-z0-9'-]{2,}\b",
            sentence.lower()
        )

        score = sum(
            1
            for word in words
            if word in keyword_set
        )

        # Slight preference for earlier explanatory sentences
        if index < 3:
            score += 0.5

        scored.append(
            (score, index, sentence)
        )

    return scored


# ============================================================
# SUMMARY
# ============================================================

def generate_summary(text, max_sentences=6):
    """
    Generate extractive summary.
    """

    text = normalize_text(text)

    if not text:
        return "No transcript available for summary."

    sentences = split_sentences(text)

    if not sentences:
        return text[:1000]

    keywords = extract_keywords(
        text,
        limit=15
    )

    scored = score_sentences(
        sentences,
        keywords
    )

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    selected = scored[:max_sentences]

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

def generate_key_points(text, limit=8):
    """
    Generate important points from transcript.
    """

    text = normalize_text(text)

    if not text:
        return []

    sentences = split_sentences(text)

    if not sentences:
        return []

    keywords = extract_keywords(
        text,
        limit=15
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

    for _, _, sentence in scored[:limit]:

        sentence = sentence.strip()

        if sentence and sentence not in points:
            points.append(sentence)

    return points


# ============================================================
# STUDY NOTES
# ============================================================

def generate_study_notes(text):
    """
    Convert transcript into structured study notes.
    """

    text = normalize_text(text)

    if not text:
        return {
            "overview": "No content available.",
            "key_points": [],
            "important_terms": []
        }

    summary = generate_summary(
        text,
        max_sentences=5
    )

    key_points = generate_key_points(
        text,
        limit=8
    )

    keywords = extract_keywords(
        text,
        limit=12
    )

    return {
        "overview": summary,
        "key_points": key_points,
        "important_terms": keywords
    }


# ============================================================
# IMPORTANT TOPICS
# ============================================================

def generate_topics(text, limit=8):
    """
    Extract important topics from transcript.
    """

    keywords = extract_keywords(
        text,
        limit=limit
    )

    return keywords


# ============================================================
# QUIZ GENERATION
# ============================================================

def generate_quiz(text, number_of_questions=5):
    """
    Generate simple MCQ questions from transcript.

    This is a deterministic Phase 2 implementation.
    Later we can replace this with Gemini/LLM-based
    question generation.
    """

    text = normalize_text(text)

    if not text:
        return []

    sentences = split_sentences(text)

    keywords = extract_keywords(
        text,
        limit=20
    )

    if len(keywords) < 4:
        return []

    questions = []

    for index, sentence in enumerate(sentences):

        if len(questions) >= number_of_questions:
            break

        sentence_words = re.findall(
            r"\b[A-Za-z][A-Za-z0-9'-]{3,}\b",
            sentence
        )

        candidates = [
            word
            for word in sentence_words
            if word.lower() not in STOPWORDS
        ]

        if not candidates:
            continue

        answer = None

        for word in candidates:

            if word.lower() in keywords:
                answer = word
                break

        if not answer:
            continue

        question_text = re.sub(
            re.escape(answer),
            "_____",
            sentence,
            count=1,
            flags=re.IGNORECASE
        )

        wrong_answers = [
            word
            for word in keywords
            if word.lower() != answer.lower()
        ]

        wrong_answers = wrong_answers[:3]

        if len(wrong_answers) < 3:
            continue

        options = [
            answer,
            wrong_answers[0],
            wrong_answers[1],
            wrong_answers[2]
        ]

        # Deterministic rotation so questions aren't identical
        rotation = index % len(options)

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
# COMPLETE PHASE 2 PROCESSING
# ============================================================

def process_with_ai(text):
    """
    Main Phase 2 function.

    Returns all AI-generated study material.
    """

    text = normalize_text(text)

    if not text:

        return {
            "summary": "No transcript available.",
            "key_points": [],
            "topics": [],
            "study_notes": {
                "overview": "No transcript available.",
                "key_points": [],
                "important_terms": []
            },
            "quiz": []
        }

    return {
        "summary": generate_summary(text),

        "key_points": generate_key_points(
            text
        ),

        "topics": generate_topics(
            text
        ),

        "study_notes": generate_study_notes(
            text
        ),

        "quiz": generate_quiz(
            text
        )
    }