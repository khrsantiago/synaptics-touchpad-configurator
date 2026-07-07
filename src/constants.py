#!/usr/bin/python3
"""
Synaptics Touchpad Configuration — GTK4 / Libadwaita GUI

Provides a modern graphical interface for configuring Synaptics touchpad
drivers on Linux. Settings are applied in real-time via synclient and can
be persisted to /etc/X11/xorg.conf.d/70-synaptics.conf.
"""

import os
import signal
import subprocess
import sys
import tempfile

# ---------------------------------------------------------------------------
# PyGObject / GTK4 initialization
# ---------------------------------------------------------------------------
try:
    import gi
except ModuleNotFoundError:
    # Fall back to system Python if running from a venv without GI
    system_python = "/usr/bin/python3"
    if os.path.exists(system_python) and sys.executable != system_python:
        os.execv(system_python, [system_python] + sys.argv)
    raise

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, GLib, Gdk, GObject, Pango, PangoCairo, Adw


# Constants
# ---------------------------------------------------------------------------

# CLI tool names
SYNCLIENT_CMD = "synclient"
SYNDAEMON_CMD = "syndaemon"

# Destination path for persistent Xorg configuration
XORG_CONF_PATH = "/etc/X11/xorg.conf.d/70-synaptics.conf"

# Sensible fallback defaults for every synclient parameter.
# Used when the driver is unavailable or a parameter cannot be read.
FALLBACK_DEFAULTS = {
    "TouchpadOff": 0,
    "TapButton1": 1,
    "TapButton2": 3,
    "TapButton3": 2,
    "ClickFinger1": 1,
    "ClickFinger2": 1,
    "ClickFinger3": 1,
    "MaxTapTime": 180,
    "MaxTapMove": 72,
    "MaxDoubleTapTime": 180,
    "SingleTapTimeout": 180,
    "ClickTime": 100,
    "EmulateMidButtonTime": 75,
    "PalmDetect": 1,
    "PalmMinWidth": 10,
    "PalmMinZ": 200,
    "VertTwoFingerScroll": 1,
    "HorizTwoFingerScroll": 1,
    "VertEdgeScroll": 0,
    "HorizEdgeScroll": 0,
    "VertScrollDelta": 33,
    "HorizScrollDelta": 33,
    "CircularScrolling": 0,
    "CircScrollDelta": 0.1,
    "CircScrollTrigger": 0,
    "CircularPad": 0,
    "CornerCoasting": 0,
    "CoastingSpeed": 20,
    "CoastingFriction": 50,
    "MinSpeed": 1.0,
    "MaxSpeed": 1.75,
    "AccelFactor": 0.120919,
    "RTCornerButton": 0,
    "RBCornerButton": 0,
    "LTCornerButton": 0,
    "LBCornerButton": 0,
    "LockedDrags": 0,
    "LockedDragTimeout": 5000,
    "TapAndDragGesture": 1,
    "GrabEventDevice": 0,
    "ClickPad": 0,
    "LeftEdge": 59,
    "RightEdge": 1421,
    "TopEdge": 39,
    "BottomEdge": 701,
    "FingerLow": 1,
    "FingerHigh": 1,
    "PressureMotionMinZ": 30,
    "PressureMotionMaxZ": 160,
    "PressureMotionMinFactor": 1,
    "PressureMotionMaxFactor": 1,
    "HorizHysteresis": 10,
    "VertHysteresis": 10,
    "EmulateTwoFingerMinZ": 282,
    "EmulateTwoFingerMinW": 7,
}

