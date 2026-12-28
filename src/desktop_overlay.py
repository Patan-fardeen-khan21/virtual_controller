# GestureFlow - Persistent Clickable Desktop Menu Bar Overlay
# Modified for GestureFlow (2026-12-28) under GNU GPL v3.

import threading
import tkinter as tk
import webbrowser
import Gesture_Controller


class DesktopMenuOverlay:
    """
    Frameless, always-on-top desktop menu bar pill that stays visible over
    any active application and expands into a live GestureFlow details popup when clicked.
    """

    def __init__(self, session_manager=None, dashboard_url="http://localhost:27005/index.html"):
        self.session_manager = session_manager
        self.dashboard_url = dashboard_url
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._toggle_requested = False
        self._thread = None
        self._root = None
        self._expanded = False

        # Drag state
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._win_start_x = 0
        self._win_start_y = 0
        self._moved = False

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._ready_event.clear()
        self._thread = threading.Thread(target=self._run_tk, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()

    def request_toggle(self):
        self._toggle_requested = True

    def toggle_details(self, event=None):
        if self._moved:
            self._moved = False
            return
        self._expanded = not self._expanded
        if self._expanded:
            self._details_frame.pack(fill="x", padx=1, pady=(0, 1))
            self._toggle_btn.config(text="Details ▲")
        else:
            self._details_frame.pack_forget()
            self._toggle_btn.config(text="Details ▾")
        self._resize_to_content()

    def _resize_to_content(self):
        if self._root is None:
            return
        self._root.update_idletasks()
        w = 420
        h = self._container.winfo_reqheight()
        x = self._root.winfo_x()
        y = self._root.winfo_y()
        self._root.geometry(f"{w}x{h}+{x}+{y}")

    def _on_press(self, event):
        self._drag_start_x = event.x_root
        self._drag_start_y = event.y_root
        self._win_start_x = self._root.winfo_x()
        self._win_start_y = self._root.winfo_y()
        self._moved = False

    def _on_drag(self, event):
        dx = event.x_root - self._drag_start_x
        dy = event.y_root - self._drag_start_y
        if abs(dx) > 4 or abs(dy) > 4:
            self._moved = True
        self._root.geometry(f"+{self._win_start_x + dx}+{self._win_start_y + dy}")

    def _open_dashboard(self):
        try:
            webbrowser.open(self.dashboard_url)
        except Exception:
            pass

    def _run_tk(self):
        root = tk.Tk()
        self._root = root
        root.title("GestureFlow Menu Bar")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        try:
            root.attributes("-alpha", 0.94)
        except Exception:
            pass
        root.configure(bg="#1e293b")

        screen_w = root.winfo_screenwidth()
        init_x = max(20, (screen_w - 420) // 2)
        root.geometry(f"420x38+{init_x}+8")

        self._container = tk.Frame(root, bg="#0f172a", highlightbackground="#38bdf8", highlightthickness=1)
        self._container.pack(fill="both", expand=True)

        # Compact always-visible top menu bar
        bar = tk.Frame(self._container, bg="#0b1220", height=36)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        grip = tk.Label(bar, text="⠿", bg="#0b1220", fg="#64748b", font=("Segoe UI", 11), cursor="fleur")
        grip.pack(side="left", padx=(8, 4))

        self._dot = tk.Label(bar, text="●", bg="#0b1220", fg="#94a3b8", font=("Segoe UI", 11))
        self._dot.pack(side="left", padx=(0, 4))

        title = tk.Label(bar, text="GestureFlow", bg="#0b1220", fg="#38bdf8", font=("Segoe UI", 10, "bold"), cursor="hand2")
        title.pack(side="left")

        self._bar_action = tk.Label(bar, text="Idle", bg="#0b1220", fg="#e2e8f0", font=("Segoe UI", 9), cursor="hand2")
        self._bar_action.pack(side="left", padx=(10, 4), expand=True, fill="x")

        self._toggle_btn = tk.Button(
            bar,
            text="Details ▾",
            command=self.toggle_details,
            bg="#1e293b",
            fg="#7dd3fc",
            activebackground="#334155",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self._toggle_btn.pack(side="right", padx=(4, 8), pady=5)

        for widget in (grip, self._dot, title, self._bar_action):
            widget.bind("<ButtonPress-1>", self._on_press)
            widget.bind("<B1-Motion>", self._on_drag)
            if widget is not grip:
                widget.bind("<ButtonRelease-1>", self.toggle_details)

        # Expandable Details Popup
        self._details_frame = tk.Frame(self._container, bg="#0f172a", padx=10, pady=8)

        # Section 1: Session & Status
        self._session_lbl = tk.Label(
            self._details_frame,
            text="Session: Not logged in",
            bg="#1e293b",
            fg="#f8fafc",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
            padx=8,
            pady=5,
        )
        self._session_lbl.pack(fill="x", pady=(0, 4))

        self._live_lbl = tk.Label(
            self._details_frame,
            text="Gesture: NONE  |  Action: Idle  |  Armed: NO",
            bg="#172033",
            fg="#cbd5e1",
            font=("Segoe UI", 8),
            anchor="w",
            padx=8,
            pady=4,
        )
        self._live_lbl.pack(fill="x", pady=(0, 6))

        # Section 2: Pattern -> Action Table
        hdr = tk.Label(
            self._details_frame,
            text="PATTERN  →  ACTION",
            bg="#0f172a",
            fg="#94a3b8",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )
        hdr.pack(fill="x", pady=(2, 3))

        self._guide_rows = {}
        guide_box = tk.Frame(self._details_frame, bg="#0f172a")
        guide_box.pack(fill="x")
        for idx, (gest_enum, pattern_txt, action_txt) in enumerate(Gesture_Controller.GESTURE_GUIDE):
            row_bg = "#172033" if idx % 2 == 0 else "#111827"
            row = tk.Frame(guide_box, bg=row_bg, padx=6, pady=2)
            row.pack(fill="x", pady=1)
            p_lbl = tk.Label(row, text=pattern_txt, bg=row_bg, fg="#cbd5e1", font=("Segoe UI", 8), anchor="w")
            p_lbl.pack(side="left")
            a_lbl = tk.Label(row, text=action_txt, bg=row_bg, fg="#7dd3fc", font=("Segoe UI", 8, "bold"), anchor="e")
            a_lbl.pack(side="right")
            self._guide_rows[gest_enum.name] = (row, p_lbl, a_lbl, row_bg)

        # Section 3: Recent Events
        self._events_lbl = tk.Label(
            self._details_frame,
            text="Recent Events: None",
            bg="#0b1220",
            fg="#94a3b8",
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            padx=6,
            pady=4,
            wraplength=390,
        )
        self._events_lbl.pack(fill="x", pady=(6, 6))

        # Footer Buttons
        btn_row = tk.Frame(self._details_frame, bg="#0f172a")
        btn_row.pack(fill="x")
        tk.Button(
            btn_row,
            text="Open Web App",
            command=self._open_dashboard,
            bg="#0284c7",
            fg="#ffffff",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side="left")

        tk.Button(
            btn_row,
            text="Collapse",
            command=self.toggle_details,
            bg="#1e293b",
            fg="#e2e8f0",
            relief="flat",
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side="right", padx=(6, 0))

        tk.Button(
            btn_row,
            text="Hide Overlay",
            command=self.stop,
            bg="#7f1d1d",
            fg="#fecaca",
            relief="flat",
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side="right")

        self._resize_to_content()
        self._ready_event.set()
        root.after(100, self._refresh)
        try:
            root.mainloop()
        except Exception:
            pass
        finally:
            # Clear Tk widget references inside the same thread that created Tk
            self._root = None
            self._container = None
            self._details_frame = None
            self._guide_rows = {}
            self._dot = None
            self._bar_action = None
            self._toggle_btn = None
            self._session_lbl = None
            self._live_lbl = None
            self._events_lbl = None

    def _refresh(self):
        root = self._root
        if root is None:
            return
        if self._stop_event.is_set():
            try:
                root.quit()
                root.destroy()
            except Exception:
                pass
            return
        try:
            if self._toggle_requested:
                self._toggle_requested = False
                self.toggle_details()

            live = Gesture_Controller.GestureController.get_live_snapshot()
            sess = self.session_manager.snapshot() if self.session_manager is not None else None

            # Status dot + top pill summary
            if sess is not None:
                st = sess["state"]
                if st == "ACTIVE":
                    dot_col = "#22c55e"
                    sess_txt = f"User: {sess['display_name']} ({sess['enrolled_handedness']})  •  ID: {sess['session_id']}  •  Reloads: {sess['reload_count']}"
                    bar_txt = f"{live['action']} ({live['gesture'] or 'NONE'})"
                elif st == "LOCKED":
                    dot_col = "#ef4444"
                    sess_txt = f"LOCKED! Unauthorized hand blocked (Session {sess['session_id']})"
                    bar_txt = "LOCKED — Unauthorized Hand!"
                elif st == "SCANNING":
                    dot_col = "#eab308"
                    sess_txt = f"Scanning Primary Hand: {sess['scan_progress']}% ({sess['display_name']})"
                    bar_txt = f"Scanning Hand {sess['scan_progress']}%"
                else:
                    dot_col = "#94a3b8"
                    sess_txt = "Logged Out — Click 'Open Web App' to log in"
                    bar_txt = "Logged Out (Click Details)"
            else:
                dot_col = "#22c55e" if live["running"] else "#94a3b8"
                sess_txt = "Standalone Gesture Mode  •  Camera " + ("Live" if live["running"] else "Off")
                bar_txt = f"{live['action']} ({live['gesture'] or 'NONE'})" if live["running"] else "Camera Off"

            self._dot.config(fg=dot_col)
            self._bar_action.config(text=bar_txt, fg="#fecaca" if (sess and sess["state"] == "LOCKED") else "#e2e8f0")

            if self._expanded:
                self._session_lbl.config(text=sess_txt)
                armed_str = "YES" if live["armed"] else "NO"
                self._live_lbl.config(
                    text=f"Gesture: {live['gesture'] or 'NONE'}   |   Action: {live['action']}   |   Clicks Armed: {armed_str}"
                )

                active_name = live["gesture"]
                for g_name, (row, p_lbl, a_lbl, base_bg) in self._guide_rows.items():
                    if g_name == active_name:
                        row.config(bg="#14532d")
                        p_lbl.config(bg="#14532d", fg="#bbf7d0")
                        a_lbl.config(bg="#14532d", fg="#86efac")
                    else:
                        row.config(bg=base_bg)
                        p_lbl.config(bg=base_bg, fg="#cbd5e1")
                        a_lbl.config(bg=base_bg, fg="#7dd3fc")

                if sess is not None and sess["tamper_events"]:
                    lines = [f"[{ev['time']}] {ev['message']}" for ev in sess["tamper_events"][:3]]
                    self._events_lbl.config(text="\n".join(lines))
                else:
                    self._events_lbl.config(text=f"Status: {live['status']}")
        except Exception as exc:
            print(f"Overlay refresh warning: {exc}")
        finally:
            if not self._stop_event.is_set() and self._root is not None:
                root.after(120, self._refresh)
