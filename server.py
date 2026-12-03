"""
Desktop Viewer Server — Gaming Edition with Audio & Friends
Streams Windows desktop + system audio to browsers over WebSocket.
Presets: Gaming / Movie / Work / Custom. Friends list with presence.

Start:
    python server.py

Install:
    py -m pip install -r requirements.txt
"""

import asyncio
import io
import json
import os
import platform
import ssl
import sys
import time
from pathlib import Path

if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from PIL import Image
import mss
import pyautogui
import websockets
from websockets.exceptions import ConnectionClosed

try:
    import soundcard as sc
    AUDIO_AVAILABLE = True
except Exception:
    sc = None
    AUDIO_AVAILABLE = False

# -------------------- Configuration --------------------

HOST = "0.0.0.0"
PORT = 8765
DEFAULT_FPS = 30
DEFAULT_QUALITY = 35
MONITOR = 1

PRESETS = {
    "gaming":  {"label": "Gaming",   "fps": 45, "quality": 18, "game_mode": True,  "audio": True,  "activity": "Gaming"},
    "movie":   {"label": "Movie",    "fps": 30, "quality": 60, "game_mode": False, "audio": True,  "activity": "Watching video"},
    "work":    {"label": "Work",     "fps": 24, "quality": 50, "game_mode": False, "audio": False, "activity": "Working"},
    "custom":  {"label": "Custom",   "fps": 30, "quality": 35, "game_mode": False, "audio": True,  "activity": "Custom"},
}

STATUSES = {"online": "Online", "away": "Away", "busy": "Busy", "dnd": "Do Not Disturb"}

AUDIO_ENABLED_DEFAULT = AUDIO_AVAILABLE
AUDIO_SAMPLE_RATE = 44100
AUDIO_CHANNELS = 2
AUDIO_CHUNK_FRAMES = 512

SSL_ENABLED = True

BASE_DIR = Path(__file__).resolve().parent
SSL_DIRS = (BASE_DIR / "certs", BASE_DIR.parent / "SSL CERTS")
CERT_NAMES = ("localhost.pem", "cert.pem", "server.crt", "certificate.pem", "fullchain.pem")
KEY_NAMES = ("localhost-key.pem", "cert-key.pem", "server.key", "key.pem", "privkey.pem")

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0

# -------------------- Clients / Friends (presence) --------------------

clients = {}          # websocket -> settings dict
clients_meta = {}     # websocket -> {id, username, status, activity, preset, latency, color}
held_keys = {}        # websocket -> set of held keys
next_client_id = 1

AVATAR_COLORS = [
    "#7c83fd", "#00d0ff", "#00d084", "#f0b429", "#e74c3c",
    "#ff6b9d", "#a855f7", "#fb923c", "#34d399", "#60a5fa",
]


def assign_color():
    import random
    return random.choice(AVATAR_COLORS)


def build_friends_list():
    friends = []
    for ws, m in clients_meta.items():
        friends.append({
            "id": m["id"],
            "username": m["username"],
            "status": m["status"],
            "activity": m["activity"],
            "preset": m["preset"],
            "latency": m["latency"],
            "color": m["color"],
        })
    friends.sort(key=lambda f: f["username"].lower())
    return friends


async def broadcast(message_bytes):
    dead = []
    for websocket in list(clients_meta.keys()):
        try:
            await websocket.send(message_bytes)
        except Exception:
            dead.append(websocket)
    for websocket in dead:
        remove_client(websocket)


async def broadcast_friends():
    payload = json.dumps({"type": "friends_list", "friends": build_friends_list()}).encode()
    await broadcast(b"\x02" + payload)


async def broadcast_event(event_type, data):
    payload = json.dumps({"type": event_type, **data}).encode()
    await broadcast(b"\x02" + payload)


def remove_client(websocket):
    m = clients_meta.pop(websocket, None)
    clients.pop(websocket, None)
    held_keys.pop(websocket, None)
    for key in list(held_keys.get(websocket, ())):
        try:
            pyautogui.keyUp(key)
        except Exception:
            pass
    if m:
        print(f"[-] {m['username']} disconnected ({len(clients_meta)} online)")
        asyncio.create_task(broadcast_event("friend_left", {"id": m["id"], "username": m["username"]}))
        asyncio.create_task(broadcast_friends())


