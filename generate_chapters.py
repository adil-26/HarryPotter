"""Batch-translate and illustrate remaining Harry Potter chapters using the Gemini API.

Uses the current google-genai SDK (>= 3.8.0) with:
- gemini-3.5-flash-lite for fast 70% Hindi / 20% Urdu / 10% English + Movie-Dub translation
- gemini-nano-banana-3 (or gemini-3.1-flash-lite-image) for monochrome comic-storybook sketches (requires billing/paid tier)

Setup:
    pip install -U google-genai pypdf pillow
    $env:GEMINI_API_KEY="YOUR_GEMINI_API_KEY"

Usage:
    python generate_chapters.py --chapters 3 4 5
    python generate_chapters.py --chapters 3-17 --sketches 0
"""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import html
import io
import json
import os
import re
import sys
import time
from PIL import Image
import pypdf
from google import genai
from google.genai import types

BOOK1_CHAPTERS = [
    (1, "One", "Woh Ladka Jo Zinda Bach Gaya", "The Boy Who Lived"),
    (2, "Two", "Gayab Hone Wala Sheesha", "The Vanishing Glass"),
    (3, "Three", "Anjaan Jagah Se Chitthiyan", "The Letters from No One"),
    (4, "Four", "Chabiyon Ka Rakhwala", "The Keeper of the Keys"),
    (5, "Five", "Choomantar Gali", "Diagon Alley"),
    (6, "Six", "Platform Nau Aur Teen-Chauthai Ka Safar", "The Journey from Platform Nine and Three-quarters"),
    (7, "Seven", "Bolti Topi", "The Sorting Hat"),
    (8, "Eight", "Jaadui Kaadhe Ke Master", "The Potions Master"),
    (9, "Nine", "Aadhi Raat Ki Ladai", "The Midnight Duel"),
    (10, "Ten", "Halloween", "Halloween"),
    (11, "Eleven", "Quidditch", "Quidditch"),
    (12, "Twelve", "Armaanon Ka Aaina", "The Mirror of Erised"),
    (13, "Thirteen", "Nicolas Flamel", "Nicolas Flamel"),
    (14, "Fourteen", "Norbert — Norwegian Ridgeback", "Norbert the Norwegian Ridgeback"),
    (15, "Fifteen", "Bhayanak Jungle", "The Forbidden Forest"),
    (16, "Sixteen", "Chor Darwaze Ke Paar", "Through the Trapdoor"),
    (17, "Seventeen", "Do Chehron Wala Aadmi", "The Man with Two Faces"),
]

SYSTEM_STYLE = """You are translating J.K. Rowling's Harry Potter into Roman-script Hindustani:
- Script: Roman (English letters only).
- Vocabulary mix: ~70% everyday conversational Hindi, ~20% light familiar Urdu (like raaz, khauf, intezaar, koshish, shukriya, maafi, yaqeen, waqt, achanak, afsos, mashhoor, qismat), and ~10% natural English words.
- Avoid heavy/literary Persianized Urdu (no tulu-e-aftab, bar-aks, gair-mohazzab, namoodar, mujassame, etc.).
- Use Indian Hindi movie-dub terms:
  Muggle -> Maglu, Voldemort -> Anisht Dev (or Voldemort), You-Know-Who -> Tum-Jaante-Ho-Kaun,
  Put-Outer -> Bujhao-Yantra, Gryffindor -> Garuddwar, Ravenclaw -> Cheelghaat,
  Slytherin -> Naagshakti, Hufflepuff -> Mehnatkash, Diagon Alley -> Choomantar Gali,
  Sorting Hat -> Bolti Topi, Dementors -> Dumpishaach, Death Eaters -> Pranbhakshi.
- Preserve every single paragraph 1-to-1 in the same order without summarizing or skipping."""


def get_book1_page_ranges(reader):
    """Read exact PDF page ranges (0-indexed) for Book 1 chapters from bookmarks."""
    ranges = {}
    for item in reader.outline:
        if isinstance(item, list):
            starts = []
            for sub in item:
                title = getattr(sub, "title", "")
                p_idx = reader.get_destination_page_number(sub)
                starts.append((title, p_idx))
            for i in range(17):
                if i < len(starts) - 1:
                    ranges[i + 1] = (starts[i][1], starts[i + 1][1])
            break
    return ranges


