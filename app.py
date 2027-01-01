from flask import (
    Flask,
    render_template,
    request,
    send_file,
    redirect,
    url_for,
    session,
    jsonify
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

import os
import re
import uuid
import sqlite3
import threading
from datetime import datetime


# ============================================================
# PROJECT MODULES
# ============================================================

from audio_extractor import extract_audio
from transcriber import transcribe_audio


try:
    from text_cleaner import clean_text
except ImportError:
    from text_preprocessing import clean_text


# YouTube AUDIO ONLY downloader
from youtube_downloader import download_youtube_audio


# AI SERVICE
from services.ai_service import process_with_ai


# ============================================================
# DOCUMENT EXPORT
# ============================================================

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

app.secret_key = "ayush_45_secret_key"

app.config["MAX_CONTENT_LENGTH"] = (
    1024 * 1024 * 1024
)


# ============================================================
# BASE DIRECTORY
# ============================================================

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)


# ============================================================
# DATABASE
# ============================================================

DATABASE = os.path.join(
    BASE_DIR,
    "quiz_results.db"
)


# ============================================================
# PROJECT DIRECTORIES
# ============================================================

UPLOAD_FOLDER = os.path.join(
    BASE_DIR,
    "uploads"
)

AUDIO_FOLDER = os.path.join(
    BASE_DIR,
    "audio"
)

TRANSCRIPT_FOLDER = os.path.join(
    BASE_DIR,
    "transcripts"
)


# ============================================================
# CREATE DIRECTORIES
# ============================================================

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
# ALLOWED UPLOAD EXTENSIONS (Phase-4b Module 6)
# ============================================================

ALLOWED_VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm",
    ".m4v", ".wmv", ".flv", ".mpeg", ".mpg", ".3gp",
}


# ============================================================
# NOTE (PHASE 4 - MULTI-USER ISOLATION)
# ============================================================
# Global latest_* variables were REMOVED to support
# multi-user and multi-video isolation.
#
# Each video's result is now stored inside its own job:
#
#   processing_jobs[job_id]["result"] = {
#       "source":        str,
#       "transcript":    str,
#       "cleaned_text":  str,
#       "ai_result":     dict
#   }
#
# All routes that need transcript / AI data MUST use
# get_job(job_id) and read from job["result"].
# ============================================================


# ============================================================
# BACKGROUND PROCESSING JOBS
# ============================================================

processing_jobs = {}

processing_jobs_lock = threading.Lock()


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def init_database():

    connection = sqlite3.connect(
        DATABASE
    )

    cursor = connection.cursor()


    # --------------------------------------------------------
    # QUIZ RESULTS
    # --------------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS quiz_results (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            branch TEXT NOT NULL,

            roll_no TEXT NOT NULL,

            year_sem TEXT NOT NULL,

            marks INTEGER NOT NULL,

            total_questions INTEGER NOT NULL,

            submitted_at TEXT NOT NULL
        )
    """)


    # --------------------------------------------------------
    # ADMIN
    # --------------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admin (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            username TEXT UNIQUE NOT NULL,

            password TEXT NOT NULL
        )
    """)


    # --------------------------------------------------------
    # Phase-4b Module 5 — additive schema migration
    # Adds quiz_title + source_type columns.
    # Safe: ALTER TABLE ADD COLUMN preserves all existing
    # records. On subsequent startups the ALTER raises
    # OperationalError ("duplicate column") which we ignore.
    # --------------------------------------------------------

    for column_name, column_type in [
        ("quiz_title", "TEXT"),
        ("source_type", "TEXT"),
    ]:
        try:
            cursor.execute(
                f"ALTER TABLE quiz_results "
                f"ADD COLUMN {column_name} {column_type}"
            )
        except sqlite3.OperationalError:
            # Column already exists — normal on subsequent starts
            pass


    # --------------------------------------------------------
    # DEFAULT ADMIN
    # --------------------------------------------------------

    cursor.execute(
        "SELECT id FROM admin WHERE username = ?",
        ("admin",)
    )

    existing_admin = cursor.fetchone()


    if existing_admin is None:

        hashed_password = generate_password_hash(
            "admin123"
        )

        cursor.execute("""
            INSERT INTO admin (
                username,
                password
            )
            VALUES (?, ?)
        """, (
            "admin",
            hashed_password
        ))


    connection.commit()

    connection.close()


# ============================================================
# INITIALIZE DATABASE
# ============================================================

init_database()


# ============================================================
# JOB HELPER
# ============================================================

def create_processing_job():

    job_id = uuid.uuid4().hex

    with processing_jobs_lock:

        processing_jobs[job_id] = {

            "status": "processing",

            "progress": 0,

            "message": "Preparing your video...",

            "source": "",

            # Phase-4b Module 5 — quiz metadata
            "quiz_title": "",
            "video_id": "",

            "result_url": None,

            "error": None,

            "result": None
        }


    return job_id


# ============================================================
# UPDATE JOB
# ============================================================

def update_job(
    job_id,
    progress=None,
    message=None,
    status=None,
    result_url=None,
    error=None
):

    with processing_jobs_lock:

        job = processing_jobs.get(
            job_id
        )

        if not job:

            return


        if progress is not None:

            job["progress"] = progress


        if message is not None:

            job["message"] = message


        if status is not None:

            job["status"] = status


        if result_url is not None:

            job["result_url"] = result_url


        if error is not None:

            job["error"] = error


# ============================================================
# GET JOB
# ============================================================

def get_job(job_id):

    with processing_jobs_lock:

        job = processing_jobs.get(
            job_id
        )

        if not job:

            return None


        return dict(job)


# ============================================================
# STORE JOB RESULT (job-scoped, replaces global latest_*)
# ============================================================

def set_job_result(
    job_id,
    source=None,
    transcript=None,
    cleaned_text=None,
    ai_result=None
):

    with processing_jobs_lock:

        job = processing_jobs.get(job_id)

        if not job:

            return


        if job.get("result") is None:

            job["result"] = {
                "source": "",
                "transcript": "",
                "cleaned_text": "",
                "ai_result": {}
            }


        result = job["result"]


        if source is not None:
            result["source"] = source

        if transcript is not None:
            result["transcript"] = transcript

        if cleaned_text is not None:
            result["cleaned_text"] = cleaned_text

        if ai_result is not None:
            result["ai_result"] = ai_result


# ============================================================
# HOME PAGE
# ============================================================

@app.route("/")
def home():

    return render_template(
        "index.html"
    )


# ============================================================
# RENDER RESULT
# ============================================================

