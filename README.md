# GestureFlow [![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-blue.svg)](https://www.python.org/downloads/) [![Platform Windows](https://img.shields.io/badge/platform-windows-green.svg)](#prerequisites) [![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

**A Multimodal Interface for Contact - Free Computer Navigation**

GestureFlow enables hands-free desktop navigation on Windows by combining real-time webcam hand-gesture recognition with a voice and text command interface. Without requiring specialized external hardware, users can move the cursor, click, drag and drop, scroll, adjust system volume and screen brightness, browse files, and run web searches.

## Modules

1. **Bare-Hand Gesture Controller (`src/Gesture_Controller.py`)** — Primary module using [MediaPipe](https://github.com/google/mediapipe) 21-point hand landmark tracking to recognize static and dynamic gestures and translate them into mouse, scroll, volume, and brightness controls.
2. **Voice & Chat Interface (`src/Proton.py` + `src/app.py`)** — Multimodal assistant UI built with [Eel](https://github.com/python-eel/Eel) (Chrome app window), Google Speech Recognition, and Windows SAPI5 text-to-speech (`pyttsx3`). Uses the wake word `gestureflow` for both voice and typed commands.
3. **Gloved Gesture Controller (`src/Gesture_Controller_Gloved.py`)** — Alternative experimental module using an ArUco `DICT_4X4_50` marker, CSRT tracking fallback, and adaptive HSV segmentation for colored-glove cursor movement and double-click.

---

## Features

### Hand Gestures (Bare-Hand Mode)

| Gesture | Action | Reference |
| :--- | :--- | :--- |
| **Neutral / Palm** | Halts active gesture execution | [palm.gif](demo_media/palm.gif) |
| **V-Gesture (Index + Middle spread)** | Moves the cursor (midpoint tracking with velocity dampening) and arms click gestures | [move mouse.gif](demo_media/move%20mouse.gif) |
| **Middle Finger Down (from V)** | Single left click | [left click.gif](demo_media/left%20click.gif) |
| **Index Finger Down (from V)** | Single right click | [right click.gif](demo_media/right%20click.gif) |
| **Two Fingers Closed** | Double click | [double click.gif](demo_media/double%20click.gif) |
| **Fist** | Left-button hold for drag-and-drop and multi-item selection | [drag and drop.gif](demo_media/drag%20and%20drop.gif) |
| **Minor-Hand Pinch** | Vertical (Y-axis) and horizontal (X-axis) scrolling | [Scrolling.gif](demo_media/Scrolling.gif) |
| **Major-Hand Pinch** | System volume (Y-axis) and screen brightness (X-axis) control | [Volume control.gif](demo_media/Volume%20control.gif) / [Brigntness Control.gif](demo_media/Brigntness%20Control.gif) |

### Voice & Chat Commands (`gestureflow` wake word)

All voice and chat inputs must include **`gestureflow`** (e.g., `"gestureflow launch gesture recognition"`):

- **Gesture Tracking:**
  - `gestureflow launch gesture recognition` — Starts the webcam gesture controller window.
  - `gestureflow stop gesture recognition` — Stops gesture recognition (or press `Enter` in the OpenCV window).
- **Web & Location Search:**
  - `gestureflow search <query>` — Searches Google in your default browser.
  - `gestureflow location` — Prompts for a place name and opens it on Google Maps.
- **Clipboard & Utilities:**
  - `gestureflow copy` / `gestureflow paste` — Sends `Ctrl+C` / `Ctrl+V`.
  - `gestureflow date` / `gestureflow time` — Speaks and prints the current date or time.
  - `gestureflow hello` / `gestureflow what is your name` — Greets or introduces GestureFlow.
- **File Navigation (starts at `C://`):**
  - `gestureflow list` — Lists numbered files and folders in the current directory.
  - `gestureflow open <number>` — Opens the numbered file or enters the numbered folder.
  - `gestureflow back` — Navigates to the parent directory.
- **Session Control:**
  - `gestureflow bye` / `gestureflow wake up` — Pauses or resumes command execution.
  - `gestureflow exit` (or `terminate`) — Stops gesture recognition (if active) and exits the assistant loop.

---

## Project Structure

```text
Gesture-Controlled-Virtual-Mouse-main/
├── .github/ISSUE_TEMPLATE/
├── demo_media/
├── requirements.txt
├── LICENSE
├── CODE_OF_CONDUCT.md
├── README.md
└── src/
    ├── Proton.py                    # Main entrypoint: voice/text assistant & controller launcher
    ├── app.py                       # Eel desktop ChatBot server (localhost:27005)
    ├── Gesture_Controller.py        # Bare-hand MediaPipe gesture recognition & OS controls
    ├── Gesture_Controller_Gloved.py # Experimental ArUco + CSRT + HSV glove controller
    ├── calib_images/                # Checkerboard calibration images & test.yaml
    └── web/                         # Chat UI assets (index.html, css/, js/, images/)
```

---

## Prerequisites & Installation

### Prerequisites
- **OS:** Windows (uses SAPI5 TTS, `pycaw`, `pywin32`, and `os.startfile`)
- **Python:** `3.10 – 3.14+` (tested on `3.14.3` with `venv`)
- **Hardware & Browser:** Working webcam, microphone (optional — typed chat works without a mic), internet connection (for Google Speech Recognition), and Google Chrome (used by Eel in app mode)

### Setup (PowerShell)
```powershell
cd "c:\Users\91991\Desktop\final year\final_proj\Gesture-Controlled-Virtual-Mouse-main"
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> **Notes:**
> - Voice input automatically falls back to `sounddevice` when `PyAudio` is not installed, so no C++ Build Tools are required.
> - `src/hand_landmarker.task` (MediaPipe HandLandmarker model) is included in `src/` and auto-downloaded if missing.
> - If you plan to run `src/Gesture_Controller_Gloved.py`, `mediapipe` already installs `opencv-contrib-python` and `numpy`.

---

## Running GestureFlow

### Full Multimodal Interface (Voice/Chat + Gestures)
```powershell
cd src
python Proton.py
```
Once the **GestureFlow** window opens, say or type `gestureflow launch gesture recognition` to start webcam tracking.

### Standalone Bare-Hand Gesture Controller
```powershell
cd src
python Gesture_Controller.py
```
Press `Enter` inside the `GestureFlow - Gesture Controller` window to exit.

---

## Author & Maintainer
- **Author / Maintainer:** GestureFlow Project

## License & Attribution
- **License:** Distributed under the **GNU General Public License v3.0** — see [LICENSE](LICENSE) for full terms.
- **Upstream Notice:** GestureFlow is a customized version of [Gesture-Controlled-Virtual-Mouse](https://github.com/xenon-19/Gesture-Controlled-Virtual-Mouse), modified under the terms of the GNU GPL v3.0.
- **Third-Party Libraries:** Built with [MediaPipe](https://github.com/google/mediapipe), [OpenCV](https://opencv.org/), [SpeechRecognition](https://pypi.org/project/SpeechRecognition/), [pyttsx3](https://pypi.org/project/pyttsx3/), [Eel](https://github.com/python-eel/Eel), [PyAutoGUI](https://pypi.org/project/PyAutoGUI/), [pynput](https://pypi.org/project/pynput/), [pycaw](https://github.com/AndreMiras/pycaw), [comtypes](https://pypi.org/project/comtypes/), and [screen-brightness-control](https://pypi.org/project/screen-brightness-control/).
