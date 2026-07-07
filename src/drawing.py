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
from constants import GREEN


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
