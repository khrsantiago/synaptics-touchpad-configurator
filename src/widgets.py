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

from drawing import draw_traditional_scroll, draw_natural_scroll, draw_twofinger_scroll, draw_edge_scroll, draw_corner_push, draw_twofinger_push, draw_tap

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
        value_format = f"{{:.{digits}f}}"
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
    if hasattr(scale, 'set_round_digits'):
        scale.set_round_digits(digits)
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
