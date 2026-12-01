# Documentación del servidor del Sense HAT

## 1. Resumen

Este proyecto expone una **API HTTP** en una Raspberry Pi para controlar la matriz LED del Sense HAT desde Python o desde `curl`.

Ya no hay interfaz web ni servidor WebSocket. Todo se hace mediante peticiones HTTP, principalmente `POST`.

Flujo básico:

```text
Python / curl  ->  API HTTP (puerto 8765)  ->  cola asyncio  ->  hilo worker  ->  Sense HAT
```

El servidor recibe mensajes y comandos, los normaliza, los encola y los ejecuta en un hilo secundario para no bloquear la API.

---

## 2. Estructura de archivos

| Archivo | Descripción |
| --- | --- |
| `server.py` | Servidor HTTP, cola de comandos y salida al Sense HAT. |
| `send.py` | Cliente de línea de comandos que usa la API HTTP. |
| `README.md` | Guía corta de uso. |
| `AGENTS.md` | Notas técnicas para agentes/herramientas de desarrollo. |
| `docs.md` | Esta documentación completa. |
| `requirements.txt` | Sin dependencias pip; usa solo la biblioteca estándar y `sense_hat` del sistema. |
| `req_utf8.txt` | Fichero vacío heredado, no se usa. |
| `sensehat.png` | Imagen del Sense HAT usada antiguamente por la web. |

---

## 3. Requisitos

- Raspberry Pi con Sense HAT.
- Raspberry Pi OS con el paquete `sense-hat` instalado (viene en el sistema).
- Python 3.
- No hay dependencias `pip` necesarias.

El repositorio incluye un `venv/`, pero el código solo usa módulos estándar más `sense_hat`.

Comprobación rápida:

```bash
cd /home/pi/Documents/websocketpi
./venv/bin/python -c "import sense_hat; print('sense_hat OK')"
./venv/bin/python -m py_compile server.py send.py
```

---

## 4. Arrancar el servidor

```bash
cd /home/pi/Documents/websocketpi
./venv/bin/python server.py
```

Al arrancar verás algo como:

```text
Servidor de la API del Sense HAT listo
Cola LED creada (maxsize=100)
API HTTP disponible en http://10.18.99.12:8765 (escuchando en 0.0.0.0:8765)
```

El servidor escucha en todas las interfaces de red, por defecto en el puerto `8765`.

Para pararlo: `Ctrl+C`.

---

## 5. API HTTP

### 5.1. Notas generales

- Base por defecto: `http://localhost:8765`.
- Desde otro equipo: `http://<IP-DE-LA-RASPBERRY>:8765`.
- Si `API_TOKEN` está configurado, **todas** las peticiones (incluido `/health`) necesitan:

```text
Authorization: Bearer <token>
```

- El cuerpo máximo permitido es de **8192 bytes**.
- Respuestas son siempre JSON.

Códigos de respuesta habituales:

| Código | Significado |
| --- | --- |
| `200` | Petición aceptada. |
| `400` | JSON inválido o parámetros incorrectos. |
| `401` | Falta el token Bearer o es incorrecto. |
| `404` | Ruta no encontrada. |
| `500` | Error interno del servidor. |
| `503` | La cola del LED está llena y no se pudo encolar. |

---

### 5.2. `POST /api/message`

Muestra un mensaje en la matriz LED. Alias: `POST /message`.

Cuerpo JSON admitido:

| Campo | Alias | Tipo | Por defecto | Descripción |
| --- | --- | --- | --- | --- |
| `text` | `texto` | string | obligatorio | Texto a mostrar. |
| `color` | `colour` | string/lista | blanco | Color del texto. |
| `speed` | `velocidad` | número | `0.1` | Retardo entre columnas. |

Ejemplo:

```bash
curl -X POST http://localhost:8765/api/message \
  -H 'Content-Type: application/json' \
  -d '{"text":"Hola desde la API","color":"azul","speed":0.05}'
```

Respuesta:

```json
{
  "ok": true,
  "message": "Hola desde la API",
  "queued": true,
  "pending": 0
}
```

- `message` es el texto original, sin normalizar.
- `queued` indica si se encoló para el LED.
- `pending` es el número de comandos esperando en la cola en ese momento.

