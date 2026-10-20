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
# GLOBAL AI RESULT
# ============================================================

latest_transcript = ""

latest_cleaned_text = ""

latest_ai_result = {}

latest_source = ""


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

            "result_url": None,

            "error": None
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
    source,
    transcript,
    cleaned,
    ai_result
):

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

    global latest_transcript
    global latest_cleaned_text
    global latest_ai_result
    global latest_source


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
        # STORE LATEST RESULT
        # ====================================================

        latest_transcript = transcript

        latest_cleaned_text = cleaned

        latest_ai_result = ai_result

        latest_source = source


        # ====================================================
        # FINISH
        # ====================================================

        # IMPORTANT:
        # Do not call url_for() from this background thread.
        # There is no active browser request context here.
        # The result URL is generated by /processing_status/<job_id>
        # when the browser polls the job after processing finishes.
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


    try:

        # ====================================================
        # CREATE JOB
        # ====================================================

        job_id = create_processing_job()


        with processing_jobs_lock:

            processing_jobs[job_id][
                "source"
            ] = "YouTube"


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
    # GLOBAL RESULT
    # ========================================================

    return render_result_page(

        latest_source,

        latest_transcript,

        latest_cleaned_text,

        latest_ai_result
    )


# ============================================================
# QUIZ RESULT BACK/RESULT ALIAS
# ============================================================
# Compatibility endpoint for quiz_result.html versions that use
# url_for("result"). The main study-result endpoint remains
# result_page(job_id).
@app.route("/result")
def result():
    if not latest_ai_result:
        return redirect(url_for("home"))

    return render_result_page(
        latest_source,
        latest_transcript,
        latest_cleaned_text,
        latest_ai_result
    )


# ============================================================
# QUIZ PAGE
# ============================================================

@app.route(
    "/quiz"
)
def quiz_page():

    global latest_ai_result


    if not latest_ai_result:

        return redirect(
            url_for("home")
        )


    quiz_data = latest_ai_result.get(
        "quiz",
        []
    )


    quiz_available = latest_ai_result.get(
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
            url_for("home")
        )


    return render_template(
        "quiz.html",
        quiz=quiz_data
    )


# ============================================================
# SUBMIT QUIZ
# ============================================================