def add_client(websocket, username):
    global next_client_id
    cid = next_client_id
    next_client_id += 1
    clients_meta[websocket] = {
        "id": cid,
        "username": username or f"Player{cid}",
        "status": "online",
        "activity": "Connecting",
        "preset": "gaming",
        "latency": 0,
        "color": assign_color(),
    }
    clients[websocket] = {
        "fps": DEFAULT_FPS, "quality": DEFAULT_QUALITY,
        "monitor": MONITOR, "game_mode": False, "audio": AUDIO_ENABLED_DEFAULT,
    }
    held_keys[websocket] = set()
    print(f"[+] {clients_meta[websocket]['username']} connected ({len(clients_meta)} online)")


def update_client_activity(websocket, preset=None, activity=None, status=None):
    m = clients_meta.get(websocket)
    if not m:
        return
    if preset is not None:
        m["preset"] = preset
        p = PRESETS.get(preset, {})
        if activity is None and p.get("activity"):
            m["activity"] = p["activity"]
    if activity is not None:
        m["activity"] = activity
    if status is not None:
        m["status"] = status


# -------------------- Audio capture --------------------

_audio_recorder = None


def init_audio():
    global _audio_recorder
    if not AUDIO_AVAILABLE or sc is None:
        print("[Audio] soundcard not installed — system audio disabled.")
        return False
    try:
        default_speaker = sc.default_speaker()
        mic = sc.get_microphone(default_speaker.id, kind="loopback")
        _audio_recorder = mic.recorder(samplerate=AUDIO_SAMPLE_RATE, channels=AUDIO_CHANNELS)
        _audio_recorder.__enter__()
        print(f"[Audio] Loopback capture ready: {default_speaker.name}")
        return True
    except Exception as error:
        print(f"[Audio] Could not start loopback capture: {error}")
        _audio_recorder = None
        return False


def close_audio():
    global _audio_recorder
    if _audio_recorder is not None:
        try:
            _audio_recorder.__exit__(None, None, None)
        except Exception:
            pass
        _audio_recorder = None


def capture_audio_chunk():
    if _audio_recorder is None:
        return None
    return _audio_recorder.record(numframes=AUDIO_CHUNK_FRAMES).tobytes()


# -------------------- Screen capture --------------------

def current_settings(websocket):
    s = clients.get(websocket, {})
    return s.get("fps", DEFAULT_FPS), s.get("quality", DEFAULT_QUALITY), s.get("monitor", MONITOR)


def grab_screen(quality=DEFAULT_QUALITY, monitor=MONITOR):
    with mss.MSS() as capture:
        monitors = capture.monitors
        index = min(max(1, monitor), len(monitors) - 1)
        raw = capture.grab(monitors[index])
        image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=quality, optimize=True)
        return output.getvalue()


def list_monitors():
    with mss.MSS() as capture:
        return [{
            "index": i, "width": m["width"], "height": m["height"],
            "left": m["left"], "top": m["top"], "primary": i == 0,
        } for i, m in enumerate(capture.monitors)]


# -------------------- Clipboard (Windows, built-in) --------------------

def clipboard_get():
    if os.name != "nt":
        return ""
    try:
        import win32clipboard
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
        return data
    except Exception:
        return ""


def clipboard_set(text):
    if os.name != "nt":
        return False
    try:
        import win32clipboard
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text)
        win32clipboard.CloseClipboard()
        return True
    except Exception:
        return False


# -------------------- System info --------------------

def system_info():
    return {
        "platform": platform.system(),
        "release": platform.release(),
        "processor": platform.processor() or platform.machine(),
        "python": platform.python_version(),
        "audio_available": AUDIO_AVAILABLE,
        "clients_online": len(clients_meta),
    }


# -------------------- Input handling --------------------

