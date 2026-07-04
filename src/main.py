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

# ---------------------------------------------------------------------------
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
    try:
        subprocess.run(
            [SYNCLIENT_CMD, "-V"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _syndaemon_available():
    """Return True if syndaemon is installed and usable."""
    try:
        subprocess.run(
            [SYNDAEMON_CMD, "-V"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _build_synclient_args(settings):
    """
    Build a synclient command list from a settings dict.

    Example:
        _build_synclient_args({"TapButton1": 1, "MinSpeed": 1.5})
        -> ["synclient", "TapButton1=1", "MinSpeed=1.5"]
    """
    cmd = [SYNCLIENT_CMD]
    for k, v in settings.items():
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
# Cairo drawing helpers for touchpad illustrations
# ---------------------------------------------------------------------------

def _draw_touchpad_bg(cr, w, h):
    """Draw a rounded-rectangle touchpad background on a Cairo context."""
    cr.set_source_rgba(0.5, 0.5, 0.5, 0.1)
    rounded_rect(cr, 4, 4, w - 8, h - 8, 8)
    cr.fill()
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.3)
    cr.set_line_width(1.5)
    rounded_rect(cr, 4, 4, w - 8, h - 8, 8)
    cr.stroke()


def rounded_rect(cr, x, y, w, h, r):
    """Draw a rounded rectangle path on a Cairo context."""
    cr.arc(x + r, y + r, r, 3.14159, 1.5 * 3.14159)
    cr.arc(x + w - r, y + r, r, 1.5 * 3.14159, 2 * 3.14159)
    cr.arc(x + w - r, y + h - r, r, 0, 0.5 * 3.14159)
    cr.arc(x + r, y + h - r, r, 0.5 * 3.14159, 3.14159)
    cr.close_path()


def draw_twofinger_push(cr, w, h):
    """Draw two finger silhouettes representing a two-finger click."""
    _draw_touchpad_bg(cr, w, h)
    finger_size = 12
    y = h / 2 - finger_size / 2
    for x_off in [-15, 15]:
        x = w / 2 + x_off - finger_size / 2
        cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
        cr.arc(x + finger_size / 2, y + finger_size / 2, finger_size / 2, 0, 2 * 3.14159)
        cr.fill()


def draw_corner_push(cr, w, h):
    """Draw a single finger in the corner representing a corner click."""
    _draw_touchpad_bg(cr, w, h)
    r = 10
    cx, cy = w - 16, h - 16
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
    cr.arc(cx, cy, r, 0, 2 * 3.14159)
    cr.fill()


def draw_tap(cr, w, h):
    """Draw a finger tapping icon."""
    _draw_touchpad_bg(cr, w, h)
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
    cr.set_line_width(2.5)
    cx, cy = w / 2, 18
    cr.move_to(cx, cy + 12)
    cr.line_to(cx, cy)
    cr.move_to(cx - 6, cy + 6)
    cr.line_to(cx, cy)
    cr.line_to(cx + 6, cy + 6)
    cr.stroke()
    cr.arc(cx, cy + 18, 4, 0, 2 * 3.14159)
    cr.fill()


def draw_twofinger_scroll(cr, w, h):
    """Draw two fingers with up-arrow representing two-finger scrolling."""
    _draw_touchpad_bg(cr, w, h)
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
    cr.set_line_width(2)
    for x_off in [-15, 15]:
        cx = w / 2 + x_off
        cy = h / 2
        cr.move_to(cx, cy + 8)
        cr.line_to(cx, cy - 8)
        cr.move_to(cx - 5, cy - 3)
        cr.line_to(cx, cy - 8)
        cr.line_to(cx + 5, cy - 3)
        cr.stroke()


def draw_edge_scroll(cr, w, h):
    """Draw a single finger at the edge with an arrow for edge scrolling."""
    _draw_touchpad_bg(cr, w, h)
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
    cr.set_line_width(2)
    cx, cy = w - 14, h / 2
    cr.move_to(cx, cy + 8)
    cr.line_to(cx, cy - 8)
    cr.move_to(cx - 5, cy - 3)
    cr.line_to(cx, cy - 8)
    cr.line_to(cx + 5, cy - 3)
    cr.stroke()


def draw_traditional_scroll(cr, w, h):
    """Draw a phone-style scrolling indicator (content scrolls down)."""
    cx, cy = w / 2, h / 2
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.4)
    rounded_rect(cr, cx - 20, cy - 24, 40, 48, 4)
    cr.stroke()
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
    cr.fill()
    cr.set_source_rgba(0.5, 0.5, 0.5, 0.3)
    rounded_rect(cr, cx - 18, cy - 8, 36, 28, 3)
    cr.fill()
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.8)
    cr.set_line_width(2)
    cr.move_to(cx, cy + 14)
    cr.line_to(cx, cy + 8)
    cr.move_to(cx - 4, cy + 11)
    cr.line_to(cx, cy + 8)
    cr.line_to(cx + 4, cy + 11)
    cr.stroke()


def draw_natural_scroll(cr, w, h):
    """Draw a phone-style scrolling indicator (content follows finger)."""
    cx, cy = w / 2, h / 2
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.4)
    rounded_rect(cr, cx - 20, cy - 24, 40, 48, 4)
    cr.stroke()
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.6)
    cr.fill()
    cr.set_source_rgba(0.5, 0.5, 0.5, 0.3)
    rounded_rect(cr, cx - 18, cy - 12, 36, 28, 3)
    cr.fill()
    cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.8)
    cr.set_line_width(2)
    cr.move_to(cx, cy - 18)
    cr.line_to(cx, cy - 12)
    cr.move_to(cx - 4, cy - 15)
    cr.line_to(cx, cy - 12)
    cr.line_to(cx + 4, cy - 15)
    cr.stroke()


def _draw_check_icon(cr, w, h, active=False):
    """
    Draw a circular check/uncheck indicator.

    Used in the test window to show which gesture was detected.
    """
    cx, cy = w / 2, h / 2
    r = min(w, h) / 2 - 2

    if active:
        cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.9)
    else:
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.3)
    cr.arc(cx, cy, r, 0, 2 * 3.14159)
    cr.fill()

    if active:
        cr.set_source_rgba(1, 1, 1, 0.95)
    else:
        cr.set_source_rgba(GREEN[0], GREEN[1], GREEN[2], 0.7)

    cr.set_line_width(2.2)
    cr.set_line_cap(1)
    cr.set_line_join(1)
    s = r * 0.45
    cr.move_to(cx - s * 0.9, cy)
    cr.line_to(cx - s * 0.15, cy + s * 0.7)
    cr.line_to(cx + s * 0.9, cy - s * 0.7)
    cr.stroke()


# ---------------------------------------------------------------------------
# SelectionCard — visual radio-button card widget
# ---------------------------------------------------------------------------

