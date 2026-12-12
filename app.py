import base64
import gc
import io
import os
import tempfile
import time
from pathlib import Path

# Disable Gradio telemetry before importing gradio
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

import gradio as gr
import requests
from PIL import Image

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_VLM_MODEL = "glm-ocr:q8_0"

_docling_converter = None


def get_docling_converter():
    """Lazy-load Docling so idle RAM usage stays minimal."""
    global _docling_converter
    if _docling_converter is None:
        from docling.document_converter import DocumentConverter
        _docling_converter = DocumentConverter()
    return _docling_converter


def convert_with_docling(image_path: str) -> str:
    """Fast CPU-friendly conversion without loading an LLM."""
    converter = get_docling_converter()
    result = converter.convert(image_path)
    md_text = result.document.export_to_markdown()
    gc.collect()
    return md_text.strip()


def prepare_image_base64(image_path: str, max_side: int = 2048) -> str:
    """Resize high-DPI screenshots to max 2048px to prevent VLM context overflow."""
    with Image.open(image_path) as img:
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        if max(img.size) > max_side:
            img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("utf-8")


def ensure_ollama_model(model_name: str) -> bool:
    """Check if Ollama is running and automatically pull the model if missing."""
    try:
        tags_resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        tags_resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Cannot connect to Ollama at 127.0.0.1:11434. "
            "Please start Ollama first (run 'ollama serve' or open the Ollama app)."
        )

    installed = [m.get("name", "") for m in tags_resp.json().get("models", [])]
    if model_name in installed or f"{model_name}:latest" in installed:
        return False

    # Model not found locally -> pull automatically via local Ollama API
    pull_resp = requests.post(
        f"{OLLAMA_BASE_URL}/api/pull",
        json={"model": model_name, "stream": False},
        timeout=1800,
    )
    pull_resp.raise_for_status()
    return True


def convert_with_ollama(image_path: str, model_name: str) -> str:
    """High-accuracy VLM OCR with immediate RAM/VRAM release (keep_alive: 0)."""
    img_b64 = prepare_image_base64(image_path)

    payload = {
        "model": model_name,
        "stream": False,
        "keep_alive": 0,  # Immediately unload model from RAM/VRAM after response
        "options": {
            "num_ctx": 16384,
            "temperature": 0.0,
        },
        "messages": [
            {
                "role": "user",
                "content": "Text Recognition:",
                "images": [img_b64],
            }
        ],
    }

    resp = requests.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload, timeout=180)
    resp.raise_for_status()
    return resp.json().get("message", {}).get("content", "").strip()


def process_images(files, mode: str, model_name: str):
    if not files:
        yield "", "", None, "Please upload at least one image."
        return

    start_time = time.perf_counter()
    sections = []
    use_vlm = mode.startswith("Smart")
    clean_model = model_name.strip() or DEFAULT_VLM_MODEL

    try:
        if use_vlm:
            yield "", "", None, f"Checking local model '{clean_model}' (auto-downloading on first run)..."
            ensure_ollama_model(clean_model)
        else:
            yield "", "", None, "Loading local Docling engine (auto-downloading weights on first run)..."

        for idx, file_obj in enumerate(files, start=1):
            file_path = file_obj.name if hasattr(file_obj, "name") else str(file_obj)
            filename = Path(file_path).name
            yield "", "", None, f"Processing ({idx}/{len(files)}): {filename}..."

            if use_vlm:
                md_part = convert_with_ollama(file_path, clean_model)
            else:
                md_part = convert_with_docling(file_path)

            if len(files) > 1:
                sections.append(f"<!-- Source: {filename} -->\n\n{md_part}")
            else:
                sections.append(md_part)

    except Exception as exc:
        yield "", "", None, f"Error: {exc}"
        return

    full_markdown = "\n\n---\n\n".join(sections)
    elapsed = time.perf_counter() - start_time

    out_path = Path(tempfile.gettempdir()) / "converted_output.md"
    out_path.write_text(full_markdown, encoding="utf-8")

    # Rough token comparison (~1500 vision tokens per image vs ~1 token per 4 chars)
    est_img_tokens = len(files) * 1500
    est_md_tokens = max(1, len(full_markdown) // 4)
    status = (
        f"Done in {elapsed:.1f}s | Files: {len(files)} | "
        f"~{est_md_tokens} text tokens vs ~{est_img_tokens} vision tokens"
    )

    yield full_markdown, full_markdown, str(out_path), status


with gr.Blocks(title="Local Image to Markdown", analytics_enabled=False) as demo:
    gr.Markdown(
        "### Local Image-to-Markdown Converter\n"
        "100% local processing bound to `127.0.0.1`. Your images never leave your machine."
    )

    with gr.Row():
        with gr.Column(scale=1):
            file_input = gr.File(
                label="Images (PNG, JPG, WEBP)",
                file_count="multiple",
                file_types=["image"],
            )
            mode_radio = gr.Radio(
                choices=[
                    "Fast (CPU • Docling, ~1.5 GB RAM)",
                    "Smart (Local VLM • Ollama + auto RAM unload)",
                ],
                value="Fast (CPU • Docling, ~1.5 GB RAM)",
                label="Recognition Mode",
            )
            model_box = gr.Textbox(
                value=DEFAULT_VLM_MODEL,
                label="Ollama Model (for Smart Mode)",
                info="Automatically downloaded if missing and unloaded from RAM right after inference.",
            )
            run_btn = gr.Button("Convert to Markdown", variant="primary")
            status_text = gr.Textbox(label="Status", interactive=False)
            download_btn = gr.DownloadButton("Download .md File")

        with gr.Column(scale=2):
            with gr.Tabs():
                with gr.Tab("Raw Markdown"):
                    raw_output = gr.Code(
                        language="markdown",
                        label="Markdown",
                        lines=22,
                    )
                with gr.Tab("Rendered Preview"):
                    preview_output = gr.Markdown()

    run_btn.click(
        fn=process_images,
        inputs=[file_input, mode_radio, model_box],
        outputs=[raw_output, preview_output, download_btn, status_text],
    )


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)

