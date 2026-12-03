# Desktop Viewer

View and control your Windows desktop from any browser, anywhere.

## How It Works

- **GitHub Pages** hosts the web viewer (the `index.html` file)
- **Your Windows machine** runs a Python server that captures the screen and streams it
- **A tunnel** (Cloudflared QUIC tunnels) exposes the server to the internet

## Setup (Your Windows Machine)

1. Install Python 3.9+ from [python.org](https://python.org) (check "Add to PATH")
2. <img src="blob:chrome-untrusted://media-app/550eb11b-c358-495c-be47-c0c030897302" alt="Screenshot 2026-11-12 11.16.14 AM.png"/><img width="474" height="299" alt="image" src="https://github.com/user-attachments/assets/11b7d922-76d7-4f86-aecc-ccd4e261d7d6" />


3. RIGHT CLICK THE FOLDER AND CLICK OPEN CMD PROMPT

4. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

5. Start the server:
   ```
   python server.py
   ```
   It will listen on `wss://0.0.0.0:8765`

6. download 64-BIT EXECUTABLE From (https://developers.cloudflare.com/tunnel/downloads/)
   <img src="blob:chrome-untrusted://media-app/7e37ef90-a059-47d1-bf74-a9ee91e3cc5a" alt="Screenshot 2026-11-12 9.14.39 AM.png"/><img width="646" height="135" alt="image" src="https://github.com/user-attachments/assets/df190c33-de80-40af-b665-23fd7dd11f0f" />

7. put it in the folder this is in.
7.CONNECTION
8. make sure you connect with this(wss://*.trycloudflare.com)
9. NOT THIS (https://*.trycloudflare.com)


## Deploy the Viewer (GitHub Pages)

1. Create a new GitHub repository (e.g. `desktop-viewer`)
2. Go to **Settings > Pages > Source** and select `main` branch, root `/`
3. Your viewer is live at `https://YOUR_USERNAME.github.io/YOUR_REPO/`

## Use It

1. Open the GitHub Pages URL in your browser
2. Enter the WebSocket URL from your tunnel:
   - clodflared quick tunnel: `wss://*.trycloudflare.com`
3. Click **Connect**
4. You'll see your live desktop! You can click, type, scroll, and move the mouse.

## Configuration

Edit `server.py` at the top:

| Setting | Default | Description |
|---------|---------|-------------|
| `FPS`    | 15 | Frame rate for screen capture |
| `JPEG_QUALITY` | 60 | Quality (1-95, lower = faster) |
| `MONITOR` | 1 | Which monitor to capture (1 = primary) |
| `PORT` | 8765 | WebSocket port |

## Notes

- The viewer works in any modern browser (Chrome, Firefox, Edge, Safari)
- Lower `JPEG_QUALITY` for better performance on slow connections
- `pyautogui` input works best when the target window is in focus on the Windows machine
- For higher fidelity, increase `FPS` and `JPEG_QUALITY` (requires more bandwidth)

# SELF-DESTRUCTED
