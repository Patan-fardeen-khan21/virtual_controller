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
import sys
import os
from os import listdir
from os.path import isfile, join
from urllib.parse import quote_plus
import Gesture_Controller
#import Gesture_Controller_Gloved as Gesture_Controller
import app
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

    elif ('exit' in voice_data) or ('terminate' in voice_data):
        if Gesture_Controller.GestureController.gc_mode:
            Gesture_Controller.GestureController.gc_mode = 0
        app.ChatBot.close()
        #sys.exit() always raises SystemExit, Handle it in main loop
        sys.exit()
        
    
    # DYNAMIC CONTROLS
    elif 'launch gesture recognition' in voice_data:
        if Gesture_Controller.GestureController.gc_mode:
            reply('Gesture recognition is already active')
        else:
            gc = Gesture_Controller.GestureController()
            if Gesture_Controller.GestureController.gc_mode:
                t = Thread(target=gc.start, daemon=True)
                t.start()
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
def main():
    t1 = Thread(target=app.ChatBot.start, daemon=True)
    t1.start()

    # Lock main thread until Chatbot has started or failed
    while not app.ChatBot.started and not app.ChatBot.start_failed:
        time.sleep(0.2)

    if app.ChatBot.start_failed:
        print("Warning: Chat UI failed to launch; running in console/voice mode.")

    wish()
    while True:
        if app.ChatBot.isUserInput():
            # take input from GUI
            voice_data = app.ChatBot.popUserInput()
        else:
            # take input from Voice
            voice_data = record_audio()

        # process voice_data
        if 'gestureflow' in voice_data:
            try:
                # Handle sys.exit()
                respond(voice_data)
            except SystemExit:
                reply("Exit Successfull")
                break
            except Exception as exc:
                print(f"Error handling command: {exc}")


if __name__ == '__main__':
    main()
        


