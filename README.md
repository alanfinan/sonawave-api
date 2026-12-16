# SonaWave - Meditation Companion Narration API

A small FastAPI service that turns a meditation script into spoken MP3 audio using the ElevenLabs text-to-speech API. It is the backend for **SonaWave**, a meditation and breathwork app built with React Native, Expo and TypeScript.

**Demo (60 sec):** https://youtube.com/shorts/JS1oFVsJcGg

## How it fits together

```text
SonaWave app (React Native / TypeScript)
        |  POST /narrate  { text, voice, speed ... }
        v
Narration API (Python / FastAPI)
        |  splits long scripts, calls ElevenLabs per chunk, joins the audio
        v
ElevenLabs text-to-speech API
        |
        v
MP3 returned to the app, saved to the device and played with expo-audio
```

## Features

- **One endpoint, meditation-tuned defaults.** `POST /narrate` returns `audio/mpeg`. Defaults favour a calm delivery (stability 0.7, speed 0.9) and can be overridden per request.
- **Long scripts.** Scripts are split on paragraph boundaries (under 2,500 characters per ElevenLabs request) and the audio is joined in order. The `X-Chunks` response header shows how many requests were made.
- **Pauses.** Put `<break time="2.0s" />` in the script text for silence between phrases.
- **Protected by default in production.** Set `SONAWAVE_API_KEY` to require an `X-API-Key` header, since every request spends ElevenLabs credits.
- **Clear failures.** Upstream errors return 502 and network failures return 504, with a readable message instead of a bare 500.
- **Tested.** The test suite mocks ElevenLabs, so it runs without a key or network.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your ElevenLabs key and voice id
export $(grep -v '^#' .env | xargs)
uvicorn app.main:app --reload
```

To reach it from a physical phone on the same Wi-Fi, start it with `--host 0.0.0.0` and use your computer's local IP in the app's `EXPO_PUBLIC_API_URL`.

## Try it

```bash
curl -X POST http://localhost:8000/narrate \
  -H "Content-Type: application/json" \
  -d '{"text": "Settle into your seat. <break time=\"2.0s\" /> Breathe in slowly."}' \
  --output session.mp3
```

| Field              | Default                    | Notes                   |
| ------------------ | -------------------------- | ----------------------- |
| `text`             | required                   | Up to 20,000 characters |
| `voice_id`         | `DEFAULT_VOICE_ID` env var | Any ElevenLabs voice    |
| `model_id`         | `eleven_multilingual_v2`   |                         |
| `stability`        | 0.7                        | 0 to 1                  |
| `similarity_boost` | 0.75                       | 0 to 1                  |
| `speed`            | 0.9                        | 0.7 to 1.2              |

`GET /health` returns `{"status": "ok"}` for load balancer checks.

## Tests

```bash
pytest
```

## Roadmap

- [x] Narration endpoint with chunking, auth and error handling
- [x] Connected to the SonaWave app and playing generated narration on device
- [ ] Deploy to AWS (App Runner or ECS using the included `Dockerfile`, with the ElevenLabs key in Secrets Manager)
- [ ] Cache generated audio by script hash to avoid repeat ElevenLabs calls

## Project layout

```text
app/main.py        API, chunking and ElevenLabs client
tests/test_api.py  endpoint and chunking tests
Dockerfile         container image for deployment
.env.example       required environment variables
```
