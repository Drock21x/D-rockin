# D-rockin&rollin

Installable music-and-video studio with a FastAPI backend.

## Works locally
- Browser beat sequencer exports WAV.
- Photo slideshow maker exports WebM on supported browsers.
- Android/desktop PWA.
- API endpoints for generative music, text-to-video, and combined music-video creation.
- Engine status and saved-project library.

## Connect AI models
The app does not include large generative models or have AI provider credentials. Configure server-side environment variables:
- MUSICGEN_URL: instrumental music generation HTTP endpoint.
- VOCAL_URL: optional song/rap endpoint; falls back to MUSICGEN_URL.
- VIDEO_URL: text-to-video endpoint.
- BEAT_URL: optional dedicated beat endpoint.

Each endpoint must accept JSON POST {prompt, style, duration, lyrics, title, mode} and return raw media bytes with Content-Type such as audio/wav, audio/mpeg, or video/mp4. If your model server uses a different API, add a small adapter that translates the request. Possible self-hosted model stacks to investigate include AudioCraft/MusicGen for music and ComfyUI workflows for video. Check model licenses and hardware requirements.

Local models avoid per-generation API fees but still require capable hardware, electricity, storage and potentially hosting. A phone can control a model running on a separate computer; it usually cannot run large video models itself.

## Build the web interface
Node.js 20+: run `npm install` then `npm run build`. The Vite build writes the React studio into `static/`, which FastAPI serves.

For local UI development, start the FastAPI server on port 8000 (`uvicorn app:app --reload --port 8000`) and run `npm run dev` in a second terminal.

## Run
Python 3.11+:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app:app --host 0.0.0.0 --port 8000
```
Open http://localhost:8000. Set model endpoint URLs in the server environment before starting.

## Docker
```bash
cp .env.example .env
docker compose up --build
```
Use a host gateway address to reach model services running on the host from inside Docker.

## Android
Deploy the web app on HTTPS, open it in Chrome and select Install app / Add to Home screen. GitHub Pages can host the static UI only; FastAPI and model engines need a separate backend host, and the UI must be configured to call it.

## Production safety
Do not expose unauthenticated model endpoints publicly. Add authentication, quotas, rate limits, upload limits, HTTPS and private inference networking. Never put secrets in browser JavaScript.
