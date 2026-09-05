import os
import uuid
import yt_dlp

UPLOAD_FOLDER = "uploads"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def download_youtube_video(url):

    print("\n========================================")
    print("YOUTUBE DOWNLOAD")
    print("========================================")
    print("URL:", url)
    print("========================================")

    unique_id = uuid.uuid4().hex

    output_template = os.path.join(
        UPLOAD_FOLDER,
        f"youtube_{unique_id}.%(ext)s"
    )

    ydl_opts = {
        # Best available MP4 video + M4A audio
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",

        "outtmpl": output_template,

        "merge_output_format": "mp4",

        "noplaylist": True,

        "quiet": False,

        "no_warnings": False,

        "retries": 5,

        "fragment_retries": 5,

        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/151.0.0.0 Safari/537.36"
            )
        }
    }

    try:

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:

            info = ydl.extract_info(
                url,
                download=True
            )

            if not info:
                raise Exception(
                    "Could not extract YouTube video information."
                )

            prepared_path = ydl.prepare_filename(info)

            base_path = os.path.splitext(
                prepared_path
            )[0]

            possible_files = [
                base_path + ".mp4",
                prepared_path
            ]

            video_path = None

            for file_path in possible_files:

                if os.path.exists(file_path):

                    video_path = file_path
                    break

            if video_path is None:

                # Search uploads folder for our UUID
                for filename in os.listdir(
                    UPLOAD_FOLDER
                ):

                    if unique_id in filename:

                        possible_path = os.path.join(
                            UPLOAD_FOLDER,
                            filename
                        )

                        if os.path.isfile(
                            possible_path
                        ):

                            video_path = possible_path
                            break

            if video_path is None:

                raise FileNotFoundError(
                    "Downloaded YouTube video "
                    "could not be located."
                )

        print("\n----------------------------------------")
        print("YouTube download completed.")
        print("Video:", video_path)
        print("----------------------------------------\n")

        return video_path

    except Exception as e:

        print("\n========================================")
        print("YOUTUBE DOWNLOAD ERROR")
        print("========================================")

        print("ERROR:", str(e))

        print("========================================\n")

        raise Exception(
            f"YouTube download failed: {str(e)}"
        )