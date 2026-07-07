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

from constants import FALLBACK_DEFAULTS, SYNCLIENT_META
from core import _syndaemon_available, _build_synclient_args
from constants import SYNDAEMON_CMD
from drawing import draw_traditional_scroll, draw_natural_scroll, draw_twofinger_scroll, draw_edge_scroll, draw_corner_push, draw_twofinger_push, draw_tap
from widgets import SelectionCard, _make_cmd_label, make_switch_row, make_slider_row, make_spin_row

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
            command="syndaemon -i 0.5 -t",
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

        sub_lbl = Gtk.Label(label="Base speed multiplier for cursor movement")
        sub_lbl.set_halign(Gtk.Align.START)
        sub_lbl.set_css_classes(["caption", "dim-label"])
        speed_box.append(sub_lbl)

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
            subtitle="Upper limit for cursor speed during fast gestures",
            command=f"synclient MaxSpeed={ms2:.1f}",
        )
        group.add(row)
        self._all_widgets["maxspeed_scale"] = scale

        # Acceleration (AccelFactor slider)
        af = params.get("AccelFactor", FALLBACK_DEFAULTS["AccelFactor"])
        scale, lbl, row = make_slider_row(
            "Acceleration", 0.001, 1.0, 0.001, af, 3,
            subtitle="How quickly cursor accelerates with finger speed",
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

        for label, key, subtitle in [
            ("Max Tap Time", "MaxTapTime", "Maximum duration of a tap gesture"),
            ("Max Tap Move", "MaxTapMove", "Max distance finger can move during a tap"),
            ("Max Double-Tap Time", "MaxDoubleTapTime", "Max interval between two taps for double-tap"),
            ("Single-Tap Timeout", "SingleTapTimeout", "Delay before a tap is treated as a click"),
            ("Click Time", "ClickTime", "Duration of the generated click event"),
            ("Emulate Mid-Button Time", "EmulateMidButtonTime",
             "Delay before left+right click becomes middle click"),
        ]:
            lo, hi, step = SYNCLIENT_META.get(key, (0, 500, 1))
            val = params.get(key, FALLBACK_DEFAULTS[key])
            scale, lbl, row = make_slider_row(label, lo, hi, step, val, 0,
                subtitle=subtitle,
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

        for label, key, subtitle in [
            ("Left Edge", "LeftEdge", "X coordinate of the left edge in pixels"),
            ("Right Edge", "RightEdge", "X coordinate of the right edge in pixels"),
            ("Top Edge", "TopEdge", "Y coordinate of the top edge in pixels"),
            ("Bottom Edge", "BottomEdge", "Y coordinate of the bottom edge in pixels"),
        ]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            lo, hi, step = SYNCLIENT_META.get(key, (0, 3000, 1))
            spin, row = make_spin_row(label, subtitle, lo, hi, step, val,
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

        for label, key, subtitle in [
            ("Min Z", "PressureMotionMinZ",
             "Minimum pressure for pointer motion to start"),
            ("Max Z", "PressureMotionMaxZ",
             "Maximum pressure before full sensitivity is reached"),
            ("Min Factor", "PressureMotionMinFactor",
             "Acceleration factor at minimum pressure"),
            ("Max Factor", "PressureMotionMaxFactor",
             "Acceleration factor at maximum pressure"),
        ]:
            val = params.get(key, FALLBACK_DEFAULTS[key])
            lo, hi, step = SYNCLIENT_META.get(key, (0, 500, 1))
            spin, row = make_spin_row(label, subtitle, lo, hi, step, val,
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
            "Locked Drag Timeout (ms)",
            "Time before locked drag is automatically released",
            0, 10000, 10, ldt,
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
                [SYNDAEMON_CMD, "-i", "0.5", "-t"],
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
