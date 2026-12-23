# D-rockin&rollin

## Deploy free on Render

This repository includes a Render Blueprint (render.yaml) and Dockerfile. To deploy:

1. Have the account owner or a parent/guardian complete any required account setup and connect GitHub to Render.
2. In Render, choose New → Blueprint and select the Drock21x/D-rockin repository.
3. Select the main branch and apply the Blueprint.
4. Wait for the Docker build and /api/health check to complete. Render will provide an HTTPS onrender.com address.
5. Add any permitted AI provider settings in the service's Environment settings. Keep tokens private; never commit them to GitHub or put them in browser code.

Free Render web services are for testing, not production. They sleep after 15 minutes without inbound traffic, so the first visit after idle may take about a minute to wake. The filesystem is temporary: generated media and the local project library can be lost when the service restarts, sleeps, or redeploys. This Blueprint does not create a database.

Before sharing the public URL, add authentication and request limits to the generation endpoints. AI provider usage remains subject to each provider's own free allowance and terms; hosting the app does not make model generation unlimited.


Installable music-and-video studio with a FastAPI backend and React interface.

## Free cloud AI connection

The default music adapter points to the public `facebook/MusicGen` Space and discovers its current Gradio endpoint and input schema at runtime. The video adapter defaults to `FrameAI4687/Omni-Video-Factory` and also discovers its endpoint. Public demos can be busy, paused, or change their API; a configured connection is not a guarantee that a generation will complete. The app reports provider failures rather than pretending media was created.

The backend can call public or private Hugging Face Gradio Spaces through `gradio_client`. Public community Spaces may be free to use, but their GPU queue, daily quota, availability, and model-specific restrictions are controlled by each Space. This is not unlimited or guaranteed free compute. Hugging Face Inference Providers are a separate paid/credit-based API and are not assumed to be free.

1. Find a community Gradio Space whose author explicitly allows public use for music or video generation.
2. Open its **Use via API** panel and check the API endpoint name and input order.
3. Put its Space URL in `MUSIC_SPACE_URL` or `VIDEO_SPACE_URL`.
4. Set the matching API name (often `/predict`, but check the Space).
5. Set the JSON argument array to match the Space's API inputs. For example, `["$prompt"]` for a one-prompt endpoint, or `["$prompt","$duration"]` for a two-input endpoint.
6. For private Spaces only, put your own Hugging Face access token in server-side `HF_TOKEN`. Never put tokens in React/browser code or commit them to GitHub.

Supported placeholders: `$prompt`, `$style`, `$duration`, `$lyrics`, `$title`, `$mode`. The first returned downloadable file is saved to the app's project library. Each Space can have a different API schema; match its documented input order and output type. The adapter expects a file output (audio or video), not just text.

Example server environment:
```env
MUSIC_SPACE_URL=facebook/MusicGen
MUSIC_SPACE_API=auto
MUSIC_SPACE_ARGS_JSON=["$prompt"]
VIDEO_SPACE_URL=FrameAI4687/Omni-Video-Factory
VIDEO_SPACE_API=auto
VIDEO_SPACE_ARGS_JSON=["$prompt"]
MUSIC_FALLBACK_SPACES=
HF_TOKEN=
```
Replace the example URLs and endpoint names with actual Spaces you are permitted to use. Do not guess endpoint names.

## Other HTTP model endpoints

Alternatively configure `MUSICGEN_URL`, `VOCAL_URL`, `VIDEO_URL`, and `BEAT_URL`. These endpoints must accept JSON POST `{prompt, style, duration, lyrics, title, mode}` and return raw media bytes with a suitable Content-Type.

## Build and run

Node.js 20+: `npm install`, then `npm run build`. The Vite build writes the React studio into `static/`.

Python 3.11+:
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app:app --host 0.0.0.0 --port 8000
``
Open http://localhost:8000. Set model environment variables in the hosting provider's secret/environment settings before starting the server.

## Android

Deploy the web app on HTTPS, open it in Chrome and select Install app / Add to Home screen. The FastAPI backend and model calls need a server host; GitHub Pages alone only hosts static files.

## Production safety

Add authentication, quotas, rate limits, upload limits and HTTPS before exposing generation endpoints publicly. Do not expose private tokens in browser JavaScript or commit them to GitHub. Review each Space's license, usage terms, privacy policy and output restrictions.


## 90-second video mode

The Video Lab includes a 90-second option. The backend requests five 20-second segments sequentially, then uses FFmpeg to join and trim them into one MP4. Each segment prompt adds a different shot direction while asking the model to keep the same visual style and subjects.

To enable it, configure `VIDEO_SPACE_URL`, `VIDEO_SPACE_API`, and
`VIDEO_SPACE_ARGS_JSON` for a **running** Gradio video Space whose API returns a
downloadable video file. The scene prompt placeholder is `$scene_prompt`; duration
is passed as `$duration`. The API argument order must match that Space's
"Use via API" documentation. Do not use a Space that is paused or showing a runtime error.

Free ZeroGPU usage is limited and queued. Nine scenes may exceed a free account's
daily GPU allowance, so a 90-second export is not guaranteed to finish in one day.
The integration is configured to discover the current provider API at runtime, but successful generation still depends on the Space being online and accepting requests. It must be smoke-tested from the running app.


## Provider failover

Music and video can each use an optional comma-separated list of alternate public Spaces (`MUSIC_FALLBACK_SPACES` and `VIDEO_FALLBACK_SPACES`). Failover is attempted only for provider outages/runtime errors. A quota response stops the request; the app does not rotate providers to bypass usage limits.

## Video provider failover

Video generation now tries the primary provider first, then any providers listed in
`VIDEO_FALLBACK_SPACES`, and finally the custom `VIDEO_URL` endpoint. This failover
is for temporary outages, paused Spaces, and runtime failures. Configure only
alternate Spaces whose current Gradio API schema is compatible with the app's
automatic parameter mapping.

**Usage quotas are respected:** if a provider reports a ZeroGPU or rate limit, the
job stops with a clear message rather than switching accounts/providers to get
around that limit. Wait for the quota to reset, or configure a separately authorized
provider with its own permitted quota. The app does not guarantee uninterrupted
free generation because public GPU demos can queue, pause, or change their APIs.


## Run in GitHub Codespaces

This repository includes a Codespaces development container in `.devcontainer/`.

1. Open the repository: https://github.com/Drock21x/D-rockin
2. Select **Code → Codespaces → Create codespace on main**. If Codespaces is unavailable or the account's free allowance is exhausted, GitHub may ask the account owner to review billing or usage.
3. Wait for the first setup to install Python and Node dependencies. The startup script launches the FastAPI backend on port 8000 and Vite on port 5173.
4. In the **Ports** panel, open port **5173** to use the studio. Port 8000 is the backend API and is kept private by default.
5. The Music and Video labs will only generate media after compatible provider endpoints are configured in the Codespace environment. No API keys are included in this repository. Do not commit tokens or put them in frontend code.

To inspect startup logs, use the terminal:
```bash
tail -f .codespaces-logs/api.log
tail -f .codespaces-logs/web.log
```

Stop the Codespace when finished to avoid using more of its included compute allowance. Codespaces is a development/testing environment, not permanent hosting. Its usage limits and availability depend on the GitHub account's current plan and policy.
