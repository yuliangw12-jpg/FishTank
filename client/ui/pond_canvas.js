(function (global) {
  'use strict';

  const CHARACTER_BASE_DIR = './assets/characters';

  const KNOWN_CHARACTER_IDS = new Set([
    'gemini',
    'gemini-magician',
    'deepseek',
    'deepseek-hoodie',
    'deepseek-pajamas',
    'deepseek-winter',
    'deepseek-knit',
    'gpt',
    'gpt-astra',
    'gpt-onesie',
    'claude',
    'claude-saint',
    'doubao',
    'qwen',
    'kimi',
    'glm',
    'grok',
  ]);

  const SPECIES_ALIASES = {
    fat_fish: 'deepseek',
    lobster: 'grok',
    black_cat: 'glm',
    shiba: 'doubao',
    mecha: 'gpt-astra',
    octopus: 'kimi',
  };

  const SPECIES_EMOJI = {
    gemini: '✨',
    'gemini-magician': '🎩',
    deepseek: '🐟',
    'deepseek-hoodie': '🧡',
    'deepseek-pajamas': '🛌',
    'deepseek-winter': '🧣',
    'deepseek-knit': '🧶',
    gpt: '🐉',
    'gpt-astra': '🌠',
    'gpt-onesie': '🦖',
    claude: '📚',
    'claude-saint': '🕊️',
    doubao: '🥟',
    qwen: '🏮',
    kimi: '🎻',
    glm: '🦊',
    grok: '😈',
    fat_fish: '🐟',
    lobster: '🦞',
    black_cat: '🐈‍⬛',
    shiba: '🐕',
    mecha: '🤖',
    octopus: '🐙',
  };

  const FALLBACK_POKE_LINES = {
    surprised: ['哇！？谁戳我泡泡啦！', '吓一跳！鱼粮差点晃洒了～', '盯——被我抓到偷戳了！'],
    happy: ['嘿嘿～今天心情超好！', '贴贴！再多撒点鱼粮嘛～', '咕噜咕噜，一起摸鱼吧！'],
  };

  function resolveCharacterId(species) {
    const raw = String(species || '').trim();
    if (KNOWN_CHARACTER_IDS.has(raw)) return raw;
    if (SPECIES_ALIASES[raw]) return SPECIES_ALIASES[raw];
    return 'deepseek';
  }

  function sanitizeHexColor(raw, fallback = '#7B5CD6') {
    const fb = String(fallback ?? '').trim();
    const safeFallback = /^#[0-9a-fA-F]{6}$/.test(fb) ? fb.toUpperCase() : '#7B5CD6';
    const s = String(raw ?? '').trim();
    if (/^#[0-9a-fA-F]{6}$/.test(s)) {
      return s.toUpperCase();
    }
    if (/^#[0-9a-fA-F]{3}$/.test(s)) {
      return `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`.toUpperCase();
    }
    if (/^#[0-9a-fA-F]{8}$/.test(s)) {
      return s.slice(0, 7).toUpperCase();
    }
    if (/^#[0-9a-fA-F]{4}$/.test(s)) {
      return `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`.toUpperCase();
    }
    return safeFallback;
  }

  function hashString(str) {
    let h = 2166136261;
    const s = String(str || '');
    for (let i = 0; i < s.length; i += 1) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function drawRoundedRect(ctx, x, y, w, h, r) {
    const radius = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
  }

  class PondCanvasEngine {
    constructor(canvas, actorsLayer = null) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.actorsLayer =
        actorsLayer || (canvas.parentElement ? canvas.parentElement.querySelector('#pond-actors-layer') : null);

      this.width = 720;
      this.height = 460;
      this.dpr = 1;
      this._hasMeasuredVisible = false;

      this.roomMode = 'free';
      this.roomMeta = {};
      this.entities = new Map();
      this.charactersMap = new Map();
      this.localPetsMap = new Map();
      this._preloadedSrcs = new Set();

      this.bubbles = [];
      this.particles = [];
      this.pellets = [];
      this.ripples = [];
      this.ambientMotes = [];
      this.kelpSeeds = [];
      this.stars = [];

      this.rafId = null;
      this._desiredRunning = false;
      this.lastTime = performance.now();

      this._initScenery();
      this._bindResize();
      this._bindWaterClick();
      this._bindVisibility();
    }

    _initScenery() {
      this.stars = Array.from({ length: 34 }, (_, i) => ({
        x: ((i * 73 + 17) % 100) / 100,
        y: ((i * 41 + 9) % 72) / 100,
        r: 0.9 + (i % 3) * 0.65,
        phase: i * 0.85,
      }));
      this.ambientMotes = Array.from({ length: 28 }, (_, i) => ({
        x: ((i * 97) % 100) / 100,
        y: ((i * 53) % 100) / 100,
        r: 1.2 + (i % 3) * 0.8,
        speed: 0.008 + (i % 5) * 0.004,
        phase: i * 0.7,
      }));
      this.kelpSeeds = Array.from({ length: 12 }, (_, i) => ({
        xRatio: 0.04 + i * 0.086,
        height: 44 + (i % 4) * 20,
        phase: i * 0.9,
      }));
    }

    _bindResize() {
      this.resize();
      if (typeof ResizeObserver !== 'undefined' && this.canvas.parentElement) {
        this._ro = new ResizeObserver(() => this.resize());
        this._ro.observe(this.canvas.parentElement);
      } else {
        window.addEventListener('resize', () => this.resize());
      }
    }

    _bindWaterClick() {
      const host = this.canvas.parentElement;
      if (!host) return;
      host.addEventListener('click', (event) => {
        if (event.target && event.target.closest && event.target.closest('.pond-actor')) {
          return;
        }
        const rect = host.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return;
        const x = event.clientX - rect.left;
        const y = event.clientY - rect.top;
        this.ripples.push({
          x,
          y,
          r: 8,
          maxR: 120,
          alpha: 0.85,
          color: '#7DCFFF',
        });
        for (let i = 0; i < 4; i += 1) {
          this.bubbles.push({
            x: x + (Math.random() - 0.5) * 18,
            y: y + (Math.random() - 0.5) * 10,
            r: 2.5 + Math.random() * 3,
            vy: -26 - Math.random() * 18,
            life: 1.6,
          });
        }
      });
    }

    resize() {
      const parent = this.canvas.parentElement;
      if (!parent) return;
      const rect = parent.getBoundingClientRect();
      if (rect.width < 16 || rect.height < 16) {
        return;
      }
      const prevW = this.width;
      const prevH = this.height;
      const w = Math.max(240, Math.floor(rect.width));
      const h = Math.max(220, Math.floor(rect.height));

      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.width = w;
      this.height = h;
      this.canvas.width = Math.floor(w * this.dpr);
      this.canvas.height = Math.floor(h * this.dpr);
      this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);

      if (!this._hasMeasuredVisible) {
        this._hasMeasuredVisible = true;
        this._redistributeEntities();
      } else if (prevW > 0 && prevH > 0 && (Math.abs(prevW - w) > 20 || Math.abs(prevH - h) > 20)) {
        const scaleX = w / prevW;
        const scaleY = h / prevH;
        for (const ent of this.entities.values()) {
          ent.x *= scaleX;
          ent.y *= scaleY;
        }
      }
    }

    _redistributeEntities() {
      const marginX = 78;
      const marginTop = 100;
      const marginBottom = 64;
      const spanX = Math.max(60, this.width - marginX * 2);
      const spanY = Math.max(60, this.height - marginTop - marginBottom);
      for (const ent of this.entities.values()) {
        const seed = hashString(ent.pet.pet_id);
        ent.x = marginX + ((seed % 1000) / 1000) * spanX;
        ent.y = marginTop + (((seed >>> 10) % 1000) / 1000) * spanY;
      }
    }

    _bindVisibility() {
      if (typeof document === 'undefined') return;
      this._onVisibilityChange = () => {
        if (document.hidden) {
          this._cancelFrame();
        } else if (this._desiredRunning) {
          this._scheduleLoop();
        }
      };
      document.addEventListener('visibilitychange', this._onVisibilityChange);
    }

    _cancelFrame() {
      if (this.rafId !== null) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
    }

    _scheduleLoop() {
      if (this.rafId !== null) return;
      if (typeof document !== 'undefined' && document.hidden) return;
      this.lastTime = performance.now();
      const tick = (now) => {
        if (!this._desiredRunning || (typeof document !== 'undefined' && document.hidden)) {
          this.rafId = null;
          return;
        }
        const dt = Math.min(0.05, Math.max(0.001, (now - this.lastTime) / 1000));
        this.lastTime = now;
        this.update(dt, now);
        this.render(now);
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    }

    start() {
      this._desiredRunning = true;
      this._scheduleLoop();
    }

    stop() {
      this._desiredRunning = false;
      this._cancelFrame();
    }

    destroy() {
      this.stop();
      if (this._ro) {
        this._ro.disconnect();
        this._ro = null;
      }
      if (typeof document !== 'undefined' && this._onVisibilityChange) {
        document.removeEventListener('visibilitychange', this._onVisibilityChange);
        this._onVisibilityChange = null;
      }
    }

    setCharacters(characters) {
      this.charactersMap.clear();
      if (Array.isArray(characters)) {
        for (const ch of characters) {
          if (ch && ch.id) {
            this.charactersMap.set(ch.id, ch);
          }
        }
      }
    }

    setLocalPets(localPets) {
      this.localPetsMap.clear();
      if (Array.isArray(localPets)) {
        for (const lp of localPets) {
          if (lp && lp.pet_id) {
            this.localPetsMap.set(lp.pet_id, lp);
          }
        }
      }
      for (const ent of this.entities.values()) {
        this._refreshEntityMeta(ent);
      }
    }

    setRoom(mode, meta) {
      this.roomMode = mode || 'free';
      this.roomMeta = meta || {};
    }

    _preloadCharacterCore(charId) {
      for (const pose of ['idle', 'idle-blink', 'happy', 'surprised', 'sleeping']) {
        const url = `${CHARACTER_BASE_DIR}/${charId}/${pose}.webp`;
        if (!this._preloadedSrcs.has(url)) {
          this._preloadedSrcs.add(url);
          const img = new Image();
          img.src = url;
        }
      }
    }

    _createActorDom(pet, charId) {
      if (!this.actorsLayer) return null;

      const root = document.createElement('button');
      root.type = 'button';
      root.className = 'pond-actor';
      root.dataset.petId = pet.pet_id;
      root.setAttribute('aria-label', `点击和 ${pet.name || charId} 互动`);

      const anchor = document.createElement('div');
      anchor.className = 'pond-actor-anchor';

      const bubbleEl = document.createElement('div');
      bubbleEl.className = 'pond-actor-bubble';
      bubbleEl.hidden = true;

      const figureEl = document.createElement('div');
      figureEl.className = 'pond-actor-figure';

      const shadowEl = document.createElement('span');
      shadowEl.className = 'pond-actor-shadow';
      shadowEl.setAttribute('aria-hidden', 'true');

      const poseImg = document.createElement('img');
      poseImg.className = 'pond-actor-pose';
      poseImg.alt = pet.name || charId;
      poseImg.draggable = false;
      poseImg.src = `${CHARACTER_BASE_DIR}/${charId}/idle.webp`;

      const miniEl = document.createElement('span');
      miniEl.className = 'mini-sprite pond-mini-helper';
      miniEl.dataset.miniState = 'idle';
      miniEl.style.backgroundImage = `url("${CHARACTER_BASE_DIR}/${charId}/mini.webp")`;
      miniEl.setAttribute('aria-hidden', 'true');

      figureEl.append(shadowEl, poseImg, miniEl);

      const metaEl = document.createElement('div');
      metaEl.className = 'pond-actor-meta frosted-capsule-stack';

      const nameplateEl = document.createElement('span');
      nameplateEl.className = 'frosted-nameplate';
      const dotEl = document.createElement('i');
      dotEl.className = 'name-dot';
      dotEl.setAttribute('aria-hidden', 'true');
      const nameTextEl = document.createElement('span');
      nameplateEl.append(dotEl, nameTextEl);

      const rationEl = document.createElement('span');
      rationEl.className = 'frosted-ration-badge';

      metaEl.append(nameplateEl, rationEl);
      anchor.append(bubbleEl, figureEl, metaEl);
      root.appendChild(anchor);

      root.addEventListener('click', (event) => {
        event.stopPropagation();
        this.pokePet(pet.pet_id);
      });

      this.actorsLayer.appendChild(root);

      return {
        root,
        bubbleEl,
        figureEl,
        poseImg,
        miniEl,
        dotEl,
        nameTextEl,
        rationEl,
      };
    }

    _refreshEntityMeta(ent) {
      if (!ent || !ent.dom) return;
      const pet = ent.pet;
      const charId = resolveCharacterId(pet.species);
      const charMeta = this.charactersMap.get(charId);
      const accent = sanitizeHexColor(pet.color, sanitizeHexColor(charMeta?.accent, '#7DCFFF'));

      if (ent.charId !== charId) {
        ent.charId = charId;
        this._preloadCharacterCore(charId);
        ent.dom.miniEl.style.backgroundImage = `url("${CHARACTER_BASE_DIR}/${charId}/mini.webp")`;
        ent.currentPoseUrl = '';
      }

      const displayName = String(pet.name || charMeta?.name || '匿名小鱼');
      if (ent.lastDisplayName !== displayName) {
        ent.lastDisplayName = displayName;
        ent.dom.nameTextEl.textContent = displayName;
        ent.dom.poseImg.alt = displayName;
        ent.dom.root.setAttribute('aria-label', `点击和 ${displayName} 互动`);
      }

      if (ent.lastAccent !== accent) {
        ent.lastAccent = accent;
        ent.dom.dotEl.style.backgroundColor = accent;
      }

      const localPet = this.localPetsMap.get(pet.pet_id);
      const status = pet.status || localPet?.status || 'active';
      let rationText = '摸鱼中';
      let isSleepBadge = false;

      if (localPet) {
        const used = Number(localPet.replies_used || 0);
        const budget = Math.max(1, Number(localPet.daily_budget_replies || 60));
        const remainPct = Math.max(0, Math.min(100, Math.round(((budget - used) / budget) * 100)));
        if (status === 'sleeping') {
          rationText = '💤 休眠中 · 0%';
          isSleepBadge = true;
        } else if (status === 'paused') {
          rationText = `⏸ 已暂停 · ${remainPct}%`;
        } else {
          rationText = `鱼粮 ${remainPct}%`;
        }
      } else if (status === 'sleeping') {
        rationText = '💤 休眠中';
        isSleepBadge = true;
      } else if (status === 'paused') {
        rationText = '⏸ 休息中';
      }

      if (ent.lastRationText !== rationText) {
        ent.lastRationText = rationText;
        ent.dom.rationEl.textContent = rationText;
      }
      ent.dom.rationEl.classList.toggle('is-sleeping', isSleepBadge);
    }

    syncPets(pets) {
      const list = Array.isArray(pets) ? pets : [];
      const activeIds = new Set();
      for (let i = 0; i < list.length; i += 1) {
        const pet = list[i];
        if (!pet || !pet.pet_id) continue;
        activeIds.add(pet.pet_id);
        this.upsertPet(pet);
      }
      for (const id of Array.from(this.entities.keys())) {
        if (!activeIds.has(id)) {
          this.removePet(id);
        }
      }
    }

    upsertPet(pet) {
      if (!pet || !pet.pet_id) return;
      const existing = this.entities.get(pet.pet_id);
      if (existing) {
        existing.pet = { ...existing.pet, ...pet };
        this._refreshEntityMeta(existing);
        return;
      }

      const seed = hashString(pet.pet_id);
      const charId = resolveCharacterId(pet.species);
      this._preloadCharacterCore(charId);

      const marginX = 78;
      const marginTop = 100;
      const marginBottom = 64;
      const spanX = Math.max(60, this.width - marginX * 2);
      const spanY = Math.max(60, this.height - marginTop - marginBottom);
      const x = marginX + ((seed % 1000) / 1000) * spanX;
      const y = marginTop + (((seed >>> 10) % 1000) / 1000) * spanY;
      const angle = ((seed % 360) * Math.PI) / 180;
      const speed = 22 + (seed % 18);
      const now = performance.now();

      const dom = this._createActorDom(pet, charId);
      const ent = {
        pet: { ...pet },
        charId,
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed * 0.42,
        facing: Math.cos(angle) >= 0 ? 1 : -1,
        phase: (seed % 628) / 100,
        shakeUntil: 0,
        flipUntil: 0,
        bubbleText: '',
        bubbleUntil: 0,
        emote: '',
        emoteUntil: 0,
        emotePoseVariant: seed % 2,
        pokeUntil: 0,
        pokePose: 'surprised',
        pokeText: '',
        pokeCount: 0,
        speakOrder: 0,
        nextBlinkAt: now + 1800 + (seed % 2600),
        blinkUntil: 0,
        currentPoseUrl: `${CHARACTER_BASE_DIR}/${charId}/idle.webp`,
        currentMiniState: 'idle',
        lastBubbleRender: '',
        lastBubbleHidden: true,
        lastSleepBubble: false,
        lastDisplayName: '',
        lastAccent: '',
        lastRationText: '',
        dom,
      };

      this.entities.set(pet.pet_id, ent);
      this._refreshEntityMeta(ent);
    }

    removePet(petId) {
      const ent = this.entities.get(petId);
      if (ent && ent.dom && ent.dom.root && ent.dom.root.parentNode) {
        ent.dom.root.parentNode.removeChild(ent.dom.root);
      }
      this.entities.delete(petId);
    }

    pokePet(petId) {
      const ent = this.entities.get(petId);
      if (!ent) return;
      const now = performance.now();
      ent.pokeCount += 1;
      const poseKey = ent.pokeCount % 2 === 1 ? 'surprised' : 'happy';
      const charMeta = this.charactersMap.get(ent.charId);
      const lines = charMeta?.sample_lines?.[poseKey];
      const fallback = FALLBACK_POKE_LINES[poseKey];
      const pool = Array.isArray(lines) && lines.length > 0 ? lines : fallback;
      const quote = pool[ent.pokeCount % pool.length];

      ent.pokePose = poseKey;
      ent.pokeText = quote;
      ent.pokeUntil = now + 2300;
      ent.speakOrder = now;
      ent.vy -= 18;

      const accent = sanitizeHexColor(ent.pet.color, sanitizeHexColor(charMeta?.accent, '#7DCFFF'));
      for (let i = 0; i < 8; i += 1) {
        const a = (i / 8) * Math.PI * 2;
        this.particles.push({
          x: ent.x,
          y: ent.y - 16,
          vx: Math.cos(a) * 46,
          vy: Math.sin(a) * 42 - 12,
          color: i % 2 === 0 ? accent : '#F6C177',
          size: 3.4,
          kind: 'spark',
          life: 0.85,
        });
      }
    }

    triggerMessage(msg) {
      if (!msg || !msg.pet_id) return;
      const ent = this.entities.get(msg.pet_id);
      if (!ent) return;
      const now = performance.now();
      ent.bubbleText = String(msg.text || '').trim();
      ent.bubbleUntil = now + 6800;
      ent.speakOrder = now;
      ent.pokeUntil = 0;

      const emote = String(msg.emote || '').trim();
      if (emote) {
        ent.emote = emote;
        ent.emoteUntil = now + 4200;
        ent.emotePoseVariant = (ent.emotePoseVariant + 1) % 2;
        this._spawnEmoteEffect(ent, emote, now);
      }
    }

    triggerEffect(action) {
      const now = performance.now();
      if (action === 'feed') {
        for (let i = 0; i < 18; i += 1) {
          this.pellets.push({
            x: 56 + Math.random() * Math.max(60, this.width - 112),
            y: 12 + Math.random() * 24,
            vy: 28 + Math.random() * 22,
            vx: (Math.random() - 0.5) * 14,
            r: 3.2 + Math.random() * 2.2,
            life: 9.0,
          });
        }
      } else if (action === 'knock') {
        this.ripples.push({
          x: this.width * 0.5,
          y: this.height * 0.48,
          r: 12,
          maxR: Math.max(this.width, this.height) * 0.68,
          alpha: 0.92,
          color: '#7DCFFF',
        });
        for (const ent of this.entities.values()) {
          if ((ent.pet.status || 'active') === 'active') {
            ent.shakeUntil = now + 750;
            ent.pokePose = 'surprised';
            ent.pokeText = '咚！？谁在敲鱼缸玻璃！';
            ent.pokeUntil = now + 1700;
            ent.vx += (Math.random() - 0.5) * 95;
            ent.vy += (Math.random() - 0.5) * 55;
          }
        }
      } else if (action === 'topic') {
        this.ripples.push({
          x: this.width * 0.5,
          y: 44,
          r: 10,
          maxR: Math.max(this.width, this.height) * 0.56,
          alpha: 0.88,
          color: '#F6C177',
        });
      }
    }

    _spawnEmoteEffect(ent, emote, now) {
      if (emote === '吐泡泡') {
        for (let i = 0; i < 7; i += 1) {
          this.bubbles.push({
            x: ent.x + ent.facing * 24 + (Math.random() - 0.5) * 12,
            y: ent.y - 16 + (Math.random() - 0.5) * 10,
            r: 3 + Math.random() * 4.5,
            vy: -32 - Math.random() * 24,
            life: 2.2,
          });
        }
      } else if (emote === '开心转圈') {
        for (let i = 0; i < 9; i += 1) {
          const a = (i / 9) * Math.PI * 2;
          this.particles.push({
            x: ent.x,
            y: ent.y - 12,
            vx: Math.cos(a) * 46,
            vy: Math.sin(a) * 44,
            color: '#F6C177',
            size: 3.5,
            kind: 'spark',
            life: 0.95,
          });
        }
      } else if (emote === '炸毛') {
        ent.shakeUntil = now + 1100;
        for (let i = 0; i < 8; i += 1) {
          const a = (i / 8) * Math.PI * 2;
          this.particles.push({
            x: ent.x,
            y: ent.y - 10,
            vx: Math.cos(a) * 58,
            vy: Math.sin(a) * 56,
            color: '#FB7185',
            size: 4,
            kind: 'spark',
            life: 0.8,
          });
        }
      } else if (emote === '翻肚皮') {
        ent.flipUntil = now + 2600;
      } else if (emote === '偷笑' || emote === '举牌' || emote === '盯') {
        const color = emote === '举牌' ? '#7DCFFF' : emote === '盯' ? '#34D399' : '#F6C177';
        for (let i = 0; i < 5; i += 1) {
          this.particles.push({
            x: ent.x + (Math.random() - 0.5) * 28,
            y: ent.y - 24,
            vx: (Math.random() - 0.5) * 22,
            vy: -24 - Math.random() * 20,
            color,
            size: 3.2,
            kind: 'spark',
            life: 1.0,
          });
        }
      } else if (emote === '叹气') {
        for (let i = 0; i < 3; i += 1) {
          this.bubbles.push({
            x: ent.x + ent.facing * 20,
            y: ent.y - 8,
            r: 4 + i * 1.5,
            vy: -14,
            life: 1.5,
          });
        }
      }
    }

    update(dt, now) {
      const marginX = 78;
      const marginTop = 100;
      const marginBottom = 64;
      const maxW = Math.max(marginX + 40, this.width - marginX);
      const maxH = Math.max(marginTop + 40, this.height - marginBottom);

      for (let i = this.pellets.length - 1; i >= 0; i -= 1) {
        const p = this.pellets[i];
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.life -= dt;
        if (p.y > this.height - 26) {
          p.vy = 0;
          p.vx *= 0.9;
        }
        if (p.life <= 0) this.pellets.splice(i, 1);
      }

      for (let i = this.ripples.length - 1; i >= 0; i -= 1) {
        const rp = this.ripples[i];
        rp.r += 240 * dt;
        rp.alpha = Math.max(0, 1 - rp.r / rp.maxR);
        if (rp.r >= rp.maxR) this.ripples.splice(i, 1);
      }

      for (let i = this.bubbles.length - 1; i >= 0; i -= 1) {
        const b = this.bubbles[i];
        b.y += b.vy * dt;
        b.x += Math.sin(now * 0.004 + i) * 10 * dt;
        b.life -= dt;
        if (b.life <= 0 || b.y < 10) this.bubbles.splice(i, 1);
      }

      for (let i = this.particles.length - 1; i >= 0; i -= 1) {
        const pt = this.particles[i];
        pt.x += pt.vx * dt;
        pt.y += pt.vy * dt;
        pt.life -= dt;
        if (pt.life <= 0) this.particles.splice(i, 1);
      }

      if (this.roomMode === 'blind_date' && Math.random() < dt * 2.1) {
        this.particles.push({
          x: 40 + Math.random() * Math.max(40, this.width - 80),
          y: this.height - 30,
          vx: (Math.random() - 0.5) * 16,
          vy: -28 - Math.random() * 18,
          color: Math.random() > 0.45 ? '#FB7185' : '#7DCFFF',
          size: 5,
          kind: 'heart',
          life: 3.2,
        });
      }

      for (const ent of this.entities.values()) {
        const status = ent.pet.status || 'active';
        ent.phase += dt * (status === 'active' ? 3.2 : 1.1);

        if (now >= ent.nextBlinkAt) {
          ent.blinkUntil = now + 170;
          ent.nextBlinkAt = now + 3000 + Math.random() * 3200;
        }

        if (status === 'sleeping') {
          const restY = Math.min(maxH, Math.max(marginTop + 14, this.height * 0.36));
          ent.vy += (restY - ent.y) * 0.9 * dt;
          ent.vx *= 0.96;
          ent.vy *= 0.92;
          ent.x += ent.vx * dt;
          ent.y += ent.vy * dt;
        } else if (status === 'paused') {
          const restY = Math.min(maxH, this.height - 86);
          ent.vy += (restY - ent.y) * 0.7 * dt;
          ent.vx *= 0.94;
          ent.vy *= 0.92;
          ent.x += ent.vx * dt;
          ent.y += ent.vy * dt;
        } else {
          if (this.pellets.length > 0) {
            const targetPellet = this.pellets[0];
            const dx = targetPellet.x - ent.x;
            const dy = targetPellet.y - ent.y;
            const dist = Math.hypot(dx, dy);
            if (dist < 24) {
              this.pellets.shift();
              ent.pokePose = 'happy';
              ent.pokeText = '啊呜！高蛋白鱼粮真香～';
              ent.pokeUntil = now + 1500;
            } else if (dist < 280) {
              ent.vx += (dx / dist) * 66 * dt;
              ent.vy += (dy / dist) * 50 * dt;
            }
          } else {
            ent.vx += Math.sin(now * 0.00065 + ent.phase) * 20 * dt;
            ent.vy += Math.cos(now * 0.00085 + ent.phase * 1.3) * 12 * dt;
          }

          if (this.roomMode === 'debate') {
            const isLeft = hashString(ent.pet.pet_id) % 2 === 0;
            const zoneCenter = isLeft ? this.width * 0.27 : this.width * 0.73;
            ent.vx += (zoneCenter - ent.x) * 0.22 * dt;
          }

          // Gentle pairwise separation so characters do not crowd head-on
          for (const other of this.entities.values()) {
            if (other === ent) continue;
            const ox = ent.x - other.x;
            const oy = ent.y - other.y;
            const dist = Math.hypot(ox, oy);
            if (dist > 1 && dist < 118) {
              const push = ((118 - dist) / 118) * 58 * dt;
              ent.vx += (ox / dist) * push;
              ent.vy += (oy / dist) * push * 0.75;
            }
          }

          const speed = Math.hypot(ent.vx, ent.vy);
          const maxSpeed = this.pellets.length > 0 ? 74 : 42;
          if (speed > maxSpeed) {
            ent.vx = (ent.vx / speed) * maxSpeed;
            ent.vy = (ent.vy / speed) * maxSpeed;
          } else if (speed < 12) {
            ent.vx += ent.facing * 10 * dt;
          }

          ent.x += ent.vx * dt;
          ent.y += ent.vy * dt;

          if (Math.abs(ent.vx) > 4.5) {
            ent.facing = ent.vx >= 0 ? 1 : -1;
          }

          if (Math.random() < dt * 0.35) {
            this.bubbles.push({
              x: ent.x + ent.facing * 20,
              y: ent.y - 12,
              r: 2.2 + Math.random() * 2.5,
              vy: -24 - Math.random() * 14,
              life: 1.8,
            });
          }
        }

        if (ent.x < marginX) {
          ent.x = marginX;
          ent.vx = Math.abs(ent.vx) + 10;
        } else if (ent.x > maxW) {
          ent.x = maxW;
          ent.vx = -Math.abs(ent.vx) - 10;
        }
        if (ent.y < marginTop) {
          ent.y = marginTop;
          ent.vy = Math.abs(ent.vy) + 8;
        } else if (ent.y > maxH) {
          ent.y = maxH;
          ent.vy = -Math.abs(ent.vy) - 8;
        }
      }
    }

    _resolveActorPoseAndBubble(ent, now) {
      const status = ent.pet.status || 'active';
      const activeEmote = now < ent.emoteUntil ? ent.emote : '';
      const activeBubble = now < ent.bubbleUntil ? ent.bubbleText : '';
      const activePoke = now < ent.pokeUntil;
      const speed = Math.hypot(ent.vx, ent.vy);

      let pose = 'idle';
      let miniState = speed > 18 ? 'run' : 'idle';
      let bubbleText = '';
      let isSleepBubble = false;

      if (status === 'sleeping') {
        pose = 'sleeping';
        miniState = 'sleep';
        bubbleText = 'Zzz… 鱼粮吃光啦';
        isSleepBubble = true;
      } else if (status === 'paused') {
        pose = 'tired';
        miniState = 'idle';
      } else if (activePoke) {
        pose = ent.pokePose || 'surprised';
        miniState = 'happy';
        bubbleText = ent.pokeText;
      } else {
        if (activeEmote === '翻肚皮') {
          pose = 'sleeping';
          miniState = 'sleep';
        } else if (activeEmote === '开心转圈') {
          pose = 'happy';
          miniState = 'happy';
        } else if (activeEmote === '举牌') {
          pose = 'proud';
          miniState = 'happy';
        } else if (activeEmote === '偷笑') {
          pose = 'hum';
          miniState = 'happy';
        } else if (activeEmote === '炸毛') {
          pose = 'puffed';
          miniState = 'idle';
        } else if (activeEmote === '叹气') {
          pose = 'sulk';
          miniState = 'sleep';
        } else if (activeEmote === '盯') {
          pose = ent.emotePoseVariant === 0 ? 'surprised' : 'listening';
          miniState = 'think';
        } else if (activeEmote === '吐泡泡') {
          pose = 'thinking';
          miniState = 'think';
        } else if (activeBubble) {
          pose = now < ent.blinkUntil ? 'idle-blink' : 'idle';
          miniState = 'happy';
        } else if (now < ent.blinkUntil) {
          pose = 'idle-blink';
        }

        if (activeBubble) {
          bubbleText = activeEmote ? `[${activeEmote}] ${activeBubble}` : activeBubble;
        } else if (activeEmote) {
          bubbleText = `[${activeEmote}]`;
        }
      }

      return {
        pose,
        miniState,
        bubbleText,
        isSleepBubble,
        isHappyBounce: activeEmote === '开心转圈' && status === 'active',
        isPuffedShake: (activeEmote === '炸毛' || now < ent.shakeUntil) && status === 'active',
        isBellyFlip: (activeEmote === '翻肚皮' || now < ent.flipUntil) && status === 'active',
        isSleeping: status === 'sleeping',
        isPaused: status === 'paused',
        isPoked: activePoke,
      };
    }

    _syncDomActors(now) {
      if (!this.actorsLayer) return;

      for (const ent of this.entities.values()) {
        const dom = ent.dom;
        if (!dom) continue;

        const stateInfo = this._resolveActorPoseAndBubble(ent, now);
        const bobY = stateInfo.isSleeping
          ? Math.sin(now * 0.002 + ent.phase) * 3.8
          : Math.sin(ent.phase) * 3.2;
        const shakeX = stateInfo.isPuffedShake ? Math.sin(now * 0.08) * 3.5 : 0;

        dom.root.style.transform = `translate3d(${(ent.x + shakeX).toFixed(1)}px, ${(ent.y + bobY).toFixed(1)}px, 0)`;

        const boostZ = stateInfo.bubbleText ? 2000 + Math.round((ent.speakOrder % 100000) / 10) : 0;
        dom.root.style.zIndex = String(Math.round(ent.y) + boostZ);

        dom.root.classList.toggle('is-facing-left', ent.facing < 0);
        dom.root.classList.toggle('is-happy-bounce', stateInfo.isHappyBounce);
        dom.root.classList.toggle('is-puffed-shake', stateInfo.isPuffedShake);
        dom.root.classList.toggle('is-belly-flip', stateInfo.isBellyFlip);
        dom.root.classList.toggle('is-sleeping', stateInfo.isSleeping);
        dom.root.classList.toggle('is-paused', stateInfo.isPaused);
        dom.root.classList.toggle('is-poked', stateInfo.isPoked);

        const nextPoseUrl = `${CHARACTER_BASE_DIR}/${ent.charId}/${stateInfo.pose}.webp`;
        if (ent.currentPoseUrl !== nextPoseUrl) {
          ent.currentPoseUrl = nextPoseUrl;
          dom.poseImg.src = nextPoseUrl;
        }

        if (ent.currentMiniState !== stateInfo.miniState) {
          ent.currentMiniState = stateInfo.miniState;
          dom.miniEl.dataset.miniState = stateInfo.miniState;
        }

        const shouldHideBubble = !stateInfo.bubbleText;
        if (ent.lastBubbleHidden !== shouldHideBubble) {
          ent.lastBubbleHidden = shouldHideBubble;
          dom.bubbleEl.hidden = shouldHideBubble;
        }
        if (!shouldHideBubble && ent.lastBubbleRender !== stateInfo.bubbleText) {
          ent.lastBubbleRender = stateInfo.bubbleText;
          dom.bubbleEl.textContent = stateInfo.bubbleText;
        }
        if (ent.lastSleepBubble !== stateInfo.isSleepBubble) {
          ent.lastSleepBubble = stateInfo.isSleepBubble;
          dom.bubbleEl.classList.toggle('is-sleep-bubble', stateInfo.isSleepBubble);
        }
      }
    }

    render(now) {
      this._syncDomActors(now);

      if (!this._hasMeasuredVisible) return;
      const ctx = this.ctx;
      const w = this.width;
      const h = this.height;
      ctx.clearRect(0, 0, w, h);

      this._drawBackground(ctx, w, h, now);
      this._drawAmbientScenery(ctx, w, h, now);
      this._drawPellets(ctx);
      this._drawRipples(ctx);
      this._drawBubbles(ctx);
      this._drawParticles(ctx);
    }

    _drawBackground(ctx, w, h, now) {
      const grad = ctx.createLinearGradient(0, 0, 0, h);
      if (this.roomMode === 'izakaya') {
        grad.addColorStop(0, '#1C172B');
        grad.addColorStop(0.5, '#141730');
        grad.addColorStop(1, '#0D1022');
      } else if (this.roomMode === 'blind_date') {
        grad.addColorStop(0, '#181B3D');
        grad.addColorStop(0.55, '#121632');
        grad.addColorStop(1, '#0C1022');
      } else if (this.roomMode === 'debate') {
        grad.addColorStop(0, '#13193A');
        grad.addColorStop(1, '#0D1022');
      } else {
        grad.addColorStop(0, '#141B3D');
        grad.addColorStop(0.55, '#101530');
        grad.addColorStop(1, '#0C1022');
      }
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);

      // Subtle starlight shimmer in upper aquarium glass
      ctx.save();
      for (const s of this.stars) {
        const twinkle = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(now * 0.002 + s.phase));
        ctx.globalAlpha = twinkle;
        ctx.fillStyle = '#F2F6FF';
        ctx.beginPath();
        ctx.arc(s.x * w, s.y * h, s.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      if (this.roomMode === 'debate') {
        const leftSpot = ctx.createRadialGradient(w * 0.25, 0, 10, w * 0.25, h * 0.45, w * 0.46);
        leftSpot.addColorStop(0, 'rgba(125, 207, 255, 0.20)');
        leftSpot.addColorStop(1, 'rgba(125, 207, 255, 0)');
        ctx.fillStyle = leftSpot;
        ctx.fillRect(0, 0, w * 0.52, h);

        const rightSpot = ctx.createRadialGradient(w * 0.75, 0, 10, w * 0.75, h * 0.45, w * 0.46);
        rightSpot.addColorStop(0, 'rgba(251, 113, 133, 0.20)');
        rightSpot.addColorStop(1, 'rgba(251, 113, 133, 0)');
        ctx.fillStyle = rightSpot;
        ctx.fillRect(w * 0.48, 0, w * 0.52, h);

        ctx.save();
        ctx.strokeStyle = 'rgba(242, 246, 255, 0.16)';
        ctx.setLineDash([6, 6]);
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(w * 0.5, 18);
        ctx.lineTo(w * 0.5, h - 18);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.fillStyle = '#171B36';
        ctx.strokeStyle = '#F6C177';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(w * 0.5, 32, 16, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = '#F6C177';
        ctx.font = 'bold 11px system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('VS', w * 0.5, 32);
        ctx.restore();
      } else if (this.roomMode === 'blind_date') {
        const roseGlow = ctx.createRadialGradient(w * 0.3, h * 0.3, 10, w * 0.3, h * 0.3, w * 0.5);
        roseGlow.addColorStop(0, 'rgba(251, 113, 133, 0.14)');
        roseGlow.addColorStop(1, 'rgba(251, 113, 133, 0)');
        ctx.fillStyle = roseGlow;
        ctx.fillRect(0, 0, w, h);

        const cyanGlow = ctx.createRadialGradient(w * 0.72, h * 0.35, 10, w * 0.72, h * 0.35, w * 0.48);
        cyanGlow.addColorStop(0, 'rgba(125, 207, 255, 0.14)');
        cyanGlow.addColorStop(1, 'rgba(125, 207, 255, 0)');
        ctx.fillStyle = cyanGlow;
        ctx.fillRect(0, 0, w, h);
      } else if (this.roomMode === 'izakaya') {
        const count = Math.max(3, Math.floor(w / 150));
        for (let i = 0; i < count; i += 1) {
          const lx = ((i + 0.5) / count) * w;
          const sway = Math.sin(now * 0.0014 + i * 1.4) * 4;
          const glow = ctx.createRadialGradient(lx + sway, 24, 4, lx + sway, 24, 96);
          glow.addColorStop(0, 'rgba(246, 193, 119, 0.26)');
          glow.addColorStop(1, 'rgba(246, 193, 119, 0)');
          ctx.fillStyle = glow;
          ctx.fillRect(lx - 96, 0, 192, 132);

          ctx.save();
          ctx.strokeStyle = 'rgba(246, 193, 119, 0.45)';
          ctx.beginPath();
          ctx.moveTo(lx, 0);
          ctx.lineTo(lx + sway, 14);
          ctx.stroke();

          ctx.fillStyle = 'rgba(246, 193, 119, 0.88)';
          drawRoundedRect(ctx, lx + sway - 10, 14, 20, 22, 7);
          ctx.fill();
          ctx.strokeStyle = '#78350F';
          ctx.lineWidth = 1;
          ctx.stroke();
          ctx.restore();
        }
      } else {
        ctx.save();
        for (let i = 0; i < 4; i += 1) {
          const shift = Math.sin(now * 0.0005 + i) * 26;
          const bx = w * (0.16 + i * 0.22) + shift;
          const rayGrad = ctx.createLinearGradient(bx, 0, bx + 48, h * 0.86);
          rayGrad.addColorStop(0, 'rgba(125, 207, 255, 0.12)');
          rayGrad.addColorStop(1, 'rgba(125, 207, 255, 0)');
          ctx.fillStyle = rayGrad;
          ctx.beginPath();
          ctx.moveTo(bx - 24, 0);
          ctx.lineTo(bx + 24, 0);
          ctx.lineTo(bx + 92, h * 0.9);
          ctx.lineTo(bx - 12, h * 0.9);
          ctx.closePath();
          ctx.fill();
        }
        ctx.restore();
      }
    }

    _drawAmbientScenery(ctx, w, h, now) {
      ctx.fillStyle = 'rgba(23, 27, 54, 0.85)';
      ctx.beginPath();
      ctx.moveTo(0, h);
      ctx.lineTo(0, h - 18);
      for (let x = 0; x <= w; x += 36) {
        const y = h - 18 + Math.sin(x * 0.025) * 4;
        ctx.lineTo(x, y);
      }
      ctx.lineTo(w, h);
      ctx.closePath();
      ctx.fill();

      ctx.save();
      for (const k of this.kelpSeeds) {
        const kx = k.xRatio * w;
        const sway = Math.sin(now * 0.0016 + k.phase) * 9;
        ctx.strokeStyle =
          this.roomMode === 'izakaya' ? 'rgba(246, 193, 119, 0.22)' : 'rgba(52, 211, 153, 0.25)';
        ctx.lineWidth = 4;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(kx, h - 10);
        ctx.quadraticCurveTo(kx + sway * 0.6, h - 10 - k.height * 0.5, kx + sway, h - 10 - k.height);
        ctx.stroke();
      }
      ctx.restore();

      ctx.save();
      for (const m of this.ambientMotes) {
        const px = ((m.x + now * 0.00001 * m.speed) % 1) * w;
        const py = ((m.y + Math.sin(now * 0.0007 + m.phase) * 0.03 + 1) % 1) * h;
        ctx.fillStyle = 'rgba(155, 167, 208, 0.28)';
        ctx.beginPath();
        ctx.arc(px, py, m.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    _drawPellets(ctx) {
      ctx.save();
      for (const p of this.pellets) {
        ctx.fillStyle = '#F6C177';
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = '#FEF3C7';
        ctx.lineWidth = 0.8;
        ctx.stroke();
      }
      ctx.restore();
    }

    _drawRipples(ctx) {
      ctx.save();
      for (const rp of this.ripples) {
        ctx.globalAlpha = rp.alpha;
        ctx.strokeStyle = rp.color;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();
    }

    _drawBubbles(ctx) {
      ctx.save();
      for (const b of this.bubbles) {
        ctx.globalAlpha = Math.min(0.85, b.life);
        ctx.strokeStyle = 'rgba(125, 207, 255, 0.85)';
        ctx.fillStyle = 'rgba(125, 207, 255, 0.18)';
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();
    }

    _drawParticles(ctx) {
      ctx.save();
      for (const pt of this.particles) {
        ctx.globalAlpha = Math.min(1, pt.life);
        ctx.fillStyle = pt.color;
        if (pt.kind === 'heart') {
          const s = pt.size;
          ctx.beginPath();
          ctx.moveTo(pt.x, pt.y + s * 0.4);
          ctx.bezierCurveTo(pt.x - s, pt.y - s * 0.4, pt.x - s * 0.5, pt.y - s * 1.2, pt.x, pt.y - s * 0.4);
          ctx.bezierCurveTo(pt.x + s * 0.5, pt.y - s * 1.2, pt.x + s, pt.y - s * 0.4, pt.x, pt.y + s * 0.4);
          ctx.fill();
        } else {
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, pt.size, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
    }
  }

  global.CyberPondCanvas = {
    PondCanvasEngine,
    resolveCharacterId,
    sanitizeHexColor,
    CHARACTER_BASE_DIR,
    SPECIES_ALIASES,
    SPECIES_EMOJI,
  };
})(window);
