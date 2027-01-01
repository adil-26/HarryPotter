"""
Enrich existing Hinglish audiobook timings (`audio/chXX_mine_timings.json`) with:
1. Exact per-word timestamps (`wordStarts`) & per-paragraph timings (`paraTimings`) via
   `gemini-transcribe-1` (`v1beta`, phonetic Devanagari<->Hinglish alignment) + silence fallback.
2. Live character speaker turns (`turns`: `{start, end, speaker, style}`) via Gemini Helium /
   3.5 Flash-Lite scene director (cached in `audio/tmp/<stem>_turns.json`).

Usage:
  python -u enrich_audio_timings.py --chapters 1-4 --lang mine
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
from pathlib import Path

from google import genai

import audio_aligner as aa
from generate_audio import direct_scene_script

ROOT = Path(__file__).resolve().parent
CHAPTERS_DIR = ROOT / "chapters"
AUDIO_DIR = ROOT / "audio"
TMP_DIR = AUDIO_DIR / "tmp"


def find_batch_wav(ch_num: int, lang: str, b_idx: int, batch_size: int) -> Path | None:
    candidates = [
        TMP_DIR / f"ch{ch_num:02d}_{lang}_b{batch_size}_{b_idx:02d}.wav",
        TMP_DIR / f"ch{ch_num:02d}_{lang}_{b_idx:02d}.wav",
    ]
    for p in TMP_DIR.glob(f"ch{ch_num:02d}_{lang}*_{b_idx:02d}.wav"):
        candidates.append(p)
    for c in candidates:
        if c.exists():
            return c
    return None


def _prepare_batch(
    ch_num: int,
    lang: str,
    b_idx: int,
    seg: dict,
    batch_paras: list[str],
    wav_path: Path,
    api_key: str,
    use_asr: bool,
    refresh_turns: bool,
) -> tuple[int, Path, list[dict], list[dict]]:
    turns_cache = TMP_DIR / f"{wav_path.stem}_turns.json"
    turns: list[dict] = []
    if turns_cache.exists() and not refresh_turns:
        turns = json.loads(turns_cache.read_text(encoding="utf-8"))
    elif api_key:
        client = genai.Client(api_key=api_key)
        print(f"  [Director] Ch{ch_num} b{b_idx} (paras {seg['paraStart']}-{seg['paraEnd']})...", flush=True)
        turns = direct_scene_script(client, batch_paras, lang)
        turns_cache.write_text(json.dumps(turns, ensure_ascii=False), encoding="utf-8")

    asr_words: list[dict] = []
    if use_asr:
        print(f"  [ASR] Ch{ch_num} b{b_idx} ({wav_path.name})...", flush=True)
        asr_words = aa.transcribe_batch_wav(api_key or None, wav_path)

    return b_idx, wav_path, turns, asr_words


def enrich_chapter(
    ch_num: int,
    lang: str,
    api_key: str,
    use_asr: bool = True,
    refresh_turns: bool = False,
    workers: int = 3,
) -> bool:
    ch_path = CHAPTERS_DIR / f"ch{ch_num:02d}.json"
    timings_path = AUDIO_DIR / f"ch{ch_num:02d}_{lang}_timings.json"
    if not ch_path.exists() or not timings_path.exists():
        print(f"[Skip] ch{ch_num:02d}_{lang}: missing chapter or timings json", flush=True)
        return False

    ch_data = json.loads(ch_path.read_text(encoding="utf-8"))
    paras: list[str] = ch_data["hi_paras"] if lang == "mine" else ch_data["en_paras"]
    timings = json.loads(timings_path.read_text(encoding="utf-8"))
    old_segs = timings.get("segments", [])
    if not old_segs:
        print(f"[Skip] ch{ch_num:02d}_{lang}: empty segments", flush=True)
        return False

    inferred_bs = int(old_segs[0]["paraEnd"]) - int(old_segs[0]["paraStart"]) + 1
    jobs: list[tuple[int, dict, list[str], Path | None]] = []
    for b_idx, seg in enumerate(old_segs):
        p_start = int(seg["paraStart"])
        p_end = int(seg["paraEnd"])
        batch_paras = paras[p_start : p_end + 1]
        wav_path = find_batch_wav(ch_num, lang, b_idx, len(batch_paras)) or find_batch_wav(ch_num, lang, b_idx, inferred_bs)
        w_glob = list(TMP_DIR.glob(f"ch{ch_num:02d}_{lang}_w*_{p_start:03d}_{p_end:03d}.wav"))
        if w_glob:
            wav_path = w_glob[0]
        jobs.append((b_idx, seg, batch_paras, wav_path))

    prepared: dict[int, tuple[Path, list[dict], list[dict]]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = []
        for b_idx, seg, batch_paras, wav_path in jobs:
            if wav_path and wav_path.exists():
                futs.append(
                    pool.submit(
                        _prepare_batch,
                        ch_num, lang, b_idx, seg, batch_paras, wav_path, api_key, use_asr, refresh_turns
                    )
                )
        for fut in concurrent.futures.as_completed(futs):
            b_idx, wav_path, turns, _asr = fut.result()
            prepared[b_idx] = (wav_path, turns, _asr)

    new_segs: list[dict] = []
    offset = 0.0
    for b_idx, seg, batch_paras, _ in jobs:
        p_start = int(seg["paraStart"])
        if b_idx not in prepared:
            print(f"  [Warn] Ch{ch_num} b{b_idx}: no WAV found, keeping existing timing", flush=True)
            new_segs.append(seg)
            offset = float(seg["end"])
            continue

        wav_path, turns, _ = prepared[b_idx]
        # asr cache is already saved by _prepare_batch; align_batch reads cached ASR instantaneously!
        aligned = aa.align_batch(
            api_key=None,
            wav_path=wav_path,
            paras=batch_paras,
            para_start_idx=p_start,
            batch_offset=offset,
            turns=turns,
            use_asr=use_asr,
        )
        offset = aligned["end"]
        new_segs.append(aligned)
        print(f"  [Aligned] Ch{ch_num} b{b_idx}: {aligned['alignMode']} | {len(aligned['turns'])} turns | end={offset:.2f}s", flush=True)

    timings["duration"] = round(offset, 2)
    timings["segments"] = new_segs
    timings_path.write_text(json.dumps(timings, ensure_ascii=False), encoding="utf-8")
    print(f"[Done] Saved enriched {timings_path.name} ({len(new_segs)} segments, dur={offset:.2f}s)", flush=True)
    return True


def parse_chapters(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chapters", default="1-4")
    parser.add_argument("--lang", default="mine")
    parser.add_argument("--no-asr", action="store_true")
    parser.add_argument("--refresh-turns", action="store_true")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "")
    for ch in parse_chapters(args.chapters):
        enrich_chapter(ch, args.lang, api_key, use_asr=not args.no_asr, refresh_turns=args.refresh_turns, workers=args.workers)


if __name__ == "__main__":
    main()