def render_result_page(
    job_id,
    source,
    transcript,
    cleaned,
    ai_result
):

    return render_template(

        "result.html",

        job_id=job_id,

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
        ),

        statistics=ai_result.get(
            "statistics",
            {}
        ),

        quiz_available=ai_result.get(
            "quiz_available",
            bool(
                ai_result.get(
                    "quiz",
                    []
                )
            )
        )
    )


# ============================================================
# PROCESS TRANSCRIPT
# ============================================================

def process_transcript_background(
    job_id,
    transcript,
    source
):

    try:

        # ====================================================
        # STEP 1 — VALIDATE TRANSCRIPT
        # ====================================================

        if not transcript:

            raise Exception(
                "No transcript was generated."
            )


        update_job(
            job_id,
            progress=45,
            message="Transcription completed. Cleaning transcript..."
        )


        print()
        print("=" * 60)
        print("TEXT CLEANING")
        print("=" * 60)


        # ====================================================
        # STEP 2 — SAVE TRANSCRIPT
        # ====================================================

        transcript_filename = (
            f"transcript_{uuid.uuid4().hex}.txt"
        )

        transcript_path = os.path.join(
            TRANSCRIPT_FOLDER,
            transcript_filename
        )


        with open(
            transcript_path,
            "w",
            encoding="utf-8"
        ) as transcript_file:

            transcript_file.write(
                transcript
            )


        print(
            "Transcript saved:",
            transcript_path
        )


        # ====================================================
        # STEP 3 — CLEAN TEXT
        # ====================================================

        cleaned = clean_text(
            transcript
        )


        if not cleaned:

            cleaned = transcript


        print(
            "Text cleaning completed."
        )


        update_job(
            job_id,
            progress=55,
            message="Transcript cleaned. Preparing AI study material..."
        )


        # ====================================================
        # STEP 4 — AI PROCESSING
        # ====================================================

        print()
        print("=" * 60)
        print("AI PROCESSING")
        print("=" * 60)


        update_job(
            job_id,
            progress=60,
            message="Generating summary and important points..."
        )


        ai_result = process_with_ai(
            cleaned
        )


        if not isinstance(
            ai_result,
            dict
        ):

            ai_result = {}


        print(
            "AI processing completed."
        )


        # ====================================================
        # STEP 5 — NORMALIZE AI RESULT
        # ====================================================

        ai_result.setdefault(
            "summary",
            ""
        )

        ai_result.setdefault(
            "key_points",
            []
        )

        ai_result.setdefault(
            "topics",
            []
        )

        ai_result.setdefault(
            "study_notes",
            {}
        )

        ai_result.setdefault(
            "quiz",
            []
        )

        ai_result.setdefault(
            "statistics",
            {}
        )


        # ====================================================
        # QUIZ AVAILABILITY
        # ====================================================

        quiz = ai_result.get(
            "quiz",
            []
        )


        if not isinstance(
            quiz,
            list
        ):

            quiz = []


        ai_result["quiz"] = quiz


        ai_result["quiz_available"] = (
            len(quiz) > 0
        )


        update_job(
            job_id,
            progress=90,
            message=(
                "Quiz generated. Finalizing your AI study report..."
                if quiz
                else
                "Not enough information for a quiz. Finalizing your study report..."
            )
        )


        # ====================================================
        # STORE RESULT INSIDE THIS JOB (multi-user safe)
        # ====================================================

        set_job_result(
            job_id,
            source=source,
            transcript=transcript,
            cleaned_text=cleaned,
            ai_result=ai_result
        )


        # ====================================================
        # Phase-4b Module 5 — resolve quiz_title
        # Priority: filename (local) → AI top topic →
        #           YouTube video_id → Live Lecture →
        #           "Untitled Quiz"
        # ====================================================

        with processing_jobs_lock:

            job = processing_jobs.get(job_id)

            if job:

                if not job.get("quiz_title"):

                    ai_topics = ai_result.get("topics", [])

                    if ai_topics:

                        job["quiz_title"] = str(
                            ai_topics[0]
                        ).strip()

                    elif job.get("video_id"):

                        job["quiz_title"] = (
                            "YouTube: " + job["video_id"]
                        )

                    elif job.get("source") == "Live Lecture":

                        job["quiz_title"] = "Live Lecture"

                    else:

                        job["quiz_title"] = "Untitled Quiz"

                # Freeze source_type for submit_quiz
                job["source_type"] = job.get(
                    "source", "Unknown"
                )


        # ====================================================
        # FINISH
        # ====================================================

        update_job(
            job_id,
            progress=100,
            message="Your AI study report is ready.",
            status="complete",
            result_url=None
        )


        print()
        print("=" * 60)
        print("PROCESSING COMPLETED")
        print("=" * 60)


    except Exception as e:

        print()
        print("=" * 60)
        print("BACKGROUND PROCESSING ERROR")
        print("=" * 60)

        print(
            str(e)
        )

        print("=" * 60)


        update_job(
            job_id,
            status="error",
            progress=0,
            message="Processing failed.",
            error=str(e)
        )


# ============================================================
# LOCAL VIDEO UPLOAD
# ============================================================

