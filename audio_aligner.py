"""
Audio Aligner & Speaker Turn Mapper for Harry Potter Hinglish Audiobook.

Combines:
1. Gemini Transcribe 1 (`v1beta`, word_timestamp=True) on per-batch WAVs with local
   caching in `audio/tmp/<stem>_asr.json`.
2. Zero-cost local fallback using ffmpeg `silencedetect` + weighted syllable/pause
   duration estimation if API transcription is unavailable.
3. Phonetic Devanagari <-> Hinglish dynamic-programming alignment so every on-screen
   word in `chapters/chXX.json` gets an exact timestamp (`wordStarts`) and every
   paragraph gets exact (`paraTimings`), eliminating cumulative drift.
4. Sequential turn mapping so every `direct_scene_script` speaker turn gets exact
   (`start`, `end`, `speaker`, `style`) timestamps for the live character speaker badge.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import wave
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import imageio_ffmpeg
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent
TMP_DIR = ROOT / "audio" / "tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)


def wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def split_reader_words(text: str) -> list[str]:
    """Match src/reader.ts wrapWordsForFingerGuide: text.split(/(\\s+)/), non-empty."""
    return [tok for tok in re.split(r"\s+", text.strip()) if tok]


# ─── Phonetic Devanagari + Hinglish Normalization ─────────────────────────────

_DEVA_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "ch", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "f", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "क़": "k", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
    "ळ": "l",
}
_DEVA_VOWELS = {
    "अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ॉ": "o", "ॅ": "e", "ं": "n", "ँ": "n", "ः": "h",
}
_NUQTA_MAP = {
    "क\u093c": "k", "ख\u093c": "kh", "ग\u093c": "g", "ज\u093c": "z",
    "ड\u093c": "r", "ढ\u093c": "rh", "फ\u093c": "f",
}
_PUNCT_RE = re.compile(r"[^\w\u0900-\u097F]+")

_LATIN_EXPAND = {
    "mr": "mistar", "mrs": "misis", "dr": "doktar", "st": "sent",
    "0": "zero", "1": "van", "2": "tu", "3": "thri", "4": "for",
    "5": "faiv", "6": "siks", "7": "sevan", "8": "et", "9": "nain",
    "10": "ten", "11": "ilevan", "12": "tvelv",
}


def _deva_to_latin(word: str) -> str:
    out: list[str] = []
    i = 0
    n = len(word)
    while i < n:
        if i + 1 < n and word[i : i + 2] in _NUQTA_MAP:
            out.append(_NUQTA_MAP[word[i : i + 2]])
            i += 2
            continue
        ch = word[i]
        if ch == "\u094d":  # virama
            i += 1
            continue
        if ch == "\u093c":  # nuqta
            i += 1
            continue
        if ch in _DEVA_CONSONANTS:
            out.append(_DEVA_CONSONANTS[ch])
        elif ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
        elif ch.isalnum():
            out.append(ch.lower())
        i += 1
    return "".join(out)


def phonetic_key(token: str) -> str:
    """Convert either English/Hinglish or Devanagari token to comparable phonetic key."""
    clean = _PUNCT_RE.sub("", token.lower())
    if not clean:
        return ""
    if clean in _LATIN_EXPAND:
        clean = _LATIN_EXPAND[clean]
    if any("\u0900" <= c <= "\u097f" for c in clean):
        s = _deva_to_latin(clean)
    else:
        s = clean
        # Common English -> Hinglish phonetic normalization
        s = s.replace("tion", "shn").replace("sion", "shn")
        s = s.replace("ph", "f").replace("gh", "g").replace("wh", "v").replace("wr", "r")
        s = s.replace("kn", "n").replace("ck", "k").replace("qu", "kv")
        s = re.sub(r"c([eiy])", r"s\1", s)
        s = s.replace("c", "k").replace("q", "k").replace("w", "v").replace("x", "ks")
        s = s.replace("z", "j").replace("ey", "i").replace("ay", "e").replace("ee", "i").replace("oo", "u")
        s = re.sub(r"([a-z])\1+", r"\1", s)
    # Treat m/n similarly for Devanagari anusvara (नंबर -> nnbr vs nmbr)
    s = s.replace("mb", "nb").replace("mp", "np").replace("mf", "nf")
    # Strip weak vowels except leading vowel so Hinglish/Devanagari consonants match cleanly
    s = s.replace("aa", "a").replace("ai", "e").replace("au", "o")
    if len(s) > 2:
        s = s[0] + re.sub(r"[aeiouh]+", "", s[1:])
    return s or clean


def _sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


# ─── Transcription + Caching ──────────────────────────────────────────────────

def _parse_offset(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if s.endswith("s"):
        s = s[:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def transcribe_batch_wav(
    api_key: str | None,
    wav_path: Path,
    cache_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return list of {word, start, end} from gemini-transcribe-1 (cached)."""
    if cache_path is None:
        cache_path = TMP_DIR / f"{wav_path.stem}_asr.json"
    if cache_path.exists():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            return data

    if not api_key:
        return []

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    # Compress large WAV to tiny mono 48kbps MP3 before uploading (15x faster upload, identical timestamps)
    upload_path = wav_path
    tmp_mp3 = TMP_DIR / f"{wav_path.stem}_asr_tmp.mp3"
    try:
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [ff, "-y", "-i", str(wav_path), "-ac", "1", "-ar", "16000", "-b:a", "48k", str(tmp_mp3)],
            capture_output=True,
            check=True,
        )
        if tmp_mp3.exists() and tmp_mp3.stat().st_size > 1000:
            upload_path = tmp_mp3
    except Exception:
        upload_path = wav_path

    uploaded = None
    try:
        for attempt in range(3):
            try:
                if uploaded is None:
                    uploaded = client.files.upload(file=str(upload_path))
                resp = client.models.generate_content(
                    model="gemini-transcribe-1",
                    contents=[uploaded],
                    config=types.GenerateContentConfig(
                        audio_transcription_config=types.AudioTranscriptionConfig(
                            word_timestamp=True,
                            language_codes=["hi", "en"],
                        )
                    ),
                )
                words: list[dict[str, Any]] = []
                parts = (resp.candidates[0].content.parts or []) if resp.candidates else []
                for p in parts:
                    tr = getattr(p, "audio_transcription", None)
                    if not tr or not tr.words:
                        continue
                    for w in tr.words:
                        txt = (w.word or "").strip()
                        if not txt:
                            continue
                        st = _parse_offset(w.start_offset)
                        en = _parse_offset(w.end_offset)
                        if en < st:
                            en = st + 0.15
                        words.append({"word": txt, "start": round(st, 3), "end": round(en, 3)})
                if words:
                    cache_path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
                return words
            except Exception as e:
                msg = str(e)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg or "UNAVAILABLE" in msg:
                    wait = 3 * (attempt + 1)
                    print(f"    [ASR retry {attempt+1}] waiting {wait}s: {msg[:100]}", flush=True)
                    time.sleep(wait)
                    continue
                print(f"    [ASR error] {msg[:180]}", flush=True)
                break
        return []
    finally:
        if uploaded is not None:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass
        if tmp_mp3.exists():
            try:
                tmp_mp3.unlink()
            except Exception:
                pass


