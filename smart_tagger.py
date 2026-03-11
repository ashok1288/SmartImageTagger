#!/usr/bin/env python3
"""
SmartImageTagger — AI-powered image analysis for Excel spreadsheets.

Reads an Excel file, matches each row to its image, analyzes the image using
Claude's vision API, and fills in the specified columns automatically.

Usage:
    python smart_tagger.py --excel data/signs.xlsx --images data/photos/
    python smart_tagger.py --excel data/signs.xlsx --images data/photos/ --output out.xlsx
    python smart_tagger.py --excel data/signs.xlsx --images data/photos/ --overwrite
    python smart_tagger.py --excel data/signs.xlsx --images data/photos/ --workers 5

Requirements:
    pip install anthropic openpyxl Pillow
    export ANTHROPIC_API_KEY="your-key"
"""

import argparse
import base64
import json
import logging
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Optional

import anthropic
import openpyxl

# ─── Constants ────────────────────────────────────────────────────────────────

DEFAULT_MODEL = "claude-opus-4-6"
DEFAULT_WORKERS = 3
MAX_RETRIES = 3
RETRY_BASE_DELAY = 10          # seconds; doubles on each retry
MAX_IMAGE_DIM = 1568           # pixels — resize if larger (saves tokens)
SAVE_EVERY_N_ROWS = 10        # checkpoint-save frequency

SUPPORTED_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# Column name → human hint for Claude
COLUMN_HINTS: dict[str, str] = {
    "BACK COLOR":          "Background/base color of the sign (e.g. White, Green, Red, Blue, Yellow, Brown, Black, Orange)",
    "BACKGROUND COLOR":    "Background/base color of the sign",
    "LEGEND COLOR":        "Color of the text/symbols on the sign (e.g. Black, White, Red, Green)",
    "TEXT COLOR":          "Color of the text on the sign",
    "SIGN COLOR":          "Primary color of the sign",
    "MUTCD CODE":          "MUTCD traffic sign code (e.g. R1-1, W2-1, S1-1). Leave empty if not a standard traffic sign",
    "MUTCD":               "MUTCD traffic sign code",
    "OBSTRUCTED":          "Whether the sign is obstructed/blocked (Yes/No)",
    "SIGN CONDITION":      "Overall condition of the sign face (Good / Fair / Poor)",
    "SIGN COND":           "Condition of the sign (Good / Fair / Poor)",
    "SIGN TEXT":           "Exact text written on the sign, verbatim",
    "SIGN DESCRIPTION":    "Brief description of the sign",
    "SUPPORT CONDITION":   "Condition of the sign support/pole (Good / Fair / Poor)",
    "SUPPORT MATERIAL":    "Material of the sign support (e.g. Metal, Wood, Concrete, Fiberglass, Aluminum)",
    "SUPPORT TYPE":        "Type of sign support (e.g. Street Light, Round Post, Square Post, T-Post, U-Channel, Cable, Wall Mount, Overhead)",
    "COLOR":               "Primary color",
    "DOMINANT COLOR":      "Most visually dominant color in the image",
    "MATERIAL TYPE":       "Material type visible (Wood / Metal / Plastic / Other)",
    "IS POLE":             "Whether a visible pole/post is present in the image (Yes/No)",
    "OBJECT TYPE":         "Type of object shown (e.g. Sign, Pole, Bollard, Barrier, Signal)",
    "DESCRIPTION":         "Brief factual description of what is shown in the image",
    "QUALITY NOTES":       "Any damage, graffiti, rust, fading, or notable quality issues visible",
}


# ─── Logging ──────────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False, log_file: Optional[str] = None) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file))
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=handlers,
        force=True,
    )


# ─── Image Utilities ──────────────────────────────────────────────────────────

def build_image_map(image_folder: Path) -> dict[str, Path]:
    """Scan folder recursively and build {lowercased_name_or_stem → path} map."""
    image_map: dict[str, Path] = {}
    for f in image_folder.rglob("*"):
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXT:
            image_map[f.name.lower()] = f
            image_map[f.stem.lower()] = f
    return image_map


