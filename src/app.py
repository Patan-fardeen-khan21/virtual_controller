import eel
import os
from queue import Queue

class ChatBot:

    started = False
    start_failed = False
    userinputQueue = Queue()

    def isUserInput():
        return not ChatBot.userinputQueue.empty()

    def popUserInput():
        return ChatBot.userinputQueue.get()

    def close_callback(route, websockets):
        ChatBot.started = False
        ChatBot.userinputQueue.put("gestureflow exit")

    @eel.expose
    def getUserInput(msg):
        ChatBot.userinputQueue.put(msg)
        print(msg)
    
    def close():
        ChatBot.started = False
    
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
                    size=(350, 480),
                    position=(10, 100),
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
                eel.sleep(0.5)
            except Exception:
                break
