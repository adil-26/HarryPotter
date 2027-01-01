"""Generate expressive multi-chapter audiobook MP3s + Finger-Tip sync timings
using Resemble AI's open-source Chatterbox TTS (https://github.com/resemble-ai/chatterbox).

Features:
- 100% free & open-source (no paid TTS API needed; runs on free Google Colab T4 GPU or local CUDA/CPU)
- Uses ChatterboxMultilingualTTS (language_id="hi" for Hinglish/Hindi, "en" for English)
- Automatic emotion exaggeration scaling per sentence (calm narration vs shouting/dialogue)
- Optional character voice cloning via 5-15s WAV clips in voices/ (narrator.wav, etc.)
- Phonetic Roman-Hinglish -> Devanagari normalizer so Chatterbox "hi" reads Roman Hinglish cleanly
- Outputs audio/chXX_{lang}.mp3 + audio/chXX_{lang}_timings.json synced with the Web APK Finger-Tip Guide

Setup:
    pip install chatterbox-tts torchaudio imageio-ffmpeg

Usage:
    python generate_chatterbox_audio.py --chapter 2 --lang mine
    python generate_chatterbox_audio.py --chapter 2 --lang en
"""

import argparse
import json
import os
import re
import subprocess
import sys
import wave
import imageio_ffmpeg
import numpy as np

try:
    import torch
except Exception as exc:
    torch = None
    _TORCH_ERR = exc
else:
    _TORCH_ERR = None

try:
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
except Exception as exc:
    ChatterboxMultilingualTTS = None
    _MTL_ERR = exc
else:
    _MTL_ERR = None

try:
    from chatterbox.tts import ChatterboxTTS
except Exception:
    ChatterboxTTS = None


