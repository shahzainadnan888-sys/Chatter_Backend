# Chatter Backend

Production-ready FastAPI backend for the Chatter desktop messaging application.

## Stack

- FastAPI + Python 3.13+
- PostgreSQL (Neon) via SQLAlchemy 2.0 async
- Alembic migrations
- Redis (Upstash) for OTP, presence, rate limiting, sessions
- JWT access + refresh tokens with rotation
- Redis-backed local development OTP verification
- Cloudinary for media
- Groq for AI features
- WebSockets for realtime chat, presence, typing, calls

## Quick start

```bash
# Install dependencies
uv sync

# Configure environment
cp .env.example .env
# Fill in Neon, Upstash, Cloudinary, Groq, and JWT secrets

# Run migrations
uv run alembic upgrade head

# Start API
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- Docs: http://localhost:8000/docs
- Health: http://localhost:8000/health
- Ready: http://localhost:8000/ready

## Auth flow

1. `POST /api/v1/auth/signup` — email + password + username → local OTP in response
2. `POST /api/v1/auth/verify-email` — verify OTP → account created + JWT pair
3. `POST /api/v1/auth/login` — email + password → JWT pair
4. `POST /api/v1/auth/refresh` — rotate refresh token

Usernames are globally unique (`@username`), 3–30 chars, letters/numbers/`_`/`.`, with reserved-name checks.

## WebSockets

Authenticate with `?token=<access_token>`:

- `/ws/chat/{chat_id}`
- `/ws/presence`
- `/ws/typing`
- `/ws/recording`
- `/ws/notifications`
- `/ws/calls`
- `/ws/group/{group_id}`

## Project layout

Feature modules under `app/` each include `router`, `schemas`, `models`, `services`, `repository`, and `dependencies`.
