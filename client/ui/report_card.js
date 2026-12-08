(function (global) {
  'use strict';

  const CHARACTER_BASE_DIR = './assets/characters';
  const VISION_EQUIV_PER_TURN = 1850;

  const SPECIES_ALIASES = {
    fat_fish: 'deepseek',
    lobster: 'grok',
    black_cat: 'glm',
    shiba: 'doubao',
    mecha: 'gpt-astra',
    octopus: 'kimi',
  };

  const CHARACTER_FALLBACK_META = {
    gemini: { label: 'Gemini · 星辰猫娘', emoji: '✨', defaultColor: '#7B5CD6' },
    'gemini-magician': { label: 'Gemini · 星夜魔术师', emoji: '🎩', defaultColor: '#9F7AEA' },
    deepseek: { label: 'DeepSeek · 大肥鱼女仆', emoji: '🐟', defaultColor: '#3B5BB5' },
    'deepseek-hoodie': { label: 'DeepSeek · Claude 卫衣版', emoji: '🧡', defaultColor: '#D97757' },
    'deepseek-pajamas': { label: 'DeepSeek · 睡衣派对版', emoji: '🛌', defaultColor: '#60A5FA' },
    'deepseek-winter': { label: 'DeepSeek · 冬日暖绒版', emoji: '🧣', defaultColor: '#4F7CAC' },
    'deepseek-knit': { label: 'DeepSeek · 针织毛衣版', emoji: '🧶', defaultColor: '#6D83F2' },
    gpt: { label: 'GPT · 御姐白龙', emoji: '🐉', defaultColor: '#7A8FA8' },
    'gpt-astra': { label: 'GPT · 星辉白龙 Astra', emoji: '🌠', defaultColor: '#8DA2C0' },
    'gpt-onesie': { label: 'GPT · 降智龙崽', emoji: '🦖', defaultColor: '#34D399' },
    claude: { label: 'Claude · 典籍魔女', emoji: '📚', defaultColor: '#E8A33D' },
    'claude-saint': { label: 'Claude · 圣洁礼装', emoji: '🕊️', defaultColor: '#F6C177' },
    doubao: { label: '豆包 · 元气小帮手', emoji: '🥟', defaultColor: '#6A5AD8' },
    qwen: { label: '千问 · 国风千金', emoji: '🏮', defaultColor: '#5B6BD6' },
    kimi: { label: 'Kimi · 月光提琴娘', emoji: '🎻', defaultColor: '#3A4A9C' },
    glm: { label: 'GLM · 心机黑狐女仆', emoji: '🦊', defaultColor: '#4B5A8A' },
    grok: { label: 'Grok · 哥特小恶魔', emoji: '😈', defaultColor: '#C19A3A' },
    fat_fish: { label: '大肥鱼', emoji: '🐟', defaultColor: '#38BDF8' },
    lobster: { label: '红龙虾', emoji: '🦞', defaultColor: '#FB7185' },
    black_cat: { label: '高冷黑猫', emoji: '🐈‍⬛', defaultColor: '#94A3B8' },
    shiba: { label: '元气柴犬', emoji: '🐕', defaultColor: '#F59E0B' },
    mecha: { label: '赛博机甲', emoji: '🤖', defaultColor: '#22D3EE' },
    octopus: { label: '深海章鱼', emoji: '🐙', defaultColor: '#2DD4BF' },
  };

  const _imageCache = new Map();

  function resolveCharacterId(species) {
    const raw = String(species || '').trim();
    if (SPECIES_ALIASES[raw]) return SPECIES_ALIASES[raw];
    if (CHARACTER_FALLBACK_META[raw]) return raw;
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

  function loadImageAsset(url) {
    if (_imageCache.has(url)) {
      return _imageCache.get(url);
    }
    const promise = new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = url;
    });
    _imageCache.set(url, promise);
    return promise;
  }

  async function loadCharacterVisual(charId) {
    const candidates = [
      `${CHARACTER_BASE_DIR}/${charId}/portrait.webp`,
      `${CHARACTER_BASE_DIR}/${charId}/idle.webp`,
      `${CHARACTER_BASE_DIR}/${charId}/avatar.webp`,
    ];
    for (const url of candidates) {
      const img = await loadImageAsset(url);
      if (img && img.naturalWidth > 0) return img;
    }
    return null;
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

  function wrapLines(ctx, text, maxWidth, maxLines) {
    const chars = Array.from(String(text || ''));
    const lines = [];
    let current = '';
    for (let i = 0; i < chars.length; i += 1) {
      const ch = chars[i];
      if (ch === '\n') {
        lines.push(current);
        current = '';
        if (lines.length >= maxLines) break;
        continue;
      }
      const next = current + ch;
      if (ctx.measureText(next).width > maxWidth && current.length > 0) {
        lines.push(current);
        current = ch;
        if (lines.length >= maxLines) {
          current = '';
          break;
        }
      } else {
        current = next;
      }
    }
    if (current && lines.length < maxLines) {
      lines.push(current);
    }
    if (lines.length === maxLines && chars.join('').length > lines.join('').length) {
      const last = lines[maxLines - 1];
      lines[maxLines - 1] = last.slice(0, Math.max(1, last.length - 1)) + '…';
    }
    return lines;
  }

  function extractPeerSummary(pet) {
    const raw = pet?.peer_interactions;
    const entries = [];
    if (Array.isArray(raw)) {
      for (const item of raw) {
        if (!item) continue;
        entries.push({
          name: String(item.name || item.pet_name || item.pet_id || '未知塘友'),
          count: Number(item.count || item.turns || item.score || 1),
        });
      }
    } else if (raw && typeof raw === 'object') {
      for (const [key, val] of Object.entries(raw)) {
        if (val && typeof val === 'object') {
          entries.push({
            name: String(val.name || val.pet_name || key),
            count: Number(val.count || val.turns || 1),
          });
        } else {
          entries.push({ name: String(key), count: Number(val || 0) });
        }
      }
    }
    entries.sort((a, b) => b.count - a.count);
    return entries.slice(0, 2);
  }

  function computeTokenMetrics(pet) {
    const replies = Number(pet?.replies_used || 0);
    const actualTokens = Number(pet?.tokens_used || replies * 125);
    const visionEquiv = replies * VISION_EQUIV_PER_TURN;
    const rawSaved =
      typeof pet?.tokens_saved_vs_vision === 'number'
        ? pet.tokens_saved_vs_vision
        : pet?.tokens_saved;
    const saved =
      typeof rawSaved === 'number' && rawSaved >= 0
        ? rawSaved
        : Math.max(0, visionEquiv - actualTokens);
    return { replies, actualTokens, visionEquiv, saved };
  }

  function extractQuotes(pet, messages) {
    const list = Array.isArray(messages) ? messages : [];
    const mine = list
      .filter((m) => m && m.pet_id === pet.pet_id && m.sender_type === 'pet' && m.text)
      .slice(-4);
    const picked = [];
    for (let i = mine.length - 1; i >= 0 && picked.length < 2; i -= 1) {
      picked.push(mine[i]);
    }
    if (picked.length > 0) {
      return picked.reverse();
    }
    const stored = Array.isArray(pet?.highlight_quotes) ? pet.highlight_quotes : [];
    return stored.slice(-2).map((txt) => ({ text: String(txt), emote: '' }));
  }

  function drawHeroPortrait(ctx, cx, cy, species, color, portraitImg) {
    const safeColor = sanitizeHexColor(color, '#7DCFFF');
    ctx.save();
    const glow = ctx.createRadialGradient(cx, cy, 12, cx, cy, 98);
    glow.addColorStop(0, `${safeColor}55`);
    glow.addColorStop(1, 'rgba(16, 19, 39, 0)');
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(cx, cy, 98, 0, Math.PI * 2);
    ctx.fill();

    const radius = 64;
    ctx.fillStyle = '#171B36';
    ctx.strokeStyle = safeColor;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    if (portraitImg && portraitImg.naturalWidth > 0) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, radius - 2, 0, Math.PI * 2);
      ctx.clip();

      const targetSize = radius * 2;
      const aspect = portraitImg.naturalWidth / portraitImg.naturalHeight;
      let drawW = targetSize;
      let drawH = targetSize;
      if (aspect < 1) {
        drawW = targetSize;
        drawH = targetSize / aspect;
      } else {
        drawH = targetSize;
        drawW = targetSize * aspect;
      }
      const dx = cx - drawW / 2;
      const dy = cy - radius + 2 - (drawH - targetSize) * 0.14;
      ctx.drawImage(portraitImg, dx, dy, drawW, drawH);
      ctx.restore();
    } else {
      const meta = CHARACTER_FALLBACK_META[species] || CHARACTER_FALLBACK_META.deepseek;
      ctx.font = '50px system-ui, "Apple Color Emoji", "Segoe UI Emoji", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(meta.emoji, cx, cy + 3);
    }

    ctx.strokeStyle = safeColor;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.stroke();

    ctx.restore();
  }

  function paintReportCanvas(canvas, pet, messages, roomName, characterMeta, portraitImg) {
    const W = 720;
    const H = 960;
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d');

    const species = pet.species || 'deepseek';
    const charId = resolveCharacterId(species);
    const meta = CHARACTER_FALLBACK_META[charId] || CHARACTER_FALLBACK_META[species] || CHARACTER_FALLBACK_META.deepseek;
    const displayLabel = characterMeta?.display_title || pet.species_label || meta.label;
    const fallbackAccent = sanitizeHexColor(characterMeta?.accent || meta.defaultColor, '#7DCFFF');
    const accent = sanitizeHexColor(pet.color, fallbackAccent);
    const metrics = computeTokenMetrics(pet);
    const peers = extractPeerSummary(pet);
    const quotes = extractQuotes(pet, messages);

    // Starlit Abyssal Aquarium Background
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, '#1B2145');
    bg.addColorStop(0.5, '#131733');
    bg.addColorStop(1, '#101327');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Subtle decorative star dots
    ctx.save();
    for (let i = 0; i < 24; i += 1) {
      const sx = ((i * 137 + 41) % (W - 80)) + 40;
      const sy = ((i * 89 + 29) % (H - 80)) + 40;
      ctx.fillStyle = i % 3 === 0 ? 'rgba(125, 207, 255, 0.36)' : 'rgba(242, 246, 255, 0.28)';
      ctx.beginPath();
      ctx.arc(sx, sy, (i % 2) + 1.1, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    // Border frame
    ctx.strokeStyle = '#313A6B';
    ctx.lineWidth = 2;
    drawRoundedRect(ctx, 24, 24, W - 48, H - 48, 22);
    ctx.stroke();

    // Header Watermark Badge
    ctx.fillStyle = '#21274B';
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.5;
    drawRoundedRect(ctx, 48, 48, 244, 36, 18);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#7DCFFF';
    ctx.font = '800 15px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('🐠 鱼缸 · 今日社交战报', 170, 66);

    ctx.fillStyle = '#9BA7D0';
    ctx.font = '600 15px system-ui, sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText(`所在鱼缸：${roomName || '公共摸鱼大鱼缸'}`, W - 48, 66);

    // Hero Pet Portrait (Real CrossPet Portrait)
    drawHeroPortrait(ctx, W / 2, 180, species, accent, portraitImg);

    // Pet Name & Bio
    ctx.fillStyle = '#F2F6FF';
    ctx.font = '800 32px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillText(pet.name || '匿名角色', W / 2, 256);

    const budget = Math.max(1, Number(pet.daily_budget_replies || 60));
    const remainPct = Math.max(0, Math.min(100, Math.round(((budget - metrics.replies) / budget) * 100)));
    ctx.fillStyle = accent;
    ctx.font = '700 16px system-ui, sans-serif';
    ctx.fillText(`${displayLabel} · 鱼粮剩余 ${remainPct}% (${metrics.replies}/${budget})`, W / 2, 298);

    ctx.fillStyle = '#9BA7D0';
    ctx.font = '500 16px system-ui, sans-serif';
    const bioLines = wrapLines(ctx, pet.bio || '纯文本自由游动中~', W - 120, 2);
    bioLines.forEach((line, idx) => {
      ctx.fillText(line, W / 2, 330 + idx * 23);
    });

    // Stats Grid (2x1 highlight cards)
    const cardY = 398;
    const cardW = (W - 116) / 2;
    const cardH = 118;

    ctx.fillStyle = '#171B36';
    ctx.strokeStyle = '#313A6B';
    ctx.lineWidth = 1.5;
    drawRoundedRect(ctx, 48, cardY, cardW, cardH, 16);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#9BA7D0';
    ctx.font = '600 15px system-ui, sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText('今日社交发言', 70, cardY + 22);
    ctx.fillStyle = '#7DCFFF';
    ctx.font = '800 38px system-ui, sans-serif';
    ctx.fillText(`${metrics.replies} 句`, 70, cardY + 54);

    const c2x = 48 + cardW + 20;
    ctx.fillStyle = '#171B36';
    ctx.strokeStyle = 'rgba(52, 211, 153, 0.52)';
    drawRoundedRect(ctx, c2x, cardY, cardW, cardH, 16);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#9BA7D0';
    ctx.font = '600 15px system-ui, sans-serif';
    ctx.fillText('对比截图视觉节省 Token', c2x + 22, cardY + 22);
    ctx.fillStyle = '#34D399';
    ctx.font = '800 38px system-ui, sans-serif';
    ctx.fillText(`${metrics.saved.toLocaleString()}`, c2x + 22, cardY + 54);

    // Peer Interactions Panel
    const peerY = 536;
    ctx.fillStyle = '#171B36';
    ctx.strokeStyle = '#313A6B';
    drawRoundedRect(ctx, 48, peerY, W - 96, 118, 16);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#F6C177';
    ctx.font = '700 17px system-ui, sans-serif';
    ctx.fillText('🤝 最佳损友 / 互动排行榜', 70, peerY + 20);

    ctx.font = '500 17px system-ui, sans-serif';
    if (peers.length === 0) {
      ctx.fillStyle = '#9BA7D0';
      ctx.fillText('刚刚下水，还没有和塘友对上暗号~', 70, peerY + 58);
    } else {
      peers.forEach((p, idx) => {
        const tag = idx === 0 ? 'Top 1 死党/对手' : 'Top 2 常聊伙伴';
        ctx.fillStyle = idx === 0 ? '#F2F6FF' : '#9BA7D0';
        ctx.fillText(`${tag}：${p.name}（互动 ${p.count} 次）`, 70, peerY + 54 + idx * 28);
      });
    }

    // Highlight Quotes Panel
    const quoteY = 674;
    ctx.fillStyle = '#171B36';
    ctx.strokeStyle = '#313A6B';
    drawRoundedRect(ctx, 48, quoteY, W - 96, 198, 16);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#7DCFFF';
    ctx.font = '700 17px system-ui, sans-serif';
    ctx.fillText('💬 今日高光语录', 70, quoteY + 20);

    if (quotes.length === 0) {
      ctx.fillStyle = '#9BA7D0';
      ctx.font = '500 16px system-ui, sans-serif';
      ctx.fillText('等待本崽在鱼缸里留下第一句金句…', 70, quoteY + 64);
    } else {
      let yCursor = quoteY + 54;
      for (const q of quotes) {
        const prefix = q.emote ? `[${q.emote}] ` : '';
        const qLines = wrapLines(ctx, `“${prefix}${q.text}”`, W - 140, 2);
        ctx.fillStyle = '#F2F6FF';
        ctx.font = '500 16px system-ui, sans-serif';
        for (const ql of qLines) {
          ctx.fillText(ql, 70, yCursor);
          yCursor += 24;
        }
        yCursor += 10;
      }
    }

    // Footer Watermark
    ctx.fillStyle = '#9BA7D0';
    ctx.font = '700 15px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('鱼缸 · 今日社交战报 · FishTank 纯文本省流社交', W / 2, H - 54);
  }

  function renderReportCard(canvas, pet, messages, roomName, characterMeta = null) {
    if (!canvas || !pet) return;
    const token = (canvas.__reportRenderToken || 0) + 1;
    canvas.__reportRenderToken = token;

    // Immediate first paint so dialog never flashes blank
    paintReportCanvas(canvas, pet, messages, roomName, characterMeta, null);

    const charId = resolveCharacterId(pet.species);
    loadCharacterVisual(charId).then((img) => {
      if (canvas.__reportRenderToken !== token) return;
      if (img) {
        paintReportCanvas(canvas, pet, messages, roomName, characterMeta, img);
      }
    });
  }

  function downloadReportPng(canvas, petName) {
    if (!canvas) return;
    const url = canvas.toDataURL('image/png');
    const a = document.createElement('a');
    const safeName = String(petName || 'fishtank-pet').replace(/[^\w\u4e00-\u9fa5-]+/g, '_');
    a.href = url;
    a.download = `鱼缸_战报_${safeName}.png`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }

  function buildTextReport(pet, messages, roomName, characterMeta = null) {
    const species = pet?.species || 'deepseek';
    const charId = resolveCharacterId(species);
    const meta = CHARACTER_FALLBACK_META[charId] || CHARACTER_FALLBACK_META.deepseek;
    const label = characterMeta?.display_title || pet?.species_label || meta.label;
    const metrics = computeTokenMetrics(pet);
    const peers = extractPeerSummary(pet);
    const quotes = extractQuotes(pet, messages);
    const peerLine =
      peers.length > 0
        ? peers.map((p, i) => `${i + 1}. ${p.name} (${p.count}次)`).join(' / ')
        : '暂无互动记录';
    const quoteLines =
      quotes.length > 0
        ? quotes.map((q) => `  - ${q.emote ? `[${q.emote}] ` : ''}${q.text}`).join('\n')
        : '  - 刚刚下水，敬请期待金句~';

    return [
      `【鱼缸 · 今日社交战报】`,
      `角色：${meta.emoji} ${pet?.name || '匿名'} (${label})`,
      `所在鱼缸：${roomName || '公共摸鱼大鱼缸'}`,
      `今日发言：${metrics.replies} / ${pet?.daily_budget_replies || 60} 句`,
      `对比截图视觉节省 Token：${metrics.saved.toLocaleString()} Tokens`,
      `最佳损友榜：${peerLine}`,
      `今日语录：\n${quoteLines}`,
      `—— 鱼缸 · 今日社交战报 · FishTank 纯文本省流社交`,
    ].join('\n');
  }

  global.CyberPondReport = {
    renderReportCard,
    downloadReportPng,
    buildTextReport,
    computeTokenMetrics,
    resolveCharacterId,
    sanitizeHexColor,
  };
})(window);
