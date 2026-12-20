import os
import re
import json
import subprocess
import sys
import threading
import time
import webbrowser
import ctypes
from difflib import get_close_matches
from ctypes import wintypes
from datetime import datetime
from tkinter import END, Button, Frame, Label, Entry, Scrollbar, Text, Tk

try:
    import pyttsx3
except Exception as exc:
    pyttsx3 = None
    PYTTSX3_ERROR = exc
else:
    PYTTSX3_ERROR = None

try:
    import speech_recognition as sr
except Exception as exc:
    sr = None
    SPEECH_RECOGNITION_ERROR = exc
else:
    SPEECH_RECOGNITION_ERROR = None

try:
    import numpy as np
    import sounddevice as sd
except Exception as exc:
    np = None
    sd = None
    AUDIO_ERROR = exc
else:
    AUDIO_ERROR = None


class VoiceAssistant:
    def __init__(self, log_callback, status_callback):
        self.log_callback = log_callback
        self.status_callback = status_callback
        self.listening = False
        self.listener_thread = None
        self.speaking = False
        self.recognizer = sr.Recognizer() if sr else None
        self.speech_engine = None
        self.command_config = {}
        self.load_command_config()

        if pyttsx3:
            try:
                self.speech_engine = pyttsx3.init()
                self.speech_engine.setProperty("rate", 175)
            except Exception as exc:
                self.log_callback(f"Text-to-speech unavailable: {exc}")

    def get_command_config_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "commands.json")

    def load_command_config(self):
        path = self.get_command_config_path()
        try:
            with open(path, "r", encoding="utf-8") as config_file:
                loaded = json.load(config_file)
            if not isinstance(loaded, dict):
                raise ValueError("The command configuration must be a JSON object.")
            self.command_config = loaded
            self.log_callback(f"Loaded command configuration: {path}")
        except FileNotFoundError:
            self.command_config = {}
            self.log_callback("No commands.json found; using built-in commands.")
        except json.JSONDecodeError as exc:
            self.command_config = {}
            self.log_callback(f"Invalid commands.json at line {exc.lineno}: {exc.msg}")
        except Exception as exc:
            self.command_config = {}
            self.log_callback(f"Could not load commands.json: {exc}")

    def say(self, text):
        self.log_callback(f"Agent: {text}")
        if self.speech_engine:
            try:
                self.speaking = True
                self.speech_engine.say(text)
                self.speech_engine.runAndWait()
            except Exception:
                pass
            finally:
                self.speaking = False

    def start(self):
        if not sr:
            self.say("Speech recognition is not installed.")
            self.log_callback(
                f"Import error: {SPEECH_RECOGNITION_ERROR or 'SpeechRecognition not found'}"
            )
            self.status_callback("Stopped")
            return
        if sd is None or np is None:
            self.say("Sounddevice or NumPy is not installed.")
            self.log_callback(f"Import error: {AUDIO_ERROR or 'Audio modules not found'}")
            self.log_callback(
                "Install the dependencies with: pip install -r "
                r"C:\repository\AI_Agent\Agent_01\requirements.txt"
            )
            self.status_callback("Stopped")
            return
        if self.listening:
            return

        self.listening = True
        self.status_callback("Listening")
        self.listener_thread = threading.Thread(target=self.listen_loop, daemon=True)
        self.listener_thread.start()

    def stop(self):
        self.listening = False
        self.status_callback("Stopped")

    def record_utterance(self):
        if sd is None or np is None:
            raise OSError("Sounddevice or NumPy is not installed.")
        if self.speaking:
            return None

        default_input = sd.default.device[0]
        if default_input is None or default_input < 0:
            raise OSError("No microphone input device is available.")

        sample_rate = 16000
        recording = sd.rec(
            frames=sample_rate * 5,
            samplerate=sample_rate,
            channels=1,
            dtype="int16",
            device=default_input,
        )
        sd.wait()
        recording = np.ascontiguousarray(recording).reshape(-1)

        rms = float(np.sqrt(np.mean(recording.astype(np.float32) ** 2)))
        if rms < 300.0:
            return None

        return sr.AudioData(recording.astype(np.int16).tobytes(), sample_rate, 2)

    def listen_loop(self):
        while self.listening:
            try:
                self.status_callback("Listening")
                audio = self.record_utterance()
                if audio is None:
                    continue

                self.status_callback("Recognizing")
                command = self.recognizer.recognize_google(audio)
                self.log_callback(f"You: {command}")
                self.handle_command(command)
                if self.listening:
                    self.status_callback("Listening")
                    time.sleep(0.75)
            except sr.WaitTimeoutError:
                self.status_callback("Listening")
            except sr.UnknownValueError:
                self.status_callback("Listening")
                self.log_callback("Could not understand that command.")
            except sr.RequestError as exc:
                self.say("Speech recognition service is unavailable.")
                self.log_callback(str(exc))
                self.stop()
            except OSError as exc:
                self.say("No usable microphone was found.")
                self.log_callback(str(exc))
                self.stop()
            except Exception as exc:
                self.log_callback(f"Error: {exc}")
                self.status_callback("Listening")

    def app_commands(self):
        apps = {
            "notepad": ("notepad.exe", "notepad"),
            "calculator": ("calc.exe", "calculator"),
            "paint": ("mspaint.exe", "mspaint"),
            "task manager": ("taskmgr.exe", "taskmgr"),
            "command prompt": ("cmd.exe", "cmd"),
            "terminal": ("cmd.exe", "cmd"),
            "chrome": ("chrome.exe", "chrome"),
            "google chrome": ("chrome.exe", "chrome"),
            "edge": ("msedge.exe", "msedge"),
            "microsoft edge": ("msedge.exe", "msedge"),
            "visual studio code": ("code.exe", "Code"),
            "vs code": ("code.exe", "Code"),
            "file explorer": ("explorer.exe", "explorer"),
            "explorer": ("explorer.exe", "explorer"),
            "control panel": ("control.exe", "control"),
            "settings": ("ms-settings:", "SystemSettings"),
            "wordpad": ("write.exe", "wordpad"),
            "registry editor": ("regedit.exe", "regedit"),
            "task scheduler": ("taskschd.msc", "mmc"),
            "device manager": ("devmgmt.msc", "mmc"),
            "disk management": ("diskmgmt.msc", "mmc"),
            "services": ("services.msc", "mmc"),
            "computer management": ("compmgmt.msc", "mmc"),
        }
        configured_apps = self.command_config.get("applications", {})
        if isinstance(configured_apps, dict):
            for name, settings in configured_apps.items():
                if not isinstance(name, str) or not isinstance(settings, dict):
                    continue
                executable = settings.get("open")
                process_name = settings.get("close", os.path.splitext(os.path.basename(executable))[0] if executable else "")
                if executable:
                    apps[name.lower()] = (executable, process_name)
        return apps

    def known_location(self, name):
        locations = {
            "desktop": os.path.join(os.path.expanduser("~"), "Desktop"),
            "documents": os.path.join(os.path.expanduser("~"), "Documents"),
            "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
            "pictures": os.path.join(os.path.expanduser("~"), "Pictures"),
            "videos": os.path.join(os.path.expanduser("~"), "Videos"),
            "music": os.path.join(os.path.expanduser("~"), "Music"),
            "home": os.path.expanduser("~"),
            "c drive": "C:\\",
            "c": "C:\\",
        }
        return locations.get(name)

    def clean_name(self, name):
        name = re.sub(r"\s+(?:please|now)$", "", name).strip()
        return re.sub(r'[<>:"/\\|?*]', "", name).strip()

    def find_folder(self, name):
        name = self.clean_name(name)
        if os.path.isabs(name) and os.path.isdir(name):
            return os.path.normpath(name)

        location = self.known_location(name)
        if location and os.path.isdir(location):
            return location

        if name.lower().startswith("c:\\"):
            candidate = name
            if os.path.isdir(candidate):
                return os.path.normpath(candidate)

        for base in ("C:\\Users", "C:\\"):
            if not os.path.exists(base):
                continue
            max_depth = 4 if base == "C:\\Users" else 3
            for root, dirs, _files in os.walk(base):
                depth = os.path.relpath(root, base).count(os.sep)
                if depth >= max_depth:
                    dirs[:] = []
                exact = [d for d in dirs if d.lower() == name.lower()]
                if exact:
                    return os.path.join(root, exact[0])
                if depth < max_depth:
                    partial = [d for d in dirs if name.lower() in d.lower()]
                    if partial:
                        return os.path.join(root, partial[0])

        return None

    def open_target(self, text, apps):
        target = re.sub(
            r"^(?:open|launch|start|show|run|execute|bring\s+up)\s+",
            "",
            text,
        ).strip()
        target = re.sub(r"\s+(?:please|now)$", "", target).strip()

        c_folder_match = re.match(
            r"^(?:the\s+)?(?:folder\s+)?(.+?)(?:\s+(?:in|inside|on)\s+(?:the\s+)?)?c(?:\s*:\s*|\s+drive)\b",
            target,
        )
        if c_folder_match:
            folder_name = c_folder_match.group(1).strip()
            candidate = self.find_folder(folder_name)
            if candidate:
                os.startfile(candidate)
                self.say(f"Opening {folder_name}.")
                return True
            self.say(f"I could not find folder {folder_name} on C drive.")
            return True

        c_drive_folder_match = re.match(
            r"^(?:the\s+)?c(?:\s*:\s*|\s+drive)\s+(?:folder\s+)?(.+)$",
            target,
        )
        if c_drive_folder_match:
            folder_name = c_drive_folder_match.group(1).strip()
            candidate = self.find_folder(folder_name)
            if candidate:
                os.startfile(candidate)
                self.say(f"Opening {folder_name}.")
                return True

        drive_match = re.match(r"^(?:the\s+)?([a-z])(?:\s*:|\s+drive)\b", target)
        if drive_match:
            drive = drive_match.group(1).upper()
            drive_path = drive + ":\\"
            if os.path.isdir(drive_path):
                os.startfile(drive_path)
                self.say(f"Opening {drive} drive.")
                return True

        for app_name, (executable, process_name) in apps.items():
            if target == app_name or target.startswith(app_name + " "):
                subprocess.Popen(executable, shell=True)
                self.say(f"Opening {app_name}.")
                return True

        location = self.known_location(target)
        if location and os.path.exists(location):
            os.startfile(location)
            self.say(f"Opening {target}.")
            return True

        folder_match = re.match(
            r"(?:the\s+)?folder\s+(.+?)(?:\s+(?:in|inside|on)\s+(?:the\s+)?(.+))?$",
            target,
        )
        if folder_match:
            folder_name = folder_match.group(1).strip()
            location_hint = folder_match.group(2)
            if location_hint:
                base = self.known_location(location_hint)
                if base and os.path.isdir(base):
                    candidate = os.path.join(base, folder_name)
                    if os.path.isdir(candidate):
                        os.startfile(candidate)
                        self.say(f"Opening {folder_name}.")
                        return True

            candidate = self.find_folder(folder_name)
            if candidate:
                os.startfile(candidate)
                self.say(f"Opening {folder_name}.")
                return True

        candidate = self.find_folder(target)
        if candidate:
            os.startfile(candidate)
            self.say(f"Opening {target}.")
            return True

        file_candidate = self.find_text_file(target)
        if file_candidate:
            os.startfile(file_candidate)
            self.say(f"Opening {os.path.basename(file_candidate)}.")
            return True

        site_match = re.search(
            r"((?:https?://)?(?:www\.)?[a-z0-9-]+\.[a-z]{2,}(?:/[^\s]*)?)",
            target,
        )
        if site_match:
            site = site_match.group(1)
            url = site if site.startswith("http") else "https://" + site
            webbrowser.open(url)
            self.say("Opening the website.")
            return True

        self.say(f"I could not find {target}.")
        return True

    def close_target(self, target, apps):
        target = re.sub(r"\s+(?:please|now)$", "", target).strip()

        for app_name, (executable, process_name) in apps.items():
            if target == app_name or target.startswith(app_name + " "):
                subprocess.run(
                    ["taskkill", "/F", "/T", "/IM", process_name + ".exe"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self.say(f"Closed {app_name}.")
                return True

        drive_match = re.match(r"(?:the\s+)?([a-z])(?:\s*:\s*|\s+drive)\b", target)
        if drive_match:
            drive = drive_match.group(1).upper()
            if self.close_drive(drive):
                self.say(f"Closed {drive} drive.")
            else:
                self.say(f"I could not find an open window for {drive} drive.")
            return True

        if target in {"google", "chrome", "google chrome"}:
            subprocess.run(
                ["taskkill", "/F", "/T", "/IM", "chrome.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.say("Closed Google Chrome.")
            return True

        if target in {"youtube", "edge", "microsoft edge"}:
            subprocess.run(
                ["taskkill", "/F", "/T", "/IM", "msedge.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.say("Closed Microsoft Edge.")
            return True

        if target in {"agent", "agent 01", "this app", "agent one"}:
            self.say("Closing Agent_01.")
            self.stop()
            if getattr(self, "root", None):
                self.root.after(0, self.root.quit)
            return True

        if target.startswith("folder "):
            folder_name = target[len("folder "):].strip()
            if self.close_window(folder_name):
                self.say(f"Closed {folder_name}.")
            else:
                self.say(f"I could not find an open window for {folder_name}.")
            return True

        if target.startswith("file "):
            target = target[len("file "):].strip()

        if self.close_window(target):
            self.say(f"Closed {target}.")
            return True

        self.say(f"I could not close {target}.")
        return True

    def close_window(self, title_match):
        title_match = title_match.lower()
        closed = False
        callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enum_callback(hwnd, _lparam):
            nonlocal closed
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value.lower()
            if title_match in title:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
                closed = True
            return True

        ctypes.windll.user32.EnumWindows(callback(enum_callback), 0)
        return closed

    def close_drive(self, drive):
        drive = drive.upper()
        drive_path = drive + ":"
        closed = False

        try:
            import win32com.client

            shell_windows = win32com.client.Dispatch("Shell.Application").Windows()
            for window in list(shell_windows):
                try:
                    location = window.LocationURL
                    if location:
                        location_path = location.replace("file:///", "").replace("/", "\\")
                        if location_path.rstrip("\\").lower() == drive_path.lower():
                            window.Quit()
                            closed = True
                except Exception:
                    pass
        except Exception:
            pass

        title_options = (
            f"{drive}:\\",
            f"Local Disk ({drive}:)",
            f"{drive}:",
        )
        for title in title_options:
            if self.close_window(title):
                closed = True

        return closed

    def find_text_file(self, name):
        name = self.clean_name(name)
        if not name.lower().endswith(".txt"):
            name += ".txt"

        if os.path.isabs(name):
            return name if os.path.isfile(name) else None

        bases = [
            os.path.join(os.path.expanduser("~"), "Desktop"),
            os.path.join(os.path.expanduser("~"), "Documents"),
            os.path.join(os.path.expanduser("~"), "Downloads"),
            "C:\\",
        ]
        for base in bases:
            if not os.path.exists(base):
                continue
            for root, dirs, files in os.walk(base):
                if base == "C:\\":
                    dirs[:] = []
                if name.lower() in (file_name.lower() for file_name in files):
                    return os.path.join(root, name)
                if root.count(os.sep) - base.count(os.sep) >= 4:
                    dirs[:] = []
        return None

    def resolve_location(self, request):
        location_match = re.search(
            r"\s+(?:in|on|inside|at)\s+(.+)$",
            request,
        )
        if location_match:
            base_name = location_match.group(1).strip()
            name = request[:location_match.start()].strip()
            base = self.known_location(base_name)
            if base is None and re.match(r"^[a-z]:", base_name, re.I):
                base = base_name
            if base is None:
                base = self.find_folder(base_name)
            return name, base
        return request, os.path.join(os.path.expanduser("~"), "Desktop")

    def create_folder(self, request):
        request = re.sub(r"\s+(?:please|now)$", "", request).strip()
        folder_name, location = self.resolve_location(request)
        folder_name = self.clean_name(folder_name)
        if not folder_name:
            self.say("Please provide a folder name.")
            return
        if location is None:
            location = os.path.join(os.path.expanduser("~"), "Desktop")

        folder_path = os.path.join(location, folder_name)
        try:
            os.makedirs(folder_path, exist_ok=True)
        except PermissionError:
            fallback = os.path.join(os.path.expanduser("~"), "Desktop")
            folder_path = os.path.join(fallback, folder_name)
            os.makedirs(folder_path, exist_ok=True)
            self.say(f"C drive is protected. Created and opened folder {folder_name} on Desktop.")
            os.startfile(folder_path)
            return
        os.startfile(folder_path)
        self.say(f"Created and opened folder {folder_name}.")

    def create_text_file(self, request):
        request = re.sub(r"\s+(?:please|now)$", "", request).strip()
        file_request, location = self.resolve_location(request)
        file_name = self.clean_name(file_request)
        if not file_name:
            self.say("Please provide a file name.")
            return
        if not file_name.lower().endswith(".txt"):
            file_name += ".txt"
        if location is None:
            location = os.path.join(os.path.expanduser("~"), "Desktop")

        file_path = os.path.join(location, file_name)
        try:
            os.makedirs(location, exist_ok=True)
            if not os.path.exists(file_path):
                with open(file_path, "w", encoding="utf-8") as text_file:
                    text_file.write("")
        except (PermissionError, OSError):
            location = os.path.join(os.path.expanduser("~"), "Desktop")
            file_path = os.path.join(location, file_name)
            os.makedirs(location, exist_ok=True)
            if not os.path.exists(file_path):
                with open(file_path, "w", encoding="utf-8") as text_file:
                    text_file.write("")
            os.startfile(file_path)
            self.say(f"C drive is protected. Created and opened text file {file_name} on Desktop.")
            return
        os.startfile(file_path)
        self.say(f"Created and opened text file {file_name}.")

    def run_custom_command(self, text, apps):
        entries = self.command_config.get("custom_commands", [])
        if not isinstance(entries, list):
            return False

        for entry in entries:
            if not isinstance(entry, dict):
                continue

            phrases = entry.get("phrases", [])
            if isinstance(phrases, str):
                phrases = [phrases]
            if not isinstance(phrases, list):
                continue

            match_type = entry.get("match", "exact")
            matched = False
            for phrase in phrases:
                if not isinstance(phrase, str):
                    continue
                normalized_phrase = " ".join(phrase.lower().strip().split())
                if match_type == "contains":
                    matched = normalized_phrase in text
                elif match_type == "prefix":
                    matched = text.startswith(normalized_phrase)
                else:
                    matched = text == normalized_phrase
                if matched:
                    break

            if not matched:
                continue

            action = entry.get("action")
            response = entry.get("response")

            if action == "speak":
                self.say(response or "Command completed.")
            elif action == "open_url":
                url = entry.get("url")
                if not url:
                    self.say("This command has no website configured.")
                else:
                    webbrowser.open(url)
                    self.say(response or "Opening the website.")
            elif action == "open_app":
                target = str(entry.get("target", "")).lower()
                if target and target in apps:
                    executable, _process_name = apps[target]
                    subprocess.Popen(executable, shell=True)
                    self.say(response or f"Opening {target}.")
                else:
                    self.say(response or f"I could not find the configured app {target}.")
            elif action == "open_folder":
                folder = entry.get("path")
                if folder and os.path.isdir(folder):
                    os.startfile(folder)
                    self.say(response or "Opening the folder.")
                else:
                    self.say(response or "That folder does not exist.")
            elif action == "close_app":
                target = str(entry.get("target", "")).lower()
                if target in apps:
                    _executable, process_name = apps[target]
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/IM", process_name + ".exe"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    self.say(response or f"Closed {target}.")
                else:
                    self.say(response or f"I could not find the configured app {target}.")
            else:
                self.say(response or "That custom command has no supported action.")
            return True

        return False

    def handle_command(self, command):
        text = command.strip().lower()
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"[\u2019']", "", text)
        text = text.translate(str.maketrans("", "", ".,!?"))
        text = re.sub(
            r"^(?:hey\s+)?(?:agent(?:\s+01)?|assistant|computer)\s*[,:]?\s*",
            "",
            text,
        )
        text = re.sub(r"^(?:please|could you|can you)\s+", "", text)
        text = re.sub(r"\s+(?:please|now)$", "", text)
        text = re.sub(r"\b(?:would|do)\s+you\s+", "", text)
        text = re.sub(r"\bi(?: would)?\s+(?:like|want)\s+(?:you\s+)?to\s+", "", text)
        text = re.sub(r"\b(?:kindly|for me)\b", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(r"\b(?:sea|see)\s+drive\b", "c drive", text)
        text = re.sub(
            r"\b(?:show|open|give)\s+(?:me\s+)?(?:the\s+)?",
            "open ",
            text,
        )
        text = re.sub(r"\b(create|make)\s+(?:me\s+)?(?:a\s+)?", r"\1 ", text)

        open_verbs = r"(?:open|launch|start|show|run|execute|bring\s+up)"
        close_verbs = r"(?:close|shut|exit|kill|terminate)"
        create_verbs = r"(?:create|make|add|build|new)"
        search_verbs = r"(?:search|look\s+up|find)"

        if text in {"stop", "stop listening", "exit", "quit", "goodbye"}:
            self.say("Stopping. Goodbye.")
            self.stop()
            return

        if text in {"reload commands", "load commands", "refresh commands"}:
            self.load_command_config()
            self.say("Command configuration reloaded.")
            return

        apps = self.app_commands()
        if self.run_custom_command(text, apps):
            return
        close_match = re.match(rf"{close_verbs}\s+(?:down\s+|up\s+)?(.+)", text)
        if close_match:
            target = close_match.group(1).strip()
            if self.close_target(target, apps):
                return

        if re.match(rf"^{open_verbs}\s+(google|the google)\b", text):
            webbrowser.open("https://www.google.com")
            self.say("Opening Google.")
            return

        if re.match(rf"^{open_verbs}\s+(youtube|the youtube)\b", text):
            webbrowser.open("https://www.youtube.com")
            self.say("Opening YouTube.")
            return

        search_match = re.search(
            rf"(?:{search_verbs}\s+(?:google\s+)?(?:for\s+)?|google\s+search\s+for\s+)(.+)",
            text,
        )
        if search_match:
            query = search_match.group(1).strip()
            webbrowser.open("https://www.google.com/search?q=" + query.replace(" ", "+"))
            self.say(f"Searching Google for {query}.")
            return

        open_match = re.match(rf"^{open_verbs}\b(?:\s+)(.+)$", text)
        if open_match:
            target = open_match.group(1).strip()
            app_names = list(apps)
            if target in app_names:
                resolved_target = target
            else:
                close_matches = get_close_matches(target, app_names, n=1, cutoff=0.72)
                resolved_target = close_matches[0] if close_matches else target
            if resolved_target != target:
                self.say(f"I understood {resolved_target}.")
            if self.open_target("open " + resolved_target, apps):
                return

        folder_match = re.search(
            rf"{create_verbs}\s+(?:a\s+|the\s+)?(?:new\s+)?folder\s+(?:named\s+|called\s+|name\s+)?(.+)",
            text,
        )
        if folder_match:
            self.create_folder(folder_match.group(1))
            return

        file_match = re.search(
            rf"{create_verbs}\s+(?:a\s+|the\s+)?(?:new\s+)?(?:text\s+|txt\s+)?file\s+(?:(?:named|called|name)\s+)?(.+)",
            text,
        )
        if file_match:
            self.create_text_file(file_match.group(1))
            return

        if re.search(r"\b(what can you do|help|commands|supported commands)\b", text):
            self.say(
                "I can open or close drives, folders, files, apps, Google, YouTube, "
                "and create folders or text files."
            )
            return

        if re.search(r"\b(?:what(?:s| is| is the)|tell me the|give me the)\s+(?:the\s+)?time\b", text):
            now = datetime.now().strftime("%I:%M %p")
            self.say(f"The time is {now}.")
            return

        if re.search(r"\b(?:what(?:s| is| is the)|tell me the|give me the)\s+(?:the\s+)?(?:date|today date)\b", text) or "todays date" in text:
            today = datetime.now().strftime("%B %d, %Y")
            self.say(f"Today is {today}.")
            return

        self.log_callback(f"I heard: {command}")
        self.say(
            "I did not recognize that command. Try open C drive, close notepad, "
            "create folder Test, search google for a topic, or what is the time."
        )


class AgentWindow:
    def __init__(self):
        self.root = Tk()
        self.root.title("Agent_01")
        self.root.geometry("700x480")

        status_frame = Frame(self.root)
        status_frame.pack(fill="x", padx=10, pady=10)

        self.status_label = Label(status_frame, text="Stopped", width=20, anchor="w")
        self.status_label.pack(side="left")

        self.start_button = Button(status_frame, text="Start Listening", command=self.start_listening)
        self.start_button.pack(side="left", padx=5)
        self.stop_button = Button(status_frame, text="Stop Listening", command=self.stop_listening)
        self.stop_button.pack(side="left")

        typed_frame = Frame(self.root)
        typed_frame.pack(fill="x", padx=10)
        Label(typed_frame, text="Command:").pack(side="left")
        self.command_entry = Entry(typed_frame)
        self.command_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.command_entry.bind("<Return>", lambda _event: self.run_typed_command())
        Button(typed_frame, text="Run", command=self.run_typed_command).pack(side="left")

        output_frame = Frame(self.root)
        output_frame.pack(fill="both", expand=True, padx=10, pady=10)
        scrollbar = Scrollbar(output_frame)
        scrollbar.pack(side="right", fill="y")
        self.output = Text(output_frame, yscrollcommand=scrollbar.set)
        self.output.pack(fill="both", expand=True)
        scrollbar.config(command=self.output.yview)

        self.assistant = VoiceAssistant(self.log, self.set_status)
        self.log("Agent_01 is ready.")
        if sr is None:
            self.log(f"SpeechRecognition import failed: {SPEECH_RECOGNITION_ERROR}")
        if sd is None or np is None:
            self.log(f"Audio import failed: {AUDIO_ERROR}")
        self.log("Try: open C drive, open Google, open YouTube, or create folder Test.")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.assistant.root = self.root

        if sr is not None and sd is not None and np is not None:
            self.root.after(250, self.start_listening)

    def set_status(self, status):
        self.root.after(0, lambda: self.status_label.config(text=status))

    def log(self, message):
        def append():
            self.output.insert(END, message + "\n")
            self.output.see(END)

        self.root.after(0, append)

    def start_listening(self):
        self.assistant.start()

    def stop_listening(self):
        self.assistant.stop()

    def close(self):
        self.assistant.stop()
        self.root.destroy()

    def run_typed_command(self):
        command = self.command_entry.get().strip()
        if not command:
            return
        self.command_entry.delete(0, END)
        self.log(f"You: {command}")
        threading.Thread(target=self.assistant.handle_command, args=(command,), daemon=True).start()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if sr is None or sd is None or np is None:
        requirements = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements.txt")
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", requirements],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
        else:
            print("Could not install voice dependencies:")
            print(result.stdout)
            print(result.stderr)

    AgentWindow().run()