#### Colores

Se aceptan:

- Nombres en español o inglés:

```text
red/rojo, green/verde, blue/azul, white/blanco, black/negro,
yellow/amarillo, orange/naranja, purple/morado/violeta,
cyan/cian, magenta, pink/rosa
```

- Hexadecimal: `"#ff0000"`.
- Lista RGB: `[255, 0, 0]`.

Si el color no es válido, se usa blanco `(255, 255, 255)`.

#### Velocidad

`speed` es el retardo entre columnas del scroll:

- `0.01` = muy rápido.
- `0.1` = valor por defecto.
- `1.0` = muy lento.

Fuera de ese rango se limita a `0.01..1.0`.

Un mensaje de 100 caracteres con `speed=0.1` puede tardar bastante; usa velocidades pequeñas para pruebas.

#### Normalización del texto

El texto que se envía al LED se transforma así:

1. `¿` → `?`, `¡` → `!`.
2. Saltos de línea y tabuladores → espacio.
3. Se quitan acentos mediante `NFKD`.
4. La `ñ` se convierte en `n`.
5. Se descartan caracteres no ASCII (por ejemplo, emojis).
6. Se recorta a **100 caracteres**.

Ejemplo:

```text
Entrada: "¡Niño! ¿Cómo estás? 🐱"
LED:     "!Nino! Como estas? "
```

El texto conservado en `LAST_MESSAGE` y en la respuesta `message` es el original; solo se normaliza la versión para el LED.

#### Texto plano

También puedes enviar el cuerpo directamente como texto:

```bash
curl -X POST http://localhost:8765/api/message \
  -H 'Content-Type: text/plain' \
  --data-binary 'Hola sin JSON'
```

Se usa blanco y velocidad por defecto.

Un JSON que no sea un objeto (por ejemplo `"hola"`, `123` o `[1,2]`) se trata como texto plano.

Un JSON objeto sin `text`/`texto` devuelve `400`.

---

### 5.3. `POST /api/clear`

Apaga la matriz LED. No necesita cuerpo.

```bash
curl -X POST http://localhost:8765/api/clear
```

Respuesta:

```json
{"ok": true, "action": "clear"}
```

---

### 5.4. `POST /api/rotation`

Gira la matriz LED. Cuerpo JSON:

```json
{"rotation": 180}
```

También admite `degrees` como alias. Valores permitidos: `0`, `90`, `180`, `270`.

```bash
curl -X POST http://localhost:8765/api/rotation \
  -H 'Content-Type: application/json' \
  -d '{"rotation": 180}'
```

Respuesta:

```json
{"ok": true, "action": "rotation", "rotation": 180}
```

La rotación inicial es `180` porque la matriz está montada al revés. Se puede cambiar al arrancar con `SENSE_HAT_ROTATION`.

---

### 5.5. `POST /api/brightness`

Cambia el brillo reducido del Sense HAT. Cuerpo JSON:

```json
{"low_light": true}
```

También admite `low` como alias y valores booleanos en texto (`"true"`, `"false"`, `"low"`, `"normal"`).

```bash
curl -X POST http://localhost:8765/api/brightness \
  -H 'Content-Type: application/json' \
  -d '{"low_light": true}'
```

Respuesta:

```json
{"ok": true, "action": "brightness", "low_light": true}
```

- `true`: brillo reducido.
- `false`: gamma normal.

---

### 5.6. `GET /health`

Devuelve el estado del servidor.

```bash
curl http://localhost:8765/health
```

Respuesta de ejemplo:

```json
{
  "ok": true,
  "last_message": "Hola desde la API",
  "pending": 0,
  "rotation": 180,
  "low_light": false
}
```

- `last_message`: último texto recibido, sin normalizar.
- `pending`: comandos esperando en la cola.
- `rotation`: última rotación aplicada.
- `low_light`: último estado de brillo aplicado por la API.

---

## 6. Cliente Python `send.py`

`send.py` es un envoltorio de la API HTTP. No necesita `websockets`.

### 6.1. Forma más corta

Si el primer argumento no es un comando conocido, se interpreta como mensaje:

