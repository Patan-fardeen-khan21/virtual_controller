# GestureFlow - Bare-Hand Gesture Controller
# Modified for GestureFlow (2026-12-07) under GNU GPL v3.
# Based on Gesture-Controlled-Virtual-Mouse (https://github.com/xenon-19/Gesture-Controlled-Virtual-Mouse).

# Imports

import base64
import os
import threading
import time
import urllib.request
import cv2
import numpy as np
import mediapipe as mp
import pyautogui
import math
from enum import IntEnum
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
import screen_brightness_control as sbcontrol

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0
HAS_MP_SOLUTIONS = hasattr(mp, "solutions")
if HAS_MP_SOLUTIONS:
    from google.protobuf.json_format import MessageToDict
    mp_drawing = mp.solutions.drawing_utils
    mp_hands = mp.solutions.hands
else:
    from mediapipe.tasks import python as mp_tasks
    from mediapipe.tasks.python import vision as mp_vision

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_landmarker.task")
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"


class _LandmarkContainer:
    """Adapter exposing `.landmark` for MediaPipe Tasks hand landmark lists."""

    def __init__(self, landmarks):
        self.landmark = landmarks


def _ensure_hand_landmarker_model():
    """Downloads the MediaPipe HandLandmarker model bundle if not already present."""
    if not os.path.exists(MODEL_PATH):
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH

# Gesture Encodings 
class Gest(IntEnum):
    # Binary Encoded
    """
    Enum for mapping all hand gesture to binary number.
    """

    FIST = 0
    PINKY = 1
    RING = 2
    MID = 4
    LAST3 = 7
    INDEX = 8
    OK_RELOAD = 9
    FIRST2 = 12
    LAST4 = 15
    THUMB = 16    
    PALM = 31
    
    # Extra Mappings
    V_GEST = 33
    TWO_FINGER_CLOSED = 34
    PINCH_MAJOR = 35
    PINCH_MINOR = 36

# Multi-handedness Labels
class HLabel(IntEnum):
    MINOR = 0
    MAJOR = 1

# Convert Mediapipe Landmarks to recognizable Gestures
class HandRecog:
    """
    Convert Mediapipe Landmarks to recognizable Gestures.
    """
    
    def __init__(self, hand_label):
        """
        Constructs all the necessary attributes for the HandRecog object.

        Parameters
        ----------
            finger : int
                Represent gesture corresponding to Enum 'Gest',
                stores computed gesture for current frame.
            ori_gesture : int
                Represent gesture corresponding to Enum 'Gest',
                stores gesture being used.
            prev_gesture : int
                Represent gesture corresponding to Enum 'Gest',
                stores gesture computed for previous frame.
            frame_count : int
                total no. of frames since 'ori_gesture' is updated.
            hand_result : Object
                Landmarks obtained from mediapipe.
            hand_label : int
                Represents multi-handedness corresponding to Enum 'HLabel'.
        """

        self.finger = 0
        self.ori_gesture = Gest.PALM
        self.prev_gesture = Gest.PALM
        self.frame_count = 0
        self.hand_result = None
        self.hand_label = hand_label
    
    def update_hand_result(self, hand_result):
        self.hand_result = hand_result

    def get_signed_dist(self, point):
        """
        returns signed euclidean distance between 'point'.

        Parameters
        ----------
        point : list contaning two elements of type list/tuple which represents 
            landmark point.
        
        Returns
        -------
        float
        """
        sign = -1
        if self.hand_result.landmark[point[0]].y < self.hand_result.landmark[point[1]].y:
            sign = 1
        dist = (self.hand_result.landmark[point[0]].x - self.hand_result.landmark[point[1]].x)**2
        dist += (self.hand_result.landmark[point[0]].y - self.hand_result.landmark[point[1]].y)**2
        dist = math.sqrt(dist)
        return dist*sign
    
    def get_dist(self, point):
        """
        returns euclidean distance between 'point'.

        Parameters
        ----------
        point : list contaning two elements of type list/tuple which represents 
            landmark point.
        
        Returns
        -------
        float
        """
        dist = (self.hand_result.landmark[point[0]].x - self.hand_result.landmark[point[1]].x)**2
        dist += (self.hand_result.landmark[point[0]].y - self.hand_result.landmark[point[1]].y)**2
        dist = math.sqrt(dist)
        return dist
    
    def get_dz(self,point):
        """
        returns absolute difference on z-axis between 'point'.

        Parameters
        ----------
        point : list contaning two elements of type list/tuple which represents 
            landmark point.
        
        Returns
        -------
        float
        """
        return abs(self.hand_result.landmark[point[0]].z - self.hand_result.landmark[point[1]].z)
    
    # Rotation-invariant Finger_state: 1 if finger is open, else 0
    def set_finger_state(self):
        """
        Determines open/closed state for index, middle, ring, and pinky
        using rotation-invariant wrist-to-tip vs wrist-to-PIP distance ratios.
        """
        if self.hand_result == None:
            return

        # [tip, pip, mcp]
        fingers = [[8, 6, 5], [12, 10, 9], [16, 14, 13], [20, 18, 17]]
        self.finger = 0
        for tip, pip, mcp in fingers:
            tip_wrist = self.get_dist([tip, 0])
            pip_wrist = self.get_dist([pip, 0])
            tip_mcp = self.get_dist([tip, mcp])
            pip_mcp = self.get_dist([pip, mcp])

            self.finger = self.finger << 1
            if tip_wrist > pip_wrist * 1.10 and tip_mcp > pip_mcp * 1.20:
                self.finger = self.finger | 1
    

    # Handling Fluctations due to noise
    def get_gesture(self):
        """
        returns int representing gesture corresponding to Enum 'Gest'.
        sets 'frame_count', 'ori_gesture', 'prev_gesture', 
        handles fluctations due to noise.
        """
        if self.hand_result == None:
            return Gest.PALM

        current_gesture = Gest.PALM
        if (self.finger & 6) == 6 and self.get_dist([8, 4]) < 0.06:
            if self.hand_label == HLabel.MINOR :
                current_gesture = Gest.PINCH_MINOR
            else:
                current_gesture = Gest.PINCH_MAJOR

        elif Gest.FIRST2 == self.finger :
            point = [[8,12],[5,9]]
            dist1 = self.get_dist(point[0])
            dist2 = max(self.get_dist(point[1]), 1e-4)
            ratio = dist1/dist2
            if ratio > 1.25:
                current_gesture = Gest.V_GEST
            else:
                current_gesture = Gest.TWO_FINGER_CLOSED
            
        else:
            current_gesture =  self.finger
        
        if current_gesture == self.prev_gesture:
            self.frame_count += 1
        else:
            self.frame_count = 0

        self.prev_gesture = current_gesture

        if self.frame_count > 2 :
            self.ori_gesture = current_gesture
        return self.ori_gesture