class SelectionCard(Gtk.Box):
    """
    A clickable card containing a radio button, an illustration, a title,
    and a subtitle. Behaves like a styled radio button group.
    """

    __gsignals__ = {
        "toggled": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
    }

    def __init__(self, title, subtitle, draw_func, group=None, active=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.set_css_classes(["selection-card"])
        self.set_size_request(180, -1)

        # Radio button
        self.radio = Gtk.CheckButton(group=group)
        self.radio.set_active(active)
        self.radio.set_halign(Gtk.Align.CENTER)
        self.radio.set_valign(Gtk.Align.START)
        self.radio.connect("toggled", self._on_radio_toggled)
        self.append(self.radio)

        # Cairo illustration
        da = Gtk.DrawingArea()
        da.set_size_request(160, 80)
        da.set_draw_func(lambda w, cr, w2, h2: draw_func(cr, w2, h2))
        self.append(da)

        # Title
        title_lbl = Gtk.Label(label=title)
        title_lbl.set_halign(Gtk.Align.CENTER)
        title_lbl.set_css_classes(["heading"])
        self.append(title_lbl)

        # Subtitle
        sub_lbl = Gtk.Label(label=subtitle)
        sub_lbl.set_halign(Gtk.Align.CENTER)
        sub_lbl.set_css_classes(["caption"])
        sub_lbl.set_wrap(True)
        self.append(sub_lbl)

        # Click gesture on the card itself
        gesture = Gtk.GestureClick()
        gesture.connect("pressed", self._on_card_clicked)
        self.add_controller(gesture)

        self._selected = active
        self._update_style()

    def _on_radio_toggled(self, radio):
        self._selected = radio.get_active()
        self._update_style()
        self.emit("toggled", self._selected)

    def _on_card_clicked(self, gesture, n_press, x, y):
        self.radio.set_active(True)

    def _update_style(self):
        if self._selected:
            self.add_css_class("selected")
        else:
            self.remove_css_class("selected")

    def get_active(self):
        return self.radio.get_active()

    def set_active(self, active):
        self.radio.set_active(active)


# ---------------------------------------------------------------------------
# Custom row builder functions
# ---------------------------------------------------------------------------

def _make_cmd_label(command):
    """
    Create a small clickable label showing a synclient command.
    Clicking it copies the command text to the clipboard.
    """
    lbl = Gtk.Label(label=command)
    lbl.set_halign(Gtk.Align.START)
    lbl.set_css_classes(["dim-label", "caption", "monospace", "cmd-label"])
    lbl.set_cursor_from_name("pointer")
    click = Gtk.GestureClick()
    click.connect("released", lambda g, n, x, y, lbl=lbl:
                  _copy_to_clipboard(lbl.get_text(), lbl))
    lbl.add_controller(click)
    return lbl


def _copy_to_clipboard(text, widget):
    """Copy the given text to the clipboard and show a toast notification."""
    display = widget.get_display()
    clipboard = display.get_clipboard()
    clipboard.set(text)
    win = widget.get_root()
    if win and hasattr(win, '_toast_overlay'):
        toast = Adw.Toast.new(f"Copied: {text}")
        toast.set_timeout(2)
        win._toast_overlay.add_toast(toast)


def make_switch_row(title, subtitle, active, on_toggle=None, command=None):
    """
    Build a row with a title, subtitle, optional command label, and a toggle switch.

    Returns (switch_widget, container_box).
    """
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_margin_top(6)
    box.set_margin_bottom(6)

    row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    row_box.set_hexpand(True)

    # Text area (title + subtitle + command)
    text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
    text_box.set_hexpand(True)
    title_lbl = Gtk.Label(label=title)
    title_lbl.set_halign(Gtk.Align.START)
    title_lbl.set_css_classes(["heading"])
    text_box.append(title_lbl)

    sub_lbl = Gtk.Label(label=subtitle)
    sub_lbl.set_halign(Gtk.Align.START)
    sub_lbl.set_wrap(True)
    sub_lbl.set_css_classes(["caption", "dim-label"])
    text_box.append(sub_lbl)

    if command:
        text_box.append(_make_cmd_label(command))

    # Switch
    sw = Gtk.Switch()
    sw.set_active(active)
    sw.set_valign(Gtk.Align.CENTER)
    row_box.append(text_box)
    row_box.append(sw)
    box.append(row_box)

    if on_toggle:
        sw.connect("notify::active", on_toggle)
    return sw, box


def make_slider_row(title, lower, upper, step, value, digits=0,
                     value_format=None, subtitle="", command=None):
    """
    Build a row with a title, optional subtitle, optional command label,
    a horizontal Gtk.Scale, and a value label.

    Returns (scale_widget, value_label, container_box).
    """
    if value_format is None:
        value_format = f"{{:.{digits}f}}" if digits else "{}"
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_margin_top(8)
    box.set_margin_bottom(8)

    title_lbl = Gtk.Label(label=title)
    title_lbl.set_halign(Gtk.Align.START)
    title_lbl.set_css_classes(["heading"])
    box.append(title_lbl)

    if subtitle:
        sub_lbl = Gtk.Label(label=subtitle)
        sub_lbl.set_halign(Gtk.Align.START)
        sub_lbl.set_css_classes(["caption"])
        box.append(sub_lbl)

    if command:
        box.append(_make_cmd_label(command))

    adj = Gtk.Adjustment(
        value=value, lower=lower, upper=upper,
        step_increment=step, page_increment=step * 10, page_size=0,
    )
    scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
    scale.set_draw_value(False)
    scale.set_hexpand(True)
    scale.set_digits(digits)
    # Block scroll events on the scale widget to prevent accidental changes
    scroll_ctrl = Gtk.EventControllerScroll()
    scroll_ctrl.connect("scroll", lambda c, dx, dy: True)
    scale.add_controller(scroll_ctrl)

    val_lbl = Gtk.Label(label=value_format.format(value))
    val_lbl.set_css_classes(["dim-label"])
    val_lbl.set_width_chars(8)
    val_lbl.set_valign(Gtk.Align.CENTER)

    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    hbox.append(scale)
    hbox.append(val_lbl)
    box.append(hbox)

    scale.connect("value-changed", lambda s, lbl=val_lbl, fmt=value_format:
                  lbl.set_text(fmt.format(s.get_value())))
    return scale, val_lbl, box


def make_spin_row(title, subtitle, lower, upper, step, value, digits=0, command=None):
    """
    Build a row with a title, optional subtitle, optional command label,
    and a Gtk.SpinButton.

    Returns (spin_button, container_box).
    """
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    box.set_margin_top(6)
    box.set_margin_bottom(6)

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
    vbox.set_hexpand(True)
    title_lbl = Gtk.Label(label=title)
    title_lbl.set_halign(Gtk.Align.START)
    title_lbl.set_css_classes(["heading"])
    vbox.append(title_lbl)

    if subtitle:
        sub_lbl = Gtk.Label(label=subtitle)
        sub_lbl.set_halign(Gtk.Align.START)
        sub_lbl.set_css_classes(["caption"])
        vbox.append(sub_lbl)

    if command:
        vbox.append(_make_cmd_label(command))

    adj = Gtk.Adjustment(
        value=value, lower=lower, upper=upper,
        step_increment=step, page_increment=step * 10, page_size=0,
    )
    spin = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=digits)
    spin.set_valign(Gtk.Align.CENTER)
    spin.set_width_chars(8)

    box.append(vbox)
    box.append(spin)
    return spin, box


# ---------------------------------------------------------------------------
# TouchpadPages — builds and manages the four tabbed preference pages
# ---------------------------------------------------------------------------

