"""Calm device-screen theme for the PyQt6 GUI (presentational only).

Tokens mirror frontend/src/index.css `:root`. Clay (live alert) and amber
(pending) are never applied to the same element.
"""
from __future__ import annotations

import re
from typing import Optional

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QLabel, QWidget

# ---- colour tokens (single constants block) --------------------------------
CANVAS = "#FBF8F3"
TILE = "#FFFDF9"
INK = "#1B211C"
MUTED = "#5B6670"
RULE = "#E6E1D6"
ACTION = "#1F5D4C"
ACTION_PRESS = "#17463A"
WASH = "#EAF2EE"
CLAY = "#B4552D"     # live alert
AMBER = "#8A6A1F"    # pending

# ---- fonts (first installed family wins; system fallbacks follow) ----------
FONT_DISPLAY = "'Fraunces', 'Georgia', 'Times New Roman', serif"
FONT_UI = "'Inter', 'Segoe UI', 'Helvetica Neue', 'Arial', sans-serif"
FONT_MONO = "'Source Code Pro', 'Consolas', 'Menlo', 'Courier New', monospace"

# link-pill states -> (colour, label prefix)
LINK_STATES = {
    "linked": (ACTION, "Linked"),
    "connecting": (AMBER, "Connecting"),
    "offline": (CLAY, "Offline"),
}


def state_word(state: str, listening: bool, claps_text: str = "",
               remaining: Optional[int] = None) -> str:
    """Big serif word for the engine state. Pure function (unit-testable)."""
    if state == "COUNTDOWN":
        return f"Alert in {remaining}" if remaining is not None else "Alert pending"
    if state == "CLAP_VERIFY":
        m = re.search(r"(\d+)\s*clap\(s\)\s*detected\s*-\s*need\s*(\d+)", claps_text or "")
        if m:
            return f"Clap heard {m.group(1)} of {m.group(2)}"
        return "Clap now"
    if state == "KEYWORD":
        return "Keyword heard"
    if state == "MODIFIER":
        return "Say what's wrong"
    return "Listening" if listening else "Ready"


def state_colour(state: str) -> str:
    """Ring/word colour: ink at rest, amber while pending, clay only in countdown."""
    if state == "COUNTDOWN":
        return CLAY
    if state in ("KEYWORD", "CLAP_VERIFY", "MODIFIER"):
        return AMBER
    return ACTION


class ListeningRing(QWidget):
    """A calm ring that sits around the state word. Colour set via set_colour()."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._colour = QColor(ACTION)
        self._active = False
        self.setMinimumSize(220, 220)

    def set_colour(self, colour: str, active: bool):
        self._colour = QColor(colour)
        self._active = active
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 16
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        p.setPen(QPen(QColor(RULE), 2))
        p.setBrush(QColor(TILE))
        p.drawEllipse(rect)
        halo = QColor(self._colour)
        halo.setAlpha(255 if self._active else 90)
        p.setPen(QPen(halo, 5 if self._active else 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(rect.adjusted(10, 10, -10, -10))
        p.end()


def make_pill(text: str = "", colour: str = ACTION) -> QLabel:
    lbl = QLabel(text)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    set_pill(lbl, text, colour)
    return lbl


def set_pill(lbl: QLabel, text: str, colour: str):
    lbl.setText(text)
    lbl.setStyleSheet(
        f"background:{WASH if colour == ACTION else TILE};color:{colour};"
        f"border:1px solid {colour};border-radius:12px;padding:3px 12px;"
        f"font-family:{FONT_UI};font-size:12px;")


APP_STYLESHEET = f"""
QMainWindow, QWidget {{ background:{CANVAS}; color:{INK}; font-family:{FONT_UI}; font-size:13px; }}
QTabWidget::pane {{ border:1px solid {RULE}; background:{CANVAS}; }}
QTabBar::tab {{ background:{CANVAS}; color:{MUTED}; padding:8px 18px; border:none; }}
QTabBar::tab:selected {{ color:{ACTION}; border-bottom:2px solid {ACTION}; }}
QLabel {{ background:transparent; }}
QGroupBox {{ background:{TILE}; border:1px solid {RULE}; border-radius:12px; margin-top:12px; padding:10px; }}
QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 4px; color:{MUTED}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QListWidget {{
    background:{TILE}; border:1px solid {RULE}; border-radius:8px; padding:5px; }}
QTextEdit, QListWidget {{ font-family:{FONT_MONO}; font-size:12px; }}
QPushButton {{ background:{TILE}; color:{ACTION}; border:1px solid {ACTION}; border-radius:8px; padding:8px 14px; }}
QPushButton:hover {{ background:{WASH}; }}
QPushButton:pressed {{ background:{ACTION_PRESS}; color:{TILE}; }}
QPushButton:disabled {{ color:{MUTED}; border-color:{RULE}; }}
QPushButton#cancelBtn {{ background:{ACTION}; color:{TILE}; border:none; border-radius:12px;
    font-size:22px; padding:18px; min-height:36px; }}
QPushButton#cancelBtn:pressed {{ background:{ACTION_PRESS}; }}
QPushButton#cancelBtn:disabled {{ background:{WASH}; color:{MUTED}; }}
QProgressBar {{ background:{WASH}; border:none; border-radius:3px; max-height:6px; }}
QProgressBar::chunk {{ background:{ACTION}; border-radius:3px; }}
QLabel#stateWord {{ font-family:{FONT_DISPLAY}; font-size:34px; }}
QLabel#numeral {{ font-family:{FONT_DISPLAY}; font-size:96px; }}
QLabel#muted {{ color:{MUTED}; }}
QLabel#mono {{ color:{MUTED}; font-family:{FONT_MONO}; font-size:12px; }}
"""