# ─── Zero-Cost Local Silence + Weighted Fallback ──────────────────────────────

def detect_silences(wav_path: Path, noise_db: str = "-35dB", min_dur: float = 0.25) -> list[tuple[float, float]]:
    """Return [(silence_start, silence_end), ...] using bundled ffmpeg."""
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ff, "-i", str(wav_path), "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    intervals: list[tuple[float, float]] = []
    cur_start: float | None = None
    for line in proc.stderr.splitlines():
        m_s = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_s:
            cur_start = float(m_s.group(1))
            continue
        m_e = re.search(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line)
        if m_e:
            end = float(m_e.group(1))
            dur = float(m_e.group(2))
            start = cur_start if cur_start is not None else max(0.0, end - dur)
            intervals.append((start, end))
            cur_start = None
    return intervals


def _word_weight(tok: str) -> float:
    clean = re.sub(r"[^\w]+", "", tok)
    base = max(1.6, len(clean) ** 0.72)
    if tok.endswith((".", "!", "?", "।")):
        base += 3.2
    elif tok.endswith((",", ";", ":", "—", "-")):
        base += 1.4
    return base


def fallback_align_words(
    paras: list[str],
    total_dur: float,
    wav_path: Path | None = None,
) -> list[float]:
    """Weighted + silence-aware fallback timestamps for every word in paras."""
    para_words = [split_reader_words(p) for p in paras]
    all_weights: list[float] = []
    for p_idx, words in enumerate(para_words):
        for w_idx, w in enumerate(words):
            wt = _word_weight(w)
            if w_idx == len(words) - 1 and p_idx < len(para_words) - 1:
                wt += 4.5  # paragraph break pause
            all_weights.append(wt)

    if not all_weights:
        return []

    # Speech regions exclude detected long silences so speech moves accurately across active audio
    speech_spans: list[tuple[float, float]] = [(0.0, total_dur)]
    if wav_path and wav_path.exists():
        silences = [s for s in detect_silences(wav_path, min_dur=0.35) if s[1] - s[0] < total_dur * 0.4]
        if silences:
            spans: list[tuple[float, float]] = []
            cursor = 0.0
            for s_st, s_en in silences:
                if s_st > cursor + 0.08:
                    spans.append((cursor, s_st))
                cursor = max(cursor, s_en)
            if total_dur > cursor + 0.05:
                spans.append((cursor, total_dur))
            if spans:
                speech_spans = spans

    active_dur = sum(b - a for a, b in speech_spans) or total_dur
    total_wt = sum(all_weights) or 1.0

    # Map cumulative normalized progress onto active speech_spans
    def map_progress(u: float) -> float:
        target = u * active_dur
        acc = 0.0
        for a, b in speech_spans:
            seg = b - a
            if acc + seg >= target:
                return a + (target - acc)
            acc += seg
        return speech_spans[-1][1]

    out: list[float] = []
    cum = 0.0
    for wt in all_weights:
        out.append(round(map_progress(cum / total_wt), 2))
        cum += wt
    return out