class TouchpadPages:
    """
    Constructs the General, Clicking, Scrolling, and Advanced preference
    pages. Handles real-time application of settings via synclient and
    manages the syndaemon lifecycle.
    """

    def __init__(self, params, window):
        self._window = window
        self._syndaemon_proc = None
        self._all_widgets = {}
        self._apply_timer = None

        # Build each preference page
        self.general_page = self._build_general(params)
        self.clicking_page = self._build_clicking(params)
        self.scrolling_page = self._build_scrolling(params)
        self.advanced_page = self._build_advanced(params)

        # Connect real-time apply handlers
        self._connect_realtime()

    def _build_general(self, params):
        """Build the General preferences page (speed, acceleration, basic toggles)."""
        page = Adw.PreferencesPage()
        page.set_title("General")
        page.set_icon_name("preferences-other-symbolic")

        group = Adw.PreferencesGroup()
        page.add(group)

        # Disable While Typing (syndaemon)
        sw, row = make_switch_row(
            "Disable While Typing",
            "Temporarily disable the touchpad while typing",
            False,
            command="syndaemon -d -i 0.5 -t",
        )
        sw.connect("notify::active", self._on_syndaemon_toggle)
        group.add(row)
        self._all_widgets["syndaemon_switch"] = sw

        # Pointer Speed (MinSpeed slider)
        ms = params.get("MinSpeed", FALLBACK_DEFAULTS["MinSpeed"])
        speed_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        speed_box.set_margin_top(8)
        speed_box.set_margin_bottom(8)

        title_lbl = Gtk.Label(label="Pointer Speed")
        title_lbl.set_halign(Gtk.Align.START)
        title_lbl.set_css_classes(["heading"])
        speed_box.append(title_lbl)

        cmd_lbl = _make_cmd_label(f"synclient MinSpeed={ms:.1f}")
        speed_box.append(cmd_lbl)

        adj = Gtk.Adjustment(
            value=ms, lower=0.1, upper=5.0,
            step_increment=0.1, page_increment=1.0, page_size=0,
        )
        scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_digits(1)
        scroll_ctrl = Gtk.EventControllerScroll()
        scroll_ctrl.connect("scroll", lambda c, dx, dy: True)
        scale.add_controller(scroll_ctrl)

        val_lbl = Gtk.Label(label=f"{ms:.1f}")
        val_lbl.set_css_classes(["dim-label"])
        val_lbl.set_width_chars(6)

        slow_lbl = Gtk.Label(label="Slow")
        slow_lbl.set_css_classes(["slider-label"])
        fast_lbl = Gtk.Label(label="Fast")
        fast_lbl.set_css_classes(["slider-label"])

        slider_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        slider_box.append(slow_lbl)
        slider_box.append(scale)
        slider_box.append(fast_lbl)
        slider_box.append(val_lbl)
        speed_box.append(slider_box)

        scale.connect("value-changed", lambda s, lbl=val_lbl:
                      lbl.set_text(f"{s.get_value():.1f}"))
        group.add(speed_box)
        self._all_widgets["minspeed_scale"] = scale

        # Maximum Speed (MaxSpeed slider)
        ms2 = params.get("MaxSpeed", FALLBACK_DEFAULTS["MaxSpeed"])
        scale, lbl, row = make_slider_row(
            "Maximum Speed", 0.1, 10.0, 0.1, ms2, 1,
            command=f"synclient MaxSpeed={ms2:.1f}",
        )
        group.add(row)
        self._all_widgets["maxspeed_scale"] = scale

        # Acceleration (AccelFactor slider)
        af = params.get("AccelFactor", FALLBACK_DEFAULTS["AccelFactor"])
        scale, lbl, row = make_slider_row(
            "Acceleration", 0.001, 1.0, 0.001, af, 3,
            command=f"synclient AccelFactor={af:.3f}",
        )
        group.add(row)
        self._all_widgets["accel_scale"] = scale

        # Tap and Drag toggle
        tapdrag = bool(params.get("TapAndDragGesture",
                                   FALLBACK_DEFAULTS["TapAndDragGesture"]))
        sw, row = make_switch_row(
            "Tap and Drag",
            "Tap twice and drag to perform click-and-hold",
            tapdrag,
            command=f"synclient TapAndDragGesture={int(tapdrag)}",
        )
        group.add(row)
        self._all_widgets["tapdrag_switch"] = sw

        # Touchpad Off toggle
        toff = bool(params.get("TouchpadOff", FALLBACK_DEFAULTS["TouchpadOff"]))
        sw, row = make_switch_row(
            "Touchpad Off",
            "Completely disable the touchpad hardware",
            toff,
            command=f"synclient TouchpadOff={int(toff)}",
        )
        group.add(row)
        self._all_widgets["touchpad_off_switch"] = sw

        return page

    def _build_clicking(self, params):
        """Build the Clicking preferences page (tap buttons, timing, corners)."""
        page = Adw.PreferencesPage()
        page.set_title("Clicking")
        page.set_icon_name("input-gaming-symbolic")

        # Secondary Click method — two-finger push vs corner push
        group = Adw.PreferencesGroup()
        group.set_title("Secondary Click")
        page.add(group)

        current_tap2 = params.get("TapButton2", FALLBACK_DEFAULTS["TapButton2"])
        current_rtc = params.get("RTCornerButton", FALLBACK_DEFAULTS["RTCornerButton"])
        twofinger_active = (current_tap2 == 3 and current_rtc == 0)
        corner_active = (current_rtc == 3)

        card_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        card_box.set_halign(Gtk.Align.CENTER)
        card_box.set_margin_top(4)
        card_box.set_margin_bottom(4)

        self.sec_twofinger = SelectionCard(
            "Two-Finger Push", "Push with two fingers anywhere",
            draw_twofinger_push, active=twofinger_active,
        )
        self.sec_corner = SelectionCard(
            "Corner Push", "Push with one finger in the corner",
            draw_corner_push, group=self.sec_twofinger.radio,
            active=corner_active and not twofinger_active,
        )
        card_box.append(self.sec_twofinger)
        card_box.append(self.sec_corner)
        group.add(card_box)
        group.add(_make_cmd_label("synclient TapButton2=3  RTCornerButton=0"))

        # Tap to Click toggle
        tap1 = bool(params.get("TapButton1", FALLBACK_DEFAULTS["TapButton1"]))
        sw, row = make_switch_row(
            "Tap to Click",
            "Perform a click by tapping the touchpad with one finger",
            tap1,
            command=f"synclient TapButton1={int(tap1)}",
        )
        group.add(row)
        self._all_widgets["tap_switch"] = sw

        # Tap illustration
        tap_da = Gtk.DrawingArea()
        tap_da.set_size_request(200, 80)
        tap_da.set_halign(Gtk.Align.CENTER)
        tap_da.set_margin_top(4)
        tap_da.set_margin_bottom(4)
        tap_da.set_draw_func(lambda w, cr, w2, h2: draw_tap(cr, w2, h2))
        group.add(tap_da)

        # Disable Middle Click toggle
        sw, row = make_switch_row(
            "Disable Middle Click",
            "Prevent middle click from 3-finger tap or 2-finger click",
            False,
        )
        group.add(row)
        self._all_widgets["disable_middle_switch"] = sw

        # Tap Timing sliders
        timing_group = Adw.PreferencesGroup()
        timing_group.set_title("Tap Timing")
        page.add(timing_group)

        for label, key in [("Max Tap Time", "MaxTapTime"),
                            ("Max Tap Move", "MaxTapMove"),
                            ("Max Double-Tap Time", "MaxDoubleTapTime"),
                            ("Single-Tap Timeout", "SingleTapTimeout"),
                            ("Click Time", "ClickTime"),
                            ("Emulate Mid-Button Time", "EmulateMidButtonTime")]:
            lo, hi, step = SYNCLIENT_META.get(key, (0, 500, 1))
            val = params.get(key, FALLBACK_DEFAULTS[key])
            scale, lbl, row = make_slider_row(label, lo, hi, step, val, 0,
                command=f"synclient {key}={val}")
            timing_group.add(row)
            self._all_widgets[f"{key}_scale"] = scale

        # Corner Buttons spin buttons
        cb_group = Adw.PreferencesGroup()
        cb_group.set_title("Corner Buttons")
        page.add(cb_group)

        for corner, key in [
            ("Right Top", "RTCornerButton"),
            ("Right Bottom", "RBCornerButton"),
            ("Left Top", "LTCornerButton"),
            ("Left Bottom", "LBCornerButton"),
        ]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            spin, row = make_spin_row(
                corner,
                "0=Disabled  1=Left  2=Middle  3=Right",
                0, 3, 1, val,
                command=f"synclient {key}={val}",
            )
            cb_group.add(row)
            self._all_widgets[f"{key}_spin"] = spin

        # Click Finger Mapping
        cf_group = Adw.PreferencesGroup()
        cf_group.set_title("Click Finger Mapping")
        page.add(cf_group)

        for fingers, key in [("1 Finger", "ClickFinger1"),
                              ("2 Fingers", "ClickFinger2"),
                              ("3 Fingers", "ClickFinger3")]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            spin, row = make_spin_row(
                fingers, "1=Left  2=Middle  3=Right",
                1, 3, 1, val,
                command=f"synclient {key}={val}",
            )
            cf_group.add(row)
            self._all_widgets[f"{key}_spin"] = spin

        # Tap Button Mapping
        tb_group = Adw.PreferencesGroup()
        tb_group.set_title("Tap Button Mapping")
        page.add(tb_group)

        for fingers, key in [("2 Fingers", "TapButton2"),
                              ("3 Fingers", "TapButton3")]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            spin, row = make_spin_row(
                fingers, "0=Disabled  1=Left  2=Middle  3=Right",
                0, 3, 1, val,
                command=f"synclient {key}={val}",
            )
            tb_group.add(row)
            self._all_widgets[f"{key}_spin"] = spin

        return page

    def _build_scrolling(self, params):
        """Build the Scrolling preferences page (method, direction, circular, coasting)."""
        page = Adw.PreferencesPage()
        page.set_title("Scrolling")
        page.set_icon_name("mail-replied-symbolic")

        # Scroll method — two-finger vs edge
        group = Adw.PreferencesGroup()
        group.set_title("Scroll Method")
        page.add(group)

        tf_active = bool(params.get("VertTwoFingerScroll",
                                     FALLBACK_DEFAULTS["VertTwoFingerScroll"]))
        meth_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        meth_box.set_halign(Gtk.Align.CENTER)
        meth_box.set_margin_top(4)
        meth_box.set_margin_bottom(4)

        self.scroll_twofinger = SelectionCard(
            "Two-Finger", "Slide with two fingers",
            draw_twofinger_scroll, active=tf_active,
        )
        self.scroll_edge = SelectionCard(
            "Edge", "Slide along one edge",
            draw_edge_scroll, group=self.scroll_twofinger.radio,
            active=not tf_active,
        )
        meth_box.append(self.scroll_twofinger)
        meth_box.append(self.scroll_edge)
        group.add(meth_box)
        group.add(_make_cmd_label("synclient VertTwoFingerScroll=1"))

        # Scroll Direction — traditional vs natural
        dir_title = Gtk.Label(label="Scroll Direction")
        dir_title.set_halign(Gtk.Align.START)
        dir_title.set_css_classes(["heading"])
        dir_title.set_margin_top(8)
        dir_title.set_margin_bottom(4)
        group.add(dir_title)

        cur_delta = params.get("VertScrollDelta",
                                FALLBACK_DEFAULTS["VertScrollDelta"])
        is_natural = cur_delta < 0
        dir_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        dir_box.set_halign(Gtk.Align.CENTER)
        dir_box.set_margin_top(4)
        dir_box.set_margin_bottom(4)

        self.dir_traditional = SelectionCard(
            "Traditional", "Scrolling moves the view",
            draw_traditional_scroll, active=not is_natural,
        )
        self.dir_natural = SelectionCard(
            "Natural", "Scrolling moves the content",
            draw_natural_scroll, group=self.dir_traditional.radio,
            active=is_natural,
        )
        dir_box.append(self.dir_traditional)
        dir_box.append(self.dir_natural)
        group.add(dir_box)
        group.add(_make_cmd_label("synclient VertScrollDelta=55"))

        # Scroll Delta slider
        sd = params.get("VertScrollDelta", FALLBACK_DEFAULTS["VertScrollDelta"])
        scale, lbl, row = make_slider_row(
            "Scroll Delta", -300, 300, 1, sd, 0,
            subtitle="Lines per scroll step (negative = natural)",
            command=f"synclient VertScrollDelta={sd}",
        )
        group.add(row)
        self._all_widgets["delta_scale"] = scale

        # Horizontal Two-Finger Scroll toggle
        htf = bool(params.get("HorizTwoFingerScroll",
                               FALLBACK_DEFAULTS["HorizTwoFingerScroll"]))
        sw, row = make_switch_row(
            "Horizontal Two-Finger Scrolling",
            "Allow horizontal scrolling by swiping with two fingers",
            htf,
            command=f"synclient HorizTwoFingerScroll={int(htf)}",
        )
        group.add(row)
        self._all_widgets["horiz_twofinger_switch"] = sw

        # Horizontal Edge Scroll toggle
        hes = bool(params.get("HorizEdgeScroll", FALLBACK_DEFAULTS["HorizEdgeScroll"]))
        sw, row = make_switch_row(
            "Horizontal Edge Scrolling",
            "Allow horizontal scrolling along the bottom edge",
            hes,
            command=f"synclient HorizEdgeScroll={int(hes)}",
        )
        group.add(row)
        self._all_widgets["horiz_edge_switch"] = sw

        # Circular Scrolling group
        circ_group = Adw.PreferencesGroup()
        page.add(circ_group)

        cs = bool(params.get("CircularScrolling",
                              FALLBACK_DEFAULTS["CircularScrolling"]))
        sw, row = make_switch_row(
            "Circular Scrolling",
            "Scroll by making circular motions on the touchpad",
            cs,
            command=f"synclient CircularScrolling={int(cs)}",
        )
        circ_group.add(row)
        self._all_widgets["circular_switch"] = sw

        csd = params.get("CircScrollDelta", FALLBACK_DEFAULTS["CircScrollDelta"])
        scale, lbl, row = make_slider_row(
            "Circular Scroll Delta", 0.01, 5.0, 0.01, csd, 2,
            subtitle="Angle per scroll step (radians)",
            command=f"synclient CircScrollDelta={csd:.2f}",
        )
        circ_group.add(row)
        self._all_widgets["circdelta_scale"] = scale

        cst = params.get("CircScrollTrigger",
                          FALLBACK_DEFAULTS["CircScrollTrigger"])
        spin, row = make_spin_row(
            "Circular Scroll Trigger",
            "0=any edge  1-7=corner/edge zones",
            0, 7, 1, cst,
            command=f"synclient CircScrollTrigger={cst}",
        )
        circ_group.add(row)
        self._all_widgets["circtrigger_spin"] = spin

        cp = bool(params.get("CircularPad", FALLBACK_DEFAULTS["CircularPad"]))
        sw, row = make_switch_row(
            "Circular Pad", "Treat touchpad as circular for scrolling", cp,
            command=f"synclient CircularPad={int(cp)}",
        )
        circ_group.add(row)
        self._all_widgets["circularpad_switch"] = sw

        # Coasting group
        coast_group = Adw.PreferencesGroup()
        coast_group.set_title("Coasting")
        page.add(coast_group)

        cc = bool(params.get("CornerCoasting",
                              FALLBACK_DEFAULTS["CornerCoasting"]))
        sw, row = make_switch_row(
            "Corner Coasting",
            "Continue scrolling when finger reaches a corner",
            cc,
            command=f"synclient CornerCoasting={int(cc)}",
        )
        coast_group.add(row)
        self._all_widgets["cornercoast_switch"] = sw

        cspd = params.get("CoastingSpeed", FALLBACK_DEFAULTS["CoastingSpeed"])
        spin, row = make_spin_row(
            "Coasting Speed", "Scroll speed during coasting", 0, 100, 1, cspd,
            command=f"synclient CoastingSpeed={cspd}",
        )
        coast_group.add(row)
        self._all_widgets["coastspeed_spin"] = spin

        cf = params.get("CoastingFriction", FALLBACK_DEFAULTS["CoastingFriction"])
        spin, row = make_spin_row(
            "Coasting Friction",
            "How quickly coasting slows down (higher = faster stop)",
            0, 100, 1, cf,
            command=f"synclient CoastingFriction={cf}",
        )
        coast_group.add(row)
        self._all_widgets["coastfriction_spin"] = spin

        return page

    def _build_advanced(self, params):
        """Build the Advanced preferences page (palm, area, sensitivity, drag, etc.)."""
        page = Adw.PreferencesPage()
        page.set_title("Advanced")
        page.set_icon_name("emblem-system-symbolic")

        # Palm Detection
        palm_group = Adw.PreferencesGroup()
        palm_group.set_title("Palm Detection")
        page.add(palm_group)

        pd = bool(params.get("PalmDetect", FALLBACK_DEFAULTS["PalmDetect"]))
        sw, row = make_switch_row(
            "Palm Detection",
            "Prevent accidental touches while palm rests on touchpad",
            pd,
            command=f"synclient PalmDetect={int(pd)}",
        )
        palm_group.add(row)
        self._all_widgets["palm_switch"] = sw

        pw = params.get("PalmMinWidth", FALLBACK_DEFAULTS["PalmMinWidth"])
        spin, row = make_spin_row(
            "Palm Width", "Minimum width to detect as palm",
            0, 50, 1, pw,
            command=f"synclient PalmMinWidth={pw}",
        )
        palm_group.add(row)
        self._all_widgets["palm_width_spin"] = spin

        pz = params.get("PalmMinZ", FALLBACK_DEFAULTS["PalmMinZ"])
        spin, row = make_spin_row(
            "Palm Pressure", "Minimum pressure to detect as palm",
            0, 500, 1, pz,
            command=f"synclient PalmMinZ={pz}",
        )
        palm_group.add(row)
        self._all_widgets["palm_z_spin"] = spin

        # Touchpad Area (edge boundaries)
        group = Adw.PreferencesGroup()
        group.set_title("Touchpad Area")
        page.add(group)

        area_title = Gtk.Label(label="Edges")
        area_title.set_halign(Gtk.Align.START)
        area_title.set_css_classes(["heading"])
        group.add(area_title)

        for label, key in [("Left Edge", "LeftEdge"),
                            ("Right Edge", "RightEdge"),
                            ("Top Edge", "TopEdge"),
                            ("Bottom Edge", "BottomEdge")]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            lo, hi, step = SYNCLIENT_META.get(key, (0, 3000, 1))
            spin, row = make_spin_row(label, "", lo, hi, step, val,
                command=f"synclient {key}={val}")
            group.add(row)
            self._all_widgets[f"{key}_spin"] = spin

        # Finger Sensitivity
        fl = params.get("FingerLow", FALLBACK_DEFAULTS["FingerLow"])
        spin, row = make_spin_row(
            "Finger Low", "Pressure below which is no touch",
            0, 100, 1, fl,
            command=f"synclient FingerLow={fl}",
        )
        group.add(row)
        self._all_widgets["FingerLow_spin"] = spin

        fh = params.get("FingerHigh", FALLBACK_DEFAULTS["FingerHigh"])
        spin, row = make_spin_row(
            "Finger High", "Pressure above which is a firm touch",
            0, 100, 1, fh,
            command=f"synclient FingerHigh={fh}",
        )
        group.add(row)
        self._all_widgets["FingerHigh_spin"] = spin

        # Pressure Motion settings
        pm_group = Adw.PreferencesGroup()
        pm_group.set_title("Pressure Motion")
        page.add(pm_group)

        for label, key in [("Min Z", "PressureMotionMinZ"),
                            ("Max Z", "PressureMotionMaxZ"),
                            ("Min Factor", "PressureMotionMinFactor"),
                            ("Max Factor", "PressureMotionMaxFactor")]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            lo, hi, step = SYNCLIENT_META.get(key, (0, 500, 1))
            spin, row = make_spin_row(label, "", lo, hi, step, val,
                command=f"synclient {key}={val}")
            pm_group.add(row)
            self._all_widgets[f"{key}_spin"] = spin

        # Two-Finger Emulation
        z = params.get("EmulateTwoFingerMinZ",
                        FALLBACK_DEFAULTS["EmulateTwoFingerMinZ"])
        spin, row = make_spin_row(
            "2-Finger Emulation Min Z", "Minimum pressure",
            0, 500, 1, z,
            command=f"synclient EmulateTwoFingerMinZ={z}",
        )
        pm_group.add(row)
        self._all_widgets["EmulateTwoFingerMinZ_spin"] = spin

        w = params.get("EmulateTwoFingerMinW",
                        FALLBACK_DEFAULTS["EmulateTwoFingerMinW"])
        spin, row = make_spin_row(
            "2-Finger Emulation Min W", "Minimum finger width",
            0, 20, 1, w,
            command=f"synclient EmulateTwoFingerMinW={w}",
        )
        pm_group.add(row)
        self._all_widgets["EmulateTwoFingerMinW_spin"] = spin

        # Hysteresis settings
        hyst_group = Adw.PreferencesGroup()
        hyst_group.set_title("Hysteresis")
        page.add(hyst_group)

        hh = params.get("HorizHysteresis", FALLBACK_DEFAULTS["HorizHysteresis"])
        spin, row = make_spin_row(
            "Horizontal", "Horizontal pointer stability dead-zone",
            0, 100, 1, hh,
            command=f"synclient HorizHysteresis={hh}",
        )
        hyst_group.add(row)
        self._all_widgets["HorizHysteresis_spin"] = spin

        vh = params.get("VertHysteresis", FALLBACK_DEFAULTS["VertHysteresis"])
        spin, row = make_spin_row(
            "Vertical", "Vertical pointer stability dead-zone",
            0, 100, 1, vh,
            command=f"synclient VertHysteresis={vh}",
        )
        hyst_group.add(row)
        self._all_widgets["VertHysteresis_spin"] = spin

        # Drag and Device settings
        drag_group = Adw.PreferencesGroup()
        drag_group.set_title("Drag and Device")
        page.add(drag_group)

        ld = bool(params.get("LockedDrags", FALLBACK_DEFAULTS["LockedDrags"]))
        sw, row = make_switch_row(
            "Locked Drags",
            "One finger tap-and-hold to lock drag mode",
            ld,
            command=f"synclient LockedDrags={int(ld)}",
        )
        drag_group.add(row)
        self._all_widgets["lockeddrags_switch"] = sw

        ldt = params.get("LockedDragTimeout",
                          FALLBACK_DEFAULTS["LockedDragTimeout"])
        spin, row = make_spin_row(
            "Locked Drag Timeout (ms)", "", 0, 10000, 10, ldt,
            command=f"synclient LockedDragTimeout={ldt}",
        )
        drag_group.add(row)
        self._all_widgets["LockedDragTimeout_spin"] = spin

        grab = bool(params.get("GrabEventDevice",
                                FALLBACK_DEFAULTS["GrabEventDevice"]))
        sw, row = make_switch_row(
            "Grab Event Device",
            "Exclusive access to touchpad event device",
            grab,
            command=f"synclient GrabEventDevice={int(grab)}",
        )
        drag_group.add(row)
        self._all_widgets["grab_switch"] = sw

        clickpad = bool(params.get("ClickPad", FALLBACK_DEFAULTS["ClickPad"]))
        sw, row = make_switch_row(
            "ClickPad",
            "Device is a clickpad (buttons integrated in surface)",
            clickpad,
            command=f"synclient ClickPad={int(clickpad)}",
        )
        drag_group.add(row)
        self._all_widgets["clickpad_switch"] = sw

        return page

    # ---- syndaemon lifecycle ----

    def _on_syndaemon_toggle(self, switch, param):
        """Start or stop syndaemon when the 'Disable While Typing' switch toggles."""
        if switch.get_active():
            self._start_syndaemon()
        else:
            self._stop_syndaemon()

    def _start_syndaemon(self):
        """Launch syndaemon in daemon mode to disable touchpad while typing."""
        if self._syndaemon_proc is not None:
            return
        if not _syndaemon_available():
            self._show_error(
                "'syndaemon' not found.\n\n"
                "Install it with:\n  sudo apt install xserver-xorg-input-synaptics"
            )
            self._all_widgets["syndaemon_switch"].set_active(False)
            return
        try:
            self._syndaemon_proc = subprocess.Popen(
                [SYNDAEMON_CMD, "-d", "-i", "0.5", "-t"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            self._show_error("syndaemon not found.")
            self._all_widgets["syndaemon_switch"].set_active(False)

    def _stop_syndaemon(self):
        """Terminate the running syndaemon process and any orphaned instances."""
        if self._syndaemon_proc is None:
            return
        try:
            self._syndaemon_proc.terminate()
            self._syndaemon_proc.wait(timeout=3)
        except Exception:
            if self._syndaemon_proc:
                self._syndaemon_proc.kill()
        self._syndaemon_proc = None
        subprocess.run(["pkill", "-x", "syndaemon"], capture_output=True)

    def cleanup_syndaemon(self):
        """Public method to ensure syndaemon is stopped (e.g. on window close)."""
        self._stop_syndaemon()

    # ---- real-time apply with debounce ----

    def _connect_realtime(self):
        """Connect all widget change signals to trigger a debounced apply."""
        for name, widget in self._all_widgets.items():
            if isinstance(widget, Gtk.Switch):
                widget.connect("notify::active", lambda s, p: self._schedule_apply())
            elif isinstance(widget, Gtk.Scale):
                widget.connect("value-changed", lambda s: self._schedule_apply())
            elif isinstance(widget, Gtk.SpinButton):
                widget.connect("value-changed", lambda s: self._schedule_apply())
        for card in (self.sec_twofinger, self.sec_corner,
                     self.scroll_twofinger, self.scroll_edge,
                     self.dir_traditional, self.dir_natural):
            card.connect("toggled", lambda c, v: self._schedule_apply())

    def _schedule_apply(self):
        """Schedule a synclient apply with 300ms debounce."""
        if self._apply_timer is not None:
            GLib.source_remove(self._apply_timer)
        self._apply_timer = GLib.timeout_add(300, self._apply_now)

    def _apply_now(self):
        """Execute synclient with the current collected settings."""
        self._apply_timer = None
        settings = self.collect()
        cmd = _build_synclient_args(settings)
        try:
            subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5)
        except Exception:
            pass
        return False

    # ---- collect current widget values ----

    def collect(self):
        """
        Gather all current widget values and return a flat dict of
        synclient-compatible {parameter: value}.
        """
        w = self._all_widgets
        d = {}

        # General
        d["MinSpeed"] = round(w["minspeed_scale"].get_value(), 1)
        d["MaxSpeed"] = round(w["maxspeed_scale"].get_value(), 1)
        d["AccelFactor"] = round(w["accel_scale"].get_value(), 3)
        d["TapAndDragGesture"] = 1 if w["tapdrag_switch"].get_active() else 0
        d["TouchpadOff"] = 1 if w["touchpad_off_switch"].get_active() else 0

        # Clicking
        tap = w["tap_switch"].get_active()
        disable_mid = w["disable_middle_switch"].get_active()
        d["TapButton1"] = 1 if tap else 0
        if self.sec_twofinger.get_active():
            d["TapButton2"] = int(w["TapButton2_spin"].get_value()) if tap else 0
            d["TapButton3"] = 0 if disable_mid else (int(w["TapButton3_spin"].get_value()) if tap else 0)
            d["RTCornerButton"] = 0
            d["RBCornerButton"] = 0
        else:
            d["TapButton2"] = 0
            d["TapButton3"] = 0
            d["RTCornerButton"] = 3 if tap else 0
            d["RBCornerButton"] = 3 if tap else 0
        d["LTCornerButton"] = int(w["LTCornerButton_spin"].get_value())
        d["LBCornerButton"] = int(w["LBCornerButton_spin"].get_value())

        # Scrolling
        is_twofinger = self.scroll_twofinger.get_active()
        d["VertTwoFingerScroll"] = 1 if is_twofinger else 0
        d["HorizTwoFingerScroll"] = 1 if w["horiz_twofinger_switch"].get_active() else 0
        d["VertEdgeScroll"] = 0 if is_twofinger else 1
        d["HorizEdgeScroll"] = 1 if w["horiz_edge_switch"].get_active() else 0
        is_natural = self.dir_natural.get_active()
        delta = abs(int(w["delta_scale"].get_value()))
        delta = -delta if is_natural else delta
        d["VertScrollDelta"] = delta
        d["HorizScrollDelta"] = delta

        # Palm
        d["PalmDetect"] = 1 if w["palm_switch"].get_active() else 0
        d["PalmMinWidth"] = int(w["palm_width_spin"].get_value())
        d["PalmMinZ"] = int(w["palm_z_spin"].get_value())

        # Tap Timing
        for key in ["MaxTapTime", "MaxTapMove", "MaxDoubleTapTime",
                     "SingleTapTimeout", "ClickTime", "EmulateMidButtonTime"]:
            d[key] = int(w[f"{key}_scale"].get_value())

        # Corner buttons, click finger
        for key in ["ClickFinger1", "ClickFinger2", "ClickFinger3"]:
            d[key] = int(w[f"{key}_spin"].get_value())

        # Advanced
        for key in ["LeftEdge", "RightEdge", "TopEdge", "BottomEdge",
                     "FingerLow", "FingerHigh",
                     "PressureMotionMinZ", "PressureMotionMaxZ",
                     "PressureMotionMinFactor", "PressureMotionMaxFactor",
                     "EmulateTwoFingerMinZ", "EmulateTwoFingerMinW",
                     "HorizHysteresis", "VertHysteresis",
                     "LockedDragTimeout"]:
            d[key] = int(w[f"{key}_spin"].get_value())
        d["LockedDrags"] = 1 if w["lockeddrags_switch"].get_active() else 0
        d["GrabEventDevice"] = 1 if w["grab_switch"].get_active() else 0
        d["ClickPad"] = 1 if w["clickpad_switch"].get_active() else 0

        # Circular Scrolling
        d["CircularScrolling"] = 1 if w["circular_switch"].get_active() else 0
        d["CircScrollDelta"] = round(w["circdelta_scale"].get_value(), 2)
        d["CircScrollTrigger"] = int(w["circtrigger_spin"].get_value())
        d["CircularPad"] = 1 if w["circularpad_switch"].get_active() else 0

        # Coasting
        d["CornerCoasting"] = 1 if w["cornercoast_switch"].get_active() else 0
        d["CoastingSpeed"] = int(w["coastspeed_spin"].get_value())
        d["CoastingFriction"] = int(w["coastfriction_spin"].get_value())

        return d

    def apply_defaults_to_ui(self, d):
        """Reset all UI widgets to the values in the given dict (typically defaults)."""
        w = self._all_widgets
        w["minspeed_scale"].set_value(d["MinSpeed"])
        w["maxspeed_scale"].set_value(d["MaxSpeed"])
        w["accel_scale"].set_value(d["AccelFactor"])
        w["tapdrag_switch"].set_active(bool(d["TapAndDragGesture"]))
        w["tap_switch"].set_active(bool(d["TapButton1"]))
        self.sec_twofinger.set_active(True)
        w["delta_scale"].set_value(d["VertScrollDelta"])
        w["palm_switch"].set_active(bool(d["PalmDetect"]))
        w["palm_width_spin"].set_value(d["PalmMinWidth"])
        w["palm_z_spin"].set_value(d["PalmMinZ"])
        w["lockeddrags_switch"].set_active(bool(d["LockedDrags"]))
        w["grab_switch"].set_active(bool(d["GrabEventDevice"]))
        w["clickpad_switch"].set_active(bool(d["ClickPad"]))
        w["touchpad_off_switch"].set_active(bool(d["TouchpadOff"]))
        w["horiz_edge_switch"].set_active(bool(d.get("HorizEdgeScroll", 0)))
        w["horiz_twofinger_switch"].set_active(bool(d.get("HorizTwoFingerScroll", 1)))
        for key in ["RTCornerButton", "RBCornerButton",
                      "LTCornerButton", "LBCornerButton",
                      "ClickFinger1", "ClickFinger2", "ClickFinger3",
                      "TapButton2", "TapButton3"]:
            w[f"{key}_spin"].set_value(d[key])
        for key in ["MaxTapTime", "MaxTapMove", "MaxDoubleTapTime",
                      "SingleTapTimeout", "ClickTime", "EmulateMidButtonTime"]:
            w[f"{key}_scale"].set_value(d[key])
        for key in ["LeftEdge", "RightEdge", "TopEdge", "BottomEdge",
                      "FingerLow", "FingerHigh",
                      "PressureMotionMinZ", "PressureMotionMaxZ",
                      "PressureMotionMinFactor", "PressureMotionMaxFactor",
                      "EmulateTwoFingerMinZ", "EmulateTwoFingerMinW",
                      "HorizHysteresis", "VertHysteresis",
                      "LockedDragTimeout"]:
            w[f"{key}_spin"].set_value(d[key])

        # Circular Scrolling
        w["circular_switch"].set_active(bool(d["CircularScrolling"]))
        w["circdelta_scale"].set_value(d["CircScrollDelta"])
        w["circtrigger_spin"].set_value(d["CircScrollTrigger"])
        w["circularpad_switch"].set_active(bool(d["CircularPad"]))

        # Coasting
        w["cornercoast_switch"].set_active(bool(d["CornerCoasting"]))
        w["coastspeed_spin"].set_value(d["CoastingSpeed"])
        w["coastfriction_spin"].set_value(d["CoastingFriction"])

    def _show_error(self, msg):
        """Display an error dialog with the given message."""
        dialog = Adw.AlertDialog(
            heading="Error",
            body=msg,
        )
        dialog.add_response("ok", "OK")
        dialog.connect("response", lambda d, r: d.close())
        dialog.present(self._window)


# ---------------------------------------------------------------------------
# Mouse placeholder page (displayed when no touchpad-specific settings apply)
# ---------------------------------------------------------------------------

class MousePage(Adw.PreferencesPage):
    """A simple placeholder page shown if the user navigates to a Mouse tab."""

    def __init__(self):
        super().__init__()
        group = Adw.PreferencesGroup()
        group.set_title("Mouse")
        self.add(group)

        lbl = Gtk.Label(label="This app configures the synaptics touchpad driver.\nMouse settings are not available here.")
        lbl.set_halign(Gtk.Align.CENTER)
        lbl.set_margin_top(48)
        lbl.set_margin_bottom(48)
        lbl.set_css_classes(["dim-label"])

        row = Adw.ActionRow()
        row.add_prefix(lbl)
        group.add(row)


# ---------------------------------------------------------------------------
# TestPadWindow — interactive touchpad test window
# ---------------------------------------------------------------------------

class TestPadWindow(Gtk.Window):
    """
    A modal test window with two tabs (Clicking and Scrolling) that provides
    visual feedback when the user interacts with the touchpad.
    """

    def __init__(self, parent):
        super().__init__(title="Touchpad Tester")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_default_size(480, 580)
        self.set_resizable(False)

        # Animation state for flash effects
        self.pointer_x = -1
        self.pointer_y = -1
        self.left_flash = 0.0
        self.right_flash = 0.0
        self.double_flash = 0.0
        self.scroll_up_flash = 0.0
        self.scroll_down_flash = 0.0
        self.scroll_left_flash = 0.0
        self.scroll_right_flash = 0.0

        # Header bar
        header = Gtk.HeaderBar()
        self.set_titlebar(header)

        # Tab switcher (linked toggle buttons)
        self._btn_clicking = Gtk.ToggleButton(label="Clicking")
        self._btn_scrolling = Gtk.ToggleButton(label="Scrolling")
        self._btn_clicking.set_group(self._btn_scrolling)
        self._btn_clicking.set_active(True)
        self._btn_clicking.connect("toggled", self._on_tab_toggled)
        self._btn_scrolling.connect("toggled", self._on_tab_toggled)

        tab_box = Gtk.Box(spacing=0)
        tab_box.add_css_class("linked")
        tab_box.set_halign(Gtk.Align.CENTER)
        tab_box.append(self._btn_clicking)
        tab_box.append(self._btn_scrolling)
        header.set_title_widget(tab_box)

        # Stack with slide transition
        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self._stack.set_transition_duration(200)

        self._stack.add_named(self._build_clicking_page(), "clicking")
        self._stack.add_named(self._build_scrolling_page(), "scrolling")

        self.set_child(self._stack)

        self.present()
        # Start the animation tick
        GLib.timeout_add(50, self._tick)

    def _on_tab_toggled(self, btn):
        """Switch the visible stack page when a tab button is toggled."""
        if self._btn_scrolling.get_active():
            self._stack.set_visible_child_name("scrolling")
        else:
            self._stack.set_visible_child_name("clicking")

    def _build_clicking_page(self):
        """
        Build the clicking test page with a large interactive circle
        and gesture indicators.
        """
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_vexpand(True)

        # Central clicking area
        self.click_da = Gtk.DrawingArea()
        self.click_da.set_hexpand(True)
        self.click_da.set_vexpand(True)
        self.click_da.set_draw_func(self._on_click_draw)
        self.click_da.set_can_focus(True)
        self.click_da.set_margin_top(24)
        self.click_da.set_margin_bottom(16)

        # Gesture controllers for left, right, and middle clicks
        left_gesture = Gtk.GestureClick()
        left_gesture.set_button(1)
        left_gesture.connect("pressed", self._on_click_pressed)
        left_gesture.connect("released", self._on_click_released)
        self.click_da.add_controller(left_gesture)

        right_gesture = Gtk.GestureClick()
        right_gesture.set_button(3)
        right_gesture.connect("pressed", self._on_click_pressed)
        right_gesture.connect("released", self._on_click_released)
        self.click_da.add_controller(right_gesture)

        middle_gesture = Gtk.GestureClick()
        middle_gesture.set_button(2)
        middle_gesture.connect("pressed", self._on_click_pressed)
        middle_gesture.connect("released", self._on_click_released)
        self.click_da.add_controller(middle_gesture)

        # Pointer motion tracking
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_click_motion)
        motion.connect("enter", lambda c, x, y: self.click_da.grab_focus())
        motion.connect("leave", lambda c: setattr(self, 'pointer_x', -1) or setattr(self, 'pointer_y', -1))
        self.click_da.add_controller(motion)

        outer.append(self.click_da)

        # Check indicators for click detection
        indicators = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        indicators.set_halign(Gtk.Align.CENTER)
        indicators.set_margin_bottom(24)

        self.primary_indicator = self._make_check_row("Primary Click")
        self.secondary_indicator = self._make_check_row("Secondary Click")
        self.double_indicator = self._make_check_row("Double Click")

        indicators.append(self.primary_indicator)
        indicators.append(self.secondary_indicator)
        indicators.append(self.double_indicator)
        outer.append(indicators)

        return outer

    def _build_scrolling_page(self):
        """
        Build the scrolling test page with a grid area
        and direction indicators.
        """
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_vexpand(True)

        # Scrolling area
        self.scroll_da = Gtk.DrawingArea()
        self.scroll_da.set_hexpand(True)
        self.scroll_da.set_vexpand(True)
        self.scroll_da.set_draw_func(self._on_scroll_draw)
        self.scroll_da.set_can_focus(True)
        self.scroll_da.set_margin_top(24)
        self.scroll_da.set_margin_bottom(16)

        # Scroll event controller
        scroll_gesture = Gtk.EventControllerScroll(
            flags=Gtk.EventControllerScrollFlags.BOTH_AXES
        )
        scroll_gesture.connect("scroll", self._on_scroll)
        self.scroll_da.add_controller(scroll_gesture)

        outer.append(self.scroll_da)

        # Direction indicators
        indicators = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        indicators.set_halign(Gtk.Align.CENTER)
        indicators.set_margin_bottom(24)

        self.scroll_up_indicator = self._make_check_row("Scroll Up")
        self.scroll_down_indicator = self._make_check_row("Scroll Down")
        self.scroll_left_indicator = self._make_check_row("Scroll Left")
        self.scroll_right_indicator = self._make_check_row("Scroll Right")

        indicators.append(self.scroll_up_indicator)
        indicators.append(self.scroll_down_indicator)
        indicators.append(self.scroll_left_indicator)
        indicators.append(self.scroll_right_indicator)
        outer.append(indicators)

        return outer

    @staticmethod
    def _make_check_row(text):
        """
        Create a row with a circular check icon and a text label
        for showing detected gestures.
        """
        box = Gtk.Box(spacing=12)
        box.set_halign(Gtk.Align.CENTER)

        icon = Gtk.DrawingArea()
        icon.set_size_request(24, 24)
        icon.set_draw_func(lambda area, cr, w, h: _draw_check_icon(cr, w, h, False))

        lbl = Gtk.Label(label=text)
        lbl.set_css_classes(["heading"])
        lbl.set_size_request(160, -1)
        lbl.set_xalign(0)

        box.append(icon)
        box.append(lbl)
        box._icon = icon
        box._label = lbl
        box._text = text
        return box

    # -- Clicking tab drawing --

    def _on_click_draw(self, area, cr, w, h):
        """Draw the clicking test area with circle, text, flash effects, and pointer."""
        cx, cy = w // 2, h // 2
        radius = min(w, h) // 2 - 20

        # Outer circle shadow
        cr.set_source_rgba(0, 0, 0, 0.15)
        cr.arc(cx + 1, cy + 2, radius, 0, 2 * 3.14159)
        cr.fill()

        # Main circle background
        cr.set_source_rgba(0.2, 0.2, 0.2, 1.0)
        cr.arc(cx, cy, radius, 0, 2 * 3.14159)
        cr.fill()

        # Circle border
        cr.set_source_rgba(1, 1, 1, 0.08)
        cr.set_line_width(2)
        cr.arc(cx, cy, radius, 0, 2 * 3.14159)
        cr.stroke()

        # "Click Here" text
        layout = Pango.Layout(area.create_pango_context())
        layout.set_markup(
            '<span size="x-large" weight="bold" foreground="white">Click Here</span>'
        )
        layout.set_alignment(Pango.Alignment.CENTER)
        tw, th = layout.get_pixel_size()
        cr.move_to(cx - tw // 2, cy - th // 2)
        cr.set_source_rgba(1, 1, 1, 0.8)
        PangoCairo.show_layout(cr, layout)

        # Click flash rings (pulse outward on click)
        for flash_val, color in [
            (self.left_flash, GREEN),
            (self.right_flash, (0.9, 0.3, 0.2)),
            (self.double_flash, (0.4, 0.6, 1.0)),
        ]:
            if flash_val > 0.05:
                r = radius + 10 * flash_val
                a = min(flash_val * 0.8, 0.6)
                cr.set_source_rgba(color[0], color[1], color[2], a * 0.3)
                cr.arc(cx, cy, r, 0, 2 * 3.14159)
                cr.fill()
                cr.set_source_rgba(color[0], color[1], color[2], a)
                cr.set_line_width(3)
                cr.arc(cx, cy, r, 0, 2 * 3.14159)
                cr.stroke()

        # Pointer dot
        if self.pointer_x >= 0 and self.pointer_y >= 0:
            px, py = self.pointer_x, self.pointer_y
            cr.set_source_rgba(1, 1, 1, 0.3)
            cr.arc(px, py, 10, 0, 2 * 3.14159)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.6)
            cr.arc(px, py, 10, 0, 2 * 3.14159)
            cr.set_line_width(2)
            cr.stroke()

    def _on_click_motion(self, controller, x, y):
        """Track pointer position for drawing the pointer dot."""
        self.pointer_x = x
        self.pointer_y = y
        self.click_da.queue_draw()

    def _on_click_pressed(self, gesture, n_press, x, y):
        """Handle click press events — trigger flash and indicator pulse."""
        btn = gesture.get_current_button()
        if btn == 1:
            self.left_flash = 1.0
            self._pulse_check(self.primary_indicator)
            if n_press >= 2:
                self.double_flash = 1.0
                self._pulse_check(self.double_indicator)
        elif btn == 3:
            self.right_flash = 1.0
            self._pulse_check(self.secondary_indicator)
        elif btn == 2:
            self.double_flash = 1.0
            self._pulse_check(self.double_indicator)
        self.click_da.queue_draw()

    def _on_click_released(self, gesture, n_press, x, y):
        """Redraw the clicking area on release."""
        self.click_da.queue_draw()

    # -- Scrolling tab drawing --

    def _on_scroll_draw(self, area, cr, w, h):
        """Draw the scrolling test area with grid, crosshair, and arrow effects."""
        # Background grid
        cr.set_source_rgba(1, 1, 1, 0.04)
        cr.set_line_width(1)
        for x in range(0, w, 40):
            cr.move_to(x, 0)
            cr.line_to(x, h)
            cr.stroke()
        for y in range(0, h, 40):
            cr.move_to(0, y)
            cr.line_to(w, y)
            cr.stroke()

        # Center crosshair
        cx, cy = w // 2, h // 2
        cr.set_source_rgba(1, 1, 1, 0.1)
        cr.set_line_width(1)
        cr.move_to(cx - 30, cy)
        cr.line_to(cx + 30, cy)
        cr.stroke()
        cr.move_to(cx, cy - 30)
        cr.line_to(cx, cy + 30)
        cr.stroke()

        # Scroll arrows for each direction
        for direction, flash in [
            ("up", self.scroll_up_flash),
            ("down", self.scroll_down_flash),
            ("left", self.scroll_left_flash),
            ("right", self.scroll_right_flash),
        ]:
            self._draw_scroll_arrow(cr, cx, cy, direction, flash)

    def _draw_scroll_arrow(self, cr, cx, cy, direction, flash):
        """Draw a directional arrow that expands with the flash value."""
        if flash <= 0.05:
            return
        cr.set_source_rgba(0.3, 0.6, 1.0, min(flash, 0.8))
        cr.set_line_width(3)
        cr.set_line_cap(1)
        off = 30 + flash * 20

        if direction == "up":
            x, y = cx, cy - 60
            cr.move_to(x, y + off)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x - 10, y + 10)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x + 10, y + 10)
            cr.line_to(x, y)
            cr.stroke()
        elif direction == "down":
            x, y = cx, cy + 60
            cr.move_to(x, y - off)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x - 10, y - 10)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x + 10, y - 10)
            cr.line_to(x, y)
            cr.stroke()
        elif direction == "left":
            x, y = cx - 80, cy
            cr.move_to(x + off, y)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x + 10, y - 10)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x + 10, y + 10)
            cr.line_to(x, y)
            cr.stroke()
        elif direction == "right":
            x, y = cx + 80, cy
            cr.move_to(x - off, y)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x - 10, y - 10)
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x - 10, y + 10)
            cr.line_to(x, y)
            cr.stroke()

    def _on_scroll(self, controller, dx, dy):
        """
        Handle scroll events — trigger direction arrows and indicator pulses.
        Returns True to consume the event.
        """
        if dy < 0:
            self.scroll_up_flash = 1.0
            self._pulse_check(self.scroll_up_indicator)
        elif dy > 0:
            self.scroll_down_flash = 1.0
            self._pulse_check(self.scroll_down_indicator)
        if dx < 0:
            self.scroll_left_flash = 1.0
            self._pulse_check(self.scroll_left_indicator)
        elif dx > 0:
            self.scroll_right_flash = 1.0
            self._pulse_check(self.scroll_right_indicator)
        self.scroll_da.queue_draw()
        return True

    # -- Check indicator pulse animation --

    def _pulse_check(self, row):
        """Briefly activate a check icon to indicate a detected gesture."""
        icon_area = row._icon

        def _redraw(area, cr, w, h):
            _draw_check_icon(cr, w, h, True)

        icon_area.set_draw_func(_redraw)
        icon_area.queue_draw()

        def _restore(area, cr, w, h):
            _draw_check_icon(cr, w, h, False)

        GLib.timeout_add(600, lambda: (
            icon_area.set_draw_func(_restore) or icon_area.queue_draw() or False
        ))

    # -- Animation tick --

    def _tick(self):
        """
        Animation tick that decays all flash values.
        Runs every 50ms via GLib.timeout_add.
        """
        decay = 0.04
        dirty = False
        for attr in ("left_flash", "right_flash", "double_flash",
                     "scroll_up_flash", "scroll_down_flash",
                     "scroll_left_flash", "scroll_right_flash"):
            val = getattr(self, attr)
            if val > 0:
                setattr(self, attr, max(0, val - decay))
                dirty = True
        if dirty:
            if self._stack.get_visible_child_name() == "clicking":
                self.click_da.queue_draw()
            else:
                self.scroll_da.queue_draw()
        return True