@app.route(
    "/upload",
    methods=["POST"]
)
def process_video():

    file = request.files.get(
        "video"
    )


    if not file:

        return render_template(
            "result.html",

            job_id=None,

            source="Local Video",

            transcript=(
                "No video file was uploaded."
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[],

            statistics={},

            quiz_available=False
        )


    if file.filename == "":

        return render_template(
            "result.html",

            job_id=None,

            source="Local Video",

            transcript=(
                "Please select a video file."
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[],

            statistics={},

            quiz_available=False
        )


    # ========================================================
    # Phase-4b Module 6 — validate file extension
    # ========================================================

    extension_check = os.path.splitext(
        file.filename
    )[1].lower()

    if extension_check not in ALLOWED_VIDEO_EXTENSIONS:

        return render_template(
            "result.html",

            job_id=None,

            source="Local Video",

            transcript=(
                "Unsupported file type: '"
                + (extension_check or "unknown")
                + "'. Please upload a video file "
                "(MP4, MOV, AVI, MKV, WEBM, M4V, "
                "WMV, FLV, MPEG, MPG, 3GP)."
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[],

            statistics={},

            quiz_available=False
        )


    try:

        # ====================================================
        # UNIQUE FILE NAME
        # ====================================================

        extension = os.path.splitext(
            file.filename
        )[1].lower()


        unique_filename = (
            f"{uuid.uuid4().hex}"
            f"{extension}"
        )


        video_path = os.path.join(
            UPLOAD_FOLDER,
            unique_filename
        )


        # ====================================================
        # SAVE VIDEO
        # ====================================================

        file.save(
            video_path
        )


        # ====================================================
        # CREATE JOB
        # ====================================================

        job_id = create_processing_job()


        with processing_jobs_lock:

            processing_jobs[job_id][
                "source"
            ] = "Local Video"

            # Phase-4b Module 5 — quiz title from filename
            processing_jobs[job_id][
                "quiz_title"
            ] = (
                file.filename.strip()
                if file.filename else ""
            )


        # ====================================================
        # START BACKGROUND THREAD
        # ====================================================

        thread = threading.Thread(

            target=process_local_video_background,

            args=(
                job_id,
                video_path
            ),

            daemon=True
        )


        thread.start()


        # ====================================================
        # REDIRECT TO PROCESSING PAGE
        # ====================================================

        return redirect(
            url_for(
                "processing_page",
                job_id=job_id
            )
        )


    except Exception as e:

        print(
            "Local upload error:",
            str(e)
        )


        return render_template(
            "result.html",

            job_id=None,

            source="Local Video",

            transcript=(
                "Processing Error: "
                + str(e)
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[],

            statistics={},

            quiz_available=False
        )


# ============================================================
# LOCAL VIDEO BACKGROUND PROCESS
# ============================================================

def process_local_video_background(
    job_id,
    video_path
):

    try:

        # ====================================================
        # STEP 1 — AUDIO
        # ====================================================

        update_job(
            job_id,
            progress=10,
            message="Extracting audio from your video..."
        )


        print()
        print("=" * 60)
        print("LOCAL VIDEO PROCESSING")
        print("=" * 60)

        print(
            "Video:",
            video_path
        )


        audio_path = extract_audio(
            video_path
        )


        print(
            "Audio:",
            audio_path
        )


        # ====================================================
        # STEP 2 — WHISPER
        # ====================================================

        update_job(
            job_id,
            progress=20,
            message="Transcribing video with Whisper AI..."
        )


        transcript = transcribe_audio(
            audio_path
        )


        print(
            "Transcription completed."
        )


        update_job(
            job_id,
            progress=40,
            message="Transcription completed."
        )


        # ====================================================
        # STEP 3 — AI
        # ====================================================

        process_transcript_background(

            job_id,

            transcript,

            "Local Video"
        )


    except Exception as e:

        print()
        print("=" * 60)
        print("LOCAL VIDEO BACKGROUND ERROR")
        print("=" * 60)

        print(
            str(e)
        )


        update_job(
            job_id,
            status="error",
            message="Local video processing failed.",
            error=str(e)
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

        return render_template(
            "result.html",

            job_id=None,

            source="YouTube",

            transcript=(
                "Please enter a YouTube URL."
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[],

            statistics={},

            quiz_available=False
        )


    # ========================================================
    # Phase-4b Module 6 — validate YouTube URL
    # ========================================================

    lower_url = url.lower()

    if (
        "youtube.com" not in lower_url
        and "youtu.be" not in lower_url
    ):

        return render_template(
            "result.html",

            job_id=None,

            source="YouTube",

            transcript=(
                "Please enter a valid YouTube URL "
                "(for example, "
                "https://www.youtube.com/watch?v=... "
                "or https://youtu.be/...)."
            ),

            cleaned_text="",

            summary="",

            key_points=[],

            topics=[],

            study_notes={},

            quiz=[],

            statistics={},

            quiz_available=False
        )


    try:

        # ====================================================
        # CREATE JOB
        # ====================================================

        job_id = create_processing_job()


        with processing_jobs_lock:

            processing_jobs[job_id][
                "source"
            ] = "YouTube"


        # ----------------------------------------------------
        # Phase-4b Module 5 — extract YouTube video ID
        # (used as fallback title if AI returns no topics)
        # ----------------------------------------------------

        video_id_match = re.search(
            r"(?:v=|youtu\.be/|youtube\.com/embed/|shorts/)"
            r"([A-Za-z0-9_-]{11})",
            url
        )

        video_id = (
            video_id_match.group(1)
            if video_id_match else ""
        )

        with processing_jobs_lock:

            processing_jobs[job_id][
                "video_id"
            ] = video_id


        # ====================================================
        # START BACKGROUND THREAD
        # ====================================================

        thread = threading.Thread(

            target=process_youtube_background,

            args=(
                job_id,
                url
            ),

            daemon=True
        )


        thread.start()


        # ====================================================
        # PROCESSING PAGE
        # ====================================================

        return redirect(
            url_for(
                "processing_page",
                job_id=job_id
            )
        )


    except Exception as e:

        print(
            "YouTube error:",
            str(e)
        )


        return render_template(
            "result.html",

            job_id=None,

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

            quiz=[],

            statistics={},

            quiz_available=False
        )


# ============================================================
# YOUTUBE BACKGROUND PROCESS
# ============================================================

def process_youtube_background(
    job_id,
    url
):

    try:

        print()
        print("=" * 60)
        print("YOUTUBE PROCESSING")
        print("=" * 60)

        print(
            "YouTube URL:",
            url
        )


        # ====================================================
        # STEP 1 — DOWNLOAD AUDIO ONLY
        # ====================================================

        update_job(
            job_id,
            progress=5,
            message="Downloading YouTube audio..."
        )


        print()
        print(
            "STEP 1: Downloading YouTube audio only..."
        )


        audio_path = download_youtube_audio(
            url
        )


        print(
            "YouTube audio downloaded:",
            audio_path
        )


        update_job(
            job_id,
            progress=20,
            message="YouTube audio downloaded. Starting transcription..."
        )


        # ====================================================
        # STEP 2 — WHISPER
        # ====================================================

        print()
        print(
            "STEP 2: Transcribing YouTube audio..."
        )


        update_job(
            job_id,
            progress=25,
            message="Transcribing YouTube video with Whisper AI..."
        )


        transcript = transcribe_audio(
            audio_path
        )


        print(
            "YouTube transcription completed."
        )


        update_job(
            job_id,
            progress=45,
            message="Transcription completed."
        )


        # ====================================================
        # STEP 3 — AI
        # ====================================================

        print()
        print(
            "STEP 3: Processing transcript with AI..."
        )


        process_transcript_background(

            job_id,

            transcript,

            "YouTube"
        )


    except Exception as e:

        print()
        print("=" * 60)
        print("YOUTUBE BACKGROUND ERROR")
        print("=" * 60)

        print(
            str(e)
        )

        print("=" * 60)


        update_job(
            job_id,
            status="error",
            message="YouTube processing failed.",
            error=str(e)
        )


# ============================================================
# LIVE LECTURE (Phase 3 — A + C)
# ============================================================

@app.route("/live")
def live_page():

    return render_template("live.html")


@app.route("/live/upload", methods=["POST"])
def live_upload():

    if "audio" not in request.files:

        return jsonify({
            "error": "No audio file received."
        }), 400


    file = request.files["audio"]

    if not file or not file.filename:

        return jsonify({
            "error": "Empty audio file."
        }), 400


    ALLOWED_AUDIO_EXTENSIONS = {
        ".webm", ".ogg", ".mp3", ".wav", ".m4a", ".mp4",
    }

    ext = os.path.splitext(file.filename)[1].lower()

    if ext not in ALLOWED_AUDIO_EXTENSIONS:

        return jsonify({
            "error": (
                "Unsupported audio format: "
                + ext
                + ". Please try recording again."
            )
        }), 400


    try:

        unique_filename = (
            f"live_{uuid.uuid4().hex}{ext}"
        )

        audio_path = os.path.join(
            AUDIO_FOLDER,
            unique_filename
        )

        file.save(audio_path)


        job_id = create_processing_job()


        with processing_jobs_lock:

            processing_jobs[job_id]["source"] = "Live Lecture"

            # quiz_title is left empty — process_transcript_background
            # will fill it from AI topics, with "Live Lecture" fallback


        thread = threading.Thread(
            target=process_live_audio_background,
            args=(job_id, audio_path),
            daemon=True
        )

        thread.start()


        return jsonify({
            "job_id": job_id,
            "processing_url": url_for(
                "processing_page",
                job_id=job_id
            ),
        })


    except Exception as e:

        print("Live upload error:", str(e))

        return jsonify({
            "error": str(e)
        }), 500


def process_live_audio_background(job_id, audio_path):

    try:

        update_job(
            job_id,
            progress=20,
            message="Transcribing live lecture with Whisper AI..."
        )

        print()
        print("=" * 60)
        print("LIVE LECTURE PROCESSING")
        print("=" * 60)
        print("Audio:", audio_path)

        transcript = transcribe_audio(audio_path)

        print("Live transcription completed.")

        update_job(
            job_id,
            progress=40,
            message="Transcription completed."
        )

        process_transcript_background(
            job_id,
            transcript,
            "Live Lecture"
        )


    except Exception as e:

        print()
        print("=" * 60)
        print("LIVE LECTURE BACKGROUND ERROR")
        print("=" * 60)
        print(str(e))

        update_job(
            job_id,
            status="error",
            message="Live lecture processing failed.",
            error=str(e)
        )


# ============================================================
# PROCESSING PAGE
# ============================================================

@app.route(
    "/processing/<job_id>"
)
def processing_page(job_id):

    job = get_job(
        job_id
    )


    if not job:

        return redirect(
            url_for("home")
        )


    return render_template(
        "processing.html",
        job_id=job_id,
        job=job
    )


# ============================================================
# PROCESSING STATUS API
# ============================================================

@app.route(
    "/processing_status/<job_id>"
)
def processing_status(job_id):

    job = get_job(
        job_id
    )


    if not job:

        return jsonify({

            "status": "error",

            "message": (
                "Processing job not found."
            ),

            "progress": 0
        }), 404


    # Build the result URL inside this normal Flask request.
    # Unlike the background thread, this function has an active
    # request context, so url_for() is safe here.
    result_url = job.get(
        "result_url"
    )

    if job.get("status") == "complete":
        result_url = url_for(
            "result_page",
            job_id=job_id
        )


    return jsonify({

        "status": job.get(
            "status",
            "processing"
        ),

        "progress": job.get(
            "progress",
            0
        ),

        "message": job.get(
            "message",
            ""
        ),

        "result_url": result_url,

        "error": job.get(
            "error"
        )
    })



# ============================================================
# RESULT PAGE
# ============================================================

@app.route(
    "/result/<job_id>"
)
def result_page(job_id):

    job = get_job(
        job_id
    )


    if not job:

        return redirect(
            url_for("home")
        )


    if job.get(
        "status"
    ) != "complete":

        return redirect(
            url_for(
                "processing_page",
                job_id=job_id
            )
        )


    # ========================================================
    # JOB-SCOPED RESULT (no more globals)
    # ========================================================

    result = job.get("result") or {}

    return render_result_page(

        job_id,

        result.get("source", ""),

        result.get("transcript", ""),

        result.get("cleaned_text", ""),

        result.get("ai_result", {}) or {}
    )


# ============================================================
# LEGACY /result ALIAS
# ============================================================
# Global latest_* state is gone, so the bare /result endpoint
# can no longer render anything on its own. It only redirects
# when a job_id query parameter is supplied.
# ============================================================

@app.route("/result")
def result():

    job_id = request.args.get("job_id", "").strip()

    if job_id:

        return redirect(
            url_for(
                "result_page",
                job_id=job_id
            )
        )

    return redirect(url_for("home"))


# ============================================================
# QUIZ PAGE (job-scoped)
# ============================================================

@app.route(
    "/quiz/<job_id>"
)
def quiz_page(job_id):

    job = get_job(
        job_id
    )


    if (not job) or job.get("status") != "complete":

        return redirect(
            url_for("home")
        )


    result = job.get("result") or {}

    ai_result = result.get("ai_result", {}) or {}


    quiz_data = ai_result.get(
        "quiz",
        []
    )


    quiz_available = ai_result.get(
        "quiz_available",
        bool(quiz_data)
    )


    # ========================================================
    # NO QUIZ
    # ========================================================

    if (
        not quiz_available
        or
        not quiz_data
    ):

        return redirect(
            url_for(
                "result_page",
                job_id=job_id
            )
        )


    return render_template(
        "quiz.html",
        quiz=quiz_data,
        job_id=job_id
    )


# ============================================================
# SUBMIT QUIZ (job-scoped)
# ============================================================

@app.route(
    "/submit_quiz/<job_id>",
    methods=["POST"]
)
def submit_quiz(job_id):

    # --------------------------------------------------------
    # LOAD JOB & QUIZ (job-scoped, no globals)
    # --------------------------------------------------------

    job = get_job(job_id)

    if (not job) or job.get("status") != "complete":
        return redirect(url_for("home"))

    result = job.get("result") or {}

    ai_result = result.get("ai_result", {}) or {}

    quiz_data = ai_result.get("quiz", [])

    if not isinstance(quiz_data, list) or not quiz_data:
        return "No quiz is available for this video.", 400

    # --------------------------------------------------------
    # STUDENT INFORMATION
    # --------------------------------------------------------

    name = request.form.get("name", "").strip()
    branch = request.form.get("branch", "").strip()
    roll_no = request.form.get("roll_no", "").strip()
    year_sem = request.form.get("year_sem", "").strip()

    if not all([name, branch, roll_no, year_sem]):
        return "Please fill in all student information fields.", 400

    # --------------------------------------------------------
    # CALCULATE QUIZ RESULT
    # --------------------------------------------------------

    marks = 0
    total_questions = len(quiz_data)
    question_results = []

    for index, question in enumerate(quiz_data):

        if not isinstance(question, dict):
            continue

        selected_answer = request.form.get(
            f"question_{index}", ""
        ).strip()

        options = question.get("options", [])

        if not isinstance(options, list):
            options = []

        # Get the correct answer
        correct_answer = question.get(
            "answer",
            question.get("correct_answer", "")
        )

        correct_answer = str(correct_answer).strip()

        # Support answers represented as A, B, C or D
        answer_letter = correct_answer.upper()

        if answer_letter in ["A", "B", "C", "D"]:
            option_index = ord(answer_letter) - ord("A")

            if option_index < len(options):
                correct_answer = str(
                    options[option_index]
                ).strip()

        # ----------------------------------------------------
        # VALIDATE SELECTED OPTION
        # ----------------------------------------------------

        valid_selected = ""

        if selected_answer:
            for option in options:
                option_text = str(option).strip()

                if selected_answer.casefold() == option_text.casefold():
                    valid_selected = option_text
                    break

        # ----------------------------------------------------
        # CHECK ANSWER
        # ----------------------------------------------------

        is_correct = (
            bool(valid_selected)
            and bool(correct_answer)
            and valid_selected.casefold() == correct_answer.casefold()
        )

        if is_correct:
            marks += 1

        # Separate unanswered, correct and incorrect answers
        if not valid_selected:
            status = "not_answered"
        elif is_correct:
            status = "correct"
        else:
            status = "incorrect"

        # ----------------------------------------------------
        # STORE QUESTION REVIEW DATA
        # ----------------------------------------------------

        question_results.append({
            "question": question.get("question", ""),

            "options": options,

            "user_answer": valid_selected,
            "selected_answer": valid_selected,

            "answer": correct_answer,
            "correct_answer": correct_answer,

            "is_correct": is_correct,
            "status": status,

            # Phase-4b Module 4 — explanation from AI
            "explanation": question.get("explanation", "")
        })

    # --------------------------------------------------------
    # Phase-4b Module 5 — read quiz metadata for the DB record
    # --------------------------------------------------------

    job_meta = get_job(job_id) or {}

    quiz_title_to_save = (
        job_meta.get("quiz_title", "") or ""
    ).strip()

    # Safety fallback — try AI top topic if title empty
    if not quiz_title_to_save:

        ai_topics = (
            (job_meta.get("result") or {})
            .get("ai_result", {})
            .get("topics", [])
        )

        if ai_topics:

            quiz_title_to_save = str(
                ai_topics[0]
            ).strip()

    if not quiz_title_to_save:

        quiz_title_to_save = "Untitled Quiz"


    source_type_to_save = (
        job_meta.get("source_type", "")
        or job_meta.get("source", "")
        or ""
    ).strip()


    # --------------------------------------------------------
    # SAVE RESULT TO SQLITE DATABASE
    # --------------------------------------------------------

    submitted_at = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    try:
        with sqlite3.connect(DATABASE) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO quiz_results (
                    name,
                    branch,
                    roll_no,
                    year_sem,
                    marks,
                    total_questions,
                    submitted_at,
                    quiz_title,
                    source_type
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                name,
                branch,
                roll_no,
                year_sem,
                marks,
                total_questions,
                submitted_at,
                quiz_title_to_save,
                source_type_to_save
            ))

    except sqlite3.Error as error:
        print("Database error:", error)
        return "Unable to save quiz result. Please try again.", 500

    # --------------------------------------------------------
    # DISPLAY RESULT
    # --------------------------------------------------------

    print("=" * 50)
    print("QUIZ RESULT SAVED")
    print("Name:", name)
    print("Branch:", branch)
    print("Roll Number:", roll_no)
    print("Year/Semester:", year_sem)
    print("Marks:", marks)
    print("Total Questions:", total_questions)
    print("Quiz Title:", quiz_title_to_save)
    print("Source Type:", source_type_to_save)
    print("=" * 50)

    return render_template(
        "quiz_result.html",

        # Job context (needed by quiz_result.html links)
        job_id=job_id,

        # Student details
        name=name,
        branch=branch,
        roll_no=roll_no,
        year_sem=year_sem,

        # Score details
        marks=marks,
        total_questions=total_questions,
        score=marks,
        total=total_questions,

        # Answer review
        questions=question_results,
        question_results=question_results
    )


# ============================================================
# DOWNLOAD WORD (job-scoped)
#
# Supports BOTH:
# GET  -> result.html button (now via /download_word/<job_id>)
# POST -> legacy form-based download (still accepted)
# ============================================================

@app.route(
    "/download_word/<job_id>",
    methods=["GET", "POST"]
)
def download_word(job_id):

    # ========================================================
    # LOAD JOB RESULT (job-scoped)
    # ========================================================

    job = get_job(job_id)

    if (not job) or job.get("status") != "complete":
        return "No transcript available."

    result = job.get("result") or {}

    transcript = result.get("transcript", "")

    cleaned_text = result.get("cleaned_text", "")

    ai_result = result.get("ai_result", {}) or {}


    if not transcript:

        return (
            "No transcript available."
        )


    try:

        filename = (
            f"AI_Video_Study_Assistant_"
            f"{uuid.uuid4().hex}.docx"
        )


        file_path = os.path.join(
            TRANSCRIPT_FOLDER,
            filename
        )


        document = Document()


        document.add_heading(
            "AI Video Study Assistant",
            level=1
        )


        document.add_heading(
            "Transcript",
            level=2
        )


        for paragraph in transcript.split(
            "\n"
        ):

            if paragraph.strip():

                document.add_paragraph(
                    paragraph.strip()
                )


        # ====================================================
        # CLEANED TEXT
        # ====================================================

        if cleaned_text:

            document.add_heading(
                "Cleaned Text",
                level=2
            )

            document.add_paragraph(
                cleaned_text
            )


        # ====================================================
        # SUMMARY
        # ====================================================

        summary = ai_result.get(
            "summary",
            ""
        )


        if summary:

            document.add_heading(
                "AI Summary",
                level=2
            )

            document.add_paragraph(
                summary
            )


        # ====================================================
        # KEY POINTS
        # ====================================================

        key_points = ai_result.get(
            "key_points",
            []
        )


        if key_points:

            document.add_heading(
                "Key Points",
                level=2
            )


            for point in key_points:

                document.add_paragraph(
                    str(point),
                    style="List Bullet"
                )


        # ====================================================
        # TOPICS
        # ====================================================

        topics = ai_result.get(
            "topics",
            []
        )


        if topics:

            document.add_heading(
                "Important Topics",
                level=2
            )


            for topic in topics:

                document.add_paragraph(
                    str(topic),
                    style="List Bullet"
                )


        # ====================================================
        # STUDY NOTES
        # ====================================================

        study_notes = ai_result.get(
            "study_notes",
            {}
        )


        if study_notes:

            document.add_heading(
                "Study Notes",
                level=2
            )


            overview = study_notes.get(
                "overview",
                ""
            )


            if overview:

                document.add_heading(
                    "Overview",
                    level=3
                )

                document.add_paragraph(
                    str(overview)
                )


            definitions = study_notes.get(
                "definitions",
                []
            )


            if definitions:

                document.add_heading(
                    "Definitions",
                    level=3
                )


                for item in definitions:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


            concepts = study_notes.get(
                "concepts",
                []
            )


            if concepts:

                document.add_heading(
                    "Main Concepts",
                    level=3
                )


                for item in concepts:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


            types = study_notes.get(
                "types",
                []
            )


            if types:

                document.add_heading(
                    "Types / Classification",
                    level=3
                )


                for item in types:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


            examples = study_notes.get(
                "examples",
                []
            )


            if examples:

                document.add_heading(
                    "Examples",
                    level=3
                )


                for item in examples:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


            important_points = study_notes.get(
                "important_points",
                []
            )


            if important_points:

                document.add_heading(
                    "Important Points",
                    level=3
                )


                for item in important_points:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


            important_terms = study_notes.get(
                "important_terms",
                []
            )


            if important_terms:

                document.add_heading(
                    "Important Terms",
                    level=3
                )


                for item in important_terms:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


            quick_revision = study_notes.get(
                "quick_revision",
                []
            )


            if quick_revision:

                document.add_heading(
                    "Quick Revision",
                    level=3
                )


                for item in quick_revision:

                    document.add_paragraph(
                        str(item),
                        style="List Bullet"
                    )


        # ====================================================
        # QUIZ
        # ====================================================

        quiz = ai_result.get(
            "quiz",
            []
        )


        if quiz:

            document.add_heading(
                "Quiz",
                level=2
            )


            for index, question in enumerate(
                quiz,
                start=1
            ):

                document.add_paragraph(
                    f"{index}. "
                    +
                    str(
                        question.get(
                            "question",
                            ""
                        )
                    )
                )


                options = question.get(
                    "options",
                    []
                )


                for option_index, option in enumerate(
                    options
                ):

                    document.add_paragraph(
                        f"{chr(65 + option_index)}. "
                        +
                        str(option)
                    )


                document.add_paragraph(
                    "Answer: "
                    +
                    str(
                        question.get(
                            "answer",
                            ""
                        )
                    )
                )


        document.save(
            file_path
        )


        # ----------------------------------------------------
        # Phase-4b Module 6 — verify file exists & non-empty
        # ----------------------------------------------------

        if (
            not os.path.exists(file_path)
            or os.path.getsize(file_path) == 0
        ):

            return (
                "The generated Word file is empty "
                "or missing. Please try again."
            ), 500


        return send_file(

            file_path,

            as_attachment=True,

            download_name=(
                "AI_Video_Study_Assistant.docx"
            )
        )


    except Exception as e:

        return (
            "Word file generation failed: "
            + str(e)
        )


# ============================================================
# DOWNLOAD PDF (job-scoped)
#
# Supports GET and POST
# ============================================================

@app.route(
    "/download_pdf/<job_id>",
    methods=["GET", "POST"]
)
def download_pdf(job_id):

    # ========================================================
    # LOAD JOB RESULT (job-scoped)
    # ========================================================

    job = get_job(job_id)

    if (not job) or job.get("status") != "complete":
        return "No transcript available."

    result = job.get("result") or {}

    transcript = result.get("transcript", "")

    cleaned_text = result.get("cleaned_text", "")

    ai_result = result.get("ai_result", {}) or {}


    if not transcript:

        return (
            "No transcript available."
        )


    try:

        filename = (
            f"AI_Video_Study_Assistant_"
            f"{uuid.uuid4().hex}.pdf"
        )


        file_path = os.path.join(
            TRANSCRIPT_FOLDER,
            filename
        )


        document = SimpleDocTemplate(
            file_path
        )


        styles = getSampleStyleSheet()


        story = []


        # ====================================================
        # TITLE
        # ====================================================

        story.append(
            Paragraph(
                "AI Video Study Assistant",
                styles["Title"]
            )
        )


        story.append(
            Spacer(
                1,
                15
            )
        )


        # ====================================================
        # TRANSCRIPT
        # ====================================================

        story.append(
            Paragraph(
                "Transcript",
                styles["Heading2"]
            )
        )


        story.append(
            Spacer(
                1,
                10
            )
        )


        for paragraph in transcript.split(
            "\n"
        ):

            if paragraph.strip():

                safe_text = escape(
                    paragraph.strip()
                )


                story.append(
                    Paragraph(
                        safe_text,
                        styles["BodyText"]
                    )
                )


                story.append(
                    Spacer(
                        1,
                        6
                    )
                )


        # ====================================================
        # CLEANED TEXT
        # ====================================================

        if cleaned_text:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "Cleaned Text",
                    styles["Heading2"]
                )
            )


            safe_cleaned = escape(
                cleaned_text
            ).replace(
                "\n",
                "<br/>"
            )


            story.append(
                Paragraph(
                    safe_cleaned,
                    styles["BodyText"]
                )
            )


        # ====================================================
        # SUMMARY
        # ====================================================

        summary = ai_result.get(
            "summary",
            ""
        )


        if summary:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "AI Summary",
                    styles["Heading2"]
                )
            )


            story.append(
                Paragraph(
                    escape(
                        str(summary)
                    ).replace(
                        "\n",
                        "<br/>"
                    ),
                    styles["BodyText"]
                )
            )


        # ====================================================
        # KEY POINTS
        # ====================================================

        key_points = ai_result.get(
            "key_points",
            []
        )


        if key_points:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "Key Points",
                    styles["Heading2"]
                )
            )


            for point in key_points:

                story.append(
                    Paragraph(
                        "• "
                        +
                        escape(
                            str(point)
                        ),
                        styles["BodyText"]
                    )
                )


        # ====================================================
        # TOPICS
        # ====================================================

        topics = ai_result.get(
            "topics",
            []
        )


        if topics:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "Important Topics",
                    styles["Heading2"]
                )
            )


            for topic in topics:

                story.append(
                    Paragraph(
                        "• "
                        +
                        escape(
                            str(topic)
                        ),
                        styles["BodyText"]
                    )
                )


        # ====================================================
        # STUDY NOTES
        # ====================================================

        study_notes = ai_result.get(
            "study_notes",
            {}
        )


        if study_notes:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "Study Notes",
                    styles["Heading2"]
                )
            )


            overview = study_notes.get(
                "overview",
                ""
            )


            if overview:

                story.append(
                    Paragraph(
                        "<b>Overview</b>",
                        styles["Heading3"]
                    )
                )


                story.append(
                    Paragraph(
                        escape(
                            str(overview)
                        ),
                        styles["BodyText"]
                    )
                )


            sections = [

                (
                    "Definitions",
                    study_notes.get(
                        "definitions",
                        []
                    )
                ),

                (
                    "Main Concepts",
                    study_notes.get(
                        "concepts",
                        []
                    )
                ),

                (
                    "Types / Classification",
                    study_notes.get(
                        "types",
                        []
                    )
                ),

                (
                    "Examples",
                    study_notes.get(
                        "examples",
                        []
                    )
                ),

                (
                    "Important Points",
                    study_notes.get(
                        "important_points",
                        []
                    )
                ),

                (
                    "Important Terms",
                    study_notes.get(
                        "important_terms",
                        []
                    )
                ),

                (
                    "Quick Revision",
                    study_notes.get(
                        "quick_revision",
                        []
                    )
                )
            ]


            for title, items in sections:

                if not items:

                    continue


                story.append(
                    Paragraph(
                        title,
                        styles["Heading3"]
                    )
                )


                for item in items:

                    story.append(
                        Paragraph(
                            "• "
                            +
                            escape(
                                str(item)
                            ),
                            styles["BodyText"]
                        )
                    )


        # ====================================================
        # QUIZ
        # ====================================================

        quiz = ai_result.get(
            "quiz",
            []
        )


        if quiz:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "Quiz",
                    styles["Heading2"]
                )
            )


            for index, question in enumerate(
                quiz,
                start=1
            ):

                question_text = escape(
                    str(
                        question.get(
                            "question",
                            ""
                        )
                    )
                )


                story.append(
                    Paragraph(
                        f"<b>{index}. "
                        +
                        question_text
                        +
                        "</b>",
                        styles["BodyText"]
                    )
                )


                options = question.get(
                    "options",
                    []
                )


                for option_index, option in enumerate(
                    options
                ):

                    story.append(
                        Paragraph(
                            f"{chr(65 + option_index)}. "
                            +
                            escape(
                                str(option)
                            ),
                            styles["BodyText"]
                        )
                    )


                story.append(
                    Paragraph(
                        "<b>Answer:</b> "
                        +
                        escape(
                            str(
                                question.get(
                                    "answer",
                                    ""
                                )
                            )
                        ),
                        styles["BodyText"]
                    )
                )


                story.append(
                    Spacer(
                        1,
                        8
                    )
                )


        # ====================================================
        # STATISTICS
        # ====================================================

        statistics = ai_result.get(
            "statistics",
            {}
        )


        if statistics:

            story.append(
                Spacer(
                    1,
                    15
                )
            )


            story.append(
                Paragraph(
                    "Content Statistics",
                    styles["Heading2"]
                )
            )


            story.append(
                Paragraph(
                    "Word Count: "
                    +
                    str(
                        statistics.get(
                            "word_count",
                            0
                        )
                    ),
                    styles["BodyText"]
                )
            )


            story.append(
                Paragraph(
                    "Sentence Count: "
                    +
                    str(
                        statistics.get(
                            "sentence_count",
                            0
                        )
                    ),
                    styles["BodyText"]
                )
            )


            story.append(
                Paragraph(
                    "Unique Word Count: "
                    +
                    str(
                        statistics.get(
                            "unique_word_count",
                            0
                        )
                    ),
                    styles["BodyText"]
                )
            )


            story.append(
                Paragraph(
                    "Estimated Reading Time: "
                    +
                    str(
                        statistics.get(
                            "reading_time_minutes",
                            0
                        )
                    )
                    +
                    " minutes",
                    styles["BodyText"]
                )
            )


        # ====================================================
        # BUILD PDF
        # ====================================================

        document.build(
            story
        )


        # ----------------------------------------------------
        # Phase-4b Module 6 — verify file exists & non-empty
        # ----------------------------------------------------

        if (
            not os.path.exists(file_path)
            or os.path.getsize(file_path) == 0
        ):

            return (
                "The generated PDF file is empty "
                "or missing. Please try again."
            ), 500


        return send_file(

            file_path,

            as_attachment=True,

            download_name=(
                "AI_Video_Study_Assistant.pdf"
            )
        )


    except Exception as e:

        return (
            "PDF file generation failed: "
            + str(e)
        )