def extract_chapter_english(reader, start_p, end_p, ch_num):
    """Extract clean English paragraphs + chapter header artwork from PDF pages."""
    os.makedirs("assets", exist_ok=True)
    header_art = f"assets/ch{ch_num}_art.jpg"
    if not os.path.exists(header_art) and reader.pages[start_p].images:
        with open(header_art, "wb") as f:
            f.write(reader.pages[start_p].images[0].data)

    paras = []
    cur_lines = []
    for p in range(start_p, end_p):
        spans = []

        def visitor(text, cm, tm, fontDict, fontSize):
            if text.strip():
                fname = fontDict.get("/BaseFont", "") if isinstance(fontDict, dict) else ""
                is_ital = "Italic" in str(fname) or "Oblique" in str(fname)
                spans.append((round(tm[4], 1), round(tm[5], 1), text, is_ital))

        reader.pages[p].extract_text(visitor_text=visitor)

        dropcap = ""
        seen_body = False
        lines = []
        for idx_s, (x, y, txt, ital) in enumerate(spans):
            if p == start_p and not seen_body:
                st = txt.strip()
                if idx_s == 0 and len(st) == 1 and x == 0.0:
                    dropcap = st
                    continue
                if st.startswith("CHAPTER"):
                    continue
                if ital and st.isupper():
                    continue
                seen_body = True

            clean = re.sub(r" +", " ", txt.replace("\t", " "))
            clean = f"<em>{clean.strip()}</em>" if (ital and clean.strip()) else clean.strip()
            if p == start_p and dropcap and len(lines) == 0:
                if clean.startswith("<em>"):
                    clean = "<em>" + dropcap + clean[4:]
                else:
                    clean = dropcap + clean
                dropcap = ""

            if lines and abs(lines[-1][1] - y) <= 3.0:
                lines[-1][2] += " " + clean
            else:
                lines.append([x, y, clean])

        if not lines:
            continue
        min_x = min(l[0] for l in lines)
        prev_y = None
        for idx_l, (x, y, text_line) in enumerate(lines):
            is_indent = (x >= min_x + 14.0) and not (p == start_p and idx_l <= 1)
            is_gap = prev_y is not None and (y - prev_y) >= 34.0
            if (is_indent or is_gap) and cur_lines:
                paras.append(" ".join(cur_lines))
                cur_lines = [text_line]
            else:
                cur_lines.append(text_line)
            prev_y = y

    if cur_lines:
        paras.append(" ".join(cur_lines))

    cleaned = []
    for para in paras:
        para = para.replace("\ufffd ", "-").replace("\ufffd", "-")
        para = re.sub(r"\s+([.,!?;:])", r"\1", para)
        cleaned.append(para)
    return cleaned, header_art if os.path.exists(header_art) else ""


def _translate_chunk(client, chunk, model):
    """Translate a small chunk of paragraphs via structured JSON output with retries."""
    plain_chunk = [re.sub(r"</?em>", "", p) for p in chunk]
    prompt = (
        f"{SYSTEM_STYLE}\n\n"
        f"Translate each of the {len(plain_chunk)} English paragraphs below into Roman-script "
        f"70% Hindi / 20% Urdu / 10% English. Return ONLY a JSON array of exactly {len(plain_chunk)} strings "
        f"(use *asterisks* only for emphasized words, no HTML tags).\n\n"
        + json.dumps(plain_chunk, ensure_ascii=False)
    )
    models_to_try = [
        "gemini-3.1-flash-lite-preview",
        "gemini-3.5-flash-lite",
        "gemini-3-flash-preview",
    ]
    if model not in models_to_try:
        models_to_try.insert(0, model)
    res = None
    last_err = None
    for attempt in range(8):
        cur_model = models_to_try[attempt % len(models_to_try)]
        try:
            res = client.models.generate_content(
                model=cur_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema={"type": "ARRAY", "items": {"type": "STRING"}},
                    temperature=0.4,
                ),
            )
            break
        except Exception as exc:
            last_err = exc
            time.sleep(min(15, 1.5 * (attempt + 1)))
    if res is None:
        raise last_err

    arr = json.loads(res.text)
    if len(arr) != len(chunk):
        if len(chunk) > 1:
            mid = len(chunk) // 2
            return _translate_chunk(client, chunk[:mid], model) + _translate_chunk(client, chunk[mid:], model)
        arr = [arr[0]] if arr else [plain_chunk[0]]

    out = []
    for item in arr:
        esc = html.escape(item)
        esc = re.sub(r"\*(.+?)\*", r"<em>\1</em>", esc)
        out.append(esc)
    return out


def translate_paragraphs(client, en_paras, model="gemini-3.5-flash-lite", workers=3):
    """Translate paragraphs in parallel chunks preserving 1-to-1 order."""
    chunk_size = 20
    chunks = [en_paras[s : s + chunk_size] for s in range(0, len(en_paras), chunk_size)]
    results = [None] * len(chunks)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        fut_map = {ex.submit(_translate_chunk, client, ch, model): idx for idx, ch in enumerate(chunks)}
        for fut in as_completed(fut_map):
            idx = fut_map[fut]
            results[idx] = fut.result()

    hi_paras = []
    for part in results:
        hi_paras.extend(part)
    return hi_paras


