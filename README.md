# Local Image-to-Markdown Converter

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-green.svg)](https://www.python.org/)
[![Privacy](https://img.shields.io/badge/Privacy-100%25%20Local-black.svg)](#why-use-this)

A privacy-first, 100% local tool that converts screenshots, scanned documents, tables, and formulas into clean Markdown—without uploading your files to third-party cloud services.

## Why Use This?
* **Complete Privacy:** Runs exclusively on `127.0.0.1` with telemetry disabled. Sensitive documents, notes, and internal screenshots never leave your machine.
* **Massive LLM Token Savings:** Passing a single screenshot to a multimodal LLM consumes ~1,500–2,500 vision tokens. Converting images into structured Markdown reduces token usage by **3x–5x** and lets you use cheaper, text-only LLMs.
* **Laptop-Friendly Memory Management (8–16 GB RAM):**
  * **Fast Mode (`Docling`):** Runs lightweight layout & OCR models on CPU (~1.5 GB RAM) without loading an LLM.
  * **Smart Mode (`glm-ocr` via Ollama):** Uses a specialized Vision-Language Model for complex tables and LaTeX math, then immediately unloads the model from memory (`keep_alive: 0`).

## Quick Start

### 1. Clone and Install
```bash
git clone [https://github.com/megaknight777/local-img2md.git](https://github.com/megaknight777/local-img2md.git)
cd local-img2md

python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

*(Optional)* To enable **Smart Mode**, install [Ollama](https://ollama.com) and make sure the Ollama service is running. The app will automatically download `glm-ocr:q8_0` (~1.8 GB) on your first Smart-mode run, or you can pre-pull it manually:
```bash
ollama pull glm-ocr:q8_0
```

### 2. Run the Web UI
```bash
python app.py
```
Your browser will open automatically at `http://127.0.0.1:7860`.

## True Air-Gapped / Offline Mode
After running both modes once to cache the model weights locally, you can disable all outbound network checks:
```bash
export HF_HUB_OFFLINE=1
python app.py
```

## License
Distributed under the MIT License. See [`LICENSE`](LICENSE) for more information.