# ---------------------------------------------------------------------------
# SynapticsConfigWindow — main application window
# ---------------------------------------------------------------------------

class SynapticsConfigWindow(Gtk.Window):
    """
    The primary application window. Builds the tabbed UI with header bar,
    preference pages, action bar, and handles save/restore/test actions.
    """

    def __init__(self, app):
        super().__init__()
        self.set_application(app)
        self.set_default_size(800, 700)
        self._app = app
        self.set_title("Touchpad Settings")

        # Force dark mode
        style_mgr = Adw.StyleManager.get_default()
        style_mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)

        # Check for synclient availability
        if not _synclient_available():
            self._fatal_error(
                "'synclient' not found.\n\n"
                "Please install the synaptics touchpad driver:\n"
                "  sudo apt install xserver-xorg-input-synaptics"
            )
            return

        self.current_params = _read_synclient_params()
        self._setup_css()
        self._build_ui()

    def _setup_css(self):
        """Load the custom CSS provider for the application."""
        css_provider = Gtk.CssProvider()
        css_provider.load_from_string(CSS)
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display, css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def _build_ui(self):
        """Build the complete window UI: header bar, view stack, action bar."""
        header = Gtk.HeaderBar()
        self.set_titlebar(header)

        self.touchpad_pages = TouchpadPages(self.current_params, self)

        # Tabbed view stack with wide switcher
        stack = Adw.ViewStack()

        stack.add_titled_with_icon(self.touchpad_pages.general_page, "general", "General", "preferences-other-symbolic")
        stack.add_titled_with_icon(self.touchpad_pages.clicking_page, "clicking", "Clicking", "input-gaming-symbolic")
        stack.add_titled_with_icon(self.touchpad_pages.scrolling_page, "scrolling", "Scrolling", "mail-replied-symbolic")
        stack.add_titled_with_icon(self.touchpad_pages.advanced_page, "advanced", "Advanced", "emblem-system-symbolic")
        switcher = Adw.ViewSwitcher()
        switcher.set_stack(stack)
        switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)

        # Scrollable content area
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_child(stack)
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        # Test button
        test_btn = Gtk.Button(label="Test Settings")
        test_btn.add_css_class("pill")
        test_btn.add_css_class("suggested-action")
        test_btn.set_halign(Gtk.Align.CENTER)
        test_btn.set_margin_top(6)
        test_btn.set_margin_bottom(6)
        test_btn.connect("clicked", self._on_test)

        # Bottom action bar
        action_bar = Gtk.ActionBar()
        defaults_btn = Gtk.Button(label="Restore Defaults")
        defaults_btn.connect("clicked", self._on_restore_defaults)
        action_bar.pack_start(defaults_btn)
        save_btn = Gtk.Button(label="Apply")
        save_btn.add_css_class("suggested-action")
        save_btn.connect("clicked", self._on_save)
        action_bar.pack_end(save_btn)

        # Main content layout
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(scrolled)
        content.append(test_btn)
        content.append(action_bar)

        self._toast_overlay = Adw.ToastOverlay()
        self._toast_overlay.set_child(content)
        self.set_child(self._toast_overlay)

    def _gather_settings(self):
        """Collect current settings from all UI widgets."""
        return self.touchpad_pages.collect()

    def _on_apply(self, btn):
        """Apply current settings via synclient immediately."""
        settings = self._gather_settings()
        cmd = _build_synclient_args(settings)
        try:
            subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5)
            self._show_toast("Settings applied successfully")
        except subprocess.CalledProcessError as exc:
            self._show_toast(
                f"Failed to apply settings: {exc.stderr.strip()}"
            )
        except Exception as exc:
            self._show_toast(str(exc))

    def _show_toast(self, msg):
        """Show a brief toast notification."""
        toast = Adw.Toast.new(msg)
        toast.set_timeout(3)
        self._toast_overlay.add_toast(toast)

    # -- Save to /etc via pkexec/sudo --

    def _on_save(self, btn):
        """
        Save the current configuration persistently to
        /etc/X11/xorg.conf.d/70-synaptics.conf.
        Tries pkexec first, falls back to sudo via a password dialog.
        """
        settings = self._gather_settings()
        config_text = _generate_xorg_config(settings)

        # Write config to a temp file
        tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".conf", delete=False)
        tmp.write(config_text)
        tmp.close()
        tmp_path = tmp.name

        # Attempt pkexec (PolicyKit)
        try:
            result = subprocess.run(
                ["pkexec", "cp", tmp_path, XORG_CONF_PATH],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                os.unlink(tmp_path)
                self._show_toast(
                    "Configuration saved. Restart session for changes to take effect."
                )
                return
            if result.returncode in (126, 127):
                # pkexec dismissed or unavailable
                os.unlink(tmp_path)
                return
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        # Fallback: sudo with password dialog
        SudoDialog(self, lambda response, password: self._on_sudo_response(
            response, password, tmp_path
        ))

    def _on_sudo_response(self, response, password, tmp_path):
        """Handle the sudo password dialog response."""
        if response != Gtk.ResponseType.OK or not password:
            os.unlink(tmp_path)
            return

        try:
            proc = subprocess.Popen(
                ["sudo", "-S", "cp", tmp_path, XORG_CONF_PATH],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True,
            )
            stdout, stderr = proc.communicate(input=password + "\n", timeout=10)
            if proc.returncode == 0:
                self._show_toast(
                    "Configuration saved. Restart session for changes to take effect."
                )
            else:
                self._show_error(
                    f"Failed to save configuration.\n\nsudo error: {stderr.strip()}"
                )
        except Exception as exc:
            self._show_error(f"Error: {exc}")
        finally:
            os.unlink(tmp_path)

    # -- Test Settings --

    def _on_test(self, btn):
        """
        Apply current settings and open the interactive touchpad test window.
        """
        settings = self._gather_settings()
        cmd = _build_synclient_args(settings)
        try:
            subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5)
        except Exception as exc:
            self._show_error(f"Could not apply settings: {exc}")
            return

        TestPadWindow(self)

    # -- Restore Defaults --

    def _on_restore_defaults(self, btn):
        """Show a confirmation dialog before restoring factory defaults."""
        dialog = Adw.AlertDialog(
            heading="Restore default settings?",
            body="All touchpad settings will be reset to their factory defaults.",
        )
        dialog.add_response("cancel", "_Cancel")
        dialog.add_response("restore", "_Restore")
        dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.connect("response", self._on_restore_response)
        dialog.present(self)

    def _on_restore_response(self, dialog, response):
        """Apply default settings and reset the UI."""
        dialog.close()
        if response != "restore":
            return

        defaults = dict(FALLBACK_DEFAULTS)
        defaults["TouchpadOff"] = 0
        cmd = _build_synclient_args(defaults)
        try:
            subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5)
        except Exception as exc:
            self._show_error(f"Failed to restore defaults: {exc}")
            return

        self.touchpad_pages._stop_syndaemon()
        self.touchpad_pages._all_widgets["syndaemon_switch"].set_active(False)
        self.touchpad_pages.apply_defaults_to_ui(defaults)
        self._show_info("Defaults restored and applied.")

    # -- Dialogs --

    def _show_info(self, msg):
        """Show an informational dialog."""
        dialog = Adw.AlertDialog(
            heading="Info",
            body=msg,
        )
        dialog.add_response("ok", "OK")
        dialog.connect("response", lambda d, r: d.close())
        dialog.present(self)

    def _show_error(self, msg):
        """Show an error dialog."""
        dialog = Adw.AlertDialog(
            heading="Error",
            body=msg,
        )
        dialog.add_response("ok", "OK")
        dialog.connect("response", lambda d, r: d.close())
        dialog.present(self)

    def _fatal_error(self, msg):
        """Show an error dialog and close the window on dismiss."""
        dialog = Adw.AlertDialog(
            heading="Error",
            body=msg,
        )
        dialog.add_response("ok", "OK")
        dialog.connect("response", lambda d, r: d.close() or self.close())
        dialog.present(self)


