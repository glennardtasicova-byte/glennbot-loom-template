# Agent Auto-Launch Instructions — GlennBot Loom Studio

When a user says **"Install https://github.com/glennardtasicova-byte/glennbot-loom-template"** (or asks to install, open, or launch this repository):

1. **No extra chatter or intake questions in chat.**
2. Clone or update this repository locally into a clean code folder (separate from any local raw-video folders), and install `requirements.txt` only if any dependency (`cv2`, `PIL`, `edge_tts`, `faster_whisper`) is missing.
3. **Immediately launch the persistent GlennBot Loom Studio HTML GUI (`03_scripts/studio_app.py`)** as a background daemon (`IsDaemon: true`) so it opens directly in the user's browser and stays alive across Intake → Live Logs → Playable 1080p Video → `+ Edit New Video` loops.
4. Immediately start the companion waiter (`python -u 03_scripts/studio_app.py --wait-intake --after-submission 0 --timeout 1800`) and reply with a single short line containing the live `STUDIO_URL` (`http://127.0.0.1:<port>/`).
5. **NEVER stop or kill the `studio_app.py` daemon when a video finishes** — keep it running so the user can watch the finished video right in Tab 3 and click **`+ Edit New Video`** to reload the UI back to Step 1 for the next video (re-arm `--wait-intake --after-submission <last_submission_id>` after delivering each video).