# ─── Phonetic DTW / Anchor Word Alignment ─────────────────────────────────────

def align_asr_to_book_words(
    book_words: list[str],
    asr_words: list[dict[str, Any]],
    total_dur: float,
    wav_path: Path | None = None,
    paras_for_weights: list[str] | None = None,
) -> tuple[list[float], int]:
    """
    Monotonic banded DP alignment of `asr_words` -> `book_words`.
    Returns `(word_starts_sec, num_anchors)`.
    """
    n_b = len(book_words)
    n_a = len(asr_words)
    if n_b == 0:
        return [], 0
    if n_a == 0:
        if paras_for_weights:
            return fallback_align_words(paras_for_weights, total_dur, wav_path), 0
        step = total_dur / n_b
        return [round(i * step, 2) for i in range(n_b)], 0

    b_keys = [phonetic_key(w) for w in book_words]
    a_keys = [phonetic_key(w["word"]) for w in asr_words]

    # Pass 1: Global optimal monotonic exact-key anchors (zero greedy drift)
    sm = SequenceMatcher(None, b_keys, a_keys, autojunk=False)
    anchors: dict[int, float] = {}
    anchor_pairs: list[tuple[int, int]] = []
    for block in sm.get_matching_blocks():
        if block.size == 0:
            continue
        for k in range(block.size):
            bi = block.a + k
            aj = block.b + k
            if b_keys[bi] and a_keys[aj]:
                anchors[bi] = asr_words[aj]["start"]
                anchor_pairs.append((bi, aj))

    # Pass 2: Inside each small gap between exact anchors, match fuzzy pairs (e.g. number/नंबर, 0.7+)
    ext_pairs = [(-1, -1)] + anchor_pairs + [(n_b, n_a)]
    for p in range(len(ext_pairs) - 1):
        i0, j0 = ext_pairs[p]
        i1, j1 = ext_pairs[p + 1]
        gi = i1 - i0 - 1
        gj = j1 - j0 - 1
        if gi <= 0 or gj <= 0 or gi > 40 or gj > 40:
            continue
        j_cur = j0 + 1
        for bi in range(i0 + 1, i1):
            bk = b_keys[bi]
            if not bk:
                continue
            best_sc = 0.0
            best_j = -1
            for aj in range(j_cur, j1):
                sc = _sim(bk, a_keys[aj])
                if sc >= 0.65 and sc > best_sc:
                    best_sc = sc
                    best_j = aj
            if best_j != -1:
                anchors[bi] = asr_words[best_j]["start"]
                j_cur = best_j + 1

    # Enforce strict monotonicity
    sorted_idx = sorted(anchors.keys())
    cleaned: list[tuple[int, float]] = []
    for idx in sorted_idx:
        t = anchors[idx]
        if cleaned and t < cleaned[-1][1]:
            t = cleaned[-1][1]
        cleaned.append((idx, t))

    if len(cleaned) < max(3, int(n_b * 0.12)):
        fb = fallback_align_words(paras_for_weights or [" ".join(book_words)], total_dur, wav_path)
        return fb, len(cleaned)

    # Interpolate unanchored words between anchors using word/punctuation weights
    weights = [_word_weight(w) for w in book_words]
    starts = [0.0] * n_b

    def fill_span(i0: int, t0: float, i1: int, t1: float) -> None:
        if i1 <= i0:
            return
        span_wt = sum(weights[k] for k in range(i0, i1)) or 1.0
        dt = max(0.0, t1 - t0)
        acc = 0.0
        for k in range(i0, i1):
            starts[k] = round(t0 + dt * (acc / span_wt), 2)
            acc += weights[k]

    first_i, first_t = cleaned[0]
    fill_span(0, max(0.0, min(first_t * 0.25, asr_words[0]["start"])), first_i, first_t)
    for idx in range(len(cleaned) - 1):
        ia, ta = cleaned[idx]
        ib, tb = cleaned[idx + 1]
        starts[ia] = round(ta, 2)
        if ib > ia + 1:
            fill_span(ia + 1, ta + (tb - ta) * (weights[ia] / max(1.0, sum(weights[ia:ib]))), ib, tb)
    last_i, last_t = cleaned[-1]
    starts[last_i] = round(last_t, 2)
    tail_end = min(total_dur, max(last_t + 0.3, asr_words[-1]["end"]))
    if last_i + 1 < n_b:
        fill_span(last_i + 1, min(tail_end, last_t + 0.25), n_b, tail_end)

    return starts, len(cleaned)


