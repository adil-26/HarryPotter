"use strict";
const TOC_META = [
    [1, 'ONE', 'Woh Ladka Jo Zinda Bach Gaya', 'The Boy Who Lived'],
    [2, 'TWO', 'Gayab Hone Wala Sheesha', 'The Vanishing Glass'],
    [3, 'THREE', 'Anjaan Jagah Se Chitthiyan', 'The Letters from No One'],
    [4, 'FOUR', 'Chabiyon Ka Rakhwala', 'The Keeper of the Keys'],
    [5, 'FIVE', 'Choomantar Gali', 'Diagon Alley'],
    [6, 'SIX', 'Platform Nau Aur Teen-Chauthai Ka Safar', 'The Journey from Platform Nine and Three-quarters'],
    [7, 'SEVEN', 'Bolti Topi', 'The Sorting Hat'],
    [8, 'EIGHT', 'Jaadui Kaadhe Ke Master', 'The Potions Master'],
    [9, 'NINE', 'Aadhi Raat Ki Ladai', 'The Midnight Duel'],
    [10, 'TEN', 'Halloween', 'Halloween'],
    [11, 'ELEVEN', 'Quidditch', 'Quidditch'],
    [12, 'TWELVE', 'Armaanon Ka Aaina', 'The Mirror of Erised'],
    [13, 'THIRTEEN', 'Nicolas Flamel', 'Nicolas Flamel'],
    [14, 'FOURTEEN', 'Norbert — Norwegian Ridgeback', 'Norbert the Norwegian Ridgeback'],
    [15, 'FIFTEEN', 'Bhayanak Jungle', 'The Forbidden Forest'],
    [16, 'SIXTEEN', 'Chor Darwaze Ke Paar', 'Through the Trapdoor'],
    [17, 'SEVENTEEN', 'Do Chehron Wala Aadmi', 'The Man with Two Faces'],
];
const TOUCH_LOOKAHEAD_PX = 58;
const AUDIO_RATES = [0.85, 1.0, 1.15, 1.3];
class BookReaderApp {
    constructor() {
        this.chapters = [];
        this.pages = [];
        this.spreadIdx = 0;
        this.isSingle = false;
        this.fontSize = Number(localStorage.getItem('hp_font') || 16.5);
        this.currentTheme = localStorage.getItem('hp_theme') || 'paper';
        this.currentLang = localStorage.getItem('hp_lang') || 'mine';
        // Finger-Tip Guide state
        this.fingerEnabled = false;
        this.fingerPlaying = false;
        this.wpm = Number(localStorage.getItem('hp_wpm') || 180);
        this.activeWordIdx = 0;
        this.wordSpans = [];
        this.playTimer = null;
        this.deferredInstall = null;
        // Audiobook Player state
        this.appMode = 'read';
        this.audioOpen = false;
        this.audioPlaying = false;
        this.audioEl = new Audio();
        this.audioTimings = null;
        this.audioManifest = { mine: [1, 2, 3, 4, 5], en: [] };
        this.loadedAudioKey = '';
        this.audioChNum = 1;
        this.audioRateIdx = 1;
        this.audioRafId = null;
        this.lastSpeakerKey = '';
        this.lastSavedAudioSec = -10;
        this.bookWrap = document.getElementById('bookWrap');
        this.slotLeft = document.getElementById('slotLeft');
        this.slotRight = document.getElementById('slotRight');
        this.zonePrev = document.getElementById('zonePrev');
        this.zoneNext = document.getElementById('zoneNext');
        this.pageStatus = document.getElementById('pageStatus');
        this.fingerCursor = document.getElementById('fingerCursor');
        this.fingerBar = document.getElementById('fingerBar');
        this.fingerPlayBtn = document.getElementById('fingerPlayBtn');
        this.fingerSpeedSlider = document.getElementById('fingerSpeedSlider');
        this.fingerSpeedLabel = document.getElementById('fingerSpeedLabel');
        this.btnFinger = document.getElementById('btnFinger');
        this.btnListen = document.getElementById('btnListen');
        this.audioBar = document.getElementById('audioBar');
        this.audioPlayBtn = document.getElementById('audioPlayBtn');
        this.audioSeek = document.getElementById('audioSeek');
        this.audioTime = document.getElementById('audioTime');
        this.audioRateBtn = document.getElementById('audioRateBtn');
        this.audioBadge = document.getElementById('audioBadge');
        this.audioSpeakerBadge = document.getElementById('audioSpeakerBadge');
        // Top mode tabs & Audio-Only View elements
        this.tabRead = document.getElementById('tabRead');
        this.tabAudio = document.getElementById('tabAudio');
        this.readStage = document.getElementById('readStage');
        this.audioOnlyView = document.getElementById('audioOnlyView');
        this.mainDock = document.getElementById('mainDock');
        this.topChLabel = document.getElementById('topChLabel');
        this.aoArt = document.getElementById('aoArt');
        this.aoChKicker = document.getElementById('aoChKicker');
        this.aoTitle = document.getElementById('aoTitle');
        this.aoSub = document.getElementById('aoSub');
        this.aoSpeakerCard = document.getElementById('aoSpeakerCard');
        this.aoSpeakerText = document.getElementById('aoSpeakerText');
        this.aoNotice = document.getElementById('aoNotice');
        this.aoCurTime = document.getElementById('aoCurTime');
        this.aoDurTime = document.getElementById('aoDurTime');
        this.aoSeek = document.getElementById('aoSeek');
        this.aoPlayBtn = document.getElementById('aoPlayBtn');
        this.aoRateBtn = document.getElementById('aoRateBtn');
        this.aoChapterList = document.getElementById('aoChapterList');
        this.aoReadyCount = document.getElementById('aoReadyCount');
        this.applyFont();
        this.setTheme(this.currentTheme);
        this.syncLangButtons();
        this.syncSpeedUi();
        this.bindEvents();
        this.registerServiceWorker();
        void this.loadBook();
    }
    async loadBook() {
        try {
            const resp = await fetch('./data/book1.json');
            if (!resp.ok)
                throw new Error(`HTTP ${resp.status}`);
            const payload = (await resp.json());
            this.chapters = payload.chapters;
            try {
                const mResp = await fetch('./audio/manifest.json');
                if (mResp.ok) {
                    this.audioManifest = (await mResp.json());
                }
            }
            catch {
                /* ignore optional audio manifest */
            }
            this.populateChapterGrid();
            const savedPage = Number(localStorage.getItem('hp_page_idx') || 0);
            this.buildBook();
            this.spreadIdx = Math.min(savedPage, Math.max(0, this.pages.length - 1));
            this.renderSpread();
            this.audioChNum = this.currentChapterNum();
            this.renderAudioOnlyMeta(this.audioChNum);
            this.renderAudioChapterList();
        }
        catch (err) {
            this.slotLeft.innerHTML = `<div class="loading-screen">Could not load book data.<br/>${String(err)}</div>`;
        }
    }
    registerServiceWorker() {
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.register('./sw.js').catch(() => {
                /* ignore */
            });
        }
    }
    populateChapterGrid() {
        const grid = document.getElementById('chapterGrid');
        if (!grid)
            return;
        const readyAudio = new Set(this.audioManifest.mine || []);
        grid.innerHTML = this.chapters
            .map((ch) => {
            const audioTag = readyAudio.has(ch.num) ? ' &#127911;' : '';
            return `<button class="ch-chip" data-jump="${ch.key}"><strong>Baab ${ch.num}${audioTag}</strong><br/>${this.currentLang === 'en' ? ch.enTitle : ch.hiTitle}</button>`;
        })
            .join('');
        grid.querySelectorAll('[data-jump]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const key = btn.dataset.jump;
                if (key) {
                    this.closeModals();
                    this.goToKey(key);
                }
            });
        });
    }
    bindEvents() {
        document.getElementById('btnPrev')?.addEventListener('click', () => this.prevPage());
        document.getElementById('btnNext')?.addEventListener('click', () => this.nextPage());
        this.zonePrev.addEventListener('click', () => this.prevPage());
        this.zoneNext.addEventListener('click', () => this.nextPage());
        document.getElementById('langMine')?.addEventListener('click', () => this.setLanguage('mine'));
        document.getElementById('langEn')?.addEventListener('click', () => this.setLanguage('en'));
        document.getElementById('btnCover')?.addEventListener('click', () => this.goToKey('cover'));
        document.getElementById('btnToc')?.addEventListener('click', () => this.goToKey('toc'));
        document.getElementById('btnGloss')?.addEventListener('click', () => this.openModal('glossaryModal'));
        document.getElementById('btnMenu')?.addEventListener('click', () => this.openModal('menuModal'));
        document.getElementById('btnCloseMenu')?.addEventListener('click', () => this.closeModals());
        document.getElementById('btnCloseGlossary')?.addEventListener('click', () => this.closeModals());
        document.getElementById('menuModal')?.addEventListener('click', (e) => {
            if (e.target === e.currentTarget)
                this.closeModals();
        });
        document.getElementById('glossaryModal')?.addEventListener('click', (e) => {
            if (e.target === e.currentTarget)
                this.closeModals();
        });
        document.getElementById('mFontDown')?.addEventListener('click', () => this.changeFont(-1));
        document.getElementById('mFontUp')?.addEventListener('click', () => this.changeFont(1));
        document.getElementById('mPaper')?.addEventListener('click', () => this.setTheme('paper'));
        document.getElementById('mSepia')?.addEventListener('click', () => this.setTheme('sepia'));
        document.getElementById('mNight')?.addEventListener('click', () => this.setTheme('night'));
        document.getElementById('mCover')?.addEventListener('click', () => {
            this.closeModals();
            this.goToKey('cover');
        });
        document.getElementById('mToc')?.addEventListener('click', () => {
            this.closeModals();
            this.goToKey('toc');
        });
        document.getElementById('mGlossary')?.addEventListener('click', () => {
            this.closeModals();
            this.openModal('glossaryModal');
        });
        // Finger-Tip Guide controls
        this.btnFinger.addEventListener('click', () => this.toggleFingerMode());
        this.fingerPlayBtn.addEventListener('click', () => this.toggleAutoPlay());
        this.fingerSpeedSlider.addEventListener('input', () => this.updateSpeedFromSlider());
        document.getElementById('fingerResetBtn')?.addEventListener('click', () => {
            this.stopAutoPlay();
            this.setActiveWord(0);
        });
        // Top mode tabs & Quick Theme toggle
        this.tabRead?.addEventListener('click', () => this.switchMode('read'));
        this.tabAudio?.addEventListener('click', () => this.switchMode('audio'));
        document.getElementById('btnQuickTheme')?.addEventListener('click', () => {
            const order = ['paper', 'sepia', 'night'];
            const next = order[(order.indexOf(this.currentTheme) + 1) % order.length];
            this.setTheme(next);
        });
        // Audiobook controls (Read bar + Dedicated Audio-Only tab)
        this.btnListen.addEventListener('click', () => this.toggleAudioBar());
        this.audioPlayBtn.addEventListener('click', () => void this.toggleAudioPlayback());
        document.getElementById('audioBackBtn')?.addEventListener('click', () => this.seekAudio(-10));
        document.getElementById('audioFwdBtn')?.addEventListener('click', () => this.seekAudio(10));
        this.audioRateBtn.addEventListener('click', () => this.cycleAudioRate());
        this.audioSeek.addEventListener('input', () => {
            if (this.audioEl.duration) {
                this.audioEl.currentTime = (Number(this.audioSeek.value) / 100) * this.audioEl.duration;
            }
        });
        this.aoPlayBtn?.addEventListener('click', () => void this.toggleAudioPlayback(this.audioChNum));
        document.getElementById('aoBackBtn')?.addEventListener('click', () => this.seekAudio(-15));
        document.getElementById('aoFwdBtn')?.addEventListener('click', () => this.seekAudio(15));
        document.getElementById('aoPrevChBtn')?.addEventListener('click', () => void this.stepAudioChapter(-1));
        document.getElementById('aoNextChBtn')?.addEventListener('click', () => void this.stepAudioChapter(1));
        this.aoRateBtn?.addEventListener('click', () => this.cycleAudioRate());
        this.aoSeek?.addEventListener('input', () => {
            if (this.audioEl.duration && this.aoSeek) {
                this.audioEl.currentTime = (Number(this.aoSeek.value) / 100) * this.audioEl.duration;
            }
        });
        document.getElementById('aoFollowBtn')?.addEventListener('click', () => this.followAlongInBook());
        this.audioEl.addEventListener('timeupdate', () => this.onAudioTimeUpdate());
        this.audioEl.addEventListener('ended', () => this.stopAudioPlayback());
        window.addEventListener('beforeinstallprompt', (e) => {
            e.preventDefault();
            this.deferredInstall = e;
        });
        document.getElementById('btnInstallApp')?.addEventListener('click', async () => {
            if (this.deferredInstall) {
                await this.deferredInstall.prompt();
                await this.deferredInstall.userChoice;
                this.deferredInstall = null;
            }
            else {
                alert('To install as a Web App (APK):\n' +
                    '• Android Chrome / Edge: Open browser menu (⋮) → "Install app" or "Add to Home screen".\n' +
                    '• iPhone / iPad Safari: Tap Share → "Add to Home Screen".');
            }
        });
        document.addEventListener('keydown', (e) => {
            if (document.querySelector('.modal-backdrop.open')) {
                if (e.key === 'Escape')
                    this.closeModals();
                return;
            }
            if (e.key === 'ArrowRight' || e.key === 'PageDown') {
                e.preventDefault();
                this.nextPage();
            }
            else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
                e.preventDefault();
                this.prevPage();
            }
            else if (e.key === ' ') {
                e.preventDefault();
                if (this.audioOpen)
                    void this.toggleAudioPlayback();
                else if (this.fingerEnabled)
                    this.toggleAutoPlay();
                else
                    this.nextPage();
            }
        });
        let touchStartX = 0;
        let touchStartY = 0;
        this.bookWrap.addEventListener('touchstart', (e) => {
            const t = e.changedTouches[0];
            touchStartX = t.clientX;
            touchStartY = t.clientY;
            if (this.fingerEnabled) {
                this.trackPointerToWord(t.clientX, t.clientY - TOUCH_LOOKAHEAD_PX);
            }
        }, { passive: true });
        this.bookWrap.addEventListener('touchmove', (e) => {
            if (!this.fingerEnabled)
                return;
            const t = e.changedTouches[0];
            this.trackPointerToWord(t.clientX, t.clientY - TOUCH_LOOKAHEAD_PX);
        }, { passive: true });
        this.bookWrap.addEventListener('touchend', (e) => {
            if (this.fingerEnabled)
                return;
            const t = e.changedTouches[0];
            const dx = t.clientX - touchStartX;
            const dy = Math.abs(t.clientY - touchStartY);
            if (dy < 60 && dx < -48)
                this.nextPage();
            else if (dy < 60 && dx > 48)
                this.prevPage();
        }, { passive: true });
        this.bookWrap.addEventListener('mousemove', (e) => {
            if (this.fingerEnabled && !this.fingerPlaying && !this.audioPlaying) {
                this.trackPointerToWord(e.clientX, e.clientY);
            }
        });
        this.bookWrap.addEventListener('click', (e) => {
            const target = e.target;
            const jumpBtn = target.closest('[data-goto]');
            if (jumpBtn?.dataset.goto) {
                this.goToKey(jumpBtn.dataset.goto);
                return;
            }
            const wordEl = target.closest('.rw');
            if (wordEl && wordEl.dataset.wi) {
                if (this.audioTimings && (this.audioPlaying || this.audioOpen)) {
                    const pEl = wordEl.closest('.story-p');
                    const pi = Number(pEl?.dataset.pi ?? -1);
                    const pwi = Number(wordEl.dataset.pwi ?? 0);
                    const seg = this.audioTimings.segments.find((s) => pi >= s.paraStart && pi <= s.paraEnd);
                    if (seg) {
                        let jumpSec = seg.paraTimings?.[pi - seg.paraStart]?.[0] ?? seg.start;
                        if (seg.wordStarts && seg.wordStarts.length > 0) {
                            let base = 0;
                            for (let k = 0; k < pi - seg.paraStart; k++)
                                base += seg.wordCounts[k] || 0;
                            const idx = Math.min(seg.wordStarts.length - 1, base + pwi);
                            jumpSec = seg.wordStarts[idx];
                        }
                        this.audioEl.currentTime = jumpSec;
                    }
                }
                if (this.fingerEnabled) {
                    this.setActiveWord(Number(wordEl.dataset.wi));
                }
            }
        });
        let resizeTimer;
        window.addEventListener('resize', () => {
            window.clearTimeout(resizeTimer);
            resizeTimer = window.setTimeout(() => {
                if (!this.chapters.length)
                    return;
                const oldPct = this.spreadIdx / Math.max(1, this.pages.length - 1);
                this.buildBook();
                this.spreadIdx = Math.round(oldPct * Math.max(0, this.pages.length - 1));
                this.renderSpread();
            }, 150);
        });
    }
    openModal(id) {
        this.closeModals();
        document.getElementById(id)?.classList.add('open');
    }
    closeModals() {
        document.querySelectorAll('.modal-backdrop').forEach((el) => el.classList.remove('open'));
    }
    applyFont() {
        document.documentElement.style.setProperty('--font-size', `${this.fontSize}px`);
        localStorage.setItem('hp_font', String(this.fontSize));
    }
    setTheme(theme) {
        this.currentTheme = theme;
        document.documentElement.setAttribute('data-theme', theme);
        localStorage.setItem('hp_theme', theme);
        ['paper', 'sepia', 'night'].forEach((t) => {
            const id = 'm' + t[0].toUpperCase() + t.slice(1);
            document.getElementById(id)?.classList.toggle('active', t === theme);
        });
    }
    syncLangButtons() {
        document.getElementById('langMine')?.classList.toggle('active', this.currentLang === 'mine');
        document.getElementById('langEn')?.classList.toggle('active', this.currentLang === 'en');
    }
    setLanguage(lang) {
        if (lang === this.currentLang && this.pages.length > 0)
            return;
        this.stopAudioPlayback();
        const oldPct = this.pages.length > 1 ? this.spreadIdx / (this.pages.length - 1) : 0;
        this.currentLang = lang;
        localStorage.setItem('hp_lang', lang);
        this.syncLangButtons();
        this.populateChapterGrid();
        this.buildBook();
        this.spreadIdx = Math.round(oldPct * Math.max(0, this.pages.length - 1));
        this.renderSpread('flip-next');
    }
    buildTocHtml(startIdx, endIdx) {
        const isEn = this.currentLang === 'en';
        const readySet = new Set(this.chapters.map((c) => c.num));
        const items = TOC_META.slice(startIdx, endIdx)
            .map(([num, word, hi, en]) => {
            const ready = readySet.has(num);
            const cls = ready ? 'toc-item ready' : 'toc-item locked';
            const attr = ready ? `data-goto="ch${num}"` : '';
            const tag = ready ? 'Read' : 'Soon';
            const label = isEn ? en : `${hi} <span class="toc-sub">(${en})</span>`;
            const prefix = isEn ? `Chapter ${word}` : `Baab ${word}`;
            return `<li class="${cls}" ${attr}>
          <span class="toc-num">${prefix}</span>
          <span class="toc-name">${label}</span>
          <span class="toc-tag">${tag}</span>
        </li>`;
        })
            .join('');
        return `<ul class="toc-list">${items}</ul>`;
    }
    measureFit(box, innerHtml, maxH) {
        box.innerHTML = innerHtml;
        return box.scrollHeight <= maxH;
    }
    sketchBlockHtml(item) {
        return `<figure class="sketch-plate">
      <img class="sketch-img" src="./${item.imgKey}" alt="${item.caption}" />
      <figcaption class="sketch-cap">${item.caption}</figcaption>
    </figure>`;
    }
    paginateChapter(ch, pageW, pageH, pageNumStart) {
        const isEn = this.currentLang === 'en';
        let pCounter = 0;
        const items = ch[this.currentLang].map((x) => x.kind === 'para' ? { ...x, paraIdx: pCounter++ } : { ...x });
        const box = document.getElementById('measure-sandbox');
        box.style.width = `${pageW}px`;
        const artTag = ch.headerArt
            ? `<img class="ch-art" src="./${ch.headerArt}" alt="Chapter ${ch.num} illustration" />`
            : '';
        const openerHeader = isEn
            ? `<div class="ch-opener">
          <div class="ch-label">Chapter ${ch.numWord}</div>
          ${artTag}
          <div class="ch-title">${ch.enTitle}</div>
          <div class="ch-en-sub">Original English Edition</div>
        </div>`
            : `<div class="ch-opener">
          <div class="ch-label">Baab ${ch.numWord}</div>
          ${artTag}
          <div class="ch-title">${ch.hiTitle}</div>
          <div class="ch-en-sub">${ch.enTitle}</div>
        </div>`;
        const renderChunks = (chunks, includeHeader) => {
            const header = includeHeader ? openerHeader : '';
            return (header +
                chunks
                    .map((c) => c.raw
                    ? c.raw
                    : `<p class="${c.cls}" data-ch="${c.chNum ?? ch.num}" data-pi="${c.paraIdx ?? 0}" data-ws="${c.wordStart ?? 0}">${c.html}</p>`)
                    .join(''));
        };
        const chPages = [];
        let currentChunks = [];
        let isFirstPage = true;
        let i = 0;
        while (i < items.length) {
            const item = items[i];
            if (item.kind === 'sketch') {
                const sChunk = { raw: this.sketchBlockHtml(item) };
                const candidate = [...currentChunks, sChunk];
                if (this.measureFit(box, renderChunks(candidate, isFirstPage), pageH)) {
                    currentChunks = candidate;
                    i++;
                }
                else {
                    if (currentChunks.length === 0) {
                        currentChunks = candidate;
                        i++;
                    }
                    chPages.push({
                        key: isFirstPage ? ch.key : null,
                        head: isFirstPage ? '' : null,
                        html: renderChunks(currentChunks, isFirstPage),
                    });
                    isFirstPage = false;
                    currentChunks = [];
                }
                continue;
            }
            const pHtml = item.html;
            const pIdx = item.paraIdx ?? 0;
            const pWs = item.wordStart ?? 0;
            const cls = item.isFirst ? 'story-p no-indent dropcap' : item.cont ? 'story-p cont' : 'story-p';
            const candidate = [...currentChunks, { cls, html: pHtml, chNum: ch.num, paraIdx: pIdx, wordStart: pWs }];
            if (this.measureFit(box, renderChunks(candidate, isFirstPage), pageH)) {
                currentChunks = candidate;
                i++;
            }
            else {
                const tokens = pHtml.match(/(<em>.*?<\/em>|\S+)/g) || [pHtml];
                let lo = 1;
                let hi = tokens.length;
                let best = 0;
                while (lo <= hi) {
                    const mid = Math.floor((lo + hi) / 2);
                    const partHtml = tokens.slice(0, mid).join(' ');
                    if (this.measureFit(box, renderChunks([...currentChunks, { cls, html: partHtml, chNum: ch.num, paraIdx: pIdx, wordStart: pWs }], isFirstPage), pageH)) {
                        best = mid;
                        lo = mid + 1;
                    }
                    else {
                        hi = mid - 1;
                    }
                }
                if (best >= 8 && best < tokens.length) {
                    const headPart = tokens.slice(0, best).join(' ');
                    const tailPart = tokens.slice(best).join(' ');
                    const headWordCount = this.countWordsInHtml(headPart);
                    currentChunks.push({ cls, html: headPart, chNum: ch.num, paraIdx: pIdx, wordStart: pWs });
                    chPages.push({
                        key: isFirstPage ? ch.key : null,
                        head: isFirstPage ? '' : null,
                        html: renderChunks(currentChunks, isFirstPage),
                    });
                    isFirstPage = false;
                    currentChunks = [];
                    items[i] = { kind: 'para', html: tailPart, isFirst: false, cont: true, paraIdx: pIdx, wordStart: pWs + headWordCount };
                }
                else {
                    if (currentChunks.length === 0) {
                        currentChunks.push({ cls, html: pHtml, chNum: ch.num, paraIdx: pIdx, wordStart: pWs });
                        i++;
                    }
                    chPages.push({
                        key: isFirstPage ? ch.key : null,
                        head: isFirstPage ? '' : null,
                        html: renderChunks(currentChunks, isFirstPage),
                    });
                    isFirstPage = false;
                    currentChunks = [];
                }
            }
        }
        if (currentChunks.length > 0) {
            const endLabel = isEn
                ? `~ End of Chapter ${ch.numWord} ~`
                : `~ Baab ${ch.num} Mukammal (End of Chapter ${ch.num}) ~`;
            chPages.push({
                key: isFirstPage ? ch.key : null,
                head: null,
                html: renderChunks(currentChunks, isFirstPage) + `<div class="end-chapter-card">${endLabel}</div>`,
            });
        }
        const bookHeader = isEn ? "Harry Potter and the Sorcerer's Stone" : 'Harry Potter aur Jaadui Patthar';
        const chHeader = isEn ? `Chapter ${ch.num}: ${ch.enTitle}` : `Baab ${ch.num}: ${ch.hiTitle}`;
        return chPages.map((sp, idx) => ({
            ...sp,
            head: sp.head !== null ? sp.head : (pageNumStart + idx) % 2 === 0 ? bookHeader : chHeader,
            num: String(pageNumStart + idx),
            isStory: true,
            chNum: ch.num,
        }));
    }
    buildBook() {
        const isEn = this.currentLang === 'en';
        this.isSingle = window.innerWidth <= 860;
        this.bookWrap.classList.toggle('single-mode', this.isSingle);
        this.slotRight.style.display = this.isSingle ? 'none' : 'flex';
        this.slotLeft.innerHTML = `<div class="running-head">&nbsp;</div><div class="page-body" id="probeBody"></div><div class="running-foot">&nbsp;</div>`;
        const probe = document.getElementById('probeBody');
        const pageW = Math.max(220, probe.clientWidth - 2);
        const pageH = Math.max(240, probe.clientHeight - 4);
        const frontPages = [
            {
                key: 'cover',
                head: '',
                num: '',
                html: `<div class="cover-wrap">
          <img class="cover-img" src="./assets/cover.jpg" alt="Harry Potter Complete Collection" />
          <div class="cover-caption">${isEn ? 'Illustrated Edition &bull; English' : 'Illustrated Edition &bull; Roman Hindi-Urdu-English'}</div>
        </div>`,
            },
            {
                key: 'book1cover',
                head: '',
                num: '',
                html: `<div class="cover-wrap">
          <img class="cover-img" src="./assets/book1_cover.jpg" alt="Harry Potter and the Sorcerer's Stone" />
          <button class="open-btn" data-goto="toc">Open Contents &rarr;</button>
        </div>`,
            },
            {
                key: 'dedication',
                head: '',
                num: 'i',
                html: isEn
                    ? `<div class="dedication-box">
              <div class="dedication-text">
                For Jessica, who loves stories,<br/>
                for Anne, who loved them too;<br/>
                and for Di, who heard this one first.
              </div>
              <div class="edition-badge">
                <strong>Illustrated Bilingual PWA Edition</strong><br/>
                &bull; All ${this.chapters.length} chapters of Book 1 ready<br/>
                &bull; Tap <strong>&#127911; Listen</strong> for expressive AI audiobook + <strong>&#128070; Finger</strong> sync!
              </div>
            </div>`
                    : `<div class="dedication-box">
              <div class="dedication-text">
                Jessica ke liye, jinhein kahaniyan pasand hain,<br/>
                Anne ke liye, jinhein woh bhi pasand thin;<br/>
                aur Di ke liye, jinhonne yeh kahani sabse pehle suni.
              </div>
              <div class="edition-badge">
                <strong>Illustrated Bilingual PWA Edition</strong><br/>
                &bull; ~70% Hindi &bull; ~20% Urdu &bull; ~10% English<br/>
                &bull; Movie-Dub terms (<em>Maglu, Anisht Dev, Garuddwar, Cheelghaat...</em>)<br/>
                &bull; Neeche <strong>&#127911; Listen</strong> aur <strong>&#128070; Finger</strong> se sunte hue padhein!
              </div>
            </div>`,
            },
            {
                key: 'toc',
                head: isEn ? "Harry Potter and the Sorcerer's Stone" : 'Harry Potter aur Jaadui Patthar',
                num: 'ii',
                html: `<div class="toc-title">${isEn ? 'Contents' : 'Contents (Vishay-Suchi)'}</div>` + this.buildTocHtml(0, 9),
            },
            {
                key: 'toc2',
                head: 'Book 1 &bull; Chapters 10–17',
                num: 'iii',
                html: `<div class="toc-title">Contents (Continued)</div>` + this.buildTocHtml(9, 17),
            },
        ];
        const allStoryPages = [];
        let pageCounter = 1;
        for (const ch of this.chapters) {
            const chPages = this.paginateChapter(ch, pageW, pageH, pageCounter);
            allStoryPages.push(...chPages);
            pageCounter += chPages.length;
        }
        this.pages = [...frontPages, ...allStoryPages];
    }
    renderPageIntoSlot(slot, page) {
        slot.innerHTML = `
      <div class="running-head">${page.head ?? ''}</div>
      <div class="page-body">${page.html}</div>
      <div class="running-foot">${page.num}</div>
    `;
    }
    countWordsInHtml(html) {
        const tmp = document.createElement('div');
        tmp.innerHTML = html;
        const walker = document.createTreeWalker(tmp, NodeFilter.SHOW_TEXT);
        let count = 0;
        let n = walker.nextNode();
        while (n) {
            const val = n.nodeValue || '';
            if (val.trim().length > 0) {
                for (const part of val.split(/(\s+)/)) {
                    if (part && !/^\s+$/.test(part))
                        count++;
                }
            }
            n = walker.nextNode();
        }
        return count;
    }
    wrapWordsForFingerGuide() {
        this.wordSpans = [];
        const containers = this.isSingle ? [this.slotLeft] : [this.slotLeft, this.slotRight];
        let counter = 0;
        for (const container of containers) {
            const paras = container.querySelectorAll('.story-p');
            paras.forEach((pEl) => {
                let pwi = Number(pEl.dataset.ws || 0);
                const walker = document.createTreeWalker(pEl, NodeFilter.SHOW_TEXT);
                const textNodes = [];
                let n = walker.nextNode();
                while (n) {
                    if (n.nodeValue && n.nodeValue.trim().length > 0) {
                        textNodes.push(n);
                    }
                    n = walker.nextNode();
                }
                for (const tn of textNodes) {
                    const text = tn.nodeValue || '';
                    const parts = text.split(/(\s+)/);
                    const frag = document.createDocumentFragment();
                    for (const part of parts) {
                        if (!part)
                            continue;
                        if (/^\s+$/.test(part)) {
                            frag.appendChild(document.createTextNode(part));
                        }
                        else {
                            const span = document.createElement('span');
                            span.className = 'rw';
                            span.dataset.wi = String(counter++);
                            span.dataset.pwi = String(pwi++);
                            span.textContent = part;
                            frag.appendChild(span);
                            this.wordSpans.push(span);
                        }
                    }
                    tn.parentNode?.replaceChild(frag, tn);
                }
            });
        }
    }
    renderSpread(anim) {
        this.bookWrap.classList.remove('flip-next', 'flip-prev');
        if (anim) {
            void this.bookWrap.offsetWidth;
            this.bookWrap.classList.add(anim);
        }
        if (this.isSingle) {
            this.spreadIdx = Math.max(0, Math.min(this.pages.length - 1, this.spreadIdx));
            this.renderPageIntoSlot(this.slotLeft, this.pages[this.spreadIdx]);
            this.pageStatus.textContent = `${this.spreadIdx + 1} / ${this.pages.length}`;
            this.zonePrev.classList.toggle('disabled', this.spreadIdx === 0);
            this.zoneNext.classList.toggle('disabled', this.spreadIdx >= this.pages.length - 1);
        }
        else {
            this.spreadIdx = Math.max(0, Math.min(this.pages.length - 1, this.spreadIdx - (this.spreadIdx % 2)));
            const pL = this.pages[this.spreadIdx];
            const pR = this.pages[this.spreadIdx + 1] || { key: null, head: '', html: '', num: '' };
            this.renderPageIntoSlot(this.slotLeft, pL);
            this.renderPageIntoSlot(this.slotRight, pR);
            const rightNum = this.spreadIdx + 1 < this.pages.length ? this.spreadIdx + 2 : this.spreadIdx + 1;
            this.pageStatus.textContent = `${this.spreadIdx + 1}–${rightNum} / ${this.pages.length}`;
            this.zonePrev.classList.toggle('disabled', this.spreadIdx === 0);
            this.zoneNext.classList.toggle('disabled', this.spreadIdx + 2 >= this.pages.length);
        }
        localStorage.setItem('hp_page_idx', String(this.spreadIdx));
        this.syncTopHeader();
        this.wrapWordsForFingerGuide();
        if (this.fingerEnabled && !this.audioPlaying) {
            this.setActiveWord(0);
        }
        else if (!this.fingerEnabled) {
            this.fingerCursor.classList.remove('visible');
        }
    }
    syncTopHeader() {
        if (!this.topChLabel)
            return;
        const p = this.pages[this.spreadIdx];
        const chNum = p?.chNum ?? this.pages[this.spreadIdx + 1]?.chNum;
        if (chNum) {
            const ready = (this.audioManifest.mine || []).includes(chNum);
            this.topChLabel.textContent = ready ? `Ch ${chNum} • 🎙️ Ready` : `Ch ${chNum}`;
        }
        else {
            this.topChLabel.textContent = 'Harry Potter 1';
        }
    }
    switchMode(mode) {
        this.appMode = mode;
        const isAudio = mode === 'audio';
        this.tabRead?.classList.toggle('active', !isAudio);
        this.tabAudio?.classList.toggle('active', isAudio);
        this.tabRead?.setAttribute('aria-selected', String(!isAudio));
        this.tabAudio?.setAttribute('aria-selected', String(isAudio));
        this.readStage?.classList.toggle('hidden', isAudio);
        this.mainDock?.classList.toggle('hidden', isAudio);
        this.audioOnlyView?.classList.toggle('hidden', !isAudio);
        if (isAudio) {
            this.stopAutoPlay();
            this.fingerCursor.classList.remove('visible');
            this.audioBar.classList.remove('open');
            this.fingerBar.classList.remove('open');
            if (!this.audioPlaying) {
                const pageCh = this.currentChapterNum();
                const ready = this.audioManifest.mine || [1];
                this.audioChNum = ready.includes(pageCh) ? pageCh : (ready[0] || 1);
            }
            this.renderAudioOnlyMeta(this.audioChNum);
            this.renderAudioChapterList();
        }
        else {
            this.audioBar.classList.toggle('open', this.audioOpen);
            this.audioBar.classList.toggle('shifted', this.fingerEnabled && this.audioOpen);
            this.fingerBar.classList.toggle('open', this.fingerEnabled);
            this.renderSpread();
        }
    }
    followAlongInBook() {
        const targetCh = this.audioChNum;
        this.switchMode('read');
        if (this.currentChapterNum() !== targetCh || !this.pages[this.spreadIdx]?.isStory) {
            this.goToKey(`ch${targetCh}`);
        }
        this.audioOpen = true;
        this.btnListen.classList.add('active');
        this.audioBar.classList.add('open');
        this.toggleFingerMode(true);
        this.audioBar.classList.toggle('shifted', this.fingerEnabled);
        if (this.audioPlaying) {
            this.onAudioTimeUpdate();
        }
    }
    renderAudioOnlyMeta(chNum) {
        const ch = this.chapters.find((c) => c.num === chNum) || this.chapters[0];
        if (!ch)
            return;
        const ready = (this.audioManifest.mine || []).includes(chNum);
        if (this.aoArt && ch.headerArt)
            this.aoArt.src = `./${ch.headerArt}`;
        if (this.aoChKicker) {
            this.aoChKicker.textContent = ready
                ? `Baab ${ch.numWord} • Expressive Multi-Voice Hinglish`
                : `Baab ${ch.numWord} • Audio Coming Soon`;
        }
        if (this.aoTitle)
            this.aoTitle.textContent = ch.hiTitle;
        if (this.aoSub)
            this.aoSub.textContent = ch.enTitle;
        if (this.aoNotice) {
            if (ready) {
                this.aoNotice.classList.add('hidden');
            }
            else {
                const list = (this.audioManifest.mine || [1, 2, 3, 4, 5]).join(', ');
                this.aoNotice.textContent = `Chapter ${chNum} Multi-Voice Hinglish audio is not generated yet. Chapters ${list} are ready to listen right now!`;
                this.aoNotice.classList.remove('hidden');
            }
        }
    }
    renderAudioChapterList() {
        if (!this.aoChapterList)
            return;
        const readySet = new Set(this.audioManifest.mine || []);
        if (this.aoReadyCount) {
            const nums = [...readySet].sort((a, b) => a - b);
            this.aoReadyCount.textContent = nums.length ? `Ch ${nums[0]}–${nums[nums.length - 1]} Ready` : '0 Ready';
        }
        this.aoChapterList.innerHTML = TOC_META.map(([num, , hi, en]) => {
            const ready = readySet.has(num);
            const active = num === this.audioChNum ? 'active' : '';
            const locked = ready ? '' : 'locked';
            const badge = ready ? '🎙️ Multi-Voice' : 'Coming Soon';
            return `<button class="ao-ch-row ${active} ${locked}" data-ao-ch="${num}" ${ready ? '' : 'disabled'}>
        <div class="ao-ch-main">
          <strong>Chapter ${num}: ${hi}</strong>
          <span>${en}</span>
        </div>
        <span class="ao-ch-badge">${badge}</span>
      </button>`;
        }).join('');
        this.aoChapterList.querySelectorAll('[data-ao-ch]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const ch = Number(btn.dataset.aoCh);
                if (!readySet.has(ch))
                    return;
                this.audioChNum = ch;
                this.stopAudioPlayback();
                this.loadedAudioKey = '';
                void this.toggleAudioPlayback(ch);
            });
        });
    }
    async stepAudioChapter(delta) {
        const ready = [...(this.audioManifest.mine || [])].sort((a, b) => a - b);
        if (!ready.length)
            return;
        const idx = ready.indexOf(this.audioChNum);
        const nextIdx = idx === -1 ? 0 : (idx + delta + ready.length) % ready.length;
        this.audioChNum = ready[nextIdx];
        this.stopAudioPlayback();
        this.loadedAudioKey = '';
        await this.toggleAudioPlayback(this.audioChNum);
    }
    nextPage() {
        const step = this.isSingle ? 1 : 2;
        if (this.spreadIdx + step < this.pages.length) {
            this.spreadIdx += step;
            this.renderSpread('flip-next');
            return true;
        }
        return false;
    }
    prevPage() {
        const step = this.isSingle ? 1 : 2;
        if (this.spreadIdx - step >= 0) {
            this.spreadIdx -= step;
            this.renderSpread('flip-prev');
        }
    }
    goToKey(key) {
        const idx = this.pages.findIndex((p) => p.key === key);
        if (idx !== -1) {
            this.spreadIdx = this.isSingle ? idx : idx - (idx % 2);
            this.renderSpread('flip-next');
        }
    }
    changeFont(delta) {
        const oldPct = this.spreadIdx / Math.max(1, this.pages.length - 1);
        this.fontSize = Math.min(22, Math.max(13, this.fontSize + delta));
        this.applyFont();
        this.buildBook();
        this.spreadIdx = Math.round(oldPct * Math.max(0, this.pages.length - 1));
        this.renderSpread();
    }
    // --- Finger-Tip Reading Guide ---
    toggleFingerMode(forceState) {
        this.fingerEnabled = forceState !== undefined ? forceState : !this.fingerEnabled;
        this.btnFinger.classList.toggle('active', this.fingerEnabled);
        this.fingerBar.classList.toggle('open', this.fingerEnabled);
        this.audioBar.classList.toggle('shifted', this.fingerEnabled && this.audioOpen);
        document.body.classList.toggle('finger-enabled', this.fingerEnabled);
        if (this.fingerEnabled) {
            if (this.wordSpans.length === 0) {
                this.goToKey('ch1');
            }
            else if (!this.audioPlaying) {
                this.setActiveWord(0);
            }
        }
        else {
            this.stopAutoPlay();
            this.clearWordHighlight();
            this.fingerCursor.classList.remove('visible');
        }
    }
    clearWordHighlight() {
        this.wordSpans.forEach((el) => el.classList.remove('rw-active'));
    }
    setActiveWord(index) {
        this.clearWordHighlight();
        if (this.wordSpans.length === 0) {
            this.fingerCursor.classList.remove('visible');
            return;
        }
        this.activeWordIdx = Math.max(0, Math.min(this.wordSpans.length - 1, index));
        const el = this.wordSpans[this.activeWordIdx];
        el.classList.add('rw-active');
        const rect = el.getBoundingClientRect();
        this.fingerCursor.style.left = `${rect.left + rect.width * 0.45}px`;
        this.fingerCursor.style.top = `${rect.bottom + 2}px`;
        this.fingerCursor.classList.add('visible');
    }
    trackPointerToWord(x, y) {
        const el = document.elementFromPoint(x, y);
        const wordEl = el?.closest('.rw');
        if (wordEl && wordEl.dataset.wi) {
            this.setActiveWord(Number(wordEl.dataset.wi));
        }
    }
    toggleAutoPlay() {
        if (this.fingerPlaying) {
            this.stopAutoPlay();
        }
        else {
            if (this.audioPlaying)
                this.stopAudioPlayback();
            if (this.wordSpans.length === 0)
                this.goToKey('ch1');
            this.fingerPlaying = true;
            this.fingerPlayBtn.innerHTML = '&#10074;&#10074; Pause';
            this.fingerPlayBtn.classList.add('active');
            this.scheduleNextWord();
        }
    }
    stopAutoPlay() {
        this.fingerPlaying = false;
        this.fingerPlayBtn.innerHTML = '&#9654; Play';
        this.fingerPlayBtn.classList.remove('active');
        if (this.playTimer !== null) {
            window.clearTimeout(this.playTimer);
            this.playTimer = null;
        }
    }
    syncSpeedUi() {
        this.wpm = Math.max(60, Math.min(450, this.wpm));
        this.fingerSpeedSlider.value = String(this.wpm);
        this.fingerSpeedLabel.textContent = `${this.wpm} WPM`;
    }
    scheduleNextWord() {
        if (!this.fingerPlaying || !this.fingerEnabled)
            return;
        const cur = this.wordSpans[this.activeWordIdx];
        const txt = cur?.textContent || '';
        const baseMs = Math.round(60000 / this.wpm);
        const lengthFactor = 0.72 + Math.min(0.75, txt.length * 0.055);
        let delay = Math.round(baseMs * lengthFactor);
        if (/[.!?…”"]$/.test(txt))
            delay += Math.round(baseMs * 0.7);
        else if (/[,;—]$/.test(txt))
            delay += Math.round(baseMs * 0.35);
        this.playTimer = window.setTimeout(() => {
            if (!this.fingerPlaying)
                return;
            if (this.activeWordIdx + 1 < this.wordSpans.length) {
                this.setActiveWord(this.activeWordIdx + 1);
                this.scheduleNextWord();
            }
            else if (this.nextPage()) {
                this.scheduleNextWord();
            }
            else {
                this.stopAutoPlay();
            }
        }, delay);
    }
    updateSpeedFromSlider() {
        this.wpm = Number(this.fingerSpeedSlider.value || 180);
        localStorage.setItem('hp_wpm', String(this.wpm));
        this.syncSpeedUi();
        if (this.fingerPlaying) {
            if (this.playTimer !== null) {
                window.clearTimeout(this.playTimer);
                this.playTimer = null;
            }
            this.scheduleNextWord();
        }
    }
    // --- Expressive Audiobook Player + Finger Sync ---
    currentChapterNum() {
        const p = this.pages[this.spreadIdx];
        if (p?.chNum)
            return p.chNum;
        const pR = this.pages[this.spreadIdx + 1];
        if (pR?.chNum)
            return pR.chNum;
        return 1;
    }
    toggleAudioBar() {
        this.audioOpen = !this.audioOpen;
        this.btnListen.classList.toggle('active', this.audioOpen);
        this.audioBar.classList.toggle('open', this.audioOpen);
        this.audioBar.classList.toggle('shifted', this.fingerEnabled && this.audioOpen);
        if (!this.audioOpen) {
            this.stopAudioPlayback();
        }
    }
    formatSec(s) {
        if (!Number.isFinite(s) || s < 0)
            return '0:00';
        const m = Math.floor(s / 60);
        const sec = Math.floor(s % 60);
        return `${m}:${sec < 10 ? '0' : ''}${sec}`;
    }
    async toggleAudioPlayback(explicitCh) {
        if (this.audioPlaying && explicitCh === undefined) {
            this.stopAudioPlayback();
            return;
        }
        this.stopAutoPlay();
        const chNum = explicitCh ?? this.currentChapterNum();
        this.audioChNum = chNum;
        if (this.appMode === 'read') {
            if (!this.fingerEnabled) {
                this.toggleFingerMode(true);
            }
            if (!this.pages[this.spreadIdx]?.isStory) {
                this.goToKey(`ch${chNum}`);
            }
        }
        const readySet = new Set(this.audioManifest.mine || []);
        if (!readySet.has(chNum)) {
            this.renderAudioOnlyMeta(chNum);
            this.audioBadge.textContent = `Ch ${chNum} Coming Soon`;
            this.updateSpeakerBadge('Narrator');
            if (this.aoNotice && this.appMode === 'read') {
                alert(`Expressive Multi-Voice Hinglish audio for Chapter ${chNum} is coming soon!\nChapters ${(this.audioManifest.mine || []).join(', ')} are ready to listen right now.`);
            }
            return;
        }
        // Always use Expressive Gemini Multi-Voice Hinglish audio (never flat robotic Google speech!)
        const pad = chNum < 10 ? `0${chNum}` : `${chNum}`;
        const audioKey = `ch${pad}_mine`;
        if (this.loadedAudioKey !== audioKey) {
            this.loadedAudioKey = audioKey;
            this.audioTimings = null;
            try {
                const tResp = await fetch(`./audio/${audioKey}_timings.json`);
                if (!tResp.ok)
                    throw new Error('Audio unavailable');
                this.audioTimings = (await tResp.json());
                this.audioEl.src = `./audio/${audioKey}.mp3`;
                this.audioEl.playbackRate = AUDIO_RATES[this.audioRateIdx];
                this.audioBadge.textContent = 'Multi-Voice Hinglish';
            }
            catch {
                this.loadedAudioKey = '';
                this.audioBadge.textContent = 'Audio Unavailable';
                return;
            }
        }
        this.renderAudioOnlyMeta(chNum);
        this.renderAudioChapterList();
        this.audioPlaying = true;
        this.audioPlayBtn.innerHTML = '&#10074;&#10074; Pause';
        this.audioPlayBtn.classList.add('active');
        if (this.aoPlayBtn)
            this.aoPlayBtn.innerHTML = '&#10074;&#10074; Pause';
        if (this.audioTimings) {
            if (this.appMode === 'read') {
                const firstPara = this.slotLeft.querySelector('.story-p');
                if (firstPara?.dataset.pi && this.audioEl.currentTime < 1) {
                    const pi = Number(firstPara.dataset.pi);
                    const ws = Number(firstPara.dataset.ws || 0);
                    const seg = this.audioTimings.segments.find((s) => pi >= s.paraStart && pi <= s.paraEnd);
                    if (seg) {
                        let jumpSec = seg.paraTimings?.[pi - seg.paraStart]?.[0] ?? seg.start;
                        if (ws > 0 && seg.wordStarts && seg.wordStarts.length > 0) {
                            let base = 0;
                            for (let k = 0; k < pi - seg.paraStart; k++) {
                                base += seg.wordCounts[k] || 0;
                            }
                            const targetIdx = Math.min(seg.wordStarts.length - 1, base + ws);
                            jumpSec = seg.wordStarts[targetIdx];
                        }
                        this.audioEl.currentTime = jumpSec;
                    }
                }
            }
            else if (this.audioEl.currentTime < 1) {
                const savedPos = Number(localStorage.getItem(`hp_audio_pos_${chNum}`) || 0);
                if (savedPos > 2 && savedPos < this.audioTimings.duration - 5) {
                    this.audioEl.currentTime = savedPos;
                }
            }
            void this.audioEl.play();
            this.startAudioRaf();
        }
    }
    stopAudioPlayback() {
        this.audioPlaying = false;
        this.stopAudioRaf();
        this.audioPlayBtn.innerHTML = '&#9654; Listen';
        this.audioPlayBtn.classList.remove('active');
        if (this.aoPlayBtn)
            this.aoPlayBtn.innerHTML = '&#9654; Play Audio';
        this.audioEl.pause();
    }
    startAudioRaf() {
        this.stopAudioRaf();
        const tick = () => {
            if (!this.audioPlaying)
                return;
            this.onAudioTimeUpdate();
            this.audioRafId = window.requestAnimationFrame(tick);
        };
        this.audioRafId = window.requestAnimationFrame(tick);
    }
    stopAudioRaf() {
        if (this.audioRafId !== null) {
            window.cancelAnimationFrame(this.audioRafId);
            this.audioRafId = null;
        }
    }
    updateSpeakerBadge(speaker) {
        if (speaker === this.lastSpeakerKey)
            return;
        this.lastSpeakerKey = speaker;
        const labels = {
            Narrator: '🎙️ Narrator',
            Dursley: '🗣️ Mr. Dursley',
            McGonagall: '🧙‍♀️ McGonagall',
            Dumbledore: '✨ Dumbledore',
            Character: '💬 Character',
        };
        const subLabels = {
            Narrator: '🎙️ Narrator • Storyteller',
            Dursley: '🗣️ Mr. Dursley • Expressive Voice',
            McGonagall: '🧙‍♀️ Prof. McGonagall • Expressive Voice',
            Dumbledore: '✨ Albus Dumbledore • Expressive Voice',
            Character: '💬 Character Voice • Dialogue',
        };
        if (this.audioSpeakerBadge) {
            this.audioSpeakerBadge.dataset.speaker = speaker;
            this.audioSpeakerBadge.textContent = labels[speaker] || `🗣️ ${speaker}`;
        }
        if (this.aoSpeakerCard && this.aoSpeakerText) {
            this.aoSpeakerCard.dataset.speaker = speaker;
            this.aoSpeakerText.textContent = subLabels[speaker] || `🗣️ ${speaker}`;
        }
    }
    seekAudio(deltaSec) {
        if (this.audioEl.duration) {
            this.audioEl.currentTime = Math.max(0, Math.min(this.audioEl.duration, this.audioEl.currentTime + deltaSec));
        }
    }
    cycleAudioRate() {
        this.audioRateIdx = (this.audioRateIdx + 1) % AUDIO_RATES.length;
        const rate = AUDIO_RATES[this.audioRateIdx];
        this.audioRateBtn.textContent = `${rate}x`;
        if (this.aoRateBtn)
            this.aoRateBtn.textContent = `Speed: ${rate}x`;
        this.audioEl.playbackRate = rate;
    }
    findSpreadForParaWord(chNum, paraIdx, wordOffset) {
        const prefix = `data-ch="${chNum}" data-pi="${paraIdx}"`;
        let bestSpread = -1;
        let bestWs = -1;
        for (let i = 0; i < this.pages.length; i++) {
            const pg = this.pages[i];
            if (!pg.isStory)
                continue;
            let idx = pg.html.indexOf(prefix);
            while (idx !== -1) {
                const slice = pg.html.slice(idx, idx + 80);
                const m = slice.match(/data-ws="(\d+)"/);
                const ws = m ? Number(m[1]) : 0;
                if (ws <= wordOffset && ws >= bestWs) {
                    bestWs = ws;
                    bestSpread = this.isSingle ? i : i - (i % 2);
                }
                idx = pg.html.indexOf(prefix, idx + prefix.length);
            }
        }
        if (bestSpread !== -1)
            return bestSpread;
        return this.findSpreadForPara(chNum, paraIdx);
    }
    findSpreadForPara(chNum, paraIdx) {
        const marker = `data-ch="${chNum}" data-pi="${paraIdx}"`;
        for (let i = 0; i < this.pages.length; i++) {
            if (this.pages[i].isStory && this.pages[i].html.includes(marker)) {
                return this.isSingle ? i : i - (i % 2);
            }
        }
        return -1;
    }
    onAudioTimeUpdate() {
        if (!this.audioPlaying || !this.audioTimings)
            return;
        const cur = this.audioEl.currentTime;
        const dur = this.audioEl.duration || this.audioTimings.duration;
        const curStr = this.formatSec(cur);
        const durStr = this.formatSec(dur);
        this.audioTime.textContent = `${curStr} / ${durStr}`;
        const pct = dur > 0 ? String((cur / dur) * 100) : '0';
        if (dur > 0)
            this.audioSeek.value = pct;
        if (this.aoCurTime)
            this.aoCurTime.textContent = curStr;
        if (this.aoDurTime)
            this.aoDurTime.textContent = durStr;
        if (this.aoSeek && dur > 0)
            this.aoSeek.value = pct;
        if (Math.abs(cur - this.lastSavedAudioSec) >= 3) {
            this.lastSavedAudioSec = cur;
            localStorage.setItem(`hp_audio_pos_${this.audioTimings.chapter}`, String(Math.floor(cur)));
        }
        const seg = this.audioTimings.segments.find((s) => cur >= s.start && cur <= s.end + 0.4);
        if (!seg)
            return;
        // Live character speaker badge + Audio-Only speaker card
        if (seg.turns && seg.turns.length > 0) {
            const turn = seg.turns.find((t) => cur >= t.start && cur <= t.end + 0.15) || seg.turns[seg.turns.length - 1];
            this.updateSpeakerBadge(turn.speaker || 'Narrator');
        }
        else {
            this.updateSpeakerBadge('Narrator');
        }
        // In Audio-Only mode, skip page flipping & DOM finger tracking until user switches back to Read
        if (this.appMode === 'audio')
            return;
        const totalWords = seg.wordCounts.reduce((a, b) => a + b, 0) || 1;
        let targetW = 0;
        let targetPara = seg.paraStart;
        let offsetInPara = 0;
        if (seg.wordStarts && seg.wordStarts.length === totalWords) {
            // Binary search exact spoken word timestamp
            let lo = 0;
            let hi = totalWords - 1;
            let best = 0;
            const tCur = cur + 0.05;
            while (lo <= hi) {
                const mid = (lo + hi) >> 1;
                if (seg.wordStarts[mid] <= tCur) {
                    best = mid;
                    lo = mid + 1;
                }
                else {
                    hi = mid - 1;
                }
            }
            targetW = best;
        }
        else if (seg.paraTimings && seg.paraTimings.length === seg.wordCounts.length) {
            let pLocal = 0;
            for (let i = 0; i < seg.paraTimings.length; i++) {
                const [pSt, pEn] = seg.paraTimings[i];
                if (cur >= pSt)
                    pLocal = i;
                if (cur >= pSt && cur <= pEn)
                    break;
            }
            const [pSt, pEn] = seg.paraTimings[pLocal];
            const wc = seg.wordCounts[pLocal] || 1;
            const pFrac = Math.max(0, Math.min(0.999, (cur - pSt) / Math.max(0.25, pEn - pSt)));
            let baseW = 0;
            for (let i = 0; i < pLocal; i++)
                baseW += seg.wordCounts[i];
            targetW = baseW + Math.floor(pFrac * wc);
        }
        else {
            const frac = Math.max(0, Math.min(0.999, (cur - seg.start) / Math.max(0.5, seg.end - seg.start)));
            targetW = Math.floor(frac * totalWords);
        }
        offsetInPara = targetW;
        for (let idx = 0; idx < seg.wordCounts.length; idx++) {
            const wc = seg.wordCounts[idx];
            if (offsetInPara < wc || idx === seg.wordCounts.length - 1) {
                targetPara = seg.paraStart + idx;
                break;
            }
            offsetInPara -= wc;
        }
        // Check if (chNum, targetPara, offsetInPara) is currently on screen (handles split paragraphs!)
        const chNum = this.audioTimings.chapter;
        const targetSpread = this.findSpreadForParaWord(chNum, targetPara, offsetInPara);
        if (targetSpread !== -1 && targetSpread !== this.spreadIdx) {
            this.spreadIdx = targetSpread;
            this.renderSpread('flip-next');
        }
        const updatedWords = this.wordSpans.filter((w) => {
            const p = w.closest('.story-p');
            return Number(p?.dataset.ch) === chNum && Number(p?.dataset.pi) === targetPara;
        });
        if (updatedWords.length > 0) {
            let chosen = updatedWords[0];
            for (const w of updatedWords) {
                const pwi = Number(w.dataset.pwi ?? 0);
                if (pwi <= offsetInPara)
                    chosen = w;
                else
                    break;
            }
            const nextWi = Number(chosen.dataset.wi ?? 0);
            if (nextWi !== this.activeWordIdx || !chosen.classList.contains('active-word')) {
                this.setActiveWord(nextWi);
            }
        }
    }
}
window.addEventListener('DOMContentLoaded', () => {
    new BookReaderApp();
});
