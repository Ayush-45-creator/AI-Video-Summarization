from flask import (
    Flask,
    render_template,
    request,
    send_file
)

import os
import uuid

from audio_extractor import extract_audio
from transcriber import transcribe_audio

# IMPORTANT:
# If your project uses text_preprocessing.py,
# change this import accordingly.
try:
    from text_cleaner import clean_text
except ImportError:
    from text_preprocessing import clean_text

from youtube_downloader import download_youtube_video

from services.ai_service import process_with_ai

from docx import Document

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)

from reportlab.lib.styles import getSampleStyleSheet
from xml.sax.saxutils import escape


# ============================================================
# FLASK APP
# ============================================================

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = (
    1024 * 1024 * 1024
)


# ============================================================
# DIRECTORIES
# ============================================================

UPLOAD_FOLDER = "uploads"
AUDIO_FOLDER = "audio"
TRANSCRIPT_FOLDER = "transcripts"

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)

os.makedirs(
    AUDIO_FOLDER,
    exist_ok=True
)

os.makedirs(
    TRANSCRIPT_FOLDER,
    exist_ok=True
)


# ============================================================
# LATEST RESULT
# ============================================================

latest_transcript = ""
latest_cleaned_text = ""

latest_ai_result = {}


# ============================================================
# HOME
# ============================================================

@app.route("/")
def home():

    return render_template(
        "index.html"
    )


# ============================================================
# PHASE 2 PROCESSING
# ============================================================

def process_transcript(
    transcript,
    source="Local Video"
):

    global latest_transcript
    global latest_cleaned_text
    global latest_ai_result

    print()
    print("=" * 40)
    print("TEXT CLEANING")
    print("=" * 40)

    # --------------------------------------------------------
    # Clean transcript
    # --------------------------------------------------------

    cleaned = clean_text(
        transcript
    )

    if not cleaned:
        cleaned = transcript

    print("Cleaning completed.")

    # --------------------------------------------------------
    # Phase 2 AI
    # --------------------------------------------------------

    print()
    print("=" * 40)
    print("PHASE 2 AI PROCESSING")
    print("=" * 40)

    ai_result = process_with_ai(
        cleaned
    )

    print("Summary generated.")
    print("Key points generated.")
    print("Topics generated.")
    print("Study notes generated.")
    print("Quiz generated.")

    # --------------------------------------------------------
    # Store result
    # --------------------------------------------------------

    latest_transcript = transcript
    latest_cleaned_text = cleaned
    latest_ai_result = ai_result

    # --------------------------------------------------------
    # Generate Word
    # --------------------------------------------------------

    create_word_file(
        transcript,
        cleaned,
        ai_result
    )

    # --------------------------------------------------------
    # Generate PDF
    # --------------------------------------------------------

    create_pdf_file(
        transcript,
        cleaned,
        ai_result
    )

    # --------------------------------------------------------
    # Result page
    # --------------------------------------------------------

    return render_template(
        "result.html",

        source=source,

        transcript=transcript,

        cleaned_text=cleaned,

        summary=ai_result.get(
            "summary",
            ""
        ),

        key_points=ai_result.get(
            "key_points",
            []
        ),

        topics=ai_result.get(
            "topics",
            []
        ),

        study_notes=ai_result.get(
            "study_notes",
            {}
        ),

        quiz=ai_result.get(
            "quiz",
            []
        )
    )


# ============================================================
# LOCAL VIDEO PROCESSING
# ============================================================

