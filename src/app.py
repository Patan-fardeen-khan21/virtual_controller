# GestureFlow - Eel Browser Application Bridge
# Modified for GestureFlow (2026-12-28) under GNU GPL v3.

import os
from queue import Empty, Queue
import eel
import Gesture_Controller
from hand_auth import HandSessionManager


class ChatBot:

    started = False
    start_failed = False
    mic_available = False
    userinputQueue = Queue()
    session_manager = HandSessionManager()
    on_login_callback = None
    on_logout_callback = None

    def isUserInput():
        return not ChatBot.userinputQueue.empty()

    def popUserInput(timeout=0.2):
        return ChatBot.userinputQueue.get(timeout=timeout)

    def close_callback(route, websockets):
        ChatBot.started = False
        Gesture_Controller.GestureController.gc_mode = 0
        ChatBot.userinputQueue.put("gestureflow exit")

    @eel.expose
    def getUserInput(msg):
        ChatBot.userinputQueue.put(msg)
        print(msg)

    @eel.expose
    def loginUser(username, password):
        ok, msg = ChatBot.session_manager.authenticate(username, password)
        if ok and ChatBot.on_login_callback is not None:
            ChatBot.on_login_callback()
        return {
            "ok": ok,
            "msg": msg,
            "session": ChatBot.session_manager.snapshot(),
        }

    @eel.expose
    def logoutUser(password):
        ok, msg = ChatBot.session_manager.logout(password)
        if ok:
            if ChatBot.on_logout_callback is not None:
                ChatBot.on_logout_callback()
            with Gesture_Controller.GestureController._live_lock:
                Gesture_Controller.GestureController.latest_jpeg_b64 = None
                Gesture_Controller.GestureController.latest_status = "Logged Out"
                Gesture_Controller.GestureController.latest_gesture = None
                Gesture_Controller.GestureController.latest_action = "None"
        return {
            "ok": ok,
            "msg": msg,
            "session": ChatBot.session_manager.snapshot(),
        }

    @eel.expose
    def rescanHand(password):
        if ChatBot.session_manager.session_id is None:
            return {"ok": False, "msg": "Not logged in."}
        from hand_auth import PRECONFIGURED_USERS
        user = PRECONFIGURED_USERS.get(ChatBot.session_manager.username or "")
        if not user or user["password"] != (password or ""):
            return {"ok": False, "msg": "Password required to re-scan primary hand."}
        ChatBot.session_manager.reset_hand_scan()
        return {
            "ok": True,
            "msg": "Primary hand reset. Scan your hand again.",
            "session": ChatBot.session_manager.snapshot(),
        }

    @eel.expose
    def getDashboardState():
        return {
            "session": ChatBot.session_manager.snapshot(),
            "live": Gesture_Controller.GestureController.get_live_snapshot(),
            "mic_available": ChatBot.mic_available,
        }

    def close():
        ChatBot.started = False
        Gesture_Controller.GestureController.gc_mode = 0

    def addUserMsg(msg):
        try:
            eel.addUserMsg(msg)
        except Exception:
            pass

    def addAppMsg(msg):
        try:
            eel.addAppMsg(msg)
        except Exception:
            pass

    def start():
        path = os.path.dirname(os.path.abspath(__file__))
        eel.init(os.path.join(path, 'web'), allowed_extensions=['.js', '.html'])
        started_ok = False
        for mode in ('chrome', 'edge', 'default'):
            try:
                eel.start(
                    'index.html',
                    mode=mode,
                    host='localhost',
                    port=27005,
                    block=False,
                    size=(1140, 740),
                    position=(60, 40),
                    disable_cache=True,
                    close_callback=ChatBot.close_callback,
                )
                started_ok = True
                break
            except Exception as exc:
                print(f"Eel failed to launch with mode='{mode}': {exc}")

        if not started_ok:
            ChatBot.start_failed = True
            return

        ChatBot.started = True
        while ChatBot.started:
            try:
                eel.sleep(0.25)
            except Exception:
                break
