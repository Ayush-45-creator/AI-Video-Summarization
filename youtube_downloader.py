import os
import uuid
import yt_dlp


# ============================================================
# PROJECT DIRECTORY
# ============================================================

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)


# ============================================================
# AUDIO DIRECTORY
# ============================================================

AUDIO_FOLDER = os.path.join(
    BASE_DIR,
    "audio"
)


os.makedirs(
    AUDIO_FOLDER,
    exist_ok=True
)


# ============================================================
# FRIENDLY ERROR MAPPING (Phase-4b Module 6)
# ============================================================
# Maps raw yt-dlp / network errors to human-readable
# messages so the UI shows understandable text instead of
# technical strings like "HTTP Error 403: Forbidden".
# ============================================================

def _friendly_youtube_error(error):
    """
    Return a user-friendly message for a given yt-dlp error.
    Technical details remain in the console log.
    """

    message = str(error).lower()

    # 403 / forbidden — YouTube blocking the download
    if (
        "403" in message
        or "forbidden" in message
        or "unable to download video data" in message
    ):
        return (
            "YouTube blocked the download for this video. "
            "This often happens with age-restricted, "
            "region-locked, or protected videos. Try a "
            "different link, or update yt-dlp with: "
            "pip install --upgrade yt-dlp"
        )

    if "private video" in message:
        return (
            "This YouTube video is private and cannot be "
            "accessed."
        )

    if (
        "sign in to confirm your age" in message
        or "age-restricted" in message
        or "age restricted" in message
    ):
        return (
            "This video is age-restricted and cannot be "
            "downloaded automatically."
        )

    if (
        "video unavailable" in message
        or "has been removed" in message
        or "not available" in message
        or "no longer available" in message
    ):
        return (
            "This YouTube video is unavailable or has been "
            "removed."
        )

    if (
        "unsupported url" in message
        or "is not a valid url" in message
    ):
        return "Please enter a valid YouTube video URL."

    if (
        "timed out" in message
        or "timeout" in message
        or "connection" in message
        or "network" in message
    ):
        return (
            "Network error while contacting YouTube. Check "
            "your internet connection and try again."
        )

    if (
        "live stream" in message
        or "premieres" in message
        or "is live" in message
    ):
        return (
            "Live streams and premieres cannot be downloaded "
            "until they end."
        )

    if (
        "members only" in message
        or "join this channel" in message
    ):
        return (
            "This video is available only to channel members "
            "and cannot be downloaded."
        )

    if "copyright" in message:
        return (
            "This video is unavailable due to a copyright "
            "claim."
        )

    return (
        "Could not download this YouTube video. "
        "Please check the link and try again."
    )


# ============================================================
# DOWNLOAD YOUTUBE AUDIO ONLY
# ============================================================

def download_youtube_audio(url):

    print()
    print("=" * 50)
    print("YOUTUBE AUDIO DOWNLOAD")
    print("=" * 50)

    print(
        "URL:",
        url
    )

    print("=" * 50)

    # --------------------------------------------------------
    # UNIQUE FILE ID
    # --------------------------------------------------------

    unique_id = uuid.uuid4().hex

    output_template = os.path.join(
        AUDIO_FOLDER,
        f"youtube_{unique_id}.%(ext)s"
    )

    # --------------------------------------------------------
    # YT-DLP SETTINGS
    # --------------------------------------------------------

    ydl_opts = {

        # IMPORTANT:
        # Download ONLY the best available audio.
        #
        # No video stream is downloaded.
        #
        "format": "bestaudio/best",

        "outtmpl": output_template,

        # Do not download playlists
        "noplaylist": True,

        # Show download information
        "quiet": False,

        "no_warnings": False,

        # Retry settings
        "retries": 5,

        "fragment_retries": 5,

        # Browser-like user agent
        "http_headers": {

            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/151.0.0.0 Safari/537.36"
            )
        }
    }

    # ========================================================
    # DOWNLOAD
    # ========================================================

    try:

        with yt_dlp.YoutubeDL(
            ydl_opts
        ) as ydl:

            info = ydl.extract_info(
                url,
                download=True
            )

            if not info:

                raise Exception(
                    "Could not extract YouTube information."
                )

            # ------------------------------------------------
            # Get expected downloaded file
            # ------------------------------------------------

            prepared_path = ydl.prepare_filename(
                info
            )

            # ------------------------------------------------
            # Check exact file
            # ------------------------------------------------

            audio_path = None

            if os.path.exists(
                prepared_path
            ):

                audio_path = prepared_path

            # ------------------------------------------------
            # If extension changed, search using UUID
            # ------------------------------------------------

            if audio_path is None:

                for filename in os.listdir(
                    AUDIO_FOLDER
                ):

                    if unique_id in filename:

                        possible_path = os.path.join(
                            AUDIO_FOLDER,
                            filename
                        )

                        if os.path.isfile(
                            possible_path
                        ):

                            audio_path = possible_path

                            break

            # ------------------------------------------------
            # File not found
            # ------------------------------------------------

            if audio_path is None:

                raise FileNotFoundError(
                    "Downloaded YouTube audio "
                    "could not be located."
                )

        # ====================================================
        # SUCCESS
        # ====================================================

        print()
        print("-" * 50)
        print("YouTube audio download completed.")
        print(
            "Audio:",
            audio_path
        )
        print("-" * 50)
        print()

        return audio_path

    # ========================================================
    # ERROR
    # ========================================================
    # Phase-4b Module 6 — log technical error to console,
    # raise a friendly message to the user.
    # ========================================================

    except Exception as e:

        print()
        print("=" * 50)
        print("YOUTUBE AUDIO DOWNLOAD ERROR")
        print("=" * 50)

        print(
            "ERROR:",
            str(e)
        )

        print("=" * 50)
        print()

        raise Exception(
            _friendly_youtube_error(e)
        )