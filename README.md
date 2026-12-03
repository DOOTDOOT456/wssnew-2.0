# Remote Play — Desktop Gaming & Media Streamer

Stream your Windows desktop (and system audio) to any browser over WebSocket.
Optimized presets for **Gaming**, **Movies**, **Work**, and **Custom** use cases, with a
friends list, presence status, touch controls, gamepad support, and Tailscale Funnel
integration for remote access.

> ⚠️ **Security warning:** This exposes your desktop and input to the network. Only run
> on trusted networks or through Tailscale. Use strong access control if exposing to the
> internet.

---

## Features

| Feature | Description |
|---------|-------------|
| **Desktop streaming** | Low-latency JPEG video over WebSocket |
| **System audio** | Loopback capture of desktop sound (games, music, video) |
| **Presets** | Gaming / Movie / Work / Custom — one-click optimization |
| **Friends list** | Presence tracking, online/away/busy status, current activity |
| **Input** | Keyboard, mouse (pointer lock for FPS/Minecraft), touch D-pad, gamepad |
| **Touch controls** | On-screen WASD, jump, Esc, Tab, left/right-click for mobile |
| **Clipboard sync** | Get/put text between client and host |
| **Volume hotkeys** | Volume up/down/mute from the remote client |
| **Tailscale Funnel** | Expose your PC to friends without port forwarding |

---

## Quick Start

### 1. Install Python