# Clean Roman-Hinglish -> Devanagari phonetic mapping for Chatterbox "hi" pronunciation
COMMON_ENGLISH_PHONETIC = {
    "privet": "प्रिवेट",
    "drive": "ड्राइव",
    "number": "नंबर",
    "four": "फोर",
    "mr.": "मिस्टर",
    "mr": "मिस्टर",
    "mrs.": "मिसेज़",
    "mrs": "मिसेज़",
    "dursley": "डर्स्ली",
    "dursleys": "डर्स्लीज़",
    "dudley": "डडली",
    "harry": "हैरी",
    "potter": "पॉटर",
    "potters": "पॉटर्स",
    "vernon": "वर्नन",
    "petunia": "पेटुनिया",
    "dumbledore": "डंबलडोर",
    "mcgonagall": "मैकगोनगल",
    "hagrid": "हैग्रिड",
    "hogwarts": "हॉगवर्ट्स",
    "normal": "नॉर्मल",
    "director": "डायरेक्टर",
    "company": "कंपनी",
    "office": "ऑफिस",
    "living": "लिविंग",
    "room": "रूम",
    "kitchen": "किचन",
    "birthday": "बर्थडे",
    "presents": "प्रेज़ेंट्स",
    "computer": "कंप्यूटर",
    "motorcycle": "मोटरसाइकिल",
    "school": "स्कूल",
    "zoo": "ज़ू",
    "glass": "ग्लास",
    "brazil": "ब्राज़ील",
    "sir": "सर",
    "professor": "प्रोफेसर",
    "uncle": "अंकल",
    "aunt": "आंट",
    "car": "कार",
    "phone": "फोन",
    "telephone": "टेलीफोन",
    "video": "वीडियो",
    "games": "गेम्स",
    "sorry": "सॉरी",
    "happy": "हैप्पी",
    "good": "गुड",
    "morning": "मॉर्निंग",
    "night": "नाइट",
    # Harry Potter Book 1 names, magical terms & common English words
    "ron": "रॉन",
    "hermione": "हरमायनी",
    "granger": "ग्रेंजर",
    "snape": "स्नेप",
    "malfoy": "मैलफॉय",
    "draco": "ड्रेको",
    "neville": "नेविल",
    "longbottom": "लॉन्गबॉटम",
    "quirrell": "क्विरल",
    "quidditch": "क्विडिच",
    "wood": "वुड",
    "weasley": "वीज़ली",
    "filch": "फिल्च",
    "percy": "पर्सी",
    "fred": "फ्रेड",
    "george": "जॉर्ज",
    "peeves": "पीव्ज़",
    "voldemort": "वोल्डेमॉर्ट",
    "gringotts": "ग्रिंगॉट्स",
    "flamel": "फ्लैमेल",
    "nicolas": "निकोलस",
    "fluffy": "फ्लफ़ी",
    "norbert": "नॉर्बर्ट",
    "goyle": "गॉयल",
    "crabbe": "क्रैब",
    "charlie": "चार्ली",
    "flitwick": "फ्लिटविक",
    "seamus": "सीमस",
    "ronan": "रोनन",
    "firenze": "फ़िरेंज़ी",
    "bane": "बेन",
    "ollivander": "ऑलिवैंडर",
    "fang": "फैंग",
    "scabbers": "स्कैबर्स",
    "hedwig": "हेडविग",
    "norris": "नॉरिस",
    "pomfrey": "पॉम्फ्रे",
    "nimbus": "निंबस",
    "flint": "फ्लिंट",
    "quaffle": "क्वाफ़ल",
    "snitch": "स्निच",
    "cloak": "क्लोक",
    "wand": "वॉन्ड",
    "wands": "वॉन्ड्स",
    "points": "पॉइंट्स",
    "house": "हाउस",
    "hall": "हॉल",
    "dragon": "ड्रैगन",
    "magic": "मैजिक",
    "wizard": "विज़र्ड",
    "wizards": "विज़र्ड्स",
    "troll": "ट्रॉल",
    "class": "क्लास",
    "table": "टेबल",
    "train": "ट्रेन",
    "madam": "मैडम",
    "team": "टीम",
    "students": "स्टूडेंट्स",
    "corridor": "कॉरिडोर",
    "great": "ग्रेट",
    "minute": "मिनट",
    "minutes": "मिनट",
    "stone": "स्टोन",
    "unicorn": "यूनिकॉर्न",
    "library": "लाइब्रेरी",
    "christmas": "क्रिसमस",
    "family": "फैमिली",
    "match": "मैच",
    "dark": "डार्क",
    "robes": "रोब्स",
    "platform": "प्लेटफ़ॉर्म",
    "common": "कॉमन",
    "note": "नोट",
    "notice": "नोटिस",
    "please": "प्लीज़",
    "giant": "जायंट",
    "cup": "कप",
    "second": "सेकंड",
    "first": "फ़र्स्ट",
    "cauldron": "कॉल्ड्रन",
    "mummy": "मम्मी",
    "mum": "मम",
    "dad": "डैड",
    "safe": "सेफ़",
    "practice": "प्रैक्टिस",
    "hat": "हैट",
    "books": "बुक्स",
    "guard": "गार्ड",
    "castle": "कैसल",
    "invisibility": "इनविज़िबिलिटी",
    "chocolate": "चॉकलेट",
    "floor": "फ्लोर",
    "owl": "आउल",
    "potions": "पोशन्स",
    "nervous": "नर्वस",
    "seat": "सीट",
    "miss": "मिस",
    "card": "कार्ड",
    "teacher": "टीचर",
    "teachers": "टीचर्स",
    "tower": "टावर",
    "seeker": "सीकर",
    "cart": "कार्ट",
    "course": "कोर्स",
    "sweater": "स्वेटर",
    "parents": "पेरेंट्स",
    "spell": "स्पेल",
    "side": "साइड",
    "sorcerer": "सॉर्सरर",
    "letter": "लेटर",
    "letters": "लेटर्स",
    "goblin": "गॉब्लिन",
    "goblins": "गॉब्लिन्स",
    "broomstick": "ब्रूमस्टिक",
    "broom": "ब्रूम",
    "train": "ट्रेन",
    "station": "स्टेशन",
    "pocket": "पॉकेट",
    "owl": "आउल",
    "owlery": "आउलरी",
    "forest": "फॉरेस्ट",
    "forbidden": "फॉरबिडन",
    "trapdoor": "ट्रैपडोर",
    "mirror": "मिरर",
    "chess": "चेस",
    "flute": "फ्लूट",
    "harp": "हार्प",
    # High-frequency Hinglish/Urdu words for crisp pronunciation
    "tha": "था",
    "the": "थे",
    "thay": "थे",
    "thi": "थी",
    "thin": "थीं",
    "hain": "हैं",
    "hai": "है",
    "hoon": "हूँ",
    "mein": "में",
    "nahi": "नहीं",
    "nahin": "नहीं",
    "kuch": "कुछ",
    "bhi": "भी",
    "ki": "की",
    "ke": "के",
    "ka": "का",
    "ko": "को",
    "se": "से",
    "par": "पर",
    "aur": "और",
    "lekin": "लेकिन",
    "magar": "मगर",
    "kyunki": "क्योंकि",
    "haalanki": "हालाँकि",
    "woh": "वो",
    "yeh": "ये",
    "unhonne": "उन्होंने",
    "usne": "उसने",
    "unhein": "उन्हें",
    "use": "उसे",
    "apne": "अपने",
    "apni": "अपनी",
    "apna": "अपना",
    "uth": "उठ",
    "uthe": "उठे",
    "bhanje": "भांजे",
    "bhateeje": "भतीजे",
    "chhota": "छोटा",
    "bada": "बड़ा",
    "badla": "बदला",
    "chuke": "चुके",
    "paaye": "पाए",
    "raha": "रहा",
    "rahi": "रही",
    "rahe": "रहे",
    "gaya": "गया",
    "gayi": "गई",
    "gaye": "गए",
    "kaha": "कहा",
    "bola": "बोला",
    "boli": "बोली",
    "bilkul": "बिल्कुल",
    "shayad": "शायद",
    "zaroor": "ज़रूर",
    "aaj": "आज",
    "kal": "कल",
    "waqt": "वक़्त",
    "samay": "समय",
    "aankhein": "आँखें",
    "baatein": "बातें",
    "khushi": "ख़ुशी",
    "darr": "डर",
    "khauf": "ख़ौफ़",
    "raaz": "राज़",
    "yaqeen": "यक़ीन",
}