# Executes commands according to detected gestures
class Controller:
    """
    Executes commands according to detected gestures.

    Attributes
    ----------
    tx_old : int
        previous mouse location x coordinate
    ty_old : int
        previous mouse location y coordinate
    flag : bool
        true if V gesture is detected
    grabflag : bool
        true if FIST gesture is detected
    pinchmajorflag : bool
        true if PINCH gesture is detected through MAJOR hand,
        on x-axis 'Controller.changesystembrightness', 
        on y-axis 'Controller.changesystemvolume'.
    pinchminorflag : bool
        true if PINCH gesture is detected through MINOR hand,
        on x-axis 'Controller.scrollHorizontal', 
        on y-axis 'Controller.scrollVertical'.
    pinchstartxcoord : int
        x coordinate of hand landmark when pinch gesture is started.
    pinchstartycoord : int
        y coordinate of hand landmark when pinch gesture is started.
    pinchdirectionflag : bool
        true if pinch gesture movment is along x-axis,
        otherwise false
    prevpinchlv : int
        stores quantized magnitued of prev pinch gesture displacment, from 
        starting position
    pinchlv : int
        stores quantized magnitued of pinch gesture displacment, from 
        starting position
    framecount : int
        stores no. of frames since 'pinchlv' is updated.
    prev_hand : tuple
        stores (x, y) coordinates of hand in previous frame.
    pinch_threshold : float
        step size for quantization of 'pinchlv'.
    """

    tx_old = 0
    ty_old = 0
    trial = True
    flag = False
    grabflag = False
    pinchmajorflag = False
    pinchminorflag = False
    pinchstartxcoord = None
    pinchstartycoord = None
    pinchdirectionflag = None
    prevpinchlv = 0
    pinchlv = 0
    framecount = 0
    prev_hand = None
    last_aim_pos = None
    pinch_threshold = 0.2
    pinch_last_x = 0.0
    pinch_last_y = 0.0
    pinch_axis = None
    _last_pinch_exec_ts = 0.0
    last_vol_pct = None
    last_bright_pct = None
    _volume_endpoint = None
    ok_hold_frames = 0
    reload_triggered = False
    last_reload_time = 0.0
    reload_cooldown = 2.5
    ok_move_tolerance = 0.25
    on_reload_callback = None

    # Compact inner active-zone so comfortable wrist movement reaches 100% of monitor
    FRAME_X_MIN = 0.25
    FRAME_X_MAX = 0.75
    FRAME_Y_MIN = 0.28
    FRAME_Y_MAX = 0.68

    def release_active_inputs():
        """Releases any held mouse buttons and clears transient gesture state."""
        if Controller.grabflag:
            Controller.grabflag = False
            pyautogui.mouseUp(button="left")
        Controller.pinchmajorflag = False
        Controller.pinchminorflag = False
        Controller.ok_hold_frames = 0
        Controller.reload_triggered = False
        Controller.prev_hand = None
    
    def getpinchylv(hand_result):
        """returns distance beween starting pinch y coord and current hand position y coord."""
        dist = round((Controller.pinchstartycoord - hand_result.landmark[8].y)*10,1)
        return dist

    def getpinchxlv(hand_result):
        """returns distance beween starting pinch x coord and current hand position x coord."""
        dist = round((hand_result.landmark[8].x - Controller.pinchstartxcoord)*10,1)
        return dist
    
    def changesystembrightness():
        """sets system brightness based on 'Controller.pinchlv'."""
        try:
            raw_brightness = sbcontrol.get_brightness(display=0)
            current_pct = raw_brightness[0] if isinstance(raw_brightness, list) else raw_brightness
            new_pct = max(0, min(100, int(round(current_pct + Controller.pinchlv * 2.5))))
            sbcontrol.set_brightness(new_pct, display=0)
            Controller.last_bright_pct = new_pct
        except Exception as exc:
            print(f"Brightness control unavailable: {exc}")
    
    def changesystemvolume():
        """sets system volume based on 'Controller.pinchlv'."""
        if Controller._volume_endpoint is None:
            devices = AudioUtilities.GetSpeakers()
            if hasattr(devices, "EndpointVolume"):
                Controller._volume_endpoint = devices.EndpointVolume
            else:
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                Controller._volume_endpoint = cast(interface, POINTER(IAudioEndpointVolume))
        volume = Controller._volume_endpoint
        currentVolumeLv = volume.GetMasterVolumeLevelScalar()
        currentVolumeLv = max(0.0, min(1.0, currentVolumeLv + Controller.pinchlv / 40.0))
        volume.SetMasterVolumeLevelScalar(currentVolumeLv, None)
        Controller.last_vol_pct = int(round(currentVolumeLv * 100))
    
    def scrollVertical():
        """scrolls on screen vertically."""
        pyautogui.scroll(120 if Controller.pinchlv>0.0 else -120)
        
    
    def scrollHorizontal():
        """scrolls on screen horizontally."""
        pyautogui.keyDown('shift')
        pyautogui.keyDown('ctrl')
        pyautogui.scroll(-120 if Controller.pinchlv>0.0 else 120)
        pyautogui.keyUp('ctrl')
        pyautogui.keyUp('shift')

    # Locate Palm Center to get Cursor Position across the entire monitor
    # Stabilize cursor with adaptive EMA smoothing
    def get_position(hand_result):
        """
        Maps a comfortable inner camera active-zone linearly across the entire
        monitor using the rigid 4-point palm centroid (0, 5, 9, 17) and adaptive
        EMA smoothing so corners are reachable and clicks don't drift.
        """
        lms = hand_result.landmark
        palm_x = (lms[0].x + lms[5].x + lms[9].x + lms[17].x) * 0.25
        palm_y = (lms[0].y + lms[5].y + lms[9].y + lms[17].y) * 0.25

        norm_x = (palm_x - Controller.FRAME_X_MIN) / (Controller.FRAME_X_MAX - Controller.FRAME_X_MIN)
        norm_y = (palm_y - Controller.FRAME_Y_MIN) / (Controller.FRAME_Y_MAX - Controller.FRAME_Y_MIN)
        norm_x = max(0.0, min(1.0, norm_x))
        norm_y = max(0.0, min(1.0, norm_y))

        # Snap cleanly to monitor edges
        if norm_x <= 0.02:
            norm_x = 0.0
        elif norm_x >= 0.98:
            norm_x = 1.0
        if norm_y <= 0.02:
            norm_y = 0.0
        elif norm_y >= 0.98:
            norm_y = 1.0

        sx, sy = pyautogui.size()
        target_x = norm_x * (sx - 1)
        target_y = norm_y * (sy - 1)

        if Controller.prev_hand is None:
            Controller.prev_hand = [target_x, target_y]
            return (int(target_x), int(target_y))

        prev_x, prev_y = Controller.prev_hand
        dist = math.hypot(target_x - prev_x, target_y - prev_y)
        at_edge = norm_x in (0.0, 1.0) or norm_y in (0.0, 1.0)

        # Deadband to keep cursor rock-steady on small buttons (bypassed at screen edges)
        if dist < 2.5 and not at_edge:
            return (int(prev_x), int(prev_y))

        # Adaptive EMA: smooth on slow precision aiming, fast on big jumps / edges
        alpha = 1.0 if at_edge else (0.32 if dist < 25.0 else (0.58 if dist < 90.0 else 0.84))
        smooth_x = prev_x + alpha * (target_x - prev_x)
        smooth_y = prev_y + alpha * (target_y - prev_y)
        smooth_x = max(0.0, min(sx - 1, smooth_x))
        smooth_y = max(0.0, min(sy - 1, smooth_y))
        Controller.prev_hand = [smooth_x, smooth_y]
        return (int(smooth_x), int(smooth_y))

    def pinch_control_init(hand_result):
        """Initializes attributes for pinch gesture."""
        Controller.pinchstartxcoord = hand_result.landmark[8].x
        Controller.pinchstartycoord = hand_result.landmark[8].y
        Controller.pinch_last_x = 0.0
        Controller.pinch_last_y = 0.0
        Controller.pinch_axis = None
        Controller.pinchlv = 0
        Controller.prevpinchlv = 0
        Controller.framecount = 0
        Controller.ok_hold_frames = 0
        Controller.reload_triggered = False

    def pinch_control(hand_result, controlHorizontal, controlVertical):
        """
        Continuous incremental pinch slider:
        Vertical movement -> Volume (or vertical scroll),
        Horizontal movement -> Brightness (or horizontal scroll).
        """
        lvx = Controller.getpinchxlv(hand_result)
        lvy = Controller.getpinchylv(hand_result)
        now = time.monotonic()

        # Lock onto dominant axis after crossing initial deadzone
        if Controller.pinch_axis is None:
            if abs(lvy) > Controller.pinch_threshold and abs(lvy) >= abs(lvx):
                Controller.pinch_axis = 'y'
            elif abs(lvx) > Controller.pinch_threshold:
                Controller.pinch_axis = 'x'
            else:
                return None

        if Controller.pinch_axis == 'y':
            delta = lvy - Controller.pinch_last_y
            if abs(delta) >= 0.15 and (now - Controller._last_pinch_exec_ts) >= 0.06:
                Controller.pinchlv = delta * 3.0
                Controller.pinch_last_y = lvy
                Controller._last_pinch_exec_ts = now
                controlVertical()
        elif Controller.pinch_axis == 'x':
            delta = lvx - Controller.pinch_last_x
            if abs(delta) >= 0.15 and (now - Controller._last_pinch_exec_ts) >= 0.08:
                Controller.pinchlv = delta * 3.0
                Controller.pinch_last_x = lvx
                Controller._last_pinch_exec_ts = now
                controlHorizontal()
        return None

    def handle_controls(gesture, hand_result, is_clicking_transition=False):  
        """Impliments all gesture functionality with cursor freeze during clicks."""      
        if hand_result is None:
            return
        
        # flag reset
        if gesture != Gest.FIST and Controller.grabflag:
            Controller.grabflag = False
            pyautogui.mouseUp(button = "left")

        if gesture != Gest.PINCH_MAJOR and Controller.pinchmajorflag:
            Controller.pinchmajorflag = False

        if gesture != Gest.PINCH_MINOR and Controller.pinchminorflag:
            Controller.pinchminorflag = False

        if gesture != Gest.OK_RELOAD and Controller.reload_triggered:
            Controller.reload_triggered = False

        # implementation
        if gesture == Gest.V_GEST:
            Controller.flag = True
            if not is_clicking_transition:
                x, y = Controller.get_position(hand_result)
                Controller.last_aim_pos = (x, y)
                pyautogui.moveTo(x, y, duration = 0)

        elif gesture == Gest.FIST:
            x, y = Controller.get_position(hand_result)
            Controller.last_aim_pos = (x, y)
            if not Controller.grabflag : 
                Controller.grabflag = True
                pyautogui.mouseDown(button = "left")
            pyautogui.moveTo(x, y, duration = 0)

        elif gesture == Gest.MID and Controller.flag:
            if Controller.last_aim_pos is not None:
                pyautogui.click(x=Controller.last_aim_pos[0], y=Controller.last_aim_pos[1])
            else:
                pyautogui.click()
            Controller.flag = False

        elif gesture == Gest.INDEX and Controller.flag:
            if Controller.last_aim_pos is not None:
                pyautogui.click(x=Controller.last_aim_pos[0], y=Controller.last_aim_pos[1], button='right')
            else:
                pyautogui.click(button='right')
            Controller.flag = False

        elif gesture == Gest.TWO_FINGER_CLOSED and Controller.flag:
            if Controller.last_aim_pos is not None:
                pyautogui.doubleClick(x=Controller.last_aim_pos[0], y=Controller.last_aim_pos[1])
            else:
                pyautogui.doubleClick()
            Controller.flag = False

        elif gesture == Gest.OK_RELOAD:
            now = time.monotonic()
            if not Controller.reload_triggered and (now - Controller.last_reload_time) >= Controller.reload_cooldown:
                Controller.reload_triggered = True
                Controller.last_reload_time = now
                pyautogui.hotkey('ctrl', 'r')
                if Controller.on_reload_callback is not None:
                    Controller.on_reload_callback()

        elif gesture == Gest.PINCH_MINOR:
            if Controller.pinchminorflag == False:
                Controller.pinch_control_init(hand_result)
                Controller.pinchminorflag = True
            Controller.pinch_control(hand_result, Controller.scrollHorizontal, Controller.scrollVertical)
        
        elif gesture == Gest.PINCH_MAJOR:
            if Controller.pinchmajorflag == False:
                Controller.pinch_control_init(hand_result)
                Controller.pinchmajorflag = True
            Controller.pinch_control(hand_result, Controller.changesystembrightness, Controller.changesystemvolume)
        return gesture
        