# ─── Map Turns onto Aligned Word Timestamps ───────────────────────────────────

def map_turns_to_timings(
    turns: list[dict[str, Any]],
    book_words: list[str],
    word_starts: list[float],
    batch_offset: float,
    batch_end: float,
) -> list[dict[str, Any]]:
    """Map script turns sequentially onto `book_words`/`word_starts` -> live speaker cues."""
    if not turns or not book_words or len(book_words) != len(word_starts):
        return [{"start": round(batch_offset, 2), "end": round(batch_end, 2), "speaker": "Narrator", "style": ""}]

    b_keys = [phonetic_key(w) for w in book_words]
    n_b = len(book_words)
    cursor = 0
    mapped: list[dict[str, Any]] = []

    for t_idx, turn in enumerate(turns):
        t_words = split_reader_words(turn.get("text", ""))
        speaker = turn.get("speaker") or "Narrator"
        style = turn.get("style") or ""
        t_len = len(t_words)
        if t_len == 0:
            continue

        start_wi = cursor
        if t_idx == len(turns) - 1:
            end_wi = n_b - 1
        else:
            # Find where the tail of this turn lands in book_words
            tail_key = phonetic_key(t_words[-1])
            approx_end = min(n_b - 1, cursor + t_len - 1)
            best_end = approx_end
            best_sc = -1.0
            for k in range(max(cursor, approx_end - 8), min(n_b, approx_end + 10)):
                sc = _sim(b_keys[k], tail_key) - abs(k - approx_end) * 0.04
                if sc > best_sc:
                    best_sc = sc
                    best_end = k
            end_wi = best_end

        t_start = batch_offset + word_starts[min(start_wi, n_b - 1)]
        if end_wi + 1 < n_b:
            t_end = batch_offset + word_starts[end_wi + 1]
        else:
            t_end = batch_end
        if t_end < t_start:
            t_end = t_start + 0.2

        mapped.append({
            "start": round(t_start, 2),
            "end": round(t_end, 2),
            "speaker": speaker,
            "style": style,
        })
        cursor = min(n_b - 1, end_wi + 1)

    return mapped or [{"start": round(batch_offset, 2), "end": round(batch_end, 2), "speaker": "Narrator", "style": ""}]


