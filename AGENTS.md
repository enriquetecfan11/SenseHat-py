# AGENTS.md

## Project overview
- Small Raspberry Pi HTTP API: Python clients POST commands and the server displays them on a Sense HAT.
- Key files: `server.py` (asyncio event loop, HTTP API, Sense HAT output), `send.py` (CLI client using HTTP POST), `docs.md` (full documentation), `README.md`, `AGENTS.md`, `requirements.txt`.
- The former web UI (`index.html`, `styles.css`) and the WebSocket server were removed. Control is now HTTP/POST only.

## Commands
- Install deps: none from pip (stdlib only); `sense_hat` comes from Raspberry Pi OS. `./venv/bin/pip install -r requirements.txt` is a no-op.
- Run server: `python3 server.py` (or `./venv/bin/python server.py`). It prints `Servidor de la API del Sense HAT listo` and serves HTTP on `0.0.0.0:8765`, accessible from the LAN at `http://<raspberry-pi-ip>:8765`.
- Send a message: `./venv/bin/python send.py "Hola" --color rojo --speed 0.05`.
- Other commands: `./venv/bin/python send.py clear`, `rotation 180`, `brightness low`, `status`.
- Basic syntax check: `python3 -m py_compile server.py send.py`.
- No lint/typecheck/test/CI config is present in the repo; verify changes by running the server and exercising the API.

## Runtime & behavior quirks
- `server.py` imports `sense_hat` and creates `SenseHat()` at module import time; it will fail to start on machines without Sense HAT support/library. The LED matrix is mounted upside down, so rotation defaults to 180° (`SENSE_HAT_ROTATION` env var overrides it with 0/90/180/270).
- `server.py` binds `API_HOST:API_PORT` (`0.0.0.0:8765` by default). `API_TOKEN`, if set, requires `Authorization: Bearer <token>` on every request.
- HTTP endpoints: `POST /api/message` (or `/message`), `POST /api/clear`, `POST /api/rotation`, `POST /api/brightness`, `GET /health`.
- Message protocol: JSON commands use `text`/`texto`, `color`/`colour`, `speed`/`velocidad` (color accepts RGB list, `#rrggbb`, or Spanish/English name; speed is clamped to `0.01..1.0`). Plain text bodies are also accepted with default color/speed. The LED text is normalized to ASCII (accents and `ñ`) and truncated to 100 chars.
- LED commands are queued in an `asyncio.Queue(maxsize=LED_QUEUE_SIZE=100)`. When full, the oldest command is dropped to make room for the newest. Commands are run with `asyncio.to_thread(...)` so they do not block the event loop.
- The HTTP server runs in a daemon thread (`ThreadingHTTPServer`) and enqueues work via `asyncio.run_coroutine_threadsafe`; the asyncio event loop owns the Sense HAT calls.
- `requirements.txt` has no pip dependencies; `aiobotocore` and `websockets` were removed because they are no longer used.
