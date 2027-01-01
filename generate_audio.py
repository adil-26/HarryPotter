"""Generate dramatic multi-cast expressive audiobook MP3s + sync timings using Gemini 3.8 TTS.

Supports multi-chapter & dual-language ('mine' and 'en') batch runs with resume caching:
- gemini-3.1-flash-lite-preview / gemini-3.5-flash-lite directs character voices & acting cues
- gemini-3.8-flash-tts / gemini-3.8-flash-lite-tts renders multi-voice WAVs
- imageio-ffmpeg encodes compact 64 kbps MP3 + timings JSON + audio/manifest.json

Usage:
    python generate_audio.py --chapters 4-17 --langs mine en --batch-size 20
"""

import argparse
import base64
import glob
import json
import os
import re
import subprocess
import sys
import time
import wave
import httpx2
import imageio_ffmpeg
from google import genai
from google.genai import types

SPEAKERS_CONFIG = [
    {"speaker": "Narrator", "voice": "Charon"},
    {"speaker": "Dursley", "voice": "Algenib"},
    {"speaker": "McGonagall", "voice": "Kore"},
    {"speaker": "Dumbledore", "voice": "Gacrux"},
    {"speaker": "Character", "voice": "Puck"},
]

ALLOWED_TAGS = {
    "<short pause>",
    "<long pause>",
    "<sigh>",
    "<breath>",
    "<laugh>",
    "<chuckle>",
    "<gasp>",
    "<groan>",
}

ALLOWED_SPEAKERS = {s["speaker"] for s in SPEAKERS_CONFIG}


class DailyQuotaError(RuntimeError):
    pass


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s).strip()


def clean_vocal_tags(text):
    def repl(m):
        tag = m.group(0).lower()
        return tag if tag in ALLOWED_TAGS else ""

    text = re.sub(r"<[^>]+>", repl, text)
    return re.sub(r"\s+", " ", text).strip()


def direct_scene_script(client, batch_paras, lang):
    """Ask Gemini to assign character voices and acting styles without changing story words."""
    numbered = [{"i": idx, "text": strip_html(p)} for idx, p in enumerate(batch_paras)]
    prompt = (
        f"You are an audiobook voice director for Harry Potter ({'Roman Hinglish' if lang == 'mine' else 'English'}).\n"
        f"Split the {len(numbered)} paragraphs below into spoken voice turns in EXACT order.\n"
        "Rules:\n"
        "- Do NOT translate, summarize, or drop words. Keep the exact wording of the text.\n"
        "- You may insert ONLY these inline vocal cues where dramatic: "
        "<short pause>, <long pause>, <sigh>, <gasp>, <chuckle>, <laugh>, <breath>.\n"
        "- Allowed speakers ONLY: Narrator, Dursley, McGonagall, Dumbledore, Character.\n"
        "  (Use Dursley for Vernon/Petunia/Dudley, Character for Hagrid/newsreader/old man/others.)\n"
        "- Each turn must have: speaker, style (short acting direction with a relaxed, unhurried audiobook pace like "
        "'unhurried warm mysterious storyteller', 'angry and gruff', 'whispered urgently', 'calm gentle and wise', "
        "'emotional and choked up'), and text.\n"
        "- Return a JSON array of objects.\n\n"
        + json.dumps(numbered, ensure_ascii=False)
    )

    models = ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3-flash-preview"]
    for attempt in range(6):
        m = models[attempt % len(models)]
        try:
            res = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema={
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "speaker": {"type": "STRING"},
                                "style": {"type": "STRING"},
                                "text": {"type": "STRING"},
                            },
                            "required": ["speaker", "style", "text"],
                        },
                    },
                    temperature=0.3,
                ),
            )
            turns = json.loads(res.text)
            valid = []
            for t in turns:
                sp = t["speaker"] if t["speaker"] in ALLOWED_SPEAKERS else "Narrator"
                tx = clean_vocal_tags(t["text"])
                st = (t.get("style") or "unhurried warm expressive storytelling")[:60]
                if tx:
                    valid.append({"speaker": sp, "style": st, "text": tx})
            if valid:
                return valid
        except Exception as exc:
            print(f"    Director retry {attempt+1}: {str(exc)[:100]}", flush=True)
            time.sleep(2 * (attempt + 1))

    return [
        {"speaker": "Narrator", "style": "unhurried warm expressive storyteller", "text": strip_html(p)}
        for p in batch_paras
        if strip_html(p)
    ]