# Metadata for each synclient parameter: (min_value, max_value, step)
# Used by slider and spin widgets to define valid ranges.
SYNCLIENT_META = {
    "TouchpadOff": (0, 1, 1),
    "TapButton1": (0, 3, 1),
    "TapButton2": (0, 3, 1),
    "TapButton3": (0, 3, 1),
    "ClickFinger1": (1, 3, 1),
    "ClickFinger2": (1, 3, 1),
    "ClickFinger3": (1, 3, 1),
    "MaxTapTime": (0, 500, 1),
    "MaxTapMove": (0, 500, 1),
    "MaxDoubleTapTime": (0, 500, 1),
    "SingleTapTimeout": (0, 500, 1),
    "ClickTime": (0, 500, 1),
    "EmulateMidButtonTime": (0, 500, 1),
    "PalmDetect": (0, 1, 1),
    "PalmMinWidth": (0, 50, 1),
    "PalmMinZ": (0, 500, 1),
    "VertTwoFingerScroll": (0, 1, 1),
    "HorizTwoFingerScroll": (0, 1, 1),
    "VertEdgeScroll": (0, 1, 1),
    "HorizEdgeScroll": (0, 1, 1),
    "VertScrollDelta": (-300, 300, 1),
    "HorizScrollDelta": (-300, 300, 1),
    "CircularScrolling": (0, 1, 1),
    "CircScrollDelta": (0.01, 5.0, 0.01),
    "CircScrollTrigger": (0, 7, 1),
    "CircularPad": (0, 1, 1),
    "CornerCoasting": (0, 1, 1),
    "CoastingSpeed": (0, 100, 1),
    "CoastingFriction": (0, 100, 1),
    "MinSpeed": (0.1, 5.0, 0.1),
    "MaxSpeed": (0.1, 10.0, 0.1),
    "AccelFactor": (0.001, 1.0, 0.001),
    "RTCornerButton": (0, 3, 1),
    "RBCornerButton": (0, 3, 1),
    "LTCornerButton": (0, 3, 1),
    "LBCornerButton": (0, 3, 1),
    "LockedDrags": (0, 1, 1),
    "LockedDragTimeout": (0, 10000, 10),
    "TapAndDragGesture": (0, 1, 1),
    "GrabEventDevice": (0, 1, 1),
    "ClickPad": (0, 1, 1),
    "LeftEdge": (0, 3000, 1),
    "RightEdge": (0, 3000, 1),
    "TopEdge": (0, 2000, 1),
    "BottomEdge": (0, 2000, 1),
    "FingerLow": (0, 100, 1),
    "FingerHigh": (0, 100, 1),
    "PressureMotionMinZ": (0, 500, 1),
    "PressureMotionMaxZ": (0, 500, 1),
    "PressureMotionMinFactor": (1, 100, 1),
    "PressureMotionMaxFactor": (1, 100, 1),
    "HorizHysteresis": (0, 100, 1),
    "VertHysteresis": (0, 100, 1),
    "EmulateTwoFingerMinZ": (0, 500, 1),
    "EmulateTwoFingerMinW": (0, 20, 1),
}

# Adwaita green accent color (#2ec27e) used throughout the UI
GREEN = (0.184, 0.761, 0.494)

# ---------------------------------------------------------------------------

# CSS styling
# ---------------------------------------------------------------------------
CSS = """
.selection-card {
    border: 1px solid alpha(@accent_bg_color, 0.3);
    border-radius: 12px;
    padding: 12px;
    background: alpha(@card_shade_color, 0.5);
    transition: all 150ms ease;
}
.selection-card:hover {
    border-color: @accent_bg_color;
    background: alpha(@accent_bg_color, 0.08);
}
.selection-card:selected {
    border-color: @accent_bg_color;
    background: alpha(@accent_bg_color, 0.15);
}
.selection-card:selected .selection-card-radio {
    background: @accent_bg_color;
    border-color: @accent_bg_color;
}
.slider-row {
    margin: 0 12px;
    padding: 8px 0;
}
.slider-label {
    font-size: 0.85em;
    color: alpha(@window_fg_color, 0.6);
}
.cmd-label {
    padding: 2px 6px;
    border-radius: 4px;
    background: alpha(@window_fg_color, 0.06);
}
.cmd-label:hover {
    background: alpha(@window_fg_color, 0.12);
}
"""


# ---------------------------------------------------------------------------
