"""Generate all 17 English chapters of Book 1 using free, unlimited Microsoft edge-tts.

Uses:
- en-GB-RyanNeural at a relaxed British storytelling pace (rate='-6%')
- 5-paragraph chunks with asyncio concurrency & retry logic for fast generation
- imageio-ffmpeg to stitch chunks cleanly and extract exact segment durations
- Outputs audio/chXX_en.mp3 + audio/chXX_en_timings.json + updates audio/manifest.json
"""

import argparse
import asyncio
import glob
import json
import os
import re
import subprocess
import sys
import wave
import edge_tts
import imageio_ffmpeg
from generate_chatterbox_audio import hinglish_to_pronunciation_text

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s).strip()


def update_audio_manifest():
    manifest = {"mine": [], "en": []}
    for lang in ("mine", "en"):
        for mp3_path in sorted(glob.glob(f"audio/ch*_{lang}.mp3")):
            base = os.path.basename(mp3_path)
            m = re.match(r"ch(\d+)_", base)
            if m:
                ch_num = int(m.group(1))
                if os.path.exists(f"audio/ch{ch_num:02d}_{lang}_timings.json"):
                    manifest[lang].append(ch_num)
    with open("audio/manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return manifest


async def synth_chunk(sem, text, out_mp3, voice, rate):
    async with sem:
        for attempt in range(8):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate)
                await comm.save(out_mp3)
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 200:
                    await asyncio.sleep(0.6)
                    return
            except Exception as exc:
                if attempt == 7:
                    raise exc
                await asyncio.sleep(min(25, 3.0 * (attempt + 1)))


def mp3_to_wav(mp3_path, wav_path, ffmpeg_exe):
    subprocess.run(
        [ffmpeg_exe, "-y", "-i", mp3_path, "-ar", "24000", "-ac", "1", wav_path],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    with wave.open(wav_path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def concat_wavs_to_mp3(wav_paths, out_mp3, ffmpeg_exe, pause_sec=0.30):
    tmp_wav = out_mp3 + ".tmp.wav"
    with wave.open(wav_paths[0], "rb") as w0:
        params = w0.getparams()
        fr = w0.getframerate()
        sw = w0.getsampwidth()
        nc = w0.getnchannels()

    silence = b"\x00" * int(fr * pause_sec) * sw * nc
    with wave.open(tmp_wav, "wb") as out_w:
        out_w.setparams(params)
        for idx, wp in enumerate(wav_paths):
            with wave.open(wp, "rb") as wi:
                out_w.writeframes(wi.readframes(wi.getnframes()))
            if idx < len(wav_paths) - 1:
                out_w.writeframes(silence)

    subprocess.run(
        [ffmpeg_exe, "-y", "-i", tmp_wav, "-codec:a", "libmp3lame", "-b:a", "48k", "-ac", "1", out_mp3],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.remove(tmp_wav)


async def build_chapter(ch_num, lang, voice, rate, batch_size, ffmpeg_exe, force=False):
    out_mp3 = f"audio/ch{ch_num:02d}_{lang}.mp3"
    out_timings = f"audio/ch{ch_num:02d}_{lang}_timings.json"
    if os.path.exists(out_mp3) and os.path.exists(out_timings) and not force:
        print(f"Skipping Ch {ch_num:02d} ({lang}) — already exists.", flush=True)
        return

    with open(f"chapters/ch{ch_num:02d}.json", encoding="utf-8") as f:
        ch = json.load(f)

    paras = ch["hi_paras"] if lang == "mine" else ch["en_paras"]
    batches = [paras[i : i + batch_size] for i in range(0, len(paras), batch_size)]
    tmp_dir = f"audio/tmp_edge/ch{ch_num:02d}_{lang}_b{batch_size}"
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs("audio", exist_ok=True)

    sem = asyncio.Semaphore(1)
    chunk_mp3s = []
    for idx, batch in enumerate(batches):
        mp3_p = f"{tmp_dir}/b_{idx:03d}.mp3"
        chunk_mp3s.append(mp3_p)
        if not (os.path.exists(mp3_p) and os.path.getsize(mp3_p) > 200):
            if lang == "mine":
                spoken = "\n\n".join(hinglish_to_pronunciation_text(strip_html(p)) for p in batch if strip_html(p))
            else:
                spoken = "\n\n".join(strip_html(p) for p in batch if strip_html(p))
            await synth_chunk(sem, spoken, mp3_p, voice, rate)

    wav_paths = []
    timings = []
    cursor_sec = 0.0
    pause_sec = 0.30
    for idx, batch in enumerate(batches):
        wav_p = f"{tmp_dir}/b_{idx:03d}.wav"
        dur = mp3_to_wav(chunk_mp3s[idx], wav_p, ffmpeg_exe)
        wav_paths.append(wav_p)
        p_start = idx * batch_size
        p_end = p_start + len(batch) - 1
        timings.append(
            {
                "paraStart": p_start,
                "paraEnd": p_end,
                "start": round(cursor_sec, 3),
                "end": round(cursor_sec + dur, 3),
                "wordCounts": [len(strip_html(p).split()) for p in batch],
            }
        )
        cursor_sec += dur + pause_sec

    concat_wavs_to_mp3(wav_paths, out_mp3, ffmpeg_exe, pause_sec=pause_sec)
    with open(out_timings, "w", encoding="utf-8") as f:
        json.dump(
            {
                "chapter": ch_num,
                "lang": lang,
                "engine": f"edge-tts ({voice})",
                "duration": round(cursor_sec, 2),
                "segments": timings,
            },
            f,
            ensure_ascii=False,
        )
    print(f"Ch {ch_num:02d} ({lang}) -> {os.path.getsize(out_mp3)//1024} KB, {cursor_sec/60:.1f} min", flush=True)


async def run_all(chapters, lang, voice, rate, batch_size, force):
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    for ch_num in chapters:
        await build_chapter(ch_num, lang, voice, rate, batch_size, ffmpeg_exe, force=force)
        m = update_audio_manifest()
    print("Updated audio/manifest.json:", m, flush=True)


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
    parser.add_argument("--chapters", nargs="+", default=["1-17"])
    parser.add_argument("--lang", choices=["en", "mine"], default="en")
    parser.add_argument("--voice", default=None)
    parser.add_argument("--rate", default="-6%")
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    voice = args.voice or ("hi-IN-MadhurNeural" if args.lang == "mine" else "en-GB-RyanNeural")
    ch_list = parse_chapters(args.chapters)
    asyncio.run(run_all(ch_list, args.lang, voice, args.rate, args.batch_size, args.force))


if __name__ == "__main__":
    main()
