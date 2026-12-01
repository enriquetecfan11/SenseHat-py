import asyncio
import json
import logging
import os
import socket
import threading
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

## Configuracion para la Raspberry Pi
from sense_hat import SenseHat

# La matriz LED esta montada al reves: 0, 90, 180 o 270 grados.
try:
    SENSE_HAT_ROTATION = int(os.environ.get("SENSE_HAT_ROTATION", "180"))
except ValueError:
    SENSE_HAT_ROTATION = 180
if SENSE_HAT_ROTATION not in (0, 90, 180, 270):
    SENSE_HAT_ROTATION = 180

sense = SenseHat()
sense.set_rotation(SENSE_HAT_ROTATION)


logging.basicConfig()

MAX_MESSAGE_LENGTH = 100
DEFAULT_COLOR = (255, 255, 255)
DEFAULT_SPEED = 0.1
QUEUE_SIZE = int(os.environ.get("LED_QUEUE_SIZE", "100"))
API_HOST = os.environ.get("API_HOST", "0.0.0.0")
API_PORT = int(os.environ.get("API_PORT", "8765"))
API_TOKEN = os.environ.get("API_TOKEN", "")
MAX_BODY_SIZE = 8192

MESSAGE_QUEUE = None
MAIN_LOOP = None
LAST_MESSAGE = ""
CURRENT_ROTATION = SENSE_HAT_ROTATION
LOW_LIGHT = False

COLOR_NAMES = {
    "red": (255, 0, 0),
    "rojo": (255, 0, 0),
    "green": (0, 255, 0),
    "verde": (0, 255, 0),
    "blue": (0, 0, 255),
    "azul": (0, 0, 255),
    "white": (255, 255, 255),
    "blanco": (255, 255, 255),
    "black": (0, 0, 0),
    "negro": (0, 0, 0),
    "yellow": (255, 255, 0),
    "amarillo": (255, 255, 0),
    "orange": (255, 165, 0),
    "naranja": (255, 165, 0),
    "purple": (128, 0, 128),
    "morado": (128, 0, 128),
    "violeta": (128, 0, 128),
    "cyan": (0, 255, 255),
    "cian": (0, 255, 255),
    "magenta": (255, 0, 255),
    "pink": (255, 192, 203),
    "rosa": (255, 192, 203),
}


def normalize_text(text):
    """Quita acentos y ñ, y limita el texto a MAX_MESSAGE_LENGTH caracteres."""
    text = text.replace("¿", "?").replace("¡", "!")
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    return text[:MAX_MESSAGE_LENGTH]


def parse_color(value):
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            color = tuple(int(component) for component in value)
        except (TypeError, ValueError):
            return DEFAULT_COLOR
        if all(0 <= component <= 255 for component in color):
            return color
        return DEFAULT_COLOR

    if isinstance(value, str):
        name = value.strip().lower()
        if name in COLOR_NAMES:
            return COLOR_NAMES[name]
        if len(name) == 7 and name.startswith("#"):
            try:
                return tuple(int(name[index:index + 2], 16) for index in (1, 3, 5))
            except ValueError:
                return DEFAULT_COLOR

    return DEFAULT_COLOR


def parse_speed(value):
    try:
        speed = float(value)
    except (TypeError, ValueError):
        return DEFAULT_SPEED
    # scroll_speed es el retardo entre columnas: menor valor = más rápido.
    return min(max(speed, 0.01), 1.0)


def parse_message(raw):
    """Devuelve (texto_led, color, velocidad, texto_original) o None si no es válido."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return normalize_text(raw), DEFAULT_COLOR, DEFAULT_SPEED, raw

    if isinstance(data, dict):
        chat_text = data.get("text")
        if not isinstance(chat_text, str):
            chat_text = data.get("texto")
        if not isinstance(chat_text, str):
            return None  # JSON sin texto: se ignora

        color = data.get("color", data.get("colour", DEFAULT_COLOR))
        speed = data.get("speed", data.get("velocidad", DEFAULT_SPEED))
        return (
            normalize_text(chat_text),
            parse_color(color),
            parse_speed(speed),
            chat_text,
        )

    # JSON que no es un objeto (cadena, número, lista): se trata como texto plano.
    return normalize_text(raw), DEFAULT_COLOR, DEFAULT_SPEED, raw


def parse_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on", "low", "bajo")
    if isinstance(value, (int, float)):
        return bool(value)
    return None


def get_local_ip():
    """Devuelve la IP de la Raspberry Pi en la red local."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