KEY_MAP = {
    "Enter": "enter", "Escape": "esc", "Backspace": "backspace",
    "Tab": "tab", "Delete": "delete", "Shift": "shift",
    "Control": "ctrl", "Alt": "alt", "Meta": "win", " ": "space",
    "ArrowUp": "up", "ArrowDown": "down", "ArrowLeft": "left",
    "ArrowRight": "right",
    **{f"F{i}": f"f{i}" for i in range(1, 13)},
}


def map_key(key):
    if not isinstance(key, str) or not key:
        return None
    return KEY_MAP.get(key, key.lower() if len(key) == 1 else key)


def handle_key(data, websocket):
    key = map_key(data.get("key", ""))
    if not key:
        return
    pressed = bool(data.get("pressed", True))
    repeat = bool(data.get("repeat", False))
    held = held_keys.setdefault(websocket, set())
    try:
        if pressed:
            if not repeat or key not in held:
                pyautogui.keyDown(key)
                held.add(key)
        else:
            pyautogui.keyUp(key)
            held.discard(key)
    except Exception as error:
        print(f"[Input] Keyboard failed: {error}")


def release_held(websocket):
    for key in list(held_keys.get(websocket, ())):
        try:
            pyautogui.keyUp(key)
        except Exception:
            pass
    held_keys.pop(websocket, None)


def handle_click(data):
    try:
        x = int(data.get("x", 0))
        y = int(data.get("y", 0))
        button = data.get("button", "left")
        if button not in ("left", "middle", "right"):
            button = "left"
        if data.get("pressed", True):
            pyautogui.mouseDown(x=x, y=y, button=button)
        else:
            pyautogui.mouseUp(x=x, y=y, button=button)
    except Exception as error:
        print(f"[Input] Click failed: {error}")


def handle_move(data):
    try:
        pyautogui.moveTo(int(data.get("x", 0)), int(data.get("y", 0)))
    except Exception as error:
        print(f"[Input] Move failed: {error}")


def handle_scroll(data):
    try:
        clicks = int(float(data.get("delta", 0)) / 120)
        if clicks:
            pyautogui.scroll(clicks)
    except Exception as error:
        print(f"[Input] Scroll failed: {error}")


def handle_hotkey(data):
    try:
        keys = data.get("keys", [])
        if isinstance(keys, list) and keys:
            pyautogui.hotkey(*keys)
    except Exception as error:
        print(f"[Input] Hotkey failed: {error}")


def handle_type(data):
    try:
        text = data.get("text", "")
        if text:
            pyautogui.write(text, interval=0)
    except Exception as error:
        print(f"[Input] Type failed: {error}")


# -------------------- WebSocket handling --------------------

