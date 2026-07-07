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

from windows import SynapticsConfigWindow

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