'''
----------------------------------------  Main Class  ----------------------------------------
    Entry point of Gesture Controller
'''


def _open_camera():
    """Finds and opens the first camera index/backend that actually delivers frames."""
    for idx in (0, 1, 2):
        for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
            cap = cv2.VideoCapture(idx, backend)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
            cap.set(cv2.CAP_PROP_FPS, 30)
            for _ in range(3):
                ok, frame = cap.read()
                if ok and frame is not None:
                    return cap
            cap.release()
    return None


GESTURE_GUIDE = [
    (Gest.V_GEST, "V-Sign (2 spread)", "Move Cursor"),
    (Gest.MID, "Middle Up (from V)", "Left Click"),
    (Gest.INDEX, "Index Up (from V)", "Right Click"),
    (Gest.TWO_FINGER_CLOSED, "2 Fingers Closed", "Double Click"),
    (Gest.FIST, "Closed Fist", "Drag & Drop"),
    (Gest.OK_RELOAD, "Index+Pinky (Rock)", "Reload (Ctrl+R)"),
    (Gest.PINCH_MINOR, "2-Hand Left Pinch", "Scroll V / H"),
    (Gest.PINCH_MAJOR, "Pinch + Move (Y/X)", "Volume / Bright"),
    (Gest.PALM, "Open Palm", "Neutral / Pause"),
]


