import base64
import glob
import json
import os


def img_data_uri(path):
    """Load an image file and encode it as a self-contained JPEG data URI."""
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def build_stream(paras, sketches_map):
    """Interleave comic-style sketch blocks after matching story paragraphs."""
    items = []
    for idx, p in enumerate(paras):
        items.append({"kind": "para", "html": p, "isFirst": idx == 0})
        key_str = str(idx)
        if key_str in sketches_map:
            sk = sketches_map[key_str]
            items.append({"kind": "sketch", "imgKey": sk["img"], "caption": sk["cap"]})
    return items


def main():
    images_b64 = {
        "collection": img_data_uri("assets/cover.jpg"),
        "book1": img_data_uri("assets/book1_cover.jpg"),
    }

    chapter_files = sorted(glob.glob("chapters/ch*.json"))
    chapters_data = []
    ready_nums = set()

    for path in chapter_files:
        with open(path, "r", encoding="utf-8") as f:
            ch = json.load(f)
        ready_nums.add(ch["num"])

        if ch.get("header_art") and os.path.exists(ch["header_art"]):
            images_b64[ch["header_art"]] = img_data_uri(ch["header_art"])

        for sk_map in (ch.get("hi_sketches", {}), ch.get("en_sketches", {})):
            for sk in sk_map.values():
                img_path = sk["img"]
                if img_path not in images_b64 and os.path.exists(img_path):
                    images_b64[img_path] = img_data_uri(img_path)

        chapters_data.append(
            {
                "num": ch["num"],
                "numWord": ch["num_word"],
                "key": f"ch{ch['num']}",
                "hiTitle": ch["hi_title"],
                "enTitle": ch["en_title"],
                "headerArt": ch.get("header_art", ""),
                "mine": build_stream(ch["hi_paras"], ch.get("hi_sketches", {})),
                "en": build_stream(ch["en_paras"], ch.get("en_sketches", {})),
            }
        )

    toc_master = [
        (1, "ONE", "Woh Ladka Jo Zinda Bach Gaya", "The Boy Who Lived"),
        (2, "TWO", "Gayab Hone Wala Sheesha", "The Vanishing Glass"),
        (3, "THREE", "Anjaan Jagah Se Chitthiyan", "The Letters from No One"),
        (4, "FOUR", "Chabiyon Ka Rakhwala", "The Keeper of the Keys"),
        (5, "FIVE", "Choomantar Gali", "Diagon Alley"),
        (6, "SIX", "Platform Nau Aur Teen-Chauthai Ka Safar", "The Journey from Platform Nine and Three-quarters"),
        (7, "SEVEN", "Bolti Topi", "The Sorting Hat"),
        (8, "EIGHT", "Jaadui Kaadhe Ke Master", "The Potions Master"),
        (9, "NINE", "Aadhi Raat Ki Ladai", "The Midnight Duel"),
        (10, "TEN", "Halloween", "Halloween"),
        (11, "ELEVEN", "Quidditch", "Quidditch"),
        (12, "TWELVE", "Armaanon Ka Aaina", "The Mirror of Erised"),
        (13, "THIRTEEN", "Nicolas Flamel", "Nicolas Flamel"),
        (14, "FOURTEEN", "Norbert — Norwegian Ridgeback", "Norbert the Norwegian Ridgeback"),
        (15, "FIFTEEN", "Bhayanak Jungle", "The Forbidden Forest"),
        (16, "SIXTEEN", "Chor Darwaze Ke Paar", "Through the Trapdoor"),
        (17, "SEVENTEEN", "Do Chehron Wala Aadmi", "The Man with Two Faces"),
    ]
    toc_chapters = [
        [num, word, hi, en, (num in ready_nums)] for (num, word, hi, en) in toc_master
    ]

    chapter_options = "\n      ".join(
        f'<option value="ch{ch["num"]}">Baab {ch["num"]}: {ch["hiTitle"]}</option>'
        for ch in chapters_data
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="en" data-theme="paper">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Harry Potter — Illustrated Bilingual Book Reader</title>
  <style>
    :root {{
      --desk-bg: radial-gradient(circle at 50% 35%, #3d2b20 0%, #241811 65%, #160e09 100%);
      --cover-leather: #591614;
      --cover-trim: #b78d46;
      --page-bg: #fbf6eb;
      --page-edge: #e9dec8;
      --text: #241e18;
      --muted: #766959;
      --accent: #7a2117;
      --border: #dfd3bd;
      --panel-border: #3d332a;
      --pill-bg: rgba(24, 16, 12, 0.82);
      --pill-text: #f3ead8;
      --font-size: 16.5px;
      --line-height: 1.66;
    }}
    [data-theme="sepia"] {{
      --desk-bg: radial-gradient(circle at 50% 35%, #3a2d20 0%, #211810 100%);
      --page-bg: #f1e3c7;
      --page-edge: #dccaa4;
      --text: #2b2015;
      --muted: #6e5a42;
      --accent: #6c2411;
      --border: #cfb992;
      --panel-border: #4a3a28;
    }}
    [data-theme="night"] {{
      --desk-bg: radial-gradient(circle at 50% 35%, #181c24 0%, #0d1015 100%);
      --cover-leather: #232732;
      --cover-trim: #8e7343;
      --page-bg: #181b22;
      --page-edge: #242934;
      --text: #dcd7cc;
      --muted: #8f96a3;
      --accent: #d99b52;
      --border: #2b313e;
      --panel-border: #4d5566;
      --pill-bg: rgba(15, 18, 24, 0.92);
    }}

    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      height: 100%;
      overflow: hidden;
      background: var(--desk-bg);
      color: var(--text);
      font-family: "Georgia", "Palatino Linotype", "Book Antiqua", serif;
      user-select: text;
    }}

    .stage {{
      height: 100vh;
      width: 100vw;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 14px 18px 58px;
      position: relative;
    }}

    .book-shell {{
      position: relative;
      width: min(94vw, 1080px);
      height: min(85vh, 720px);
      background: var(--cover-leather);
      border-radius: 10px;
      padding: 10px 14px;
      box-shadow:
        0 26px 65px rgba(0, 0, 0, 0.65),
        0 6px 18px rgba(0, 0, 0, 0.45),
        inset 0 0 0 1px rgba(255, 224, 170, 0.16);
      display: flex;
      transition: background 0.25s ease;
    }}

    .book-pages-wrap {{
      position: relative;
      flex: 1;
      display: flex;
      background: var(--page-bg);
      border-radius: 4px;
      box-shadow:
        -4px 0 0 var(--page-edge),
        -7px 0 0 rgba(0,0,0,0.12),
        4px 0 0 var(--page-edge),
        7px 0 0 rgba(0,0,0,0.12),
        0 4px 14px rgba(0,0,0,0.28);
      overflow: hidden;
    }}

    .book-pages-wrap::after {{
      content: "";
      position: absolute;
      top: 0;
      bottom: 0;
      left: 50%;
      width: 44px;
      transform: translateX(-50%);
      background: linear-gradient(
        90deg,
        rgba(0,0,0,0) 0%,
        rgba(0,0,0,0.06) 35%,
        rgba(0,0,0,0.17) 50%,
        rgba(0,0,0,0.06) 65%,
        rgba(0,0,0,0) 100%
      );
      pointer-events: none;
      z-index: 5;
    }}

    .book-pages-wrap.single-mode::after {{ display: none; }}

    .page-slot {{
      flex: 1;
      height: 100%;
      position: relative;
      display: flex;
      flex-direction: column;
      padding: 24px 38px 20px;
      overflow: hidden;
      background: var(--page-bg);
    }}
    .page-slot.left {{ padding-right: 42px; }}
    .page-slot.right {{ padding-left: 42px; }}

    .book-pages-wrap.flip-next .page-slot {{ animation: pageFlipNext 0.24s ease; }}
    .book-pages-wrap.flip-prev .page-slot {{ animation: pageFlipPrev 0.24s ease; }}
    @keyframes pageFlipNext {{
      0% {{ opacity: 0.55; transform: translateX(8px); }}
      100% {{ opacity: 1; transform: translateX(0); }}
    }}
    @keyframes pageFlipPrev {{
      0% {{ opacity: 0.55; transform: translateX(-8px); }}
      100% {{ opacity: 1; transform: translateX(0); }}
    }}

    .running-head {{
      height: 22px;
      font-size: 10.5px;
      letter-spacing: 0.16em;
      text-transform: uppercase;
      color: var(--muted);
      text-align: center;
      flex-shrink: 0;
      font-family: system-ui, -apple-system, sans-serif;
    }}

    .page-body {{
      flex: 1;
      overflow: hidden;
      font-size: var(--font-size);
      line-height: var(--line-height);
      text-align: justify;
      hyphens: auto;
    }}

    .running-foot {{
      height: 24px;
      display: flex;
      align-items: flex-end;
      justify-content: center;
      font-size: 12px;
      color: var(--muted);
      flex-shrink: 0;
      font-family: system-ui, -apple-system, sans-serif;
    }}

    .turn-zone {{
      position: absolute;
      top: 0;
      bottom: 0;
      width: 46px;
      z-index: 15;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      opacity: 0;
      transition: opacity 0.2s ease, background 0.2s ease;
      color: var(--muted);
      font-size: 26px;
      user-select: none;
    }}
    .turn-zone:hover {{
      opacity: 1;
      background: linear-gradient(90deg, rgba(0,0,0,0.06), transparent);
    }}
    .turn-zone.right {{ right: 0; }}
    .turn-zone.right:hover {{
      background: linear-gradient(-90deg, rgba(0,0,0,0.06), transparent);
    }}
    .turn-zone.left {{ left: 0; }}
    .turn-zone.disabled {{
      pointer-events: none;
      opacity: 0 !important;
    }}

    .story-p {{
      margin: 0 0 0.82em;
      text-indent: 1.4em;
    }}
    .story-p.no-indent,
    .story-p.cont {{
      text-indent: 0;
    }}
    .dropcap::first-letter {{
      float: left;
      font-size: 3.1em;
      line-height: 0.84;
      padding: 4px 8px 0 0;
      color: var(--accent);
      font-weight: 700;
    }}

    .sketch-plate {{
      margin: 10px auto 12px;
      padding: 5px 5px 6px;
      border: 1.5px solid var(--panel-border);
      border-radius: 4px;
      background: rgba(255, 255, 255, 0.35);
      box-shadow: 2px 3px 0 rgba(0, 0, 0, 0.14);
      text-align: center;
      max-width: 96%;
    }}
    [data-theme="night"] .sketch-plate {{
      background: rgba(255, 255, 255, 0.04);
      box-shadow: 2px 3px 0 rgba(0, 0, 0, 0.45);
    }}
    .sketch-img {{
      display: block;
      width: 100%;
      height: 196px;
      object-fit: contain;
      mix-blend-mode: multiply;
      border-radius: 2px;
    }}
    [data-theme="night"] .sketch-img {{
      mix-blend-mode: normal;
      filter: invert(0.88) contrast(1.06);
      opacity: 0.92;
    }}
    .sketch-cap {{
      margin-top: 5px;
      font-size: 11.5px;
      line-height: 1.3;
      font-style: italic;
      color: var(--muted);
      text-align: center;
    }}

    .cover-wrap {{
      height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 12px;
    }}
    .cover-img {{
      max-height: 82%;
      max-width: 92%;
      border-radius: 4px;
      box-shadow: 0 12px 28px rgba(0,0,0,0.35);
      object-fit: contain;
    }}
    .cover-caption {{
      font-size: 13px;
      color: var(--muted);
      font-style: italic;
    }}
    .open-btn {{
      background: var(--accent);
      color: #fff;
      border: none;
      padding: 8px 18px;
      border-radius: 999px;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }}

    .dedication-box {{
      height: 100%;
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: center;
      text-align: center;
      padding: 20px;
    }}
    .dedication-text {{
      font-style: italic;
      font-size: 1.02em;
      line-height: 1.85;
      color: var(--text);
      max-width: 340px;
    }}
    .edition-badge {{
      margin-top: 28px;
      padding: 12px 16px;
      border: 1px solid var(--border);
      border-radius: 8px;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 12.5px;
      line-height: 1.55;
      color: var(--muted);
      text-align: left;
    }}

    .toc-title {{
      text-align: center;
      font-size: 1.25em;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      margin: 2px 0 12px;
      color: var(--accent);
      font-weight: 700;
    }}
    .toc-list {{
      list-style: none;
      padding: 0;
      margin: 0;
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13px;
      line-height: 1.35;
    }}
    .toc-item {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
      padding: 3px 6px;
      border-radius: 4px;
    }}
    .toc-item.ready {{
      cursor: pointer;
      background: rgba(122, 33, 23, 0.08);
      font-weight: 600;
    }}
    .toc-item.ready:hover {{
      background: rgba(122, 33, 23, 0.16);
    }}
    .toc-item.locked {{ opacity: 0.58; }}
    .toc-num {{
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 10.5px;
      letter-spacing: 0.08em;
      color: var(--accent);
      min-width: 76px;
      text-transform: uppercase;
    }}
    .toc-name {{ flex: 1; }}
    .toc-sub {{
      font-style: italic;
      font-size: 11.5px;
      color: var(--muted);
    }}
    .toc-tag {{
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 10px;
      padding: 1px 6px;
      border-radius: 999px;
      border: 1px solid var(--border);
      white-space: nowrap;
    }}
    .toc-item.ready .toc-tag {{
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
    }}

    .ch-opener {{
      text-align: center;
      margin-bottom: 12px;
    }}
    .ch-label {{
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 11px;
      letter-spacing: 0.18em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 6px;
    }}
    .ch-art {{
      width: 132px;
      height: 112px;
      object-fit: contain;
      border-radius: 6px;
      mix-blend-mode: multiply;
      margin: 2px auto 6px;
      display: block;
    }}
    [data-theme="night"] .ch-art {{
      mix-blend-mode: normal;
      filter: invert(0.88) hue-rotate(180deg);
      opacity: 0.92;
    }}
    .ch-title {{
      font-size: 1.24em;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--accent);
      margin: 2px 0;
    }}
    .ch-en-sub {{
      font-style: italic;
      font-size: 0.85em;
      color: var(--muted);
      margin-bottom: 8px;
    }}

    .end-chapter-card {{
      margin-top: 18px;
      padding: 12px;
      border-top: 1px solid var(--border);
      text-align: center;
      font-style: italic;
      color: var(--muted);
      font-size: 0.9em;
    }}

    .dock {{
      position: fixed;
      bottom: 10px;
      left: 50%;
      transform: translateX(-50%);
      background: var(--pill-bg);
      color: var(--pill-text);
      backdrop-filter: blur(10px);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 999px;
      padding: 6px 14px;
      display: flex;
      align-items: center;
      gap: 7px;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 12.5px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
      z-index: 40;
      max-width: 97vw;
      overflow-x: auto;
    }}
    .dock button {{
      background: transparent;
      color: var(--pill-text);
      border: 1px solid rgba(255, 255, 255, 0.16);
      border-radius: 999px;
      padding: 3px 9px;
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
      font-family: inherit;
    }}
    .dock button:hover {{ background: rgba(255, 255, 255, 0.14); }}
    .dock button.active {{
      background: var(--cover-trim);
      color: #1a120b;
      border-color: var(--cover-trim);
      font-weight: 600;
    }}
    .dock select {{
      background: rgba(255, 255, 255, 0.08);
      color: var(--pill-text);
      border: 1px solid rgba(255, 255, 255, 0.16);
      border-radius: 999px;
      padding: 3px 10px;
      font-size: 12px;
      font-family: inherit;
      cursor: pointer;
      max-width: 175px;
    }}
    .dock select option {{
      background: #1d1612;
      color: #f3ead8;
    }}
    .dock-sep {{
      width: 1px;
      height: 16px;
      background: rgba(255, 255, 255, 0.18);
      flex-shrink: 0;
    }}
    .page-status {{
      min-width: 78px;
      text-align: center;
      font-variant-numeric: tabular-nums;
      opacity: 0.9;
      white-space: nowrap;
    }}

    .modal-backdrop {{
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.62);
      display: none;
      align-items: center;
      justify-content: center;
      z-index: 90;
      padding: 16px;
    }}
    .modal-backdrop.open {{ display: flex; }}
    .modal-card {{
      background: var(--page-bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 12px;
      max-width: 520px;
      width: 100%;
      padding: 22px 24px;
      box-shadow: 0 20px 50px rgba(0,0,0,0.5);
      font-family: system-ui, -apple-system, sans-serif;
    }}
    .modal-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }}
    .modal-head h3 {{ margin: 0; color: var(--accent); font-size: 17px; }}
    .modal-close {{
      background: transparent;
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 6px;
      padding: 3px 10px;
      cursor: pointer;
    }}
    .gloss-table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
    .gloss-table td {{ padding: 7px 6px; border-bottom: 1px solid var(--border); }}
    .gloss-table td:first-child {{ font-weight: 700; color: var(--accent); width: 44%; }}

    #measure-sandbox {{
      position: fixed;
      visibility: hidden;
      pointer-events: none;
      left: -9999px;
      top: 0;
      padding: 0;
      font-family: "Georgia", "Palatino Linotype", "Book Antiqua", serif;
      font-size: var(--font-size);
      line-height: var(--line-height);
      text-align: justify;
      hyphens: auto;
    }}

    @media (max-width: 860px) {{
      .stage {{ padding: 6px 6px 56px; }}
      .book-shell {{ width: 98vw; height: 88vh; padding: 6px; }}
      .page-slot {{ padding: 18px 20px 14px !important; }}
      .turn-zone {{ width: 34px; }}
      .sketch-img {{ height: 172px; }}
    }}
  </style>