def synthesize_turns(client, turns, out_wav, primary_model="gemini-3.8-flash-lite-tts", daily_exhausted=None):
    """Render a multi-speaker WAV clip using Gemini 3.8 TTS with instant 429 model fallback."""
    if daily_exhausted is None:
        daily_exhausted = set()
    key = os.environ["GEMINI_API_KEY"]
    content_items = [
        {
            "type": "text",
            "text": t["text"],
            "annotations": [
                {
                    "type": "speech_metadata",
                    "speaker": t["speaker"],
                    "style": t["style"],
                }
            ],
        }
        for t in turns
    ]
    payload_base = {
        "input": [{"type": "user_input", "content": content_items}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": {"speakers": SPEAKERS_CONFIG}},
    }

    alt_model = "gemini-3.8-flash-tts" if primary_model == "gemini-3.8-flash-lite-tts" else "gemini-3.8-flash-lite-tts"
    tts_models = [primary_model, alt_model]

    for attempt in range(8):
        avail = [m for m in tts_models if m not in daily_exhausted]
        if not avail:
            raise DailyQuotaError("Both TTS models reached daily Free Tier quota.")
        m = avail[attempt % len(avail)]
        try:
            resp = httpx2.post(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json={"model": m, **payload_base},
                timeout=90.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                for step in reversed(data.get("steps", [])):
                    if step.get("type") == "model_output":
                        for item in step.get("content", []):
                            if item.get("type") == "audio" and item.get("data"):
                                with open(out_wav, "wb") as f:
                                    f.write(base64.b64decode(item["data"]))
                                return m
            msg = resp.text[:180]
            if resp.status_code == 429 and "per day" in msg:
                print(f"    {m} daily quota hit ({msg[:110]})", flush=True)
                daily_exhausted.add(m)
                if len(daily_exhausted) >= len(tts_models):
                    raise DailyQuotaError("Both TTS models reached daily Free Tier quota.")
                continue
            wait_s = 15 if resp.status_code == 429 else 4 * (attempt + 1)
            print(f"    TTS ({m}) HTTP {resp.status_code} retry in {wait_s}s: {msg}", flush=True)
            time.sleep(wait_s)
        except DailyQuotaError:
            raise
        except Exception as exc:
            print(f"    TTS ({m}) err retry in 4s: {str(exc)[:120]}", flush=True)
            time.sleep(4)

    raise RuntimeError(f"Failed to synthesize {out_wav} after retries")


def wav_duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def concat_wavs_to_mp3(wav_paths, out_mp3, pause_sec=0.35):
    tmp_wav = out_mp3 + ".tmp.wav"
    with wave.open(wav_paths[0], "rb") as w0:
        params = w0.getparams()
        framerate = w0.getframerate()
        sampwidth = w0.getsampwidth()
        nchannels = w0.getnchannels()

    silence = b"\x00" * int(framerate * pause_sec) * sampwidth * nchannels
    with wave.open(tmp_wav, "wb") as out_w:
        out_w.setparams(params)
        for idx, wp in enumerate(wav_paths):
            with wave.open(wp, "rb") as wi:
                out_w.writeframes(wi.readframes(wi.getnframes()))
            if idx < len(wav_paths) - 1:
                out_w.writeframes(silence)

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            tmp_wav,
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "64k",
            "-ac",
            "1",
            out_mp3,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.remove(tmp_wav)


def update_audio_manifest():
    """Rebuild audio/manifest.json listing all ready Studio AI chapters (Hinglish multi-voice only)."""
    manifest = {"mine": [], "en": []}
    for lang in ("mine",):
        for mp3_path in sorted(glob.glob(f"audio/ch*_{lang}.mp3")):
            base = os.path.basename(mp3_path)
            m = re.match(r"ch(\d+)_", base)
            if m:
                ch_num = int(m.group(1))
                timings_path = f"audio/ch{ch_num:02d}_{lang}_timings.json"
                if os.path.exists(timings_path):
                    manifest[lang].append(ch_num)
    with open("audio/manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print("Updated audio/manifest.json:", manifest, flush=True)


def build_smart_batches(ch_num, lang, paras, batch_size=20, target_words=1200):
    """
    Pack paragraphs into batches targeting `target_words` (~8 min <= 10.9 min Gemini TTS cap),
    while preserving any already-cached b{batch_size} prefix batches (e.g. Ch 6 b20_00..06).
    """
    ranges = []
    wav_paths = []
    turns_paths = []
    idx = 0
    b_idx = 0

    # Reuse contiguous prefix of already-cached fixed-size WAVs so zero work is wasted
    while idx < len(paras):
        legacy_wav = f"audio/tmp/ch{ch_num:02d}_{lang}_b{batch_size}_{b_idx:02d}.wav"
        if os.path.exists(legacy_wav):
            end = min(len(paras), idx + batch_size)
            ranges.append((idx, end))
            wav_paths.append(legacy_wav)
            turns_paths.append(f"audio/tmp/ch{ch_num:02d}_{lang}_b{batch_size}_{b_idx:02d}_turns.json")
            idx = end
            b_idx += 1
        else:
            break

    # Pack remaining paragraphs cleanly up to target_words (~1200 words)
    smart_idx = 0
    while idx < len(paras):
        start = idx
        wc = 0
        while idx < len(paras):
            p_wc = len(strip_html(paras[idx]).split())
            if idx > start and wc + p_wc > target_words:
                break
            wc += p_wc
            idx += 1
        ranges.append((start, idx))
        tag = f"w{target_words}_{start:03d}_{idx-1:03d}"
        wav_paths.append(f"audio/tmp/ch{ch_num:02d}_{lang}_{tag}.wav")
        turns_paths.append(f"audio/tmp/ch{ch_num:02d}_{lang}_{tag}_turns.json")
        smart_idx += 1

    return ranges, wav_paths, turns_paths


def generate_chapter_audio(client, ch_num, lang="mine", batch_size=20, target_words=1200, primary_model="gemini-3.8-flash-lite-tts", force=False, daily_exhausted=None):
    out_mp3 = f"audio/ch{ch_num:02d}_{lang}.mp3"
    out_timings = f"audio/ch{ch_num:02d}_{lang}_timings.json"
    if os.path.exists(out_mp3) and os.path.exists(out_timings) and not force:
        try:
            with open(out_timings, encoding="utf-8") as tf:
                tdata = json.load(tf)
            is_partial = bool(tdata.get("partial", False))
        except Exception:
            is_partial = False
        if not is_partial:
            print(f"Skipping Ch {ch_num} ({lang}) — already exists.", flush=True)
            return True
        print(f"Resuming partial Ch {ch_num} ({lang})...", flush=True)

    with open(f"chapters/ch{ch_num:02d}.json", encoding="utf-8") as f:
        ch = json.load(f)

    paras = ch["hi_paras"] if lang == "mine" else ch["en_paras"]
    os.makedirs("audio/tmp", exist_ok=True)

    ranges, wav_paths, turns_paths = build_smart_batches(
        ch_num, lang, paras, batch_size=batch_size, target_words=target_words
    )
    batches = [paras[a:b] for a, b in ranges]

    print(f"\n=== Ch {ch_num} ({lang}) — {len(paras)} paras in {len(batches)} smart batches (~{target_words}w max) ===", flush=True)
    for b_idx in range(len(batches)):
        wav_path = wav_paths[b_idx]
        if os.path.exists(wav_path):
            dur = wav_duration(wav_path)
            print(f"  Batch {b_idx+1}/{len(batches)} cached ({dur:.1f}s)", flush=True)
            continue
        t0 = time.time()
        turns = direct_scene_script(client, batches[b_idx], lang)
        try:
            with open(turns_paths[b_idx], "w", encoding="utf-8") as tf:
                json.dump(turns, tf, ensure_ascii=False)
        except Exception:
            pass
        used_model = synthesize_turns(
            client,
            turns,
            wav_path,
            primary_model=primary_model,
            daily_exhausted=daily_exhausted,
        )
        dur = wav_duration(wav_path)
        elapsed = time.time() - t0
        print(f"  Batch {b_idx+1}/{len(batches)} -> {dur:.1f}s via {used_model} ({elapsed:.1f}s)", flush=True)
        if b_idx < len(batches) - 1 and elapsed < 21.0:
            time.sleep(21.0 - elapsed)

    timings = []
    cursor_sec = 0.0
    pause_sec = 0.35
    for b_idx, batch in enumerate(batches):
        para_start, para_end_excl = ranges[b_idx]
        para_end = para_end_excl - 1
        dur = wav_duration(wav_paths[b_idx])
        timings.append(
            {
                "paraStart": para_start,
                "paraEnd": para_end,
                "start": round(cursor_sec, 3),
                "end": round(cursor_sec + dur, 3),
                "wordCounts": [len(strip_html(p).split()) for p in batch],
            }
        )
        cursor_sec += dur + pause_sec

    concat_wavs_to_mp3(wav_paths, out_mp3, pause_sec=pause_sec)
    with open(out_timings, "w", encoding="utf-8") as f:
        json.dump(
            {
                "chapter": ch_num,
                "lang": lang,
                "duration": round(cursor_sec, 2),
                "segments": timings,
            },
            f,
            ensure_ascii=False,
        )

    print(f"Saved {out_mp3} ({os.path.getsize(out_mp3)} bytes, {cursor_sec/60:.1f} min) + {out_timings}", flush=True)
    update_audio_manifest()
    return True


def parse_chapters(items):
    nums = []
    for item in items:
        if "-" in item:
            a, b = map(int, item.split("-", 1))
            nums.extend(range(a, b + 1))
        else:
            nums.append(int(item))
    return sorted(set(c for c in nums if 1 <= c <= 17))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chapter", type=int, default=None)
    parser.add_argument("--chapters", nargs="+", default=None, help="e.g. 4-17 or 1 2 3")
    parser.add_argument("--lang", choices=["mine", "en"], default=None)
    parser.add_argument("--langs", nargs="+", default=None, help="e.g. mine en")
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--target-words", type=int, default=1200)
    parser.add_argument("--model", default="gemini-3.8-flash-lite-tts")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY not set.", file=sys.stderr)
        sys.exit(1)

    ch_list = []
    if args.chapter is not None:
        ch_list.append(args.chapter)
    if args.chapters:
        ch_list.extend(parse_chapters(args.chapters))
    if not ch_list:
        ch_list = [1]
    ch_list = sorted(set(ch_list))

    langs = args.langs if args.langs else ([args.lang] if args.lang else ["mine"])

    client = genai.Client(http_options={"api_version": "v1beta", "timeout": 60_000})
    daily_exhausted = set()

    # Interleave: run all requested chapters in 'mine' first, then 'en' (or in specified order)
    for lang in langs:
        for ch_num in ch_list:
            try:
                generate_chapter_audio(
                    client,
                    ch_num,
                    lang=lang,
                    batch_size=args.batch_size,
                    target_words=args.target_words,
                    primary_model=args.model,
                    force=args.force,
                    daily_exhausted=daily_exhausted,
                )
            except DailyQuotaError as exc:
                print(f"\nStopped cleanly at Ch {ch_num} ({lang}): {exc}", flush=True)
                update_audio_manifest()
                return

    update_audio_manifest()


if __name__ == "__main__":
    main()
