"""Generate dramatic multi-cast expressive audiobook MP3s + sync timings using Gemini 3.8 TTS.

Uses:
- gemini-3.1-flash-lite-preview to annotate paragraphs with character speakers,
  acting styles, and natural vocal cues (<short pause>, <gasp>, <sigh>, <chuckle>)
- gemini-3.8-flash-tts (with gemini-3.8-flash-lite-tts fallback) to render multi-voice WAVs
- imageio-ffmpeg to encode compact 64 kbps MP3 + per-segment timing JSON for Finger-Tip sync
"""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import os
import re
import subprocess
import sys
import time
import wave
import imageio_ffmpeg
import httpx2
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


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s).strip()


def clean_vocal_tags(text):
    """Keep only valid Gemini 3.8 inline tags and normalize quotes."""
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

    models = ["gemini-3.1-flash-lite-preview", "gemini-3.5-flash-lite", "gemini-3-flash-preview"]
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
                st = (t.get("style") or "warm expressive storytelling")[:60]
                if tx:
                    valid.append({"speaker": sp, "style": st, "text": tx})
            if valid:
                return valid
        except Exception as exc:
            print(f"    Director retry {attempt+1}: {str(exc)[:100]}", flush=True)
            time.sleep(2 * (attempt + 1))

    # Fallback direct narration
    return [
        {"speaker": "Narrator", "style": "warm expressive storyteller", "text": strip_html(p)}
        for p in batch_paras
        if strip_html(p)
    ]


class DailyQuotaError(RuntimeError):
    pass


def synthesize_turns(client, turns, out_wav, primary_model="gemini-3.8-flash-lite-tts"):
    """Render a multi-speaker WAV clip using Gemini 3.8 TTS with instant 429 model fallback."""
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
    daily_exhausted = set()
    for attempt in range(8):
        avail = [m for m in tts_models if m not in daily_exhausted] or tts_models
        m = avail[attempt % len(avail)]
        try:
            resp = httpx2.post(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json={"model": m, **payload_base},
                timeout=60.0,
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
        except Exception as exc:
            print(f"    TTS ({m}) err retry in 4s: {str(exc)[:120]}", flush=True)
            time.sleep(4)

    raise RuntimeError(f"Failed to synthesize {out_wav} after retries")


def wav_duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def concat_wavs_to_mp3(wav_paths, out_mp3, pause_sec=0.35):
    """Stitch 24kHz mono WAV chunks with subtle pauses and encode 64kbps MP3."""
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


def generate_chapter_audio(ch_num, lang="mine", batch_size=10, primary_model="gemini-3.8-flash-lite-tts"):
    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY not set.", file=sys.stderr)
        sys.exit(1)

    with open(f"chapters/ch{ch_num:02d}.json", encoding="utf-8") as f:
        ch = json.load(f)

    paras = ch["hi_paras"] if lang == "mine" else ch["en_paras"]
    os.makedirs("audio/tmp", exist_ok=True)

    client = genai.Client(http_options={"api_version": "v1beta", "timeout": 45_000})

    batches = [paras[i : i + batch_size] for i in range(0, len(paras), batch_size)]
    wav_paths = [f"audio/tmp/ch{ch_num:02d}_{lang}_{b_idx:02d}.wav" for b_idx in range(len(batches))]

    print(f"Generating dramatic multi-voice audio for Ch {ch_num} ({lang}) — {len(batches)} batches...", flush=True)
    for b_idx in range(len(batches)):
        wav_path = wav_paths[b_idx]
        if os.path.exists(wav_path):
            dur = wav_duration(wav_path)
            print(f"  Batch {b_idx+1}/{len(batches)} cached ({dur:.1f}s)", flush=True)
            continue
        t0 = time.time()
        turns = direct_scene_script(client, batches[b_idx], lang)
        try:
            used_model = synthesize_turns(client, turns, wav_path, primary_model=primary_model)
        except DailyQuotaError as exc:
            print(f"\nPaused at Batch {b_idx+1}/{len(batches)}: {exc}", flush=True)
            print(f"Cached {b_idx}/{len(batches)} batches safely in audio/tmp/. Re-run the same command after reset to finish.", flush=True)
            return
        dur = wav_duration(wav_path)
        elapsed = time.time() - t0
        print(f"  Batch {b_idx+1}/{len(batches)} -> {dur:.1f}s via {used_model} ({elapsed:.1f}s)", flush=True)
        # Keep under 3 RPM Free Tier limit smoothly without 429 retries
        if b_idx < len(batches) - 1 and elapsed < 21.0:
            time.sleep(21.0 - elapsed)

    timings = []
    cursor_sec = 0.0
    pause_sec = 0.35
    for b_idx, batch in enumerate(batches):
        para_start = b_idx * batch_size
        para_end = para_start + len(batch) - 1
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

    out_mp3 = f"audio/ch{ch_num:02d}_{lang}.mp3"
    out_timings = f"audio/ch{ch_num:02d}_{lang}_timings.json"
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chapter", type=int, default=1)
    parser.add_argument("--lang", choices=["mine", "en"], default="mine")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--model", default="gemini-3.8-flash-lite-tts")
    args = parser.parse_args()
    generate_chapter_audio(args.chapter, args.lang, args.batch_size, args.model)


if __name__ == "__main__":
    main()
