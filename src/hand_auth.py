# GestureFlow - Classroom Authentication & Hand Biometric Lock
# Modified for GestureFlow (2026-12-28) under GNU GPL v3.

import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# Pre-configured classroom accounts: username -> {password, role, display_name}
PRECONFIGURED_USERS: Dict[str, Dict[str, str]] = {
    "trainer": {
        "password": "trainer123",
        "role": "Trainer",
        "display_name": "Class Trainer",
    },
    "student1": {
        "password": "student123",
        "role": "Student",
        "display_name": "Student 01",
    },
    "admin": {
        "password": "gestureflow",
        "role": "Admin",
        "display_name": "Lab Admin",
    },
}

# Rigid palm-skeleton pairs (landmarks 0, 5, 9, 13, 17 do not bend when curling fingers)
_PALM_PAIRS: Tuple[Tuple[int, int], ...] = (
    (0, 5),
    (0, 13),
    (0, 17),
    (5, 9),
    (9, 13),
    (13, 17),
    (5, 13),
    (9, 17),
    (5, 17),
)


def _dist2d_aspect(lm_a, lm_b, aspect: float = 4.0 / 3.0) -> float:
    dx = (lm_a.x - lm_b.x) * aspect
    dy = lm_a.y - lm_b.y
    return math.sqrt(dx * dx + dy * dy)


def _palm_center(hand_result) -> Optional[Tuple[float, float]]:
    if hand_result is None or not getattr(hand_result, "landmark", None):
        return None
    lms = hand_result.landmark
    if len(lms) < 21:
        return None
    cx = (lms[0].x + lms[5].x + lms[9].x + lms[17].x) * 0.25
    cy = (lms[0].y + lms[5].y + lms[9].y + lms[17].y) * 0.25
    return (cx, cy)


def extract_hand_signature(hand_result) -> Optional[Tuple[List[float], float]]:
    """Extracts pose-invariant rigid palm geometry ratios plus apparent palm scale."""
    if hand_result is None or not getattr(hand_result, "landmark", None):
        return None
    lms = hand_result.landmark
    if len(lms) < 21:
        return None

    palm_scale = _dist2d_aspect(lms[0], lms[9])
    if palm_scale < 1e-4:
        return None

    ratios = [_dist2d_aspect(lms[a], lms[b]) / palm_scale for a, b in _PALM_PAIRS]
    return ratios, palm_scale


def signature_distance(sig_a: List[float], sig_b: List[float]) -> float:
    """Returns mean absolute difference across rigid palm proportions."""
    if not sig_a or not sig_b or len(sig_a) != len(sig_b):
        return 999.0
    return sum(abs(a - b) for a, b in zip(sig_a, sig_b)) / len(sig_a)