def find_image(image_ref: str, image_map: dict[str, Path]) -> Optional[Path]:
    """Locate an image using exact → stem → suffix → substring matching."""
    if not image_ref:
        return None
    name = str(image_ref).strip()
    stem = Path(name).stem.lower()
    name_lower = name.lower()

    # 1. Exact filename match
    if name_lower in image_map:
        return image_map[name_lower]
    # 2. Stem match (strip extension from reference)
    if stem in image_map:
        return image_map[stem]
    # 3. Map key ends with the reference value (reference is a suffix)
    for key, path in image_map.items():
        if key.endswith(name_lower) or key.endswith(stem):
            return path
    # 4. Reference is contained in a map key (reference is a prefix or substring)
    for key, path in image_map.items():
        if name_lower in key or stem in key:
            return path
    return None


def image_to_base64(image_path: Path) -> tuple[str, str]:
    """Return (base64_data, media_type), resizing the image if it's too large."""
    ext = image_path.suffix.lower()
    media_type_map = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp",
    }
    media_type = media_type_map.get(ext, "image/jpeg")

    try:
        from PIL import Image  # type: ignore

        with Image.open(image_path) as img:
            if img.mode in ("RGBA", "P", "LA"):
                img = img.convert("RGB")
            if max(img.size) > MAX_IMAGE_DIM:
                ratio = MAX_IMAGE_DIM / max(img.size)
                img = img.resize(
                    (int(img.width * ratio), int(img.height * ratio)),
                    Image.LANCZOS,
                )
            buf = BytesIO()
            save_fmt = "JPEG" if ext in (".jpg", ".jpeg") else "PNG"
            img.save(buf, format=save_fmt, quality=85)
            data = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
            return data, media_type

    except ImportError:
        with open(image_path, "rb") as fh:
            data = base64.standard_b64encode(fh.read()).decode("utf-8")
        return data, media_type


# ─── Prompt Building ──────────────────────────────────────────────────────────

def get_column_hint(col_name: str) -> str:
    """Return a human-readable hint for a column name."""
    normalized = col_name.upper().replace("_", " ").strip()
    for key, hint in COLUMN_HINTS.items():
        if key == normalized or key in normalized or normalized in key:
            return hint
    return f'Appropriate value for "{col_name}" based on visual analysis of the image'


def build_analysis_prompt(columns_to_fill: list[str], context: dict[str, str]) -> str:
    """Construct the vision prompt asking Claude to fill specific columns."""
    col_lines = "\n".join(
        f'  "{col}": {get_column_hint(col)}' for col in columns_to_fill
    )
    context_block = ""
    if context:
        ctx_lines = "\n".join(f"  {k}: {v}" for k, v in context.items() if v)
        if ctx_lines:
            context_block = f"\n\nAlready known (for context only — do NOT repeat as output):\n{ctx_lines}"

    return f"""Carefully analyze this image and fill in the requested fields.

Return a single valid JSON object with EXACTLY these keys:
{col_lines}

Strict rules:
- Respond ONLY with the JSON object — no markdown, no explanation.
- For Yes/No fields use exactly "Yes" or "No".
- For condition fields use exactly "Good", "Fair", or "Poor".
- For color fields use common English color names (e.g. White, Red, Green, Blue, Yellow, Black, Brown, Orange, Gray).
- For text fields transcribe exactly what you can read.
- Use "" (empty string) for anything unclear or not visible.{context_block}"""


# ─── Claude API ───────────────────────────────────────────────────────────────

def call_claude(
    client: anthropic.Anthropic,
    image_path: Path,
    columns_to_fill: list[str],
    context: dict[str, str],
    model: str,
) -> dict:
    """Send image + prompt to Claude; return parsed JSON dict."""
    img_data, media_type = image_to_base64(image_path)
    prompt = build_analysis_prompt(columns_to_fill, context)

    response = client.messages.create(
        model=model,
        max_tokens=1024,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": img_data},
                },
                {"type": "text", "text": prompt},
            ],
        }],
    )

    raw = response.content[0].text.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0].strip()

    return json.loads(raw)