def plan_and_draw_sketches(client, en_paras, ch_num, num_sketches=6):
    """Pick key scenes and render monochrome comic sketches if quota allows."""
    if num_sketches <= 0:
        return {}, {}

    indexed = [{"idx": i, "text": re.sub(r"</?em>", "", p)[:200]} for i, p in enumerate(en_paras)]
    plan_prompt = (
        f"Pick {num_sketches} visually distinct, dramatic scenes evenly spaced across this chapter. "
        f"Return a JSON array of objects with keys: para_idx (int), visual_prompt (detailed monochrome "
        f"pen-and-ink storybook scene description, no text/speech bubbles), hi_caption (short Hinglish caption), "
        f"en_caption (short English caption).\n\n" + json.dumps(indexed, ensure_ascii=False)
    )
    plan_res = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=plan_prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema={
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "para_idx": {"type": "INTEGER"},
                        "visual_prompt": {"type": "STRING"},
                        "hi_caption": {"type": "STRING"},
                        "en_caption": {"type": "STRING"},
                    },
                    "required": ["para_idx", "visual_prompt", "hi_caption", "en_caption"],
                },
            },
        ),
    )
    scenes = json.loads(plan_res.text)

    hi_sketches = {}
    en_sketches = {}
    for s_idx, sc in enumerate(scenes, 1):
        img_path = f"assets/ch{ch_num}_s{s_idx}.jpg"
        full_prompt = (
            "Monochrome black-and-white pen-and-ink and charcoal pencil storybook/comic-book "
            "vignette sketch on a pure white background (no text, no speech bubbles, no borders, "
            f"soft vignette edges fading into white paper): {sc['visual_prompt']}"
        )
        try:
            img_res = client.interactions.create(
                model="gemini-nano-banana-3",
                input=full_prompt,
                response_modalities=["image"],
                generation_config={"thinking_level": "medium"},
                response_format={
                    "type": "image",
                    "mime_type": "image/jpeg",
                    "aspect_ratio": "4:3",
                    "image_size": "1K",
                },
            )
            if img_res.output_image and img_res.output_image.data:
                raw_bytes = base64.b64decode(img_res.output_image.data)
                im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                if im.width > 800:
                    im = im.resize((800, int(im.height * 800 / im.width)), Image.Resampling.LANCZOS)
                im.save(img_path, "JPEG", quality=84, optimize=True)
                p_key = str(sc["para_idx"])
                hi_sketches[p_key] = {"img": img_path, "cap": sc["hi_caption"]}
                en_sketches[p_key] = {"img": img_path, "cap": sc["en_caption"]}
                print(f"  Saved sketch {img_path} at paragraph {p_key}", flush=True)
        except Exception as exc:
            print(f"  Skipping sketch {s_idx} (image API unavailable/quota): {str(exc)[:140]}", flush=True)
            break

    return hi_sketches, en_sketches


def parse_chapter_args(items):
    nums = []
    for item in items:
        if "-" in item:
            a, b = map(int, item.split("-", 1))
            nums.extend(range(a, b + 1))
        else:
            nums.append(int(item))
    return sorted(set(n for n in nums if 1 <= n <= 17))


def main():
    parser = argparse.ArgumentParser(description="Translate & illustrate Book 1 chapters with Gemini API.")
    parser.add_argument("--chapters", nargs="+", required=True, help="Chapter numbers or ranges, e.g. 3 4 or 3-17")
    parser.add_argument("--sketches", type=int, default=6, help="Sketches per chapter (0 to skip)")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="Text model ID")
    parser.add_argument("--force", action="store_true", help="Re-generate chapters that already exist")
    args = parser.parse_args()

    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY is not set in your environment.", file=sys.stderr)
        sys.exit(1)

    client = genai.Client(http_options={"api_version": "v1beta", "timeout": 60_000})
    reader = pypdf.PdfReader("harrypotter.pdf")
    ranges = get_book1_page_ranges(reader)
    meta_map = {c[0]: c for c in BOOK1_CHAPTERS}

    os.makedirs("chapters", exist_ok=True)
    for ch_num in parse_chapter_args(args.chapters):
        out_json = f"chapters/ch{ch_num:02d}.json"
        if os.path.exists(out_json) and not args.force:
            print(f"Skipping Chapter {ch_num} (already exists: {out_json})", flush=True)
            continue
        _, num_word, hi_title, en_title = meta_map[ch_num]
        start_p, end_p = ranges[ch_num]
        print(f"Processing Chapter {ch_num} ({en_title}) — PDF pages {start_p+1}..{end_p}...", flush=True)

        en_paras, header_art = extract_chapter_english(reader, start_p, end_p, ch_num)
        hi_paras = translate_paragraphs(client, en_paras, model=args.model)
        hi_sketches, en_sketches = plan_and_draw_sketches(client, en_paras, ch_num, args.sketches)

        ch_obj = {
            "num": ch_num,
            "num_word": num_word,
            "hi_title": hi_title,
            "en_title": en_title,
            "header_art": header_art,
            "hi_paras": hi_paras,
            "en_paras": en_paras,
            "hi_sketches": hi_sketches,
            "en_sketches": en_sketches,
        }
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(ch_obj, f, ensure_ascii=False, indent=2)
        print(f"  Wrote {out_json} ({len(hi_paras)} paras)", flush=True)
        import build_book_reader
        build_book_reader.main()


if __name__ == "__main__":
    main()
