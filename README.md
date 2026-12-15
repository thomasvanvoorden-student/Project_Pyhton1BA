# HandGrab Sandbox

Een modulair Python-project voor visuele handherkenning en virtuele drag-and-drop, ontworpen om later uit te breiden naar echte OS-muisbesturing (ook op Wayland).

## Structuur
- `Project.py` — Startpunt van de visuele sandbox-applicatie
- `mouse_control.py` — Startpunt voor achtergrond-muisbesturing (tabbladen, desktop & games)
- `hand_sandbox/smoothing.py` — `OneEuroFilter` en `PointFilter2D` tegen trillende cursorbewegingen
- `hand_sandbox/mapping.py` — `ActiveBoxMapper` (mapt het middelste camerakader naar het volledige scherm)
- `hand_sandbox/gestures.py` — `GestureDetector` (schaal-invariante pinch-detectie met hysteresis, debouncing en vuist-pauze)
- `hand_sandbox/world.py` — `SandboxWorld` & `DraggableObject` (hit-testing, z-order, oppakken en slepen)
- `hand_sandbox/tracker.py` — `HandTracker` (OpenCV + MediaPipe Hands wrapper)
- `hand_sandbox/app.py` — Visuele OpenCV-sandbox met HUD en toetsenbord-sneltoetsen
- `hand_sandbox/os_mouse.py` — Pure-Python Linux `/dev/uinput` virtuele muisdriver (Wayland & X11)
- `hand_sandbox/background_app.py` — Headless achtergrond-controller voor echte OS-muisbesturing
- `tests/` — Unit tests voor de kernlogica

## Installatie & Starten
Omdat op jouw systeem `python3.14-venv` / `pip` nog niet geïnstalleerd is (en `mediapipe` mogelijk Python 3.12 nodig heeft als er nog geen 3.14-wheel bestaat), kun je op Ubuntu de dependencies installeren in een virtual environment:

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python Project.py
```

## Besturing in de Sandbox
- **Open hand / wijsvinger:** Cursor bewegen (*HOVER*)
- **Duim + wijsvinger tegen elkaar (Pinch):** Object oppakken en slepen (*PINCH*)
- **Gesloten vuist:** Pauzeer tracking veilig (*PAUSED*)
- **Toetsen:** `Q` = stoppen, `R` = objecten resetten, `C` = camerabeeld aan/uit

## Tests draaien
```bash
python3 -m unittest discover -s tests -v
```

## Buiten de Sandbox: Achtergrond-muisbesturing (`mouse_control.py`)
Hiermee bestuur je jouw echte OS-cursor op Wayland en X11 (tabbladen, desktop en games) zonder een groot venster open te houden:

```bash
# Standaardmodus (desktop, browser-tabbladen, 2D-games):
.venv/bin/python mouse_control.py

# Relatieve modus (3D-games / camera mouse-look):
.venv/bin/python mouse_control.py --mode rel --sensitivity 1.5

# Met klein debug-cameravenster om je handpositie te checken:
.venv/bin/python mouse_control.py --preview --verbose
```

### Eenmalige rechten voor `/dev/uinput` (Ubuntu / Wayland)
Om een virtuele kernel-muis aan te maken zonder `sudo`:
```bash
sudo usermod -aG input $USER
echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/99-uinput.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```
Log daarna eenmaal uit en weer in (of test direct tijdelijk met `sudo .venv/bin/python mouse_control.py`).
