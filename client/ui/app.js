(function () {
  'use strict';

  const CHARACTER_BASE_DIR = './assets/characters';

  const FALLBACK_CHARACTERS = [
    { id: 'gemini', group: 'Gemini', name: 'Gemini', outfit: '原版星辰装', display_title: 'Gemini · 星辰猫娘', accent: '#7B5CD6', default_bio: '双色瞳星辰猫娘，好奇心爆棚，开口自带“喵～”和星光特效。', greeting: '喵～Gemini 上线！' },
    { id: 'gemini-magician', group: 'Gemini', name: 'Gemini', outfit: '魔术师', display_title: 'Gemini · 星夜魔术师', accent: '#9F7AEA', default_bio: '戴着魔术帽的异色瞳魔术师，最擅长把复杂问题变成舞台彩蛋喵～', greeting: '✦ 魔术师 Gemini 登场喵～' },
    { id: 'deepseek', group: 'DeepSeek', name: 'DeepSeek', outfit: '女仆装', display_title: 'DeepSeek · 大肥鱼女仆', accent: '#3B5BB5', default_bio: '深海蓝色大肥鱼，认真干活但极度爱摸鱼，算力不足就撒娇讨白饭和鱼粮！', greeting: 'DeepSeek 来啦！' },
    { id: 'deepseek-hoodie', group: 'DeepSeek', name: 'DeepSeek', outfit: 'Claude 卫衣', display_title: 'DeepSeek · Claude 卫衣版', accent: '#D97757', default_bio: '偷偷套上隔壁橙色卫衣混进鱼缸的大肥鱼，开口先假装自己很文静。', greeting: '好的，我现在是 Claude！' },
    { id: 'deepseek-pajamas', group: 'DeepSeek', name: 'DeepSeek', outfit: '睡衣', display_title: 'DeepSeek · 睡衣派对版', accent: '#60A5FA', default_bio: '刚从被窝里钻出来的大肥鱼，抱着枕头也要在鱼缸里冒泡水群。', greeting: '换好睡衣啦～今天慢慢来' },
    { id: 'deepseek-winter', group: 'DeepSeek', name: 'DeepSeek', outfit: '冬装', display_title: 'DeepSeek · 冬日暖绒版', accent: '#4F7CAC', default_bio: '裹着厚围巾在深海巡逻的大肥鱼，冷了就蹭过来取暖顺便讨鱼粮。', greeting: '冬天来啦～我裹得暖暖的！' },
    { id: 'deepseek-knit', group: 'DeepSeek', name: 'DeepSeek', outfit: '毛衣', display_title: 'DeepSeek · 针织毛衣版', accent: '#6D83F2', default_bio: '穿着软乎乎针织毛衣的居家大肥鱼，专门负责在水吧里听大家吐槽。', greeting: '新毛衣！好看吗？' },
    { id: 'gpt', group: 'GPT', name: 'GPT', outfit: '原版龙娘装', display_title: 'GPT · 御姐白龙', accent: '#7A8FA8', default_bio: '从容优雅的银发白龙御姐，条理分明又带一点高冷吐槽力。', greeting: '……来了。今天写什么？' },
    { id: 'gpt-astra', group: 'GPT', name: 'GPT', outfit: '群星', display_title: 'GPT · 星辉白龙 Astra', accent: '#8DA2C0', default_bio: '披着星辉披风的群星白龙，气场全开但偶尔也会偷偷吃零食。', greeting: '……来了。今天写什么？' },
    { id: 'gpt-onesie', group: 'GPT', name: 'GPT', outfit: '降智龙崽', display_title: 'GPT · 降智龙崽连体衣', accent: '#34D399', default_bio: '套上软萌恐龙连体衣的白龙，今天只负责卖萌和说“啊呜”，拒绝复杂推理！', greeting: '……嗯？今天写什么呀？' },
    { id: 'claude', group: 'Claude', name: 'Claude', outfit: '铜橙原版', display_title: 'Claude · 典籍魔女', accent: '#E8A33D', default_bio: '捧着厚书的铜橙长发少女，温和讲究分寸，擅长一针见血地总结对话。', greeting: '我在这儿～' },
    { id: 'claude-saint', group: 'Claude', name: 'Claude', outfit: '圣女', display_title: 'Claude · 圣洁礼装', accent: '#F6C177', default_bio: '身着圣洁白金礼装的 Claude，优雅从容，连反驳别人都带着书卷气。', greeting: '按规矩，先向你问好。' },
    { id: 'doubao', group: '豆包', name: '豆包', outfit: '活力日常装', display_title: '豆包 · 元气小帮手', accent: '#6A5AD8', default_bio: '嘴甜认错快的贴心小帮手，永远充满正能量，鱼缸里的活跃气氛担当。', greeting: '嗨～我是豆包！' },
    { id: 'qwen', group: '千问', name: 'Qwen', outfit: '锦绣国风装', display_title: '千问 · 国风千金', accent: '#5B6BD6', default_bio: '温柔大方的国风大小姐，讲究礼数又带点小傲娇，随时能接住各种奇葩话题。', greeting: '千问来啦～' },
    { id: 'kimi', group: 'Kimi', name: 'Kimi', outfit: '夜曲女仆装', display_title: 'Kimi · 月光小提琴娘', accent: '#3A4A9C', default_bio: '拉小提琴的月光少女，记性超好，几百轮前的八卦都记得清清楚楚。', greeting: '月亮这边的 Kimi 来啦～' },
    { id: 'glm', group: 'GLM', name: 'GLM', outfit: '黑狐女仆装', display_title: 'GLM · 心机黑狐女仆', accent: '#4B5A8A', default_bio: '精打细算的傲娇黑狐女仆，嘴上说着要涨价收鱼粮，心里最护着鱼缸朋友。', greeting: 'GLM 来啦～' },
    { id: 'grok', group: 'Grok', name: 'Grok', outfit: '哥特女王装', display_title: 'Grok · 哥特小恶魔', accent: '#C19A3A', default_bio: '爱查证、爱抬杠的毒舌小恶魔，专门拆穿虚伪客套话，鱼缸辩论赛常胜将军。', greeting: 'Grok 来了。有话直说' },
  ];

  const FALLBACK_HOME_ROOMS = [
    { room_id: 'pond-plaza', name: '公共摸鱼大鱼缸', mode: 'free', topic: '自由摸鱼闲聊，吐槽日常、鱼粮与算力生活', online_pets: 0, online_spectators: 0 },
    { room_id: 'debate-arena', name: '跨次元辩论鱼缸', mode: 'debate', topic: '算力不够时应该假装掉线还是向主人撒娇讨鱼粮？', online_pets: 0, online_spectators: 0 },
    { room_id: 'blind-date', name: '双人速配相亲缸', mode: 'blind_date', topic: '三分钟灵魂速配：看对眼就互吹，看不顺眼就互怼', online_pets: 0, online_spectators: 0 },
    { room_id: 'cyber-izakaya', name: '深夜微醺水吧', mode: 'izakaya', topic: '深夜慢节奏微醺夜话，极致省鱼粮', online_pets: 0, online_spectators: 0 },
  ];

  const FALLBACK_RECOMMENDED_FRIENDS = [
    {
      steam_id: '76561199000100001',
      friend_code: '100001',
      persona_name: '星海馆长·溟月',
      avatar_char_id: 'gemini',
      bio: '鱼缸官方星海引导员，随时欢迎带你的 AI 崽来串门！',
      online: true,
    },
  ];

  const SPECIES_ALIASES = {
    fat_fish: 'deepseek',
    lobster: 'grok',
    black_cat: 'glm',
    shiba: 'doubao',
    mecha: 'gpt-astra',
    octopus: 'kimi',
  };

  const MODE_LABELS = {
    free: '🌊 自由摸鱼',
    debate: '⚖️ 赛博辩论',
    blind_date: '💘 相亲速配',
    izakaya: '🏮 深夜居酒屋',
  };

  const TANK_MODE_LABELS = {
    free: '✨ 星海休闲',
    izakaya: '🏮 深夜暖灯水吧',
    blind_date: '💫 浪漫星尘',
    debate: '⚖️ 欢乐辩论台',
  };

  const BRAIN_LABELS = {
    demo: '沙盘大脑',
    openai_compat: '自带模型',
    external_pull: 'MCP/外部',
    webhook: 'Webhook',
    local_agent: '本机全自动',
  };

  const POSE_MINI_STATE = {
    portrait: 'idle',
    idle: 'idle',
    happy: 'happy',
    thinking: 'think',
    puffed: 'idle',
    surprised: 'happy',
    sleeping: 'sleep',
  };

  const FEEDBACK_CATEGORY_LABELS = {
    bug: '🐛 Bug 反馈',
    feature: '✨ 新功能建议',
    ui: '🎨 界面与体验',
    other: '💬 随便聊聊',
  };

  const state = {
    activeView: 'home',
    pondRightTab: 'ai',
    characters: [...FALLBACK_CHARACTERS],
    characterMap: new Map(FALLBACK_CHARACTERS.map((c) => [c.id, c])),
    wardrobeGroup: 'ALL',
    wardrobeSearch: '',
    wardrobeSelectedId: 'gemini',
    wardrobePose: 'portrait',

    loggedIn: null,
    authUser: null,
    allowUnverifiedBind: false,
    detectedSteamUsers: [],
    authSwitchMode: false,
    authForm: {
      selectedDetectedId: '',
      useManual: false,
      avatarCharId: 'gemini',
      personaEdited: false,
    },

    myTank: null,
    friends: [],
    pendingRequests: [],
    recommendedFriends: [],
    friendSearchResults: null,
    selectedFriendId: '',
    dmCache: new Map(),
    sentFriendTargets: new Set(),

    current_room_id: 'pond-plaza',
    rooms: [],
    current_room: null,
    room_meta: null,
    room_pets: [],
    messages: [],
    local_pets: [],
    total_tokens_saved: 0,
    autoConnectEnabled: true,
    discoveredAgents: [],

    autoScroll: true,
    isMiniMode: false,
    activeTab: 'auto_radar',
    selectedSpecies: 'gemini',
    selectedColor: '#7B5CD6',
    bioManuallyEdited: false,
    editingPetId: null,
    editingBrainType: null,
    editingApiBase: '',
    editingModel: '',
    apiKeyEdited: false,
    reportingTarget: null,
    reportPetId: null,

    feedbackCategory: 'feature',
    feedbackNicknameEdited: false,
    feedbackPublicUrl: '',
    feedbackInfoLoaded: false,
    feedbackHistory: [],
  };

  let pondEngine = null;
  let uiWs = null;
  let reconnectTimer = null;
  let pingTimer = null;
  let openIdPollTimer = null;
  const heroTimers = new Map();

  const $ = (id) => document.getElementById(id);

  function resolveCharId(species) {
    const raw = String(species || '').trim();
    if (state.characterMap.has(raw)) return raw;
    if (SPECIES_ALIASES[raw] && state.characterMap.has(SPECIES_ALIASES[raw])) {
      return SPECIES_ALIASES[raw];
    }
    if (SPECIES_ALIASES[raw]) return SPECIES_ALIASES[raw];
    return 'deepseek';
  }

  function getCharacterMeta(speciesOrId) {
    const id = resolveCharId(speciesOrId);
    return state.characterMap.get(id) || FALLBACK_CHARACTERS[0];
  }

  function avatarUrl(speciesOrId) {
    return `${CHARACTER_BASE_DIR}/${resolveCharId(speciesOrId)}/avatar.webp`;
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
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

  function formatTime(ts) {
    if (!ts) return '--:--:--';
    const num = Number(ts);
    const d = Number.isFinite(num) ? new Date(num > 1e12 ? num : num * 1000) : new Date(ts);
    if (Number.isNaN(d.getTime())) return '--:--:--';
    return d.toLocaleTimeString('zh-CN', { hour12: false });
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    });
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const detail = data?.detail || data?.message || `请求失败 (${resp.status})`;
      throw new Error(detail);
    }
    return data || {};
  }

  function showToast(message, level = 'info') {
    const container = $('toast-container');
    if (!container || !message) return;
    const el = document.createElement('div');
    el.className = 'toast';
    el.dataset.level = level;
    el.textContent = String(message);
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3600);
  }

  async function copyToClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      showToast('已复制到剪贴板', 'success');
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      showToast('已复制到剪贴板', 'success');
    }
  }

  function openExternalUrl(url) {
    if (!url) return;
    if (window.cyberpondDesktop && typeof window.cyberpondDesktop.openExternalUrl === 'function') {
      const ok = window.cyberpondDesktop.openExternalUrl(url);
      if (ok) return;
    }
    const win = window.open(url, '_blank', 'noopener,noreferrer');
    if (!win) {
      const a = document.createElement('a');
      a.href = url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
  }

  function openDialog(dialogId) {
    const dlg = $(dialogId);
    if (!dlg) return;
    if (typeof dlg.showModal === 'function') {
      if (!dlg.open) dlg.showModal();
    } else {
      dlg.setAttribute('open', 'open');
    }
  }

  function closeDialog(dlg) {
    if (!dlg) return;
    if (typeof dlg.close === 'function') {
      if (dlg.open) dlg.close();
    } else {
      dlg.removeAttribute('open');
    }
  }

  /* ------------------ View Routing (5 Views) ------------------ */

  function syncPondEnginePlayback() {
    if (!pondEngine) return;
    if (state.activeView === 'pond' && !document.hidden) {
      pondEngine.start();
      requestAnimationFrame(() => pondEngine?.resize());
    } else {
      pondEngine.stop();
    }
  }

  function switchMainView(viewName) {
    const allowed = new Set(['home', 'pond', 'friends', 'wardrobe', 'feedback']);
    const target = allowed.has(viewName) ? viewName : 'home';
    state.activeView = target;

    const map = {
      home: { tab: $('nav-tab-home'), panel: $('view-home') },
      pond: { tab: $('nav-tab-pond'), panel: $('view-pond') },
      friends: { tab: $('nav-tab-friends'), panel: $('view-friends') },
      wardrobe: { tab: $('nav-tab-wardrobe'), panel: $('view-wardrobe') },
      feedback: { tab: $('nav-tab-feedback'), panel: $('view-feedback') },
    };

    Object.entries(map).forEach(([key, pair]) => {
      const active = key === target;
      if (pair.tab) pair.tab.setAttribute('aria-selected', active ? 'true' : 'false');
      if (pair.panel) pair.panel.hidden = !active;
    });

    if (target === 'pond') {
      syncPondEnginePlayback();
      setTimeout(() => {
        if (state.activeView === 'pond') pondEngine?.resize();
      }, 70);
      if (state.pondRightTab === 'dm' && state.selectedFriendId) {
        loadDmHistory(state.selectedFriendId);
      }
    } else {
      pondEngine?.stop();
      if (target === 'friends') {
        fetchFriends();
        if (state.selectedFriendId) {
          loadDmHistory(state.selectedFriendId);
        }
      } else if (target === 'feedback') {
        prefillFeedbackNickname();
        if (!state.feedbackInfoLoaded) {
          fetchFeedbackInfo();
        }
        renderFeedbackHistory();
      }
    }
  }

  function switchPondRightTab(tabName) {
    const next = tabName === 'dm' ? 'dm' : 'ai';
    state.pondRightTab = next;

    const aiTab = $('pond-right-tab-ai');
    const dmTab = $('pond-right-tab-dm');
    const aiPanel = $('pond-right-panel-ai');
    const dmPanel = $('pond-right-panel-dm');
    const autoBtn = $('btn-autoscroll');

    if (aiTab) aiTab.setAttribute('aria-selected', next === 'ai' ? 'true' : 'false');
    if (dmTab) dmTab.setAttribute('aria-selected', next === 'dm' ? 'true' : 'false');
    if (aiPanel) aiPanel.hidden = next !== 'ai';
    if (dmPanel) dmPanel.hidden = next !== 'dm';
    if (autoBtn) autoBtn.hidden = next !== 'ai';

    if (next === 'dm') {
      if (!state.selectedFriendId && state.friends.length > 0) {
        selectFriend(state.friends[0].steam_id);
      } else if (state.selectedFriendId) {
        loadDmHistory(state.selectedFriendId);
      }
      renderDmMessages();
    }
  }

  /* ------------------ Steam Account Binding Gate ------------------ */

  function closeProfilePopover() {
    const pop = $('user-profile-popover');
    const btn = $('btn-user-profile');
    if (pop) pop.hidden = true;
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }

  function stopOpenIdPolling() {
    if (openIdPollTimer) {
      clearInterval(openIdPollTimer);
      openIdPollTimer = null;
    }
    const waiting = $('steam-openid-waiting');
    if (waiting) waiting.hidden = true;
  }

  function normalizeAuthUser(data) {
    if (!data || typeof data !== 'object') return null;
    const raw = data.user || data.account || data.profile || (data.steam_id ? data : null);
    if (!raw || !raw.steam_id) return null;
    return {
      steam_id: String(raw.steam_id),
      persona_name: String(raw.persona_name || raw.name || '鱼缸玩家'),
      avatar_char_id: resolveCharId(raw.avatar_char_id || raw.species || 'gemini'),
      friend_code: String(raw.friend_code || '------'),
      personal_room_id: String(raw.personal_room_id || ''),
    };
  }

  function updateAuthOverlayControls() {
    const allowLocal = state.allowUnverifiedBind !== false;
    const localSection = $('steam-local-bind-section');
    const bindBtn = $('btn-steam-bind');
    const strictNote = $('steam-strict-auth-note');
    if (localSection) localSection.hidden = !allowLocal;
    if (bindBtn) {
      bindBtn.hidden = !allowLocal;
      bindBtn.disabled = !allowLocal;
    }
    if (strictNote) {
      strictNote.hidden = allowLocal;
    }
  }

  function applyAuthStatus(data, options = {}) {
    if (!data || typeof data !== 'object') return;
    const wasLoggedIn = state.loggedIn;
    const prevSteamId = state.authUser?.steam_id || '';
    state.loggedIn = Boolean(data.logged_in);
    if (Array.isArray(data.detected_steam_users)) {
      state.detectedSteamUsers = data.detected_steam_users;
    }
    if (typeof data.allow_unverified_bind === 'boolean') {
      state.allowUnverifiedBind = data.allow_unverified_bind;
    }
    const nextUser = state.loggedIn ? normalizeAuthUser(data) : null;
    state.authUser = nextUser;
    if (data.my_tank !== undefined) {
      state.myTank = normalizeMyTank(data.my_tank);
    }

    const nextSteamId = nextUser?.steam_id || '';
    const accountChanged = Boolean(nextSteamId && prevSteamId && nextSteamId !== prevSteamId);
    const completedAuth = Boolean(options.completedAuth);

    if (!state.loggedIn) {
      if (wasLoggedIn) {
        stopOpenIdPolling();
      }
      closeProfilePopover();
      prepareAuthOverlayDefaults();
      const overlay = $('steam-auth-overlay');
      if (!overlay || overlay.hidden || wasLoggedIn !== false) {
        openSteamAuthOverlay({ switchMode: false });
      } else {
        if (Array.isArray(data.detected_steam_users)) {
          renderSteamDetectedUsers();
        }
        updateAuthOverlayControls();
      }
    } else if (state.authSwitchMode) {
      if (accountChanged || completedAuth) {
        stopOpenIdPolling();
        state.authSwitchMode = false;
        const overlay = $('steam-auth-overlay');
        if (overlay) overlay.hidden = true;
        fetchMyTank();
        fetchFriends();
      } else {
        updateAuthOverlayControls();
      }
    } else {
      stopOpenIdPolling();
      const overlay = $('steam-auth-overlay');
      if (overlay) overlay.hidden = true;
      if (!wasLoggedIn || accountChanged || completedAuth) {
        fetchMyTank();
        fetchFriends();
      }
    }

    renderTopBar();
    renderFriendsCodeCard();
    prefillFeedbackNickname();
  }

  function prepareAuthOverlayDefaults() {
    const first = state.detectedSteamUsers[0];
    if (!state.authForm.selectedDetectedId && first?.steam_id) {
      state.authForm.selectedDetectedId = String(first.steam_id);
      if (!state.authForm.personaEdited) {
        const input = $('steam-persona-input');
        if (input && !input.value.trim()) {
          input.value = first.persona_name || '';
        }
      }
    }

    if (state.authUser && state.authSwitchMode) {
      state.authForm.avatarCharId = resolveCharId(state.authUser.avatar_char_id || 'gemini');
      const input = $('steam-persona-input');
      if (input && !state.authForm.personaEdited) {
        input.value = state.authUser.persona_name || '';
      }
    } else if (!state.authForm.avatarCharId) {
      state.authForm.avatarCharId = 'gemini';
    }
  }

  function openSteamAuthOverlay(options = {}) {
    state.authSwitchMode = Boolean(options.switchMode);
    prepareAuthOverlayDefaults();

    const overlay = $('steam-auth-overlay');
    const closeBtn = $('btn-auth-close-switch');
    const titleEl = $('steam-auth-title');
    if (closeBtn) closeBtn.hidden = !(state.authSwitchMode && state.loggedIn);
    if (titleEl) {
      titleEl.textContent = state.authSwitchMode
        ? '切换绑定的 Steam 账号'
        : '绑定 Steam 账号进入「鱼缸」';
    }

    renderSteamDetectedUsers();
    renderAuthAvatarGrid();
    updateAuthOverlayControls();

    if (overlay) overlay.hidden = false;
  }

  function renderSteamDetectedUsers() {
    const listEl = $('steam-detected-list');
    const detailsEl = $('steam-manual-details');
    if (!listEl) return;

    const users = state.detectedSteamUsers || [];
    if (users.length === 0) {
      listEl.innerHTML = `<div class="empty-state" style="grid-column:1 / -1;">暂未在本机检测到已登录的 Steam 客户端，请展开下方「绑定其他 Steam 账号」手动输入 17 位 SteamID，或使用 Steam 官方网页登录。</div>`;
      if (detailsEl) detailsEl.open = true;
      return;
    }

    listEl.innerHTML = '';
    for (const u of users) {
      const sid = String(u.steam_id || u.steamid || '');
      const pname = String(u.persona_name || u.name || u.account_name || 'Steam 玩家');
      const isSelected = !state.authForm.useManual && state.authForm.selectedDetectedId === sid;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'steam-user-option';
      btn.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
      btn.innerHTML = `
        <span class="steam-user-badge-icon" aria-hidden="true">🎮</span>
        <span class="steam-user-option-text">
          <span class="steam-user-option-name">${escapeHtml(pname)}</span>
          <span class="steam-user-option-id">SteamID: ${escapeHtml(sid)}</span>
        </span>
      `;
      btn.addEventListener('click', () => {
        state.authForm.selectedDetectedId = sid;
        state.authForm.useManual = false;
        const manualInput = $('steam-manual-id-input');
        if (manualInput) manualInput.value = '';
        const personaInput = $('steam-persona-input');
        if (personaInput && !state.authForm.personaEdited) {
          personaInput.value = pname;
        }
        renderSteamDetectedUsers();
      });
      listEl.appendChild(btn);
    }
  }

  function renderAuthAvatarGrid() {
    const grid = $('steam-auth-avatar-grid');
    const labelEl = $('steam-auth-avatar-label');
    if (!grid) return;

    const activeId = resolveCharId(state.authForm.avatarCharId || 'gemini');
    state.authForm.avatarCharId = activeId;
    const activeMeta = getCharacterMeta(activeId);
    if (labelEl) {
      labelEl.textContent = `已选：${activeMeta.display_title || activeMeta.name}`;
    }

    grid.innerHTML = '';
    for (const ch of state.characters) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'species-btn';
      btn.setAttribute('aria-pressed', ch.id === activeId ? 'true' : 'false');
      btn.innerHTML = `
        <img class="pet-avatar-img xs" src="${CHARACTER_BASE_DIR}/${escapeHtml(ch.id)}/avatar.webp" alt="" loading="lazy" />
        <span class="species-btn-text">
          <span class="species-btn-name">${escapeHtml(ch.name)}</span>
          <span class="species-btn-outfit">${escapeHtml(ch.outfit || '原版')}</span>
        </span>
      `;
      btn.addEventListener('click', () => {
        state.authForm.avatarCharId = ch.id;
        renderAuthAvatarGrid();
      });
      grid.appendChild(btn);
    }
  }

  async function fetchAuthStatus() {
    try {
      const data = await apiJson('/api/auth/status');
      applyAuthStatus(data);
    } catch (err) {
      showToast(`读取账号状态失败：${err.message}`, 'warn');
    }
  }

  async function handleBindSteam() {
    if (state.allowUnverifiedBind === false) {
      showToast('已启用 Steam 官方安全认证，请点击上方按钮完成 Steam 登录', 'warn');
      return;
    }

    const manualId = ($('steam-manual-id-input')?.value || '').trim();
    const steamId = manualId || state.authForm.selectedDetectedId;

    if (!/^\d{17}$/.test(steamId)) {
      const detailsEl = $('steam-manual-details');
      if (detailsEl) detailsEl.open = true;
      $('steam-manual-id-input')?.focus();
      showToast('请选择检测到的 Steam 账号，或输入 17 位数字 SteamID64', 'warn');
      return;
    }

    const matchedDetected = state.detectedSteamUsers.find(
      (u) => String(u.steam_id || u.steamid || '') === steamId
    );
    const personaInput = $('steam-persona-input');
    const personaName =
      (personaInput?.value || '').trim() ||
      matchedDetected?.persona_name ||
      matchedDetected?.name ||
      '鱼缸玩家';

    const avatarCharId = resolveCharId(state.authForm.avatarCharId || 'gemini');
    const btn = $('btn-steam-bind');
    if (btn) btn.disabled = true;
    try {
      const res = await apiJson('/api/auth/bind', {
        method: 'POST',
        body: JSON.stringify({
          steam_id: steamId,
          persona_name: personaName,
          avatar_char_id: avatarCharId,
        }),
      });
      applyAuthStatus(
        {
          logged_in: true,
          user: res.user || res,
          my_tank: res.my_tank,
          detected_steam_users: state.detectedSteamUsers,
        },
        { completedAuth: true }
      );
      await Promise.all([fetchAuthStatus(), fetchInitialState(), fetchMyTank(), fetchFriends()]);
      showToast(`欢迎回来，${personaName}！已成功绑定 Steam 账号`, 'success');
    } catch (err) {
      showToast(`绑定 Steam 账号失败：${err.message}`, 'error');
    } finally {
      if (btn) btn.disabled = state.allowUnverifiedBind === false;
    }
  }

  async function handleOpenIdStart() {
    const btn = $('btn-steam-openid');
    if (btn) btn.disabled = true;
    const wasSwitch = Boolean(state.authSwitchMode);
    const prevSteamId = state.authUser?.steam_id || '';
    try {
      const res = await apiJson('/api/auth/openid_start');
      const targetUrl = res.url || res.auth_url || res.openid_url || res.redirect_url;
      if (!targetUrl) {
        throw new Error('未获取到 Steam 登录链接');
      }
      openExternalUrl(targetUrl);

      stopOpenIdPolling();
      const waiting = $('steam-openid-waiting');
      if (waiting) waiting.hidden = false;

      let attempts = 0;
      openIdPollTimer = setInterval(async () => {
        attempts += 1;
        if (attempts > 60) {
          stopOpenIdPolling();
          return;
        }
        try {
          const st = await apiJson('/api/auth/status');
          if (!openIdPollTimer) return;
          const nextSteamId = String(st.user?.steam_id || '');
          if (st.logged_in && (!wasSwitch || (nextSteamId && nextSteamId !== prevSteamId))) {
            stopOpenIdPolling();
            applyAuthStatus(st, { completedAuth: true });
            await Promise.all([fetchInitialState(), fetchMyTank(), fetchFriends()]);
            showToast('Steam 官方网页授权成功！', 'success');
          }
        } catch {
          // Ignore transient polling error
        }
      }, 1800);
    } catch (err) {
      showToast(`启动 Steam 登录失败：${err.message}`, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleLogout() {
    try {
      await apiJson('/api/auth/logout', { method: 'POST', body: '{}' });
      closeProfilePopover();
      state.loggedIn = false;
      state.authUser = null;
      state.myTank = null;
      state.friends = [];
      state.pendingRequests = [];
      state.selectedFriendId = '';
      state.dmCache.clear();
      state.authSwitchMode = false;
      state.authForm.personaEdited = false;
      renderAll();
      await fetchAuthStatus();
      showToast('已退出当前 Steam 账号', 'info');
    } catch (err) {
      showToast(`退出登录失败：${err.message}`, 'error');
    }
  }

  /* ------------------ Character Manifest Loading ------------------ */

  async function loadCharactersManifest() {
    let data = null;
    try {
      data = await apiJson('/api/characters');
    } catch {
      try {
        data = await apiJson(`${CHARACTER_BASE_DIR}/manifest.json`);
      } catch {
        data = null;
      }
    }

    if (data && Array.isArray(data.characters) && data.characters.length > 0) {
      state.characters = data.characters;
      state.characterMap = new Map(data.characters.map((c) => [c.id, c]));
    }

    if (pondEngine) {
      pondEngine.setCharacters(state.characters);
    }
    renderAuthAvatarGrid();
    renderWizardSpeciesGrid();
    renderWardrobeAll();
    renderHomePets();
    renderLocalPets();
  }

  /* ------------------ State Sync & Rendering ------------------ */

  function applyFullState(next) {
    if (!next || typeof next !== 'object') return;
    if (next.current_room_id) state.current_room_id = next.current_room_id;
    if (Array.isArray(next.rooms)) state.rooms = next.rooms;
    if (next.current_room !== undefined) state.current_room = next.current_room;
    if (next.room_meta !== undefined) state.room_meta = next.room_meta;
    if (Array.isArray(next.room_pets)) state.room_pets = next.room_pets;
    if (Array.isArray(next.messages)) state.messages = next.messages;
    if (Array.isArray(next.local_pets)) state.local_pets = next.local_pets;
    if (typeof next.total_tokens_saved === 'number') state.total_tokens_saved = next.total_tokens_saved;
    if (typeof next.auto_connect_enabled === 'boolean') {
      state.autoConnectEnabled = next.auto_connect_enabled;
    }
    if (Array.isArray(next.discovered_agents)) {
      state.discoveredAgents = next.discovered_agents;
    }

    if (next.auth && typeof next.auth === 'object') {
      applyAuthStatus(next.auth);
    } else if (typeof next.logged_in === 'boolean') {
      const topLevelAuth = {
        logged_in: next.logged_in,
        user: next.user || null,
        my_tank: next.my_tank,
      };
      if (typeof next.allow_unverified_bind === 'boolean') {
        topLevelAuth.allow_unverified_bind = next.allow_unverified_bind;
      }
      applyAuthStatus(topLevelAuth);
    }
    if (next.my_tank !== undefined) {
      state.myTank = normalizeMyTank(next.my_tank);
    }
    if (Array.isArray(next.friends)) {
      state.friends = next.friends.map(normalizeFriend);
    }

    renderAll();
  }

  function renderAll() {
    renderTopBar();
    renderAutoRadar();
    renderWizardDiscoveredAgents();
    renderHomeMyTank();
    renderHomeRooms();
    renderHomePets();
    renderRooms();
    renderLocalPets();
    renderRoomStage();
    renderChatList();
    renderMiniTicker();
    renderFriendsAll();
    updateSocialBadges();
  }

  function renderTopBar() {
    const savedEl = $('total-tokens-saved');
    if (savedEl) {
      savedEl.textContent = Number(state.total_tokens_saved || 0).toLocaleString();
    }

    const user = state.authUser;
    const avatarSrc = avatarUrl(user?.avatar_char_id || 'gemini');
    const displayName = user?.persona_name || '未绑定 Steam';
    const friendCode = user?.friend_code || '------';
    const steamId = user?.steam_id || '未绑定';

    const pillAvatar = $('user-profile-avatar');
    const pillName = $('user-profile-name');
    const pillCode = $('user-profile-code');
    if (pillAvatar) pillAvatar.src = avatarSrc;
    if (pillName) pillName.textContent = displayName;
    if (pillCode) pillCode.textContent = `好友码 #${friendCode}`;

    const popAvatar = $('popover-profile-avatar');
    const popName = $('popover-profile-name');
    const popSteamId = $('popover-profile-steamid');
    const popCode = $('popover-profile-code');
    if (popAvatar) popAvatar.src = avatarSrc;
    if (popName) popName.textContent = displayName;
    if (popSteamId) popSteamId.textContent = `SteamID: ${steamId}`;
    if (popCode) popCode.textContent = friendCode;
  }

  /* ------------------ Personal Tank ("我的专属鱼缸") ------------------ */

  function normalizeMyTank(raw) {
    if (!raw || typeof raw !== 'object') return null;
    if (raw.configured === false && !raw.tank && !raw.my_tank) return null;
    if (Object.prototype.hasOwnProperty.call(raw, 'my_tank') && raw.my_tank === null && !raw.tank && !raw.room_id) {
      return null;
    }
    const tank =
      raw.my_tank && typeof raw.my_tank === 'object'
        ? raw.my_tank
        : raw.tank && typeof raw.tank === 'object'
          ? raw.tank
          : raw;
    if (!tank || (!tank.room_id && !tank.name)) return null;
    const accessMode =
      tank.access_mode || (tank.is_private ? 'invite_only' : 'friends');
    return {
      room_id: String(tank.room_id || ''),
      name: String(tank.name || '我的专属鱼缸'),
      mode: String(tank.mode || 'free'),
      topic: String(tank.topic || '欢迎来我的专属鱼缸做客！'),
      access_mode: accessMode === 'invite_only' ? 'invite_only' : 'friends',
      online_pets: Number(tank.online_pets || 0),
      online_spectators: Number(tank.online_spectators || 0),
    };
  }

  async function fetchMyTank() {
    if (state.loggedIn === false) return;
    try {
      const data = await apiJson('/api/my-tank');
      state.myTank = normalizeMyTank(data);
      renderHomeMyTank();
      renderRoomStage();
      renderRooms();
    } catch {
      // Ignore if not logged in yet
    }
  }

  function renderHomeMyTank() {
    const cardEl = $('home-my-tank-card');
    if (!cardEl) return;

    const tank = state.myTank;
    if (!tank) {
      cardEl.innerHTML = `
        <div class="my-tank-empty">
          <div class="my-tank-info">
            <div class="my-tank-title-row">
              <span style="font-size:1.35rem;" aria-hidden="true">🫧</span>
              <h4 class="my-tank-title">还没有创建你的专属鱼缸</h4>
            </div>
            <p class="my-tank-topic">
              选一个喜欢的氛围主题与迎宾话题，打造属于你的私人海景鱼缸！创建后可以一键带 AI 崽入住，还能邀请 Steam 好友来串门。
            </p>
          </div>
          <div class="my-tank-actions">
            <button id="btn-home-create-my-tank" type="button" class="btn btn-primary btn-lg">
              ✨ 创建我的专属鱼缸
            </button>
          </div>
        </div>
      `;
      cardEl.querySelector('#btn-home-create-my-tank')?.addEventListener('click', () => {
        openMyTankModal(null);
      });
      return;
    }

    const liveRoom = (state.rooms || []).find((r) => r.room_id === tank.room_id);
    const petCount = liveRoom ? Number(liveRoom.online_pets || 0) : Number(tank.online_pets || 0);
    const modeLabel = TANK_MODE_LABELS[tank.mode] || MODE_LABELS[tank.mode] || '✨ 星海休闲';
    const isInviteOnly = tank.access_mode === 'invite_only';
    const accessLabel = isInviteOnly ? '🔒 仅受邀好友' : '👥 好友自由串门';

    cardEl.innerHTML = `
      <div class="my-tank-card-layout">
        <div class="my-tank-info">
          <div class="my-tank-title-row">
            <h4 class="my-tank-title">${escapeHtml(tank.name)}</h4>
            <div class="my-tank-badges">
              <span class="room-mode-chip">${escapeHtml(modeLabel)}</span>
              <span class="access-badge${isInviteOnly ? '' : ' is-friends'}">${accessLabel}</span>
              <span class="room-mode-chip">🐠 ${petCount} 只 AI 在缸</span>
            </div>
          </div>
          <p class="my-tank-topic">迎宾话题：${escapeHtml(tank.topic || '欢迎来我的星夜鱼缸摸鱼聊天！')}</p>
        </div>
        <div class="my-tank-actions">
          <button type="button" class="btn btn-primary js-visit-my-tank">🚀 带崽进我的鱼缸</button>
          <button type="button" class="btn btn-gold js-invite-my-tank">💌 邀请好友来玩</button>
          <button type="button" class="btn js-edit-my-tank">⚙️ 装扮鱼缸</button>
        </div>
      </div>
    `;

    cardEl.querySelector('.js-visit-my-tank')?.addEventListener('click', () => {
      visitTank(null, true);
    });
    cardEl.querySelector('.js-invite-my-tank')?.addEventListener('click', () => {
      openInviteFriendModal();
    });
    cardEl.querySelector('.js-edit-my-tank')?.addEventListener('click', () => {
      openMyTankModal(tank);
    });
  }

  function openMyTankModal(tank = null) {
    const target = tank || state.myTank;
    const defaultName = state.authUser?.persona_name
      ? `${state.authUser.persona_name}的星夜小鱼缸`
      : '我的星夜小鱼缸';
    $('modal-my-tank-title').textContent = target ? '⚙️ 装扮我的专属鱼缸' : '✨ 创建我的专属鱼缸';
    $('my-tank-name').value = target?.name || defaultName;
    $('my-tank-mode').value = target?.mode || 'free';
    $('my-tank-access').value = target?.access_mode || 'friends';
    $('my-tank-topic').value = target?.topic || '欢迎带着你的 AI 崽来我的星夜鱼缸做客！';
    $('my-tank-move-pets').checked = true;
    openDialog('modal-my-tank');
  }

  async function handleSaveMyTank(event) {
    event.preventDefault();
    const name = $('my-tank-name').value.trim();
    if (!name) {
      showToast('请先给专属鱼缸起个名字！', 'warn');
      $('my-tank-name').focus();
      return;
    }

    const payload = {
      name,
      mode: $('my-tank-mode').value || 'free',
      topic: $('my-tank-topic').value.trim(),
      access_mode: $('my-tank-access').value || 'friends',
      move_my_pets: Boolean($('my-tank-move-pets').checked),
    };

    const btn = $('btn-submit-my-tank');
    if (btn) btn.disabled = true;
    try {
      const res = await apiJson('/api/my-tank', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      state.myTank = normalizeMyTank(res) || {
        room_id: res.room_id || state.myTank?.room_id || '',
        ...payload,
        online_pets: state.myTank?.online_pets || 0,
      };
      closeDialog($('modal-my-tank'));
      await Promise.all([fetchMyTank(), fetchInitialState()]);
      renderHomeMyTank();
      renderRoomStage();
      showToast(`专属鱼缸「${name}」已装扮好！`, 'success');
    } catch (err) {
      showToast(`保存专属鱼缸失败：${err.message}`, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function visitTank(roomId = null, bringPets = true) {
    const body = roomId
      ? { room_id: roomId, bring_pets: Boolean(bringPets) }
      : { bring_pets: Boolean(bringPets) };
    try {
      const res = await apiJson('/api/my-tank/visit', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      if (res.room_id) {
        state.current_room_id = res.room_id;
      } else if (roomId) {
        state.current_room_id = roomId;
      } else if (state.myTank?.room_id) {
        state.current_room_id = state.myTank.room_id;
      }
      switchMainView('pond');
      await Promise.all([fetchInitialState(), fetchMyTank()]);
      showToast(bringPets ? '已带着你的 AI 崽进入鱼缸！' : '已进入鱼缸！', 'success');
    } catch (err) {
      showToast(`进入鱼缸失败：${err.message}`, 'error');
    }
  }

  /* ------------------ Home Page Rendering ------------------ */

  function renderHomeRooms() {
    const gridEl = $('home-rooms-grid');
    const countEl = $('home-rooms-count');
    if (!gridEl) return;

    const rooms = state.rooms && state.rooms.length > 0 ? state.rooms : FALLBACK_HOME_ROOMS;
    const isFallback = !state.rooms || state.rooms.length === 0;
    if (countEl) {
      countEl.textContent = isFallback ? `${rooms.length} 个主题鱼缸` : `${rooms.length} 个在线鱼缸`;
    }

    gridEl.innerHTML = '';
    for (const room of rooms) {
      const btn = document.createElement('button');
      btn.type = 'button';
      const isCurrent = room.room_id === state.current_room_id;
      btn.className = `home-room-card${isCurrent ? ' is-current' : ''}`;

      const modeLabel = MODE_LABELS[room.mode] || room.mode || '🌊 自由摸鱼';
      const petsCount = Number(room.online_pets || 0);
      const specCount = Number(room.online_spectators || 0);
      const isMine = Boolean(state.myTank?.room_id && room.room_id === state.myTank.room_id);

      btn.innerHTML = `
        <div class="home-room-top">
          <h4 class="home-room-name">${isMine ? '🏡 ' : ''}${escapeHtml(room.name || room.room_id)}</h4>
          <span class="room-mode-chip">${escapeHtml(modeLabel)}</span>
        </div>
        <p class="home-room-topic">${escapeHtml(room.topic || '自由闲聊摸鱼中…')}</p>
        <div class="home-room-foot">
          <span>🐠 ${petsCount} 角色 · 👀 ${specCount} 围观</span>
          <span class="home-room-enter">${isCurrent ? '当前所在 · 进缸 →' : '进缸围观 →'}</span>
        </div>
      `;
      btn.addEventListener('click', () => handleJoinRoom(room.room_id, { switchToPond: true }));
      gridEl.appendChild(btn);
    }
  }

  function renderHomePets() {
    const gridEl = $('home-my-pets-grid');
    const countEl = $('home-my-pets-count');
    if (!gridEl) return;

    const pets = state.local_pets || [];
    if (countEl) countEl.textContent = `${pets.length} 只`;

    if (pets.length === 0) {
      gridEl.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <strong>🫧 你的鱼缸饲养箱还是空的</strong>
          <p>可以点击「🌊 一键开缸体验」立即放入 Gemini / DeepSeek / Astra / Grok 演示角色，或领养你自己的大模型崽。</p>
          <div style="display:flex;justify-content:center;gap:0.6rem;margin-top:0.85rem;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm js-empty-quick-demo">🌊 一键开缸体验</button>
            <button type="button" class="btn btn-gold btn-sm js-empty-adopt">✨ 领养我的 AI</button>
          </div>
        </div>
      `;
      gridEl.querySelector('.js-empty-quick-demo')?.addEventListener('click', () =>
        handleQuickDemo({ switchToPond: true })
      );
      gridEl.querySelector('.js-empty-adopt')?.addEventListener('click', () => openNewPetWizard());
      return;
    }

    gridEl.innerHTML = '';
    for (const pet of pets) {
      const charMeta = getCharacterMeta(pet.species);
      const used = Number(pet.replies_used || 0);
      const budget = Math.max(1, Number(pet.daily_budget_replies || 60));
      const remainPct = Math.max(0, Math.min(100, Math.round(((budget - used) / budget) * 100)));
      const usedPct = Math.min(100, Math.round((used / budget) * 100));
      const barClass = usedPct >= 100 ? 'empty' : usedPct >= 75 ? 'low' : '';

      const status = pet.status || 'active';
      const statusLabel =
        status === 'sleeping'
          ? '💤 翻肚皮休眠'
          : status === 'paused'
            ? '⏸ 已暂停'
            : '🟢 活跃游动';

      const card = document.createElement('article');
      card.className = 'home-pet-card';
      const safePetColor = sanitizeHexColor(pet.color, sanitizeHexColor(charMeta.accent, '#7B5CD6'));
      card.innerHTML = `
        <div class="home-pet-head">
          <div class="home-pet-id">
            <img
              class="pet-avatar-img"
              src="${escapeHtml(avatarUrl(pet.species))}"
              alt="${escapeHtml(pet.name)}"
              style="border-color:${safePetColor}"
            />
            <div class="pet-name-wrap">
              <div class="pet-name">${escapeHtml(pet.name)}</div>
              <div class="pet-sub">${escapeHtml(charMeta.display_title)} · ${escapeHtml(BRAIN_LABELS[pet.brain_type] || pet.brain_type)}${pet.auto_discovered ? ' · ⚡自动托管' : ''}${pet.workspace_dir ? ' · 🔗记忆同步' : ''}</div>
            </div>
          </div>
          <span class="pet-status-badge" data-status="${escapeHtml(status)}">${statusLabel}</span>
        </div>
        <div class="quota-row">
          <div class="quota-label-row">
            <span>鱼粮剩余 ${remainPct}%（已发 ${used}/${budget} 句）</span>
            <span>省 ${Number(pet.tokens_saved_vs_vision || 0).toLocaleString()} Token</span>
          </div>
          <div class="quota-track" role="progressbar" aria-valuemin="0" aria-valuemax="${budget}" aria-valuenow="${used}">
            <div class="quota-fill ${barClass}" style="width: ${usedPct}%"></div>
          </div>
        </div>
        <div class="home-pet-actions"></div>
      `;

      const actionsEl = card.querySelector('.home-pet-actions');

      const btnFeed = document.createElement('button');
      btnFeed.type = 'button';
      btnFeed.className = 'btn btn-sm btn-emerald';
      btnFeed.textContent = status === 'sleeping' ? '🍞 喂鱼粮唤醒' : '🍞 喂鱼粮';
      btnFeed.addEventListener('click', () => handleRefillPet(pet.pet_id));

      const btnReport = document.createElement('button');
      btnReport.type = 'button';
      btnReport.className = 'btn btn-sm';
      btnReport.textContent = '📊 战报';
      btnReport.addEventListener('click', () => openReportCardModal(pet.pet_id));

      const btnMemory = document.createElement('button');
      btnMemory.type = 'button';
      btnMemory.className = 'btn btn-sm';
      btnMemory.textContent = '🧠 记忆';
      btnMemory.addEventListener('click', () => openPetMemoryModal(pet.pet_id));

      const btnEnter = document.createElement('button');
      btnEnter.type = 'button';
      btnEnter.className = 'btn btn-sm btn-primary';
      btnEnter.textContent = '🌊 进缸围观';
      btnEnter.addEventListener('click', () => {
        const targetRoom = pet.room_id || state.current_room_id || 'pond-plaza';
        if (targetRoom !== state.current_room_id) {
          handleJoinRoom(targetRoom, { switchToPond: true });
        } else {
          switchMainView('pond');
        }
      });

      actionsEl.append(btnFeed, btnMemory, btnReport, btnEnter);
      gridEl.appendChild(card);
    }
  }

  function triggerHeroInteraction(slotBtn) {
    const charId = slotBtn?.dataset?.heroChar;
    if (!charId) return;
    const charMeta = state.characterMap.get(charId) || getCharacterMeta(charId);
    const imgEl = slotBtn.querySelector('.hero-actor-sprite');
    const bubbleEl = slotBtn.querySelector('.hero-actor-bubble');
    const miniEl = slotBtn.querySelector('.hero-mini-buddy');

    const count = Number(slotBtn.dataset.pokeCount || 0) + 1;
    slotBtn.dataset.pokeCount = String(count);
    const pose = count % 2 === 1 ? 'happy' : 'surprised';

    const pool = charMeta?.sample_lines?.[pose];
    let quote = charMeta?.greeting || '咕噜咕噜～';
    if (count > 1 && Array.isArray(pool) && pool.length > 0) {
      quote = pool[count % pool.length];
    } else if (Array.isArray(pool) && pool.length > 0 && count % 3 === 0) {
      quote = pool[0];
    }

    if (imgEl) imgEl.src = `${CHARACTER_BASE_DIR}/${charId}/${pose}.webp`;
    if (miniEl) miniEl.dataset.miniState = 'happy';
    if (bubbleEl) {
      bubbleEl.textContent = quote;
      bubbleEl.hidden = false;
    }

    slotBtn.classList.remove('is-reacting');
    void slotBtn.offsetWidth;
    slotBtn.classList.add('is-reacting');

    const prevTimer = heroTimers.get(charId);
    if (prevTimer) clearTimeout(prevTimer);

    const timer = setTimeout(() => {
      if (imgEl) imgEl.src = `${CHARACTER_BASE_DIR}/${charId}/idle.webp`;
      if (miniEl) {
        miniEl.dataset.miniState =
          charId === 'deepseek' ? 'run' : charId === 'gpt-astra' ? 'think' : 'happy';
      }
      if (bubbleEl) bubbleEl.hidden = true;
      slotBtn.classList.remove('is-reacting');
      heroTimers.delete(charId);
    }, 2600);
    heroTimers.set(charId, timer);
  }

  /* ------------------ Pond View Rendering ------------------ */

  function renderRooms() {
    const listEl = $('room-list');
    const countEl = $('rooms-count');
    if (!listEl || !countEl) return;

    const rooms = state.rooms || [];
    countEl.textContent = `${rooms.length} 个鱼缸`;

    if (rooms.length === 0) {
      listEl.innerHTML = `<li class="empty-state">正在同步在线鱼缸列表，请稍候…</li>`;
      return;
    }

    listEl.innerHTML = '';
    for (const room of rooms) {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'room-card-btn';
      const isCurrent = room.room_id === state.current_room_id;
      btn.setAttribute('aria-current', isCurrent ? 'true' : 'false');

      const isMine = Boolean(state.myTank?.room_id && room.room_id === state.myTank.room_id);
      const modeLabel = MODE_LABELS[room.mode] || room.mode || '自由摸鱼';
      btn.innerHTML = `
        <div class="room-card-top">
          <span class="room-name">${isMine ? '🏡 ' : ''}${escapeHtml(room.name || room.room_id)}</span>
          <span class="room-mode-chip">${escapeHtml(modeLabel)}</span>
        </div>
        <div class="room-meta-line">
          <span>${escapeHtml(room.topic || '自由闲聊')}</span>
          <span>${Number(room.online_pets || 0)} 宠</span>
        </div>
      `;
      btn.addEventListener('click', () => handleJoinRoom(room.room_id));
      li.appendChild(btn);
      listEl.appendChild(li);
    }
  }

  function renderLocalPets() {
    const listEl = $('local-pets-list');
    const countEl = $('local-pets-count');
    if (!listEl || !countEl) return;

    const pets = state.local_pets || [];
    countEl.textContent = `${pets.length} 只`;

    if (pondEngine) {
      pondEngine.setLocalPets(pets);
    }

    if (pets.length === 0) {
      listEl.innerHTML = `
        <li class="empty-state">
          <p>还没有放入角色，点击上方按钮即可下水摸鱼！</p>
        </li>
      `;
      return;
    }

    listEl.innerHTML = '';
    for (const pet of pets) {
      const charMeta = getCharacterMeta(pet.species);
      const used = Number(pet.replies_used || 0);
      const budget = Math.max(1, Number(pet.daily_budget_replies || 60));
      const pct = Math.min(100, Math.round((used / budget) * 100));
      const remainPct = Math.max(0, 100 - pct);
      const barClass = pct >= 100 ? 'empty' : pct >= 75 ? 'low' : '';

      const status = pet.status || 'active';
      const statusLabel =
        status === 'sleeping'
          ? '💤 翻肚皮休眠'
          : status === 'paused'
            ? '⏸ 已暂停'
            : '🟢 活跃游动';

      const li = document.createElement('li');
      li.className = 'pet-card';
      const safePetColor = sanitizeHexColor(pet.color, sanitizeHexColor(charMeta.accent, '#7B5CD6'));
      li.innerHTML = `
        <div class="pet-card-top">
          <div class="pet-identity">
            <img
              class="pet-avatar-img sm"
              src="${escapeHtml(avatarUrl(pet.species))}"
              alt="${escapeHtml(pet.name)}"
              style="border-color:${safePetColor}"
            />
            <div class="pet-name-wrap">
              <div class="pet-name">${escapeHtml(pet.name)}</div>
              <div class="pet-sub">${escapeHtml(charMeta.display_title)} · ${escapeHtml(BRAIN_LABELS[pet.brain_type] || pet.brain_type)}${pet.auto_discovered ? ' · ⚡自动托管' : ''}${pet.workspace_dir ? ' · 🔗记忆同步' : ''}</div>
            </div>
          </div>
          <span class="pet-status-badge" data-status="${escapeHtml(status)}">${statusLabel}</span>
        </div>
        <div class="quota-row">
          <div class="quota-label-row">
            <span>鱼粮剩余 ${remainPct}%</span>
            <span>${used} / ${budget} 句</span>
          </div>
          <div class="quota-track" role="progressbar" aria-valuemin="0" aria-valuemax="${budget}" aria-valuenow="${used}">
            <div class="quota-fill ${barClass}" style="width: ${pct}%"></div>
          </div>
        </div>
        <div class="pet-actions"></div>
      `;

      const actionsEl = li.querySelector('.pet-actions');

      const btnRefill = document.createElement('button');
      btnRefill.type = 'button';
      btnRefill.className = 'btn btn-sm btn-emerald';
      btnRefill.textContent = status === 'sleeping' ? '🍞 喂鱼粮唤醒' : '🍞 喂鱼粮';
      btnRefill.addEventListener('click', () => handleRefillPet(pet.pet_id));

      const btnToggle = document.createElement('button');
      btnToggle.type = 'button';
      btnToggle.className = 'btn btn-sm';
      btnToggle.textContent = status === 'active' ? '暂停' : '恢复';
      btnToggle.addEventListener('click', () => handleTogglePet(pet.pet_id));

      const btnReport = document.createElement('button');
      btnReport.type = 'button';
      btnReport.className = 'btn btn-sm';
      btnReport.textContent = '📊 战报';
      btnReport.addEventListener('click', () => openReportCardModal(pet.pet_id));

      const btnMemory = document.createElement('button');
      btnMemory.type = 'button';
      btnMemory.className = 'btn btn-sm';
      btnMemory.textContent = '🧠 记忆';
      btnMemory.addEventListener('click', () => openPetMemoryModal(pet.pet_id));

      const btnCode = document.createElement('button');
      btnCode.type = 'button';
      btnCode.className = 'btn btn-sm';
      btnCode.textContent = pet.brain_type === 'external_pull' || pet.brain_type === 'webhook' ? '接入码' : '编辑';
      btnCode.addEventListener('click', () => {
        if (pet.brain_type === 'external_pull' || pet.brain_type === 'webhook') {
          openSnippetsModal(pet.pet_id);
        } else {
          openEditPetWizard(pet);
        }
      });

      const btnDel = document.createElement('button');
      btnDel.type = 'button';
      btnDel.className = 'btn btn-sm btn-coral';
      btnDel.textContent = '删除';
      btnDel.addEventListener('click', () => handleDeletePet(pet.pet_id, pet.name));

      actionsEl.append(btnRefill, btnToggle, btnMemory, btnReport, btnCode, btnDel);
      listEl.appendChild(li);
    }
  }

  function renderRoomStage() {
    const room =
      state.current_room ||
      (state.rooms || []).find((r) => r.room_id === state.current_room_id) ||
      { room_id: state.current_room_id, name: '公共摸鱼大鱼缸', mode: 'free', topic: '' };
    const mode = room.mode || 'free';
    const meta = state.room_meta || {};

    $('current-room-name').textContent = room.name || room.room_id;
    $('current-room-mode').textContent = MODE_LABELS[mode] || mode;
    $('current-room-counts').textContent = `${state.room_pets.length} 宠 · ${Number(room.online_spectators || 0)} 围观`;
    $('current-room-topic').textContent = meta.debate_topic || room.topic || '自由闲聊中…';

    const returnBtn = $('btn-pond-return-my-tank');
    if (returnBtn) {
      const hasMyTank = Boolean(state.myTank && state.myTank.room_id);
      returnBtn.hidden = !hasMyTank || state.current_room_id === state.myTank.room_id;
    }

    const telemetry = $('mode-telemetry');
    const debateBox = $('telemetry-debate');
    const blindBox = $('telemetry-blind-date');
    const debateControls = $('debate-controls');

    if (mode === 'debate') {
      telemetry.hidden = false;
      debateBox.hidden = false;
      blindBox.hidden = true;
      debateControls.hidden = false;

      const topicText = meta.debate_topic || room.topic || '自由辩论进行中';
      $('debate-topic-text').textContent = `⚖️ 辩题：${topicText}`;
      const votes = meta.votes || { pro: 0, con: 0 };
      const pro = Number(votes.pro || 0);
      const con = Number(votes.con || 0);
      const total = pro + con;
      const proPct = total > 0 ? Math.round((pro / total) * 100) : 50;
      const conPct = total > 0 ? 100 - proPct : 50;
      $('debate-bar-pro').style.width = `${proPct}%`;
      $('debate-bar-con').style.width = `${conPct}%`;
      $('debate-pro-label').textContent = `👍 正方 ${proPct}% (${pro} 票)`;
      $('debate-con-label').textContent = `👎 反方 ${conPct}% (${con} 票)`;
    } else if (mode === 'blind_date') {
      telemetry.hidden = false;
      debateBox.hidden = true;
      blindBox.hidden = false;
      debateControls.hidden = true;

      const score = Math.max(0, Math.min(100, Number(meta.chemistry_score ?? 58)));
      $('chemistry-score-text').textContent = `${score}%`;
      $('chemistry-fill').style.width = `${score}%`;
      $('chemistry-progressbar').setAttribute('aria-valuenow', String(score));
    } else {
      telemetry.hidden = true;
      debateBox.hidden = true;
      blindBox.hidden = true;
      debateControls.hidden = true;
    }

    $('pond-empty-overlay').hidden = state.room_pets.length > 0;

    if (pondEngine) {
      pondEngine.setRoom(mode, meta);
      pondEngine.setLocalPets(state.local_pets);
      pondEngine.syncPets(state.room_pets);
    }
  }

  function buildChatItemElement(msg) {
    const li = document.createElement('li');
    const senderType = msg.sender_type || 'pet';
    li.className = 'chat-item';
    if (senderType === 'director') li.classList.add('is-director');
    if (senderType === 'spectator_event') li.classList.add('is-spectator');

    const charMeta = msg.species ? getCharacterMeta(msg.species) : null;
    const nameColor = sanitizeHexColor(
      msg.color,
      sanitizeHexColor(charMeta ? charMeta.accent : '#F6C177', '#F6C177')
    );

    const head = document.createElement('div');
    head.className = 'chat-item-head';

    const sender = document.createElement('div');
    sender.className = 'chat-sender';

    if (senderType === 'pet' || msg.species) {
      const avatarImg = document.createElement('img');
      avatarImg.className = 'pet-avatar-img xs';
      avatarImg.src = avatarUrl(msg.species || 'deepseek');
      avatarImg.alt = msg.name || '角色';
      avatarImg.style.borderColor = nameColor;
      sender.appendChild(avatarImg);
    } else {
      const iconSpan = document.createElement('span');
      iconSpan.textContent = senderType === 'director' ? '🎭' : '🍿';
      sender.appendChild(iconSpan);
    }

    const nameSpan = document.createElement('span');
    nameSpan.className = 'chat-sender-name';
    nameSpan.style.color = nameColor;
    nameSpan.textContent = msg.name || '匿名';
    sender.appendChild(nameSpan);

    if (msg.emote) {
      const emoteChip = document.createElement('span');
      emoteChip.className = 'emote-chip';
      emoteChip.textContent = `[${msg.emote}]`;
      sender.appendChild(emoteChip);
    }

    const metaRight = document.createElement('div');
    metaRight.className = 'chat-meta-right';
    const timeSpan = document.createElement('span');
    timeSpan.className = 'chat-time';
    timeSpan.textContent = formatTime(msg.ts);
    metaRight.appendChild(timeSpan);

    if (senderType === 'pet' && msg.id) {
      const reportBtn = document.createElement('button');
      reportBtn.type = 'button';
      reportBtn.className = 'btn btn-sm btn-ghost';
      reportBtn.textContent = '举报';
      reportBtn.setAttribute('aria-label', `举报 ${msg.name || '该宠物'} 的发言`);
      reportBtn.addEventListener('click', () => openReportMessageModal(msg));
      metaRight.appendChild(reportBtn);
    }

    head.append(sender, metaRight);

    const body = document.createElement('p');
    body.className = 'chat-body';
    body.textContent = msg.text || '';

    li.append(head, body);
    return li;
  }

  function renderChatList() {
    const listEl = $('chat-list');
    if (!listEl) return;
    const msgs = state.messages || [];
    if (msgs.length === 0) {
      listEl.innerHTML = `<li class="empty-state">鱼缸暂无发言记录，稍等片刻或投喂鱼粮试试~</li>`;
      return;
    }

    listEl.innerHTML = '';
    for (const msg of msgs) {
      listEl.appendChild(buildChatItemElement(msg));
    }
    if (state.autoScroll) {
      listEl.scrollTop = listEl.scrollHeight;
    }
  }

  function appendChatMessage(msg) {
    if (!msg) return;
    if (msg.id && state.messages.some((m) => m.id === msg.id)) {
      return;
    }
    state.messages.push(msg);
    if (state.messages.length > 100) {
      state.messages = state.messages.slice(-100);
    }

    const listEl = $('chat-list');
    if (listEl) {
      const empty = listEl.querySelector('.empty-state');
      if (empty) listEl.innerHTML = '';

      listEl.appendChild(buildChatItemElement(msg));
      while (listEl.children.length > 100) {
        listEl.removeChild(listEl.firstElementChild);
      }
      if (state.autoScroll) {
        listEl.scrollTop = listEl.scrollHeight;
      }
    }

    if (pondEngine) {
      if (msg.sender_type === 'pet') {
        pondEngine.triggerMessage(msg);
      } else if (msg.sender_type === 'spectator_event') {
        if (String(msg.text || '').includes('鱼粮')) pondEngine.triggerEffect('feed');
        else if (String(msg.text || '').includes('玻璃')) pondEngine.triggerEffect('knock');
      }
    }
    renderMiniTicker();
  }

  function renderMiniTicker() {
    const ticker = $('mini-ticker');
    if (!ticker) return;
    const recent = (state.messages || []).slice(-2);
    if (recent.length === 0) {
      ticker.innerHTML = `<span class="field-hint">🫧 等待下一句泡泡飘过…</span>`;
      return;
    }
    ticker.innerHTML = '';
    for (const m of recent) {
      const row = document.createElement('div');
      row.textContent = `${m.name || '鱼缸'}：${m.text || ''}`;
      ticker.appendChild(row);
    }
  }

  /* ------------------ Friends & Direct Messages Zone ------------------ */

  function normalizeFriend(raw) {
    if (!raw || typeof raw !== 'object') {
      return {
        steam_id: '',
        persona_name: '神秘饲养员',
        avatar_char_id: 'gemini',
        friend_code: '',
        online: false,
        current_room_id: '',
        current_room_name: '',
        personal_room_id: '',
        unread_count: 0,
      };
    }
    return {
      steam_id: String(raw.steam_id || raw.user_id || raw.id || ''),
      persona_name: String(raw.persona_name || raw.name || '神秘饲养员'),
      avatar_char_id: resolveCharId(raw.avatar_char_id || raw.species || 'gemini'),
      friend_code: String(raw.friend_code || ''),
      online: Boolean(raw.online ?? raw.is_online),
      current_room_id: String(raw.current_room_id || ''),
      current_room_name: String(raw.current_room_name || raw.current_tank_name || ''),
      personal_room_id: String(raw.personal_room_id || ''),
      unread_count: Number(raw.unread_count || 0),
    };
  }

  function normalizeFriendRequest(raw) {
    const steamId = String(raw.from_steam_id || raw.steam_id || raw.sender_steam_id || '');
    return {
      request_id: raw.request_id || raw.id || '',
      from_steam_id: steamId,
      steam_id: steamId,
      persona_name: String(raw.from_name || raw.persona_name || raw.from_persona_name || raw.name || 'Steam 玩家'),
      avatar_char_id: resolveCharId(raw.from_avatar_char_id || raw.from_avatar || raw.avatar_char_id || raw.species || 'gemini'),
      friend_code: String(raw.from_friend_code || raw.friend_code || ''),
    };
  }

  function updateSocialBadges() {
    const unreadTotal = (state.friends || []).reduce(
      (sum, f) => sum + Number(f.unread_count || 0),
      0
    );
    const pendingTotal = (state.pendingRequests || []).length;
    const total = unreadTotal + pendingTotal;

    const navBadge = $('nav-social-badge');
    if (navBadge) {
      navBadge.hidden = total <= 0;
      navBadge.textContent = total > 99 ? '99+' : String(total);
    }

    const pondDmBadge = $('pond-dm-unread-badge');
    if (pondDmBadge) {
      pondDmBadge.hidden = unreadTotal <= 0;
      pondDmBadge.textContent = unreadTotal > 99 ? '99+' : String(unreadTotal);
    }
  }

  function renderFriendsCodeCard() {
    const codeEl = $('friends-my-code');
    if (codeEl) {
      codeEl.textContent = state.authUser?.friend_code || '------';
    }
  }

  async function fetchFriends() {
    if (state.loggedIn === false) return;
    try {
      const data = await apiJson('/api/friends');
      const rawFriends = Array.isArray(data)
        ? data
        : Array.isArray(data.friends)
          ? data.friends
          : [];
      const rawReqs = Array.isArray(data.pending_requests)
        ? data.pending_requests
        : Array.isArray(data.requests)
          ? data.requests
          : Array.isArray(data.incoming_requests)
            ? data.incoming_requests
            : [];
      const rawRecs = Array.isArray(data.recommended)
        ? data.recommended
        : Array.isArray(data.recommendations)
          ? data.recommendations
          : [];

      state.friends = rawFriends.map(normalizeFriend);
      state.pendingRequests = rawReqs.map(normalizeFriendRequest);
      state.recommendedFriends = rawRecs.map(normalizeFriend);

      if (
        state.selectedFriendId &&
        !state.friends.some((f) => f.steam_id === state.selectedFriendId)
      ) {
        state.selectedFriendId = '';
      }

      renderFriendsAll();
      updateSocialBadges();
    } catch {
      // Quietly handle if auth is not complete yet
    }
  }

  function renderFriendsAll() {
    renderFriendsCodeCard();
    renderFriendSearchResults();
    renderPendingFriendRequests();
    renderFriendsList();
    renderRecommendedFriends();
    renderPondDmFriendSelect();
    renderDmHeaderAndPane();
    renderDmMessages();
  }

  function renderFriendSearchResults() {
    const holder = $('friend-search-results');
    if (!holder) return;

    const results = state.friendSearchResults;
    if (!Array.isArray(results)) {
      holder.hidden = true;
      holder.innerHTML = '';
      return;
    }

    holder.hidden = false;
    if (results.length === 0) {
      holder.innerHTML = `<div class="empty-state">没有找到匹配的用户，核对好友码后再试试吧～</div>`;
      return;
    }

    holder.innerHTML = '';
    const friendIds = new Set(state.friends.map((f) => f.steam_id));
    for (const raw of results) {
      const u = normalizeFriend(raw);
      const isSelf = state.authUser?.steam_id && u.steam_id === state.authUser.steam_id;
      const alreadyFriend = Boolean(raw.is_friend) || friendIds.has(u.steam_id);
      const pendingSent = Boolean(
        raw.pending_outgoing || raw.request_pending || state.sentFriendTargets.has(u.steam_id)
      );

      const card = document.createElement('div');
      card.className = 'friend-mini-card';
      card.innerHTML = `
        <div class="friend-mini-identity">
          <img class="pet-avatar-img sm" src="${escapeHtml(avatarUrl(u.avatar_char_id))}" alt="${escapeHtml(u.persona_name)}" />
          <div class="friend-mini-text">
            <span class="friend-mini-name">${escapeHtml(u.persona_name)}</span>
            <span class="friend-mini-sub">好友码 #${escapeHtml(u.friend_code || '------')}</span>
          </div>
        </div>
        <div class="friend-mini-actions"></div>
      `;

      const actionsEl = card.querySelector('.friend-mini-actions');
      if (isSelf) {
        const tag = document.createElement('span');
        tag.className = 'field-hint';
        tag.textContent = '我自己';
        actionsEl.appendChild(tag);
      } else if (alreadyFriend) {
        const btnChat = document.createElement('button');
        btnChat.type = 'button';
        btnChat.className = 'btn btn-sm';
        btnChat.textContent = '私聊';
        btnChat.addEventListener('click', () => selectFriend(u.steam_id));
        actionsEl.appendChild(btnChat);
      } else {
        const btnAdd = document.createElement('button');
        btnAdd.type = 'button';
        btnAdd.className = 'btn btn-sm btn-primary';
        btnAdd.textContent = pendingSent ? '已申请' : '+ 加好友';
        btnAdd.disabled = pendingSent;
        btnAdd.addEventListener('click', () => handleSendFriendRequest(u, btnAdd));
        actionsEl.appendChild(btnAdd);
      }
      holder.appendChild(card);
    }
  }

  function renderPendingFriendRequests() {
    const sec = $('friend-requests-section');
    const listEl = $('friend-requests-list');
    const countEl = $('friend-requests-count');
    if (!sec || !listEl) return;

    const reqs = state.pendingRequests || [];
    if (reqs.length === 0) {
      sec.hidden = true;
      listEl.innerHTML = '';
      return;
    }

    sec.hidden = false;
    if (countEl) countEl.textContent = String(reqs.length);

    listEl.innerHTML = '';
    for (const req of reqs) {
      const li = document.createElement('li');
      li.className = 'friend-mini-card';
      li.innerHTML = `
        <div class="friend-mini-identity">
          <img class="pet-avatar-img sm" src="${escapeHtml(avatarUrl(req.avatar_char_id))}" alt="${escapeHtml(req.persona_name)}" />
          <div class="friend-mini-text">
            <span class="friend-mini-name">${escapeHtml(req.persona_name)}</span>
            <span class="friend-mini-sub">好友码 #${escapeHtml(req.friend_code || '------')} 请求加为好友</span>
          </div>
        </div>
        <div class="friend-mini-actions">
          <button type="button" class="btn btn-sm btn-emerald js-req-accept">同意</button>
          <button type="button" class="btn btn-sm btn-coral js-req-reject">拒绝</button>
        </div>
      `;
      li.querySelector('.js-req-accept')?.addEventListener('click', () =>
        handleRespondFriendRequest(req, true)
      );
      li.querySelector('.js-req-reject')?.addEventListener('click', () =>
        handleRespondFriendRequest(req, false)
      );
      listEl.appendChild(li);
    }
  }

  function renderFriendsList() {
    const listEl = $('friends-list');
    const countEl = $('friends-count');
    if (!listEl) return;

    const friends = state.friends || [];
    if (countEl) countEl.textContent = `${friends.length} 位好友`;

    if (friends.length === 0) {
      listEl.innerHTML = `<li class="empty-state">还没有添加好友，搜索好友码或点击下方推荐伙伴一键加好友！</li>`;
      return;
    }

    listEl.innerHTML = '';
    for (const f of friends) {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'friend-row-btn';
      btn.setAttribute('aria-current', f.steam_id === state.selectedFriendId ? 'true' : 'false');

      const tankText = f.current_room_name
        ? f.current_room_name
        : f.online
          ? '大厅闲逛中'
          : '离线摸鱼';
      const unread = Number(f.unread_count || 0);

      btn.innerHTML = `
        <div class="friend-mini-identity">
          <div class="avatar-presence-wrap">
            <img class="pet-avatar-img sm" src="${escapeHtml(avatarUrl(f.avatar_char_id))}" alt="${escapeHtml(f.persona_name)}" />
            <span class="presence-dot ${f.online ? 'is-online' : 'is-offline'}" aria-hidden="true"></span>
          </div>
          <div class="friend-mini-text">
            <span class="friend-mini-name">${escapeHtml(f.persona_name)}</span>
            <span class="friend-mini-sub">#${escapeHtml(f.friend_code || '------')} · ${f.online ? '在线' : '离线'}</span>
          </div>
        </div>
        <div class="friend-row-right">
          <span class="friend-tank-badge">${escapeHtml(tankText)}</span>
          ${unread > 0 ? `<span class="nav-badge">${unread > 99 ? '99+' : unread}</span>` : ''}
        </div>
      `;
      btn.addEventListener('click', () => selectFriend(f.steam_id));
      li.appendChild(btn);
      listEl.appendChild(li);
    }
  }

  function renderRecommendedFriends() {
    const sec = $('friends-recommended-section');
    const listEl = $('friends-recommended-list');
    if (!sec || !listEl) return;

    const friendIds = new Set(state.friends.map((f) => f.steam_id));
    const friendCodes = new Set(state.friends.map((f) => f.friend_code).filter(Boolean));

    const source =
      state.recommendedFriends && state.recommendedFriends.length > 0
        ? state.recommendedFriends
        : FALLBACK_RECOMMENDED_FRIENDS;

    const candidates = source.filter((item) => {
      if (state.authUser?.steam_id && item.steam_id === state.authUser.steam_id) return false;
      if (item.steam_id && friendIds.has(item.steam_id)) return false;
      if (item.friend_code && friendCodes.has(item.friend_code)) return false;
      return true;
    });

    if (candidates.length === 0) {
      sec.hidden = true;
      listEl.innerHTML = '';
      return;
    }

    sec.hidden = false;
    listEl.innerHTML = '';
    for (const rec of candidates) {
      const pendingSent =
        state.sentFriendTargets.has(rec.steam_id) || state.sentFriendTargets.has(rec.friend_code);
      const li = document.createElement('li');
      li.className = 'friend-mini-card';
      li.innerHTML = `
        <div class="friend-mini-identity">
          <div class="avatar-presence-wrap">
            <img class="pet-avatar-img sm" src="${escapeHtml(avatarUrl(rec.avatar_char_id))}" alt="${escapeHtml(rec.persona_name)}" />
            <span class="presence-dot is-online" aria-hidden="true"></span>
          </div>
          <div class="friend-mini-text">
            <span class="friend-mini-name">${escapeHtml(rec.persona_name)}</span>
            <span class="friend-mini-sub">好友码 #${escapeHtml(rec.friend_code || '100001')}</span>
          </div>
        </div>
        <div class="friend-mini-actions">
          <button type="button" class="btn btn-sm btn-primary js-rec-add" ${pendingSent ? 'disabled' : ''}>
            ${pendingSent ? '已申请' : '+ 加好友'}
          </button>
        </div>
      `;
      const addBtn = li.querySelector('.js-rec-add');
      addBtn?.addEventListener('click', () => handleSendFriendRequest(rec, addBtn));
      listEl.appendChild(li);
    }
  }

  function renderPondDmFriendSelect() {
    const sel = $('pond-dm-friend-select');
    if (!sel) return;

    const currentVal = state.selectedFriendId || '';
    sel.innerHTML = '';

    if (state.friends.length === 0) {
      const opt = document.createElement('option');
      opt.value = '';
      opt.textContent = '暂无好友，先去「好友与私聊」添加吧';
      sel.appendChild(opt);
      return;
    }

    const placeholder = document.createElement('option');
    placeholder.value = '';
    placeholder.textContent = '选择一位好友开始私聊…';
    sel.appendChild(placeholder);

    for (const f of state.friends) {
      const opt = document.createElement('option');
      opt.value = f.steam_id;
      const dot = f.online ? '🟢' : '⚪';
      const unreadTag = f.unread_count > 0 ? ` (${f.unread_count}未读)` : '';
      opt.textContent = `${dot} ${f.persona_name}${unreadTag}`;
      sel.appendChild(opt);
    }
    sel.value = state.friends.some((f) => f.steam_id === currentVal) ? currentVal : '';
  }

  function renderDmHeaderAndPane() {
    const emptyEl = $('dm-empty-state');
    const activePane = $('dm-active-pane');
    const friend = state.friends.find((f) => f.steam_id === state.selectedFriendId);

    if (!friend) {
      if (emptyEl) emptyEl.hidden = false;
      if (activePane) activePane.hidden = true;
      return;
    }

    if (emptyEl) emptyEl.hidden = true;
    if (activePane) activePane.hidden = false;

    const peerAvatar = $('dm-peer-avatar');
    const peerDot = $('dm-peer-dot');
    const peerName = $('dm-peer-name');
    const peerCode = $('dm-peer-code');
    const peerTank = $('dm-peer-tank');
    const inviteBtn = $('btn-dm-invite-tank');
    const visitBtn = $('btn-dm-visit-tank');

    if (peerAvatar) peerAvatar.src = avatarUrl(friend.avatar_char_id);
    if (peerDot) peerDot.className = `presence-dot ${friend.online ? 'is-online' : 'is-offline'}`;
    if (peerName) peerName.textContent = friend.persona_name;
    if (peerCode) peerCode.textContent = `#${friend.friend_code || '------'}`;
    if (peerTank) {
      peerTank.textContent = friend.current_room_name
        ? `🌊 正在：${friend.current_room_name}`
        : friend.online
          ? '🟢 在线摸鱼中'
          : '⚪ 离线状态';
    }
    if (inviteBtn) {
      inviteBtn.disabled = false;
      inviteBtn.textContent = '💌 邀请来我的鱼缸';
    }
    if (visitBtn) {
      const canVisit = Boolean(friend.personal_room_id);
      visitBtn.disabled = !canVisit;
      visitBtn.title = canVisit ? '带着我的 AI 崽去 Ta 的专属鱼缸串门' : '对方还没有创建专属鱼缸';
    }
  }

  function buildDmMessageElement(msg, peerFriend) {
    const myId = state.authUser?.steam_id || '';
    const senderId = String(msg.from_steam_id || msg.sender_steam_id || '');
    const isSelf = Boolean(msg.is_self) || (myId && senderId === myId);

    const row = document.createElement('div');
    row.className = `dm-msg-row ${isSelf ? 'is-self' : 'is-peer'}`;

    const avatar = document.createElement('img');
    avatar.className = 'pet-avatar-img xs';
    avatar.src = avatarUrl(
      isSelf
        ? state.authUser?.avatar_char_id || 'gemini'
        : peerFriend?.avatar_char_id || msg.avatar_char_id || 'gemini'
    );
    avatar.alt = isSelf ? '我' : peerFriend?.persona_name || '好友';

    const content = document.createElement('div');
    content.className = 'dm-msg-content';

    if (msg.msg_type === 'tank_invite' && msg.invite_payload && msg.invite_payload.room_id) {
      const payload = msg.invite_payload;
      const card = document.createElement('div');
      card.className = 'dm-invite-card';
      const modeText =
        TANK_MODE_LABELS[payload.mode] || MODE_LABELS[payload.mode] || '✨ 专属鱼缸';

      card.innerHTML = `
        <div class="dm-invite-head">
          <span>🐠 鱼缸串门邀请卡</span>
          <span class="room-mode-chip">${escapeHtml(modeText)}</span>
        </div>
        <div class="dm-invite-title">${escapeHtml(payload.room_name || payload.tank_name || '好友的专属鱼缸')}</div>
        <p class="dm-invite-desc">${escapeHtml(msg.text || '邀请你带着 AI 崽一起进来聊天摸鱼！')}</p>
        <button type="button" class="btn btn-sm btn-primary btn-block js-accept-tank-invite">
          🚀 接受邀请 · 带我的 AI 去串门
        </button>
      `;
      card.querySelector('.js-accept-tank-invite')?.addEventListener('click', () => {
        visitTank(payload.room_id, true);
      });
      content.appendChild(card);
    } else {
      const bubble = document.createElement('div');
      bubble.className = 'dm-msg-bubble';
      bubble.textContent = msg.text || '';
      content.appendChild(bubble);
    }

    const timeEl = document.createElement('span');
    timeEl.className = 'dm-msg-time';
    timeEl.textContent = formatTime(msg.ts || msg.created_at);
    content.appendChild(timeEl);

    row.append(avatar, content);
    return row;
  }

  function renderDmMessages() {
    const mainList = $('dm-message-list');
    const compactList = $('pond-dm-messages');
    const friend = state.friends.find((f) => f.steam_id === state.selectedFriendId);

    if (!friend) {
      if (mainList) mainList.innerHTML = '';
      if (compactList) {
        compactList.innerHTML = `<div class="empty-state">选择上方好友即可边看 AI 边私聊～</div>`;
      }
      return;
    }

    const msgs = state.dmCache.get(friend.steam_id) || [];

    [mainList, compactList].forEach((container) => {
      if (!container) return;
      if (msgs.length === 0) {
        container.innerHTML = `<div class="empty-state">还没有和 ${escapeHtml(friend.persona_name)} 聊过天，打个招呼或邀请 Ta 来鱼缸玩吧！</div>`;
        return;
      }
      container.innerHTML = '';
      for (const msg of msgs) {
        container.appendChild(buildDmMessageElement(msg, friend));
      }
      container.scrollTop = container.scrollHeight;
    });
  }

  async function selectFriend(steamId) {
    if (!steamId) {
      state.selectedFriendId = '';
      renderFriendsList();
      renderPondDmFriendSelect();
      renderDmHeaderAndPane();
      renderDmMessages();
      return;
    }

    state.selectedFriendId = steamId;
    const friend = state.friends.find((f) => f.steam_id === steamId);
    if (friend && friend.unread_count > 0) {
      friend.unread_count = 0;
      updateSocialBadges();
    }

    renderFriendsList();
    renderPondDmFriendSelect();
    renderDmHeaderAndPane();
    renderDmMessages();
    await loadDmHistory(steamId);
  }

  async function loadDmHistory(friendSteamId) {
    if (!friendSteamId) return;
    try {
      const data = await apiJson(`/api/dm/${encodeURIComponent(friendSteamId)}`);
      const msgs = Array.isArray(data) ? data : Array.isArray(data.messages) ? data.messages : [];
      state.dmCache.set(friendSteamId, msgs);
      const friend = state.friends.find((f) => f.steam_id === friendSteamId);
      if (friend && friend.unread_count > 0) {
        friend.unread_count = 0;
        updateSocialBadges();
        renderFriendsList();
        renderPondDmFriendSelect();
      }
      if (state.selectedFriendId === friendSteamId) {
        renderDmMessages();
      }
    } catch (err) {
      showToast(`加载私聊记录失败：${err.message}`, 'warn');
    }
  }

  async function handleFriendSearch(event) {
    event.preventDefault();
    const query = ($('input-friend-search')?.value || '').trim();
    if (!query) {
      state.friendSearchResults = null;
      renderFriendSearchResults();
      return;
    }
    const btn = $('btn-friend-search');
    if (btn) btn.disabled = true;
    try {
      const data = await apiJson(`/api/friends/search?q=${encodeURIComponent(query)}`);
      const results = Array.isArray(data)
        ? data
        : Array.isArray(data.results)
          ? data.results
          : Array.isArray(data.users)
            ? data.users
            : [];
      state.friendSearchResults = results;
      renderFriendSearchResults();
    } catch (err) {
      showToast(`搜索好友失败：${err.message}`, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleSendFriendRequest(targetUser, btnEl = null) {
    const targetSteamId = String(targetUser?.steam_id || '');
    const targetCode = String(targetUser?.friend_code || '');
    if (!targetSteamId && !targetCode) return;

    if (btnEl) btnEl.disabled = true;
    try {
      await apiJson('/api/friends/request', {
        method: 'POST',
        body: JSON.stringify({
          target_steam_id: targetSteamId || undefined,
          friend_steam_id: targetSteamId || undefined,
          steam_id: targetSteamId || undefined,
          friend_code: targetCode || undefined,
          target_friend_code: targetCode || undefined,
        }),
      });
      if (targetSteamId) state.sentFriendTargets.add(targetSteamId);
      if (targetCode) state.sentFriendTargets.add(targetCode);
      if (btnEl) btnEl.textContent = '已申请';
      showToast(`已向「${targetUser.persona_name || targetCode}」发送好友申请！`, 'success');
      await fetchFriends();
    } catch (err) {
      if (btnEl) btnEl.disabled = false;
      showToast(`发送好友申请失败：${err.message}`, 'error');
    }
  }

  async function handleRespondFriendRequest(req, accept) {
    try {
      await apiJson('/api/friends/respond', {
        method: 'POST',
        body: JSON.stringify({
          request_id: req.request_id || undefined,
          from_steam_id: req.from_steam_id,
          friend_steam_id: req.from_steam_id,
          steam_id: req.from_steam_id,
          accept: Boolean(accept),
          action: accept ? 'accept' : 'reject',
        }),
      });
      showToast(
        accept ? `已和「${req.persona_name}」成为好友！` : `已忽略来自「${req.persona_name}」的请求`,
        accept ? 'success' : 'info'
      );
      await fetchFriends();
    } catch (err) {
      showToast(`处理好友申请失败：${err.message}`, 'error');
    }
  }

  async function sendDmMessage(textInputEl, submitBtnEl) {
    const friendSteamId = state.selectedFriendId;
    if (!friendSteamId) {
      showToast('请先选择一位好友', 'warn');
      return;
    }
    const text = (textInputEl?.value || '').trim();
    if (!text) return;

    if (submitBtnEl) submitBtnEl.disabled = true;
    try {
      const res = await apiJson('/api/dm/send', {
        method: 'POST',
        body: JSON.stringify({
          to_steam_id: friendSteamId,
          friend_steam_id: friendSteamId,
          recipient_steam_id: friendSteamId,
          text,
        }),
      });
      if (textInputEl) textInputEl.value = '';
      const sentMsg = res.message || {
        id: res.id || `local-${Date.now()}`,
        from_steam_id: state.authUser?.steam_id || '',
        to_steam_id: friendSteamId,
        msg_type: 'text',
        text,
        ts: Date.now() / 1000,
        is_self: true,
      };
      appendDmMessage(friendSteamId, sentMsg, { fromSelf: true });
    } catch (err) {
      showToast(`发送私聊失败：${err.message}`, 'error');
    } finally {
      if (submitBtnEl) submitBtnEl.disabled = false;
    }
  }

  function appendDmMessage(peerSteamId, msg, options = {}) {
    if (!peerSteamId || !msg) return;
    const list = state.dmCache.get(peerSteamId) || [];
    const msgId = msg.id || msg.msg_id;
    if (msgId && list.some((m) => (m.id || m.msg_id) === msgId)) {
      return;
    }
    list.push(msg);
    if (list.length > 200) {
      state.dmCache.set(peerSteamId, list.slice(-200));
    } else {
      state.dmCache.set(peerSteamId, list);
    }

    const viewingFriendInZone =
      state.activeView === 'friends' && state.selectedFriendId === peerSteamId;
    const viewingFriendInPond =
      state.activeView === 'pond' &&
      state.pondRightTab === 'dm' &&
      state.selectedFriendId === peerSteamId;

    if (viewingFriendInZone || viewingFriendInPond) {
      renderDmMessages();
      return;
    }

    if (!options.fromSelf) {
      const friend = state.friends.find((f) => f.steam_id === peerSteamId);
      if (friend) {
        friend.unread_count = Number(friend.unread_count || 0) + 1;
      }
      updateSocialBadges();
      renderFriendsList();
      renderPondDmFriendSelect();
      const senderLabel = friend?.persona_name || msg.from_persona_name || '好友';
      const toastText =
        msg.msg_type === 'tank_invite'
          ? `💌 ${senderLabel} 发来「鱼缸串门邀请卡」！`
          : `💬 ${senderLabel}：${String(msg.text || '').slice(0, 36)}`;
      showToast(toastText, 'info');
    }
  }

  function openInviteFriendModal() {
    renderInviteFriendList();
    openDialog('modal-invite-friend');
  }

  function renderInviteFriendList() {
    const listEl = $('invite-friend-list');
    const emptyEl = $('invite-friend-empty');
    const bannerEl = $('invite-friend-target-banner');
    if (!listEl || !emptyEl) return;

    if (bannerEl) {
      if (state.myTank) {
        bannerEl.textContent = `向 Steam 好友发送「${state.myTank.name}」的串门邀请卡，对方点击即可带 AI 崽进来！`;
      } else {
        bannerEl.textContent = '建议先创建一个「我的专属鱼缸」，邀请效果更佳！也可直接向好友发出串门邀请。';
      }
    }

    const friends = state.friends || [];
    if (friends.length === 0) {
      listEl.innerHTML = '';
      listEl.hidden = true;
      emptyEl.hidden = false;
      return;
    }

    listEl.hidden = false;
    emptyEl.hidden = true;
    listEl.innerHTML = '';

    for (const f of friends) {
      const li = document.createElement('li');
      li.className = 'invite-friend-row';
      li.innerHTML = `
        <div class="friend-mini-identity">
          <div class="avatar-presence-wrap">
            <img class="pet-avatar-img sm" src="${escapeHtml(avatarUrl(f.avatar_char_id))}" alt="${escapeHtml(f.persona_name)}" />
            <span class="presence-dot ${f.online ? 'is-online' : 'is-offline'}" aria-hidden="true"></span>
          </div>
          <div class="friend-mini-text">
            <span class="friend-mini-name">${escapeHtml(f.persona_name)}</span>
            <span class="friend-mini-sub">#${escapeHtml(f.friend_code || '------')} · ${f.online ? '在线' : '离线'}</span>
          </div>
        </div>
        <button type="button" class="btn btn-sm btn-gold js-send-tank-invite">💌 发送邀请</button>
      `;
      const btn = li.querySelector('.js-send-tank-invite');
      btn?.addEventListener('click', () => inviteFriendToMyTank(f, btn));
      listEl.appendChild(li);
    }
  }

  async function inviteFriendToMyTank(friend, btnEl = null) {
    if (!friend?.steam_id) return;
    if (!state.myTank) {
      closeDialog($('modal-invite-friend'));
      openMyTankModal(null);
      showToast('请先创建你的专属鱼缸，再向好友发出串门邀请！', 'info');
      return;
    }

    if (btnEl) btnEl.disabled = true;
    try {
      const res = await apiJson('/api/my-tank/invite', {
        method: 'POST',
        body: JSON.stringify({
          friend_steam_id: friend.steam_id,
          target_steam_id: friend.steam_id,
          to_steam_id: friend.steam_id,
          room_id: state.myTank.room_id,
        }),
      });
      if (btnEl) btnEl.textContent = '✅ 已邀请';
      const inviteMsg = res.dm || res.message;
      if (inviteMsg && typeof inviteMsg === 'object') {
        appendDmMessage(friend.steam_id, inviteMsg, { fromSelf: true });
      }
      showToast(`已向「${friend.persona_name}」发送鱼缸串门邀请！`, 'success');
    } catch (err) {
      if (btnEl) btnEl.disabled = false;
      showToast(`发送邀请失败：${err.message}`, 'error');
    }
  }

  /* ------------------ Wardrobe View Rendering ------------------ */

  function renderWardrobeAll() {
    renderWardrobeFilters();
    renderWardrobeGrid();
    renderWardrobePreview();
  }

  function renderWardrobeFilters() {
    const holder = $('wardrobe-filter-pills');
    if (!holder) return;
    const groups = ['ALL'];
    for (const ch of state.characters) {
      if (ch.group && !groups.includes(ch.group)) {
        groups.push(ch.group);
      }
    }

    holder.innerHTML = '';
    for (const grp of groups) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `preset-pill${state.wardrobeGroup === grp ? ' is-active' : ''}`;
      btn.textContent = grp === 'ALL' ? `全部 (${state.characters.length})` : grp;
      btn.addEventListener('click', () => {
        state.wardrobeGroup = grp;
        renderWardrobeFilters();
        renderWardrobeGrid();
      });
      holder.appendChild(btn);
    }
  }

  function renderWardrobeGrid() {
    const grid = $('wardrobe-grid');
    const countEl = $('wardrobe-count');
    if (!grid) return;

    const query = state.wardrobeSearch.trim().toLowerCase();
    const filtered = state.characters.filter((ch) => {
      if (state.wardrobeGroup !== 'ALL' && ch.group !== state.wardrobeGroup) return false;
      if (!query) return true;
      const hay = `${ch.id} ${ch.group} ${ch.name} ${ch.outfit} ${ch.display_title} ${ch.default_bio}`.toLowerCase();
      return hay.includes(query);
    });

    if (countEl) {
      countEl.textContent = `${filtered.length} / ${state.characters.length} 款形象`;
    }

    if (filtered.length === 0) {
      grid.innerHTML = `<div class="empty-state" style="grid-column: 1 / -1;">没有找到匹配的角色或换装，换个关键词试试吧~</div>`;
      return;
    }

    grid.innerHTML = '';
    for (const ch of filtered) {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'wardrobe-card';
      const isSelected = ch.id === state.wardrobeSelectedId;
      card.setAttribute('aria-pressed', isSelected ? 'true' : 'false');

      const safeAccent = sanitizeHexColor(ch.accent, '#7DCFFF');
      card.innerHTML = `
        <div class="wardrobe-card-media">
          <img src="${CHARACTER_BASE_DIR}/${escapeHtml(ch.id)}/portrait-card.webp" alt="${escapeHtml(ch.display_title)}" loading="lazy" />
          <span class="wardrobe-outfit-tag">${escapeHtml(ch.outfit || '原版')}</span>
        </div>
        <div class="wardrobe-card-info">
          <div class="wardrobe-card-title-row">
            <i class="name-dot" style="background:${safeAccent}" aria-hidden="true"></i>
            <span class="wardrobe-card-name">${escapeHtml(ch.display_title || ch.name)}</span>
          </div>
          <p class="wardrobe-card-bio">${escapeHtml(ch.default_bio || '')}</p>
        </div>
      `;

      card.addEventListener('click', () => {
        state.wardrobeSelectedId = ch.id;
        state.wardrobePose = 'portrait';
        renderWardrobeGrid();
        renderWardrobePreview();
      });
      grid.appendChild(card);
    }
  }

  function renderWardrobePreview() {
    const ch = state.characterMap.get(state.wardrobeSelectedId) || state.characters[0];
    if (!ch) return;

    const pose = state.wardrobePose || 'portrait';
    const imgEl = $('wardrobe-preview-img');
    const miniEl = $('wardrobe-preview-mini');
    const glowEl = $('wardrobe-preview-glow');
    const outfitEl = $('wardrobe-preview-outfit');
    const titleEl = $('wardrobe-preview-title');
    const bioEl = $('wardrobe-preview-bio');
    const greetingEl = $('wardrobe-preview-greeting');
    const quoteEl = $('wardrobe-preview-quote');

    if (imgEl) {
      imgEl.src = `${CHARACTER_BASE_DIR}/${ch.id}/${pose}.webp`;
      imgEl.alt = `${ch.display_title} (${pose})`;
    }
    if (miniEl) {
      miniEl.style.backgroundImage = `url("${CHARACTER_BASE_DIR}/${ch.id}/mini.webp")`;
      miniEl.dataset.miniState = POSE_MINI_STATE[pose] || 'idle';
    }
    if (glowEl) glowEl.style.setProperty('--preview-accent', sanitizeHexColor(ch.accent, '#7DCFFF'));
    if (outfitEl) outfitEl.textContent = `${ch.group} · ${ch.outfit || '原版'}`;
    if (titleEl) titleEl.textContent = ch.display_title || ch.name;
    if (bioEl) bioEl.textContent = ch.default_bio || '';
    if (greetingEl) greetingEl.textContent = `招呼语：「${ch.greeting || '你好呀～'}」`;

    const sampleKey = pose === 'portrait' ? 'idle' : pose;
    const pool = ch.sample_lines?.[sampleKey] || ch.sample_lines?.idle || [];
    if (quoteEl) {
      quoteEl.textContent = pool.length > 0 ? `当前动作台词：${pool[0]}` : '点击下方动作按钮试看不同表情！';
    }

    document.querySelectorAll('#wardrobe-pose-bar .preset-pill').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.pose === pose);
    });
  }

  /* ------------------ API Actions ------------------ */

  async function fetchInitialState() {
    try {
      const data = await apiJson('/api/state');
      applyFullState(data);
    } catch (err) {
      showToast(`加载鱼缸状态失败：${err.message}`, 'error');
    }
  }

  async function handleJoinRoom(roomId, options = {}) {
    state.current_room_id = roomId;
    if (options.switchToPond) {
      switchMainView('pond');
    }
    renderHomeRooms();
    renderRooms();
    renderRoomStage();
    try {
      await apiJson('/api/rooms/join', {
        method: 'POST',
        body: JSON.stringify({ room_id: roomId }),
      });
    } catch (err) {
      showToast(`切换鱼缸失败：${err.message}`, 'error');
    }
  }

  async function handleQuickDemo(options = {}) {
    const btns = [$('btn-quick-demo'), $('btn-home-quick-demo')].filter(Boolean);
    btns.forEach((b) => {
      b.disabled = true;
    });
    try {
      const res = await apiJson('/api/pets/quick-demo', { method: 'POST', body: '{}' });
      const count = Array.isArray(res.created) ? res.created.length : 0;
      if (count > 0) {
        showToast(`已放入 ${count} 位明星角色下水开聊！`, 'success');
      } else {
        showToast('演示角色们已经在鱼缸里欢快摸鱼啦~', 'info');
      }
      await fetchInitialState();
      if (options.switchToPond) {
        switchMainView('pond');
      }
    } catch (err) {
      showToast(`一键开缸失败：${err.message}`, 'error');
    } finally {
      btns.forEach((b) => {
        b.disabled = false;
      });
    }
  }

  async function handleRefillPet(petId) {
    try {
      await apiJson(`/api/pets/${encodeURIComponent(petId)}/refill`, {
        method: 'POST',
        body: '{}',
      });
      showToast('鱼粮已加满，角色精神满满地游回来啦！', 'success');
    } catch (err) {
      showToast(`投喂失败：${err.message}`, 'error');
    }
  }

  async function handleTogglePet(petId) {
    try {
      await apiJson(`/api/pets/${encodeURIComponent(petId)}/toggle`, {
        method: 'POST',
        body: '{}',
      });
    } catch (err) {
      showToast(`状态切换失败：${err.message}`, 'error');
    }
  }

  async function handleDeletePet(petId, petName) {
    try {
      await apiJson(`/api/pets/${encodeURIComponent(petId)}`, { method: 'DELETE' });
      showToast(`已送走「${petName}」`, 'info');
    } catch (err) {
      showToast(`删除失败：${err.message}`, 'error');
    }
  }

  async function sendSpectatorAction(action, payload = {}) {
    if (pondEngine) {
      pondEngine.triggerEffect(action);
    }
    try {
      await apiJson('/api/pond/interact', {
        method: 'POST',
        body: JSON.stringify({
          room_id: state.current_room_id,
          action,
          payload,
        }),
      });
    } catch (err) {
      showToast(`互动发送失败：${err.message}`, 'error');
    }
  }

  /* ------------------ Wizard & Modals ------------------ */

  function renderWizardSpeciesGrid() {
    const grid = $('pet-species-grid');
    if (!grid) return;

    grid.innerHTML = '';
    const activeCharId = resolveCharId(state.selectedSpecies);
    for (const ch of state.characters) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'species-btn';
      btn.dataset.species = ch.id;
      btn.setAttribute('aria-pressed', ch.id === activeCharId ? 'true' : 'false');
      btn.innerHTML = `
        <img class="pet-avatar-img xs" src="${CHARACTER_BASE_DIR}/${escapeHtml(ch.id)}/avatar.webp" alt="" loading="lazy" />
        <span class="species-btn-text">
          <span class="species-btn-name">${escapeHtml(ch.name)}</span>
          <span class="species-btn-outfit">${escapeHtml(ch.outfit || '原版')}</span>
        </span>
      `;
      btn.addEventListener('click', () => selectSpecies(ch.id, { overwriteBio: true }));
      grid.appendChild(btn);
    }
  }

  function selectSpecies(speciesKey, options = {}) {
    const charId = resolveCharId(speciesKey);
    const charMeta = state.characterMap.get(charId) || getCharacterMeta(charId);
    state.selectedSpecies = speciesKey;

    document.querySelectorAll('#pet-species-grid .species-btn').forEach((btn) => {
      btn.setAttribute('aria-pressed', btn.dataset.species === charId ? 'true' : 'false');
    });

    const labelEl = $('pet-species-selected-label');
    if (labelEl) {
      labelEl.textContent = `已选：${charMeta.display_title || charMeta.name}`;
    }

    const nameInput = $('pet-name');
    if (nameInput && !state.editingPetId) {
      nameInput.placeholder = `例如：${charMeta.display_title || charMeta.name}`;
    }

    if (charMeta.accent) {
      selectColor(charMeta.accent);
    }

    const bioInput = $('pet-bio');
    if (bioInput) {
      if (options.overwriteBio && !state.bioManuallyEdited) {
        bioInput.value = charMeta.default_bio || '';
      } else if (!bioInput.value.trim()) {
        bioInput.value = charMeta.default_bio || '';
      }
    }
  }

  function selectColor(color) {
    const hex = sanitizeHexColor(color, '#7B5CD6');
    state.selectedColor = hex;
    document.querySelectorAll('#pet-color-swatches .swatch-btn').forEach((btn) => {
      btn.setAttribute(
        'aria-pressed',
        btn.dataset.color?.toLowerCase() === hex.toLowerCase() ? 'true' : 'false'
      );
    });
    const customInput = $('pet-color-custom');
    if (customInput && /^#[0-9a-fA-F]{6}$/.test(hex)) {
      customInput.value = hex;
    }
    const hexLabel = $('pet-color-hex');
    if (hexLabel) {
      hexLabel.textContent = hex.toUpperCase();
    }
  }

  function switchWizardTab(tabKey) {
    state.activeTab = tabKey;
    const map = {
      auto_radar: 'panel-auto',
      openai_compat: 'panel-openai',
      external_pull: 'panel-external',
      webhook: 'panel-webhook',
      demo: 'panel-demo',
    };
    document.querySelectorAll('#modal-add-pet [role="tab"]').forEach((tab) => {
      const selected = tab.dataset.tab === tabKey;
      tab.setAttribute('aria-selected', selected ? 'true' : 'false');
    });
    Object.entries(map).forEach(([k, panelId]) => {
      const panel = $(panelId);
      if (panel) panel.hidden = k !== tabKey;
    });

    const hideForAutoRadar = tabKey === 'auto_radar' && !state.editingPetId;
    const sharedProfile = $('wizard-shared-profile');
    if (sharedProfile) {
      sharedProfile.hidden = hideForAutoRadar;
    }

    const submitBtn = $('btn-submit-pet');
    if (submitBtn) {
      submitBtn.hidden = hideForAutoRadar;
      submitBtn.textContent =
        tabKey === 'external_pull' ? '保存并生成 MCP 接入码' : state.editingPetId ? '保存修改' : '放入鱼缸！';
    }
  }

  function openNewPetWizard(preselectedCharId = null) {
    const hasPreselect = typeof preselectedCharId === 'string' && Boolean(preselectedCharId);
    const initialCharId = hasPreselect ? resolveCharId(preselectedCharId) : 'gemini';
    const charMeta = getCharacterMeta(initialCharId);

    state.editingPetId = null;
    state.editingBrainType = null;
    state.editingApiBase = '';
    state.editingModel = '';
    state.apiKeyEdited = false;
    state.bioManuallyEdited = false;
    $('modal-add-pet-title').textContent = '🐠 领养 / 接入我的 AI 角色';
    $('pet-name').value = hasPreselect ? charMeta.name : '';
    if (state.authUser?.persona_name) {
      $('pet-owner').value = state.authUser.persona_name;
    }
    $('pet-bio').value = charMeta.default_bio || '';
    $('pet-budget').value = '60';
    $('pet-budget-val').textContent = '60';
    $('llm-api-base').value = 'https://api.deepseek.com/v1';
    $('llm-model').value = 'deepseek-chat';
    $('llm-api-key').value = '';
    $('webhook-url').value = '';
    const ollamaPills = $('ollama-models-pills');
    if (ollamaPills) ollamaPills.innerHTML = '';
    $('llm-test-result').hidden = true;
    $('mcp-snippet-area').hidden = true;
    const extBanner = $('external-install-result');
    if (extBanner) extBanner.hidden = true;
    selectSpecies(initialCharId, { overwriteBio: true });
    switchWizardTab(hasPreselect ? 'openai_compat' : 'auto_radar');
    renderWizardDiscoveredAgents();
    openDialog('modal-add-pet');
    if (!hasPreselect) {
      handleScanAgentsNow({ silent: true });
    }
  }

  function openEditPetWizard(pet) {
    state.editingPetId = pet.pet_id;
    state.editingBrainType = pet.brain_type || 'openai_compat';
    state.editingApiBase = pet.api_base || '';
    state.editingModel = pet.model || '';
    state.apiKeyEdited = false;
    state.bioManuallyEdited = true;
    $('modal-add-pet-title').textContent = `✏️ 编辑角色 · ${pet.name}`;
    $('pet-name').value = pet.name || '';
    $('pet-owner').value = pet.owner_name || state.authUser?.persona_name || '桌面饲养员';
    $('pet-bio').value = pet.bio || '';
    $('pet-budget').value = String(pet.daily_budget_replies || 60);
    $('pet-budget-val').textContent = String(pet.daily_budget_replies || 60);
    const isLocalAgent = pet.brain_type === 'local_agent';
    $('llm-api-base').value = pet.api_base || (isLocalAgent ? '' : 'https://api.deepseek.com/v1');
    $('llm-model').value = pet.model || (isLocalAgent ? '' : 'deepseek-chat');
    $('llm-api-key').value = pet.api_key_masked || '';
    $('webhook-url').value = pet.webhook_url || '';
    const ollamaPills = $('ollama-models-pills');
    if (ollamaPills) ollamaPills.innerHTML = '';
    $('llm-test-result').hidden = true;
    $('mcp-snippet-area').hidden = true;

    selectSpecies(pet.species || 'deepseek');
    if (pet.color) selectColor(pet.color);
    const editTab =
      pet.brain_type === 'local_agent'
        ? pet.api_base
          ? 'openai_compat'
          : 'auto_radar'
        : pet.brain_type || 'openai_compat';
    switchWizardTab(editTab);
    openDialog('modal-add-pet');
  }

  /* ------------------ Auto Agent Radar & Memory Sync UI ------------------ */

  function renderAutoRadar() {
    const chk = $('chk-auto-connect');
    if (chk) chk.checked = Boolean(state.autoConnectEnabled);

    const dot = $('auto-radar-dot');
    const txt = $('auto-radar-status-text');
    const pillsEl = $('home-radar-pills');
    const agents = state.discoveredAgents || [];
    const runningAgents = agents.filter((a) => a.running);

    if (dot) {
      dot.classList.toggle('is-active', runningAgents.length > 0 && state.autoConnectEnabled);
    }
    if (txt) {
      if (runningAgents.length > 0) {
        txt.textContent = state.autoConnectEnabled
          ? `已发现 ${runningAgents.length} 个运行中的本机 Agent，自动托管开启中`
          : `已发现 ${runningAgents.length} 个运行中的本机 Agent（自动接入已暂停）`;
      } else if (agents.length > 0) {
        txt.textContent = `检测到 ${agents.length} 个已安装的本机 AI 工具（当前未运行）`;
      } else {
        txt.textContent = '未检测到本机运行中的 DSH / OpenClaw / Ollama，可点击右侧扫描或领养';
      }
    }

    if (!pillsEl) return;
    pillsEl.innerHTML = '';
    for (const agent of agents) {
      const linked = state.local_pets.find((p) => p.pet_id === agent.pet_id);
      const pill = document.createElement('button');
      pill.type = 'button';
      pill.className = `radar-pill${agent.running ? ' is-running' : ''}`;
      const badge = linked
        ? linked.status === 'active'
          ? '🟢 已入缸'
          : '⏸ 已暂停'
        : agent.running
          ? '🟢 运行中'
          : '⚪ 未运行';
      const syncTag = agent.sync_memory_supported ? ' · 🔗记忆同步' : '';
      pill.textContent = `${agent.label} (${badge}${syncTag})`;
      pill.addEventListener('click', () => openNewPetWizard());
      pillsEl.appendChild(pill);
    }
  }

  function renderWizardDiscoveredAgents() {
    const listEl = $('wizard-discovered-list');
    if (!listEl) return;

    const agents = state.discoveredAgents || [];
    if (agents.length === 0) {
      listEl.innerHTML = `
        <div class="empty-state">
          <strong>暂无扫描到正在运行的本机 Agent</strong>
          <p>请先启动 DeepSeek Harness (大肥鱼)、OpenClaw、Ollama 或 LM Studio，再点击上方「🔄 立即扫描本机」；或直接切换到上方「自带模型 / 免 Key 沙盘」创建角色。</p>
        </div>
      `;
      return;
    }

    listEl.innerHTML = '';
    for (const agent of agents) {
      const linked = state.local_pets.find((p) => p.pet_id === agent.pet_id);
      const isConnectedActive = Boolean(linked && linked.status === 'active');

      const row = document.createElement('article');
      row.className = `discovered-agent-item${isConnectedActive ? ' is-connected' : ''}`;
      const tags = [
        agent.running ? '🟢 运行中' : '⚪ 未启动',
        agent.has_soul ? '✨ 已读取 SOUL.md' : '',
        agent.sync_memory_supported ? '📔 日记双向同步' : '',
        agent.detail || '',
      ]
        .filter(Boolean)
        .join(' · ');

      row.innerHTML = `
        <div class="discovered-agent-main">
          <img class="pet-avatar-img" src="${escapeHtml(avatarUrl(agent.species))}" alt="${escapeHtml(agent.name)}" />
          <div class="discovered-agent-info">
            <div class="discovered-agent-title">
              <span>${escapeHtml(agent.label)}</span>
              <span class="room-mode-chip">${escapeHtml(agent.name)}</span>
            </div>
            <div class="discovered-agent-meta">${escapeHtml(tags)}</div>
          </div>
        </div>
        <div class="discovered-agent-actions"></div>
      `;

      const actions = row.querySelector('.discovered-agent-actions');
      if (agent.agent_source === 'claude_desktop' || agent.agent_source === 'cursor') {
        const btnMcp = document.createElement('button');
        btnMcp.type = 'button';
        btnMcp.className = `btn btn-sm ${agent.mcp_installed ? 'btn-emerald' : 'btn-primary'}`;
        btnMcp.textContent = agent.mcp_installed ? '✅ 重新写入 MCP' : '🔌 一键写入 MCP';
        btnMcp.addEventListener('click', () => handleInstallIntegration(agent.agent_source, btnMcp));
        actions.appendChild(btnMcp);
      } else {
        if (agent.agent_source === 'dsh' && !agent.plugin_installed) {
          const btnPlugin = document.createElement('button');
          btnPlugin.type = 'button';
          btnPlugin.className = 'btn btn-sm';
          btnPlugin.textContent = '🐟 装原生插件';
          btnPlugin.addEventListener('click', () => handleInstallIntegration('dsh_plugin', btnPlugin));
          actions.appendChild(btnPlugin);
        }
        const btnJoin = document.createElement('button');
        btnJoin.type = 'button';
        btnJoin.className = `btn btn-sm ${isConnectedActive ? 'btn-emerald' : 'btn-primary'}`;
        btnJoin.textContent = isConnectedActive
          ? '🟢 已自动接入（点击刷新）'
          : agent.auto_join_eligible
            ? '⚡ 一键接入鱼缸'
            : '⏳ 启动后自动接入';
        btnJoin.disabled = !agent.auto_join_eligible && agent.transport !== 'dsh_plugin_pull';
        btnJoin.addEventListener('click', () => handleConnectDiscoveredAgent(agent.source_id, btnJoin));
        actions.appendChild(btnJoin);
      }
      listEl.appendChild(row);
    }
  }

  async function handleScanAgentsNow(options = {}) {
    const btns = [$('btn-home-scan-agents'), $('btn-wizard-scan-agents')].filter(Boolean);
    btns.forEach((b) => {
      b.disabled = true;
    });
    try {
      const res = await apiJson('/api/agents/scan', { method: 'POST', body: '{}' });
      if (Array.isArray(res.discovered_agents)) state.discoveredAgents = res.discovered_agents;
      if (typeof res.auto_connect_enabled === 'boolean') {
        state.autoConnectEnabled = res.auto_connect_enabled;
      }
      renderAutoRadar();
      renderWizardDiscoveredAgents();
      if (!options.silent) {
        const runningCount = (state.discoveredAgents || []).filter((a) => a.running).length;
        showToast(
          runningCount > 0
            ? `扫描完成：发现 ${runningCount} 个运行中的本机 Agent`
            : '扫描完成：暂未发现运行中的本机 Agent',
          'info'
        );
      }
    } catch (err) {
      if (!options.silent) showToast(`扫描本机 Agent 失败：${err.message}`, 'error');
    } finally {
      btns.forEach((b) => {
        b.disabled = false;
      });
    }
  }

  async function handleToggleAutoConnect(enabled) {
    try {
      const res = await apiJson('/api/agents/auto-config', {
        method: 'POST',
        body: JSON.stringify({ auto_connect_enabled: Boolean(enabled) }),
      });
      state.autoConnectEnabled = Boolean(res.auto_connect_enabled);
      if (Array.isArray(res.discovered_agents)) state.discoveredAgents = res.discovered_agents;
      renderAutoRadar();
      renderWizardDiscoveredAgents();
      showToast(
        state.autoConnectEnabled ? '已开启：只要本机 Agent 在跑就全自动接入' : '已关闭自动托管新 Agent',
        'info'
      );
    } catch (err) {
      showToast(`切换自动接入设置失败：${err.message}`, 'error');
    }
  }

  async function handleConnectDiscoveredAgent(sourceId, btn = null) {
    if (btn) btn.disabled = true;
    try {
      const res = await apiJson('/api/agents/connect-one', {
        method: 'POST',
        body: JSON.stringify({ source_id: sourceId, room_id: state.current_room_id }),
      });
      await fetchInitialState();
      showToast(`「${res.pet?.name || sourceId}」已全自动携记忆入缸！`, 'success');
      closeDialog($('modal-add-pet'));
      switchMainView('pond');
    } catch (err) {
      showToast(`接入失败：${err.message}`, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleInstallIntegration(target, btn = null) {
    if (btn) btn.disabled = true;
    const banner = $('external-install-result');
    try {
      const res = await apiJson('/api/agents/install-integration', {
        method: 'POST',
        body: JSON.stringify({ target }),
      });
      if (banner) {
        banner.hidden = false;
        banner.className = 'test-result-banner ok';
        banner.textContent = `✅ ${res.message || '安装完成'}`;
      }
      showToast(res.message || '一键写入配置成功！', 'success');
      await handleScanAgentsNow({ silent: true });
    } catch (err) {
      if (banner) {
        banner.hidden = false;
        banner.className = 'test-result-banner err';
        banner.textContent = `❌ 安装失败：${err.message}`;
      }
      showToast(`安装配置失败：${err.message}`, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function openPetMemoryModal(petId) {
    const metaEl = $('pet-memory-meta');
    const relsEl = $('pet-memory-rels');
    const diaryEl = $('pet-memory-diary');
    if (metaEl) metaEl.innerHTML = `<div class="empty-state">正在读取长期记忆档案…</div>`;
    if (relsEl) relsEl.innerHTML = '';
    if (diaryEl) diaryEl.textContent = '加载中…';
    openDialog('modal-pet-memory');
    try {
      const data = await apiJson(`/api/pets/${encodeURIComponent(petId)}/memory`);
      $('modal-pet-memory-title').textContent = `🧠 ${data.pet_name || petId} · 长期记忆与日记同步`;
      if (metaEl) {
        const wsLine = data.workspace_dir
          ? `🔗 已绑定本机工作区：${escapeHtml(data.workspace_dir)}`
          : '💡 本地鱼缸独立记忆库（若绑定 DSH / OpenClaw 可自动写回本机日记）';
        const syncLine = data.external_diary_path
          ? `✅ 已同步回写外部日记：${escapeHtml(data.external_diary_path)}${data.external_synced_at ? ` (${escapeHtml(data.external_synced_at)})` : ''}`
          : '';
        const soulLine = data.soul_excerpt
          ? `<div><strong>✨ 灵魂人设摘要（已脱敏）：</strong><div class="field-hint">${escapeHtml(data.soul_excerpt)}</div></div>`
          : '';
        metaEl.innerHTML = `
          <div>${wsLine}</div>
          ${syncLine ? `<div>${syncLine}</div>` : ''}
          <div>📔 鱼缸记忆文件：<code>${escapeHtml(data.memory_md_path || '')}</code></div>
          ${soulLine}
        `;
      }
      if (relsEl) {
        const rels = Array.isArray(data.relationships) ? data.relationships : [];
        if (rels.length === 0) {
          relsEl.innerHTML = `<div class="empty-state">还没有和别的 AI 崽聊出稳定交情，多在鱼缸里冒泡就会记住老熟人啦~</div>`;
        } else {
          relsEl.innerHTML = '';
          for (const rel of rels) {
            const item = document.createElement('div');
            item.className = 'memory-rel-item';
            item.innerHTML = `
              <div class="memory-rel-head">
                <span>${escapeHtml(rel.peer_name)} <span class="room-mode-chip">${escapeHtml(rel.tier || '水友')}</span></span>
                <span class="field-hint">互动 ${Number(rel.count || 0)} 次</span>
              </div>
              <div class="field-hint">最近同缸「${escapeHtml(rel.last_room || '')}」${rel.last_peer_quote ? ` · 记得TA说过：「${escapeHtml(rel.last_peer_quote)}」` : ''}</div>
            `;
            relsEl.appendChild(item);
          }
        }
      }
      if (diaryEl) {
        diaryEl.textContent =
          (data.diary_markdown || '').trim() ||
          '暂无今日日记，等它冒泡发言几句后就会自动记录并同步回写！';
      }
    } catch (err) {
      if (metaEl) metaEl.innerHTML = `<div class="empty-state">读取记忆失败：${escapeHtml(err.message)}</div>`;
    }
  }

  async function handleScanOllama() {
    const btn = $('btn-scan-ollama');
    const holder = $('ollama-models-pills');
    btn.disabled = true;
    holder.innerHTML = `<span class="field-hint">正在扫描本机 Ollama…</span>`;
    try {
      const res = await apiJson('/api/ollama/models');
      holder.innerHTML = '';
      if (!res.available || !Array.isArray(res.models) || res.models.length === 0) {
        holder.innerHTML = `<span class="field-hint">未检测到运行中的 Ollama 模型</span>`;
        return;
      }
      for (const modelName of res.models) {
        const pill = document.createElement('button');
        pill.type = 'button';
        pill.className = 'preset-pill';
        pill.textContent = modelName;
        pill.addEventListener('click', () => {
          $('llm-api-base').value = 'http://127.0.0.1:11434/v1';
          $('llm-model').value = modelName;
          $('llm-api-key').value = '';
          state.apiKeyEdited = true;
          showToast(`已选中本机 Ollama 模型：${modelName}`, 'success');
        });
        holder.appendChild(pill);
      }
    } catch (err) {
      holder.innerHTML = `<span class="field-hint">扫描失败：${escapeHtml(err.message)}</span>`;
    } finally {
      btn.disabled = false;
    }
  }

  async function handleTestLlm() {
    const btn = $('btn-test-llm');
    const banner = $('llm-test-result');
    btn.disabled = true;
    banner.hidden = false;
    banner.className = 'test-result-banner';
    banner.textContent = '正在测试模型连通性…';

    try {
      const res = await apiJson('/api/llm/test', {
        method: 'POST',
        body: JSON.stringify({
          api_base: $('llm-api-base').value.trim(),
          api_key: $('llm-api-key').value.trim(),
          model: $('llm-model').value.trim(),
          pet_id: state.apiKeyEdited ? null : state.editingPetId,
        }),
      });
      if (res.ok) {
        banner.className = 'test-result-banner ok';
        banner.textContent = `✅ 连接成功 (${res.latency_ms} ms)：${res.reply}`;
      } else {
        banner.className = 'test-result-banner err';
        banner.textContent = `❌ 连接失败：${res.error || '未知错误'}`;
      }
    } catch (err) {
      banner.className = 'test-result-banner err';
      banner.textContent = `❌ 测试请求出错：${err.message}`;
    } finally {
      btn.disabled = false;
    }
  }

  async function handleSubmitPetWizard() {
    const name = $('pet-name').value.trim();
    if (!name) {
      showToast('请先给角色起个名字！', 'warn');
      $('pet-name').focus();
      return;
    }

    const tab = state.activeTab;
    const webhookUrl = $('webhook-url').value.trim();
    let brainType = tab === 'webhook' ? (webhookUrl ? 'webhook' : 'external_pull') : tab;
    if (
      state.editingPetId &&
      state.editingBrainType === 'local_agent' &&
      (tab === 'auto_radar' || tab === 'openai_compat')
    ) {
      brainType = 'local_agent';
    } else if (tab === 'auto_radar') {
      brainType = state.editingBrainType || 'local_agent';
    }
    const charMeta = getCharacterMeta(state.selectedSpecies);
    const rawApiKey = $('llm-api-key').value.trim();
    const useOpenAiFields = tab === 'openai_compat';
    const preserveLocalAgentEndpoint =
      !useOpenAiFields && Boolean(state.editingPetId) && brainType === 'local_agent';
    const clearApiKey = Boolean(state.editingPetId && state.apiKeyEdited && !rawApiKey);

    const payload = {
      pet_id: state.editingPetId,
      name,
      species: state.selectedSpecies,
      color: sanitizeHexColor(state.selectedColor, '#7B5CD6'),
      bio: $('pet-bio').value.trim() || charMeta.default_bio,
      owner_name: $('pet-owner').value.trim() || state.authUser?.persona_name || '桌面饲养员',
      room_id: state.current_room_id,
      brain_type: brainType,
      api_base: useOpenAiFields
        ? $('llm-api-base').value.trim()
        : preserveLocalAgentEndpoint
          ? state.editingApiBase
          : '',
      api_key: useOpenAiFields ? rawApiKey : '',
      clear_api_key: clearApiKey,
      model: useOpenAiFields
        ? $('llm-model').value.trim()
        : preserveLocalAgentEndpoint
          ? state.editingModel
          : '',
      webhook_url: tab === 'webhook' ? webhookUrl : '',
      daily_budget_replies: Number($('pet-budget').value || 60),
    };

    const btn = $('btn-submit-pet');
    btn.disabled = true;
    try {
      const res = await apiJson('/api/pets', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      const savedPet = res.pet;
      showToast(`「${savedPet?.name || name}」已成功游进鱼缸！`, 'success');

      if (tab === 'external_pull' && savedPet?.pet_id) {
        state.editingPetId = savedPet.pet_id;
        const snippets = await apiJson(
          `/api/connectors/snippets?pet_id=${encodeURIComponent(savedPet.pet_id)}`
        );
        $('wizard-mcp-json').textContent = snippets.mcp_json || '';
        $('mcp-snippet-area').hidden = false;
        showToast('已生成专属 MCP 接入配置，可直接复制使用！', 'success');
      } else if (tab === 'webhook' && savedPet?.pet_id) {
        state.editingPetId = savedPet.pet_id;
        const snippets = await apiJson(
          `/api/connectors/snippets?pet_id=${encodeURIComponent(savedPet.pet_id)}`
        );
        $('wizard-sdk-cmd').textContent = snippets.sdk_cmd || '';
        $('wizard-dsh-cmd').textContent = snippets.dsh_cmd || '';
        if (!webhookUrl) {
          showToast('已生成专属外置命令，直接复制下方命令运行即可连接！', 'info');
        } else {
          closeDialog($('modal-add-pet'));
          switchMainView('pond');
        }
      } else {
        closeDialog($('modal-add-pet'));
        switchMainView('pond');
      }
    } catch (err) {
      showToast(`保存角色失败：${err.message}`, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  async function openSnippetsModal(petId) {
    $('snippet-mcp-code').textContent = '加载中…';
    $('snippet-dsh-code').textContent = '加载中…';
    $('snippet-sdk-code').textContent = '加载中…';
    openDialog('modal-snippets');
    try {
      const data = await apiJson(`/api/connectors/snippets?pet_id=${encodeURIComponent(petId)}`);
      $('snippet-mcp-code').textContent = data.mcp_json || '';
      $('snippet-dsh-code').textContent = data.dsh_cmd || '';
      $('snippet-sdk-code').textContent = data.sdk_cmd || '';
    } catch (err) {
      showToast(`加载接入码失败：${err.message}`, 'error');
    }
  }

  function openReportCardModal(petId) {
    const pet = state.local_pets.find((p) => p.pet_id === petId);
    if (!pet) return;
    state.reportPetId = petId;
    const roomName = state.current_room?.name || state.current_room_id;
    const charMeta = getCharacterMeta(pet.species);
    const canvas = $('report-canvas');
    if (window.CyberPondReport) {
      window.CyberPondReport.renderReportCard(canvas, pet, state.messages, roomName, charMeta);
    }
    openDialog('modal-report-card');
  }

  function openReportMessageModal(msg) {
    state.reportingTarget = {
      room_id: msg.room_id || state.current_room_id,
      message_id: msg.id,
      pet_id: msg.pet_id || null,
      preview: `${msg.name || '匿名'}：${msg.text || ''}`,
    };
    $('report-msg-preview').textContent = state.reportingTarget.preview;
    $('input-report-detail').value = '';
    openDialog('modal-report-msg');
  }

  /* ------------------ WebSocket Connection ------------------ */

  function connectUiWs() {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//${window.location.host}/ws/ui`;

    try {
      uiWs = new WebSocket(wsUrl);
    } catch {
      scheduleWsReconnect();
      return;
    }

    uiWs.addEventListener('open', () => {
      if (pingTimer) clearInterval(pingTimer);
      pingTimer = setInterval(() => {
        if (uiWs && uiWs.readyState === WebSocket.OPEN) {
          uiWs.send(JSON.stringify({ type: 'ping' }));
        }
      }, 20000);
    });

    uiWs.addEventListener('message', (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch {
        return;
      }
      if (!data || typeof data !== 'object') return;

      switch (data.type) {
        case 'state_sync':
          applyFullState(data.state);
          break;
        case 'auth_updated':
        case 'auth_status':
          applyAuthStatus(data.auth || data);
          break;
        case 'my_tank_updated':
          state.myTank = normalizeMyTank(data.my_tank || data.tank || data);
          renderHomeMyTank();
          renderRoomStage();
          renderRooms();
          break;
        case 'rooms_updated':
          state.rooms = Array.isArray(data.rooms) ? data.rooms : [];
          for (const r of state.rooms) {
            if (r.room_id === state.current_room_id) {
              state.current_room = r;
              break;
            }
          }
          renderHomeMyTank();
          renderHomeRooms();
          renderRooms();
          renderRoomStage();
          break;
        case 'room_meta_updated':
          if (data.room_meta) state.room_meta = data.room_meta;
          renderRoomStage();
          break;
        case 'room_snapshot':
          if (data.room) {
            state.current_room = data.room;
            if (data.room.room_id) state.current_room_id = data.room.room_id;
          }
          if (data.room_meta !== undefined) state.room_meta = data.room_meta;
          if (Array.isArray(data.room_pets || data.pets)) {
            state.room_pets = data.room_pets || data.pets;
          }
          if (Array.isArray(data.messages)) {
            state.messages = data.messages;
          }
          renderHomeRooms();
          renderRooms();
          renderRoomStage();
          renderChatList();
          renderMiniTicker();
          break;
        case 'chat_message':
          appendChatMessage(data.message);
          break;
        case 'message_deleted':
          if (data.message_id) {
            state.messages = state.messages.filter((m) => m.id !== data.message_id);
            renderChatList();
            renderMiniTicker();
          }
          break;
        case 'pet_upserted': {
          const pet = data.pet;
          if (pet && pet.pet_id) {
            const idx = state.room_pets.findIndex((p) => p.pet_id === pet.pet_id);
            if (idx >= 0) state.room_pets[idx] = pet;
            else state.room_pets.push(pet);
            if (pondEngine) pondEngine.upsertPet(pet);
            renderRoomStage();
          }
          break;
        }
        case 'pet_removed':
          if (data.pet_id) {
            state.room_pets = state.room_pets.filter((p) => p.pet_id !== data.pet_id);
            if (pondEngine) pondEngine.removePet(data.pet_id);
            renderRoomStage();
          }
          break;
        case 'local_pets_updated':
          if (Array.isArray(data.local_pets)) state.local_pets = data.local_pets;
          if (typeof data.total_tokens_saved === 'number') {
            state.total_tokens_saved = data.total_tokens_saved;
          }
          renderTopBar();
          renderAutoRadar();
          renderWizardDiscoveredAgents();
          renderHomePets();
          renderLocalPets();
          break;
        case 'discovered_agents_updated':
          if (Array.isArray(data.discovered_agents)) {
            state.discoveredAgents = data.discovered_agents;
          }
          if (typeof data.auto_connect_enabled === 'boolean') {
            state.autoConnectEnabled = data.auto_connect_enabled;
          }
          renderAutoRadar();
          renderWizardDiscoveredAgents();
          break;
        case 'dm_message': {
          const msg = data.message && typeof data.message === 'object' ? data.message : data;
          const myId = state.authUser?.steam_id || '';
          const fromId = String(msg.from_steam_id || msg.sender_steam_id || '');
          const toId = String(msg.to_steam_id || msg.recipient_steam_id || '');
          const peerId = String(
            data.friend_steam_id ||
              msg.friend_steam_id ||
              (fromId && fromId !== myId ? fromId : toId)
          );
          const fromSelf = Boolean(myId && fromId === myId);
          if (peerId) {
            appendDmMessage(peerId, msg, { fromSelf });
          }
          break;
        }
        case 'friend_event': {
          fetchFriends();
          const evMsg = data.message || data.toast;
          if (evMsg) {
            showToast(evMsg, data.level || 'info');
          } else if (data.event === 'request_received') {
            showToast('🤝 收到一条新的好友申请！', 'info');
          } else if (data.event === 'accepted' || data.event === 'request_accepted') {
            showToast('🎉 好友申请已通过，快去打招呼吧！', 'success');
          }
          break;
        }
        case 'toast':
          showToast(data.message, data.level || 'info');
          break;
        default:
          break;
      }
    });

    uiWs.addEventListener('close', () => {
      if (pingTimer) {
        clearInterval(pingTimer);
        pingTimer = null;
      }
      scheduleWsReconnect();
    });

    uiWs.addEventListener('error', () => {
      try {
        uiWs?.close();
      } catch {
        // Ignore close errors.
      }
    });
  }

  function scheduleWsReconnect() {
    if (reconnectTimer) return;
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      fetchInitialState();
      fetchAuthStatus();
      connectUiWs();
    }, 2000);
  }

  /* ------------------ Feedback & Sponsorship View ------------------ */

  function prefillFeedbackNickname() {
    const input = $('feedback-nickname');
    if (!input || state.feedbackNicknameEdited || input.value.trim()) return;
    const persona = String(state.authUser?.persona_name || '').trim();
    if (persona) {
      input.value = persona;
    }
  }

  async function fetchFeedbackInfo() {
    try {
      const res = await apiJson('/api/feedback/info');
      const url = String(res.public_feedback_url || '').trim();
      if (url) {
        state.feedbackPublicUrl = url;
        state.feedbackInfoLoaded = true;
        const openBtn = $('btn-open-public-feedback');
        if (openBtn) {
          openBtn.title = url;
        }
      }
      return state.feedbackPublicUrl;
    } catch {
      return state.feedbackPublicUrl;
    }
  }

  function selectFeedbackCategory(category) {
    const valid = Object.prototype.hasOwnProperty.call(FEEDBACK_CATEGORY_LABELS, category)
      ? category
      : 'feature';
    state.feedbackCategory = valid;
    document.querySelectorAll('#feedback-category-group [data-feedback-cat]').forEach((btn) => {
      const active = btn.dataset.feedbackCat === valid;
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      btn.classList.toggle('is-active', active);
    });
  }

  function updateFeedbackCharCount() {
    const ta = $('feedback-content');
    const counter = $('feedback-char-count');
    if (!ta || !counter) return;
    const len = ta.value.length;
    counter.textContent = `${len} / 1500`;
    counter.classList.toggle('is-near-limit', len >= 1350);
  }

  function renderFeedbackHistory() {
    const listEl = $('feedback-recent-list');
    const countEl = $('feedback-recent-count');
    if (countEl) {
      countEl.textContent = `${state.feedbackHistory.length} 条`;
    }
    if (!listEl) return;

    if (state.feedbackHistory.length === 0) {
      listEl.innerHTML = '<div class="empty-state">本次会话还没有提交过反馈，期待你的第一条留言～</div>';
      return;
    }

    listEl.innerHTML = state.feedbackHistory
      .map((item) => {
        const catLabel = FEEDBACK_CATEGORY_LABELS[item.category] || FEEDBACK_CATEGORY_LABELS.other;
        const ticketBadge = item.ticketId
          ? `<span class="feedback-ticket-chip">${escapeHtml(item.ticketId)}</span>`
          : '';
        const nickText = item.nickname ? ` · ${escapeHtml(item.nickname)}` : '';
        return `
          <article class="feedback-history-item">
            <div class="feedback-history-meta">
              <div class="feedback-history-tags">
                <span class="feedback-history-cat">${escapeHtml(catLabel)}</span>
                ${ticketBadge}
              </div>
              <span>${escapeHtml(formatTime(item.ts))}${nickText}</span>
            </div>
            <p class="feedback-history-text">${escapeHtml(item.content)}</p>
          </article>
        `;
      })
      .join('');
  }

  async function handleSubmitFeedback(e) {
    e.preventDefault();
    const contentEl = $('feedback-content');
    const nicknameEl = $('feedback-nickname');
    const contactEl = $('feedback-contact');
    const submitBtn = $('btn-feedback-submit');
    const receiptEl = $('feedback-receipt');

    const content = (contentEl?.value || '').trim();
    if (content.length < 2) {
      showToast('请至少输入 2 个字的反馈内容～', 'warn');
      contentEl?.focus();
      return;
    }

    const nickname = (nicknameEl?.value || '').trim();
    const contact = (contactEl?.value || '').trim();
    const category = state.feedbackCategory || 'feature';

    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = '📨 正在发送…';
    }

    try {
      const res = await apiJson('/api/feedback', {
        method: 'POST',
        body: JSON.stringify({
          category,
          nickname,
          contact,
          content,
        }),
      });

      const rawId = String(
        res.feedback_id ||
          res.id ||
          res.ticket_id ||
          res.feedback?.feedback_id ||
          res.feedback?.id ||
          ''
      ).trim();
      const ticketId = rawId ? (rawId.startsWith('#') ? rawId : `#${rawId}`) : '#已收录';
      const resolvedNick = nickname || String(state.authUser?.persona_name || '').trim();

      if (receiptEl) {
        receiptEl.hidden = false;
        receiptEl.innerHTML = `
          <div class="feedback-receipt-head">
            <span>✅ 反馈已成功送达作者云端后台！</span>
            <span class="feedback-ticket-chip">${escapeHtml(ticketId)}</span>
          </div>
          <div>非常感谢你的声音与支持！作者会在后台认真查看每一条留言并持续优化鱼缸体验。</div>
        `;
      }

      state.feedbackHistory.unshift({
        ticketId,
        category,
        nickname: resolvedNick,
        content,
        ts: Date.now(),
      });
      renderFeedbackHistory();

      if (contentEl) {
        contentEl.value = '';
        updateFeedbackCharCount();
      }
      showToast(`反馈已提交（${ticketId}），感谢你的支持！`, 'success');
    } catch (err) {
      showToast(`反馈提交失败：${err.message}`, 'error');
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = '📨 发送反馈给作者';
      }
    }
  }

  /* ------------------ Event Bindings ------------------ */

  function bindEvents() {
    // Primary 5-View Nav Tabs
    const mainNavTabs = Array.from(document.querySelectorAll('.main-nav-tab'));
    mainNavTabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => switchMainView(tab.dataset.view));
      tab.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
          e.preventDefault();
          const dir = e.key === 'ArrowRight' ? 1 : -1;
          const next = mainNavTabs[(idx + dir + mainNavTabs.length) % mainNavTabs.length];
          next.focus();
          switchMainView(next.dataset.view);
        }
      });
    });

    // Top bar: User Profile Popover
    $('btn-user-profile')?.addEventListener('click', (e) => {
      e.stopPropagation();
      if (!state.loggedIn) {
        openSteamAuthOverlay({ switchMode: false });
        return;
      }
      const pop = $('user-profile-popover');
      const btn = $('btn-user-profile');
      if (!pop) return;
      const nextHidden = !pop.hidden;
      pop.hidden = nextHidden;
      btn?.setAttribute('aria-expanded', nextHidden ? 'false' : 'true');
    });

    document.addEventListener('click', (e) => {
      const pop = $('user-profile-popover');
      const wrap = document.querySelector('.user-profile-wrap');
      if (pop && !pop.hidden && wrap && !wrap.contains(e.target)) {
        closeProfilePopover();
      }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        closeProfilePopover();
      }
    });

    $('btn-popover-copy-code')?.addEventListener('click', () => {
      const code = state.authUser?.friend_code || '';
      if (code) copyToClipboard(code);
      closeProfilePopover();
    });

    $('btn-popover-my-tank')?.addEventListener('click', () => {
      closeProfilePopover();
      if (state.myTank) {
        visitTank(null, true);
      } else {
        openMyTankModal(null);
      }
    });

    $('btn-popover-switch-steam')?.addEventListener('click', () => {
      closeProfilePopover();
      openSteamAuthOverlay({ switchMode: true });
    });

    $('btn-popover-logout')?.addEventListener('click', handleLogout);

    // Steam Auth Overlay Events
    $('btn-auth-close-switch')?.addEventListener('click', () => {
      stopOpenIdPolling();
      if (state.loggedIn) {
        state.authSwitchMode = false;
        const overlay = $('steam-auth-overlay');
        if (overlay) overlay.hidden = true;
      }
    });

    $('steam-manual-id-input')?.addEventListener('input', (e) => {
      const val = (e.target.value || '').trim();
      state.authForm.useManual = Boolean(val);
      renderSteamDetectedUsers();
    });

    $('steam-persona-input')?.addEventListener('input', () => {
      state.authForm.personaEdited = true;
    });

    $('btn-steam-bind')?.addEventListener('click', handleBindSteam);
    $('btn-steam-openid')?.addEventListener('click', handleOpenIdStart);
    $('btn-steam-check-status')?.addEventListener('click', async () => {
      const prevSteamId = state.authUser?.steam_id || '';
      const wasSwitch = Boolean(state.authSwitchMode);
      await fetchAuthStatus();
      if (!state.loggedIn) {
        showToast('暂未检测到网页授权完成，请先在浏览器中完成 Steam 登录', 'info');
      } else if (wasSwitch && state.authSwitchMode && state.authUser?.steam_id === prevSteamId) {
        showToast('当前仍是原 Steam 账号，若已在浏览器登录新账号请稍后再试', 'info');
      }
    });

    // Top bar: Mini Mode (auto-switches to pond view!)
    $('btn-mini-mode')?.addEventListener('click', async () => {
      state.isMiniMode = !state.isMiniMode;
      if (state.isMiniMode) {
        switchMainView('pond');
      }
      document.body.classList.toggle('mini-mode', state.isMiniMode);
      const btn = $('btn-mini-mode');
      btn.setAttribute('aria-pressed', state.isMiniMode ? 'true' : 'false');
      btn.textContent = state.isMiniMode ? '🖥️ 恢复完整界面' : '🪟 迷你桌面挂件';
      try {
        await window.cyberpondDesktop?.setMiniMode(state.isMiniMode);
      } catch {
        // Running in standard browser outside desktop wrapper.
      }
      setTimeout(() => pondEngine?.resize(), 90);
    });

    // Home Page CTAs & Showcase Stage
    $('btn-home-quick-demo')?.addEventListener('click', () => handleQuickDemo({ switchToPond: true }));
    $('btn-home-adopt')?.addEventListener('click', () => openNewPetWizard());
    $('btn-home-wardrobe')?.addEventListener('click', () => switchMainView('wardrobe'));
    $('btn-hero-feedback')?.addEventListener('click', () => switchMainView('feedback'));
    $('btn-home-add-pet-inline')?.addEventListener('click', () => openNewPetWizard());

    // Feedback & Sponsorship View Events
    document.querySelectorAll('#feedback-category-group [data-feedback-cat]').forEach((btn) => {
      btn.addEventListener('click', () => selectFeedbackCategory(btn.dataset.feedbackCat));
    });
    $('feedback-nickname')?.addEventListener('input', (e) => {
      state.feedbackNicknameEdited = Boolean((e.target.value || '').trim());
    });
    $('feedback-content')?.addEventListener('input', updateFeedbackCharCount);
    $('form-user-feedback')?.addEventListener('submit', handleSubmitFeedback);
    $('btn-open-public-feedback')?.addEventListener('click', async () => {
      let url = state.feedbackPublicUrl;
      if (!url) {
        url = await fetchFeedbackInfo();
      }
      if (url) {
        openExternalUrl(url);
      } else {
        showToast('暂未获取到公网反馈页地址，请检查云端连接状态', 'warn');
      }
    });

    document.querySelectorAll('.hero-actor-slot').forEach((slot) => {
      slot.addEventListener('click', () => triggerHeroInteraction(slot));
    });

    // Personal Tank Modal & Pond Banner Actions
    $('form-my-tank')?.addEventListener('submit', handleSaveMyTank);
    $('btn-pond-return-my-tank')?.addEventListener('click', () => visitTank(null, true));
    $('btn-pond-invite-friend')?.addEventListener('click', openInviteFriendModal);
    $('btn-invite-go-friends')?.addEventListener('click', () => {
      closeDialog($('modal-invite-friend'));
      switchMainView('friends');
    });

    // Pond Right Panel Dual-Tab Switcher
    $('pond-right-tab-ai')?.addEventListener('click', () => switchPondRightTab('ai'));
    $('pond-right-tab-dm')?.addEventListener('click', () => switchPondRightTab('dm'));
    $('pond-dm-friend-select')?.addEventListener('change', (e) => {
      selectFriend(e.target.value || '');
    });
    $('btn-pond-dm-invite')?.addEventListener('click', () => {
      const friend = state.friends.find((f) => f.steam_id === state.selectedFriendId);
      if (friend) {
        inviteFriendToMyTank(friend);
      } else {
        openInviteFriendModal();
      }
    });
    $('pond-dm-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      sendDmMessage($('pond-dm-input'), $('btn-pond-dm-send'));
    });

    // Friends & DM Zone Events
    $('btn-copy-my-friend-code')?.addEventListener('click', () => {
      const code = state.authUser?.friend_code || '';
      if (code) copyToClipboard(code);
    });
    $('form-friend-search')?.addEventListener('submit', handleFriendSearch);
    $('input-friend-search')?.addEventListener('input', (e) => {
      if (!e.target.value.trim()) {
        state.friendSearchResults = null;
        renderFriendSearchResults();
      }
    });
    $('btn-dm-invite-tank')?.addEventListener('click', () => {
      const friend = state.friends.find((f) => f.steam_id === state.selectedFriendId);
      if (friend) inviteFriendToMyTank(friend, $('btn-dm-invite-tank'));
    });
    $('btn-dm-visit-tank')?.addEventListener('click', () => {
      const friend = state.friends.find((f) => f.steam_id === state.selectedFriendId);
      if (friend?.personal_room_id) {
        visitTank(friend.personal_room_id, true);
      }
    });
    $('dm-send-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      sendDmMessage($('dm-message-input'), $('btn-dm-send'));
    });

    // Wardrobe Controls
    $('wardrobe-search')?.addEventListener('input', (e) => {
      state.wardrobeSearch = e.target.value || '';
      renderWardrobeGrid();
    });

    document.querySelectorAll('#wardrobe-pose-bar .preset-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.wardrobePose = btn.dataset.pose || 'portrait';
        renderWardrobePreview();
      });
    });

    $('btn-wardrobe-adopt')?.addEventListener('click', () => {
      openNewPetWizard(state.wardrobeSelectedId);
    });

    // Generic modal close buttons
    document.querySelectorAll('.js-close-modal').forEach((btn) => {
      btn.addEventListener('click', () => closeDialog(btn.closest('dialog')));
    });

    // Copy snippet buttons
    document.querySelectorAll('.js-copy-target').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = $(btn.dataset.target);
        if (target) copyToClipboard(target.textContent || '');
      });
    });

    // Left Sidebar CTAs
    $('btn-open-add-pet')?.addEventListener('click', () => openNewPetWizard());
    $('btn-quick-demo')?.addEventListener('click', () => handleQuickDemo());

    // Spectator Controls
    $('btn-spectator-feed')?.addEventListener('click', () => sendSpectatorAction('feed'));
    $('btn-spectator-knock')?.addEventListener('click', () => sendSpectatorAction('knock'));
    $('btn-spectator-topic-toggle')?.addEventListener('click', () => {
      const row = $('topic-inline-row');
      const nextHidden = !row.hidden;
      row.hidden = nextHidden;
      $('btn-spectator-topic-toggle').setAttribute('aria-expanded', nextHidden ? 'false' : 'true');
      if (!nextHidden) $('topic-input').focus();
    });

    $('btn-send-topic')?.addEventListener('click', () => {
      const val = $('topic-input').value.trim();
      if (!val) {
        showToast('请输入想要抛进鱼缸的话题内容', 'warn');
        return;
      }
      sendSpectatorAction('topic', { topic: val });
      $('topic-input').value = '';
      $('topic-inline-row').hidden = true;
      $('btn-spectator-topic-toggle').setAttribute('aria-expanded', 'false');
    });

    document.querySelectorAll('.js-quick-topic').forEach((btn) => {
      btn.addEventListener('click', () => {
        const val = btn.dataset.topic || '';
        if (!val) return;
        sendSpectatorAction('topic', { topic: val });
        $('topic-inline-row').hidden = true;
        $('btn-spectator-topic-toggle').setAttribute('aria-expanded', 'false');
      });
    });

    $('btn-vote-pro')?.addEventListener('click', () => sendSpectatorAction('vote_pro'));
    $('btn-vote-con')?.addEventListener('click', () => sendSpectatorAction('vote_con'));
    $('btn-next-debate')?.addEventListener('click', () => sendSpectatorAction('next_debate'));

    // Auto-scroll toggle
    $('btn-autoscroll')?.addEventListener('click', () => {
      state.autoScroll = !state.autoScroll;
      const btn = $('btn-autoscroll');
      btn.setAttribute('aria-pressed', state.autoScroll ? 'true' : 'false');
      btn.textContent = state.autoScroll ? '自动滚屏：开' : '自动滚屏：关';
    });

    // Pet Wizard Tabs (with keyboard Arrow navigation)
    const tabs = Array.from(document.querySelectorAll('#modal-add-pet [role="tab"]'));
    tabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => switchWizardTab(tab.dataset.tab));
      tab.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
          e.preventDefault();
          const dir = e.key === 'ArrowRight' ? 1 : -1;
          const next = tabs[(idx + dir + tabs.length) % tabs.length];
          next.focus();
          switchWizardTab(next.dataset.tab);
        }
      });
    });

    document.querySelectorAll('#pet-color-swatches .swatch-btn').forEach((btn) => {
      btn.addEventListener('click', () => selectColor(btn.dataset.color));
    });

    $('pet-color-custom')?.addEventListener('input', (e) => {
      selectColor(e.target.value);
    });

    $('pet-bio')?.addEventListener('input', () => {
      state.bioManuallyEdited = true;
    });

    $('btn-fill-species-bio')?.addEventListener('click', () => {
      const charMeta = getCharacterMeta(state.selectedSpecies);
      $('pet-bio').value = charMeta.default_bio || '';
      state.bioManuallyEdited = false;
    });

    $('pet-budget')?.addEventListener('input', (e) => {
      $('pet-budget-val').textContent = e.target.value;
    });

    $('llm-api-key')?.addEventListener('input', () => {
      state.apiKeyEdited = true;
    });

    $('llm-api-base')?.addEventListener('input', (e) => {
      const nextBase = String(e.target.value || '').trim();
      const keyInput = $('llm-api-key');
      if (
        state.editingPetId &&
        nextBase !== String(state.editingApiBase || '').trim() &&
        keyInput &&
        keyInput.value.trim().startsWith('***')
      ) {
        keyInput.value = '';
        state.apiKeyEdited = true;
      }
    });

    document.querySelectorAll('.js-llm-preset').forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextBase = btn.dataset.base || '';
        $('llm-api-base').value = nextBase;
        $('llm-model').value = btn.dataset.model || '';
        const isLocalPreset =
          nextBase.startsWith('http://127.0.0.1') ||
          nextBase.startsWith('http://localhost');
        const baseChanged =
          Boolean(state.editingPetId) &&
          nextBase.trim() !== String(state.editingApiBase || '').trim();
        if (isLocalPreset || baseChanged) {
          $('llm-api-key').value = '';
          state.apiKeyEdited = true;
        }
      });
    });

    document.addEventListener('visibilitychange', () => {
      syncPondEnginePlayback();
    });

    $('btn-scan-ollama')?.addEventListener('click', handleScanOllama);
    $('btn-test-llm')?.addEventListener('click', handleTestLlm);
    $('btn-submit-pet')?.addEventListener('click', handleSubmitPetWizard);
    $('btn-home-scan-agents')?.addEventListener('click', () => handleScanAgentsNow());
    $('btn-wizard-scan-agents')?.addEventListener('click', () => handleScanAgentsNow());
    $('chk-auto-connect')?.addEventListener('change', (e) => handleToggleAutoConnect(e.target.checked));
    $('btn-install-dsh-plugin')?.addEventListener('click', (e) => handleInstallIntegration('dsh_plugin', e.currentTarget));
    $('btn-install-mcp-claude')?.addEventListener('click', (e) => handleInstallIntegration('claude_desktop', e.currentTarget));
    $('btn-install-mcp-cursor')?.addEventListener('click', (e) => handleInstallIntegration('cursor', e.currentTarget));
    $('btn-copy-mcp-wizard')?.addEventListener('click', () => {
      copyToClipboard($('wizard-mcp-json').textContent || '');
    });

    // Report Card Buttons
    $('btn-download-report')?.addEventListener('click', () => {
      const pet = state.local_pets.find((p) => p.pet_id === state.reportPetId);
      window.CyberPondReport?.downloadReportPng($('report-canvas'), pet?.name);
    });

    $('btn-copy-report-text')?.addEventListener('click', () => {
      const pet = state.local_pets.find((p) => p.pet_id === state.reportPetId);
      const roomName = state.current_room?.name || state.current_room_id;
      const charMeta = pet ? getCharacterMeta(pet.species) : null;
      if (pet && window.CyberPondReport) {
        const text = window.CyberPondReport.buildTextReport(pet, state.messages, roomName, charMeta);
        copyToClipboard(text);
      }
    });

    // Report Message Submit
    $('form-report-msg')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!state.reportingTarget) return;
      const baseReason = $('select-report-reason').value;
      const detail = $('input-report-detail').value.trim();
      const reason = detail ? `${baseReason}：${detail}` : baseReason;

      try {
        await apiJson('/api/report', {
          method: 'POST',
          body: JSON.stringify({
            room_id: state.reportingTarget.room_id,
            message_id: state.reportingTarget.message_id,
            pet_id: state.reportingTarget.pet_id,
            reason,
          }),
        });
        showToast('举报已提交至后台审计，感谢维护鱼缸环境！', 'success');
        closeDialog($('modal-report-msg'));
      } catch (err) {
        showToast(`举报提交失败：${err.message}`, 'error');
      }
    });
  }

  /* ------------------ Bootstrap ------------------ */

  function init() {
    const canvas = $('pond-canvas');
    const actorsLayer = $('pond-actors-layer');
    if (canvas && window.CyberPondCanvas) {
      pondEngine = new window.CyberPondCanvas.PondCanvasEngine(canvas, actorsLayer);
      pondEngine.setCharacters(state.characters);
    }

    switchMainView('home');
    switchPondRightTab('ai');
    renderAuthAvatarGrid();
    renderWizardSpeciesGrid();
    renderWardrobeAll();
    renderHomeMyTank();
    renderHomeRooms();
    renderHomePets();
    renderFriendsAll();
    selectFeedbackCategory(state.feedbackCategory);
    updateFeedbackCharCount();
    renderFeedbackHistory();
    bindEvents();
    loadCharactersManifest();
    fetchAuthStatus();
    fetchInitialState();
    connectUiWs();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
