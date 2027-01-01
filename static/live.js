/* ============================================================
   Live Lecture Recording — Phase 3 (A + C)

   Record from microphone (getUserMedia) OR system audio
   (getDisplayMedia), then upload the blob to /live/upload.
   ============================================================ */

(function () {
    "use strict";

    var mediaRecorder = null;
    var recordedChunks = [];
    var recordingStream = null;
    var currentMode = null;
    var timerInterval = null;
    var elapsedSeconds = 0;
    var isPaused = false;
    var audioContext = null;
    var analyser = null;
    var animationFrameId = null;

    var MAX_SECONDS = 45 * 60;

    var PREFERRED_MIME_TYPES = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/mp4"
    ];

    var preRecording = document.getElementById("pre-recording");
    var recordingActive = document.getElementById("recording-active");
    var uploadingState = document.getElementById("uploading-state");
    var errorState = document.getElementById("error-state");

    var timerEl = document.getElementById("timer");
    var statusTextEl = document.getElementById("recording-status-text");
    var errorMessageEl = document.getElementById("error-message");
    var uploadFill = document.getElementById("upload-progress-fill");
    var uploadPercent = document.getElementById("upload-percent");

    var btnMic = document.getElementById("btn-mic");
    var btnSystem = document.getElementById("btn-system");
    var btnPause = document.getElementById("btn-pause");
    var btnStop = document.getElementById("btn-stop");
    var pauseLabel = document.getElementById("pause-label");

    function pickMimeType() {
        if (typeof MediaRecorder === "undefined") return "";
        if (typeof MediaRecorder.isTypeSupported !== "function") return "";

        for (var i = 0; i < PREFERRED_MIME_TYPES.length; i++) {
            if (MediaRecorder.isTypeSupported(PREFERRED_MIME_TYPES[i])) {
                return PREFERRED_MIME_TYPES[i];
            }
        }
        return "";
    }

    function formatTime(seconds) {
        var m = Math.floor(seconds / 60);
        var s = seconds % 60;
        return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    }

    function showPreRecording() {
        preRecording.classList.remove("hidden");
        recordingActive.classList.add("hidden");
        uploadingState.classList.add("hidden");
        errorState.classList.add("hidden");
    }

    function showRecording() {
        preRecording.classList.add("hidden");
        recordingActive.classList.remove("hidden");
        uploadingState.classList.add("hidden");
        errorState.classList.add("hidden");
    }

    function showUploading() {
        preRecording.classList.add("hidden");
        recordingActive.classList.add("hidden");
        uploadingState.classList.remove("hidden");
        errorState.classList.add("hidden");
    }

    function showError(message) {
        preRecording.classList.add("hidden");
        recordingActive.classList.add("hidden");
        uploadingState.classList.add("hidden");
        errorState.classList.remove("hidden");
        if (errorMessageEl) errorMessageEl.textContent = message;
    }

    function startTimer() {
        stopTimer();
        elapsedSeconds = 0;
        updateTimerDisplay();

        timerInterval = setInterval(function () {
            if (isPaused) return;
            elapsedSeconds++;
            updateTimerDisplay();

            if (elapsedSeconds >= MAX_SECONDS) {
                if (statusTextEl) {
                    statusTextEl.textContent = "Max length reached — stopping...";
                }
                stopRecording(true);
            }
        }, 1000);
    }

    function updateTimerDisplay() {
        if (timerEl) timerEl.textContent = formatTime(elapsedSeconds);
    }

    function stopTimer() {
        if (timerInterval) {
            clearInterval(timerInterval);
            timerInterval = null;
        }
    }

    function startVisualizer(stream) {
        try {
            audioContext = new (
                window.AudioContext || window.webkitAudioContext
            )();

            analyser = audioContext.createAnalyser();
            analyser.fftSize = 256;

            var source = audioContext.createMediaStreamSource(stream);
            source.connect(analyser);

            var data = new Uint8Array(analyser.frequencyBinCount);
            var bars = document.querySelectorAll(".waveform-bar");

            function draw() {
                analyser.getByteFrequencyData(data);

                var sum = 0;
                for (var i = 0; i < data.length; i++) sum += data[i];
                var avg = sum / data.length / 255;

                if (bars.length) {
                    for (var j = 0; j < bars.length; j++) {
                        var level = avg * (0.5 + Math.random() * 0.5);
                        bars[j].style.height = Math.max(4, level * 40) + "px";
                    }
                }

                animationFrameId = requestAnimationFrame(draw);
            }
            draw();
        } catch (e) {
            console.warn("Visualizer not available:", e);
        }
    }

    function stopVisualizer() {
        if (animationFrameId) {
            cancelAnimationFrame(animationFrameId);
            animationFrameId = null;
        }
        if (audioContext) {
            try { audioContext.close(); } catch (e) {}
            audioContext = null;
        }
        analyser = null;
    }

    async function startRecording(mode) {
        if (mediaRecorder) return;

        currentMode = mode;
        recordedChunks = [];
        elapsedSeconds = 0;
        isPaused = false;

        try {
            var stream;
            var recordStream;

            if (mode === "mic") {
                stream = await navigator.mediaDevices.getUserMedia({
                    audio: {
                        echoCancellation: true,
                        noiseSuppression: true,
                        autoGainControl: true
                    }
                });
                recordStream = stream;
            } else if (mode === "system") {
                if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
                    showError(
                        "Your browser does not support system audio capture. "
                        + "Try Chrome or Edge, or use the Microphone option."
                    );
                    return;
                }

                // getDisplayMedia REQUIRES video: true.
                // Passing video: false throws:
                //   TypeError / NotSupportedError: Audio only requests are not supported.
                stream = await navigator.mediaDevices.getDisplayMedia({
                    video: true,
                    audio: {
                        echoCancellation: false,
                        noiseSuppression: false,
                        autoGainControl: false
                    }
                });

                if (stream.getAudioTracks().length === 0) {
                    stream.getTracks().forEach(function (t) { t.stop(); });
                    showError(
                        "No audio track was shared. Please try again and make sure "
                        + "to choose \"Entire screen\" (for system audio) or a browser tab, "
                        + "and tick \"Share audio\" / \"Share tab audio\" in the picker."
                    );
                    return;
                }

                // Disable video track (do NOT stop it — Chrome stops system-audio
                // capture if all video tracks are stopped). Pass only audio tracks
                // to MediaRecorder so the uploaded file is audio-only.
                stream.getVideoTracks().forEach(function (t) {
                    t.enabled = false;
                });

                recordStream = new MediaStream(stream.getAudioTracks());
            } else {
                showError("Unknown recording mode.");
                return;
            }

            recordingStream = stream;

            var mimeType = pickMimeType();
            var options = {};
            if (mimeType) options.mimeType = mimeType;

            mediaRecorder = new MediaRecorder(recordStream, options);

            mediaRecorder.ondataavailable = function (event) {
                if (event.data && event.data.size > 0) {
                    recordedChunks.push(event.data);
                }
            };

            mediaRecorder.onstop = function () {
                handleRecordingStopped();
            };

            mediaRecorder.onerror = function (event) {
                console.error("MediaRecorder error:", event.error);
                showError(
                    "Recording error: "
                    + ((event.error && event.error.message) || "unknown")
                );
            };

            stream.getTracks().forEach(function (track) {
                track.addEventListener("ended", function () {
                    if (mediaRecorder && mediaRecorder.state !== "inactive") {
                        stopRecording(true);
                    }
                });
            });

            mediaRecorder.start(1000);

            showRecording();
            if (statusTextEl) {
                statusTextEl.textContent =
                    (mode === "mic")
                        ? "Recording microphone..."
                        : "Capturing system audio...";
            }
            startTimer();
            startVisualizer(recordStream);

        } catch (error) {
            console.error("startRecording error:", error);

            var message = "Could not start recording.";

            if (error.name === "NotAllowedError" || error.name === "PermissionDeniedError") {
                message = "Permission was denied. Allow audio access in your browser and try again.";
            } else if (error.name === "NotFoundError") {
                message = "No audio device found. Check your microphone and try again.";
            } else if (error.name === "NotReadableError") {
                message = "Your microphone is being used by another application. Close it and try again.";
            } else if (error.message) {
                message = error.message;
            }

            showError(message);
        }
    }

    function togglePause() {
        if (!mediaRecorder) return;

        if (mediaRecorder.state === "recording") {
            mediaRecorder.pause();
            isPaused = true;
            if (pauseLabel) pauseLabel.textContent = "Resume";
            if (statusTextEl) statusTextEl.textContent = "Paused";
        } else if (mediaRecorder.state === "paused") {
            mediaRecorder.resume();
            isPaused = false;
            if (pauseLabel) pauseLabel.textContent = "Pause";
            if (statusTextEl) {
                statusTextEl.textContent =
                    (currentMode === "mic")
                        ? "Recording microphone..."
                        : "Capturing system audio...";
            }
        }
    }

    function stopRecording(autoTriggered) {
        if (!mediaRecorder) return;

        stopTimer();
        stopVisualizer();

        if (statusTextEl) {
            statusTextEl.textContent = "Stopping...";
        }

        try {
            if (mediaRecorder.state !== "inactive") {
                mediaRecorder.stop();
            }
        } catch (e) {
            console.error("stop error:", e);
        }
    }

    function handleRecordingStopped() {
        if (recordingStream) {
            recordingStream.getTracks().forEach(function (t) {
                try { t.stop(); } catch (e) {}
            });
            recordingStream = null;
        }

        mediaRecorder = null;

        if (recordedChunks.length === 0) {
            showError("No audio was recorded. Please try again.");
            return;
        }

        var mimeType = pickMimeType() || "audio/webm";
        var blob = new Blob(recordedChunks, { type: mimeType });
        recordedChunks = [];

        if (blob.size < 1000) {
            showError("Recording is too short. Please record a longer clip.");
            return;
        }

        var ext = ".webm";
        if (mimeType.indexOf("ogg") !== -1) ext = ".ogg";
        else if (mimeType.indexOf("mp4") !== -1) ext = ".mp4";

        uploadRecording(blob, ext);
    }

    function uploadRecording(blob, ext) {
        showUploading();
        if (uploadFill) uploadFill.style.width = "0%";
        if (uploadPercent) uploadPercent.textContent = "0%";

        var formData = new FormData();
        formData.append("audio", blob, "live_recording" + ext);

        var xhr = new XMLHttpRequest();
        xhr.open("POST", "/live/upload", true);

        xhr.upload.onprogress = function (event) {
            if (event.lengthComputable) {
                var pct = Math.round((event.loaded / event.total) * 100);
                if (uploadFill) uploadFill.style.width = pct + "%";
                if (uploadPercent) uploadPercent.textContent = pct + "%";
            }
        };

        xhr.onload = function () {
            if (xhr.status === 200) {
                try {
                    var data = JSON.parse(xhr.responseText);
                    if (data.processing_url) {
                        window.location.href = data.processing_url;
                        return;
                    }
                    showError("Server response did not include a processing URL.");
                } catch (e) {
                    showError("Invalid server response.");
                }
            } else {
                var errMessage = "Upload failed (HTTP " + xhr.status + ")";
                try {
                    var data = JSON.parse(xhr.responseText);
                    if (data.error) errMessage = data.error;
                } catch (e) {}
                showError(errMessage);
            }
        };

        xhr.onerror = function () {
            showError(
                "Network error during upload. "
                + "Check your connection and try again."
            );
        };

        xhr.send(formData);
    }

    if (btnMic) {
        btnMic.addEventListener("click", function () {
            startRecording("mic");
        });
    }

    if (btnSystem) {
        btnSystem.addEventListener("click", function () {
            startRecording("system");
        });
    }

    if (btnPause) {
        btnPause.addEventListener("click", togglePause);
    }

    if (btnStop) {
        btnStop.addEventListener("click", function () {
            stopRecording(false);
        });
    }

    window.addEventListener("beforeunload", function (event) {
        if (mediaRecorder && mediaRecorder.state !== "inactive") {
            event.preventDefault();
            event.returnValue = "";
            return "";
        }
    });

})();