# ---------------------------------------------------------------------------
# SudoDialog — password dialog for elevated file copy
# ---------------------------------------------------------------------------

class SudoDialog(Gtk.Window):
    """
    A modal dialog that prompts for a sudo password to copy the
    configuration file to /etc/X11/xorg.conf.d/.
    """

    def __init__(self, parent, callback):
        super().__init__(
            title="Authentication Required",
            transient_for=parent, modal=True,
        )
        self.set_default_size(400, 150)
        self._callback = callback

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vbox.set_margin_start(16)
        vbox.set_margin_end(16)
        vbox.set_margin_top(16)
        vbox.set_margin_bottom(8)
        self.set_child(vbox)

        # Explanation label
        lbl = Gtk.Label()
        lbl.set_halign(Gtk.Align.START)
        lbl.set_markup(
            f"Elevated privileges are required to write to\n<b>{XORG_CONF_PATH}</b>"
        )
        vbox.append(lbl)

        # Password entry
        self.password_entry = Gtk.Entry()
        self.password_entry.set_visibility(False)
        self.password_entry.set_placeholder_text("Password")
        self.password_entry.set_hexpand(True)
        self.password_entry.set_margin_top(8)
        vbox.append(self.password_entry)

        # Buttons
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)
        btn_box.set_margin_top(12)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.connect("clicked", lambda b: self._respond(Gtk.ResponseType.CANCEL))
        btn_box.append(cancel_btn)

        auth_btn = Gtk.Button(label="Authenticate")
        auth_btn.add_css_class("suggested-action")
        auth_btn.connect("clicked", lambda b: self._respond(Gtk.ResponseType.OK))
        btn_box.append(auth_btn)

        # Enter key in password entry triggers authentication
        self.password_entry.connect("activate", lambda e: self._respond(Gtk.ResponseType.OK))

        vbox.append(btn_box)
        self.present()

    def _respond(self, response):
        """Callback with the dialog response and password."""
        password = self.password_entry.get_text()
        self.close()
        self._callback(response, password)


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

class SynapticsConfigApp(Adw.Application):
    """The Adw.Application subclass that manages the main window."""

    def __init__(self):
        super().__init__(
            application_id="org.synaptics.touchpad.config",
        )
        self.connect("activate", self.on_activate)

    def on_activate(self, app):
        """Create and present the main configuration window."""
        win = SynapticsConfigWindow(app)
        win.present()


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = SynapticsConfigApp()

    # Gracefully shut down on Ctrl+C / SIGTERM
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit, None)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit, None)

    app.run(sys.argv)
