# python-template

[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A base template for Python projects featuring an organized structure and initial configuration.

## 🚀 Features

- Standardized folder structure (`src/`, `test/`).
- Development environment configuration (DevContainers).
- Dependency management via `requirements.txt`.
- Ready for unit testing.

## 🛠️ Prerequisites

Before you begin, ensure you have the following installed:

- [Python 3.11 or higher](https://www.python.org/downloads/)
- [pip](https://pip.pypa.io/en/stable/installation/)
- (Optional) [Virtualenv](https://virtualenv.pypa.io/en/latest/)

## 📦 Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/khrsantiago/python-template.git
   cd python-template
   ```

2. **Create a virtual environment:**
   ```bash
   python -m venv venv
   ```

3. **Activate the virtual environment:**
   - On Windows:
     ```bash
     venv\Scripts\activate
     ```
   - On macOS/Linux:
     ```bash
     source venv/bin/activate
     ```

4. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

## 💻 Usage

To run the main application (adjust according to your entry point):

```bash
python src/main.py
```

## 🧪 Testing

This project uses `pytest` (or your preferred framework) for testing. To run them:

```bash
pytest test/
```

## 📁 Project Structure

```text
├── .devcontainer/      # Configuration for VS Code Dev Containers
├── src/                # Main source code
├── test/               # Unit and integration tests
├── .gitignore          # Git ignored files
├── LICENSE             # Project license
├── requirements.txt    # Project dependencies
└── README.md           # The file you are currently reading
```

## 🤝 Contributing

Contributions are welcome! To contribute:

1. **Fork** the project.
2. Create a new branch (`git checkout -b feature/NewFeature`).
3. Make your changes and **Commit** them (`git commit -m 'Add new feature'`).
4. **Push** to the branch (`git push origin feature/NewFeature`).
5. Open a **Pull Request**.

## 📄 License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---
Developed by [Your Name/User](https://github.com/khrsantiago)