```bash
./venv/bin/python send.py "Hola mundo"
./venv/bin/python send.py "Hola" --color rojo --speed 0.05
```

### 6.2. Comandos explícitos

```bash
./venv/bin/python send.py message "Hola" --color verde --speed 0.02
./venv/bin/python send.py clear
./venv/bin/python send.py rotation 180
./venv/bin/python send.py brightness low
./venv/bin/python send.py brightness normal
./venv/bin/python send.py status
```

Alias disponibles:

- `msg` = `message`.
- `health` = `status`.

### 6.3. Opciones globales

| Opción | Por defecto | Descripción |
| --- | --- | --- |
| `--host` | `localhost` | Host de la API. |
| `--port` | `8765` | Puerto de la API. |
| `--token` | variable `API_TOKEN` | Token Bearer. |

Se pueden poner antes o después del subcomando:

```bash
./venv/bin/python send.py "Hola" --host 192.168.1.50 --port 8765
./venv/bin/python send.py --host 192.168.1.50 status
```

### 6.4. Texto plano desde Python

```bash
./venv/bin/python send.py "Hola sin JSON" --plain
```

### 6.5. Token

```bash
export API_TOKEN=secreto
./venv/bin/python send.py "Hola"
```

O explícitamente:

```bash
./venv/bin/python send.py "Hola" --token secreto
```

### 6.6. Códigos de salida

| Código | Significado |
| --- | --- |
| `0` | Correcto. |
| `1` | Error de conexión o respuesta HTTP de error. |
| `2` | Uso incorrecto, por ejemplo mensaje vacío. |

---

## 7. Configuración

Todas las opciones se pasan como variables de entorno al arrancar `server.py`.

| Variable | Por defecto | Descripción |
| --- | --- | --- |
| `API_HOST` | `0.0.0.0` | Interfaz donde escucha la API. |
| `API_PORT` | `8765` | Puerto HTTP. |
| `API_TOKEN` | vacío | Si se define, exige `Authorization: Bearer <token>`. |
| `SENSE_HAT_ROTATION` | `180` | Rotación inicial del LED: `0`, `90`, `180`, `270`. |
| `LED_QUEUE_SIZE` | `100` | Número máximo de comandos pendientes. |

Ejemplo:

```bash
API_HOST=0.0.0.0 \
API_PORT=8765 \
API_TOKEN=secreto \
SENSE_HAT_ROTATION=180 \
LED_QUEUE_SIZE=50 \
./venv/bin/python server.py
```

Valores no válidos de rotación se sustituyen por `180`.

---

## 8. Arquitectura y comportamiento

### 8.1. Cola de comandos

Los comandos se guardan en un `asyncio.Queue`.

Tamaño máximo: `LED_QUEUE_SIZE` (100 por defecto).

Cuando la cola está llena, el servidor **descarta el comando más antiguo** y encola el nuevo. Así la API nunca se bloquea esperando a que el LED termine.

Cada comando puede ser:

```python
{"type": "message", "text": "...", "color": (...), "speed": 0.1}
{"type": "clear"}
{"type": "rotation", "rotation": 180}
{"type": "low_light", "value": True}
```

### 8.2. Hilos

- El **event loop de asyncio** recibe peticiones HTTP y gestiona la cola.
- El servidor HTTP es un `ThreadingHTTPServer` que corre en un hilo daemon.
- Desde ese hilo se encola con `asyncio.run_coroutine_threadsafe(...)`.
- El **worker** del LED ejecuta cada comando con `asyncio.to_thread(...)`.

Por tanto, `sense.show_message()` puede tardar todo lo que quiera sin bloquear la API.

### 8.3. Consola

La consola imprime:

- Arranque y IP de red.
- Cada petición HTTP.
- Mensaje recibido y versión normalizada para el LED.
- Color y velocidad usados.
- Comando que empieza y termina.
- Comandos pendientes en la cola.
- Errores del Sense HAT con traza completa.

### 8.4. Seguridad

Con `API_TOKEN` vacío, cualquiera en la red local puede enviar comandos.

Con `API_TOKEN` definido:

```bash
API_TOKEN=secreto ./venv/bin/python server.py
```

