# Sense HAT API (Raspberry Pi)

Servidor HTTP para controlar la matriz LED del Sense HAT desde Python o `curl`.

> La interfaz web y el WebSocket se eliminaron. Todo se hace mediante peticiones HTTP.

Documentación completa: [`docs.md`](./docs.md).

## Requisitos

- Raspberry Pi con Sense HAT.
- Python 3 y el paquete `sense-hat` del sistema.
- Sin dependencias `pip`.

Comprobación:

```bash
cd /home/pi/Documents/websocketpi
./venv/bin/python -c "import sense_hat; print('sense_hat OK')"
```

## Arrancar

```bash
cd /home/pi/Documents/websocketpi
./venv/bin/python server.py
```

Escucha en `0.0.0.0:8765` y imprime la IP de red:

```text
API HTTP disponible en http://10.18.99.12:8765 (escuchando en 0.0.0.0:8765)
```

Para parar: `Ctrl+C`.

## Control desde Python

```bash
./venv/bin/python send.py "Hola mundo"
./venv/bin/python send.py message "Hola" --color rojo --speed 0.05
./venv/bin/python send.py clear
./venv/bin/python send.py rotation 180
./venv/bin/python send.py brightness low
./venv/bin/python send.py status
```

Desde otro equipo de la red:

```bash
./venv/bin/python send.py "Hola" --host 10.18.99.12 --color azul --speed 0.03
```

## API HTTP

| Método | Ruta | Descripción |
| --- | --- | --- |
| `POST` | `/api/message` | Mostrar mensaje. Alias: `/message`. |
| `POST` | `/api/clear` | Apagar la matriz LED. |
| `POST` | `/api/rotation` | Girar la matriz. |
| `POST` | `/api/brightness` | Brillo normal o reducido. |
| `GET` | `/health` | Estado del servidor. |

### Mensaje

```bash
curl -X POST http://localhost:8765/api/message \
  -H 'Content-Type: application/json' \
  -d '{"text":"Hola","color":"azul","speed":0.05}'
```

Acepta `text`/`texto`, `color`/`colour` y `speed`/`velocidad`. El color puede ser un nombre en español/inglés, `#rrggbb` o `[255,0,0]`. La velocidad va de `0.01` a `1.0` (menor = más rápido). El texto para el LED se normaliza a ASCII y se limita a 100 caracteres.

Respuesta:

```json
{"ok": true, "message": "Hola", "queued": true, "pending": 0}
```

### Limpiar

```bash
curl -X POST http://localhost:8765/api/clear
```

### Rotación

```bash
curl -X POST http://localhost:8765/api/rotation \
  -H 'Content-Type: application/json' \
  -d '{"rotation":180}'
```

Valores: `0`, `90`, `180`, `270`. Por defecto se usa `180` porque la matriz está montada al revés.

### Brillo

```bash
curl -X POST http://localhost:8765/api/brightness \
  -H 'Content-Type: application/json' \
  -d '{"low_light":true}'
```

### Estado

```bash
curl http://localhost:8765/health
```

```json
{"ok": true, "last_message": "Hola", "pending": 0, "rotation": 180, "low_light": false}
```

## Configuración

Variables de entorno al arrancar `server.py`:

| Variable | Por defecto | Descripción |
| --- | --- | --- |
| `API_HOST` | `0.0.0.0` | Interfaz de escucha. |
| `API_PORT` | `8765` | Puerto HTTP. |
| `API_TOKEN` | vacío | Si se define, exige `Authorization: Bearer <token>`. |
| `SENSE_HAT_ROTATION` | `180` | Rotación inicial del LED. |
| `LED_QUEUE_SIZE` | `100` | Comandos pendientes máximos. |

Ejemplo con token:

```bash
API_TOKEN=secreto ./venv/bin/python server.py
./venv/bin/python send.py "Hola" --token secreto
```

## Notas rápidas

- Si el puerto `8765` está ocupado por un servidor antiguo: `ss -ltnp | grep 8765`.
- Los comandos se encolan; si la cola se llena, se descarta el más antiguo.
- `sense.show_message()` corre en un hilo, por lo que no bloquea la API.
- Para arrancar automáticamente al encender la Pi, consulta el ejemplo de `systemd` en [`docs.md`](./docs.md).