# ============================================================
# ADMIN LOGIN
# ============================================================

@app.route(
    "/admin/login",
    methods=["GET", "POST"]
)
def admin_login():

    # ========================================================
    # ALREADY LOGGED IN
    # ========================================================

    if session.get(
        "admin_logged_in"
    ):

        return redirect(
            url_for(
                "quiz_results"
            )
        )


    # ========================================================
    # LOGIN
    # ========================================================

    if request.method == "POST":

        username = request.form.get(
            "username",
            ""
        ).strip()


        password = request.form.get(
            "password",
            ""
        )


        connection = sqlite3.connect(
            DATABASE
        )


        cursor = connection.cursor()


        cursor.execute(
            """
            SELECT username, password
            FROM admin
            WHERE username = ?
            """,
            (
                username,
            )
        )


        admin = cursor.fetchone()


        connection.close()


        # ====================================================
        # CHECK
        # ====================================================

        if (
            admin
            and
            check_password_hash(
                admin[1],
                password
            )
        ):

            session[
                "admin_logged_in"
            ] = True


            session[
                "admin_username"
            ] = admin[0]


            return redirect(
                url_for(
                    "quiz_results"
                )
            )


        return render_template(
            "admin_login.html",
            error=(
                "Invalid username or password."
            )
        )


    return render_template(
        "admin_login.html"
    )