def align_batch(
    api_key: str | None,
    wav_path: Path,
    paras: list[str],
    para_start_idx: int,
    batch_offset: float,
    turns: list[dict[str, Any]] | None = None,
    use_asr: bool = True,
) -> dict[str, Any]:
    """
    Build rich timing segment for one batch WAV:
      paraStart, paraEnd, start, end, wordCounts, paraTimings, wordStarts, turns
    """
    dur = wav_duration(wav_path)
    para_word_lists = [split_reader_words(p) for p in paras]
    word_counts = [len(w) for w in para_word_lists]
    flat_words = [w for wl in para_word_lists for w in wl]

    asr_words: list[dict[str, Any]] = []
    if use_asr:
        asr_words = transcribe_batch_wav(api_key, wav_path)

    if asr_words:
        rel_starts, n_anchors = align_asr_to_book_words(
            flat_words, asr_words, dur, wav_path=wav_path, paras_for_weights=paras
        )
        mode = f"asr({n_anchors}/{len(flat_words)})"
    else:
        rel_starts = fallback_align_words(paras, dur, wav_path=wav_path)
        mode = "silence-weighted"

    abs_word_starts = [round(batch_offset + t, 2) for t in rel_starts]

    # Per-paragraph timings [[pStart, pEnd], ...]
    para_timings: list[list[float]] = []
    pos = 0
    batch_end = round(batch_offset + dur, 2)
    for idx, wc in enumerate(word_counts):
        if wc == 0:
            p_st = batch_offset if not para_timings else para_timings[-1][1]
            para_timings.append([round(p_st, 2), round(p_st, 2)])
            continue
        p_st = abs_word_starts[pos]
        next_pos = pos + wc
        if next_pos < len(abs_word_starts):
            p_en = abs_word_starts[next_pos]
        else:
            p_en = batch_end
        para_timings.append([round(p_st, 2), round(max(p_st, p_en), 2)])
        pos = next_pos

    mapped_turns = map_turns_to_timings(turns or [], flat_words, rel_starts, batch_offset, batch_end)

    return {
        "paraStart": para_start_idx,
        "paraEnd": para_start_idx + len(paras) - 1,
        "start": round(batch_offset, 2),
        "end": batch_end,
        "wordCounts": word_counts,
        "paraTimings": para_timings,
        "wordStarts": abs_word_starts,
        "turns": mapped_turns,
        "alignMode": mode,
    }
