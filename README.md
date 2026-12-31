# Harry Potter — Illustrated Bilingual Book Reader (PWA)

An installable Progressive Web App (**Web APK**) and TypeScript open-book reader for **Book 1 (*Harry Potter and the Sorcerer's Stone / Harry Potter aur Jaadui Patthar*)** featuring:

- **Two Languages:** Switch anytime between **Mine (`70% Hindi / 20% Urdu / 10% English` + Hindi movie-dub terms)** and **Original English** across all **17 chapters**.
- **Finger-Tip Reading Guide:** Nostalgic animated fingertip pointer that glides word-by-word at adjustable speeds, follows touch/drag on screen, lets you tap any word to jump, and turns pages automatically.
- **Realistic Open-Book Layout:** Two-page hardcover spread on desktop, full-screen book page on mobile, Paper / Sepia / Night themes, font sizing, and custom monochrome comic-storybook sketches.
- **Offline Web APK Support:** Install directly from Chrome/Edge/Safari on Android, iOS, or desktop via GitHub Pages.

## Local Development

```bash
npm install
npm run build
```

## Publishing as a Web APK on GitHub Pages

1. Push to `main`.
2. In GitHub **Settings → Pages**, set **Source** to **Deploy from a branch** (`main`, `/ (root)`).
3. Open `https://adil-26.github.io/HarryPotter/` on your phone or desktop and tap **Install App**!

## Free Open-Source Audiobook Generation (Resemble AI Chatterbox)

Because [resemble-ai/chatterbox](https://github.com/resemble-ai/chatterbox) runs best on an NVIDIA GPU, use the included **`Chatterbox_Colab_Audiobook.ipynb`** on **Google Colab (free T4 GPU)**—or run locally if you have CUDA:

```bash
pip install chatterbox-tts torchaudio imageio-ffmpeg
python generate_chatterbox_audio.py --chapter 2 --lang mine
```

Optional: drop 5–15s reference WAV clips in `voices/` (`narrator.wav`, `dursley.wav`, `dumbledore.wav`, `mcgonagall.wav`, `hagrid.wav`) for custom character voice cloning. Output files (`audio/chXX_*.mp3` and `*_timings.json`) automatically sync with the Web APK's **`🎧 Listen` + `👆 Finger`** guide!