async def handle_message(websocket, raw_message):
    try:
        data = json.loads(raw_message)
    except (json.JSONDecodeError, TypeError):
        return
    if not isinstance(data, dict):
        return

    action = data.get("action")

    # ---------- Presence / friends ----------
    if action == "hello":
        username = str(data.get("username", "")).strip()[:32] or None
        add_client(websocket, username)
        m = clients_meta[websocket]
        await websocket.send(b"\x02" + json.dumps({
            "type": "hello_ack", "id": m["id"],
            "username": m["username"], "color": m["color"],
        }).encode())
        await broadcast_friends()
        return

    if action == "set_status":
        m = clients_meta.get(websocket)
        if not m:
            return
        status = data.get("status")
        activity = data.get("activity")
        preset = data.get("preset")
        if status in STATUSES:
            m["status"] = status
        if activity:
            m["activity"] = str(activity)[:40]
        if preset and preset in PRESETS:
            m["preset"] = preset
        await broadcast_friends()
        return

    if action == "get_friends":
        await websocket.send(b"\x02" + json.dumps({
            "type": "friends_list", "friends": build_friends_list(),
        }).encode())
        return

    # ---------- Video ----------
    if action == "screenshot":
        _, quality, monitor = current_settings(websocket)
        frame = await asyncio.to_thread(grab_screen, quality=quality, monitor=monitor)
        await websocket.send(b"\x00" + frame)
        return

    # ---------- Input ----------
    if action == "key":
        handle_key(data, websocket); return
    if action == "click":
        handle_click(data); return
    if action == "move":
        handle_move(data); return
    if action == "scroll":
        handle_scroll(data); return
    if action == "hotkey":
        handle_hotkey(data); return
    if action == "type":
        handle_type(data); return

    # ---------- Control ----------
    if action == "ping":
        await websocket.send(b"\x02" + json.dumps({"type": "pong", "t": data.get("t")}).encode()); return
    if action == "settings":
        clients.setdefault(websocket, {
            "fps": DEFAULT_FPS, "quality": DEFAULT_QUALITY,
            "monitor": MONITOR, "game_mode": False, "audio": AUDIO_ENABLED_DEFAULT,
        })
        preset = data.get("preset")
        if preset and preset in PRESETS:
            p = PRESETS[preset]
            clients[websocket].update({
                "fps": p["fps"], "quality": p["quality"],
                "game_mode": p["game_mode"], "audio": p["audio"],
            })
            update_client_activity(websocket, preset=preset)
        else:
            for field in ("fps", "quality", "monitor", "game_mode", "audio"):
                if field in data:
                    val = data[field]
                    if field == "fps":
                        clients[websocket]["fps"] = max(1, min(120, int(val)))
                    elif field == "quality":
                        clients[websocket]["quality"] = max(1, min(100, int(val)))
                    elif field == "monitor":
                        clients[websocket]["monitor"] = int(val)
                    else:
                        clients[websocket][field] = bool(val)
        await websocket.send(b"\x02" + json.dumps({
            "type": "settings_ack", "preset": preset,
            "settings": clients[websocket],
        }).encode())
        await broadcast_friends()
        return
    if action == "audio":
        clients.setdefault(websocket, {
            "fps": DEFAULT_FPS, "quality": DEFAULT_QUALITY,
            "monitor": MONITOR, "game_mode": False, "audio": AUDIO_ENABLED_DEFAULT,
        })
        clients[websocket]["audio"] = bool(data.get("enabled", True))
        await websocket.send(b"\x02" + json.dumps({
            "type": "audio_ack", "enabled": clients[websocket]["audio"],
        }).encode())
        return
    if action == "get_monitors":
        await websocket.send(b"\x02" + json.dumps({
            "type": "monitors", "monitors": list_monitors(),
        }).encode())
        return
    if action == "get_system":
        await websocket.send(b"\x02" + json.dumps({
            "type": "system", "info": system_info(),
        }).encode())
        return
    if action == "clipboard_get":
        await websocket.send(b"\x02" + json.dumps({
            "type": "clipboard", "text": clipboard_get(),
        }).encode())
        return
    if action == "clipboard_set":
        ok = clipboard_set(data.get("text", ""))
        await websocket.send(b"\x02" + json.dumps({
            "type": "clipboard_ack", "ok": ok,
        }).encode())
        return


async def handler(websocket):
    try:
        first_frame = await asyncio.to_thread(grab_screen)
        await websocket.send(b"\x00" + first_frame)
        async for message in websocket:
            if isinstance(message, (bytes, bytearray)):
                continue
            await handle_message(websocket, message)
    except ConnectionClosed:
        pass
    except Exception as error:
        print(f"[Client] {error}")
    finally:
        remove_client(websocket)


async def video_broadcast_loop():
    while True:
        if clients:
            groups = {}
            for websocket in tuple(clients):
                _, quality, monitor = current_settings(websocket)
                groups.setdefault((quality, monitor), []).append(websocket)

            for (quality, monitor), group in groups.items():
                try:
                    frame = await asyncio.to_thread(grab_screen, quality=quality, monitor=monitor)
                    message = b"\x00" + frame
                    disconnected = []
                    for websocket in tuple(group):
                        try:
                            await websocket.send(message)
                        except Exception:
                            disconnected.append(websocket)
                    for websocket in disconnected:
                        remove_client(websocket)
                except Exception as error:
                    print(f"[Capture] {error}")

        if clients:
            min_interval = 1.0 / max(1, max(
                (c.get("fps", DEFAULT_FPS) for c in clients.values()),
                default=DEFAULT_FPS,
            ))
        else:
            min_interval = 1.0 / DEFAULT_FPS
        await asyncio.sleep(min_interval)


