# GestureFlow - Voice & Chat Multimodal Interface
# Modified for GestureFlow (2026-12-07) under GNU GPL v3.
# Based on Gesture-Controlled-Virtual-Mouse (https://github.com/xenon-19/Gesture-Controlled-Virtual-Mouse).

import pyttsx3
import speech_recognition as sr
import sounddevice as sd
from datetime import date
import time
import webbrowser
import datetime
from pynput.keyboard import Key, Controller
import pyautogui
import sys
import os
import signal
from os import listdir
from os.path import isfile, join
from urllib.parse import quote_plus
import Gesture_Controller
#import Gesture_Controller_Gloved as Gesture_Controller
import app
from desktop_overlay import DesktopMenuOverlay
from threading import Thread


# -------------Object Initialization---------------
today = date.today()
r = sr.Recognizer()
keyboard = Controller()
try:
    engine = pyttsx3.init('sapi5')
except Exception:
    engine = pyttsx3.init()
voices = engine.getProperty('voices')
if voices:
    engine.setProperty('voice', voices[0].id)

# ----------------Variables------------------------
file_exp_status = False
files =[]
path = ''
is_awake = True  #Bot status

# ------------------Functions----------------------
def reply(audio):
    app.ChatBot.addAppMsg(audio)

    print(audio)
    engine.say(audio)
    engine.runAndWait()


def wish():
    hour = int(datetime.datetime.now().hour)

    if hour>=0 and hour<12:
        reply("Good Morning!")
    elif hour>=12 and hour<18:
        reply("Good Afternoon!")   
    else:
        reply("Good Evening!")  
        
    reply("I am GestureFlow, how may I help you?")

# Microphone abstraction (uses PyAudio if installed, else sounddevice)
class _SoundDeviceStream:
    """Raw PCM stream wrapper compatible with SpeechRecognition.Recognizer.listen."""

    def __init__(self, sample_rate, chunk_size):
        self._raw = sd.RawInputStream(
            samplerate=sample_rate,
            blocksize=chunk_size,
            channels=1,
            dtype="int16",
        )
        self._raw.start()

    def read(self, size):
        data, _ = self._raw.read(size)
        return bytes(data)

    def close(self):
        try:
            self._raw.stop()
        finally:
            self._raw.close()


class _SoundDeviceMicrophone(sr.AudioSource):
    """Drop-in sr.Microphone alternative backed by sounddevice (no PyAudio needed)."""

    def __init__(self, sample_rate=16000, chunk_size=1024):
        self.SAMPLE_RATE = sample_rate
        self.SAMPLE_WIDTH = 2
        self.CHUNK = chunk_size
        self.stream = None

    def __enter__(self):
        assert self.stream is None, "This audio source is already inside a context manager"
        self.stream = _SoundDeviceStream(self.SAMPLE_RATE, self.CHUNK)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if self.stream is not None:
            try:
                self.stream.close()
            finally:
                self.stream = None


def _open_microphone():
    """Returns sr.Microphone when PyAudio is available, else _SoundDeviceMicrophone."""
    try:
        return sr.Microphone()
    except AttributeError:
        return _SoundDeviceMicrophone()


# Set Microphone parameters
try:
    with _open_microphone():
        r.energy_threshold = 500
        r.dynamic_energy_threshold = False
    mic_available = True
except Exception as mic_err:
    print(f"Microphone unavailable ({mic_err}); using chat text input only.")
    mic_available = False

app.ChatBot.mic_available = mic_available


def _start_session_camera():
    """Starts the hand-locked GestureController stream for the logged-in browser session."""
    if Gesture_Controller.GestureController.gc_mode:
        return
    gc = Gesture_Controller.GestureController(
        session_manager=app.ChatBot.session_manager,
        show_window=False,
    )
    if Gesture_Controller.GestureController.gc_mode:
        t = Thread(target=gc.start, daemon=True)
        t.start()
    else:
        reply("Unable to access webcam for hand scan.")


def _stop_session_camera():
    """Stops the GestureController loop on logout."""
    Gesture_Controller.GestureController.gc_mode = 0


app.ChatBot.on_login_callback = _start_session_camera
app.ChatBot.on_logout_callback = _stop_session_camera


# Audio to String
def record_audio(timeout=0.6):
    if not mic_available:
        time.sleep(0.2)
        return ''
    with _open_microphone() as source:
        r.pause_threshold = 0.8
        voice_data = ''
        try:
            audio = r.listen(source, timeout=timeout, phrase_time_limit=5)
        except sr.WaitTimeoutError:
            return ''

        try:
            voice_data = r.recognize_google(audio)
        except sr.RequestError:
            reply('Sorry my Service is down. Plz check your Internet connection')
        except sr.UnknownValueError:
            print('cant recognize')
        return voice_data.lower()


