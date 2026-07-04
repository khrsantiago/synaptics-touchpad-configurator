# Synaptics Touchpad Configurator

[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

A modern GTK4/Libadwaita GUI for configuring Synaptics touchpad drivers on Linux. Provides real-time settings application with persistent save via `synclient`.

## Screenshots

![General](screenshots/general.png)
![Clicking](screenshots/clicking.png)
![Scrolling](screenshots/scrolling.png)
![Advanced](screenshots/advanced.png)
![Test Settings](screenshots/test.png)

## Features

- **Real-time configuration** — changes apply instantly as you adjust widgets (300ms debounce)
- **Persistent save** — saves permanently to `/etc/X11/xorg.conf.d/70-synaptics.conf` via `pkexec`/`sudo`
- **Modern dark UI** — Adwaita dark theme with custom styling
- **Tabbed interface** — four organized tabs: General, Clicking, Scrolling, Advanced
- **Command reference** — every setting shows its `synclient` command; click to copy to clipboard
- **Visual touchpad test** — interactive area to test clicks and scroll gestures
- **Selection cards** — visual radio-button cards for secondary click method, scroll method, and scroll direction
- **Restore defaults** — one-click reset to all default values

## Requirements

- Python 3.10+
- GTK 4
- Libadwaita 1
- `python-gobject` (PyGObject)
- `synclient` (from `xserver-xorg-input-synaptics`)
- `pkexec` or `sudo` for persistent saves

### Debian/Ubuntu

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 xserver-xorg-input-synaptics
```

### Fedora

```bash
sudo dnf install python3-gobject gtk4 libadwaita xorg-x11-drv-synaptics
```

### Arch Linux

```bash
sudo pacman -S python-gobject gtk4 libadwaita xf86-input-synaptics
```

## Installation

### 1. Install system dependencies

**Debian/Ubuntu:**
```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 xserver-xorg-input-synaptics
```

**Fedora:**
```bash
sudo dnf install python3-gobject gtk4 libadwaita xorg-x11-drv-synaptics
```

**Arch Linux:**
```bash
sudo pacman -S python-gobject gtk4 libadwaita xf86-input-synaptics
```

### 2. Set up Python environment

```bash
git clone https://github.com/khrsantiago/synaptics-touchpad-configurator.git
cd synaptics-touchpad-configurator
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Run

```bash
python src/main.py
```

## Usage

1. Launch the application
2. Navigate through the four tabs to configure your touchpad
3. Settings apply in real-time as you adjust widgets
4. Click **Apply** to save settings permanently (requires authentication)
5. Use **Restore Defaults** to reset all settings

## Testing

```bash
pytest test/
```

## Contributing

Contributions are welcome! To contribute:

1. Fork the repository
2. Create a new branch (`git checkout -b feature/my-feature`)
3. Make your changes and commit (`git commit -am 'Add new feature'`)
4. Push to the branch (`git push origin feature/my-feature`)
5. Open a Pull Request

## Project Structure

```text
├── .devcontainer/      # Configuration for VS Code Dev Containers
├── src/                # Main source code
│   └── main.py         # Application entry point
├── test/               # Unit and integration tests
├── .gitignore          # Git ignored files
├── LICENSE             # Project license
├── pyproject.toml      # Project metadata (PEP 621)
├── requirements.txt    # Test dependencies
└── README.md           # The file you are currently reading
```

## License

GNU General Public License v3.0. See [LICENSE](LICENSE) for details.