Download and install [Python 3.10+](https://www.python.org/downloads/windows/) for Windows.
During installation, check **"Add Python to PATH"**.

### 2. Download the project

```bash
git clone https://github.com/your-username/remote-play.git
cd remote-play
```

Or download the ZIP and extract it.

### 3. Install dependencies

```bash
py -m pip install -r requirements.txt
```

Required packages:
- `websockets` — WebSocket server
- `mss` — screen capture
- `Pillow` — image encoding
- `pyautogui` — remote keyboard/mouse control
- `soundcard` — system audio capture (Windows loopback)
- `numpy` — audio buffer handling

### 4. Start the server

```bash
py server.py
```

You should see output like:

```
============================================================
      DESKTOP VIEWER — GAMING EDITION (AUDIO + FRIENDS)
============================================================
  Address:   ws://0.0.0.0:8765
  Default FPS: 30
  Quality:   35
  Monitor:   1
  Audio:     enabled
  TLS:       disabled
============================================================
  Presets: gaming · movie · work · custom
  Friends list: enabled (presence tracking)
  Waiting for browser connections... (Ctrl+C to stop)
```

### 5. Open the client

Open `index.html` in a browser. Enter the server URL:

- **Same PC:** `ws://localhost:8765`
- **Another device on LAN:** `ws://<your-pc-ip>:8765`
- **Remote via Tailscale:** `wss://<tailscale-funnel-url>`

Click **Connect**. Choose a preset (Gaming for Minecraft/FPS, Movie for video, Work for office).

---

## Using the Client

### Presets

| Preset | FPS | Quality | Audio | Best for |
|--------|-----|---------|-------|----------|
| **Gaming** | 45 | Low (18) | On | Minecraft, FPS, low-latency play |
| **Movie** | 30 | High (60) | On | Video, streaming, movies |
| **Work** | 24 | Balanced (50) | Off | Documents, office work |
| **Custom** | Your choice | Your choice | Your choice | Manual control |

### Controls

- **`Ctrl+Shift+L`** — Lock/unlock mouse (pointer lock for FPS/Minecraft)
- **`Esc`** — Release pointer lock
- **`F11`** — Toggle fullscreen
- **Mouse sensitivity** — Adjust in the Controls sidebar
- **Touch D-pad** — WASD on mobile (tap to hold)
- **Gamepad** — Left stick moves camera; buttons send keys

### Friends list

The right sidebar shows who is online, their status (Online/Away/Busy/Do Not Disturb),
current activity, and latency. Click a friend to view their details.

---

## Tailscale Funnel Setup (Remote Access)

Tailscale Funnel lets friends connect to your PC without port forwarding or opening
firewall ports. Your PC gets a public `https://` URL that tunnels to `localhost:8765`.

### Step 1: Install Tailscale

1. Download [Tailscale](https://tailscale.com/download) for Windows
2. Install and log in with your Tailscale account
3. Make sure Tailscale is running and your PC is on the Tailscale network

### Step 2: Enable Funnel for port 8765

Open PowerShell or Command Prompt and run:

```powershell
# Expose localhost:8765 to the internet via Tailscale Funnel
tailscale funnel --bg https+insecure://localhost:8765
```

You'll get a public URL like:
```
https://abc123-def456.ts.net
```

### Step 3: Connect from a friend's device

1. Have your friend open `index.html` in a browser
2. Enter: `wss://abc123-def456.ts.net` (no port — Funnel uses 443)
3. Click **Connect**

### Step 4: Disable Funnel when done

```powershell
tailscale funnel reset
```

### Tailscale Funnel notes

- Funnel only works on **port 443 (HTTPS)**. The server runs on 8765 locally; Tailscale
  maps `https://<your-url>` → `http://localhost:8765`.
- The client must use `wss://` (secure WebSocket) when connecting through Funnel.
- Your Tailscale account must have Funnel enabled (free tier may have limits).

---

## Batch Scripts (Windows)

Two helper scripts are included to start/stop the server with Tailscale:

### `start.bat`

```batch
@echo off
set PORT=8765
set SERVER_DIR=%~dp0
set PYTHON_EXE=python
set TAILSCALE_EXE="C:\Program Files\Tailscale\tailscale.exe"

:: Kill anything on the port
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%PORT% "') do (
    if not "%%a"=="0" taskkill /F /T /PID %%a >nul 2>&1
)

:: Start server in background
cd /d "%SERVER_DIR%"
start "" /b "%PYTHON_EXE%" server.py >nul 2>&1

timeout /t 2 >nul

:: Enable Tailscale Funnel
"%TAILSCALE_EXE%" funnel --bg https+insecure://localhost:%PORT%

:: Show funnel status
"%TAILSCALE_EXE%" funnel status
pause
```

> **Edit `start.bat`** if your `python` executable is not on PATH, or if Tailscale is
> installed in a different location.

### `stop.bat`

```batch
@echo off
set PORT=8765
set TAILSCALE_EXE="C:\Program Files\Tailscale\tailscale.exe"

"%TAILSCALE_EXE%" funnel reset >nul 2>&1

for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%PORT% "') do (
    if not "%%a"=="0" taskkill /F /T /PID %%a >nul 2>&1
)

echo Stopped server and Tailscale Funnel on port %PORT%.
pause
```

---

## Project Structure

```
remote-play/
├── server.py          # WebSocket server (video + audio + friends)
├── index.html         # Browser client (UI, input, audio playback)
├── requirements.txt   # Python dependencies
├── start.bat          # Start server + Tailscale Funnel (Windows)
├── stop.bat           # Stop server + reset Funnel (Windows)
├── localhost.pem      # Self-signed TLS certificate (optional)
├── localhost-key.pem  # TLS private key (optional)
├── README.md          # This file
└── LICENSE            # Project license
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Connection failed — code 1006` | Server not running, wrong URL, or firewall blocking port 8765 |
| `wss://localhost` rejected | Self-signed cert not trusted. Use `ws://localhost:8765` for local |
| No audio | Install `soundcard` (`py -m pip install soundcard`). Audio is Windows-only |
| Mouse not locking in games | Click the canvas first, then press `Ctrl+Shift+L` |
| Tailscale Funnel won't enable | Make sure you're logged into Tailscale and Funnel is enabled in your admin console |
| Laggy video | Switch to **Gaming** preset, lower FPS/quality, or use a wired connection |
| Friends list empty | Make sure you sent `hello` on connect (handled automatically by the client) |

---

## Security

- This project **does not authenticate** connections by default. Anyone with the URL
  can control your desktop.
- For internet access, use **Tailscale Funnel** and share the URL only with trusted
  people.
- For production use, add authentication, rate limiting, and TLS with a trusted
  certificate.

---

## License

See [LICENSE](LICENSE).
