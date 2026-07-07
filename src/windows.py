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

from constants import CSS, FALLBACK_DEFAULTS, XORG_CONF_PATH
from core import _synclient_available, _read_synclient_params, _build_synclient_args, _generate_xorg_config
from pages import TouchpadPages
from test_window import TestPadWindow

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
        
        # Wayland warning
        if os.environ.get("WAYLAND_DISPLAY"):
            wayland_lbl = Gtk.Label(
                label="Warning: You are using Wayland. This application requires X11 and the synaptics driver. Settings will likely not apply."
            )
            wayland_lbl.set_css_classes(["error", "card"])
            wayland_lbl.set_margin_top(8)
            wayland_lbl.set_margin_bottom(8)
            wayland_lbl.set_margin_start(16)
            wayland_lbl.set_margin_end(16)
            wayland_lbl.set_wrap(True)
            content.append(wayland_lbl)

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