@app.route(
    "/submit_quiz",
    methods=["POST"]
)
def submit_quiz():

    global latest_ai_result


    if not latest_ai_result:

        return redirect(
            url_for("home")
        )


    quiz_data = latest_ai_result.get(
        "quiz",
        []
    )


    if not quiz_data:

        return (
            "No quiz is available for this video."
        )


    # ========================================================
    # STUDENT INFORMATION
    # ========================================================

    name = request.form.get(
        "name",
        ""
    ).strip()


    branch = request.form.get(
        "branch",
        ""
    ).strip()


    roll_no = request.form.get(
        "roll_no",
        ""
    ).strip()


    year_sem = request.form.get(
        "year_sem",
        ""
    ).strip()


    # ========================================================
    # VALIDATION
    # ========================================================

    if not name:

        return (
            "Please enter your name."
        )


    if not branch:

        return (
            "Please enter your branch."
        )


    if not roll_no:

        return (
            "Please enter your roll number."
        )


    if not year_sem:

        return (
            "Please enter your year/semester."
        )


    # ========================================================
    # CALCULATE MARKS
    # ========================================================

    marks = 0

    total_questions = len(
        quiz_data
    )

    question_results = []


    for index, question in enumerate(
        quiz_data
    ):

        selected_answer = request.form.get(
            f"question_{index}"
        )


        # ====================================================
        # CORRECT ANSWER
        # ====================================================

        correct_answer = question.get(

            "answer",

            question.get(
                "correct_answer",
                ""
            )
        )


        options = question.get(
            "options",
            []
        )


        # ====================================================
        # A/B/C/D ANSWER
        # ====================================================

        if isinstance(
            correct_answer,
            str
        ):

            answer_clean = (
                correct_answer
                .strip()
                .upper()
            )


            if answer_clean in [
                "A",
                "B",
                "C",
                "D"
            ]:

                option_index = (
                    ord(answer_clean)
                    -
                    ord("A")
                )


                if (
                    option_index >= 0
                    and
                    option_index < len(options)
                ):

                    correct_answer = (
                        options[
                            option_index
                        ]
                    )


        # ====================================================
        # COMPARE
        # ====================================================

        is_correct = False


        if selected_answer is not None:

            if (
                str(
                    selected_answer
                ).strip().lower()

                ==

                str(
                    correct_answer
                ).strip().lower()
            ):

                is_correct = True

                marks += 1


        question_results.append({

            "question": question.get(
                "question",
                ""
            ),

            "selected_answer":
                selected_answer,

            "correct_answer":
                correct_answer,

            "is_correct":
                is_correct
        })


    # ========================================================
    # SAVE RESULT
    # ========================================================

    submitted_at = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )


    connection = sqlite3.connect(
        DATABASE
    )


    cursor = connection.cursor()


    cursor.execute("""
        INSERT INTO quiz_results (

            name,

            branch,

            roll_no,

            year_sem,

            marks,

            total_questions,

            submitted_at
        )

        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (

        name,

        branch,

        roll_no,

        year_sem,

        marks,

        total_questions,

        submitted_at
    ))


    connection.commit()

    connection.close()


    print()
    print("=" * 60)
    print("QUIZ RESULT SAVED")
    print("=" * 60)

    print(
        "Name:",
        name
    )

    print(
        "Branch:",
        branch
    )

    print(
        "Roll No:",
        roll_no
    )

    print(
        "Year/Sem:",
        year_sem
    )

    print(
        "Marks:",
        marks
    )

    print(
        "Total:",
        total_questions
    )

    print("=" * 60)


    # ========================================================
    # RESULT
    # ========================================================

    return render_template(
        "quiz_result.html",
        name=name,
        branch=branch,
        roll_no=roll_no,
        year_sem=year_sem,
        marks=marks,
        total_questions=total_questions,
        total=total_questions,
        score=marks,
        question_results=question_results,
        result_url=url_for("result")
    )


# ============================================================
# DOWNLOAD WORD
#
# Supports BOTH:
# GET  -> result.html button
# POST -> old form-based download
# ============================================================

@app.route(
    "/download_word",
    methods=["GET", "POST"]
)
def download_word():

    # ========================================================
    # GET
    # ========================================================

    transcript = ""

    if request.method == "POST":

        transcript = request.form.get(
            "transcript",
            ""
        )

    else:

        transcript = latest_transcript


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

        if latest_cleaned_text:

            document.add_heading(
                "Cleaned Text",
                level=2
            )

            document.add_paragraph(
                latest_cleaned_text
            )


        # ====================================================
        # SUMMARY
        # ====================================================

        summary = latest_ai_result.get(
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

        key_points = latest_ai_result.get(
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

        topics = latest_ai_result.get(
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

        study_notes = latest_ai_result.get(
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

        quiz = latest_ai_result.get(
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
# DOWNLOAD PDF
#
# Supports GET and POST
# ============================================================

@app.route(
    "/download_pdf",
    methods=["GET", "POST"]
)
def download_pdf():

    transcript = ""


    if request.method == "POST":

        transcript = request.form.get(
            "transcript",
            ""
        )

    else:

        transcript = latest_transcript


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

        if latest_cleaned_text:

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
                latest_cleaned_text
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

        summary = latest_ai_result.get(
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

        key_points = latest_ai_result.get(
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

        topics = latest_ai_result.get(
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

        study_notes = latest_ai_result.get(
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

        quiz = latest_ai_result.get(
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

        statistics = latest_ai_result.get(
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
    # DASHBOARD
    # ========================================================

    return render_template(

        "admin_dashboard.html",

        results=results,

        admin_username=session.get(
            "admin_username",
            "Admin"
        )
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
# OPTIONAL JOB CLEANUP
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
# ERROR HANDLER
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