@app.route(
    "/process",
    methods=["POST"]
)
def process_video():

    try:

        if "video" not in request.files:

            return "No video file uploaded."

        file = request.files["video"]

        if file.filename == "":

            return "Please select a video."

        # ----------------------------------------------------
        # Unique filename
        # ----------------------------------------------------

        original_name = file.filename

        extension = os.path.splitext(
            original_name
        )[1].lower()

        unique_name = (
            str(uuid.uuid4())
            + extension
        )

        video_path = os.path.join(
            UPLOAD_FOLDER,
            unique_name
        )

        file.save(
            video_path
        )

        print()
        print("=" * 40)
        print("LOCAL VIDEO PROCESSING")
        print("=" * 40)

        print(
            "Video:",
            video_path
        )

        # ----------------------------------------------------
        # Extract audio
        # ----------------------------------------------------

        audio_path = extract_audio(
            video_path
        )

        # ----------------------------------------------------
        # Whisper
        # ----------------------------------------------------

        transcript = transcribe_audio(
            audio_path
        )

        # ----------------------------------------------------
        # Phase 2
        # ----------------------------------------------------

        return process_transcript(
            transcript,
            source="Local Video"
        )

    except Exception as e:

        print()
        print("=" * 40)
        print("LOCAL VIDEO ERROR")
        print("=" * 40)

        print(
            "ERROR:",
            str(e)
        )

        return render_template(
            "result.html",

            source="Local Video",

            transcript=(
                "Transcription Error: "
                + str(e)
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[]
        )


# ============================================================
# YOUTUBE PROCESSING
# ============================================================

@app.route(
    "/youtube",
    methods=["POST"]
)
def process_youtube():

    url = request.form.get(
        "link",
        ""
    ).strip()

    if not url:

        return "Please enter a YouTube URL."

    try:

        print()
        print("=" * 40)
        print("YOUTUBE PROCESSING")
        print("=" * 40)

        print(
            "URL:",
            url
        )

        # ----------------------------------------------------
        # Download
        # ----------------------------------------------------

        print()
        print(
            "Downloading YouTube video..."
        )

        video_path = download_youtube_video(
            url
        )

        # ----------------------------------------------------
        # Audio
        # ----------------------------------------------------

        audio_path = extract_audio(
            video_path
        )

        # ----------------------------------------------------
        # Whisper
        # ----------------------------------------------------

        transcript = transcribe_audio(
            audio_path
        )

        # ----------------------------------------------------
        # Phase 2
        # ----------------------------------------------------

        return process_transcript(
            transcript,
            source="YouTube"
        )

    except Exception as e:

        print()
        print("=" * 40)
        print("YOUTUBE ERROR")
        print("=" * 40)

        print(
            str(e)
        )

        return render_template(
            "result.html",

            source="YouTube",

            transcript=(
                "YouTube/Processing Error: "
                + str(e)
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[]
        )


# ============================================================
# WORD EXPORT
# ============================================================

def create_word_file(
    transcript,
    cleaned_text,
    ai_result
):

    path = os.path.join(
        TRANSCRIPT_FOLDER,
        "output.docx"
    )

    document = Document()

    document.add_heading(
        "AI Video Study Assistant",
        level=1
    )

    # --------------------------------------------------------
    # Transcript
    # --------------------------------------------------------

    document.add_heading(
        "Transcript",
        level=2
    )

    document.add_paragraph(
        transcript
    )

    # --------------------------------------------------------
    # Cleaned Text
    # --------------------------------------------------------

    document.add_heading(
        "Cleaned Text",
        level=2
    )

    document.add_paragraph(
        cleaned_text
    )

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------

    document.add_heading(
        "AI Summary",
        level=2
    )

    document.add_paragraph(
        ai_result.get(
            "summary",
            ""
        )
    )

    # --------------------------------------------------------
    # Key Points
    # --------------------------------------------------------

    document.add_heading(
        "Key Points",
        level=2
    )

    for point in ai_result.get(
        "key_points",
        []
    ):

        document.add_paragraph(
            point,
            style="List Bullet"
        )

    # --------------------------------------------------------
    # Topics
    # --------------------------------------------------------

    document.add_heading(
        "Important Topics",
        level=2
    )

    for topic in ai_result.get(
        "topics",
        []
    ):

        document.add_paragraph(
            topic,
            style="List Bullet"
        )

    # --------------------------------------------------------
    # Study Notes
    # --------------------------------------------------------

    study_notes = ai_result.get(
        "study_notes",
        {}
    )

    document.add_heading(
        "Study Notes",
        level=2
    )

    document.add_paragraph(
        study_notes.get(
            "overview",
            ""
        )
    )

    for point in study_notes.get(
        "key_points",
        []
    ):

        document.add_paragraph(
            point,
            style="List Bullet"
        )

    # --------------------------------------------------------
    # Quiz
    # --------------------------------------------------------

    document.add_heading(
        "Quiz",
        level=2
    )

    for index, question in enumerate(
        ai_result.get(
            "quiz",
            []
        ),
        start=1
    ):

        document.add_paragraph(
            f"{index}. "
            + question["question"]
        )

        for option_index, option in enumerate(
            question["options"]
        ):

            document.add_paragraph(
                f"{chr(65 + option_index)}. {option}"
            )

        document.add_paragraph(
            "Answer: "
            + question["answer"]
        )

    document.save(
        path
    )

    return path


# ============================================================
# PDF EXPORT
# ============================================================

def create_pdf_file(
    transcript,
    cleaned_text,
    ai_result
):

    path = os.path.join(
        TRANSCRIPT_FOLDER,
        "output.pdf"
    )

    styles = getSampleStyleSheet()

    pdf = SimpleDocTemplate(
        path
    )

    content = []

    # --------------------------------------------------------
    # Title
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>AI Video Study Assistant</b>",
            styles["Title"]
        )
    )

    content.append(
        Spacer(1, 20)
    )

    # --------------------------------------------------------
    # Transcript
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>Transcript</b>",
            styles["Heading2"]
        )
    )

    safe_transcript = escape(
        transcript
    ).replace(
        "\n",
        "<br/>"
    )

    content.append(
        Paragraph(
            safe_transcript,
            styles["BodyText"]
        )
    )

    content.append(
        Spacer(1, 20)
    )

    # --------------------------------------------------------
    # Cleaned Text
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>Cleaned Text</b>",
            styles["Heading2"]
        )
    )

    safe_cleaned = escape(
        cleaned_text
    ).replace(
        "\n",
        "<br/>"
    )

    content.append(
        Paragraph(
            safe_cleaned,
            styles["BodyText"]
        )
    )

    content.append(
        Spacer(1, 20)
    )

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>AI Summary</b>",
            styles["Heading2"]
        )
    )

    safe_summary = escape(
        ai_result.get(
            "summary",
            ""
        )
    ).replace(
        "\n",
        "<br/>"
    )

    content.append(
        Paragraph(
            safe_summary,
            styles["BodyText"]
        )
    )

    content.append(
        Spacer(1, 15)
    )

    # --------------------------------------------------------
    # Key Points
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>Key Points</b>",
            styles["Heading2"]
        )
    )

    for point in ai_result.get(
        "key_points",
        []
    ):

        content.append(
            Paragraph(
                "• "
                + escape(point),
                styles["BodyText"]
            )
        )

    content.append(
        Spacer(1, 15)
    )

    # --------------------------------------------------------
    # Topics
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>Important Topics</b>",
            styles["Heading2"]
        )
    )

    for topic in ai_result.get(
        "topics",
        []
    ):

        content.append(
            Paragraph(
                "• "
                + escape(topic),
                styles["BodyText"]
            )
        )

    content.append(
        Spacer(1, 15)
    )

    # --------------------------------------------------------
    # Quiz
    # --------------------------------------------------------

    content.append(
        Paragraph(
            "<b>Quiz</b>",
            styles["Heading2"]
        )
    )

    for index, question in enumerate(
        ai_result.get(
            "quiz",
            []
        ),
        start=1
    ):

        content.append(
            Paragraph(
                f"<b>{index}. "
                + escape(
                    question["question"]
                )
                + "</b>",
                styles["BodyText"]
            )
        )

        for option_index, option in enumerate(
            question["options"]
        ):

            content.append(
                Paragraph(
                    f"{chr(65 + option_index)}. "
                    + escape(option),
                    styles["BodyText"]
                )
            )

        content.append(
            Paragraph(
                "<b>Answer:</b> "
                + escape(
                    question["answer"]
                ),
                styles["BodyText"]
            )
        )

        content.append(
            Spacer(1, 8)
        )

    pdf.build(
        content
    )

    return path


# ============================================================
# DOWNLOAD WORD
# ============================================================

@app.route(
    "/download_word"
)
def download_word():

    path = os.path.join(
        TRANSCRIPT_FOLDER,
        "output.docx"
    )

    if not os.path.exists(path):

        return "Word file not found."

    return send_file(
        path,
        as_attachment=True,
        download_name=(
            "AI_Video_Study_Assistant.docx"
        )
    )


# ============================================================
# DOWNLOAD PDF
# ============================================================

@app.route(
    "/download_pdf"
)
def download_pdf():

    path = os.path.join(
        TRANSCRIPT_FOLDER,
        "output.pdf"
    )

    if not os.path.exists(path):

        return "PDF file not found."

    return send_file(
        path,
        as_attachment=True,
        download_name=(
            "AI_Video_Study_Assistant.pdf"
        )
    )


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )