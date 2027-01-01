# SAE MUSIC

SAE MUSIC is an Android client and FastAPI backend for Persian/English lyric writing and AI music generation.

## Backend deployment (Render)

The Render service uses `backend/` as its root directory. Configure these environment variables in the Render dashboard:

- `ACE_STEP_URL`: Base URL of a running ACE-Step API server, without a trailing slash (required for music generation).
- `ACE_STEP_API_KEY`: Optional API key for that ACE-Step server. Keep it in Render Environment Variables; never place it in the Android app or source control.
- `GEMINI_API_KEY`: Optional key for AI lyric writing.
- `OPENROUTER_API_KEY`: Optional alternative lyric-writing provider.
- `OPENROUTER_MODEL`: Optional model name.

The backend does not host the GPU model itself. A reachable ACE-Step GPU/API server is required. The free Render web service is only the SAE MUSIC API gateway and cannot be treated as the ACE-Step GPU.

## API

- `GET /health`: backend and ACE-Step connectivity status.
- `GET /api/v1/quota`: remaining daily free usage (5 requests per installation).
- `POST /api/v1/songwriting/generate`: generate lyrics.
- `POST /api/v1/songs`: submit a full song to ACE-Step.
- `GET /api/v1/songs/{task_id}/status`: poll task status.
- `GET /api/v1/songs/{task_id}/result`: retrieve result metadata and app audio URL.
- `GET /api/v1/songs/{task_id}/audio`: proxy the generated audio file.
- Compatibility aliases: `GET /v1/usage` and `POST /v1/music/start`.

Every client request must send a stable `x-client-id` header (12–128 characters). Failed provider submissions refund the reserved daily quota.

## ACE-Step API

The backend uses the ACE-Step native asynchronous API: `POST /release_task`, `POST /query_result`, and `GET /v1/audio?path=...`. It supports MP3/WAV and other formats exposed by the ACE-Step server.

## Important

The Android UI still needs its API client wiring and playback/download controls before this backend can be used end-to-end from the APK. A successful backend deployment alone does not mean the GPU engine is connected or that a playable APK is ready.
