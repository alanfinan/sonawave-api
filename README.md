# SonaWave Narration API

A small FastAPI service that turns a meditation script into spoken MP3 audio using the ElevenLabs text-to-speech API. It is the backend for the SonaWave app (React Native / TypeScript).

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your ElevenLabs key and voice id
export $(grep -v '^#' .env | xargs)
uvicorn app.main:app --reload
```

## Use it

```bash
curl -X POST http://localhost:8000/narrate \
  -H "Content-Type: application/json" \
  -d '{"text": "Settle into your seat. <break time=\"2.0s\" /> Breathe in slowly."}' \
  --output session.mp3
```

- `POST /narrate` returns `audio/mpeg`. Optional fields: `voice_id`, `model_id`, `stability`, `similarity_boost`, `speed`.
- Long scripts are split on paragraph boundaries (under 2,500 characters per ElevenLabs request) and the audio is joined in order. The `X-Chunks` response header shows how many requests were made.
- Use `<break time="2.0s" />` in the text for meditation pauses.
- Set `SONAWAVE_API_KEY` to require an `X-API-Key` header. Do this before deploying, since each request spends ElevenLabs credits.
- `GET /health` for load balancer checks.

## Tests

```bash
pytest
```

ElevenLabs is mocked in the tests, so no key or network is needed.

## Deploy

The included `Dockerfile` runs on AWS App Runner or ECS. Store `ELEVENLABS_API_KEY` in Secrets Manager or the service's secret settings, never in the image.