# Executes Commands (input: string)
def respond(voice_data):
    global file_exp_status, files, is_awake, path
    print(voice_data)
    app.ChatBot.addUserMsg(voice_data)
    voice_data = voice_data.replace('gestureflow', '').strip()

    # Exit always allowed on window close or explicit terminate
    if ('exit' in voice_data) or ('terminate' in voice_data):
        if Gesture_Controller.GestureController.gc_mode:
            Gesture_Controller.GestureController.gc_mode = 0
        app.ChatBot.close()
        sys.exit()

    # Enforce login + primary hand scan + active hand lock before running commands
    sess_state = app.ChatBot.session_manager.state
    if sess_state == "LOGGED_OUT":
        reply("Please log in through the GestureFlow browser window first.")
        return
    elif sess_state == "SCANNING":
        reply("Please finish scanning your primary hand in front of the camera first.")
        return
    elif sess_state == "LOCKED":
        reply("Session is locked due to an unauthorized hand. Show your enrolled hand to continue.")
        return

    if is_awake==False:
        if 'wake up' in voice_data:
            is_awake = True
            wish()

    # STATIC CONTROLS
    elif 'hello' in voice_data:
        wish()

    elif 'what is your name' in voice_data:
        reply('My name is GestureFlow!')

    elif 'date' in voice_data:
        reply(today.strftime("%B %d, %Y"))

    elif 'time' in voice_data:
        reply(str(datetime.datetime.now()).split(" ")[1].split('.')[0])

    elif 'search' in voice_data:
        query = voice_data.split('search', 1)[1].strip()
        if not query:
            reply('Please tell me what to search for')
            return
        reply('Searching for ' + query)
        url = 'https://google.com/search?q=' + quote_plus(query)
        try:
            webbrowser.get().open(url)
            reply('This is what I found Sir')
        except Exception:
            reply('Please check your Internet')

    elif 'location' in voice_data:
        reply('Which place are you looking for ?')
        temp_audio = record_audio(timeout=5)
        if not temp_audio:
            reply('I did not hear a location')
            return
        app.ChatBot.addUserMsg(temp_audio)
        reply('Locating...')
        url = 'https://google.nl/maps/place/' + quote_plus(temp_audio) + '/&amp;'
        try:
            webbrowser.get().open(url)
            reply('This is what I found Sir')
        except Exception:
            reply('Please check your Internet')

    elif ('bye' in voice_data) or ('by' in voice_data):
        reply("Good bye Sir! Have a nice day.")
        is_awake = False

    elif 'logout' in voice_data or 'log out' in voice_data:
        reply("Please enter your password in the Logout button to end this locked session.")

    # DYNAMIC CONTROLS
    elif 'reload' in voice_data or 'refresh' in voice_data:
        pyautogui.hotkey('ctrl', 'r')
        app.ChatBot.session_manager.record_reload()
        reply('Reloading')

    elif 'launch gesture recognition' in voice_data:
        if Gesture_Controller.GestureController.gc_mode:
            reply('Gesture recognition is already active')
        else:
            _start_session_camera()
            if Gesture_Controller.GestureController.gc_mode:
                reply('Launched Successfully')
            else:
                reply('Unable to access webcam')

    elif ('stop gesture recognition' in voice_data) or ('top gesture recognition' in voice_data):
        if Gesture_Controller.GestureController.gc_mode:
            Gesture_Controller.GestureController.gc_mode = 0
            reply('Gesture recognition stopped')
        else:
            reply('Gesture recognition is already inactive')
        
    elif 'copy' in voice_data:
        with keyboard.pressed(Key.ctrl):
            keyboard.press('c')
            keyboard.release('c')
        reply('Copied')
          
    elif 'page' in voice_data or 'pest'  in voice_data or 'paste' in voice_data:
        with keyboard.pressed(Key.ctrl):
            keyboard.press('v')
            keyboard.release('v')
        reply('Pasted')
        
    # File Navigation (Default Folder set to C://)
    elif 'list' in voice_data:
        counter = 0
        path = 'C://'
        files = listdir(path)
        filestr = ""
        for f in files:
            counter+=1
            print(str(counter) + ':  ' + f)
            filestr += str(counter) + ':  ' + f + '<br>'
        file_exp_status = True
        reply('These are the files in your root directory')
        app.ChatBot.addAppMsg(filestr)
        
    elif file_exp_status == True:
        counter = 0   
        if 'open' in voice_data:
            try:
                file_idx = int(voice_data.split(' ')[-1]) - 1
                if file_idx < 0 or file_idx >= len(files):
                    raise IndexError("File index out of range")
                target_name = files[file_idx]
            except (ValueError, IndexError):
                reply('Please specify a valid file number')
                return

            if isfile(join(path, target_name)):
                os.startfile(join(path, target_name))
                file_exp_status = False
            else:
                try:
                    next_path = path + target_name + '//'
                    next_files = listdir(next_path)
                    path = next_path
                    files = next_files
                    filestr = ""
                    for f in files:
                        counter+=1
                        filestr += str(counter) + ':  ' + f + '<br>'
                        print(str(counter) + ':  ' + f)
                    reply('Opened Successfully')
                    app.ChatBot.addAppMsg(filestr)
                    
                except Exception:
                    reply('You do not have permission to access this folder')
                                    
        elif 'back' in voice_data:
            filestr = ""
            if path == 'C://':
                reply('Sorry, this is the root directory')
            else:
                a = path.split('//')[:-2]
                path = '//'.join(a)
                path += '//'
                files = listdir(path)
                for f in files:
                    counter+=1
                    filestr += str(counter) + ':  ' + f + '<br>'
                    print(str(counter) + ':  ' + f)
                reply('ok')
                app.ChatBot.addAppMsg(filestr)
        else:
            reply('I am not functioned to do this !')
                   
    else: 
        reply('I am not functioned to do this !')

