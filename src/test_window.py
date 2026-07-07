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
from gi.repository import Gtk, Gdk, GLib, GObject, Adw, Pango, PangoCairo, Gio
from constants import GREEN
from drawing import _draw_check_icon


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