VOWEL_INIT = [
    ("aa", "आ"), ("ai", "ऐ"), ("au", "औ"), ("ee", "ई"), ("oo", "ऊ"),
    ("a", "अ"), ("i", "इ"), ("u", "उ"), ("e", "ए"), ("o", "ओ"),
]
VOWEL_MATRA = [
    ("aa", "ा"), ("ai", "ै"), ("au", "ौ"), ("ee", "ी"), ("oo", "ू"),
    ("ay", "े"), ("ei", "े"), ("a", "ा"), ("i", "ि"), ("u", "ु"), ("e", "े"), ("o", "ो"),
]
CONSONANTS = [
    ("chh", "छ"), ("ksh", "क्ष"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"),
    ("jh", "झ"), ("th", "थ"), ("dh", "ध"), ("ph", "फ"), ("bh", "भ"),
    ("sh", "श"), ("zh", "झ़"), ("ng", "ंग"), ("nk", "ंक"),
    ("k", "क"), ("g", "ग"), ("j", "ज"), ("t", "त"), ("d", "द"),
    ("n", "न"), ("p", "प"), ("f", "फ"), ("b", "ब"), ("m", "म"),
    ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"),
    ("s", "स"), ("h", "ह"), ("z", "ज़"), ("q", "क़"), ("x", "क्स"),
]


def roman_word_to_devanagari(word):
    """Best-effort phonetic Roman-Hinglish -> Devanagari converter for Chatterbox Hindi."""
    m = re.match(r"^([^A-Za-z]*)([A-Za-z.]+)([^A-Za-z]*)$", word)
    if not m:
        return word
    lead, core, trail = m.groups()
    low = core.lower()
    if low in COMMON_ENGLISH_PHONETIC:
        return lead + COMMON_ENGLISH_PHONETIC[low] + trail

    # Strip trailing period from core if not in dict
    if core.endswith("."):
        core = core[:-1]
        trail = "." + trail
        low = core.lower()
        if low in COMMON_ENGLISH_PHONETIC:
            return lead + COMMON_ENGLISH_PHONETIC[low] + trail

    out = []
    i = 0
    n = len(low)
    while i < n:
        matched_c = None
        for rom, dev in CONSONANTS:
            if low.startswith(rom, i):
                matched_c = (rom, dev)
                break
        if matched_c:
            rom_c, dev_c = matched_c
            i += len(rom_c)
            if i < n and low[i] in "aeiou":
                matched_v = None
                for v_rom, matra in VOWEL_MATRA:
                    if low.startswith(v_rom, i):
                        matched_v = (v_rom, matra)
                        break
                if matched_v:
                    v_rom, matra = matched_v
                    if v_rom == "a" and i + 1 < n:
                        matra = ""
                    out.append(dev_c + matra)
                    i += len(v_rom)
                else:
                    out.append(dev_c)
            else:
                # Word-final consonant omits halant; mid-word cluster keeps inherent 'a' or halant
                if i == n:
                    out.append(dev_c)
                else:
                    out.append(dev_c)
        else:
            matched_v = None
            for v_rom, v_dev in VOWEL_INIT:
                if low.startswith(v_rom, i):
                    matched_v = (v_rom, v_dev)
                    break
            if matched_v:
                v_rom, v_dev = matched_v
                out.append(v_dev)
                i += len(v_rom)
            else:
                out.append(low[i])
                i += 1
    return lead + "".join(out) + trail


def hinglish_to_pronunciation_text(text):
    """Convert Roman Hinglish sentence to Devanagari for ChatterboxMultilingualTTS(hi)."""
    tokens = text.split()
    return " ".join(roman_word_to_devanagari(t) for t in tokens)


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s).strip()