async def execute_command(command):
    """Ejecuta una accion del LED en un hilo para no bloquear el bucle principal."""
    global CURRENT_ROTATION, LOW_LIGHT

    kind = command.get("type", "message")

    if kind == "message":
        text = command["text"]
        color = command["color"]
        speed = command["speed"]
        if text:
            print(
                'Mostrando en LED: "' + text + '"'
                + ' | color=' + str(color)
                + ' | velocidad=' + str(speed)
            )
            await asyncio.to_thread(
                sense.show_message,
                text,
                text_colour=color,
                scroll_speed=speed,
            )
            print('Mensaje LED terminado: "' + text + '"')

    elif kind == "clear":
        await asyncio.to_thread(sense.clear)
        print('Pantalla LED limpiada')

    elif kind == "rotation":
        rotation = command["rotation"]
        await asyncio.to_thread(sense.set_rotation, rotation)
        CURRENT_ROTATION = rotation
        print('Rotacion del LED: ' + str(rotation))

    elif kind == "low_light":
        value = command["value"]
        await asyncio.to_thread(setattr, sense, "low_light", value)
        LOW_LIGHT = value
        print('Brillo reducido: ' + str(value))


async def led_worker(queue):
    """Consume la cola de comandos del LED."""
    while True:
        command = await queue.get()
        try:
            await execute_command(command)
        except Exception:
            logging.exception("Error al ejecutar el comando en el Sense HAT")
        finally:
            queue.task_done()
            print('Comandos pendientes en la cola: ' + str(queue.qsize()))


async def enqueue(command):
    """Encola un comando sin bloquear; si la cola esta llena descarta el mas antiguo."""
    try:
        MESSAGE_QUEUE.put_nowait(command)
        return True
    except asyncio.QueueFull:
        try:
            MESSAGE_QUEUE.get_nowait()
            MESSAGE_QUEUE.task_done()
        except asyncio.QueueEmpty:
            pass
        try:
            MESSAGE_QUEUE.put_nowait(command)
            return True
        except asyncio.QueueFull:
            return False


def enqueue_from_thread(command):
    """Permite al servidor HTTP (otro hilo) encolar en el event loop."""
    return asyncio.run_coroutine_threadsafe(enqueue(command), MAIN_LOOP).result(timeout=2)