async def audio_broadcast_loop():
    interval = AUDIO_CHUNK_FRAMES / AUDIO_SAMPLE_RATE
    while True:
        if clients and AUDIO_ENABLED_DEFAULT and _audio_recorder is not None:
            if any(c.get("audio", False) for c in clients.values()):
                try:
                    payload = await asyncio.to_thread(capture_audio_chunk)
                    if payload:
                        message = b"\x01" + payload
                        disconnected = []
                        for websocket in tuple(clients):
                            if not clients[websocket].get("audio", False):
                                continue
                            try:
                                await websocket.send(message)
                            except Exception:
                                disconnected.append(websocket)
                        for websocket in disconnected:
                            remove_client(websocket)
                except Exception as error:
                    print(f"[Audio] {error}")
        await asyncio.sleep(interval)


async def presence_ping_loop():
    while True:
        await asyncio.sleep(5)
        for websocket in list(clients_meta.keys()):
            try:
                await websocket.send(b"\x02" + json.dumps({
                    "type": "ping_req", "t": time.time() * 1000,
                }).encode())
            except Exception:
                remove_client(websocket)


# -------------------- Optional TLS --------------------

def find_ssl_files():
    for folder in SSL_DIRS:
        if not folder.is_dir():
            continue
        cert = next((folder / n for n in CERT_NAMES if (folder / n).is_file()), None)
        key = next((folder / n for n in KEY_NAMES if (folder / n).is_file()), None)
        if cert and key:
            return cert, key
        for path in folder.glob("*.pem"):
            try:
                contents = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if "PRIVATE KEY" in contents and key is None:
                key = path
            elif "CERTIFICATE" in contents and cert is None:
                cert = path
        if cert and key:
            return cert, key
    return None, None


def create_ssl_context():
    if not SSL_ENABLED:
        return None, None
    cert, key = find_ssl_files()
    if not cert or not key:
        return None, None
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(cert), str(key))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context, cert


# -------------------- Startup --------------------

async def main():
    init_audio()

    ssl_context = None
    certificate = None
    try:
        ssl_context, certificate = create_ssl_context()
    except (OSError, ssl.SSLError) as error:
        print(f"[TLS] Could not load certificate ({error}); using ws://")

    scheme = "wss" if ssl_context else "ws"

    print()
    print("=" * 60)
    print("      DESKTOP VIEWER — GAMING EDITION (AUDIO + FRIENDS)")
    print("=" * 60)
    print(f"  Address:   {scheme}://{HOST}:{PORT}")
    print(f"  Default FPS: {DEFAULT_FPS}")
    print(f"  Quality:   {DEFAULT_QUALITY}")
    print(f"  Monitor:   {MONITOR}")
    print(f"  Audio:     {'enabled' if AUDIO_ENABLED_DEFAULT else 'disabled (install soundcard)'}")
    print(f"  TLS:       {'enabled' if ssl_context else 'disabled'}")
    if certificate:
        print(f"  Cert:      {certificate}")
    print("=" * 60)
    print("  Presets: gaming · movie · work · custom")
    print("  Friends list: enabled (presence tracking)")
    print("  Waiting for browser connections... (Ctrl+C to stop)")
    print()

    video_task = asyncio.create_task(video_broadcast_loop())
    audio_task = asyncio.create_task(audio_broadcast_loop())
    ping_task = asyncio.create_task(presence_ping_loop())

    try:
        async with websockets.serve(
            handler, HOST, PORT, ssl=ssl_context,
            max_size=2**23, ping_interval=20, ping_timeout=20,
        ):
            await asyncio.Future()
    finally:
        ping_task.cancel()
        video_task.cancel()
        audio_task.cancel()
        for task in (ping_task, video_task, audio_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
        for websocket in tuple(clients_meta):
            remove_client(websocket)
        close_audio()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[Server] Stopped.")
    except OSError as error:
        print(f"\n[Startup] Could not start server: {error}")
        print("Check whether another program is already using port", PORT)
        raise SystemExit(1)
