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
            this.populateChapterGrid();
            const savedPage = Number(localStorage.getItem('hp_page_idx') || 0);
            this.buildBook();
            this.spreadIdx = Math.min(savedPage, Math.max(0, this.pages.length - 1));
            this.renderSpread();
        }
        catch (err) {
            this.slotLeft.innerHTML = `<div class="loading-screen">Could not load book data.<br/>${String(err)}</div>`;
        }
    }
    registerServiceWorker() {
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.register('./sw.js').catch(() => {
                /* ignore offline dev registration errors */
            });
        }
    }
    populateChapterGrid() {
        const grid = document.getElementById('chapterGrid');
        if (!grid)
            return;
        grid.innerHTML = this.chapters
            .map((ch) => `<button class="ch-chip" data-jump="${ch.key}"><strong>Baab ${ch.num}</strong><br/>${this.currentLang === 'en' ? ch.enTitle : ch.hiTitle}</button>`)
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
        // PWA Install prompt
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
        // Keyboard navigation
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
                if (this.fingerEnabled) {
                    this.toggleAutoPlay();
                }
                else {
                    this.nextPage();
                }
            }
        });
        // Touch: Finger follow when Finger Mode is active, swipe to turn pages otherwise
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
        // Desktop mouse hover/drag follow when Finger Mode is on and paused
        this.bookWrap.addEventListener('mousemove', (e) => {
            if (this.fingerEnabled && !this.fingerPlaying) {
                this.trackPointerToWord(e.clientX, e.clientY);
            }
        });
        // Click inside book pages (TOC links, Open button, or word tap in Finger Mode)
        this.bookWrap.addEventListener('click', (e) => {
            const target = e.target;
            const jumpBtn = target.closest('[data-goto]');
            if (jumpBtn?.dataset.goto) {
                this.goToKey(jumpBtn.dataset.goto);
                return;
            }
            const wordEl = target.closest('.rw');
            if (this.fingerEnabled && wordEl && wordEl.dataset.wi) {
                this.setActiveWord(Number(wordEl.dataset.wi));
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
        const items = ch[this.currentLang].map((x) => ({ ...x }));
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
            return header + chunks.map((c) => (c.raw ? c.raw : `<p class="${c.cls}">${c.html}</p>`)).join('');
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
            const cls = item.isFirst ? 'story-p no-indent dropcap' : item.cont ? 'story-p cont' : 'story-p';
            const candidate = [...currentChunks, { cls, html: pHtml }];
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
                    if (this.measureFit(box, renderChunks([...currentChunks, { cls, html: partHtml }], isFirstPage), pageH)) {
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
                    currentChunks.push({ cls, html: headPart });
                    chPages.push({
                        key: isFirstPage ? ch.key : null,
                        head: isFirstPage ? '' : null,
                        html: renderChunks(currentChunks, isFirstPage),
                    });
                    isFirstPage = false;
                    currentChunks = [];
                    items[i] = { kind: 'para', html: tailPart, isFirst: false, cont: true };
                }
                else {
                    if (currentChunks.length === 0) {
                        currentChunks.push({ cls, html: pHtml });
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
                &bull; Tap <strong>&#128070; Finger</strong> below to read with our childhood fingertip guide!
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
                &bull; Neeche <strong>&#128070; Finger</strong> button dabakar ungli rakh kar padhne ka maza lein!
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
    wrapWordsForFingerGuide() {
        this.wordSpans = [];
        const containers = this.isSingle ? [this.slotLeft] : [this.slotLeft, this.slotRight];
        let counter = 0;
        for (const container of containers) {
            const paras = container.querySelectorAll('.story-p');
            paras.forEach((pEl) => {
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
        this.wrapWordsForFingerGuide();
        if (this.fingerEnabled) {
            this.setActiveWord(0);
        }
        else {
            this.fingerCursor.classList.remove('visible');
        }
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
    // --- Finger-Tip Reading Guide Methods ---
    toggleFingerMode() {
        this.fingerEnabled = !this.fingerEnabled;
        this.btnFinger.classList.toggle('active', this.fingerEnabled);
        this.fingerBar.classList.toggle('open', this.fingerEnabled);
        document.body.classList.toggle('finger-enabled', this.fingerEnabled);
        if (this.fingerEnabled) {
            if (this.wordSpans.length === 0) {
                this.goToKey('ch1');
            }
            else {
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
}
window.addEventListener('DOMContentLoaded', () => {
    new BookReaderApp();
});