class APIHandler(BaseHTTPRequestHandler):
    """API HTTP para controlar el Sense HAT mediante peticiones POST/GET."""

    server_version = "SenseHAT-API/1.0"

    def log_message(self, fmt, *args):
        print('HTTP ' + (fmt % args))

    def _authorized(self):
        if not API_TOKEN:
            return True
        return self.headers.get("Authorization") == "Bearer " + API_TOKEN

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > MAX_BODY_SIZE:
            raise ValueError("Cuerpo de la peticion demasiado grande")
        raw = self.rfile.read(length).decode("utf-8", "replace")
        try:
            return raw, json.loads(raw)
        except json.JSONDecodeError:
            return raw, None

    def _path(self):
        return self.path.split("?", 1)[0]

    def do_GET(self):
        if not self._authorized():
            self._send_json(401, {"ok": False, "error": "No autorizado"})
            return

        if self._path() == "/health":
            self._send_json(200, {
                "ok": True,
                "last_message": LAST_MESSAGE,
                "pending": MESSAGE_QUEUE.qsize() if MESSAGE_QUEUE else 0,
                "rotation": CURRENT_ROTATION,
                "low_light": LOW_LIGHT,
            })
            return

        self._send_json(404, {"ok": False, "error": "Ruta no encontrada"})

    def do_POST(self):
        global LAST_MESSAGE

        if not self._authorized():
            self._send_json(401, {"ok": False, "error": "No autorizado"})
            return

        path = self._path()

        try:
            if path in ("/api/message", "/message"):
                raw, _ = self._read_body()
                parsed = parse_message(raw)
                if parsed is None:
                    self._send_json(400, {"ok": False, "error": "El JSON no contiene texto"})
                    return

                display_text, color, speed, chat_text = parsed
                LAST_MESSAGE = chat_text
                queued = False
                if display_text:
                    queued = enqueue_from_thread({
                        "type": "message",
                        "text": display_text,
                        "color": color,
                        "speed": speed,
                    })
                    if not queued:
                        self._send_json(503, {"ok": False, "error": "Cola del LED llena"})
                        return

                print('Mensaje recibido: ' + chat_text)
                print(
                    '  texto LED="' + display_text + '"'
                    + ' | color=' + str(color)
                    + ' | velocidad=' + str(speed)
                )
                self._send_json(200, {
                    "ok": True,
                    "message": chat_text,
                    "queued": queued,
                    "pending": MESSAGE_QUEUE.qsize(),
                })
                return

            if path == "/api/clear":
                queued = enqueue_from_thread({"type": "clear"})
                self._send_json(200 if queued else 503, {
                    "ok": queued,
                    "action": "clear",
                })
                return

            if path == "/api/rotation":
                _, data = self._read_body()
                if not isinstance(data, dict):
                    self._send_json(400, {"ok": False, "error": "Se espera un JSON"})
                    return
                try:
                    rotation = int(data.get("rotation", data.get("degrees")))
                except (TypeError, ValueError):
                    self._send_json(400, {"ok": False, "error": "Rotacion no valida"})
                    return
                if rotation not in (0, 90, 180, 270):
                    self._send_json(400, {
                        "ok": False,
                        "error": "La rotacion debe ser 0, 90, 180 o 270",
                    })
                    return
                queued = enqueue_from_thread({"type": "rotation", "rotation": rotation})
                self._send_json(200 if queued else 503, {
                    "ok": queued,
                    "action": "rotation",
                    "rotation": rotation,
                })
                return

            if path == "/api/brightness":
                _, data = self._read_body()
                if not isinstance(data, dict):
                    self._send_json(400, {"ok": False, "error": "Se espera un JSON"})
                    return
                low_light = parse_bool(data.get("low_light", data.get("low")))
                if low_light is None:
                    self._send_json(400, {
                        "ok": False,
                        "error": "low_light debe ser true o false",
                    })
                    return
                queued = enqueue_from_thread({"type": "low_light", "value": low_light})
                self._send_json(200 if queued else 503, {
                    "ok": queued,
                    "action": "brightness",
                    "low_light": low_light,
                })
                return

            self._send_json(404, {"ok": False, "error": "Ruta no encontrada"})

        except ValueError as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            logging.exception("Error en la API HTTP")
            self._send_json(500, {"ok": False, "error": str(exc)})


async def main():
    global MESSAGE_QUEUE, MAIN_LOOP

    MAIN_LOOP = asyncio.get_running_loop()
    MESSAGE_QUEUE = asyncio.Queue(maxsize=QUEUE_SIZE)
    worker = asyncio.create_task(led_worker(MESSAGE_QUEUE))

    http_server = ThreadingHTTPServer((API_HOST, API_PORT), APIHandler)
    http_thread = threading.Thread(target=http_server.serve_forever, daemon=True)
    http_thread.start()

    print('Cola LED creada (maxsize=' + str(QUEUE_SIZE) + ')')
    print(
        'API HTTP disponible en http://' + get_local_ip() + ':' + str(API_PORT)
        + ' (escuchando en ' + API_HOST + ':' + str(API_PORT) + ')'
    )
    if API_TOKEN:
        print('API protegida con token Bearer')

    try:
        await asyncio.Future()  # run forever
    finally:
        http_server.shutdown()
        http_server.server_close()
        http_thread.join(timeout=2)
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


if __name__ == "__main__":
    print('Servidor de la API del Sense HAT listo')
    asyncio.run(main())