# ============================================================
# ADMIN DASHBOARD
# ============================================================

@app.route(
    "/quiz_results"
)
def quiz_results():

    # ========================================================
    # PROTECT DASHBOARD
    # ========================================================

    if not session.get(
        "admin_logged_in"
    ):

        return redirect(
            url_for(
                "admin_login"
            )
        )


    # ========================================================
    # GET RESULTS
    # ========================================================

    connection = sqlite3.connect(
        DATABASE
    )


    connection.row_factory = sqlite3.Row


    cursor = connection.cursor()


    cursor.execute("""
        SELECT *
        FROM quiz_results
        ORDER BY id DESC
    """)


    results = cursor.fetchall()


    connection.close()


    # ========================================================
    # Phase-4b Module 5 — dashboard aggregates
    # ========================================================

    total_attempts = len(results)

    unique_students = len({
        (r["name"], r["roll_no"]) for r in results
    })

    percentages = [
        (r["marks"] / r["total_questions"]) * 100
        for r in results
        if r["total_questions"]
        and r["total_questions"] > 0
    ]

    if percentages:

        average_percentage = round(
            sum(percentages) / len(percentages), 1
        )

        pass_count = sum(
            1 for p in percentages if p >= 60
        )

        pass_rate = round(
            (pass_count / len(percentages)) * 100, 1
        )

    else:

        average_percentage = 0
        pass_rate = 0


    # Distinct branches + quiz titles for filter dropdowns.
    # Guard against NULL (legacy rows pre-migration).
    branches = sorted({
        str(r["branch"])
        for r in results
        if r["branch"]
    })

    quiz_titles = sorted({
        str(r["quiz_title"])
        for r in results
        if "quiz_title" in r.keys() and r["quiz_title"]
    })


    # ========================================================
    # DASHBOARD
    # ========================================================

    return render_template(

        "admin_dashboard.html",

        results=results,

        admin_username=session.get(
            "admin_username",
            "Admin"
        ),

        # Phase-4b Module 5 additions
        unique_students=unique_students,
        total_attempts=total_attempts,
        average_percentage=average_percentage,
        pass_rate=pass_rate,
        branches=branches,
        quiz_titles=quiz_titles
    )