def analyze_with_retry(
    client: anthropic.Anthropic,
    image_path: Path,
    columns_to_fill: list[str],
    context: dict[str, str],
    model: str,
) -> Optional[dict]:
    """Retry on rate-limit / server errors; return None on permanent failure."""
    last_exc: Optional[Exception] = None

    for attempt in range(MAX_RETRIES):
        try:
            return call_claude(client, image_path, columns_to_fill, context, model)

        except anthropic.RateLimitError as exc:
            last_exc = exc
            wait = RETRY_BASE_DELAY * (2 ** attempt)
            logger.warning(f"  Rate limited — waiting {wait}s (attempt {attempt + 1}/{MAX_RETRIES})")
            time.sleep(wait)

        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                last_exc = exc
                wait = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(f"  Server error {exc.status_code} — waiting {wait}s")
                time.sleep(wait)
            else:
                logger.error(f"  API error {exc.status_code}: {exc.message}")
                return None

        except json.JSONDecodeError as exc:
            last_exc = exc
            logger.warning(f"  JSON parse error on attempt {attempt + 1}: {exc}")
            if attempt == MAX_RETRIES - 1:
                return None

    logger.error(f"  Failed after {MAX_RETRIES} attempts: {last_exc}")
    return None


# ─── Excel Helpers ────────────────────────────────────────────────────────────

def detect_image_column(headers: list) -> Optional[str]:
    """Heuristically find the column that contains image filenames."""
    keywords = ["image", "img", "photo", "picture", "file", "filename", "pic"]
    for h in headers:
        if h and any(kw in str(h).lower() for kw in keywords):
            return h
    return None


# ─── Main Processor ───────────────────────────────────────────────────────────

