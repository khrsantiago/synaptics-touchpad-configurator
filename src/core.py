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
import shutil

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

from constants import FALLBACK_DEFAULTS, SYNCLIENT_CMD, SYNDAEMON_CMD

# System helpers
# ---------------------------------------------------------------------------

def _read_synclient_params():
    """
    Read current synclient parameter values by running 'synclient -l'.
    Returns a dict of {parameter_name: value}.
    Falls back to empty dict if synclient is unavailable.
    """
    params = {}
    try:
        result = subprocess.run(
            [SYNCLIENT_CMD, "-l"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        for line in result.stdout.splitlines():
            if "=" not in line:
                continue
            key, _, val = line.strip().partition("=")
            key = key.strip()
            raw = val.strip()
            try:
                params[key] = int(raw)
            except ValueError:
                try:
                    params[key] = float(raw)
                except ValueError:
                    params[key] = raw
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return params


def _synclient_available():
    """Return True if synclient is installed and usable."""
    return bool(shutil.which(SYNCLIENT_CMD))


def _syndaemon_available():
    """Return True if syndaemon is installed and usable."""
    return bool(shutil.which(SYNDAEMON_CMD))


def _build_synclient_args(settings):
    """
    Build a synclient command list from a settings dict.

    Example:
        _build_synclient_args({"TapButton1": 1, "MinSpeed": 1.5})
        -> ["synclient", "TapButton1=1", "MinSpeed=1.5"]
    """
    # Hardware-specific read-only parameters that synclient cannot set
    readonly = {"LeftEdge", "TopEdge"}
    cmd = [SYNCLIENT_CMD]
    for k, v in settings.items():
        if k not in readonly:
            cmd.append(f"{k}={v}")
    return cmd


def _generate_xorg_config(settings):
    """
    Generate the contents of an Xorg configuration snippet for the
    synaptics driver. The settings dict maps parameter names to values.
    """
    # Ordered list of parameters — most commonly tweaked first
    priority = [
        "TapButton1", "TapButton2", "TapButton3",
        "ClickFinger1", "ClickFinger2", "ClickFinger3",
        "RTCornerButton", "RBCornerButton", "LTCornerButton", "LBCornerButton",
        "PalmDetect", "PalmMinWidth", "PalmMinZ",
        "MaxTapTime", "MaxTapMove", "MaxDoubleTapTime", "SingleTapTimeout",
        "ClickTime", "EmulateMidButtonTime",
        "TouchpadOff", "TapAndDragGesture", "LockedDrags", "LockedDragTimeout",
        "VertTwoFingerScroll", "HorizTwoFingerScroll",
        "VertEdgeScroll", "HorizEdgeScroll",
        "VertScrollDelta", "HorizScrollDelta",
        "CircularScrolling", "CircScrollDelta", "CircScrollTrigger", "CircularPad",
        "CornerCoasting", "CoastingSpeed", "CoastingFriction",
        "MinSpeed", "MaxSpeed", "AccelFactor",
        "GrabEventDevice", "ClickPad",
        "LeftEdge", "RightEdge", "TopEdge", "BottomEdge",
        "FingerLow", "FingerHigh",
        "PressureMotionMinZ", "PressureMotionMaxZ",
        "PressureMotionMinFactor", "PressureMotionMaxFactor",
        "HorizHysteresis", "VertHysteresis",
        "EmulateTwoFingerMinZ", "EmulateTwoFingerMinW",
    ]
    lines = [
        'Section "InputClass"',
        '    Identifier      "touchpad"',
        '    Driver          "synaptics"',
        '    MatchIsTouchpad "on"',
        "",
    ]
    for key in priority:
        val = settings.get(key, FALLBACK_DEFAULTS.get(key, ""))
        if isinstance(val, float):
            val = f"{val:.3f}".rstrip("0").rstrip(".")
        lines.append(f'    Option  "{key}" "{val}"')
    lines.append("EndSection")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
