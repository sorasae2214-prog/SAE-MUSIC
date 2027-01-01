# ACE-Step connection for SAE MUSIC

## Important distinction

The public Hugging Face Space at https://huggingface.co/spaces/ACE-Music/Ace-Step-v1.5 is a Gradio Playground. Its **Use via API** endpoints are Gradio function endpoints; the Playground URL is not automatically a standalone ACE-Step REST API base URL.

The SAE MUSIC backend integration in `main.py` expects the official ACE-Step REST/API server interface:
- `GET /health`
- `POST /release_task`
- `POST /query_result`
- `GET /v1/audio?path=...`

These routes are registered by the ACE-Step API server source. Run the ACE-Step 1.5 API server on a GPU-capable host (or another host that can keep the model loaded), then point SAE MUSIC at that server.

## Render environment variables

Set these on the **sae-music-api** Render service:

- `ACE_STEP_URL`: Base URL of the running ACE-Step API server, without a trailing slash. Example: `https://your-ace-step-api.example.com`.
- `ACE_STEP_API_KEY`: Optional API key configured on the ACE-Step server. Keep it private; never put it in the Android app or a public repository.

Do not set `ACE_STEP_URL` to the Hugging Face Space page URL unless that Space explicitly exposes the same REST routes above.

## Verify the connection

1. Open `https://YOUR-SAE-MUSIC-API.onrender.com/health`.
2. Confirm `engine_status` is `online` and `song_engine` is `true`.
3. Submit a song from the app.
4. The backend queues the job, polls ACE-Step, and proxies the resulting audio file to the app.

If the health response says `not_configured`, set `ACE_STEP_URL`. If it says `unreachable`, check that the GPU API server is running and that its URL/key are correct.

## Current limitation

A free Hugging Face Space may sleep, restart, queue users, or change its Gradio endpoint contract. A persistent GPU REST server is the reliable production connection for SAE MUSIC. This repository change does not provision or pay for a GPU host, and it does not claim that music generation is live until the health check reports `online`.
