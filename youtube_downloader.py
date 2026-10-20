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
            f"YouTube audio download failed: {str(e)}"
        )