</head>
<body>
  <div class="stage">
    <div class="book-shell">
      <div class="book-pages-wrap" id="bookWrap">
        <div class="turn-zone left" id="zonePrev" onclick="prevPage()" title="Previous Page (←)">&#8249;</div>
        <div class="page-slot left" id="slotLeft"></div>
        <div class="page-slot right" id="slotRight"></div>
        <div class="turn-zone right" id="zoneNext" onclick="nextPage()" title="Next Page (→)">&#8250;</div>
      </div>
    </div>
  </div>

  <div class="dock">
    <button onclick="prevPage()" title="Previous Page">&larr;</button>
    <span class="page-status" id="pageStatus">Page 1</span>
    <button onclick="nextPage()" title="Next Page">&rarr;</button>
    <div class="dock-sep"></div>
    <button id="lang-mine" class="active" onclick="setLanguage('mine')" title="70% Hindi, 20% Urdu, 10% English">Mine (70/20/10)</button>
    <button id="lang-en" onclick="setLanguage('en')" title="Original J.K. Rowling English">English</button>
    <div class="dock-sep"></div>
    <button onclick="goToKey('cover')">Cover</button>
    <button onclick="goToKey('toc')">Contents</button>
    <select id="chapterJump" onchange="if(this.value){{goToKey(this.value);this.selectedIndex=0;}}" title="Jump to chapter">
      <option value="">Chapters (1–{len(chapters_data)})</option>
      {chapter_options}
    </select>
    <button onclick="toggleGlossary()">Glossary</button>
    <div class="dock-sep"></div>
    <button onclick="changeFont(-1)">A-</button>
    <button onclick="changeFont(1)">A+</button>
    <button id="t-paper" class="active" onclick="setTheme('paper')">Paper</button>
    <button id="t-sepia" onclick="setTheme('sepia')">Sepia</button>
    <button id="t-night" onclick="setTheme('night')">Night</button>
  </div>

  <div class="modal-backdrop" id="glossaryModal" onclick="if(event.target===this)toggleGlossary()">
    <div class="modal-card">
      <div class="modal-head">
        <h3>Hindi Movie-Dub Shabd-Kosh (Glossary)</h3>
        <button class="modal-close" onclick="toggleGlossary()">Close</button>
      </div>
      <table class="gloss-table">
        <tr><td>Maglu</td><td>Muggle (aam gair-jaadugar insaan)</td></tr>
        <tr><td>Anisht Dev</td><td>Lord Voldemort</td></tr>
        <tr><td>Tum-Jaante-Ho-Kaun</td><td>You-Know-Who</td></tr>
        <tr><td>Bujhao-Yantra</td><td>Put-Outer / Deluminator</td></tr>
        <tr><td>Garuddwar</td><td>Gryffindor <em>(aage ke chapters)</em></td></tr>
        <tr><td>Cheelghaat</td><td>Ravenclaw <em>(aage ke chapters)</em></td></tr>
        <tr><td>Naagshakti</td><td>Slytherin <em>(aage ke chapters)</em></td></tr>
        <tr><td>Mehnatkash</td><td>Hufflepuff <em>(aage ke chapters)</em></td></tr>
        <tr><td>Choomantar Gali</td><td>Diagon Alley <em>(Chapter 5)</em></td></tr>
        <tr><td>Bolti Topi</td><td>The Sorting Hat <em>(Chapter 7)</em></td></tr>
      </table>
    </div>
  </div>

  <div id="measure-sandbox"></div>

  <script>
    const IMAGES = {json.dumps(images_b64)};
    const CHAPTERS = {json.dumps(chapters_data, ensure_ascii=False)};
    const TOC = {json.dumps(toc_chapters, ensure_ascii=False)};

    let pages = [];
    let spreadIdx = 0;
    let isSingle = false;
    let fontSize = Number(localStorage.getItem('hp_font') || 16.5);
    let currentTheme = localStorage.getItem('hp_theme') || 'paper';
    let currentLang = localStorage.getItem('hp_lang') || 'mine';

    function isMobileSingle() {{
      return window.innerWidth <= 860;
    }}

    function applyFont() {{
      document.documentElement.style.setProperty('--font-size', fontSize + 'px');
      localStorage.setItem('hp_font', fontSize);
    }}

    function setTheme(theme) {{
      currentTheme = theme;
      document.documentElement.setAttribute('data-theme', theme);
      localStorage.setItem('hp_theme', theme);
      ['paper', 'sepia', 'night'].forEach(t => {{
        document.getElementById('t-' + t).classList.toggle('active', t === theme);
      }});
    }}

    function setLanguage(lang) {{
      if (lang === currentLang && pages.length > 0) return;
      const oldPct = pages.length > 1 ? spreadIdx / (pages.length - 1) : 0;
      currentLang = lang;
      localStorage.setItem('hp_lang', lang);
      document.getElementById('lang-mine').classList.toggle('active', lang === 'mine');
      document.getElementById('lang-en').classList.toggle('active', lang === 'en');
      buildBook();
      spreadIdx = Math.round(oldPct * Math.max(0, pages.length - 1));
      renderSpread('flip-next');
    }}

    function buildTocHtml(startIdx, endIdx) {{
      const isEn = currentLang === 'en';
      const items = TOC.slice(startIdx, endIdx).map(([num, word, hi, en, ready]) => {{
        const cls = ready ? 'toc-item ready' : 'toc-item locked';
        const click = ready ? `onclick="goToKey('ch${{num}}')"` : '';
        const tag = ready ? 'Read' : 'Soon';
        const label = isEn ? en : `${{hi}} <span class="toc-sub">(${{en}})</span>`;
        const prefix = isEn ? `Chapter ${{word}}` : `Baab ${{word}}`;
        return `<li class="${{cls}}" ${{click}}>
          <span class="toc-num">${{prefix}}</span>
          <span class="toc-name">${{label}}</span>
          <span class="toc-tag">${{tag}}</span>
        </li>`;
      }}).join('');
      return `<ul class="toc-list">${{items}}</ul>`;
    }}

    function measureFit(box, innerHtml, maxH) {{
      box.innerHTML = innerHtml;
      return box.scrollHeight <= maxH;
    }}

    function sketchBlockHtml(item) {{
      return `<figure class="sketch-plate">
        <img class="sketch-img" src="${{IMAGES[item.imgKey]}}" alt="${{item.caption}}" />
        <figcaption class="sketch-cap">${{item.caption}}</figcaption>
      </figure>`;
    }}

    function paginateChapter(ch, pageW, pageH, pageNumStart) {{
      const isEn = currentLang === 'en';
      const items = ch[currentLang].map(x => ({{ ...x }}));
      const box = document.getElementById('measure-sandbox');
      box.style.width = pageW + 'px';

      const artTag = ch.headerArt && IMAGES[ch.headerArt]
        ? `<img class="ch-art" src="${{IMAGES[ch.headerArt]}}" alt="Chapter ${{ch.num}} illustration" />`
        : '';

      const openerHeader = isEn ? `
        <div class="ch-opener">
          <div class="ch-label">Chapter ${{ch.numWord}}</div>
          ${{artTag}}
          <div class="ch-title">${{ch.enTitle}}</div>
          <div class="ch-en-sub">Original English Edition</div>
        </div>
      ` : `
        <div class="ch-opener">
          <div class="ch-label">Baab ${{ch.numWord}}</div>
          ${{artTag}}
          <div class="ch-title">${{ch.hiTitle}}</div>
          <div class="ch-en-sub">${{ch.enTitle}}</div>
        </div>
      `;

      const renderChunks = (chunks, includeHeader) => {{
        const header = includeHeader ? openerHeader : '';
        return header + chunks.map(c => c.raw ? c.raw : `<p class="${{c.cls}}">${{c.html}}</p>`).join('');
      }};

      const chPages = [];
      let currentChunks = [];
      let isFirstPage = true;
      let i = 0;

      while (i < items.length) {{
        const item = items[i];

        if (item.kind === 'sketch') {{
          const sChunk = {{ raw: sketchBlockHtml(item) }};
          const candidate = [...currentChunks, sChunk];
          if (measureFit(box, renderChunks(candidate, isFirstPage), pageH)) {{
            currentChunks = candidate;
            i++;
          }} else {{
            if (currentChunks.length === 0) {{
              currentChunks = candidate;
              i++;
            }}
            chPages.push({{
              key: isFirstPage ? ch.key : null,
              head: isFirstPage ? '' : null,
              html: renderChunks(currentChunks, isFirstPage)
            }});
            isFirstPage = false;
            currentChunks = [];
          }}
          continue;
        }}

        const pHtml = item.html;
        const cls = item.isFirst ? 'story-p no-indent dropcap' : (item.cont ? 'story-p cont' : 'story-p');
        const candidate = [...currentChunks, {{ cls, html: pHtml }}];

        if (measureFit(box, renderChunks(candidate, isFirstPage), pageH)) {{
          currentChunks = candidate;
          i++;
        }} else {{
          const tokens = pHtml.match(/(<em>.*?<\\/em>|\\S+)/g) || [pHtml];
          let lo = 1, hi = tokens.length, best = 0;
          while (lo <= hi) {{
            const mid = Math.floor((lo + hi) / 2);
            const partHtml = tokens.slice(0, mid).join(' ');
            const testChunks = [...currentChunks, {{ cls, html: partHtml }}];
            if (measureFit(box, renderChunks(testChunks, isFirstPage), pageH)) {{
              best = mid;
              lo = mid + 1;
            }} else {{
              hi = mid - 1;
            }}
          }}

          if (best >= 8 && best < tokens.length) {{
            const headPart = tokens.slice(0, best).join(' ');
            const tailPart = tokens.slice(best).join(' ');
            currentChunks.push({{ cls, html: headPart }});
            chPages.push({{
              key: isFirstPage ? ch.key : null,
              head: isFirstPage ? '' : null,
              html: renderChunks(currentChunks, isFirstPage)
            }});
            isFirstPage = false;
            currentChunks = [];
            items[i] = {{ kind: 'para', html: tailPart, isFirst: false, cont: true }};
          }} else {{
            if (currentChunks.length === 0) {{
              currentChunks.push({{ cls, html: pHtml }});
              i++;
            }}
            chPages.push({{
              key: isFirstPage ? ch.key : null,
              head: isFirstPage ? '' : null,
              html: renderChunks(currentChunks, isFirstPage)
            }});
            isFirstPage = false;
            currentChunks = [];
          }}
        }}
      }}

      if (currentChunks.length > 0) {{
        const endLabel = isEn
          ? `~ End of Chapter ${{ch.numWord}} ~`
          : `~ Baab ${{ch.num}} Mukammal (End of Chapter ${{ch.num}}) ~`;
        const endHtml = renderChunks(currentChunks, isFirstPage) +
          `<div class="end-chapter-card">${{endLabel}}</div>`;
        chPages.push({{
          key: isFirstPage ? ch.key : null,
          head: null,
          html: endHtml
        }});
      }}

      const bookHeader = isEn ? "Harry Potter and the Sorcerer's Stone" : 'Harry Potter aur Jaadui Patthar';
      const chHeader = isEn
        ? `Chapter ${{ch.num}}: ${{ch.enTitle}}`
        : `Baab ${{ch.num}}: ${{ch.hiTitle}}`;

      return chPages.map((sp, idx) => ({{
        ...sp,
        head: sp.head !== null ? sp.head : ((pageNumStart + idx) % 2 === 0 ? bookHeader : chHeader),
        num: String(pageNumStart + idx)
      }}));
    }}

    function buildBook() {{
      const isEn = currentLang === 'en';
      isSingle = isMobileSingle();
      const wrap = document.getElementById('bookWrap');
      wrap.classList.toggle('single-mode', isSingle);
      const slotLeft = document.getElementById('slotLeft');
      const slotRight = document.getElementById('slotRight');
      slotRight.style.display = isSingle ? 'none' : 'flex';

      slotLeft.innerHTML = `<div class="running-head">&nbsp;</div><div class="page-body" id="probeBody"></div><div class="running-foot">&nbsp;</div>`;
      const probe = document.getElementById('probeBody');
      const pageW = Math.max(220, probe.clientWidth - 2);
      const pageH = Math.max(240, probe.clientHeight - 4);

      const frontPages = [
        {{
          key: 'cover',
          head: '',
          num: '',
          html: `<div class="cover-wrap">
            <img class="cover-img" src="${{IMAGES.collection}}" alt="Harry Potter Complete Collection" />
            <div class="cover-caption">${{isEn ? 'Illustrated Edition &bull; English' : 'Illustrated Edition &bull; Roman Hindi-Urdu-English'}}</div>
          </div>`
        }},
        {{
          key: 'book1cover',
          head: '',
          num: '',
          html: `<div class="cover-wrap">
            <img class="cover-img" src="${{IMAGES.book1}}" alt="Harry Potter and the Sorcerer's Stone" />
            <button class="open-btn" onclick="goToKey('toc')">Open Contents &rarr;</button>
          </div>`
        }},
        {{
          key: 'dedication',
          head: '',
          num: 'i',
          html: isEn ? `<div class="dedication-box">
            <div class="dedication-text">
              For Jessica, who loves stories,<br/>
              for Anne, who loved them too;<br/>
              and for Di, who heard this one first.
            </div>
            <div class="edition-badge">
              <strong>Illustrated Comic-Storybook Edition</strong><br/>
              &bull; Original English text from Harry Potter Book 1<br/>
              &bull; ${{CHAPTERS.length}} chapter(s) ready with custom pen-and-ink sketches<br/>
              &bull; Switch anytime between <em>Mine (70/20/10)</em> and <em>English</em> below
            </div>
          </div>` : `<div class="dedication-box">
            <div class="dedication-text">
              Jessica ke liye, jinhein kahaniyan pasand hain,<br/>
              Anne ke liye, jinhein woh bhi pasand thin;<br/>
              aur Di ke liye, jinhonne yeh kahani sabse pehle suni.
            </div>
            <div class="edition-badge">
              <strong>Illustrated Comic-Storybook Edition</strong><br/>
              &bull; ~70% Hindi &bull; ~20% Urdu &bull; ~10% English<br/>
              &bull; Movie-Dub terms (<em>Maglu, Anisht Dev, Garuddwar, Cheelghaat...</em>)<br/>
              &bull; ${{CHAPTERS.length}} chapter(s) ready with custom pen-and-ink sketches
            </div>
          </div>`
        }},
        {{
          key: 'toc',
          head: isEn ? "Harry Potter and the Sorcerer's Stone" : 'Harry Potter aur Jaadui Patthar',
          num: 'ii',
          html: `<div class="toc-title">${{isEn ? 'Contents' : 'Contents (Vishay-Suchi)'}}</div>` + buildTocHtml(0, 9)
        }},
        {{
          key: 'toc2',
          head: 'Book 1 &bull; Chapters 10–17',
          num: 'iii',
          html: `<div class="toc-title">Contents (Continued)</div>` + buildTocHtml(9, 17)
        }}
      ];

      let allStoryPages = [];
      let pageCounter = 1;
      for (const ch of CHAPTERS) {{
        const chPages = paginateChapter(ch, pageW, pageH, pageCounter);
        allStoryPages.push(...chPages);
        pageCounter += chPages.length;
      }}

      pages = [...frontPages, ...allStoryPages];
      renderSpread();
    }}

    function renderSpread(anim) {{
      const wrap = document.getElementById('bookWrap');
      wrap.classList.remove('flip-next', 'flip-prev');
      if (anim) {{
        void wrap.offsetWidth;
        wrap.classList.add(anim);
      }}

      const slotLeft = document.getElementById('slotLeft');
      const slotRight = document.getElementById('slotRight');

      if (isSingle) {{
        spreadIdx = Math.max(0, Math.min(pages.length - 1, spreadIdx));
        const p = pages[spreadIdx];
        slotLeft.innerHTML = `
          <div class="running-head">${{p.head}}</div>
          <div class="page-body">${{p.html}}</div>
          <div class="running-foot">${{p.num}}</div>
        `;
        document.getElementById('pageStatus').textContent = `${{spreadIdx + 1}} / ${{pages.length}}`;
        document.getElementById('zonePrev').classList.toggle('disabled', spreadIdx === 0);
        document.getElementById('zoneNext').classList.toggle('disabled', spreadIdx >= pages.length - 1);
      }} else {{
        spreadIdx = Math.max(0, Math.min(pages.length - 1, spreadIdx - (spreadIdx % 2)));
        const pL = pages[spreadIdx];
        const pR = pages[spreadIdx + 1] || {{ head: '', html: '', num: '' }};
        slotLeft.innerHTML = `
          <div class="running-head">${{pL.head}}</div>
          <div class="page-body">${{pL.html}}</div>
          <div class="running-foot">${{pL.num}}</div>
        `;
        slotRight.innerHTML = `
          <div class="running-head">${{pR.head}}</div>
          <div class="page-body">${{pR.html}}</div>
          <div class="running-foot">${{pR.num}}</div>
        `;
        const rightNum = (spreadIdx + 1 < pages.length) ? spreadIdx + 2 : spreadIdx + 1;
        document.getElementById('pageStatus').textContent = `${{spreadIdx + 1}}–${{rightNum}} / ${{pages.length}}`;
        document.getElementById('zonePrev').classList.toggle('disabled', spreadIdx === 0);
        document.getElementById('zoneNext').classList.toggle('disabled', spreadIdx + 2 >= pages.length);
      }}

      localStorage.setItem('hp_page_idx', spreadIdx);
    }}

    function nextPage() {{
      const step = isSingle ? 1 : 2;
      if (spreadIdx + step < pages.length) {{
        spreadIdx += step;
        renderSpread('flip-next');
      }}
    }}

    function prevPage() {{
      const step = isSingle ? 1 : 2;
      if (spreadIdx - step >= 0) {{
        spreadIdx -= step;
        renderSpread('flip-prev');
      }}
    }}

    function goToKey(key) {{
      const idx = pages.findIndex(p => p.key === key);
      if (idx !== -1) {{
        spreadIdx = isSingle ? idx : idx - (idx % 2);
        renderSpread('flip-next');
      }}
    }}

    function changeFont(delta) {{
      const oldPct = spreadIdx / Math.max(1, pages.length - 1);
      fontSize = Math.min(22, Math.max(13, fontSize + delta));
      applyFont();
      buildBook();
      spreadIdx = Math.round(oldPct * Math.max(0, pages.length - 1));
      renderSpread();
    }}

    function toggleGlossary() {{
      document.getElementById('glossaryModal').classList.toggle('open');
    }}

    document.addEventListener('keydown', (e) => {{
      if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') {{
        if (!document.getElementById('glossaryModal').classList.contains('open')) {{
          e.preventDefault();
          nextPage();
        }}
      }} else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{
        e.preventDefault();
        prevPage();
      }} else if (e.key === 'Escape') {{
        document.getElementById('glossaryModal').classList.remove('open');
      }}
    }});

    let touchStartX = 0;
    document.getElementById('bookWrap').addEventListener('touchstart', (e) => {{
      touchStartX = e.changedTouches[0].screenX;
    }}, {{ passive: true }});
    document.getElementById('bookWrap').addEventListener('touchend', (e) => {{
      const dx = e.changedTouches[0].screenX - touchStartX;
      if (dx < -45) nextPage();
      else if (dx > 45) prevPage();
    }}, {{ passive: true }});

    let resizeTimer;
    window.addEventListener('resize', () => {{
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {{
        const oldPct = spreadIdx / Math.max(1, pages.length - 1);
        buildBook();
        spreadIdx = Math.round(oldPct * Math.max(0, pages.length - 1));
        renderSpread();
      }}, 150);
    }});

    applyFont();
    setTheme(currentTheme);
    document.getElementById('lang-mine').classList.toggle('active', currentLang === 'mine');
    document.getElementById('lang-en').classList.toggle('active', currentLang === 'en');
    const savedPage = Number(localStorage.getItem('hp_page_idx') || 0);
    buildBook();
    spreadIdx = Math.min(savedPage, Math.max(0, pages.length - 1));
    renderSpread();
  </script>
</body>
</html>
"""

    for out_name in ("HarryPotter_Book1_Reader.html", "Book1_Chapter1_Hinglish_Urdu.html"):
        with open(out_name, "w", encoding="utf-8") as f:
            f.write(html_doc)

    print(
        f"Built multi-chapter reader ({len(chapters_data)} chapters):",
        len(html_doc.encode("utf-8")),
        "bytes",
    )


if __name__ == "__main__":
    main()