Las peticiones deben incluir el cabecero `Authorization: Bearer secreto`.

Esto no es TLS: el tráfico va en texto plano dentro de la red local. Para exponerlo a Internet, usa un proxy inverso con HTTPS o un túnel seguro.

---

## 9. Ejemplos completos

### Enviar un mensaje corto y rápido

```bash
curl -X POST http://localhost:8765/api/message \
  -H 'Content-Type: application/json' \
  -d '{"text":"HOLA","color":"rojo","speed":0.02}'
```

### Enviar desde otro equipo de la red

```bash
./venv/bin/python send.py "Hola desde el móvil" \
  --host 10.18.99.12 \
  --color azul \
  --speed 0.03
```

### Limpiar y dejar la pantalla apagada

```bash
./venv/bin/python send.py clear
```

### Girar la matriz si cambia la montura

```bash
./venv/bin/python send.py rotation 0
```

### Consultar estado

```bash
./venv/bin/python send.py status
```

### Proteger el acceso

Servidor:

```bash
API_TOKEN=mi-clave ./venv/bin/python server.py
```

Cliente:

```bash
./venv/bin/python send.py "Mensaje privado" --token mi-clave
```

---

## 10. Resolución de problemas

### El servidor no arranca

Comprueba que `sense_hat` esté disponible:

```bash
./venv/bin/python -c "import sense_hat; print('OK')"
```

El objeto `SenseHat()` se crea al importar `server.py`, así que sin librería o sin hardware el servidor fallará.

### El puerto 8765 está ocupado

Puede quedar un servidor antiguo de WebSocket:

```bash
ss -ltnp | grep 8765
```

Mata el proceso antiguo o cambia el puerto:

```bash
API_PORT=8766 ./venv/bin/python server.py
```

### No conecta desde otro equipo

1. Obtén la IP de la Pi:

```bash
hostname -I
```

2. Comprueba que escucha en `0.0.0.0`:

```bash
ss -ltnp | grep 8765
```

3. Si usas firewall:

```bash
sudo ufw allow 8765/tcp
```

### Da error 401

La API tiene `API_TOKEN` configurado. Añade el cabecero:

```bash
curl -H 'Authorization: Bearer mi-clave' http://localhost:8765/health
```

O usa `send.py --token mi-clave`.

### El LED no muestra nada

- Comprueba `/health`: si `pending` crece, los comandos se están encolando.
- Prueba un mensaje corto y rápido: `send.py "OK" --speed 0.01`.
- Comprueba permisos del framebuffer del Sense HAT:

```bash
ls -l /dev/fb0
groups
```

El usuario debe pertenecer al grupo `video`.

- Si el texto sale al revés, ajusta la rotación.

### Los caracteres raros desaparecen

Es normal: el LED solo muestra ASCII. Acentos, `ñ` y emojis se transforman o descartan según la regla de normalización.

---

## 11. Extra: arrancar como servicio (opcional)

Esto **no está incluido** en el repositorio, pero es útil para que el servidor arranque solo.

Crear `/etc/systemd/system/sensehat-api.service`:

```ini
[Unit]
Description=API HTTP para Sense HAT
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/Documents/websocketpi
ExecStart=/home/pi/Documents/websocketpi/venv/bin/python server.py
Restart=always
RestartSec=5
Environment=API_HOST=0.0.0.0
Environment=API_PORT=8765
Environment=SENSE_HAT_ROTATION=180

[Install]
WantedBy=multi-user.target
```

Activar:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sensehat-api
sudo systemctl status sensehat-api
```

Ver logs:

```bash
journalctl -u sensehat-api -f
```

---

## 12. Historial de cambios relevante

- Se eliminó la interfaz web (`index.html`, `styles.css`).
- Se eliminó el servidor WebSocket y la dependencia `websockets`.
- Se eliminó `aiobotocore` por no usarse.
- Se añadió una API HTTP con `POST` para mensajes, limpieza, rotación y brillo.
- Se añadió autenticación opcional mediante token Bearer.
- Se añadió rotación inicial de 180° para la matriz montada al revés.
- Se añadió un cliente Python `send.py` basado en HTTP.