def split_sentences(text, max_chars=240):
    """Split a paragraph into expressive Chatterbox-sized segments."""
    raw_sents = re.split(r"(?<=[.!?…])\s+", text.strip())
    chunks = []
    buf = ""
    for s in raw_sents:
        if not s:
            continue
        if len(buf) + len(s) + 1 <= max_chars:
            buf = (buf + " " + s).strip()
        else:
            if buf:
                chunks.append(buf)
            if len(s) <= max_chars:
                buf = s
            else:
                # Split long sentence on commas/dashes
                parts = re.split(r"(?<=[,;—])\s+", s)
                sub = ""
                for pt in parts:
                    if len(sub) + len(pt) + 1 <= max_chars:
                        sub = (sub + " " + pt).strip()
                    else:
                        if sub:
                            chunks.append(sub)
                        sub = pt
                buf = sub
    if buf:
        chunks.append(buf)
    return chunks or [text]


def pick_exaggeration_and_prompt(sentence, base_exag):
    """Adjust Chatterbox emotional exaggeration and optional character voice clip."""
    low = sentence.lower()
    exag = base_exag
    if "!" in sentence or sentence.isupper():
        exag = min(0.95, base_exag + 0.25)
    elif "?" in sentence or "..." in sentence or "—" in sentence:
        exag = min(0.85, base_exag + 0.12)

    voice_file = "voices/narrator.wav"
    if any(k in low for k in ["dursley", "vernon", "petunia", "dudley"]) and '"' in sentence:
        if os.path.exists("voices/dursley.wav"):
            voice_file = "voices/dursley.wav"
    elif "dumbledore" in low and os.path.exists("voices/dumbledore.wav"):
        voice_file = "voices/dumbledore.wav"
    elif "mcgonagall" in low and os.path.exists("voices/mcgonagall.wav"):
        voice_file = "voices/mcgonagall.wav"
    elif "hagrid" in low and os.path.exists("voices/hagrid.wav"):
        voice_file = "voices/hagrid.wav"

    return exag, (voice_file if os.path.exists(voice_file) else None)


def save_tensor_wav(path, wav_tensor, sample_rate):
    """Save a float tensor (-1..1) cleanly as 16-bit mono PCM WAV without torchaudio."""
    arr = wav_tensor.detach().cpu().float().squeeze().numpy()
    arr = np.clip(arr, -1.0, 1.0)
    pcm = (arr * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm.tobytes())


def wav_duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def stitch_and_encode(wav_paths, out_mp3, pause_sec=0.28):
    """Concatenate paragraph WAVs and encode compact 64kbps mono MP3."""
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


