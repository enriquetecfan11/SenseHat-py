#!/usr/bin/env python3
"""Controla el Sense HAT mediante la API HTTP del servidor."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_HOST = "localhost"
DEFAULT_PORT = 8765
DEFAULT_COLOR = "blanco"
DEFAULT_SPEED = 0.1

COMMANDS = ("message", "msg", "clear", "rotation", "brightness", "status", "health")


def parse_color(value):
    """Convierte 'R,G,B' en una lista para el servidor."""
    parts = [part.strip() for part in value.split(",")]
    if len(parts) == 3:
        try:
            return [int(part) for part in parts]
        except ValueError:
            pass
    return value


def request(method, path, payload, host, port, token):
    """Hace una peticion a la API y devuelve la respuesta JSON."""
    url = "http://" + host + ":" + str(port) + path
    data = None
    headers = {}

    if isinstance(payload, str):
        data = payload.encode("utf-8")
        headers["Content-Type"] = "text/plain; charset=utf-8"
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    if token:
        headers["Authorization"] = "Bearer " + token

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error", body)
        except json.JSONDecodeError:
            detail = body
        raise RuntimeError("HTTP " + str(exc.code) + ": " + str(detail)) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError("No se pudo conectar a " + url + ": " + str(exc.reason)) from exc


def add_connection_options(parser, suppress=False):
    """Opciones de conexion validas antes o despues del subcomando."""
    host_default = argparse.SUPPRESS if suppress else DEFAULT_HOST
    port_default = argparse.SUPPRESS if suppress else DEFAULT_PORT
    token_default = argparse.SUPPRESS if suppress else os.environ.get("API_TOKEN", "")

    parser.add_argument(
        "--host",
        default=host_default,
        help="Host de la API (por defecto: localhost)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=port_default,
        help="Puerto de la API (por defecto: 8765)",
    )
    parser.add_argument(
        "--token",
        default=token_default,
        help="Token Bearer si la API esta protegida",
    )


def build_parser():
    parser = argparse.ArgumentParser(
        description="Controla el Sense HAT mediante la API HTTP del servidor.",
        epilog=(
            "Ejemplos:\n"
            '  python send.py "Hola mundo"\n'
            '  python send.py message "Hola" --color rojo --speed 0.05\n'
            "  python send.py clear\n"
            "  python send.py rotation 180\n"
            "  python send.py brightness low\n"
            "  python send.py status"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_connection_options(parser)

    sub = parser.add_subparsers(dest="command")

    msg = sub.add_parser("message", aliases=["msg"], help="Mostrar un mensaje")
    add_connection_options(msg, suppress=True)
    msg.add_argument("texto", nargs="+", help="Texto a mostrar")
    msg.add_argument(
        "-c", "--color", default=DEFAULT_COLOR,
        help="Color: nombre, #rrggbb o R,G,B (por defecto: blanco)",
    )
    msg.add_argument(
        "-s", "--speed", type=float, default=DEFAULT_SPEED,
        help="Velocidad entre 0.01 y 1.0 (menor = mas rapido)",
    )
    msg.add_argument(
        "--plain", action="store_true",
        help="Enviar texto plano en vez de JSON",
    )

    clear = sub.add_parser("clear", help="Apagar la matriz LED")
    add_connection_options(clear, suppress=True)

    rotation = sub.add_parser("rotation", help="Girar la matriz LED")
    add_connection_options(rotation, suppress=True)
    rotation.add_argument("degrees", type=int, choices=(0, 90, 180, 270))

    brightness = sub.add_parser("brightness", help="Cambiar el brillo")
    add_connection_options(brightness, suppress=True)
    brightness.add_argument("mode", choices=("low", "normal"))

    status = sub.add_parser("status", aliases=["health"], help="Consultar el estado")
    add_connection_options(status, suppress=True)

    return parser


def main():
    argv = sys.argv[1:]
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        argv.insert(0, "message")

    args = build_parser().parse_args(argv)

    try:
        if args.command in ("message", "msg"):
            text = " ".join(args.texto).strip()
            if not text:
                print("Error: escribe un mensaje.", file=sys.stderr)
                return 2

            if args.plain:
                payload = text
            else:
                payload = {
                    "text": text,
                    "color": parse_color(args.color),
                    "speed": args.speed,
                }
            result = request(
                "POST", "/api/message", payload, args.host, args.port, args.token
            )
            print("Enviado al Sense HAT: " + result.get("message", text))
            return 0

        if args.command == "clear":
            result = request("POST", "/api/clear", {}, args.host, args.port, args.token)
            print("Pantalla LED limpiada" if result.get("ok") else "No se pudo limpiar")
            return 0

        if args.command == "rotation":
            result = request(
                "POST", "/api/rotation",
                {"rotation": args.degrees},
                args.host, args.port, args.token,
            )
            print("Rotacion: " + str(result.get("rotation", args.degrees)))
            return 0

        if args.command == "brightness":
            low_light = args.mode == "low"
            result = request(
                "POST", "/api/brightness",
                {"low_light": low_light},
                args.host, args.port, args.token,
            )
            print("Brillo reducido: " + str(result.get("low_light", low_light)))
            return 0

        if args.command in ("status", "health"):
            result = request("GET", "/health", None, args.host, args.port, args.token)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        build_parser().print_help()
        return 2

    except RuntimeError as exc:
        print("Error: " + str(exc), file=sys.stderr)
        print(
            "Comprueba que el servidor este arrancado: python server.py",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