@dataclass
class HandSessionManager:
    """Manages login, primary hand scan enrollment, and continuous hand locking."""

    enroll_target_frames: int = 20
    match_threshold: float = 0.095
    strict_reentry_threshold: float = 0.085
    scale_tolerance: float = 0.30
    mismatch_grace_frames: int = 4

    session_id: Optional[str] = None
    username: Optional[str] = None
    display_name: Optional[str] = None
    role: Optional[str] = None
    login_time: Optional[str] = None

    # States: LOGGED_OUT -> SCANNING -> ACTIVE -> LOCKED
    state: str = "LOGGED_OUT"
    enrolled_handedness: Optional[str] = None
    enrolled_signature: Optional[List[float]] = None
    enrolled_palm_scale: Optional[float] = None
    _enroll_samples: List[List[float]] = field(default_factory=list)
    _enroll_scales: List[float] = field(default_factory=list)
    _enroll_labels: List[str] = field(default_factory=list)

    _last_auth_pos: Optional[Tuple[float, float]] = None
    _last_auth_ts: float = 0.0
    _mismatch_streak: int = 0
    _last_alert_ts: float = 0.0
    reload_count: int = 0
    tamper_events: List[Dict[str, str]] = field(default_factory=list)

    def authenticate(self, username: str, password: str) -> Tuple[bool, str]:
        uname = (username or "").strip()
        user = PRECONFIGURED_USERS.get(uname)
        if not user or user["password"] != (password or ""):
            return False, "Invalid username or password."

        self.session_id = uuid.uuid4().hex[:10].upper()
        self.username = uname
        self.display_name = user["display_name"]
        self.role = user["role"]
        self.login_time = time.strftime("%H:%M:%S")
        self.reset_hand_scan()
        self._log_event("SESSION_START", f"Logged in as {self.display_name} ({self.username})")
        return True, f"Session {self.session_id} started. Please scan your primary hand."

    def reset_hand_scan(self) -> None:
        if self.session_id is None:
            self.state = "LOGGED_OUT"
            return
        self.state = "SCANNING"
        self.enrolled_handedness = None
        self.enrolled_signature = None
        self.enrolled_palm_scale = None
        self._enroll_samples.clear()
        self._enroll_scales.clear()
        self._enroll_labels.clear()
        self._last_auth_pos = None
        self._last_auth_ts = 0.0
        self._mismatch_streak = 0

    def logout(self, password: str) -> Tuple[bool, str]:
        if self.session_id is None:
            return True, "Already logged out."
        user = PRECONFIGURED_USERS.get(self.username or "")
        if not user or user["password"] != (password or ""):
            self._log_event("LOGOUT_DENIED", "Incorrect password entered on logout attempt")
            return False, "Incorrect password. Only the logged-in user can end this session."

        self._log_event("SESSION_END", f"Session {self.session_id} ended by {self.username}")
        self.session_id = None
        self.username = None
        self.display_name = None
        self.role = None
        self.login_time = None
        self.state = "LOGGED_OUT"
        self.enrolled_handedness = None
        self.enrolled_signature = None
        self.enrolled_palm_scale = None
        self._enroll_samples.clear()
        self._enroll_scales.clear()
        self._enroll_labels.clear()
        self._last_auth_pos = None
        self._last_auth_ts = 0.0
        self._mismatch_streak = 0
        self.reload_count = 0
        return True, "Logged out safely."

    def _log_event(self, kind: str, message: str) -> None:
        self.tamper_events.insert(0, {
            "time": time.strftime("%H:%M:%S"),
            "kind": kind,
            "message": message,
        })
        if len(self.tamper_events) > 40:
            self.tamper_events = self.tamper_events[:40]

    def scan_progress(self) -> int:
        if self.state in ("ACTIVE", "LOCKED"):
            return 100
        if self.state != "SCANNING":
            return 0
        return min(100, int((len(self._enroll_samples) / self.enroll_target_frames) * 100))

    def process_frame_hands(self, detected_hands: List[Tuple[str, object]]) -> Tuple[bool, Optional[int], str]:
        """
        Verifies detected hands against the enrolled session hand.
        Ignores any unauthorized hand(s) and ONLY authorizes the matching primary hand.
        Returns: (control_allowed, authorized_index, status_message)
        """
        if self.state == "LOGGED_OUT":
            return False, None, "Login required"

        if not detected_hands:
            return False, None, "Show your enrolled hand" if self.state != "SCANNING" else "Show primary hand to scan"

        if self.state == "SCANNING":
            if len(detected_hands) > 1:
                return False, None, "Show ONLY one hand during primary scan"
            label, hand_obj = detected_hands[0]
            extracted = extract_hand_signature(hand_obj)
            if extracted is None:
                return False, None, "Hold hand steady inside frame"
            sig, scale = extracted
            self._enroll_samples.append(sig)
            self._enroll_scales.append(scale)
            self._enroll_labels.append(label)
            if len(self._enroll_samples) >= self.enroll_target_frames:
                dim = len(sig)
                self.enrolled_signature = [
                    sum(sample[i] for sample in self._enroll_samples) / len(self._enroll_samples)
                    for i in range(dim)
                ]
                self.enrolled_palm_scale = sum(self._enroll_scales) / len(self._enroll_scales)
                right_votes = sum(1 for lbl in self._enroll_labels if lbl.lower() == "right")
                self.enrolled_handedness = "Right" if right_votes >= len(self._enroll_labels) / 2 else "Left"
                self._last_auth_pos = _palm_center(hand_obj)
                self._last_auth_ts = time.monotonic()
                self.state = "ACTIVE"
                self._log_event("HAND_ENROLLED", f"Primary {self.enrolled_handedness} hand locked to session {self.session_id}")
                return True, 0, f"Primary {self.enrolled_handedness} hand locked"
            return False, None, f"Scanning primary hand... {self.scan_progress()}%"

        # ACTIVE or LOCKED: score all hands, pick ONLY the authorized primary hand if within threshold
        now = time.monotonic()
        best_idx = None
        best_score = 999.0
        for idx, (label, hand_obj) in enumerate(detected_hands):
            if self.enrolled_handedness and label.lower() != self.enrolled_handedness.lower():
                continue
            extracted = extract_hand_signature(hand_obj)
            if extracted is None:
                continue
            sig, scale = extracted
            if self.enrolled_palm_scale:
                scale_diff = abs(scale - self.enrolled_palm_scale) / self.enrolled_palm_scale
                if scale_diff > self.scale_tolerance:
                    best_score = min(best_score, scale_diff)
                    continue
            shape_dist = signature_distance(sig, self.enrolled_signature)
            if shape_dist < best_score:
                best_score = shape_dist
                best_idx = idx

        # Determine threshold (stricter if hand vanished >0.8s or jumped across frame)
        threshold = self.match_threshold
        if best_idx is not None:
            pos = _palm_center(detected_hands[best_idx][1])
            jumped = False
            if pos is not None and self._last_auth_pos is not None:
                jumped = math.hypot(pos[0] - self._last_auth_pos[0], pos[1] - self._last_auth_pos[1]) > 0.25
            stale = (now - self._last_auth_ts) > 0.8
            if jumped or stale or self.state == "LOCKED":
                threshold = self.strict_reentry_threshold

        if best_idx is not None and best_score <= threshold:
            self._mismatch_streak = 0
            self._last_auth_pos = _palm_center(detected_hands[best_idx][1])
            self._last_auth_ts = now
            if self.state == "LOCKED":
                self.state = "ACTIVE"
                self._log_event("SESSION_RESUMED", "Authorized primary hand verified")
            if len(detected_hands) > 1:
                if (now - self._last_alert_ts) > 4.0:
                    self._last_alert_ts = now
                    self._log_event("UNAUTHORIZED_HAND", "Unauthorized second hand ignored")
                return True, best_idx, f"Authorized only (extra hand ignored, diff={best_score:.3f})"
            return True, best_idx, f"Authorized ({self.enrolled_handedness}, diff={best_score:.3f})"

        self._mismatch_streak += 1
        if self._mismatch_streak >= self.mismatch_grace_frames or self.state == "LOCKED":
            self._trigger_lockout(f"Unauthorized hand ignored (diff={best_score:.3f})")
            return False, None, "LOCKED: Unauthorized hand ignored!"
        return False, None, "Unauthorized hand ignored — verifying..."

    def _trigger_lockout(self, reason: str) -> None:
        now = time.monotonic()
        if self.state != "LOCKED" or (now - self._last_alert_ts) > 4.0:
            self._last_alert_ts = now
            self._log_event("UNAUTHORIZED_HAND", reason)
        self.state = "LOCKED"

    def record_reload(self) -> None:
        self.reload_count += 1
        self._log_event("ACTION_RELOAD", f"Index+Pinky Reload triggered (#{self.reload_count})")

    def snapshot(self) -> Dict[str, object]:
        return {
            "session_id": self.session_id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "login_time": self.login_time,
            "state": self.state,
            "enrolled_handedness": self.enrolled_handedness,
            "scan_progress": self.scan_progress(),
            "reload_count": self.reload_count,
            "tamper_events": list(self.tamper_events[:15]),
        }