class GestureController:
    """
    Handles camera, obtain landmarks from mediapipe, entry point
    for whole program.
    """
    gc_mode = 0
    cap = None
    CAM_HEIGHT = None
    CAM_WIDTH = None
    hr_major = None # Right Hand by default
    hr_minor = None # Left hand by default
    dom_hand = True

    _live_lock = threading.Lock()
    _last_jpeg_pub = 0.0
    latest_jpeg_b64 = None
    latest_status = "Idle"
    latest_gesture = None
    latest_action = "None"
    latest_armed = False

    def __init__(self, session_manager=None, show_window=True):
        """Initilaizes attributes."""
        self.session_manager = session_manager
        self.show_window = show_window
        Controller.on_reload_callback = session_manager.record_reload if session_manager is not None else None
        GestureController.cap = _open_camera()
        if GestureController.cap is not None and GestureController.cap.isOpened():
            GestureController.gc_mode = 1
            GestureController.CAM_HEIGHT = GestureController.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
            GestureController.CAM_WIDTH = GestureController.cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        else:
            GestureController.gc_mode = 0
            print("Error: Unable to open any working camera.")

    def get_live_snapshot():
        with GestureController._live_lock:
            return {
                "running": bool(GestureController.gc_mode),
                "frame_b64": GestureController.latest_jpeg_b64,
                "status": GestureController.latest_status,
                "gesture": GestureController.latest_gesture,
                "action": GestureController.latest_action,
                "armed": GestureController.latest_armed,
            }

    def _publish_live_frame(image, status_txt, active_gesture):
        action_map = {g: act for g, _, act in GESTURE_GUIDE}
        action_name = action_map.get(active_gesture, "Idle")
        gest_name = GestureController._gesture_label(active_gesture) if active_gesture is not None else "NONE"
        now = time.monotonic()
        b64 = None
        # Throttle browser JPEG encoding to ~12 FPS so cursor tracking runs at full speed
        if (now - GestureController._last_jpeg_pub) >= 0.08:
            GestureController._last_jpeg_pub = now
            resized = cv2.resize(image, (360, 270))
            cv2.rectangle(
                resized,
                (int(Controller.FRAME_X_MIN * 360), int(Controller.FRAME_Y_MIN * 270)),
                (int(Controller.FRAME_X_MAX * 360), int(Controller.FRAME_Y_MAX * 270)),
                (200, 160, 60),
                1,
            )
            if "LOCKED" in status_txt:
                cv2.rectangle(resized, (0, 0), (359, 269), (0, 0, 255), 5)
                cv2.rectangle(resized, (0, 0), (360, 30), (0, 0, 180), -1)
                cv2.putText(resized, status_txt, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)
            elif "Scanning" in status_txt:
                cv2.rectangle(resized, (0, 0), (359, 269), (255, 190, 40), 3)
                cv2.putText(resized, status_txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 220, 80), 2)
            else:
                cv2.putText(resized, status_txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (80, 255, 130), 2)
            ok, buf = cv2.imencode('.jpg', resized, [int(cv2.IMWRITE_JPEG_QUALITY), 55])
            if ok:
                b64 = base64.b64encode(buf.tobytes()).decode('ascii')
        with GestureController._live_lock:
            if b64 is not None:
                GestureController.latest_jpeg_b64 = b64
            GestureController.latest_status = status_txt
            GestureController.latest_gesture = gest_name
            GestureController.latest_action = action_name
            GestureController.latest_armed = bool(Controller.flag)

    def _extract_detected_hands(results):
        detected = []
        if HAS_MP_SOLUTIONS:
            if results.multi_hand_landmarks:
                for idx in range(min(2, len(results.multi_hand_landmarks))):
                    try:
                        hdict = MessageToDict(results.multi_handedness[idx])
                        label = hdict['classification'][0]['label']
                    except Exception:
                        label = "Right"
                    detected.append((label, results.multi_hand_landmarks[idx]))
        else:
            if results.hand_landmarks:
                for idx in range(min(2, len(results.hand_landmarks))):
                    try:
                        cat = results.handedness[idx][0]
                        label = (cat.category_name or cat.display_name or "Right").strip()
                    except Exception:
                        label = "Right"
                    detected.append((label, _LandmarkContainer(results.hand_landmarks[idx])))
        return detected
    
    def classify_hands(results):
        """
        sets 'hr_major', 'hr_minor' based on classification(left, right) of 
        hand obtained from mediapipe, uses 'dom_hand' to decide major and
        minor hand.
        """
        left, right = None, None
        if HAS_MP_SOLUTIONS:
            for idx in range(min(2, len(results.multi_hand_landmarks))):
                try:
                    handedness_dict = MessageToDict(results.multi_handedness[idx])
                    if handedness_dict['classification'][0]['label'] == 'Right':
                        right = results.multi_hand_landmarks[idx]
                    else:
                        left = results.multi_hand_landmarks[idx]
                except Exception:
                    pass
        else:
            for idx in range(min(2, len(results.hand_landmarks))):
                try:
                    cat = results.handedness[idx][0]
                    label = (cat.category_name or cat.display_name or "").strip()
                    wrapped = _LandmarkContainer(results.hand_landmarks[idx])
                    if label.lower() == 'right':
                        right = wrapped
                    else:
                        left = wrapped
                except Exception:
                    pass
        
        if GestureController.dom_hand == True:
            GestureController.hr_major = right
            GestureController.hr_minor = left
        else :
            GestureController.hr_major = left
            GestureController.hr_minor = right

    def _gesture_label(gest_val):
        if gest_val in Gest._value2member_map_:
            return Gest(gest_val).name
        return f"FINGERS({gest_val})"

    def _process_gestures(self, results, handmajor, handminor):
        if self.session_manager is not None:
            detected = GestureController._extract_detected_hands(results)
            allowed, auth_idx, auth_msg = self.session_manager.process_frame_hands(detected)
            if not allowed:
                Controller.release_active_inputs()
                return auth_msg, None, None

            # Single hand per locked session: always route through handmajor so Volume & Brightness work
            label, auth_hand = detected[auth_idx]
            handmajor.update_hand_result(auth_hand)
            handmajor.set_finger_state()
            gest_name = handmajor.get_gesture()
            transitioning = Controller.flag and handmajor.prev_gesture in (Gest.MID, Gest.INDEX, Gest.TWO_FINGER_CLOSED) and handmajor.frame_count >= 1
            eff = Controller.handle_controls(gest_name, handmajor.hand_result, transitioning)
            eff = eff if eff is not None else gest_name
            extra = ""
            if eff == Gest.PINCH_MAJOR:
                if Controller.pinch_axis == 'y' and Controller.last_vol_pct is not None:
                    extra = f" (Vol {Controller.last_vol_pct}%)"
                elif Controller.pinch_axis == 'x' and Controller.last_bright_pct is not None:
                    extra = f" (Bright {Controller.last_bright_pct}%)"
            return f"Locked({label}): {GestureController._gesture_label(eff)}{extra}", eff, auth_idx

        GestureController.classify_hands(results)
        handmajor.update_hand_result(GestureController.hr_major)
        handminor.update_hand_result(GestureController.hr_minor)

        handmajor.set_finger_state()
        handminor.set_finger_state()
        gest_name = handminor.get_gesture()

        if gest_name == Gest.PINCH_MINOR:
            eff = Controller.handle_controls(gest_name, handminor.hand_result)
            eff = eff if eff is not None else gest_name
            return f"Minor: {GestureController._gesture_label(eff)}", eff, None
        elif GestureController.hr_major is not None:
            gest_name = handmajor.get_gesture()
            transitioning = Controller.flag and handmajor.prev_gesture in (Gest.MID, Gest.INDEX, Gest.TWO_FINGER_CLOSED) and handmajor.frame_count >= 1
            eff = Controller.handle_controls(gest_name, handmajor.hand_result, transitioning)
            eff = eff if eff is not None else gest_name
            return f"Major: {GestureController._gesture_label(eff)}", eff, None
        elif GestureController.hr_minor is not None:
            # Allow single-hand control even if only the minor/left hand is visible
            transitioning = Controller.flag and handminor.prev_gesture in (Gest.MID, Gest.INDEX, Gest.TWO_FINGER_CLOSED) and handminor.frame_count >= 1
            eff = Controller.handle_controls(gest_name, handminor.hand_result, transitioning)
            eff = eff if eff is not None else gest_name
            return f"Single: {GestureController._gesture_label(eff)}", eff, None
        return "No Hand", None, None

    def _render_with_sidebar(image, status_txt, active_gesture):
        """Appends a live Pattern -> Action trainer menu bar to the right of the camera frame."""
        cam_h, cam_w = image.shape[:2]
        panel_w = 370
        target_h = max(cam_h, 480)
        if cam_h < target_h:
            pad = np.zeros((target_h - cam_h, cam_w, 3), dtype=np.uint8)
            cam_view = np.vstack([image, pad])
        else:
            cam_view = image

        cv2.rectangle(
            cam_view,
            (int(Controller.FRAME_X_MIN * cam_w), int(Controller.FRAME_Y_MIN * cam_h)),
            (int(Controller.FRAME_X_MAX * cam_w), int(Controller.FRAME_Y_MAX * cam_h)),
            (200, 160, 60),
            1,
        )
        cv2.putText(cam_view, status_txt, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 0), 2)

        panel = np.full((target_h, panel_w, 3), (28, 25, 22), dtype=np.uint8)
        cv2.line(panel, (0, 0), (0, target_h), (80, 90, 105), 2)

        # Header
        cv2.rectangle(panel, (0, 0), (panel_w, 52), (42, 36, 30), -1)
        cv2.putText(panel, "GestureFlow - Action Guide", (14, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (255, 220, 120), 2)
        armed_txt = "YES (Ready to Click)" if Controller.flag else "NO (Show V-Sign first)"
        armed_col = (120, 255, 160) if Controller.flag else (170, 175, 185)
        cv2.putText(panel, f"Clicks Armed: {armed_txt}", (14, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.44, armed_col, 1)

        # Live status strip
        cv2.rectangle(panel, (12, 60), (panel_w - 12, 92), (45, 42, 38), -1)
        cv2.rectangle(panel, (12, 60), (panel_w - 12, 92), (75, 85, 95), 1)
        cv2.putText(panel, f"Active: {status_txt}", (20, 81), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (120, 255, 160) if active_gesture is not None else (190, 190, 190), 1)

        # Table header
        y_top = 112
        cv2.putText(panel, "PATTERN", (16, y_top), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 170, 180), 1)
        cv2.putText(panel, "ACTION", (210, y_top), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 170, 180), 1)
        cv2.line(panel, (12, y_top + 6), (panel_w - 12, y_top + 6), (70, 75, 85), 1)

        row_h = 38
        y = y_top + 14
        for idx, (gest_enum, pattern_txt, action_txt) in enumerate(GESTURE_GUIDE):
            is_active = active_gesture == gest_enum
            bg = (35, 95, 45) if is_active else ((36, 33, 30) if idx % 2 == 0 else (31, 28, 25))
            cv2.rectangle(panel, (10, y), (panel_w - 10, y + row_h - 4), bg, -1)
            if is_active:
                cv2.rectangle(panel, (10, y), (panel_w - 10, y + row_h - 4), (100, 240, 140), 1)
            p_col = (240, 255, 240) if is_active else (215, 220, 225)
            a_col = (120, 255, 160) if is_active else (140, 200, 255)
            prefix = "> " if is_active else "  "
            cv2.putText(panel, prefix + pattern_txt, (14, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, p_col, 2 if is_active else 1)
            cv2.putText(panel, action_txt, (210, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.46, a_col, 2 if is_active else 1)
            y += row_h

        cv2.putText(panel, "Press [ENTER] in window to exit", (16, target_h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (150, 155, 165), 1)
        return np.hstack([cam_view, panel])

    def start(self):
        """
        Entry point of whole programm, caputres video frame and passes, obtains
        landmark from mediapipe and passes it to 'handmajor' and 'handminor' for
        controlling.
        """
        
        handmajor = HandRecog(HLabel.MAJOR)
        handminor = HandRecog(HLabel.MINOR)

        if GestureController.cap is None or not GestureController.cap.isOpened():
            GestureController.gc_mode = 0
            return

        try:
            if HAS_MP_SOLUTIONS:
                with mp_hands.Hands(max_num_hands=2, min_detection_confidence=0.5, min_tracking_confidence=0.5) as hands:
                    while GestureController.cap.isOpened() and GestureController.gc_mode:
                        success, image = GestureController.cap.read()

                        if not success:
                            print("Ignoring empty camera frame.")
                            continue
                        
                        image = cv2.cvtColor(cv2.flip(image, 1), cv2.COLOR_BGR2RGB)
                        image.flags.writeable = False
                        results = hands.process(image)
                        
                        image.flags.writeable = True
                        image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

                        if results.multi_hand_landmarks:
                            status_txt, active_gesture, auth_idx = self._process_gestures(results, handmajor, handminor)
                            for idx, hand_landmarks in enumerate(results.multi_hand_landmarks):
                                mp_drawing.draw_landmarks(image, hand_landmarks, mp_hands.HAND_CONNECTIONS)
                                if self.session_manager is not None and auth_idx is not None and idx != auth_idx:
                                    h_img, w_img = image.shape[:2]
                                    lm0 = hand_landmarks.landmark[9]
                                    cv2.putText(image, "IGNORED", (int(lm0.x * w_img) - 30, int(lm0.y * h_img)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                        else:
                            if self.session_manager is not None:
                                _, _, status_txt = self.session_manager.process_frame_hands([])
                            else:
                                status_txt = "No Hand"
                            Controller.release_active_inputs()
                            active_gesture = None
                        GestureController._publish_live_frame(image, status_txt, active_gesture)
                        if self.show_window:
                            display_frame = GestureController._render_with_sidebar(image, status_txt, active_gesture)
                            cv2.imshow('GestureFlow - Gesture Controller', display_frame)
                            if cv2.waitKey(1) & 0xFF == 13:
                                break
            else:
                latest_result_lock = threading.Lock()
                latest_result_state = {"result": None, "seq": 0}
                last_processed_seq = 0
                status_txt, active_gesture = "No Hand", None

                def _on_live_result(result, output_image, timestamp_ms):
                    with latest_result_lock:
                        latest_result_state["result"] = result
                        latest_result_state["seq"] += 1

                # Keep num_hands=2 so an authorized hand still works even if a second hand enters
                target_hands = 2
                options = mp_vision.HandLandmarkerOptions(
                    base_options=mp_tasks.BaseOptions(model_asset_path=_ensure_hand_landmarker_model()),
                    running_mode=mp_vision.RunningMode.LIVE_STREAM,
                    num_hands=target_hands,
                    min_hand_detection_confidence=0.45,
                    min_hand_presence_confidence=0.45,
                    min_tracking_confidence=0.5,
                    result_callback=_on_live_result,
                )
                last_timestamp_ms = 0
                last_infer_ts = 0.0
                auth_idx = None
                with mp_vision.HandLandmarker.create_from_options(options) as landmarker:
                    while GestureController.cap.isOpened() and GestureController.gc_mode:
                        success, image = GestureController.cap.read()

                        if not success:
                            print("Ignoring empty camera frame.")
                            continue

                        flipped = cv2.flip(image, 1)
                        now_mono = time.monotonic()
                        # Keep camera drained at 30 FPS; run MediaPipe at 480x360 for crisp landmarks
                        if (now_mono - last_infer_ts) >= 0.03:
                            last_infer_ts = now_mono
                            infer_rgb = cv2.cvtColor(cv2.resize(flipped, (480, 360)), cv2.COLOR_BGR2RGB)
                            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=infer_rgb)
                            now_ms = int(now_mono * 1000)
                            timestamp_ms = max(last_timestamp_ms + 1, now_ms)
                            last_timestamp_ms = timestamp_ms
                            try:
                                landmarker.detect_async(mp_image, timestamp_ms)
                            except Exception:
                                pass

                        with latest_result_lock:
                            res_seq = latest_result_state["seq"]
                            results = latest_result_state["result"]

                        image = flipped
                        if results is not None and results.hand_landmarks:
                            if res_seq != last_processed_seq:
                                last_processed_seq = res_seq
                                status_txt, active_gesture, auth_idx = self._process_gestures(results, handmajor, handminor)
                            for idx, hand_landmarks in enumerate(results.hand_landmarks):
                                is_unauth = (self.session_manager is not None and self.session_manager.state != "SCANNING" and idx != auth_idx)
                                spec = mp_vision.drawing_utils.DrawingSpec(color=(0, 0, 255) if is_unauth else (0, 220, 80), thickness=2, circle_radius=2)
                                mp_vision.drawing_utils.draw_landmarks(
                                    image,
                                    hand_landmarks,
                                    mp_vision.HandLandmarksConnections.HAND_CONNECTIONS,
                                    landmark_drawing_spec=spec,
                                    connection_drawing_spec=spec,
                                )
                                if is_unauth:
                                    h_img, w_img = image.shape[:2]
                                    lm9 = hand_landmarks[9]
                                    cv2.putText(image, "IGNORED", (int(lm9.x * w_img) - 30, int(lm9.y * h_img)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                        else:
                            if res_seq != last_processed_seq:
                                last_processed_seq = res_seq
                                if self.session_manager is not None:
                                    _, _, status_txt = self.session_manager.process_frame_hands([])
                                else:
                                    status_txt = "No Hand"
                                Controller.release_active_inputs()
                                active_gesture = None
                                auth_idx = None

                        GestureController._publish_live_frame(image, status_txt, active_gesture)
                        if self.show_window:
                            display_frame = GestureController._render_with_sidebar(image, status_txt, active_gesture)
                            cv2.imshow('GestureFlow - Gesture Controller', display_frame)
                            if cv2.waitKey(1) & 0xFF == 13:
                                break
        except KeyboardInterrupt:
            print("\nInterrupted by user (Ctrl+C). Closing GestureController...")
        finally:
            Controller.release_active_inputs()
            GestureController.gc_mode = 0
            if GestureController.cap is not None:
                GestureController.cap.release()
            if self.show_window:
                cv2.destroyAllWindows()

if __name__ == '__main__':
    from desktop_overlay import DesktopMenuOverlay
    overlay = DesktopMenuOverlay()
    overlay.start()
    gc1 = GestureController()
    try:
        gc1.start()
    except KeyboardInterrupt:
        GestureController.gc_mode = 0
    finally:
        overlay.stop()