def process_excel(
    excel_path: str,
    image_folder: str,
    output_path: Optional[str] = None,
    sheet_name: Optional[str] = None,
    image_col: Optional[str] = None,
    fill_cols: Optional[list[str]] = None,
    model: str = DEFAULT_MODEL,
    workers: int = DEFAULT_WORKERS,
    overwrite: bool = False,
) -> Path:
    """
    Core processing pipeline.

    Parameters
    ----------
    excel_path   : Source Excel file.
    image_folder : Folder (searched recursively) containing images.
    output_path  : Destination file; defaults to <input>_tagged.xlsx.
    sheet_name   : Sheet to process; defaults to the active sheet.
    image_col    : Column containing image filenames; auto-detected if None.
    fill_cols    : Columns to populate; defaults to all non-image columns.
    model        : Claude model ID.
    workers      : Concurrent API worker threads.
    overwrite    : If False, skip cells that already have a value.

    Returns
    -------
    Path to the saved output file.
    """
    excel_path_p = Path(excel_path)
    image_folder_p = Path(image_folder)

    if not excel_path_p.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path_p}")
    if not image_folder_p.exists():
        raise FileNotFoundError(f"Image folder not found: {image_folder_p}")

    # Output path
    if output_path is None:
        out = excel_path_p.parent / f"{excel_path_p.stem}_tagged{excel_path_p.suffix}"
    else:
        out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(excel_path_p, out)
    logger.info(f"Output file: {out}")

    # Scan images
    logger.info(f"Scanning images in: {image_folder_p}")
    image_map = build_image_map(image_folder_p)
    logger.info(f"Found {len(image_map) // 2} unique image files")  # map has name+stem entries

    # Load workbook
    wb = openpyxl.load_workbook(out)
    ws = wb[sheet_name] if sheet_name else wb.active
    logger.info(f"Sheet: '{ws.title}'  ({ws.max_row - 1} data rows, {ws.max_column} columns)")

    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    logger.debug(f"Headers: {headers}")

    # Resolve image column
    resolved_image_col = image_col or detect_image_column(headers)
    if resolved_image_col is None:
        raise ValueError(
            "Cannot auto-detect the image column. "
            "Use --image-col to specify it explicitly."
        )
    if resolved_image_col not in headers:
        raise ValueError(
            f"Image column '{resolved_image_col}' not in sheet. "
            f"Available: {[h for h in headers if h]}"
        )
    img_col_idx = headers.index(resolved_image_col) + 1  # 1-based
    logger.info(f"Image column: '{resolved_image_col}' (col {img_col_idx})")

    # Resolve fill columns
    candidate_fill = fill_cols if fill_cols else [h for h in headers if h and h != resolved_image_col]
    # Validate requested fill cols exist
    missing = [c for c in candidate_fill if c not in headers]
    if missing:
        logger.warning(f"Columns not found in sheet (will skip): {missing}")
        candidate_fill = [c for c in candidate_fill if c in headers]
    logger.info(f"Target columns: {candidate_fill}")

    # Build per-row work items
    work_items: list[dict] = []
    for row in range(2, ws.max_row + 1):
        image_ref = ws.cell(row, img_col_idx).value
        if not image_ref:
            continue

        row_fill: list[str] = []
        row_context: dict[str, str] = {}

        for col_name in candidate_fill:
            cidx = headers.index(col_name) + 1
            val = ws.cell(row, cidx).value
            if val is not None and str(val).strip() and not overwrite:
                row_context[col_name] = str(val).strip()  # existing value → context
            else:
                row_fill.append(col_name)

        if not row_fill:
            logger.debug(f"Row {row}: all target cells filled — skipping")
            continue

        work_items.append({
            "row": row,
            "image_ref": str(image_ref).strip(),
            "fill_cols": row_fill,
            "context": row_context,
        })

    logger.info(f"Rows to process: {len(work_items)}")
    if not work_items:
        logger.info("Nothing to do — all target cells already have values.")
        return out

    # Set up API client
    api_client = anthropic.Anthropic()
    wb_lock = Lock()
    stats = {"success": 0, "missing": 0, "error": 0}

    def process_row(item: dict) -> tuple[int, Optional[dict], str]:
        row = item["row"]
        image_ref = item["image_ref"]
        fill_cols = item["fill_cols"]
        context = item["context"]

        img_path = find_image(image_ref, image_map)
        if img_path is None:
            logger.warning(f"Row {row:>4}: ⚠️  Image not found for '{image_ref}'")
            return (row, None, "missing")

        logger.info(f"Row {row:>4}: 🔍 {img_path.name} → {fill_cols}")
        values = analyze_with_retry(api_client, img_path, fill_cols, context, model)
        if values is None:
            logger.error(f"Row {row:>4}: ❌ Analysis failed for '{img_path.name}'")
            return (row, None, "error")

        logger.info(f"Row {row:>4}: ✅ {values}")
        return (row, values, "success")

    # Concurrent processing
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_item = {executor.submit(process_row, item): item for item in work_items}

        for future in as_completed(future_to_item):
            item = future_to_item[future]
            try:
                row, values, status = future.result()
            except Exception as exc:
                logger.error(f"Row {item['row']}: Unhandled exception: {exc}", exc_info=True)
                stats["error"] += 1
                continue

            stats[status] += 1

            if status == "success" and values:
                with wb_lock:
                    for col_name in item["fill_cols"]:
                        val = values.get(col_name)
                        if val is not None:
                            cidx = headers.index(col_name) + 1
                            ws.cell(row, cidx).value = val

                    # Periodic checkpoint save
                    done = stats["success"] + stats["error"] + stats["missing"]
                    if done % SAVE_EVERY_N_ROWS == 0:
                        wb.save(out)
                        logger.debug(f"  Checkpoint saved ({done}/{len(work_items)} rows)")

    # Final save
    wb.save(out)

    total = len(work_items)
    logger.info("")
    logger.info("=" * 55)
    logger.info("Processing complete")
    logger.info(f"  Total rows processed : {total}")
    logger.info(f"  ✅ Success           : {stats['success']}")
    logger.info(f"  ⚠️  Image not found   : {stats['missing']}")
    logger.info(f"  ❌ Errors            : {stats['error']}")
    logger.info(f"  📄 Output file       : {out}")
    logger.info("=" * 55)

    return out


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="smart_tagger",
        description="SmartImageTagger — AI-powered image analysis for Excel spreadsheets",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic — auto-detects image column, fills all empty cells
  python smart_tagger.py --excel signs.xlsx --images ./photos/

  # Save to a different file
  python smart_tagger.py --excel signs.xlsx --images ./photos/ --output tagged_signs.xlsx

  # Specify sheet and image column explicitly
  python smart_tagger.py --excel signs.xlsx --images ./photos/ --sheet Sheet1 --image-col IMAGE

  # Fill only specific columns
  python smart_tagger.py --excel signs.xlsx --images ./photos/ --fill-cols "BACK_COLOR,SIGN_TEXT,OBSTRUCTED"

  # Overwrite cells that already have values
  python smart_tagger.py --excel signs.xlsx --images ./photos/ --overwrite

  # Use more workers for faster batch processing
  python smart_tagger.py --excel signs.xlsx --images ./photos/ --workers 5

  # Use a cheaper/faster model
  python smart_tagger.py --excel signs.xlsx --images ./photos/ --model claude-haiku-4-5