def main():
    parser = argparse.ArgumentParser(description="Generate expressive Chatterbox audiobook for chapters.")
    parser.add_argument("--chapter", type=int, default=None, help="Single chapter number (1-17)")
    parser.add_argument("--chapters", nargs="+", default=None, help="Chapter numbers/ranges, e.g. 3 4 or 3-17")
    parser.add_argument("--lang", choices=["mine", "en"], default="mine", help="mine (Hinglish) or en (English)")
    parser.add_argument("--exaggeration", type=float, default=0.55, help="Base emotion intensity (0.25-1.0)")
    parser.add_argument("--cfg-weight", type=float, default=0.25, help="Guidance/pace weight (lower = slower/relaxed)")
    parser.add_argument("--max-paras", type=int, default=0, help="Optional cap for quick testing")
    args = parser.parse_args()

    ch_list = []
    if args.chapter is not None:
        ch_list.append(args.chapter)
    if args.chapters:
        for item in args.chapters:
            if "-" in item:
                a, b = map(int, item.split("-", 1))
                ch_list.extend(range(a, b + 1))
            else:
                ch_list.append(int(item))
    ch_list = sorted(set(c for c in ch_list if 1 <= c <= 17))
    if not ch_list:
        print("Error: specify --chapter 2 or --chapters 3-17", file=sys.stderr)
        sys.exit(1)

    if torch is None:
        print(f"Error importing torch: {_TORCH_ERR}", file=sys.stderr)
        sys.exit(1)
    if ChatterboxMultilingualTTS is None and ChatterboxTTS is None:
        print(f"Error importing chatterbox: {_MTL_ERR}", file=sys.stderr)
        sys.exit(1)

    device = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"Loading Chatterbox on {device}...", flush=True)

    use_multilingual = args.lang == "mine" or ChatterboxTTS is None
    if use_multilingual:
        model = ChatterboxMultilingualTTS.from_pretrained(device=device)
    else:
        model = ChatterboxTTS.from_pretrained(device=device)

    for ch_num in ch_list:
        with open(f"chapters/ch{ch_num:02d}.json", encoding="utf-8") as f:
            ch = json.load(f)

        paras = ch["hi_paras"] if args.lang == "mine" else ch["en_paras"]
        if args.max_paras > 0:
            paras = paras[: args.max_paras]

        tmp_dir = f"audio/tmp_cb/ch{ch_num:02d}_{args.lang}"
        os.makedirs(tmp_dir, exist_ok=True)
        os.makedirs("audio", exist_ok=True)

        wav_paths = []
        timings = []
        cursor_sec = 0.0
        pause_sec = 0.34

        print(f"\n=== Chatterbox Chapter {ch_num} ({args.lang}) | cfg_weight={args.cfg_weight} ===", flush=True)
        for p_idx, raw_p in enumerate(paras):
            clean_p = strip_html(raw_p)
            p_wav = f"{tmp_dir}/p_{p_idx:03d}.wav"

            if not os.path.exists(p_wav):
                sents = split_sentences(clean_p)
                sent_wavs = []
                for s in sents:
                    exag, prompt_wav = pick_exaggeration_and_prompt(s, args.exaggeration)
                    spoken = hinglish_to_pronunciation_text(s) if args.lang == "mine" else s
                    kwargs = {"exaggeration": exag, "cfg_weight": args.cfg_weight}
                    if prompt_wav:
                        kwargs["audio_prompt_path"] = prompt_wav
                    if use_multilingual:
                        kwargs["language_id"] = "hi" if args.lang == "mine" else "en"
                    wav_tensor = model.generate(text=spoken, **kwargs)
                    sent_wavs.append(wav_tensor.cpu())

                combined = torch.cat(sent_wavs, dim=-1) if len(sent_wavs) > 1 else sent_wavs[0]
                save_tensor_wav(p_wav, combined, model.sr)

            dur = wav_duration(p_wav)
            wav_paths.append(p_wav)
            timings.append(
                {
                    "paraStart": p_idx,
                    "paraEnd": p_idx,
                    "start": round(cursor_sec, 3),
                    "end": round(cursor_sec + dur, 3),
                    "wordCounts": [len(clean_p.split())],
                }
            )
            cursor_sec += dur + pause_sec
            if (p_idx + 1) % 10 == 0 or p_idx == len(paras) - 1:
                print(f"  Paragraph {p_idx+1}/{len(paras)} ({cursor_sec/60:.1f} min rendered)", flush=True)

        out_mp3 = f"audio/ch{ch_num:02d}_{args.lang}.mp3"
        out_timings = f"audio/ch{ch_num:02d}_{args.lang}_timings.json"
        stitch_and_encode(wav_paths, out_mp3, pause_sec=pause_sec)

        with open(out_timings, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "chapter": ch_num,
                    "lang": args.lang,
                    "engine": "resemble-ai/chatterbox",
                    "duration": round(cursor_sec, 2),
                    "segments": timings,
                },
                f,
                ensure_ascii=False,
            )

        print(f"Done! {out_mp3} ({os.path.getsize(out_mp3)} bytes, {cursor_sec/60:.1f} min) + {out_timings}")


if __name__ == "__main__":
    main()