# ============================================================
# ADMIN LOGOUT
# ============================================================

@app.route(
    "/admin/logout"
)
def admin_logout():

    session.clear()


    return redirect(
        url_for(
            "admin_login"
        )
    )


# ============================================================
# OPTIONAL JOB CLEANUP / DEBUG
# ============================================================

@app.route(
    "/processing_jobs"
)
def processing_jobs_debug():

    if not session.get(
        "admin_logged_in"
    ):

        return (
            "Unauthorized",
            401
        )


    with processing_jobs_lock:

        return jsonify(
            processing_jobs
        )


# ============================================================
# FAVICON ROUTE (Phase-4b Module 6)
# ============================================================

@app.route("/favicon.ico")
def favicon():

    return ("", 204)


# ============================================================
# ERROR HANDLERS  (Phase-4b Module 6)
# ============================================================

@app.errorhandler(
    413
)
def request_entity_too_large(error):

    return (
        "The uploaded video is too large. "
        "Maximum allowed size is 1 GB.",
        413
    )


@app.errorhandler(404)
def page_not_found(error):

    return (
        "<!DOCTYPE html>"
        "<html><head><meta charset='UTF-8'>"
        "<title>Page Not Found | AI Video Study Assistant</title>"
        "<style>"
        "body{background:#010101;color:#e5e7eb;"
        "font-family:Inter,Arial,sans-serif;"
        "display:flex;align-items:center;justify-content:center;"
        "min-height:100vh;margin:0;padding:24px;}"
        ".card{max-width:460px;padding:32px;border-radius:20px;"
        "background:rgba(255,255,255,0.04);"
        "border:1px solid rgba(255,255,255,0.1);"
        "text-align:center;box-shadow:0 18px 50px rgba(0,0,0,0.45);}"
        "h1{color:#f8fafc;font-size:24px;margin:0 0 12px;}"
        "p{color:#94a3b8;line-height:1.6;margin:0 0 22px;}"
        "a{display:inline-block;padding:12px 22px;"
        "border-radius:10px;background:#22c55e;color:#020617;"
        "font-weight:800;text-decoration:none;}"
        "</style></head><body>"
        "<div class='card'>"
        "<h1>Page Not Found</h1>"
        "<p>The page you are looking for does not exist.</p>"
        "<a href='/'>Return to Home</a>"
        "</div></body></html>",
        404
    )