Environment:
  ANTHROPIC_API_KEY  Required. Set your Anthropic API key.
""",
    )

    parser.add_argument("--excel", required=True, metavar="FILE",
                        help="Path to the Excel file (.xlsx)")
    parser.add_argument("--images", required=True, metavar="FOLDER",
                        help="Folder containing the images (searched recursively)")
    parser.add_argument("--output", metavar="FILE",
                        help="Output Excel file (default: <input>_tagged.xlsx)")
    parser.add_argument("--sheet", metavar="NAME",
                        help="Sheet name to process (default: active sheet)")
    parser.add_argument("--image-col", metavar="COL",
                        help="Column name with image filenames (auto-detected if omitted)")
    parser.add_argument("--fill-cols", metavar="COL1,COL2,...",
                        help="Comma-separated columns to fill (default: all non-image columns)")
    parser.add_argument("--model", default=DEFAULT_MODEL, metavar="ID",
                        help=f"Claude model ID (default: {DEFAULT_MODEL})")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, metavar="N",
                        help=f"Concurrent API workers (default: {DEFAULT_WORKERS})")
    parser.add_argument("--overwrite", action="store_true",
                        help="Overwrite cells that already contain a value")
    parser.add_argument("--verbose", action="store_true",
                        help="Enable debug-level logging")
    parser.add_argument("--log-file", metavar="FILE",
                        help="Also write logs to this file")

    args = parser.parse_args()
    setup_logging(verbose=args.verbose, log_file=args.log_file)

    if not os.environ.get("ANTHROPIC_API_KEY"):
        logger.error("ANTHROPIC_API_KEY environment variable is not set.")
        sys.exit(1)

    fill_cols: Optional[list[str]] = None
    if args.fill_cols:
        fill_cols = [c.strip() for c in args.fill_cols.split(",") if c.strip()]

    try:
        process_excel(
            excel_path=args.excel,
            image_folder=args.images,
            output_path=args.output,
            sheet_name=args.sheet,
            image_col=args.image_col,
            fill_cols=fill_cols,
            model=args.model,
            workers=args.workers,
            overwrite=args.overwrite,
        )
    except FileNotFoundError as e:
        logger.error(str(e))
        sys.exit(1)
    except ValueError as e:
        logger.error(str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user.")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=args.verbose)
        sys.exit(1)


if __name__ == "__main__":
    main()