# ------------------Driver Code--------------------
def _voice_listener_worker():
    """Keeps a single mic stream open while session is ACTIVE instead of reopening every 0.6s."""
    while True:
        if not mic_available or app.ChatBot.session_manager.state != "ACTIVE":
            time.sleep(0.25)
            continue
        try:
            with _open_microphone() as source:
                r.pause_threshold = 0.8
                while app.ChatBot.session_manager.state == "ACTIVE":
                    try:
                        audio = r.listen(source, timeout=0.8, phrase_time_limit=5)
                        voice_data = r.recognize_google(audio).lower()
                        if 'gestureflow' in voice_data:
                            app.ChatBot.userinputQueue.put(voice_data)
                    except sr.WaitTimeoutError:
                        continue
                    except sr.UnknownValueError:
                        continue
                    except sr.RequestError:
                        time.sleep(1.0)
        except Exception as exc:
            print(f"Voice listener paused: {exc}")
            time.sleep(1.0)


_desktop_overlay = None


def _shutdown():
    """Stops gesture tracking, desktop overlay, and browser UI cleanly."""
    Gesture_Controller.GestureController.gc_mode = 0
    if _desktop_overlay is not None:
        _desktop_overlay.stop()
    app.ChatBot.close()


def main():
    global _desktop_overlay
    stop_requested = False

    def _on_sigint(signum, frame):
        nonlocal stop_requested
        stop_requested = True
        _shutdown()

    signal.signal(signal.SIGINT, _on_sigint)

    _desktop_overlay = DesktopMenuOverlay(session_manager=app.ChatBot.session_manager)
    _desktop_overlay.start()

    t1 = Thread(target=app.ChatBot.start, daemon=True)
    t1.start()

    # Lock main thread until Chatbot has started or failed
    while not stop_requested and not app.ChatBot.started and not app.ChatBot.start_failed:
        time.sleep(0.2)

    if stop_requested:
        _shutdown()
        return

    if app.ChatBot.start_failed:
        print("Warning: Chat UI failed to launch; running in console/voice mode.")

    if mic_available:
        t_voice = Thread(target=_voice_listener_worker, daemon=True)
        t_voice.start()

    wish()
    try:
        while not stop_requested:
            try:
                # Timeout lets Windows Python deliver Ctrl+C (SIGINT) promptly
                voice_data = app.ChatBot.popUserInput(timeout=0.2)
            except app.Empty:
                continue

            if 'gestureflow' in voice_data:
                try:
                    respond(voice_data)
                except SystemExit:
                    reply("Exit Successfull")
                    break
                except Exception as exc:
                    print(f"Error handling command: {exc}")
    except KeyboardInterrupt:
        print("\nInterrupted by user (Ctrl+C). Exiting GestureFlow...")
    finally:
        _shutdown()
        time.sleep(0.2)
        os._exit(0)


if __name__ == '__main__':
    main()
        