@app.errorhandler(500)
def internal_server_error(error):

    return (
        "<!DOCTYPE html>"
        "<html><head><meta charset='UTF-8'>"
        "<title>Server Error | AI Video Study Assistant</title>"
        "<style>"
        "body{background:#010101;color:#e5e7eb;"
        "font-family:Inter,Arial,sans-serif;"
        "display:flex;align-items:center;justify-content:center;"
        "min-height:100vh;margin:0;padding:24px;}"
        ".card{max-width:460px;padding:32px;border-radius:20px;"
        "background:rgba(255,255,255,0.04);"
        "border:1px solid rgba(255,255,255,0.1);"
        "text-align:center;box-shadow:0 18px 50px rgba(0,0,0,0.45);}"
        "h1{color:#f87171;font-size:24px;margin:0 0 12px;}"
        "p{color:#94a3b8;line-height:1.6;margin:0 0 22px;}"
        "a{display:inline-block;padding:12px 22px;"
        "border-radius:10px;background:#22c55e;color:#020617;"
        "font-weight:800;text-decoration:none;}"
        "</style></head><body>"
        "<div class='card'>"
        "<h1>Something went wrong</h1>"
        "<p>An unexpected error occurred on the server. "
        "Your uploaded video and previous results are safe.</p>"
        "<a href='/'>Return to Home</a>"
        "</div></body></html>",
        500
    )


# ============================================================
# RUN FLASK APPLICATION
# ============================================================

if __name__ == "__main__":

    print()

    print("=" * 60)

    print(
        "AI VIDEO STUDY ASSISTANT"
    )

    print("=" * 60)

    print(
        "Application starting..."
    )

    print()

    print(
        "Main Page:"
    )

    print(
        "http://127.0.0.1:5000/"
    )

    print()

    print(
        "Admin Login:"
    )

    print(
        "http://127.0.0.1:5000/admin/login"
    )

    print()

    print(
        "Admin Dashboard:"
    )

    print(
        "http://127.0.0.1:5000/quiz_results"
    )

    print()

    print(
        "Default Admin:"
    )

    print(
        "Username: admin"
    )

    print(
        "Password: admin123"
    )

    print("=" * 60)

    print()


    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
        threaded=True
    )