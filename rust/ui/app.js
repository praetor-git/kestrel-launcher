/* Kestrel Launcher — High-Refresh-Rate UI, 10 Themes, Brand Art, Trophies, Unified OptiScaler & DLSS Studio */
(() => {
  "use strict";

  const THEMES = [
    // Dark (with tasteful gradients; Stealth OLED stays true black)
    { id: "obsidian", group: "dark", name: "Obsidian", desc: "Midnight slate gradient & blue", bg: "#0c0e13", grad: "linear-gradient(145deg,#0b0e16,#131b2b)", surface: "#171d29", accent: "#58a6ff", text: "#f1f4f9" },
    { id: "ember", group: "dark", name: "Midnight Ember", desc: "Bronze espresso gradient & gold", bg: "#110c0a", grad: "linear-gradient(145deg,#17100c,#2b1911)", surface: "#221712", accent: "#f59e0b", text: "#fbf3ec" },
    { id: "graphite", group: "dark", name: "Graphite Studio", desc: "Brushed dark gradient & coral", bg: "#131315", grad: "linear-gradient(145deg,#18181b,#221c1d)", surface: "#202024", accent: "#f26449", text: "#f3f3f4" },
    { id: "emerald", group: "dark", name: "Emerald Console", desc: "Deep pine gradient & jade", bg: "#0a110e", grad: "linear-gradient(145deg,#0b1713,#122b22)", surface: "#14221c", accent: "#10b981", text: "#ecfdf5" },
    { id: "oled", group: "dark", name: "Stealth OLED", desc: "Pure true black & ice silver", bg: "#000000", grad: "#000000", surface: "#0d0e11", accent: "#7dd3fc", text: "#f5f7fa" },
    // Light (airy editorial gradients!)
    { id: "arctic", group: "light", name: "Arctic Glass", desc: "Glacier mist gradient & cobalt", bg: "#eef2f8", grad: "linear-gradient(145deg,#e2ecfa,#f7fafe)", surface: "#ffffff", accent: "#2563eb", text: "#0f172a" },
    { id: "paper", group: "light", name: "Paper & Ink", desc: "Sunlit linen gradient & clay", bg: "#f6f2ea", grad: "linear-gradient(145deg,#f8efe0,#ede2cf)", surface: "#fffdf8", accent: "#b44c30", text: "#221d17" },
    { id: "matcha", group: "light", name: "Matcha Cream", desc: "Sage ivory gradient & forest", bg: "#eef3ec", grad: "linear-gradient(145deg,#e4efe0,#f7faf5)", surface: "#fcfffb", accent: "#2e754a", text: "#16241a" },
    { id: "solarized", group: "light", name: "Solarized Sand", desc: "Warm parchment gradient & blue", bg: "#fdf6e3", grad: "linear-gradient(145deg,#fcf2d6,#f0e5c6)", surface: "#fffbf0", accent: "#268bd2", text: "#073642" },
    { id: "sakura", group: "light", name: "Sakura Porcelain", desc: "Blush porcelain dawn & rose", bg: "#f8f3f6", grad: "linear-gradient(145deg,#fbeaf2,#ede8f7)", surface: "#ffffff", accent: "#b34276", text: "#2a1822" },
  ];

  const TIER_COLORS = ["#c84452", "#d96b38", "#c9972c", "#3b8f68", "#3572b0", "#6c57a3", "#b84f86", "#5e6c82"];
  const tierGradient = (hex) => {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || "#5e6c82");
    if (!m) return hex;
    const r = parseInt(m[1], 16), g = parseInt(m[2], 16), b = parseInt(m[3], 16);
    const dk = (c) => Math.max(0, Math.round(c * 0.72));
    const lt = (c) => Math.min(255, Math.round(c + (255 - c) * 0.14));
    return `linear-gradient(145deg, rgb(${lt(r)},${lt(g)},${lt(b)}) 0%, rgb(${r},${g},${b}) 52%, rgb(${dk(r)},${dk(g)},${dk(b)}) 100%)`;
  };

  const DETAIL_TABS = [
    { id: "overview", label: "Overview", icon: "grid" },
    { id: "media", label: "Captures & Media", icon: "camera" },
    { id: "saves", label: "Saves & Backups", icon: "shield" },
    { id: "achievements", label: "Trophies", icon: "trophy" },
    { id: "optiscaler", label: "OptiScaler & DLSS", icon: "sparkles" },
    { id: "ue", label: "Unreal Engine (Ultra+)", icon: "cpu" },
    { id: "postfx", label: "Post-FX & Configs", icon: "eyeOff" },
  ];

  const FOLDER_COLORS = ["#58a6ff", "#10b981", "#f59e0b", "#ef4444", "#a855f7", "#ec4899", "#06b6d4", "#f97316", "#84cc16", "#94a3b8"];

  const state = {
    api: null,
    appVersion: "1.2.0",
    runtime: "python",
    repoSlug: "praetor-git/kestrel-launcher",
    repoUrl: "https://github.com/praetor-git/kestrel-launcher",
    settings: {},
    games: [],
    collections: [],
    collectionColors: {},
    running: [],
    backupStats: { total_bytes: 0, total_count: 0, by_game: {} },
    dlssVault: [],
    optiPackages: [],
    rankings: { tier_lists: [], top_lists: [] },
    rankMode: "tier", // tier | top
    activeTierListId: null,
    activeTopListId: null,
    tierSize: "md", // sm | md | lg
    tierSearch: "",
    tierShowLabels: false,
    mediaFilter: "all", // all | image | video
    achFilter: "all", // all | platinum | gold | silver | bronze | unlocked | locked
    achSort: "default", // default | date_desc | date_asc | rarity | unlocked | name
    hwRating: null,
    trophyLevel: null,
    studioSubtab: "sr", // sr | fg_rr | install | swapper | raw
    swapperKind: "sr", // sr | fg | rr
    swapperSearch: "",
    swapperManifest: null,
    lightboxItems: [],
    lightboxIdx: -1,
    rankDrag: null,
    navHistory: [{ view: "library", gameId: null, tab: null }],
    navIndex: 0,
    libraryDirty: false,
    libraryRenderedView: null,
    dirtyGameIds: new Set(),
    hardware: null,
    view: "library",
    search: "",
    filter: "all",
    selectedGameId: null,
    detailTab: "overview",
    detailCache: {},
    ueSubtab: "presets",
    ueDraft: {},
    ueReadOnly: false,
    ueTargetCustom: false,
    selectedConfigFile: "",
    maximized: false,
    cmdIndex: 0,
    heroGameId: null,
    mainToken: 0,
    detailToken: 0,
  };

  const isRustBuild = () => state.runtime === "rust";
  const runtimeName = () => (isRustBuild() ? "Rust" : "Python");
  const runtimePillHtml = (compact = false) => {
    const cls = isRustBuild() ? "pill-warning" : "pill-accent";
    const lbl = isRustBuild() ? (compact ? "Rust" : "Rust Beta Build") : (compact ? "Python" : "Python Build");
    return `<span class="pill ${cls} mono" style="${compact ? "font-size:10px;padding:1px 6px" : "font-size:11.5px"}">${lbl}</span>`;
  };

  function setMaximizedUI(isMax) {
    state.maximized = !!isMax;
    document.body.classList.toggle("is-maximized", state.maximized);
    const btn = $("#win-max");
    if (btn) btn.innerHTML = icon(state.maximized ? "unmax" : "max");
  }

  // Forward uncaught client errors to data/logs/app.log
  window.addEventListener("error", (e) => {
    if (state.api && state.api.log_client_error) {
      state.api.log_client_error("window", String(e.message || e), `${e.filename || ""}:${e.lineno || 0}`);
    }
  });
  window.addEventListener("unhandledrejection", (e) => {
    if (state.api && state.api.log_client_error) {
      state.api.log_client_error("promise", String(e.reason?.message || e.reason || ""), String(e.reason?.stack || ""));
    }
  });

  // ================= HELPERS =================
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const uid = () => Math.random().toString(36).slice(2, 10);

  function fmtPlaytime(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    if (sec === 0) return "0m";
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    if (h > 0) return m > 0 ? `${h}h ${m}m` : `${h}h`;
    return m > 0 ? `${m}m` : `${sec}s`;
  }

  function fmtBytes(bytes) {
    if (!bytes) return "0 B";
    const u = ["B", "KB", "MB", "GB"];
    let i = 0, v = bytes;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return `${v.toFixed(v >= 10 || i === 0 ? 0 : 1)} ${u[i]}`;
  }

  function fmtAgo(ts) {
    if (!ts) return "Never";
    const diff = Date.now() / 1000 - ts;
    if (diff < 60) return "Just now";
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    if (diff < 86400 * 30) return `${Math.floor(diff / 86400)}d ago`;
    return new Date(ts * 1000).toLocaleDateString();
  }

  function fmtDate(ts) {
    if (!ts) return "—";
    return new Date(ts * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  }

  function initials(title) {
    return (title || "G").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "G";
  }

  function trophyIcon(grade) {
    if (grade === "platinum") return icon("trophyPlat");
    if (grade === "gold") return icon("trophyGold");
    if (grade === "silver") return icon("trophySilver");
    return icon("trophyBronze");
  }

  function playTrophyChime(grade = "bronze") {
    if (state.settings.trophy_sound === false) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const now = ctx.currentTime;
      const notes = grade === "platinum" ? [523.25, 659.25, 783.99, 1046.5] : grade === "gold" ? [587.33, 880, 1174.66] : [659.25, 987.77];
      notes.forEach((freq, i) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(freq, now + i * 0.085);
        gain.gain.setValueAtTime(0.0001, now + i * 0.085);
        gain.gain.exponentialRampToValueAtTime(grade === "platinum" ? 0.11 : 0.08, now + i * 0.085 + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.085 + 0.55);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + i * 0.085);
        osc.stop(now + i * 0.085 + 0.6);
      });
      setTimeout(() => ctx.close(), 1400);
    } catch (_) {}
  }

  function showTrophyToast(trophy, gameTitle = "") {
    if (state.settings.trophy_popups === false || !trophy) return;
    const host = $("#ps-trophy-host");
    if (!host) return;
    const grade = trophy.grade || "bronze";
    const gradeLabel = grade.charAt(0).toUpperCase() + grade.slice(1);
    const el = document.createElement("div");
    el.className = `ps-trophy-toast ${grade}`;
    el.innerHTML = `
      <div class="pst-ico">${trophyIcon(grade)}</div>
      <div style="min-width:0">
        <div class="pst-kicker">${gradeLabel} Trophy Earned! · +${trophy.points || 15} pts</div>
        <div class="pst-title">${esc(trophy.name)}</div>
        ${gameTitle ? `<div class="pst-sub">${esc(gameTitle)}</div>` : ""}
      </div>
    `;
    host.appendChild(el);
    playTrophyChime(grade);
    setTimeout(() => {
      el.classList.add("out");
      setTimeout(() => el.remove(), 360);
    }, grade === "platinum" ? 5200 : 3800);
  }

  async function refreshTrophyBadge() {
    try {
      const prof = await state.api.get_trophy_profile();
      state.trophyLevel = prof.level;
      const el = $("#badge-trophy-lvl");
      if (el && prof.level) el.textContent = `Lv.${prof.level.level}`;
    } catch (_) {}
  }

  function toast(message, level = "info", duration = 3400) {
    const stack = $("#toast-stack");
    const el = document.createElement("div");
    el.className = `toast ${level}`;
    const ico = level === "success" ? "check" : level === "error" ? "alert" : "sparkles";
    el.innerHTML = `${icon(ico)}<span>${esc(message)}</span>`;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translate3d(20px,0,0)";
      el.style.transition = "all 0.22s ease";
      setTimeout(() => el.remove(), 230);
    }, duration);
  }

  function getThemeMeta(id) {
    return THEMES.find((t) => t.id === id) || THEMES[0];
  }

  function applyTheme(themeId) {
    document.documentElement.setAttribute("data-theme", themeId || "obsidian");
    state.settings.theme = themeId;
  }

  function applyMotion(mode) {
    document.documentElement.setAttribute("data-motion", mode || "full");
    state.settings.motion = mode;
  }

  function applyUiMode(mode, persist = false) {
    const clean = mode === "simple" ? "simple" : "detailed";
    state.settings.ui_mode = clean;
    document.body.classList.toggle("mode-simple", clean === "simple");
    document.body.classList.toggle("mode-detailed", clean !== "simple");
    $$("#mode-switch button").forEach((b) => b.classList.toggle("active", b.dataset.uimode === clean));
    if (clean === "simple") {
      state.filter = "all";
      const hiddenViews = new Set(["backups", "stats", "vault"]);
      if (hiddenViews.has(state.view)) {
        state.view = "library";
        renderSidebar();
        renderMain({ skipHistory: true });
      }
      const hiddenTabs = new Set(["optiscaler", "dlss", "ue", "postfx"]);
      if (state.selectedGameId && hiddenTabs.has(state.detailTab)) {
        state.detailTab = "overview";
        renderDetail();
      }
    }
    if (persist && state.api) {
      state.api.update_settings({ ui_mode: clean });
      toast(clean === "simple" ? "Switched to Simple Mode" : "Switched to Detailed Mode", "info", 1600);
    }
  }

  function applyAppearance() {
    const s = state.settings || {};
    const scale = Math.max(85, Math.min(125, Number(s.ui_scale || 100)));
    document.documentElement.style.zoom = scale === 100 ? "" : `${scale}%`;
    document.documentElement.setAttribute("data-roundness", s.roundness || "balanced");
    document.body.classList.toggle("hide-card-badges", s.show_card_badges === false);
    document.body.classList.toggle("hide-card-playtime", s.show_card_playtime === false);
    document.body.classList.toggle("keep-sidebar-detail", s.keep_sidebar_in_detail !== false);
    document.body.classList.toggle("sb-collapsed", !!s.sidebar_collapsed);

    const rootStyle = document.documentElement.style;
    const custom = (s.custom_accent || "").trim();
    if (/^#[0-9a-f]{6}$/i.test(custom)) {
      const rgb = hexToRgb(custom);
      const [r, g, b] = rgb.split(",").map((x) => Number(x.trim()));
      const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
      rootStyle.setProperty("--accent", custom);
      rootStyle.setProperty("--accent-rgb", rgb);
      rootStyle.setProperty("--accent-soft", `rgba(${rgb}, 0.15)`);
      rootStyle.setProperty("--accent-contrast", lum > 0.6 ? "#0d1117" : "#ffffff");
    } else {
      rootStyle.removeProperty("--accent");
      rootStyle.removeProperty("--accent-rgb");
      rootStyle.removeProperty("--accent-soft");
      rootStyle.removeProperty("--accent-contrast");
    }
  }

  function hexToRgb(hex) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || "");
    if (!m) return "88, 166, 255";
    return `${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}`;
  }

  // Update ONLY the isolated fixed ambient layer (no :root recalc across the whole DOM!)
  function setAmbientAccent(color) {
    const el = $("#ambient-bg");
    if (!el) return;
    if (!state.settings.adaptive_accent || !color) {
      el.style.backgroundImage = "";
      return;
    }
    const rgb = hexToRgb(color);
    el.style.backgroundImage = `
      radial-gradient(58% 46% at 76% 6%, rgba(${rgb}, 0.16), transparent 68%),
      radial-gradient(40% 38% at 14% 92%, rgba(${rgb}, 0.08), transparent 66%),
      radial-gradient(var(--dot-color) 1px, transparent 1px)
    `;
  }

  function getGame(id) { return state.games.find((g) => g.id === id) || null; }

  function upsertGame(game) {
    if (!game) return;
    const idx = state.games.findIndex((g) => g.id === game.id);
    if (idx >= 0) state.games[idx] = game;
    else state.games.push(game);
  }

  function resolveRankItem(ref) {
    if (!ref) return null;
    if (ref.type === "custom") {
      return { key: `c:${ref.id}`, type: "custom", id: ref.id, title: ref.title || "Custom", image_url: ref.image_url || "", fallback_url: ref.fallback_url || "", note: ref.note || "" };
    }
    const g = getGame(ref.id);
    if (!g) return null;
    return { key: `g:${g.id}`, type: "game", id: g.id, title: g.title, image_url: g.cover_url || "", fallback_url: "", note: ref.note || "", playtime_sec: g.playtime_sec || 0, accent_color: g.accent_color };
  }

  // ================= HIGH-REFRESH-RATE (120/144/165/240Hz) SMOOTH WHEEL SCROLL =================
  function attachSmoothWheel(el) {
    if (!el || el.__agSmoothBound) return;
    el.__agSmoothBound = true;
    let targetY = el.scrollTop;
    let curY = el.scrollTop;
    let maxY = 0;
    let rafId = 0;
    let lastTs = 0;

    function tick(ts) {
      if (!lastTs) lastTs = ts;
      const dt = Math.min(0.05, Math.max(0.001, (ts - lastTs) / 1000));
      lastTs = ts;
      const k = 1 - Math.exp(-16.5 * dt);
      curY += (targetY - curY) * k;
      if (Math.abs(targetY - curY) < 0.35) {
        el.scrollTop = targetY;
        curY = targetY;
        rafId = 0;
        lastTs = 0;
        return;
      }
      el.scrollTop = curY;
      rafId = requestAnimationFrame(tick);
    }

    const cancelSmooth = () => {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
        lastTs = 0;
      }
      targetY = el.scrollTop;
      curY = el.scrollTop;
    };
    el.addEventListener("mousedown", cancelSmooth, { passive: true });
    el.addEventListener("touchstart", cancelSmooth, { passive: true });
    el.addEventListener("keydown", cancelSmooth, { passive: true });

    el.addEventListener("wheel", (e) => {
      if (!state.settings.smooth_scroll || state.settings.motion === "instant") return;
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;
      // Skip expensive nested-scroll DOM/style checks on dense tile/card targets
      const fastBypass = e.target && e.target.closest && e.target.closest(".rank-tile, .game-card, .trophy-game-card, .tier-label-box");
      if (!fastBypass) {
        let node = e.target;
        while (node && node !== el) {
          if (node.scrollHeight > node.clientHeight + 2) {
            const ov = getComputedStyle(node).overflowY;
            if (ov === "auto" || ov === "scroll") return;
          }
          node = node.parentElement;
        }
      }
      // Trackpad & high-res free-spin micro-deltas pass through natively
      if (Math.abs(e.deltaY) < 32 && e.deltaMode === 0) {
        cancelSmooth();
        return;
      }
      e.preventDefault();
      maxY = Math.max(0, el.scrollHeight - el.clientHeight);
      if (!rafId) {
        curY = el.scrollTop;
        targetY = el.scrollTop;
      }
      const mult = e.deltaMode === 1 ? 36 : e.deltaMode === 2 ? el.clientHeight * 0.85 : 1;
      targetY = Math.max(0, Math.min(maxY, targetY + e.deltaY * mult * 1.15));
      if (!rafId) rafId = requestAnimationFrame(tick);
    }, { passive: false });

    el.addEventListener("scroll", () => {
      if (!rafId) {
        targetY = el.scrollTop;
        curY = el.scrollTop;
      }
    }, { passive: true });
  }

  // Disabled 3D perspective tilt: Chromium/WebView2 blurs cover artwork textures on fractional rotateX/Y/scale.
  function bindCardTilt(_root) {
    // Cards now use crisp integer-pixel hover lifts via CSS only.
  }

  // ================= BOOTSTRAP & CHROME =================
  async function waitForApi() {
    for (let i = 0; i < 80; i++) {
      if (window.pywebview && window.pywebview.api) return window.pywebview.api;
      await new Promise((r) => setTimeout(r, 50));
    }
    throw new Error("Launcher backend bridge unavailable.");
  }

  function hydrateChromeIcons() {
    // Prefer custom generated kestrel_mark.png with crisp SVG fallback
    const b = $("#brand-ico");
    b.innerHTML = `<img src="assets/kestrel_mark.png" alt="Kestrel" style="width:24px;height:24px;border-radius:6px" onerror="this.parentElement.innerHTML=window.AG_ICONS.logo" />`;
    $("#btn-sidebar-toggle").innerHTML = icon("sidebar");
    $("#btn-hist-back").innerHTML = icon("back");
    $("#btn-hist-fwd").innerHTML = icon("forward");
    if ($("#btn-autosort-genres")) $("#btn-autosort-genres").innerHTML = icon("sparkles");
    if ($("#btn-big-picture")) $("#btn-big-picture").innerHTML = icon("gamepad");
    $("#cmd-search-ico").innerHTML = icon("search");
    $("#cmd-modal-ico").innerHTML = icon("search");
    $("#btn-theme-quick").innerHTML = icon("palette");
    $("#btn-add-collection").innerHTML = icon("plus");
    $("#win-min").innerHTML = icon("minus");
    $("#win-max").innerHTML = icon(state.maximized ? "unmax" : "max");
    $("#win-close").innerHTML = icon("close");
    $$(".nav-ico").forEach((el) => { el.innerHTML = icon(el.dataset.icon); });
  }

  // ---- Navigation History (Mouse Back/Forward X1/X2 + Alt+Left/Right + Buttons!) ----
  function updateHistoryButtons() {
    const bb = $("#btn-hist-back"), bf = $("#btn-hist-fwd");
    if (bb) bb.disabled = state.navIndex <= 0;
    if (bf) bf.disabled = state.navIndex >= state.navHistory.length - 1;
  }

  function pushNav(entry) {
    const cur = state.navHistory[state.navIndex];
    if (cur && cur.view === entry.view && cur.gameId === entry.gameId && cur.tab === entry.tab) return;
    state.navHistory = state.navHistory.slice(0, state.navIndex + 1);
    state.navHistory.push({ view: entry.view, gameId: entry.gameId || null, tab: entry.tab || null });
    if (state.navHistory.length > 60) state.navHistory.shift();
    state.navIndex = state.navHistory.length - 1;
    updateHistoryButtons();
  }

  function applyNavEntry(entry) {
    if (!entry) return;
    if (entry.gameId) {
      if (state.view !== entry.view) {
        state.view = entry.view;
        renderSidebar();
        renderMain({ skipHistory: true });
      }
      openDetail(entry.gameId, entry.tab || "overview", { skipHistory: true });
    } else {
      const needMain = state.view !== entry.view || state.libraryRenderedView !== entry.view;
      state.view = entry.view;
      renderSidebar();
      if (!$("#detail-overlay").classList.contains("hidden")) {
        closeDetail({ skipHistory: true });
      }
      if (needMain) renderMain({ skipHistory: true });
    }
    updateHistoryButtons();
  }

  function navBack() {
    // If lightbox is open, close lightbox first on back button!
    if ($("#ag-lightbox")) { closeLightbox(); return; }
    if (state.navIndex > 0) {
      state.navIndex -= 1;
      applyNavEntry(state.navHistory[state.navIndex]);
    } else if (!$("#detail-overlay").classList.contains("hidden")) {
      closeDetail({ skipHistory: true });
    }
  }

  function navForward() {
    if (state.navIndex < state.navHistory.length - 1) {
      state.navIndex += 1;
      applyNavEntry(state.navHistory[state.navIndex]);
    }
  }

  function goHomeLibrary() {
    const wasDetailOpen = !$("#detail-overlay").classList.contains("hidden");
    const needMain = state.view !== "library" || state.libraryRenderedView !== "library" || state.libraryDirty;
    state.view = "library";
    state.filter = "all";
    state.search = "";
    if (wasDetailOpen) closeDetail({ skipHistory: true });
    renderSidebar();
    if (needMain) renderMain();
    else pushNav({ view: "library", gameId: null, tab: null });
    const vp = $("#main-viewport");
    if (vp) vp.scrollTop = 0;
  }

  function bindChrome() {
    // Stop native drag/resize immediately on release or focus loss
    const stopWinDrag = () => { if (state.api && state.api.win_stop_drag) state.api.win_stop_drag(); };
    window.addEventListener("mouseup", stopWinDrag);
    window.addEventListener("blur", stopWinDrag);

    // High-Hz native Win32 8-direction resize (respects SM_SWAPBUTTON & WebView2!)
    $$(".resize-grip").forEach((grip) => {
      grip.addEventListener("mousedown", (e) => {
        if (e.button !== 0 || state.maximized) return;
        e.preventDefault();
        e.stopPropagation();
        state.api.win_start_resize(grip.dataset.edge);
      });
    });

    // Titlebar drag (also supports dragging while maximized to smoothly restore under cursor!)
    const tb = $("#titlebar");
    tb.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      if (e.target.closest("button, input, .running-pill")) return;
      e.preventDefault();
      state.api.win_start_drag();
    });
    tb.addEventListener("dblclick", (e) => {
      if (e.target.closest("button, input, .running-pill")) return;
      toggleMaximize();
    });

    $("#win-min").onclick = () => state.api.win_minimize();
    $("#win-max").onclick = () => toggleMaximize();
    $("#win-close").onclick = () => handleCloseRequest();

    $("#btn-sidebar-toggle").onclick = () => {
      const sb = $("#sidebar");
      sb.classList.toggle("collapsed");
      state.settings.sidebar_collapsed = sb.classList.contains("collapsed");
      document.body.classList.toggle("sb-collapsed", state.settings.sidebar_collapsed);
      state.api.update_settings({ sidebar_collapsed: state.settings.sidebar_collapsed });
    };

    if ($("#btn-brand-home")) $("#btn-brand-home").onclick = goHomeLibrary;
    if ($("#btn-autosort-genres")) {
      $("#btn-autosort-genres").onclick = async () => {
        const res = await state.api.auto_sort_all_genres(false);
        toast(res.queued ? `Fetching genres online for ${res.queued} game(s)…` : (res.message || "All games already sorted!"), "info");
      };
    }

    $("#btn-theme-quick").onclick = (e) => { e.stopPropagation(); openThemePopover(e.currentTarget); };
    if ($("#btn-big-picture")) $("#btn-big-picture").onclick = () => toggleBigPicture();
    $("#btn-cmd-palette").onclick = openCommandPalette;
    $$("#mode-switch button").forEach((btn) => {
      btn.onclick = () => {
        if (state.settings.ui_mode === btn.dataset.uimode) return;
        applyUiMode(btn.dataset.uimode, true);
        if (state.view === "settings") renderMain({ skipHistory: true });
      };
    });

    $("#btn-add-collection").onclick = () => {
      openModal(`
        <h3 class="panel-title mb-2">${icon("plus")} New Collection</h3>
        <div class="field"><label>Collection Name</label><input id="new-col-name" class="input" placeholder="e.g. Soulslike, Co-op Nights" /></div>
        <div class="row-inline mt-3" style="justify-content:flex-end">
          <button class="btn btn-ghost" onclick="window.__closeModal()">Cancel</button>
          <button class="btn btn-primary" id="save-col-btn">Create</button>
        </div>
      `);
      const inp = $("#new-col-name");
      inp.focus();
      $("#save-col-btn").onclick = async () => {
        const name = inp.value.trim();
        if (!name) return;
        state.collections = await state.api.add_collection(name);
        closeModal();
        renderSidebar();
        toast(`Created collection "${name}"`, "success");
      };
      inp.onkeydown = (ev) => { if (ev.key === "Enter") $("#save-col-btn").click(); };
    };

    $("#btn-hist-back").onclick = navBack;
    $("#btn-hist-fwd").onclick = navForward;

    // Mouse Back (button 3 / XBUTTON1) & Forward (button 4 / XBUTTON2) support!
    const handleSideBtn = (e) => {
      if (e.button === 3) { e.preventDefault(); e.stopPropagation(); if (e.type === "mouseup") navBack(); }
      else if (e.button === 4) { e.preventDefault(); e.stopPropagation(); if (e.type === "mouseup") navForward(); }
    };
    window.addEventListener("mousedown", handleSideBtn, true);
    window.addEventListener("mouseup", handleSideBtn, true);
    window.addEventListener("auxclick", (e) => {
      if (e.button === 3 || e.button === 4) { e.preventDefault(); e.stopPropagation(); }
    }, true);

    $$(".nav-item").forEach((btn) => {
      btn.onclick = () => {
        const nextView = btn.dataset.view;
        if (state.view === nextView && $("#detail-overlay").classList.contains("hidden")) return;
        state.view = nextView;
        closeDetail({ skipHistory: true });
        renderSidebar();
        renderMain();
      };
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest("#theme-popover, #btn-theme-quick")) $("#theme-popover").classList.add("hidden");
      if (!e.target.closest("#add-popover, #btn-add-game")) $("#add-popover").classList.add("hidden");
    });

    document.addEventListener("keydown", (e) => {
      if ($("#ag-lightbox")) {
        if (e.key === "Escape") return closeLightbox();
        if (e.key === "ArrowLeft") return stepLightbox(-1);
        if (e.key === "ArrowRight") return stepLightbox(1);
        return;
      }
      if (e.key === "F11") { e.preventDefault(); return toggleBigPicture(); }
      if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); return navBack(); }
      if (e.altKey && e.key === "ArrowRight") { e.preventDefault(); return navForward(); }
      if (e.altKey && e.key.toLowerCase() === "h") { e.preventDefault(); return goHomeLibrary(); }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openCommandPalette();
      } else if (e.key === "Escape") {
        if (!$("#cmd-backdrop").classList.contains("hidden")) closeCommandPalette();
        else if (!$("#modal-backdrop").classList.contains("hidden")) closeModal();
        else if (!$("#theme-popover").classList.contains("hidden")) $("#theme-popover").classList.add("hidden");
        else if (!$("#add-popover").classList.contains("hidden")) $("#add-popover").classList.add("hidden");
        else if (!$("#detail-overlay").classList.contains("hidden")) navBack();
      }
    });

    $("#running-pill").onclick = () => {
      if (state.running.length > 0) openDetail(state.running[0].game_id, "overview");
    };

    attachSmoothWheel($("#main-viewport"));
  }

  async function toggleMaximize() {
    const res = await state.api.win_toggle_maximize();
    setMaximizedUI(res.maximized);
  }

  window.__agEvent = (ev) => {
    if (!ev || !ev.type) return;
    if (ev.type === "window_state") {
      setMaximizedUI(ev.maximized);
    } else if (ev.type === "toast") {
      toast(ev.message, ev.level || "info");
    } else if (ev.type === "dlss_rescanned") {
      state.api.get_bootstrap().then((b) => { state.games = b.games; state.libraryDirty = true; if (state.selectedGameId && state.detailTab === "optiscaler") renderDetail(); });
    } else if (ev.type === "trophies_synced") {
      refreshTrophyBadge();
      if (state.view === "trophies") renderMain({ skipHistory: true });
      if (state.selectedGameId && state.detailTab === "achievements") renderDetail();
    } else if (ev.type === "genres_sorted") {
      if (Array.isArray(ev.collections)) state.collections = ev.collections;
      renderSidebar();
      if (state.selectedGameId && state.detailTab === "overview") renderDetail();
    } else if (ev.type === "game_updated" && ev.game) {
      upsertGame(ev.game);
      if (state.selectedGameId === ev.game.id) renderDetailHeader();
      renderSidebar();
      if (!patchGameCardInPlace(ev.game.id)) state.libraryDirty = true;
    } else if (ev.type === "game_started") {
      const g = getGame(ev.game_id);
      if (g) g.is_running = true;
      refreshRunning();
      toast(`Launched ${ev.title}`, "success");
      if (!patchGameCardInPlace(ev.game_id)) state.libraryDirty = true;
      if (state.selectedGameId === ev.game_id) renderDetailHeader();
    } else if (ev.type === "game_exited") {
      const g = getGame(ev.game_id);
      if (g) {
        g.is_running = false;
        g.playtime_sec = (g.playtime_sec || 0) + (ev.duration_sec || 0);
        g.play_count = (g.play_count || 0) + 1;
        g.last_played = ev.session?.ended_at || Date.now() / 1000;
      }
      refreshRunning();
      const extra = ev.post_backup ? " • Saves backed up!" : "";
      const profNote = ev.profile_name ? ` [${ev.profile_name}]` : "";
      if (ev.crashed) {
        toast(`Early exit detected (${ev.duration_sec}s, code ${ev.exit_code})`, "error", 6500);
        openCrashWatchdogModal(ev);
      } else {
        toast(`Session ended${profNote} (${fmtPlaytime(ev.duration_sec)})${extra}`, "info");
      }
      if (!patchGameCardInPlace(ev.game_id)) state.libraryDirty = true;
      if (state.selectedGameId === ev.game_id) renderDetail();
    }
  };

  async function refreshRunning() {
    try {
      state.running = await state.api.get_running_games();
      const pill = $("#running-pill");
      if (state.running.length > 0) {
        const r = state.running[0];
        pill.classList.remove("hidden");
        pill.innerHTML = `<span class="pulse-dot"></span><span>${esc(r.title)} · ${fmtPlaytime(r.elapsed_sec)}</span>`;
      } else {
        pill.classList.add("hidden");
      }
    } catch (_) {}
  }

  // ================= SIDEBAR =================
  function renderSidebar() {
    $$(".nav-item").forEach((el) => el.classList.toggle("active", el.dataset.view === state.view));
    $("#badge-library-count").textContent = state.games.length;
    $("#badge-fav-count").textContent = state.games.filter((g) => g.favorite).length;

    const colHost = $("#collections-list");
    colHost.innerHTML = state.collections
      .map((col) => {
        const cnt = state.games.filter((g) => (g.collections || []).includes(col)).length;
        const active = state.view === `collection:${col}` ? "active" : "";
        const dotCol = (state.collectionColors || {})[col] || "";
        return `<div class="col-row">
          <button class="col-chip ${active}" data-col="${esc(col)}">
            <span class="col-dot" ${dotCol ? `style="background:${esc(dotCol)}"` : ""}></span>
            <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(col)}</span>
            <span class="nav-badge">${cnt}</span>
          </button>
          <div class="col-row-actions">
            <button type="button" class="col-act-btn" data-editcol="${esc(col)}" title="Edit folder">${icon("editApp")}</button>
            <button type="button" class="col-act-btn del" data-delcol="${esc(col)}" title="Remove folder">${icon("trash")}</button>
          </div>
        </div>`;
      })
      .join("");
    $$(".col-chip", colHost).forEach((btn) => {
      btn.onclick = () => {
        closeDetail();
        state.view = `collection:${btn.dataset.col}`;
        renderSidebar();
        renderMain();
      };
    });
    $$("[data-editcol]", colHost).forEach((btn) => {
      btn.onclick = (e) => { e.stopPropagation(); openEditFolderModal(btn.dataset.editcol); };
    });
    $$("[data-delcol]", colHost).forEach((btn) => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const colName = btn.dataset.delcol;
        const r = await state.api.delete_collection(colName);
        if (r.ok) {
          state.collections = r.collections;
          state.collectionColors = r.collection_colors || {};
          state.games.forEach((g) => { g.collections = (g.collections || []).filter((x) => x !== colName); });
          if (state.view === `collection:${colName}`) { state.view = "library"; renderMain({ skipHistory: true }); }
          renderSidebar();
          toast(`Removed folder "${colName}"`, "info");
        }
      };
    });

    if (state.hardware) {
      const g = state.hardware.gpu || {};
      $("#sidebar-hw").innerHTML = `<strong title="${esc(g.name || "")}">${esc(g.name || "Detecting GPU…")}</strong><span>${g.vram_gb ? `${g.vram_gb} GB VRAM · ` : ""}${Math.round(state.hardware.ram_gb || 0)} GB RAM</span>`;
    }
    const verEl = $("#sidebar-ver");
    if (verEl) {
      const rt = runtimeName();
      verEl.innerHTML = `Kestrel v${esc(state.appVersion)} · <span class="rt-tag rt-${isRustBuild() ? "rust" : "python"}">${rt}</span>`;
    }
  }

  function openEditFolderModal(colName) {
    const curColor = (state.collectionColors || {})[colName] || FOLDER_COLORS[0];
    let pickedColor = curColor;
    const memberSet = new Set(state.games.filter((g) => (g.collections || []).includes(colName)).map((g) => g.id));
    openModal(`
      <div class="panel-head">
        <div><h3 class="panel-title">${icon("folder")} Edit Folder — ${esc(colName)}</h3><p class="panel-desc">Rename, recolor, choose games inside this folder, or remove it.</p></div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="field mb-2">
        <label>Folder Name</label>
        <input id="ef-name" class="input" value="${esc(colName)}" />
      </div>
      <div class="field mb-2">
        <label>Folder Color</label>
        <div class="folder-swatch-row">
          ${FOLDER_COLORS.map((c) => `<button type="button" class="folder-swatch ${c.toLowerCase() === curColor.toLowerCase() ? "active" : ""}" data-fc="${c}" style="background:${c}"></button>`).join("")}
        </div>
      </div>
      <div class="field mb-2">
        <label>Games in Folder (${memberSet.size} / ${state.games.length})</label>
        <div style="max-height:220px;overflow-y:auto;border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px">
          ${state.games.length ? state.games.map((g) => `<label class="pop-item" style="cursor:pointer;gap:10px"><input type="checkbox" class="ef-gchk" data-gid="${g.id}" ${memberSet.has(g.id) ? "checked" : ""} /><span class="truncate" style="font-weight:500">${esc(g.title)}</span></label>`).join("") : `<div class="muted" style="padding:8px">No games in library yet.</div>`}
        </div>
      </div>
      <div class="row-inline mt-3" style="justify-content:space-between">
        <button type="button" class="btn btn-danger btn-sm" id="ef-delete">${icon("trash")} Remove Folder</button>
        <div class="row-inline">
          <button type="button" class="btn btn-ghost btn-sm" onclick="window.__closeModal()">Cancel</button>
          <button type="button" class="btn btn-primary btn-sm" id="ef-save">${icon("check")} Save Folder</button>
        </div>
      </div>
    `);
    $$("[data-fc]").forEach((sw) => {
      sw.onclick = () => {
        pickedColor = sw.dataset.fc;
        $$("[data-fc]").forEach((x) => x.classList.toggle("active", x === sw));
      };
    });
    $("#ef-delete").onclick = async () => {
      const r = await state.api.delete_collection(colName);
      if (r.ok) {
        state.collections = r.collections;
        state.collectionColors = r.collection_colors || {};
        state.games.forEach((g) => { g.collections = (g.collections || []).filter((x) => x !== colName); });
        if (state.view === `collection:${colName}`) { state.view = "library"; renderMain({ skipHistory: true }); }
        closeModal();
        renderSidebar();
        toast(`Removed folder "${colName}"`, "info");
      }
    };
    $("#ef-save").onclick = async () => {
      const nextName = $("#ef-name").value.trim();
      if (!nextName) return toast("Folder name cannot be empty.", "error");
      const r = await state.api.rename_collection(colName, nextName, pickedColor);
      if (!r.ok) return toast(r.error || "Could not save folder.", "error");
      const chosenIds = $$(".ef-gchk:checked").map((c) => c.dataset.gid);
      await state.api.set_collection_games(nextName, chosenIds);
      const wanted = new Set(chosenIds);
      state.collections = r.collections || state.collections;
      state.collectionColors = r.collection_colors || state.collectionColors;
      state.games.forEach((gm) => {
        const list = (gm.collections || []).filter((x) => x !== colName && x !== nextName);
        if (wanted.has(gm.id)) list.push(nextName);
        gm.collections = list;
      });
      if (state.view === `collection:${colName}`) state.view = `collection:${nextName}`;
      closeModal();
      renderSidebar();
      if (state.view === `collection:${nextName}`) renderMain({ skipHistory: true });
      toast(`Saved folder "${nextName}"`, "success");
    };
  }

  // ================= POPOVERS & MODAL =================
  function openThemePopover(anchor) {
    const pop = $("#theme-popover");
    const rect = anchor.getBoundingClientRect();
    pop.style.top = `${rect.bottom + 6}px`;
    pop.style.right = `${window.innerWidth - rect.right}px`;
    pop.style.left = "auto";
    const renderGrp = (grp, label) =>
      `<div class="pop-section-label">${label}</div>` +
      THEMES.filter((t) => t.group === grp).map(
        (t) => `<button class="pop-item ${state.settings.theme === t.id ? "active" : ""}" data-theme-pick="${t.id}">
          <span class="theme-swatch" style="background:${t.grad || t.bg};box-shadow:inset -5px -5px 0 ${t.accent}"></span>
          <div><div style="font-weight:600">${esc(t.name)}</div><div class="muted" style="font-size:10.5px">${esc(t.desc)}</div></div>
        </button>`
      ).join("");
    pop.innerHTML = renderGrp("dark", "Dark Themes") + `<div class="sidebar-divider" style="margin:6px"></div>` + renderGrp("light", "Light Themes");
    pop.classList.remove("hidden");
    $$("[data-theme-pick]", pop).forEach((btn) => {
      btn.onclick = async () => {
        applyTheme(btn.dataset.themePick);
        await state.api.update_settings({ theme: btn.dataset.themePick });
        pop.classList.add("hidden");
        if (state.view === "settings") renderMain();
      };
    });
  }

  function openAddPopover(anchor) {
    const pop = $("#add-popover");
    const rect = anchor.getBoundingClientRect();
    pop.style.top = `${rect.bottom + 6}px`;
    pop.style.right = `${Math.max(12, window.innerWidth - rect.right)}px`;
    pop.style.left = "auto";
    pop.innerHTML = `
      <button class="pop-item" data-add="folder">${icon("folder")}<div><div style="font-weight:600">Scan Games Library Folder</div><div class="muted" style="font-size:10.5px">Auto-discover multiple DRM-free games</div></div></button>
      <button class="pop-item" data-add="single_folder">${icon("archive")}<div><div style="font-weight:600">Add Single Game Folder</div><div class="muted" style="font-size:10.5px">Smart executable & engine detection</div></div></button>
      <button class="pop-item" data-add="exe">${icon("play")}<div><div style="font-weight:600">Add Game Executable (.exe)</div><div class="muted" style="font-size:10.5px">Pick the game's main binary directly</div></div></button>
    `;
    pop.classList.remove("hidden");
    $$("[data-add]", pop).forEach((btn) => {
      btn.onclick = async () => {
        pop.classList.add("hidden");
        if (btn.dataset.add === "folder") await runLibraryScanModal();
        else if (btn.dataset.add === "single_folder") await addSingleFolder();
        else await addSingleExe();
      };
    });
  }

  function openModal(html) {
    $("#modal-box").innerHTML = html;
    $("#modal-backdrop").classList.remove("hidden");
  }
  function closeModal() {
    $("#modal-backdrop").classList.add("hidden");
    $("#modal-box").innerHTML = "";
  }
  window.__closeModal = closeModal;
  $("#modal-backdrop").addEventListener("click", (e) => { if (e.target.id === "modal-backdrop") closeModal(); });

  // ================= ADD / SCAN GAMES =================
  async function addSingleExe() {
    const res = await state.api.add_game_from_exe("");
    if (res.cancelled) return;
    if (!res.ok) return toast(res.error || "Could not add game.", "error");
    upsertGame(res.game);
    state.heroGameId = res.game.id;
    renderSidebar();
    renderMain();
    toast(`Added ${res.game.title}! Fetching cover art & saves…`, "success");
  }

  async function addSingleFolder() {
    const res = await state.api.add_game_from_folder("");
    if (res.cancelled) return;
    if (!res.ok) return toast(res.error || "Could not add folder.", "error");
    upsertGame(res.game);
    state.heroGameId = res.game.id;
    renderSidebar();
    renderMain();
    toast(`Added ${res.game.title}!`, "success");
  }

  async function runLibraryScanModal() {
    toast("Pick your Games folder to scan…", "info", 2200);
    const res = await state.api.scan_folder_for_games("");
    if (res.cancelled) return;
    if (!res.ok || !res.games?.length) return toast("No DRM-free game executables found in that folder.", "error");
    const items = res.games;
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("folder")} Discovered ${items.length} Game${items.length === 1 ? "" : "s"}</h3>
          <p class="panel-desc mono">${esc(res.folder)}</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div style="max-height:380px;overflow-y:auto;border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px">
        ${items.map((g, i) => `
          <label class="pop-item" style="justify-content:space-between;cursor:${g.already_added ? "default" : "pointer"};opacity:${g.already_added ? 0.5 : 1}">
            <div class="row-inline" style="gap:10px;min-width:0;flex:1">
              <input type="checkbox" class="scan-chk" data-idx="${i}" ${g.already_added ? "disabled" : "checked"} />
              <div style="min-width:0">
                <div style="font-weight:600">${esc(g.title)}</div>
                <div class="muted mono truncate" style="font-size:10.5px">${esc(g.exe_path)}</div>
              </div>
            </div>
            <span class="pill ${g.already_added ? "" : "pill-accent"}">${g.already_added ? "In Library" : esc(g.engine)}</span>
          </label>
        `).join("")}
      </div>
      <div class="row-inline mt-3" style="justify-content:space-between">
        <button class="btn btn-ghost btn-sm" id="scan-toggle-all">Toggle All</button>
        <div class="row-inline">
          <button class="btn btn-ghost" onclick="window.__closeModal()">Cancel</button>
          <button class="btn btn-primary" id="scan-import-btn">${icon("plus")} Import Selected</button>
        </div>
      </div>
    `);
    $("#scan-toggle-all").onclick = () => {
      const boxes = $$(".scan-chk:not(:disabled)");
      const anyUnchecked = boxes.some((b) => !b.checked);
      boxes.forEach((b) => { b.checked = anyUnchecked; });
    };
    $("#scan-import-btn").onclick = async () => {
      const chosen = $$(".scan-chk:checked").map((b) => items[Number(b.dataset.idx)]);
      if (!chosen.length) return toast("Select at least one game.", "info");
      $("#scan-import-btn").disabled = true;
      $("#scan-import-btn").textContent = "Importing…";
      const imp = await state.api.add_scanned_games(chosen);
      (imp.added || []).forEach(upsertGame);
      closeModal();
      renderSidebar();
      renderMain({ skipHistory: true });
      updateHistoryButtons();
      toast(`Imported ${imp.count} game${imp.count === 1 ? "" : "s"}! Fetching covers in background.`, "success");
    };
  }

  // ================= MAIN VIEW ROUTER =================
  function renderMain(opts = {}) {
    state.mainToken += 1;
    const tok = state.mainToken;
    const vp = $("#main-viewport");
    vp.scrollTop = 0;
    if (!opts.skipHistory) pushNav({ view: state.view, gameId: null, tab: null });
    state.libraryRenderedView = state.view;
    state.libraryDirty = false;
    state.dirtyGameIds.clear();
    if (state.view === "trophies") return renderTrophiesView(vp, tok);
    if (state.view === "rankings") return renderRankingsView(vp, tok);
    if (state.view === "backups") return renderBackupsView(vp, tok);
    if (state.view === "stats") return renderStatsView(vp, tok);
    if (state.view === "perf") return renderPerfView(vp, tok);
    if (state.view === "vault") return renderVaultView(vp, tok);
    if (state.view === "settings") return renderSettingsView(vp, tok);
    return renderLibraryView(vp);
  }

  // Seamlessly update a single game card in-place without rebuilding the grid or replaying animations!
  function patchGameCardInPlace(gameId) {
    const g = getGame(gameId);
    if (!g) return false;
    const host = $("#lib-results");
    if (!host) return false;
    const card = $(`.game-card[data-open="${gameId}"]`, host);
    if (!card) return false;
    const stack = $(".card-badges-stack", card);
    if (stack) {
      stack.innerHTML =
        (g.is_running ? `<span class="mini-badge running">PLAYING</span>` : "") +
        (g.optiscaler?.installed ? `<span class="mini-badge opti">${g.optiscaler.dlss_nr ? "DLSS5" : "OPTI"}</span>` : "");
    }
    const favBtn = $(".card-fav-btn", card);
    if (favBtn) {
      favBtn.classList.toggle("active", !!g.favorite);
      favBtn.innerHTML = icon(g.favorite ? "heartFill" : "heart");
    }
    const titleEl = $(".card-title", card);
    if (titleEl) titleEl.textContent = g.title;
    const subEl = $(".card-sub", card);
    if (subEl) subEl.innerHTML = `<span>${fmtPlaytime(g.playtime_sec)}</span><span>${esc(g.engine?.replace("Unreal Engine ", "UE") || fmtAgo(g.last_played))}</span>`;
    const playBtn = $(`[data-play="${gameId}"]`, card);
    if (playBtn) {
      playBtn.className = `btn ${g.is_running ? "btn-danger" : "btn-primary"}`;
      playBtn.innerHTML = `${icon(g.is_running ? "stop" : "play")} ${g.is_running ? "Stop" : "Play"}`;
    }
    if (g.cover_url) {
      const curImg = $(".card-art img", card);
      if (curImg && curImg.getAttribute("src") !== g.cover_url) curImg.setAttribute("src", g.cover_url);
    }
    return true;
  }

  function getFilteredGames() {
    let list = [...state.games];
    if (state.view === "favorites") list = list.filter((g) => g.favorite);
    else if (state.view.startsWith("collection:")) {
      const col = state.view.slice("collection:".length);
      list = list.filter((g) => (g.collections || []).includes(col));
    }
    const q = state.search.trim().toLowerCase();
    if (q) {
      list = list.filter((g) =>
        (g.title || "").toLowerCase().includes(q) ||
        (g.engine || "").toLowerCase().includes(q) ||
        (g.genres || []).some((gn) => gn.toLowerCase().includes(q)) ||
        (g.tags || []).some((t) => t.toLowerCase().includes(q))
      );
    }
    if (state.filter === "ue") list = list.filter((g) => (g.engine || "").toLowerCase().includes("unreal"));
    else if (state.filter === "opti") list = list.filter((g) => g.optiscaler?.installed);
    else if (state.filter === "ca") list = list.filter((g) => g.flags?.ca_disabled);
    else if (state.filter === "running") list = list.filter((g) => g.is_running);

    const sortBy = state.settings.sort_by || "last_played";
    list.sort((a, b) => {
      if (a.is_running !== b.is_running) return b.is_running ? 1 : -1;
      if (sortBy === "title") return (a.title || "").localeCompare(b.title || "");
      if (sortBy === "playtime") return (b.playtime_sec || 0) - (a.playtime_sec || 0);
      if (sortBy === "added") return (b.added_at || 0) - (a.added_at || 0);
      return (b.last_played || 0) - (a.last_played || 0) || (b.added_at || 0) - (a.added_at || 0);
    });
    return list;
  }

  function renderLibraryView(vp) {
    const heading =
      state.view === "favorites" ? "Favorites" :
      state.view.startsWith("collection:") ? state.view.slice("collection:".length) :
      "Your Library";
    const viewMode = state.settings.view_mode || "grid";

    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar">
          <h2 class="toolbar-title">${esc(heading)}</h2>
          <span id="lib-count-pill" class="pill">0</span>
          <div class="toolbar-spacer"></div>
          <div class="search-inline">
            ${icon("search")}
            <input id="lib-search" class="input" type="text" placeholder="Filter library…" value="${esc(state.search)}" />
          </div>
          <select id="lib-sort" class="select">
            <option value="last_played" ${state.settings.sort_by === "last_played" ? "selected" : ""}>Last Played</option>
            <option value="playtime" ${state.settings.sort_by === "playtime" ? "selected" : ""}>Playtime</option>
            <option value="title" ${state.settings.sort_by === "title" ? "selected" : ""}>Title A–Z</option>
            <option value="added" ${state.settings.sort_by === "added" ? "selected" : ""}>Recently Added</option>
          </select>
          <div class="seg-toggle">
            <button data-vm="grid" class="${viewMode === "grid" ? "active" : ""}" title="Grid View">${icon("grid")}</button>
            <button data-vm="list" class="${viewMode === "list" ? "active" : ""}" title="List View">${icon("list")}</button>
          </div>
          <button id="btn-fetch-genres" class="btn btn-ghost btn-sm" title="Fetch genres online & sort into folders">${icon("sparkles")} Sort Genres</button>
          <button id="btn-fetch-covers" class="btn btn-ghost btn-sm" title="Fetch missing covers">${icon("image")} Covers</button>
          <button id="btn-add-game" class="btn btn-primary btn-sm">${icon("plus")} Add Game</button>
        </div>
        ${state.games.length ? `
          <div class="filter-chips" data-lib-filters="1">
            ${[
              ["all", "All Games"],
              ["running", "Running"],
              ["ue", "Unreal Engine"],
              ["opti", "OptiScaler / DLSS 5"],
              ["ca", "CA Disabled"],
            ].map(([id, lbl]) => `<button class="filter-chip ${state.filter === id ? "active" : ""}" data-filter="${id}">${lbl}</button>`).join("")}
          </div>
        ` : ""}
        <div id="lib-results"></div>
      </div>
    `;

    $("#btn-add-game").onclick = (e) => { e.stopPropagation(); openAddPopover(e.currentTarget); };
    $("#btn-fetch-genres").onclick = async () => {
      const res = await state.api.auto_sort_all_genres(false);
      toast(res.queued ? `Fetching genres online for ${res.queued} game(s)…` : (res.message || "All games already sorted!"), "info");
    };
    $("#btn-fetch-covers").onclick = async () => {
      const res = await state.api.fetch_all_missing_covers();
      toast(res.queued ? `Fetching cover art for ${res.queued} games…` : "All games already have cover art!", "info");
    };
    $("#lib-search").oninput = (e) => {
      const val = e.target.value;
      clearTimeout(state._libSearchTimer);
      if (!val) { state.search = ""; renderLibraryResults(); return; }
      state._libSearchTimer = setTimeout(() => { state.search = val; renderLibraryResults(); }, 80);
    };
    $("#lib-sort").onchange = async (e) => {
      state.settings.sort_by = e.target.value;
      await state.api.update_settings({ sort_by: e.target.value });
      renderLibraryResults();
    };
    $$("[data-vm]", vp).forEach((b) => {
      b.onclick = async () => {
        state.settings.view_mode = b.dataset.vm;
        await state.api.update_settings({ view_mode: b.dataset.vm });
        $$("[data-vm]", vp).forEach((x) => x.classList.toggle("active", x.dataset.vm === b.dataset.vm));
        renderLibraryResults();
      };
    });
    $$("[data-filter]", vp).forEach((b) => {
      b.onclick = () => {
        state.filter = b.dataset.filter;
        $$("[data-filter]", vp).forEach((x) => x.classList.toggle("active", x.dataset.filter === state.filter));
        renderLibraryResults();
      };
    });

    renderLibraryResults();
  }

  function renderLibraryResults() {
    const host = $("#lib-results");
    if (!host) return;
    const games = getFilteredGames();
    const countPill = $("#lib-count-pill");
    if (countPill) countPill.textContent = games.length;

    if (!state.games.length) {
      host.innerHTML = `
        <div class="empty-hero view-enter">
          <div class="empty-hero-art">
            <img src="assets/kestrel_banner.png" alt="Kestrel" onerror="this.style.display='none'" />
          </div>
          <div class="empty-hero-body">
            <div class="empty-hero-icon">
              <img src="assets/kestrel_mark.png" alt="Kestrel" style="border-radius:12px" onerror="this.parentElement.innerHTML=window.AG_ICONS.logo" />
            </div>
            <h2>Zero-friction DRM-free gaming.</h2>
            <p>Scan your games folder to auto-detect executables, fetch cover art & genres, back up saves (including <code>Users\\Public\\Documents</code>), tune Unreal Engine, manage OptiScaler / DLSS 5, kill Chromatic Aberration, browse NVIDIA/Captures media, and build Tier Lists & Top 10s.</p>
            <div class="empty-actions">
              <button class="btn btn-primary" id="empty-scan">${icon("folder")} Scan Games Folder</button>
              <button class="btn btn-secondary" id="empty-add-dir">${icon("archive")} Add Single Folder</button>
              <button class="btn btn-secondary" id="empty-add-exe">${icon("play")} Add .exe</button>
            </div>
          </div>
        </div>
      `;
      $("#empty-scan").onclick = runLibraryScanModal;
      $("#empty-add-dir").onclick = addSingleFolder;
      $("#empty-add-exe").onclick = addSingleExe;
      return;
    }

    const hero = getGame(state.heroGameId) || games[0] || state.games[0];
    if (hero) setAmbientAccent(hero.accent_color);
    const viewMode = state.settings.view_mode || "grid";
    const cardSize = state.settings.card_size || "medium";

    const heroHtml = hero && state.settings.show_hero !== false && !state.search && state.filter === "all" ? `
      <section class="hero-card">
        <div class="hero-backdrop" style="background-image:${hero.hero_url ? `url('${esc(hero.hero_url)}')` : hero.cover_url ? `url('${esc(hero.cover_url)}')` : "none"}"></div>
        <div class="hero-scrim"></div>
        <div class="hero-content">
          <div class="hero-eyebrow">${hero.is_running ? "● CURRENTLY RUNNING" : hero.last_played ? `CONTINUE PLAYING · ${fmtAgo(hero.last_played).toUpperCase()}` : "FEATURED GAME"}</div>
          <h1 class="hero-title">${esc(hero.title)}</h1>
          <div class="hero-meta">
            <span class="pill">${esc(hero.engine || "PC Game")}</span>
            ${(hero.genres || []).slice(0, 2).map((gn) => `<span class="pill">${esc(gn)}</span>`).join("")}
            <span class="pill">${icon("clock")} ${fmtPlaytime(hero.playtime_sec)}</span>
            ${hero.dlss_info?.version ? `<span class="pill pill-accent">DLSS ${esc(hero.dlss_info.version)}${hero.dlss_info.preset ? ` · ${esc(hero.dlss_info.preset)}` : ""}</span>` : ""}
            ${hero.optiscaler?.installed ? `<span class="pill pill-accent">OptiScaler${hero.optiscaler.dlss_nr ? " + DLSS 5" : ""}</span>` : ""}
            ${hero.flags?.ca_disabled ? `<span class="pill pill-success">CA Off</span>` : ""}
            ${hero.save_paths?.length ? `<span class="pill pill-success">${icon("shield")} ${hero.save_paths.length} Save Path${hero.save_paths.length > 1 ? "s" : ""}</span>` : ""}
          </div>
          <div class="hero-actions">
            <button class="btn ${hero.is_running ? "btn-danger" : "btn-play"}" data-hero-play="${hero.id}">${icon(hero.is_running ? "stop" : "play")} ${hero.is_running ? "Stop Game" : "Play Now"}</button>
            <button class="btn btn-secondary" data-hero-mods="${hero.id}">${icon("mods")} Nexus Mods</button>
            <button class="btn btn-secondary" data-hero-backup="${hero.id}">${icon("save")} Backup Saves</button>
            <button class="btn btn-ghost" data-hero-manage="${hero.id}">${icon("sliders")} Tweaks & Info</button>
          </div>
        </div>
        ${hero.cover_url ? `<div class="hero-poster"><img src="${esc(hero.cover_url)}" alt="${esc(hero.title)}" /></div>` : ""}
      </section>
    ` : "";

    const gridHtml = games.length === 0
      ? `<div class="panel" style="text-align:center;padding:34px"><p class="dim">No games match your current search or filter.</p></div>`
      : viewMode === "list"
      ? `<div class="game-list">
          ${games.map((g) => `
            <div class="list-row" data-open="${g.id}">
              <div class="list-thumb">${g.cover_url ? `<img src="${esc(g.cover_url)}" alt="" />` : ""}</div>
              <div style="min-width:0">
                <div style="font-weight:600" class="truncate">${esc(g.title)}</div>
                <div class="muted" style="font-size:11px">${esc(g.engine || "Native")}${g.dlss_info?.version ? ` · DLSS ${esc(g.dlss_info.version)}` : ""}</div>
              </div>
              <div class="dim list-hide-sm">${fmtPlaytime(g.playtime_sec)}</div>
              <div class="muted list-hide-sm">${fmtAgo(g.last_played)}</div>
              <div class="list-hide-sm row-inline" style="gap:4px">
                ${g.optiscaler?.installed ? `<span class="pill pill-accent">Opti</span>` : ""}
                ${g.flags?.ca_disabled ? `<span class="pill pill-success">CA</span>` : ""}
              </div>
              <div class="list-actions">
                <button class="btn btn-sm ${g.is_running ? "btn-danger" : "btn-primary"}" data-play="${g.id}">${icon(g.is_running ? "stop" : "play")}</button>
                <button class="btn btn-sm btn-secondary" data-mods="${g.id}" title="Nexus Mods">${icon("mods")}</button>
                <button class="btn btn-sm btn-ghost" data-fav="${g.id}" title="Favorite">${icon(g.favorite ? "heartFill" : "heart")}</button>
              </div>
            </div>
          `).join("")}
        </div>`
      : `<div class="game-grid size-${cardSize}">
          ${games.map((g, i) => `
            <article class="game-card" data-open="${g.id}" data-accent="${esc(g.accent_color || "#58a6ff")}" style="--card-accent:${esc(g.accent_color || "#58a6ff")};animation-delay:${Math.min(i * 22, 240)}ms">
              <div class="card-art">
                ${g.cover_url
                  ? `<img src="${esc(g.cover_url)}" loading="lazy" alt="${esc(g.title)}" data-fb-init="${esc(initials(g.title))}" data-fb-title="${esc(g.title)}" />`
                  : `<div class="card-placeholder"><strong>${esc(initials(g.title))}</strong><span>${esc(g.title)}</span></div>`}
                <div class="card-sheen"></div>
                <div class="card-badges-top">
                  <div class="card-badges-stack">
                    ${g.is_running ? `<span class="mini-badge running">PLAYING</span>` : ""}
                    ${g.optiscaler?.installed ? `<span class="mini-badge opti">${g.optiscaler.dlss_nr ? "DLSS5" : "OPTI"}</span>` : ""}
                  </div>
                  <button class="card-fav-btn ${g.favorite ? "active" : ""}" data-fav="${g.id}" title="Toggle Favorite">${icon(g.favorite ? "heartFill" : "heart")}</button>
                </div>
                <div class="card-hover-bar">
                  <button class="btn ${g.is_running ? "btn-danger" : "btn-primary"}" data-play="${g.id}">${icon(g.is_running ? "stop" : "play")} ${g.is_running ? "Stop" : "Play"}</button>
                  <button class="btn btn-secondary btn-icon-sq" data-mods="${g.id}" title="Open Nexus Mods page">${icon("mods")}</button>
                  <button class="btn btn-secondary btn-icon-sq" data-backup="${g.id}" title="Backup saves now">${icon("save")}</button>
                </div>
              </div>
              <div class="card-info">
                <div class="card-title">${esc(g.title)}</div>
                <div class="card-sub">
                  <span>${fmtPlaytime(g.playtime_sec)}</span>
                  <span>${esc(g.engine?.replace("Unreal Engine ", "UE") || fmtAgo(g.last_played))}</span>
                </div>
              </div>
            </article>
          `).join("")}
        </div>`;

    host.innerHTML = heroHtml + gridHtml;

    // Safe image fallback (avoids inline JS quote breakage on titles like "Baldur's Gate")
    $$("img[data-fb-title]", host).forEach((im) => {
      im.addEventListener("error", () => {
        const div = document.createElement("div");
        div.className = "card-placeholder";
        div.innerHTML = `<strong>${esc(im.dataset.fbInit || "G")}</strong><span>${esc(im.dataset.fbTitle || "")}</span>`;
        im.replaceWith(div);
      }, { once: true });
    });

    if ($("[data-hero-play]", host)) {
      $("[data-hero-play]", host).onclick = () => togglePlayGame(hero.id);
      $("[data-hero-mods]", host).onclick = () => openMods(hero.id);
      $("[data-hero-backup]", host).onclick = () => quickBackup(hero.id);
      $("[data-hero-manage]", host).onclick = () => openDetail(hero.id, "overview");
    }
    $$("[data-open]", host).forEach((el) => {
      el.addEventListener("click", (e) => {
        if (e.target.closest("button")) return;
        state.heroGameId = el.dataset.open;
        openDetail(el.dataset.open, "overview");
      });
    });
    $$("[data-play]", host).forEach((b) => { b.onclick = (e) => { e.stopPropagation(); togglePlayGame(b.dataset.play); }; });
    $$("[data-mods]", host).forEach((b) => { b.onclick = (e) => { e.stopPropagation(); openMods(b.dataset.mods); }; });
    $$("[data-backup]", host).forEach((b) => { b.onclick = (e) => { e.stopPropagation(); quickBackup(b.dataset.backup); }; });
    // In-place heart toggle (zero flicker!)
    $$("[data-fav]", host).forEach((b) => {
      b.onclick = async (e) => {
        e.stopPropagation();
        const g = getGame(b.dataset.fav);
        if (!g) return;
        const nextFav = !g.favorite;
        const res = await state.api.update_game(g.id, { favorite: nextFav });
        if (res.ok) {
          upsertGame(res.game);
          b.classList.toggle("active", nextFav);
          b.innerHTML = icon(nextFav ? "heartFill" : "heart");
          renderSidebar();
          if (state.view === "favorites") renderLibraryResults();
        }
      };
    });
    bindCardTilt(host);
  }

  async function togglePlayGame(gameId, profileId = "") {
    const g = getGame(gameId);
    if (!g) return;
    if (g.is_running) {
      const res = await state.api.stop_game(gameId);
      if (!res.ok) toast(res.error || "Could not stop game.", "error");
      return;
    }
    const res = await state.api.launch_game(gameId, profileId || "");
    if (!res.ok) toast(res.error || "Launch failed.", "error");
  }

  async function openMods(gameId) {
    const res = await state.api.open_nexus_mods(gameId);
    if (res.ok) toast("Opened Nexus Mods page in your browser", "info");
    else toast(res.error || "Could not open Nexus Mods.", "error");
  }

  async function quickBackup(gameId) {
    const res = await state.api.backup_game_now(gameId, "", true);
    if (res.ok && !res.skipped) toast(`Backed up ${res.backup.file_count} files (${fmtBytes(res.backup.zip_size)})`, "success");
    else if (res.skipped) toast(res.reason || "No save paths configured yet.", "info");
    else toast(res.error || "Backup failed.", "error");
  }

  // ================= TIER LIST & TOP 10 MAKER =================
  function ensureRankingsState() {
    if (!state.rankings.tier_lists?.length) {
      state.rankings.tier_lists = [{
        id: "default_tier",
        title: "My Games Tier List",
        rows: [
          { id: "s", label: "S", color: "#e05a65", items: [] },
          { id: "a", label: "A", color: "#e68a4c", items: [] },
          { id: "b", label: "B", color: "#d9b44a", items: [] },
          { id: "c", label: "C", color: "#5aa87c", items: [] },
          { id: "d", label: "D", color: "#4f8ec9", items: [] },
          { id: "f", label: "F", color: "#7b6ea8", items: [] },
        ],
        updated_at: Date.now() / 1000,
      }];
    }
    if (!state.rankings.top_lists?.length) {
      state.rankings.top_lists = [{ id: "default_top10", title: "All-Time Top 10", limit: 10, items: [], updated_at: Date.now() / 1000 }];
    }
    if (!state.activeTierListId || !state.rankings.tier_lists.some((x) => x.id === state.activeTierListId)) {
      state.activeTierListId = state.rankings.tier_lists[0].id;
    }
    if (!state.activeTopListId || !state.rankings.top_lists.some((x) => x.id === state.activeTopListId)) {
      state.activeTopListId = state.rankings.top_lists[0].id;
    }
  }

  async function persistRankings() {
    await state.api.save_rankings(state.rankings);
  }

  function renderRankingsView(vp) {
    ensureRankingsState();
    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar">
          <h2 class="toolbar-title">Tier List & Top 10 Maker</h2>
          <div class="seg-toggle">
            <button data-rmode="tier" class="${state.rankMode === "tier" ? "active" : ""}">${icon("tierList")} Tier List</button>
            <button data-rmode="top" class="${state.rankMode === "top" ? "active" : ""}">${icon("podium")} Top 10</button>
          </div>
          <div class="toolbar-spacer"></div>
          <button id="rk-custom-add" class="btn btn-secondary btn-sm">${icon("plus")} Custom Entry</button>
          <button id="rk-export-png" class="btn btn-primary btn-sm">${icon("download")} Export PNG</button>
        </div>
        <div id="rk-host"></div>
      </div>
    `;
    $$("[data-rmode]", vp).forEach((b) => {
      b.onclick = () => { state.rankMode = b.dataset.rmode; renderRankingsView(vp); };
    });
    $("#rk-custom-add").onclick = openCustomRankEntryModal;
    $("#rk-export-png").onclick = () => (state.rankMode === "tier" ? exportTierListPng() : exportTopListPng());

    if (state.rankMode === "tier") renderTierListEditor($("#rk-host"));
    else renderTopListEditor($("#rk-host"));
  }

  function openCustomRankEntryModal() {
    let pickedUrl = "";
    openModal(`
      <div class="panel-head">
        <div><h3 class="panel-title">${icon("plus")} Add Custom Game / Entry</h3><p class="panel-desc">Rank classic, console, or non-installed games alongside your local library.</p></div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="field"><label>Game Title</label><input id="ce-title" class="input" placeholder="e.g. Bloodborne, Chrono Trigger" /></div>
      <div class="field mt-2"><label>Cover Image (optional)</label>
        <div class="row-inline">
          <button class="btn btn-sm btn-secondary" id="ce-pick-img">${icon("image")} Choose Local Image</button>
          <span id="ce-img-lbl" class="muted" style="font-size:11.5px">No image selected</span>
        </div>
      </div>
      <div class="row-inline mt-3" style="justify-content:flex-end">
        <button class="btn btn-ghost" onclick="window.__closeModal()">Cancel</button>
        <button class="btn btn-primary" id="ce-save">Add Entry</button>
      </div>
    `);
    $("#ce-pick-img").onclick = async () => {
      const r = await state.api.pick_custom_ranking_image();
      if (!r.cancelled && r.ok) { pickedUrl = r.image_url; $("#ce-img-lbl").textContent = "Image attached ✓"; }
    };
    $("#ce-save").onclick = async () => {
      const title = $("#ce-title").value.trim();
      if (!title) return toast("Enter a title.", "info");
      const entry = { type: "custom", id: uid(), title, image_url: pickedUrl, note: "" };
      if (state.rankMode === "tier") {
        const tl = state.rankings.tier_lists.find((x) => x.id === state.activeTierListId);
        if (tl && tl.rows[0]) tl.rows[0].items.push(entry);
      } else {
        const top = state.rankings.top_lists.find((x) => x.id === state.activeTopListId);
        if (top && top.items.length < (top.limit || 10)) top.items.push(entry);
      }
      await persistRankings();
      closeModal();
      renderRankingsView($("#main-viewport"));
      toast(`Added "${title}"!`, "success");
    };
  }

  function tileHtml(item, sourceZone, sourceIdx) {
    const fbAttr = item.fallback_url ? ` onerror="if(this.dataset.fb){this.src=this.dataset.fb;this.dataset.fb='';}else{this.style.display='none';}" data-fb="${esc(item.fallback_url)}"` : "";
    return `
      <div class="rank-tile" draggable="true" data-rkey="${esc(item.key)}" data-rtype="${item.type}" data-rid="${esc(item.id)}" data-srczone="${esc(sourceZone)}" data-srcidx="${sourceIdx}" title="${esc(item.title)}">
        ${item.image_url
          ? `<img src="${esc(item.image_url)}" alt="${esc(item.title)}" loading="lazy" decoding="async" fetchpriority="low"${fbAttr} />`
          : `<div class="rank-tile-fallback">${esc(item.title.slice(0, 22))}</div>`}
        <div class="rank-tile-cap">${esc(item.title)}</div>
        ${sourceZone !== "pool"
          ? `<button class="rank-tile-del" draggable="false" data-rtiledel="1" title="Move back to pool">×</button>`
          : `<button class="rank-tile-del" draggable="false" data-rpooldel="1" title="Remove from pool">×</button>`}
      </div>
    `;
  }

  function ensureTierPool(tl) {
    if (!Array.isArray(tl.pool)) tl.pool = [];
    return tl.pool;
  }

  function existingRankTitleSet(tl) {
    const used = new Set();
    const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    ensureTierPool(tl).forEach((it) => { const r = resolveRankItem(it); if (r) used.add(norm(r.title)); });
    (tl.rows || []).forEach((row) => row.items.forEach((it) => { const r = resolveRankItem(it); if (r) used.add(norm(r.title)); }));
    return used;
  }

  function openCatalogSearchModal(tl, host) {
    const genres = [
      ["", "Any Genre"], ["action", "Action"], ["adventure", "Adventure"], ["racing", "Racing"],
      ["rpg", "RPG"], ["shooter", "Shooter"], ["horror", "Horror"], ["simulation", "Simulation"],
      ["sports", "Sports"], ["strategy", "Strategy"], ["platformer", "Platformer"], ["fighting", "Fighting"],
      ["souls", "Soulslike"], ["roguelike", "Roguelike"], ["metroidvania", "Metroidvania"],
      ["stealth", "Stealth"], ["survival", "Survival"], ["puzzle", "Puzzle"], ["indie", "Indie"],
    ];
    const rowOpts = `<option value="pool">Unranked Pool</option>` + tl.rows.map((r, i) => `<option value="row:${i}">Row: ${esc(r.label)}</option>`).join("");
    let results = [];
    const selected = new Set();

    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("search")} Add Series, Genre or Year</h3>
          <p class="panel-desc">Search a franchise (e.g. <strong>resident evil</strong>) or genre + year (e.g. <strong>racing 2022</strong>) from Steam &amp; GOG.</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="catalog-search-bar">
        <input id="cat-q" class="input" placeholder="e.g. resident evil, dark souls, racing 2022…" style="flex:1" />
        <select id="cat-genre" class="select">${genres.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select>
        <input id="cat-year" class="input mono" type="number" min="1980" max="2035" placeholder="Year" style="width:86px" />
        <button class="btn btn-sm btn-primary" id="cat-go">${icon("search")} Search</button>
      </div>
      <div id="cat-meta" class="row-inline mt-2" style="justify-content:space-between">
        <span class="muted" style="font-size:11.5px">Results will appear below — pick the ones you want to rank.</span>
        <div class="row-inline" style="gap:6px">
          <button class="btn btn-xs btn-ghost" id="cat-all" disabled>Select All</button>
          <button class="btn btn-xs btn-ghost" id="cat-none" disabled>Clear</button>
        </div>
      </div>
      <div id="cat-list" class="catalog-results-grid mt-2">
        <div class="muted" style="padding:26px;text-align:center;grid-column:1 / -1">Try searching <strong>resident evil</strong>, <strong>halo</strong>, or <strong>racing 2022</strong>.</div>
      </div>
      <div class="row-inline mt-3" style="justify-content:space-between;flex-wrap:wrap;gap:8px">
        <div class="row-inline" style="gap:6px">
          <span class="muted" style="font-size:11.5px">Add to:</span>
          <select id="cat-dest" class="select">${rowOpts}</select>
        </div>
        <div class="row-inline">
          <button class="btn btn-sm btn-ghost" onclick="window.__closeModal()">Cancel</button>
          <button class="btn btn-sm btn-primary" id="cat-add" disabled>${icon("plus")} Add Selected (0)</button>
        </div>
      </div>
    `);

    const updateCount = () => {
      const btn = $("#cat-add");
      if (!btn) return;
      btn.disabled = selected.size === 0;
      btn.innerHTML = `${icon("plus")} Add Selected (${selected.size})`;
    };
    const renderResults = () => {
      const box = $("#cat-list");
      const used = existingRankTitleSet(tl);
      const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
      if (!results.length) {
        box.innerHTML = `<div class="muted" style="padding:26px;text-align:center;grid-column:1 / -1">No matching games found. Try a broader query or clear the year filter.</div>`;
        $("#cat-all").disabled = true;
        $("#cat-none").disabled = true;
        updateCount();
        return;
      }
      box.innerHTML = results.map((it, idx) => {
        const already = used.has(norm(it.title));
        const checked = selected.has(idx);
        const fb = it.fallback_url ? ` onerror="if(this.dataset.fb){this.src=this.dataset.fb;this.dataset.fb='';}else{this.style.display='none';}" data-fb="${esc(it.fallback_url)}"` : "";
        return `
          <label class="cat-item ${checked ? "is-picked" : ""} ${already ? "is-existing" : ""}">
            <input type="checkbox" data-cidx="${idx}" ${checked ? "checked" : ""} />
            <div class="cat-thumb"><img src="${esc(it.image_url)}" alt="" loading="lazy" decoding="async"${fb} /></div>
            <div class="cat-info">
              <strong title="${esc(it.title)}">${esc(it.title)}</strong>
              <span>${esc(it.source)}${it.year ? ` · ${esc(it.year)}` : ""}${already ? " · Added" : ""}</span>
            </div>
          </label>
        `;
      }).join("");
      $$("[data-cidx]", box).forEach((cb) => {
        cb.onchange = () => {
          const i = Number(cb.dataset.cidx);
          if (cb.checked) selected.add(i); else selected.delete(i);
          cb.closest(".cat-item").classList.toggle("is-picked", cb.checked);
          updateCount();
        };
      });
      $("#cat-all").disabled = false;
      $("#cat-none").disabled = false;
      updateCount();
    };
    const doSearch = async () => {
      const q = $("#cat-q").value.trim();
      const g = $("#cat-genre").value;
      const y = $("#cat-year").value.trim();
      const box = $("#cat-list");
      const goBtn = $("#cat-go");
      goBtn.disabled = true;
      box.innerHTML = `<div class="muted" style="padding:26px;text-align:center;grid-column:1 / -1">Searching Steam &amp; GOG…</div>`;
      try {
        const res = await state.api.search_ranking_catalog(q, g, y);
        if (!res || !res.ok) {
          box.innerHTML = `<div class="muted" style="padding:26px;text-align:center;grid-column:1 / -1">${esc(res?.error || "Search failed.")}</div>`;
          return;
        }
        results = res.items || [];
        selected.clear();
        const used = existingRankTitleSet(tl);
        const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
        results.forEach((it, idx) => { if (!used.has(norm(it.title))) selected.add(idx); });
        const meta = $("#cat-meta span");
        if (meta) {
          const parts = [];
          if (res.parsed?.term) parts.push(`"${res.parsed.term}"`);
          if (res.parsed?.genre) parts.push(res.parsed.genre);
          if (res.parsed?.year) parts.push(res.parsed.year);
          meta.textContent = `Found ${results.length} game(s)${parts.length ? ` for ${parts.join(" · ")}` : ""}`;
        }
        renderResults();
      } finally {
        goBtn.disabled = false;
      }
    };

    $("#cat-go").onclick = doSearch;
    $("#cat-q").onkeydown = (e) => { if (e.key === "Enter") doSearch(); };
    $("#cat-year").onkeydown = (e) => { if (e.key === "Enter") doSearch(); };
    $("#cat-all").onclick = () => { results.forEach((_, i) => selected.add(i)); renderResults(); };
    $("#cat-none").onclick = () => { selected.clear(); renderResults(); };
    $("#cat-add").onclick = async () => {
      const dest = $("#cat-dest").value;
      const pool = ensureTierPool(tl);
      const targetArr = dest.startsWith("row:") ? tl.rows[Number(dest.slice(4))].items : pool;
      const used = existingRankTitleSet(tl);
      const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
      let added = 0;
      Array.from(selected).sort((a, b) => a - b).forEach((i) => {
        const it = results[i];
        if (!it || used.has(norm(it.title))) return;
        used.add(norm(it.title));
        targetArr.push({
          type: "custom",
          id: `${it.id || uid()}_${uid().slice(0, 4)}`,
          title: it.title,
          image_url: it.image_url || "",
          fallback_url: it.fallback_url || "",
          note: "",
        });
        added++;
      });
      tl.updated_at = Date.now() / 1000;
      await persistRankings();
      closeModal();
      renderTierListEditor(host);
      toast(`Added ${added} game(s) to ${dest === "pool" ? "Unranked Pool" : "tier row"}!`, "success");
    };
    setTimeout(() => $("#cat-q")?.focus(), 40);
  }

  function openLibraryPickModal(tl, host) {
    const rowOpts = `<option value="pool">Unranked Pool</option>` + tl.rows.map((r, i) => `<option value="row:${i}">Row: ${esc(r.label)}</option>`).join("");
    const usedIds = new Set();
    ensureTierPool(tl).forEach((it) => { if (it.type === "game") usedIds.add(it.id); });
    tl.rows.forEach((r) => r.items.forEach((it) => { if (it.type === "game") usedIds.add(it.id); }));
    const available = state.games.filter((g) => !usedIds.has(g.id));
    const selected = new Set();
    let filterText = "";

    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("grid")} Add from Your Library</h3>
          <p class="panel-desc">Pick only the installed games you want to rank (keeps the Tier List fast and uncluttered).</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="row-inline" style="gap:8px">
        <input id="lp-filter" class="input" placeholder="Filter library by title or genre…" style="flex:1" />
        <button class="btn btn-xs btn-ghost" id="lp-all">Select Shown</button>
        <button class="btn btn-xs btn-ghost" id="lp-none">Clear</button>
      </div>
      <div id="lp-list" class="catalog-results-grid mt-2"></div>
      <div class="row-inline mt-3" style="justify-content:space-between;flex-wrap:wrap;gap:8px">
        <div class="row-inline" style="gap:6px">
          <span class="muted" style="font-size:11.5px">Add to:</span>
          <select id="lp-dest" class="select">${rowOpts}</select>
        </div>
        <div class="row-inline">
          <button class="btn btn-sm btn-ghost" onclick="window.__closeModal()">Cancel</button>
          <button class="btn btn-sm btn-primary" id="lp-add" disabled>${icon("plus")} Add Selected (0)</button>
        </div>
      </div>
    `);

    const getShown = () => {
      const q = filterText.trim().toLowerCase();
      if (!q) return available;
      return available.filter((g) =>
        (g.title || "").toLowerCase().includes(q) ||
        (g.genres || []).some((gn) => gn.toLowerCase().includes(q))
      );
    };
    const updateCount = () => {
      const btn = $("#lp-add");
      btn.disabled = selected.size === 0;
      btn.innerHTML = `${icon("plus")} Add Selected (${selected.size})`;
    };
    const draw = () => {
      const box = $("#lp-list");
      const list = getShown();
      if (!list.length) {
        box.innerHTML = `<div class="muted" style="padding:26px;text-align:center;grid-column:1 / -1">${available.length ? "No games match that filter." : "All library games are already in this Tier List."}</div>`;
        updateCount();
        return;
      }
      box.innerHTML = list.map((g) => {
        const checked = selected.has(g.id);
        return `
          <label class="cat-item ${checked ? "is-picked" : ""}">
            <input type="checkbox" data-lgid="${esc(g.id)}" ${checked ? "checked" : ""} />
            <div class="cat-thumb">${g.cover_url ? `<img src="${esc(g.cover_url)}" alt="" loading="lazy" decoding="async" />` : ""}</div>
            <div class="cat-info">
              <strong title="${esc(g.title)}">${esc(g.title)}</strong>
              <span>${esc((g.genres || []).slice(0, 2).join(", ") || "Library")}</span>
            </div>
          </label>
        `;
      }).join("");
      $$("[data-lgid]", box).forEach((cb) => {
        cb.onchange = () => {
          if (cb.checked) selected.add(cb.dataset.lgid); else selected.delete(cb.dataset.lgid);
          cb.closest(".cat-item").classList.toggle("is-picked", cb.checked);
          updateCount();
        };
      });
      updateCount();
    };
    $("#lp-filter").oninput = (e) => { filterText = e.target.value; draw(); };
    $("#lp-all").onclick = () => { getShown().forEach((g) => selected.add(g.id)); draw(); };
    $("#lp-none").onclick = () => { selected.clear(); draw(); };
    $("#lp-add").onclick = async () => {
      const dest = $("#lp-dest").value;
      const pool = ensureTierPool(tl);
      const targetArr = dest.startsWith("row:") ? tl.rows[Number(dest.slice(4))].items : pool;
      selected.forEach((gid) => targetArr.push({ type: "game", id: gid }));
      tl.updated_at = Date.now() / 1000;
      await persistRankings();
      closeModal();
      renderTierListEditor(host);
      toast(`Added ${selected.size} library game(s)!`, "success");
    };
    draw();
    setTimeout(() => $("#lp-filter")?.focus(), 40);
  }

  function renderTierListEditor(host) {
    const tl = state.rankings.tier_lists.find((x) => x.id === state.activeTierListId);
    const pool = ensureTierPool(tl);
    const q = (state.tierSearch || "").trim().toLowerCase();
    const resolvedPool = pool.map((ref, idx) => ({ ref, idx, item: resolveRankItem(ref) })).filter((x) => x.item);
    const visiblePool = q ? resolvedPool.filter((x) => x.item.title.toLowerCase().includes(q)) : resolvedPool;
    const sizeCls = `tier-size-${state.tierSize || "md"} ${state.tierShowLabels ? "show-tier-labels" : ""}`;

    host.innerHTML = `
      <div class="panel ${sizeCls}">
        <div class="panel-head">
          <div class="row-inline">
            <select id="tl-select" class="select">
              ${state.rankings.tier_lists.map((x) => `<option value="${x.id}" ${x.id === tl.id ? "selected" : ""}>${esc(x.title)}</option>`).join("")}
            </select>
            <input id="tl-title" class="input" value="${esc(tl.title)}" style="width:200px" placeholder="List title" />
            <button class="btn btn-xs btn-secondary" id="tl-new">${icon("plus")} New</button>
            <button class="btn btn-xs btn-ghost" id="tl-add-row">+ Tier Row</button>
          </div>
          <div class="row-inline">
            <div class="seg-toggle" title="Cover Art Size">
              ${[["sm", "S"], ["md", "M"], ["lg", "L"]].map(([k, lbl]) => `<button data-tsize="${k}" class="${state.tierSize === k ? "active" : ""}" style="font-size:11px;font-weight:700;padding:4px 9px">${lbl}</button>`).join("")}
            </div>
            <button class="btn btn-xs ${state.tierShowLabels ? "btn-primary" : "btn-ghost"}" id="tl-labels">Titles</button>
            <button class="btn btn-xs btn-ghost" id="tl-reset">${icon("refresh")} Reset</button>
            ${state.rankings.tier_lists.length > 1 ? `<button class="btn btn-xs btn-danger" id="tl-del">${icon("trash")}</button>` : ""}
          </div>
        </div>

        <div class="tier-board">
          ${tl.rows.map((row, ri) => `
            <div class="tier-row size-${state.tierSize || "md"}">
              <div class="tier-label-box" style="background:${tierGradient(row.color)}">
                <input class="tier-label-input" data-rlbl="${ri}" value="${esc(row.label)}" />
                <span class="tier-count-pill">${row.items.length}</span>
                <div class="tier-color-row">
                  ${TIER_COLORS.slice(0, 6).map((c) => `<button class="tier-color-dot" style="background:${c}" data-rcol="${ri}|${c}" title="Change color"></button>`).join("")}
                </div>
              </div>
              <div class="tier-dropzone" data-zone="row:${ri}">
                ${row.items.map((it, ii) => {
                  const res = resolveRankItem(it);
                  return res ? tileHtml(res, `row:${ri}`, ii) : "";
                }).join("")}
              </div>
              <div class="tier-row-controls">
                <button class="btn btn-xs btn-ghost" data-rup="${ri}" title="Move row up" ${ri === 0 ? "disabled" : ""}>↑</button>
                <button class="btn btn-xs btn-ghost" data-rdown="${ri}" title="Move row down" ${ri === tl.rows.length - 1 ? "disabled" : ""}>↓</button>
                ${tl.rows.length > 1 ? `<button class="btn btn-xs btn-danger" data-rdel="${ri}" title="Delete row">×</button>` : ""}
              </div>
            </div>
          `).join("")}
        </div>
      </div>

      <div class="panel ${sizeCls}">
        <div class="panel-head" style="flex-wrap:wrap;gap:10px">
          <div>
            <h3 class="panel-title" style="font-size:14px">${icon("grid")} Tier List Pool <span class="pill">${resolvedPool.length}</span></h3>
            <p class="panel-desc">Add a game series, genre + year, or selected library games — library covers aren't dumped here by default so scrolling stays silky-smooth.</p>
          </div>
          <div class="row-inline" style="flex-wrap:wrap;gap:6px">
            <button class="btn btn-sm btn-primary" id="tl-search-catalog">${icon("search")} Search Series / Genre</button>
            <button class="btn btn-sm btn-secondary" id="tl-add-lib">${icon("plus")} From Library</button>
            ${resolvedPool.length ? `<button class="btn btn-xs btn-ghost" id="tl-clear-pool">${icon("trash")} Clear Pool</button>` : ""}
            ${resolvedPool.length > 8 ? `<div class="search-inline">${icon("search")}<input id="tl-search" class="input" type="text" placeholder="Filter pool…" value="${esc(state.tierSearch)}" style="width:150px" /></div>` : ""}
          </div>
        </div>
        <div class="unranked-pool" data-zone="pool">
          ${visiblePool.length
            ? visiblePool.map((x) => tileHtml(x.item, "pool", x.idx)).join("")
            : `<div class="pool-empty-state">
                <p class="muted" style="margin:0 0 10px">${resolvedPool.length && q ? "No games in pool match that filter." : "Your Tier List pool is empty and lag-free! Add a franchise (like <strong>resident evil</strong>), a genre + year (like <strong>racing 2022</strong>), or pick games from your library."}</p>
                <div class="row-inline" style="justify-content:center;gap:8px">
                  <button class="btn btn-sm btn-primary" id="tl-empty-catalog">${icon("search")} Search Series / Genre</button>
                  <button class="btn btn-sm btn-secondary" id="tl-empty-lib">${icon("grid")} Pick from Library</button>
                </div>
              </div>`}
        </div>
      </div>
    `;

    $("#tl-search-catalog").onclick = () => openCatalogSearchModal(tl, host);
    $("#tl-add-lib").onclick = () => openLibraryPickModal(tl, host);
    if ($("#tl-empty-catalog")) $("#tl-empty-catalog").onclick = () => openCatalogSearchModal(tl, host);
    if ($("#tl-empty-lib")) $("#tl-empty-lib").onclick = () => openLibraryPickModal(tl, host);
    if ($("#tl-clear-pool")) $("#tl-clear-pool").onclick = async () => {
      tl.pool = [];
      state.tierSearch = "";
      tl.updated_at = Date.now() / 1000;
      await persistRankings();
      renderTierListEditor(host);
    };

    $$("[data-tsize]", host).forEach((b) => { b.onclick = () => { state.tierSize = b.dataset.tsize; renderTierListEditor(host); }; });
    $("#tl-labels").onclick = () => { state.tierShowLabels = !state.tierShowLabels; renderTierListEditor(host); };
    if ($("#tl-search")) $("#tl-search").oninput = (e) => {
      const val = e.target.value;
      const pos = e.target.selectionStart;
      clearTimeout(state._tlSearchTimer);
      const run = () => {
        state.tierSearch = val;
        renderTierListEditor(host);
        const inp = $("#tl-search");
        if (inp) { inp.focus(); inp.setSelectionRange(pos, pos); }
      };
      if (!val) run(); else state._tlSearchTimer = setTimeout(run, 110);
    };

    $("#tl-select").onchange = (e) => { state.activeTierListId = e.target.value; state.tierSearch = ""; renderTierListEditor(host); };
    $("#tl-title").onchange = async (e) => { tl.title = e.target.value.trim() || "Tier List"; await persistRankings(); renderTierListEditor(host); };
    $("#tl-new").onclick = async () => {
      const n = { id: uid(), title: `Tier List #${state.rankings.tier_lists.length + 1}`, rows: TIER_COLORS.slice(0, 6).map((c, i) => ({ id: uid(), label: ["S", "A", "B", "C", "D", "F"][i], color: c, items: [] })), pool: [], updated_at: Date.now() / 1000 };
      state.rankings.tier_lists.push(n);
      state.activeTierListId = n.id;
      state.tierSearch = "";
      await persistRankings();
      renderTierListEditor(host);
    };
    $("#tl-add-row").onclick = async () => {
      tl.rows.push({ id: uid(), label: "New", color: TIER_COLORS[tl.rows.length % TIER_COLORS.length], items: [] });
      await persistRankings();
      renderTierListEditor(host);
    };
    $("#tl-reset").onclick = async () => {
      const p = ensureTierPool(tl);
      tl.rows.forEach((r) => { p.push(...r.items); r.items = []; });
      await persistRankings();
      renderTierListEditor(host);
    };
    if ($("#tl-del")) $("#tl-del").onclick = async () => {
      state.rankings.tier_lists = state.rankings.tier_lists.filter((x) => x.id !== tl.id);
      state.activeTierListId = state.rankings.tier_lists[0].id;
      await persistRankings();
      renderTierListEditor(host);
    };

    $$("[data-rlbl]", host).forEach((inp) => { inp.onchange = async () => { tl.rows[Number(inp.dataset.rlbl)].label = inp.value.trim() || "?"; await persistRankings(); }; });
    $$("[data-rcol]", host).forEach((btn) => { btn.onclick = async () => { const [ri, c] = btn.dataset.rcol.split("|"); tl.rows[Number(ri)].color = c; await persistRankings(); renderTierListEditor(host); }; });
    $$("[data-rup]", host).forEach((b) => { b.onclick = async () => { const i = Number(b.dataset.rup); [tl.rows[i - 1], tl.rows[i]] = [tl.rows[i], tl.rows[i - 1]]; await persistRankings(); renderTierListEditor(host); }; });
    $$("[data-rdown]", host).forEach((b) => { b.onclick = async () => { const i = Number(b.dataset.rdown); [tl.rows[i + 1], tl.rows[i]] = [tl.rows[i], tl.rows[i + 1]]; await persistRankings(); renderTierListEditor(host); }; });
    $$("[data-rdel]", host).forEach((b) => { b.onclick = async () => { const [rem] = tl.rows.splice(Number(b.dataset.rdel), 1); if (rem && rem.items) ensureTierPool(tl).push(...rem.items); await persistRankings(); renderTierListEditor(host); }; });

    // Move ranked tile back to pool
    $$("[data-rtiledel]", host).forEach((btn) => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const tile = btn.closest(".rank-tile");
        const zone = tile.dataset.srczone;
        const idx = Number(tile.dataset.srcidx);
        if (zone.startsWith("row:")) {
          const [removed] = tl.rows[Number(zone.slice(4))].items.splice(idx, 1);
          if (removed) ensureTierPool(tl).push(removed);
          await persistRankings();
          renderTierListEditor(host);
        }
      };
    });
    // Remove tile from pool
    $$("[data-rpooldel]", host).forEach((btn) => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const tile = btn.closest(".rank-tile");
        const idx = Number(tile.dataset.srcidx);
        ensureTierPool(tl).splice(idx, 1);
        await persistRankings();
        renderTierListEditor(host);
      };
    });

    // Drag & Drop handlers
    $$(".rank-tile", host).forEach((tile) => {
      tile.addEventListener("dragstart", (e) => {
        state.rankDrag = { type: tile.dataset.rtype, id: tile.dataset.rid, srcZone: tile.dataset.srczone, srcIdx: Number(tile.dataset.srcidx) };
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", tile.dataset.rkey);
      });
    });

    $$("[data-zone]", host).forEach((dz) => {
      dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("drag-over"); });
      dz.addEventListener("dragleave", () => dz.classList.remove("drag-over"));
      dz.addEventListener("drop", async (e) => {
        e.preventDefault();
        dz.classList.remove("drag-over");
        const drag = state.rankDrag;
        state.rankDrag = null;
        if (!drag) return;
        const targetZone = dz.dataset.zone;
        if (targetZone === drag.srcZone) return;

        let movedRef = { type: drag.type, id: drag.id };
        if (drag.srcZone.startsWith("row:")) {
          const sr = tl.rows[Number(drag.srcZone.slice(4))];
          const [removed] = sr.items.splice(drag.srcIdx, 1);
          if (removed) movedRef = removed;
        } else if (drag.srcZone === "pool") {
          const [removed] = ensureTierPool(tl).splice(drag.srcIdx, 1);
          if (removed) movedRef = removed;
        }
        if (targetZone.startsWith("row:")) {
          tl.rows[Number(targetZone.slice(4))].items.push(movedRef);
        } else if (targetZone === "pool") {
          ensureTierPool(tl).push(movedRef);
        }
        tl.updated_at = Date.now() / 1000;
        await persistRankings();
        renderTierListEditor(host);
      });
    });
  }

  function renderTopListEditor(host) {
    const top = state.rankings.top_lists.find((x) => x.id === state.activeTopListId);
    const limit = top.limit || 10;
    const usedIds = new Set(top.items.filter((i) => i.type === "game").map((i) => i.id));
    const available = state.games.filter((g) => !usedIds.has(g.id));

    const podiumItems = [0, 1, 2].map((idx) => ({ idx, item: top.items[idx] ? resolveRankItem(top.items[idx]) : null }));
    const restIndices = [];
    for (let i = 3; i < limit; i++) restIndices.push(i);

    host.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <div class="row-inline">
            <select id="tp-select" class="select">
              ${state.rankings.top_lists.map((x) => `<option value="${x.id}" ${x.id === top.id ? "selected" : ""}>${esc(x.title)}</option>`).join("")}
            </select>
            <input id="tp-title" class="input" value="${esc(top.title)}" style="width:210px" />
            <select id="tp-limit" class="select">
              ${[5, 10, 15, 25].map((n) => `<option value="${n}" ${limit === n ? "selected" : ""}>Top ${n}</option>`).join("")}
            </select>
            <button class="btn btn-xs btn-secondary" id="tp-new">${icon("plus")} New List</button>
          </div>
          <div class="row-inline">
            <button class="btn btn-xs btn-ghost" id="tp-clear">${icon("refresh")} Clear</button>
            ${state.rankings.top_lists.length > 1 ? `<button class="btn btn-xs btn-danger" id="tp-del">${icon("trash")}</button>` : ""}
          </div>
        </div>

        <div class="podium-grid">
          ${podiumItems.map(({ idx, item }) => `
            <div class="podium-card rank-${idx + 1}" draggable="${!!item}" data-tslot="${idx}">
              <div class="podium-poster">
                ${item?.image_url ? `<img src="${esc(item.image_url)}" alt="" />` : `<div class="rank-tile-fallback" style="font-size:11px">${item ? esc(item.title) : `Drop #${idx + 1}`}</div>`}
              </div>
              <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:5px">
                <div class="row-inline" style="justify-content:space-between">
                  <span class="podium-num">#${idx + 1}</span>
                  ${item ? `<button class="btn btn-xs btn-ghost" data-tdel="${idx}">×</button>` : ""}
                </div>
                ${item ? `
                  <strong class="truncate" style="font-size:14px">${esc(item.title)}</strong>
                  <input class="input" style="font-size:11.5px;padding:4px 7px" data-tnote="${idx}" placeholder="Short verdict / why it's #${idx + 1}…" value="${esc(item.note || "")}" />
                ` : `<span class="muted" style="font-size:11.5px">Click a game below or drag here to claim #${idx + 1}.</span>`}
              </div>
            </div>
          `).join("")}
        </div>

        <div>
          ${restIndices.map((idx) => {
            const it = top.items[idx] ? resolveRankItem(top.items[idx]) : null;
            return `<div class="top-list-row" draggable="${!!it}" data-tslot="${idx}">
              <div class="top-rank-num">#${idx + 1}</div>
              <div class="top-row-art">${it?.image_url ? `<img src="${esc(it.image_url)}" alt="" />` : ""}</div>
              <div style="min-width:0">${it ? `<strong class="truncate" style="display:block">${esc(it.title)}</strong><span class="muted" style="font-size:11px">${it.playtime_sec ? fmtPlaytime(it.playtime_sec) : "Custom entry"}</span>` : `<span class="muted">Empty slot</span>`}</div>
              <div>${it ? `<input class="input" style="width:100%;font-size:11.5px;padding:5px 8px" data-tnote="${idx}" placeholder="Add a short note…" value="${esc(it.note || "")}" />` : ""}</div>
              <div class="row-inline" style="gap:4px">
                ${it ? `<button class="btn btn-xs btn-ghost" data-tup="${idx}" ${idx === 0 ? "disabled" : ""}>↑</button><button class="btn btn-xs btn-ghost" data-tdown="${idx}" ${idx >= top.items.length - 1 ? "disabled" : ""}>↓</button><button class="btn btn-xs btn-danger" data-tdel="${idx}">×</button>` : ""}
              </div>
            </div>`;
          }).join("")}
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><h3 class="panel-title" style="font-size:14px">${icon("plus")} Add Games from Library (${available.length} available)</h3></div>
        <div class="row-inline">
          ${available.length ? available.map((g) => `<button class="filter-chip" data-tadd="${g.id}">+ ${esc(g.title)}</button>`).join("") : `<span class="muted">All library games are in this list! Use <strong>Custom Entry</strong> above to add more.</span>`}
        </div>
      </div>
    `;

    $("#tp-select").onchange = (e) => { state.activeTopListId = e.target.value; renderTopListEditor(host); };
    $("#tp-title").onchange = async (e) => { top.title = e.target.value.trim() || "Top 10"; await persistRankings(); renderTopListEditor(host); };
    $("#tp-limit").onchange = async (e) => { top.limit = Number(e.target.value); await persistRankings(); renderTopListEditor(host); };
    $("#tp-new").onclick = async () => {
      const n = { id: uid(), title: `Top 10 #${state.rankings.top_lists.length + 1}`, limit: 10, items: [], updated_at: Date.now() / 1000 };
      state.rankings.top_lists.push(n);
      state.activeTopListId = n.id;
      await persistRankings();
      renderTopListEditor(host);
    };
    $("#tp-clear").onclick = async () => { top.items = []; await persistRankings(); renderTopListEditor(host); };
    if ($("#tp-del")) $("#tp-del").onclick = async () => {
      state.rankings.top_lists = state.rankings.top_lists.filter((x) => x.id !== top.id);
      state.activeTopListId = state.rankings.top_lists[0].id;
      await persistRankings();
      renderTopListEditor(host);
    };
    $$("[data-tadd]", host).forEach((b) => {
      b.onclick = async () => {
        if (top.items.length >= limit) return toast(`List is full (Top ${limit}). Increase limit or remove an entry.`, "info");
        top.items.push({ type: "game", id: b.dataset.tadd, note: "" });
        await persistRankings();
        renderTopListEditor(host);
      };
    });
    $$("[data-tnote]", host).forEach((inp) => {
      inp.onchange = async () => {
        const i = Number(inp.dataset.tnote);
        if (top.items[i]) { top.items[i].note = inp.value; await persistRankings(); }
      };
    });
    $$("[data-tdel]", host).forEach((b) => { b.onclick = async () => { top.items.splice(Number(b.dataset.tdel), 1); await persistRankings(); renderTopListEditor(host); }; });
    $$("[data-tup]", host).forEach((b) => { b.onclick = async () => { const i = Number(b.dataset.tup); [top.items[i - 1], top.items[i]] = [top.items[i], top.items[i - 1]]; await persistRankings(); renderTopListEditor(host); }; });
    $$("[data-tdown]", host).forEach((b) => { b.onclick = async () => { const i = Number(b.dataset.tdown); [top.items[i + 1], top.items[i]] = [top.items[i], top.items[i + 1]]; await persistRankings(); renderTopListEditor(host); }; });

    // Drag to swap ranks
    $$("[data-tslot]", host).forEach((slot) => {
      const idx = Number(slot.dataset.tslot);
      slot.addEventListener("dragstart", (e) => {
        if (!top.items[idx]) { e.preventDefault(); return; }
        state.rankDrag = { topIdx: idx };
      });
      slot.addEventListener("dragover", (e) => { e.preventDefault(); slot.classList.add("drag-over"); });
      slot.addEventListener("dragleave", () => slot.classList.remove("drag-over"));
      slot.addEventListener("drop", async (e) => {
        e.preventDefault();
        slot.classList.remove("drag-over");
        if (!state.rankDrag || state.rankDrag.topIdx === undefined) return;
        const from = state.rankDrag.topIdx;
        state.rankDrag = null;
        if (from === idx) return;
        const [moved] = top.items.splice(from, 1);
        top.items.splice(Math.min(idx, top.items.length), 0, moved);
        await persistRankings();
        renderTopListEditor(host);
      });
    });
  }

  // ---- High-Res Same-Origin Canvas PNG Exporters ----
  function loadImg(url) {
    return new Promise((resolve) => {
      if (!url) return resolve(null);
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => resolve(null);
      im.src = url;
    });
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  async function exportTierListPng() {
    const tl = state.rankings.tier_lists.find((x) => x.id === state.activeTierListId);
    const th = getThemeMeta(state.settings.theme);
    const W = 1800, pad = 48, labelW = 156, tileW = 136, tileH = 198, gap = 14, rowPad = 16;
    const maxCols = Math.floor((W - pad * 2 - labelW - rowPad * 2) / (tileW + gap));
    const rowHeights = tl.rows.map((r) => {
      const lines = Math.max(1, Math.ceil(r.items.length / Math.max(1, maxCols)));
      return Math.max(tileH + rowPad * 2, lines * (tileH + gap) - gap + rowPad * 2);
    });
    const H = 128 + rowHeights.reduce((a, b) => a + b + 10, 0) + 54;
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d");

    ctx.fillStyle = th.bg; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = th.text; ctx.font = "700 40px 'Segoe UI', sans-serif";
    ctx.fillText(tl.title, pad, 74);
    ctx.fillStyle = th.accent; ctx.font = "600 16px 'Segoe UI', sans-serif";
    ctx.fillText("KESTREL LAUNCHER", W - pad - 208, 68);

    let y = 114;
    for (let ri = 0; ri < tl.rows.length; ri++) {
      const row = tl.rows[ri];
      const rh = rowHeights[ri];
      roundRectPath(ctx, pad, y, W - pad * 2, rh, 14);
      ctx.fillStyle = th.surface; ctx.fill();
      ctx.save();
      roundRectPath(ctx, pad, y, labelW, rh, 14);
      const gr = ctx.createLinearGradient(pad, y, pad + labelW, y + rh);
      gr.addColorStop(0, row.color);
      gr.addColorStop(1, row.color + "cc");
      ctx.fillStyle = gr; ctx.fill();
      ctx.restore();
      ctx.fillStyle = "#ffffff"; ctx.font = "800 44px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(row.label, pad + labelW / 2, y + rh / 2);
      ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";

      for (let ii = 0; ii < row.items.length; ii++) {
        const res = resolveRankItem(row.items[ii]);
        if (!res) continue;
        const col = ii % maxCols, ln = Math.floor(ii / maxCols);
        const tx = pad + labelW + rowPad + col * (tileW + gap);
        const ty = y + rowPad + ln * (tileH + gap);
        const img = await loadImg(res.image_url);
        ctx.save();
        roundRectPath(ctx, tx, ty, tileW, tileH, 8);
        ctx.clip();
        if (img) ctx.drawImage(img, tx, ty, tileW, tileH);
        else {
          ctx.fillStyle = th.bg; ctx.fillRect(tx, ty, tileW, tileH);
          ctx.fillStyle = th.text; ctx.font = "700 13px 'Segoe UI', sans-serif";
          ctx.fillText(res.title.slice(0, 12), tx + 8, ty + tileH / 2);
        }
        ctx.restore();
      }
      y += rh + 10;
    }

    const r = await state.api.save_png_export(c.toDataURL("image/png"), `${tl.title}.png`);
    if (!r.cancelled) toast(r.ok ? `Exported PNG to ${r.path}` : r.error, r.ok ? "success" : "error");
  }

  async function exportTopListPng() {
    const top = state.rankings.top_lists.find((x) => x.id === state.activeTopListId);
    const th = getThemeMeta(state.settings.theme);
    const items = top.items.slice(0, top.limit || 10).map(resolveRankItem).filter(Boolean);
    const W = 1600, pad = 52;
    const restCount = Math.max(0, items.length - 3);
    const H = 140 + 270 + Math.ceil(restCount / 2) * 114 + 54;
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d");

    ctx.fillStyle = th.bg; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = th.text; ctx.font = "700 44px 'Segoe UI', sans-serif";
    ctx.fillText(top.title, pad, 78);
    ctx.fillStyle = th.accent; ctx.font = "600 16px 'Segoe UI', sans-serif";
    ctx.fillText(`TOP ${top.limit || 10} · KESTREL`, W - pad - 220, 72);

    // Podium #1-#3
    const cardW = (W - pad * 2 - 36) / 3;
    const medals = ["#d9aa38", "#9aa5b5", "#c47e4e"];
    for (let i = 0; i < Math.min(3, items.length); i++) {
      const it = items[i];
      const cx = pad + i * (cardW + 18), cy = 122;
      roundRectPath(ctx, cx, cy, cardW, 232, 16);
      ctx.fillStyle = th.surface; ctx.fill();
      ctx.strokeStyle = medals[i]; ctx.lineWidth = 2.5; ctx.stroke();
      const img = await loadImg(it.image_url);
      ctx.save(); roundRectPath(ctx, cx + 18, cy + 18, 132, 196, 10); ctx.clip();
      if (img) ctx.drawImage(img, cx + 18, cy + 18, 132, 196);
      else { ctx.fillStyle = th.bg; ctx.fillRect(cx + 18, cy + 18, 132, 196); }
      ctx.restore();
      ctx.fillStyle = medals[i]; ctx.font = "800 42px 'Segoe UI', sans-serif";
      ctx.fillText(`#${i + 1}`, cx + 168, cy + 62);
      ctx.fillStyle = th.text; ctx.font = "700 22px 'Segoe UI', sans-serif";
      ctx.fillText(it.title.slice(0, 22), cx + 168, cy + 102);
      ctx.fillStyle = th.accent; ctx.font = "500 15px 'Segoe UI', sans-serif";
      if (it.note) ctx.fillText(it.note.slice(0, 30), cx + 168, cy + 134);
    }

    // Rest #4+
    const colW = (W - pad * 2 - 18) / 2;
    for (let i = 3; i < items.length; i++) {
      const it = items[i];
      const rIdx = i - 3;
      const cx = pad + (rIdx % 2) * (colW + 18);
      const cy = 390 + Math.floor(rIdx / 2) * 114;
      roundRectPath(ctx, cx, cy, colW, 96, 12);
      ctx.fillStyle = th.surface; ctx.fill();
      ctx.fillStyle = th.accent; ctx.font = "800 28px 'Segoe UI', sans-serif";
      ctx.fillText(`#${i + 1}`, cx + 20, cy + 58);
      const img = await loadImg(it.image_url);
      ctx.save(); roundRectPath(ctx, cx + 92, cy + 10, 52, 76, 6); ctx.clip();
      if (img) ctx.drawImage(img, cx + 92, cy + 10, 52, 76);
      else { ctx.fillStyle = th.bg; ctx.fillRect(cx + 92, cy + 10, 52, 76); }
      ctx.restore();
      ctx.fillStyle = th.text; ctx.font = "700 20px 'Segoe UI', sans-serif";
      ctx.fillText(it.title.slice(0, 34), cx + 162, cy + 44);
      if (it.note) {
        ctx.fillStyle = th.accent; ctx.font = "500 14px 'Segoe UI', sans-serif";
        ctx.fillText(it.note.slice(0, 48), cx + 162, cy + 70);
      }
    }

    const r = await state.api.save_png_export(c.toDataURL("image/png"), `${top.title}.png`);
    if (!r.cancelled) toast(r.ok ? `Exported PNG to ${r.path}` : r.error, r.ok ? "success" : "error");
  }

  // ================= GLOBAL BACKUPS, CLOUD SYNC & PUBLIC DOCS VIEW =================
  async function renderBackupsView(vp, tok = state.mainToken) {
    vp.innerHTML = `<div class="view-enter"><p class="dim">Loading backups, cloud sync & scanning Public Documents…</p></div>`;
    const [boot, pubSaves, cloud] = await Promise.all([
      state.api.get_bootstrap(),
      state.api.browse_public_saves(),
      state.api.get_cloud_sync_status(),
    ]);
    if (tok !== state.mainToken) return;
    state.backupStats = boot.backup_stats;
    state.games = boot.games;
    state.settings = boot.settings || state.settings;
    state.collections = boot.collections || state.collections;
    state.collectionColors = boot.collection_colors || state.collectionColors;
    state.rankings = boot.rankings || state.rankings;
    state.dlssVault = boot.dlss_vault || state.dlssVault;
    const trackedCount = state.games.filter((g) => g.save_paths?.length).length;
    const cc = cloud.config || {};
    const prov = cloud.provider || "folder";
    const gd = cloud.gdrive || {};
    const rem = cloud.remote_manifest || null;
    const detected = cloud.detected_folders || [];
    const snaps = cloud.snapshots || [];

    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar">
          <h2 class="toolbar-title">Save Backups &amp; Cloud Sync</h2>
          <div class="toolbar-spacer"></div>
          <button id="btn-backup-all" class="btn btn-primary btn-sm">${icon("shield")} Backup All Games</button>
        </div>
        <div class="stat-grid">
          <div class="stat-card"><div class="stat-label">Total Snapshots</div><div class="stat-value">${state.backupStats.total_count}</div><div class="stat-sub">SHA-256 deduplicated ZIPs</div></div>
          <div class="stat-card"><div class="stat-label">Backup Storage</div><div class="stat-value">${fmtBytes(state.backupStats.total_bytes)}</div><div class="stat-sub">Stored locally in data/backups</div></div>
          <div class="stat-card"><div class="stat-label">Protected Games</div><div class="stat-value">${trackedCount} / ${state.games.length}</div><div class="stat-sub">With active save paths</div></div>
          <div class="stat-card"><div class="stat-label">Public Documents Saves</div><div class="stat-value">${pubSaves.length}</div><div class="stat-sub">Found in C:\\Users\\Public\\Documents</div></div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("cloud")} Cloud Sync (Google Drive, OneDrive &amp; More)</h3>
              <p class="panel-desc">Syncs your library, play history, save backups, achievements/trophies, covers &amp; rankings in one SHA-256 verified bundle.</p>
            </div>
            <div class="cloud-provider-tabs">
              <button type="button" class="cloud-provider-btn ${prov === "folder" ? "active" : ""}" data-cprov="folder">${icon("folder")} Cloud Folder</button>
              <button type="button" class="cloud-provider-btn ${prov === "gdrive" ? "active" : ""}" data-cprov="gdrive">${icon("cloud")} Google Drive API</button>
            </div>
          </div>

          ${prov === "folder" ? `
            <div class="field">
              <label>Synced Drive Folder (Zero Setup — Google Drive for Desktop, OneDrive, Dropbox, Nextcloud)</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <input id="cs-folder" class="input mono" readonly value="${esc(cc.folder_path || "")}" placeholder="Pick a cloud-synced folder (e.g. G:\\My Drive or OneDrive)" />
                <button class="btn btn-sm btn-secondary" id="cs-pick-folder">${icon("folder")} Browse</button>
                ${cc.folder_path ? `<button class="btn btn-sm btn-ghost" id="cs-open-folder">${icon("external")} Open</button>` : ""}
              </div>
              ${detected.length ? `
                <div class="cloud-drive-chips">
                  ${detected.map((d) => `<button type="button" class="cloud-drive-chip ${(cc.folder_path || "").toLowerCase() === d.path.toLowerCase() ? "active" : ""}" data-cdrive="${esc(d.path)}">${icon("cloud")} <strong>${esc(d.label)}</strong> <span class="muted mono" style="font-size:10.5px">${esc(d.path)}</span></button>`).join("")}
                </div>
              ` : `<p class="muted mt-1" style="font-size:11.5px">No desktop cloud folders auto-detected. Install Google Drive for Desktop or click Browse above.</p>`}
            </div>
          ` : `
            <div class="notice notice-info mb-2">${icon("info")}<div>Direct Google Drive API uses OAuth 2.0 PKCE with least-privilege <code>drive.file</code> scope (Kestrel only accesses its own <code>Kestrel Launcher Sync</code> folder). Paste your Google Cloud Desktop OAuth Client ID or import <code>client_secret.json</code>.</div></div>
            <div class="field-grid">
              <div class="field"><label>Google OAuth Client ID</label><input id="cs-gd-cid" class="input mono" placeholder="xxxxx.apps.googleusercontent.com" value="${esc(cc.gdrive_client_id || "")}" /></div>
              <div class="field"><label>Client Secret (Optional for Desktop)</label><input id="cs-gd-sec" type="password" class="input mono" placeholder="Optional" value="${esc(cc.gdrive_client_secret || "")}" /></div>
            </div>
            <div class="row-inline mt-2">
              ${gd.connected
                ? `<span class="pill pill-success">${icon("check")} Connected${gd.email ? `: ${esc(gd.email)}` : ""}</span><button class="btn btn-xs btn-danger" id="cs-gd-out">Sign Out</button>`
                : `<button class="btn btn-sm btn-primary" id="cs-gd-in">${icon("cloud")} Sign in with Google</button><button class="btn btn-sm btn-secondary" id="cs-gd-json">${icon("upload")} Load client_secret.json</button>`}
            </div>
          `}

          <div class="field-grid mt-3">
            <label class="switch"><input type="checkbox" id="cs-inc-saves" ${cc.include_saves !== false ? "checked" : ""} /><span class="switch-track"></span><span>Save game backups</span></label>
            <label class="switch"><input type="checkbox" id="cs-inc-ach" ${cc.include_achievements !== false ? "checked" : ""} /><span class="switch-track"></span><span>Achievements &amp; trophies</span></label>
            <label class="switch"><input type="checkbox" id="cs-inc-cov" ${cc.include_covers !== false ? "checked" : ""} /><span class="switch-track"></span><span>Cover &amp; hero artwork</span></label>
            <label class="switch"><input type="checkbox" id="cs-inc-rnk" ${cc.include_rankings !== false ? "checked" : ""} /><span class="switch-track"></span><span>Tier lists &amp; Top 10</span></label>
            <label class="switch"><input type="checkbox" id="cs-inc-dlss" ${cc.include_dlss_vault ? "checked" : ""} /><span class="switch-track"></span><span>Include DLSS Vault DLLs (larger)</span></label>
            <label class="switch"><input type="checkbox" id="cs-auto" ${cc.auto_sync ? "checked" : ""} /><span class="switch-track"></span><span>Auto-sync after exiting a game</span></label>
          </div>

          <div class="cloud-status-strip">
            <div style="font-size:12px">
              <strong>Last sync:</strong> ${cc.last_sync_at ? `${fmtAgo(cc.last_sync_at)} (${esc((cc.last_sync_dir || "").toUpperCase())})` : "Never"}
              ${rem ? ` · <span class="muted">Cloud: ${rem.game_count || 0} games · ${rem.backup_count || 0} saves · ${fmtBytes(rem.bundle_size || 0)} (${fmtAgo(rem.updated_at)})</span>` : ""}
            </div>
            <div class="row-inline">
              <button class="btn btn-sm btn-primary" id="cs-smart">${icon("refresh")} Smart Sync</button>
              <button class="btn btn-sm btn-secondary" id="cs-push">${icon("upload")} Push to Cloud</button>
              <button class="btn btn-sm btn-secondary" id="cs-pull">${icon("download")} Pull from Cloud</button>
            </div>
          </div>

          ${snaps.length ? `
            <div class="mt-2">
              <span class="muted" style="font-size:11px;font-weight:600;text-transform:uppercase">Local Pre-Pull Safety Snapshots (${snaps.length})</span>
              <div class="row-inline mt-1">
                ${snaps.slice(0, 4).map((sn) => `<button type="button" class="btn btn-xs btn-ghost" data-csnap="${esc(sn.path)}" title="Restore ${esc(sn.name)}">${icon("restore")} ${esc(sn.name)} (${fmtBytes(sn.size_bytes)})</button>`).join("")}
              </div>
            </div>
          ` : ""}
        </div>

        <div class="panel">
          <div class="panel-head"><div><h3 class="panel-title">${icon("shield")} Games Backup Status</h3><p class="panel-desc">Click Manage to configure paths, view snapshots, or restore saves.</p></div></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Game</th><th>Save Paths</th><th>Snapshots</th><th>Size</th><th>Auto</th><th></th></tr></thead>
            <tbody>
              ${state.games.length ? state.games.map((g) => {
                const bs = state.backupStats.by_game?.[g.id] || { count: 0, bytes: 0 };
                return `<tr>
                  <td><strong>${esc(g.title)}</strong></td>
                  <td>${g.save_paths?.length ? `<span class="pill pill-success">${g.save_paths.length} active</span>` : `<span class="pill pill-warning">None set</span>`}</td>
                  <td>${bs.count}</td><td class="muted">${fmtBytes(bs.bytes)}</td>
                  <td>${g.auto_backup ? `<span class="pill pill-accent">ON</span>` : `<span class="pill">OFF</span>`}</td>
                  <td style="text-align:right"><button class="btn btn-xs btn-secondary" data-gbak="${g.id}">Backup</button> <button class="btn btn-xs btn-ghost" data-gsaves="${g.id}">Manage</button></td>
                </tr>`;
              }).join("") : `<tr><td colspan="6" class="muted">Add games first to manage save backups.</td></tr>`}
            </tbody>
          </table></div>
        </div>
        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("folder")} C:\\Users\\Public\\Documents Save Explorer</h3><p class="panel-desc">Detected DRM-free / emulator save directories (CODEX, RUNE, FLT, TENOKE, GOG, Ubisoft, etc.).</p></div>
            <button class="btn btn-sm btn-ghost" id="open-pub-docs">${icon("external")} Open Folder</button>
          </div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Relative Path</th><th>Files</th><th>Size</th><th>Last Modified</th><th></th></tr></thead>
            <tbody>
              ${pubSaves.length ? pubSaves.map((s) => `<tr>
                <td class="mono truncate" title="${esc(s.path)}">${esc(s.rel_path)}</td>
                <td>${s.file_count}</td><td class="muted">${fmtBytes(s.size_bytes)}</td><td class="muted">${fmtAgo(s.newest_mtime)}</td>
                <td style="text-align:right"><button class="btn btn-xs btn-ghost" data-openpath="${esc(s.path)}">${icon("folder")}</button></td>
              </tr>`).join("") : `<tr><td colspan="5" class="muted">No save directories detected inside Users\\Public\\Documents.</td></tr>`}
            </tbody>
          </table></div>
        </div>
      </div>
    `;
    const reloadCloud = () => renderBackupsView(vp, tok);
    $$("[data-cprov]", vp).forEach((b) => { b.onclick = async () => { await state.api.update_cloud_sync_config({ provider: b.dataset.cprov }); reloadCloud(); }; });
    $$("[data-cdrive]", vp).forEach((b) => { b.onclick = async () => { await state.api.update_cloud_sync_config({ provider: "folder", folder_path: b.dataset.cdrive }); toast(`Selected ${b.dataset.cdrive}`, "success"); reloadCloud(); }; });
    if ($("#cs-pick-folder")) $("#cs-pick-folder").onclick = async () => { const r = await state.api.pick_cloud_folder(); if (!r.cancelled && r.ok) { toast("Cloud sync folder saved!", "success"); reloadCloud(); } };
    if ($("#cs-open-folder")) $("#cs-open-folder").onclick = () => state.api.open_cloud_folder();
    if ($("#cs-gd-json")) $("#cs-gd-json").onclick = async () => { const r = await state.api.cloud_gdrive_pick_secrets(); if (!r.cancelled && r.ok) { toast("Loaded Google OAuth credentials!", "success"); reloadCloud(); } else if (!r.cancelled) toast(r.error, "error"); };
    if ($("#cs-gd-in")) $("#cs-gd-in").onclick = async () => {
      const cid = $("#cs-gd-cid").value.trim();
      const csec = $("#cs-gd-sec").value.trim();
      if (!cid) return toast("Enter your Google OAuth Client ID first.", "error");
      $("#cs-gd-in").disabled = true;
      $("#cs-gd-in").innerHTML = `${icon("refresh")} Waiting for browser…`;
      const r = await state.api.cloud_gdrive_sign_in(cid, csec);
      if (r.ok) { toast(`Connected to Google Drive${r.email ? ` (${r.email})` : ""}!`, "success"); reloadCloud(); }
      else { toast(r.error || "Sign-in failed.", "error", 5000); reloadCloud(); }
    };
    if ($("#cs-gd-out")) $("#cs-gd-out").onclick = async () => { await state.api.cloud_gdrive_sign_out(); toast("Signed out of Google Drive.", "info"); reloadCloud(); };

    const bindCloudChk = (id, key) => { const el = $(id); if (el) el.onchange = async () => { await state.api.update_cloud_sync_config({ [key]: el.checked }); toast("Sync option saved", "success", 1200); }; };
    bindCloudChk("#cs-inc-saves", "include_saves");
    bindCloudChk("#cs-inc-ach", "include_achievements");
    bindCloudChk("#cs-inc-cov", "include_covers");
    bindCloudChk("#cs-inc-rnk", "include_rankings");
    bindCloudChk("#cs-inc-dlss", "include_dlss_vault");
    bindCloudChk("#cs-auto", "auto_sync");

    const runCloudOp = async (btnId, fn, label) => {
      const b = $(btnId);
      if (!b) return;
      b.disabled = true;
      const oldHtml = b.innerHTML;
      b.innerHTML = `${icon("refresh")} ${label}…`;
      let r;
      try {
        r = await fn();
      } catch (err) {
        r = { ok: false, error: String(err?.message || err) };
      } finally {
        b.disabled = false;
        b.innerHTML = oldHtml;
      }
      if (!r.ok) return toast(r.error || `${label} failed.`, "error", 5000);
      if (r.action === "noop") toast(r.message || "Already up to date!", "info");
      else if (r.action === "pull") {
        toast(`Pulled ${r.restored_files} files (${r.games} games) from cloud! Safety snapshot saved.`, "success", 4500);
        await reloadCloud();
        applyTheme(state.settings.theme);
        renderSidebar();
        return;
      } else {
        toast(`Pushed ${r.manifest?.file_count || 0} files (${fmtBytes(r.manifest?.bundle_size || 0)}) to cloud!`, "success", 4000);
      }
      reloadCloud();
    };
    $("#cs-smart").onclick = () => runCloudOp("#cs-smart", () => state.api.cloud_sync_smart(), "Syncing");
    $("#cs-push").onclick = () => runCloudOp("#cs-push", () => state.api.cloud_sync_push(), "Pushing");
    $("#cs-pull").onclick = () => runCloudOp("#cs-pull", () => state.api.cloud_sync_pull(), "Pulling");
    $$("[data-csnap]", vp).forEach((b) => {
      b.onclick = async () => {
        const r = await state.api.cloud_restore_snapshot(b.dataset.csnap);
        if (!r.ok) return toast(r.error || "Restore failed.", "error");
        toast(`Restored snapshot (${r.restored_files} files)!`, "success");
        await reloadCloud();
        applyTheme(state.settings.theme);
        renderSidebar();
      };
    });

    $("#btn-backup-all").onclick = async () => { const res = await state.api.backup_all_games(); toast(`Created ${res.created} backup(s) (${res.skipped} unchanged).`, "success"); reloadCloud(); };
    $("#open-pub-docs").onclick = () => state.api.open_in_explorer("C:\\Users\\Public\\Documents");
    $$("[data-gbak]", vp).forEach((b) => { b.onclick = async () => { await quickBackup(b.dataset.gbak); reloadCloud(); }; });
    $$("[data-gsaves]", vp).forEach((b) => { b.onclick = () => openDetail(b.dataset.gsaves, "saves"); });
    $$("[data-openpath]", vp).forEach((b) => { b.onclick = () => state.api.open_in_explorer(b.dataset.openpath); });
  }

  // ================= PLAYSTATION-STYLE TROPHY CASE VIEW =================
  async function renderTrophiesView(vp, tok = state.mainToken) {
    const prof = await state.api.get_trophy_profile();
    if (tok !== state.mainToken) return;
    const lv = prof.level || { level: 1, points: 0, current_xp: 0, next_xp: 60, progress_pct: 0, tier: "bronze" };
    state.trophyLevel = lv;
    const badgeEl = $("#badge-trophy-lvl");
    if (badgeEl) badgeEl.textContent = `Lv.${lv.level}`;
    const ec = prof.earned_counts || { platinum: 0, gold: 0, silver: 0, bronze: 0 };

    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar">
          <h2 class="toolbar-title">Trophy Case</h2>
          <div class="toolbar-spacer"></div>
          <button class="btn btn-sm btn-primary" id="tr-sync-all">${icon("refresh")} Sync All from Steam</button>
        </div>

        <section class="trophy-hero">
          <div class="trophy-hero-inner">
            <div class="trophy-level-block">
              <div class="trophy-crest">
                ${trophyIcon(lv.tier)}
                <span>${esc(lv.tier)}</span>
              </div>
              <div>
                <div class="trophy-lvl-num">Level ${lv.level}</div>
                <div class="trophy-lvl-sub">${lv.points.toLocaleString()} Trophy Pts · ${prof.total_earned} / ${prof.total_possible} earned (${prof.completion_pct}%)</div>
                <div class="trophy-xp-track"><div class="trophy-xp-fill" style="width:${lv.progress_pct}%"></div></div>
                <div class="trophy-lvl-sub" style="font-size:10.5px;margin-top:4px">${lv.current_xp} / ${lv.next_xp} pts to Level ${lv.level + 1}</div>
              </div>
            </div>
            <div class="trophy-grade-counts">
              <div class="tg-counter">${trophyIcon("platinum")}<div><strong>${ec.platinum}</strong><span>Platinum</span></div></div>
              <div class="tg-counter">${trophyIcon("gold")}<div><strong>${ec.gold}</strong><span>Gold</span></div></div>
              <div class="tg-counter">${trophyIcon("silver")}<div><strong>${ec.silver}</strong><span>Silver</span></div></div>
              <div class="tg-counter">${trophyIcon("bronze")}<div><strong>${ec.bronze}</strong><span>Bronze</span></div></div>
            </div>
          </div>
        </section>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("trophy")} Games with Trophies (${prof.games.length})</h3><p class="panel-desc">Click any game to inspect its trophy list, earn its Platinum, or sync from Steam.</p></div>
          </div>
          ${prof.games.length ? `
            <div class="trophy-case-grid">
              ${prof.games.map((g) => `
                <div class="trophy-game-card ${g.platinum_earned ? "is-plat" : ""}" data-topen="${g.id}">
                  <div class="trophy-game-cover">${g.cover_url ? `<img src="${esc(g.cover_url)}" alt="" loading="lazy" decoding="async" />` : `<div class="card-placeholder" style="padding:4px"><strong style="font-size:16px">${esc(initials(g.title))}</strong></div>`}</div>
                  <div class="trophy-game-info">
                    <div>
                      <div class="row-inline" style="justify-content:space-between;flex-wrap:nowrap;gap:6px">
                        <strong class="truncate" style="font-size:13.5px">${esc(g.title)}</strong>
                        ${g.platinum_earned ? `<span class="grade-badge platinum">${trophyIcon("platinum")} PLAT</span>` : `<span class="muted mono" style="font-size:11px">${g.percent}%</span>`}
                      </div>
                      <div class="progress-bar mt-1"><div class="progress-fill" style="width:${g.percent}%${g.platinum_earned ? ";background:#9ad0ff" : ""}"></div></div>
                    </div>
                    <div class="trophy-mini-row">
                      <span>${trophyIcon("platinum")} ${g.earned_counts.platinum}</span>
                      <span>${trophyIcon("gold")} ${g.earned_counts.gold}/${g.total_counts.gold}</span>
                      <span>${trophyIcon("silver")} ${g.earned_counts.silver}/${g.total_counts.silver}</span>
                      <span>${trophyIcon("bronze")} ${g.earned_counts.bronze}/${g.total_counts.bronze}</span>
                    </div>
                    <div class="muted" style="font-size:10.5px">${g.unlocked} / ${g.total} trophies · ${g.earned_points} pts</div>
                  </div>
                </div>
              `).join("")}
            </div>
          ` : `<div class="notice notice-info">${icon("info")}<div>No trophies synced yet. Click <strong>Sync All from Steam</strong> above (or open any game → <strong>Trophies</strong>) to pull titles, descriptions, icons, and global rarity automatically.</div></div>`}
        </div>

        ${prof.recent?.length ? `
          <div class="panel mt-2">
            <div class="panel-head"><h3 class="panel-title">${icon("clock")} Recently Earned Trophies</h3></div>
            <div class="ach-grid">
              ${prof.recent.map((r) => `
                <div class="ach-card unlocked clickable grade-${r.grade}" data-topen="${r.game_id}">
                  <div class="ach-grade-pip">${trophyIcon(r.grade)}</div>
                  <div class="ach-info" style="min-width:0;flex:1">
                    <strong class="truncate">${esc(r.name)}</strong>
                    <span class="truncate" style="display:block">${esc(r.game_title)} · +${r.points} pts · ${fmtAgo(r.unlocked_at)}</span>
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        ` : ""}
      </div>
    `;

    $("#tr-sync-all").onclick = async () => {
      const r = await state.api.sync_all_trophies();
      toast(r.queued ? `Syncing trophy lists from Steam for ${r.queued} game(s)…` : "No games in library yet.", "info");
    };
    $$("[data-topen]", vp).forEach((el) => { el.onclick = () => openDetail(el.dataset.topen, "achievements"); });
  }

  // ================= STATS & PLAY HISTORY VIEW =================
  async function renderStatsView(vp, tok = state.mainToken) {
    const a = await state.api.get_analytics();
    if (tok !== state.mainToken) return;
    const maxBar = Math.max(1, ...a.week_bars.map((b) => b.seconds));
    const maxHm = Math.max(1, ...a.heatmap.map((h) => h.seconds));
    const maxTop = Math.max(1, ...(a.top_games.map((g) => g.playtime_sec)));
    const hmCols = [];
    for (let c = 0; c < 12; c++) hmCols.push(a.heatmap.slice(c * 7, c * 7 + 7));

    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar"><h2 class="toolbar-title">Stats & Play History</h2><div class="toolbar-spacer"></div><span class="pill pill-accent">${a.total_games} Games Tracked</span></div>
        <div class="stat-grid">
          <div class="stat-card"><div class="stat-label">Total Playtime</div><div class="stat-value">${fmtPlaytime(a.total_playtime_sec)}</div><div class="stat-sub">Across ${a.total_games} games</div></div>
          <div class="stat-card"><div class="stat-label">Sessions Played</div><div class="stat-value">${a.total_sessions}</div><div class="stat-sub">Avg ${fmtPlaytime(a.avg_session_sec)} / session</div></div>
          <div class="stat-card"><div class="stat-label">Longest Session</div><div class="stat-value">${fmtPlaytime(a.longest_session_sec)}</div><div class="stat-sub">Personal record</div></div>
          <div class="stat-card"><div class="stat-label">Save Backups</div><div class="stat-value">${a.backup_stats.total_count}</div><div class="stat-sub">${fmtBytes(a.backup_stats.total_bytes)} protected</div></div>
        </div>
        <div class="two-col">
          <div class="panel">
            <div class="panel-head"><h3 class="panel-title">${icon("chart")} Last 7 Days</h3></div>
            <div class="bar-chart">
              ${a.week_bars.map((b) => `<div class="bar-col" title="${b.date}: ${fmtPlaytime(b.seconds)}"><div class="bar-val">${b.seconds ? fmtPlaytime(b.seconds) : ""}</div><div class="bar-track"><div class="bar-fill" style="height:${Math.round((b.seconds / maxBar) * 100)}%"></div></div><div class="bar-label">${b.label}</div></div>`).join("")}
            </div>
          </div>
          <div class="panel">
            <div class="panel-head"><h3 class="panel-title">${icon("flame")} 12-Week Activity Heatmap</h3></div>
            <div class="heatmap-grid">${hmCols.map((col) => `<div class="hm-col">${col.map((cell) => {
              const r = cell.seconds / maxHm;
              const lvl = cell.seconds === 0 ? "" : r < 0.25 ? "hm-l1" : r < 0.55 ? "hm-l2" : r < 0.8 ? "hm-l3" : "hm-l4";
              return `<div class="hm-cell ${lvl}" title="${cell.date}: ${fmtPlaytime(cell.seconds)}"></div>`;
            }).join("")}</div>`).join("")}</div>
          </div>
        </div>
        <div class="two-col mt-2">
          <div class="panel">
            <div class="panel-head"><h3 class="panel-title">${icon("clock")} Most Played Games</h3></div>
            ${a.top_games.length ? a.top_games.map((g) => `<div style="margin-bottom:10px;cursor:pointer" data-topgame="${g.id}"><div class="row-inline" style="justify-content:space-between;margin-bottom:4px"><strong style="font-size:12.5px">${esc(g.title)}</strong><span class="muted">${fmtPlaytime(g.playtime_sec)} · ${g.play_count} runs</span></div><div class="progress-bar"><div class="progress-fill" style="width:${Math.max(2, Math.round((g.playtime_sec / maxTop) * 100))}%;background:${esc(g.accent_color || "var(--accent)")}"></div></div></div>`).join("") : `<p class="muted">Play a game to populate your leaderboard.</p>`}
          </div>
          <div class="panel">
            <div class="panel-head"><h3 class="panel-title">${icon("restore")} Recent Play History</h3></div>
            <div style="max-height:260px;overflow-y:auto">${a.recent_sessions.length ? a.recent_sessions.map((s) => `<div class="pop-item" style="justify-content:space-between;cursor:default"><div><div style="font-weight:600">${esc(s.game_title)}</div><div class="muted" style="font-size:11px">${fmtDate(s.started_at)}</div></div><div class="row-inline" style="gap:6px">${s.backup_post ? `<span class="pill pill-success">Saved</span>` : ""}<span class="pill pill-accent">${fmtPlaytime(s.duration_sec)}</span></div></div>`).join("") : `<p class="muted">No completed sessions recorded yet.</p>`}</div>
          </div>
        </div>
      </div>
    `;
    $$("[data-topgame]", vp).forEach((el) => { el.onclick = () => openDetail(el.dataset.topgame, "overview"); });
  }

  // ================= VAULT & SAFETY CENTER VIEW =================
  async function renderVaultView(vp, tok = state.mainToken) {
    const [boot, safety] = await Promise.all([state.api.get_bootstrap(), state.api.get_safety_center()]);
    if (tok !== state.mainToken) return;
    state.dlssVault = boot.dlss_vault;
    state.optiPackages = boot.optiscaler_packages;
    state.settings = boot.settings;

    vp.innerHTML = `
      <div class="view-enter">
        <div class="editorial-banner">
          <div class="editorial-banner-img" style="background-image:url('assets/kestrel_banner.png')"></div>
          <div class="editorial-banner-scrim"></div>
          <div class="editorial-banner-content">
            <h2>DLSS Vault & OptiScaler Hub</h2>
            <p>Download the latest official OptiScaler releases from GitHub, manage versioned NGX DLLs, and inspect your rollback safety center.</p>
          </div>
        </div>

        <div class="opti-release-card">
          <div class="opti-release-head">
            <div>
              <strong style="font-size:13.5px;display:flex;align-items:center;gap:7px">${icon("download")} Latest OptiScaler from GitHub</strong>
              <div class="opti-release-meta" id="v-opti-rel-meta">${state.optiReleases?.latest ? `Latest: <strong>${esc(state.optiReleases.latest.tag)}</strong> · ${esc(state.optiReleases.latest.published_at)} · ${state.optiReleases.latest.size_mb} MB (${esc(state.optiReleases.latest.asset_name)})` : "Check GitHub for the newest official optiscaler/OptiScaler release (.7z / .zip)."}</div>
            </div>
            <div class="row-inline">
              <label class="switch" style="font-size:11.5px"><input type="checkbox" id="v-opti-pre" ${state.optiIncludePre ? "checked" : ""} /><span class="switch-track"></span><span>Include Nightly/Pre</span></label>
              <button class="btn btn-sm btn-secondary" id="v-opti-check">${icon("refresh")} Check Latest</button>
              ${state.optiReleases?.latest ? (state.optiReleases.latest.downloaded ? `<span class="pill pill-success">Downloaded</span>` : `<button class="btn btn-sm btn-primary" id="v-opti-dl">${icon("download")} Download ${esc(state.optiReleases.latest.tag)}</button>`) : ""}
            </div>
          </div>
          ${state.optiReleases?.has_7z === false ? `<div class="notice notice-warn mt-2">${icon("alert")}<div>7-Zip was not found on this PC. Install 7-Zip from 7-zip.org to extract official <code>.7z</code> OptiScaler releases.</div></div>` : ""}
          ${state.optiReleases?.latest?.notes ? `<div class="opti-release-notes">${esc(state.optiReleases.latest.notes)}</div>` : ""}
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("sparkles")} OptiScaler (+ DLSS 5 Neural Rendering) Source</h3><p class="panel-desc">Provide your downloaded OptiScaler / OptiScaler_DLSSNR folder or .zip once, then install/remove per game.</p></div>
            <div class="row-inline">
              <button class="btn btn-sm btn-secondary" id="v-opti-zip">${icon("upload")} Select .zip</button>
              <button class="btn btn-sm btn-secondary" id="v-opti-dir">${icon("folder")} Select Folder</button>
            </div>
          </div>
          <div class="field-grid">
            <div class="field"><label>Default OptiScaler Package</label><input class="input mono" readonly value="${esc(state.settings.optiscaler_source_path || "Not configured")}" /></div>
            <div class="field"><label>Separate DLSS 5 Neural Rendering DLL (optional)</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <input class="input mono" readonly value="${esc(state.settings.dlss_nr_source_path || "None (use bundled DLL)")}" />
                <button class="btn btn-sm btn-secondary" id="v-pick-nr">Browse</button>
              </div>
            </div>
          </div>
          ${state.optiPackages.length ? `<div class="mt-2 row-inline">${state.optiPackages.map((p) => `<span class="pill ${p.path === state.settings.optiscaler_source_path ? "pill-accent" : ""}">${esc(p.name)}${p.has_dlss_nr ? " · DLSS5" : ""}</span>`).join("")}</div>` : ""}
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("layers")} Local DLSS DLL Vault</h3><p class="panel-desc">Import your downloaded <code>nvngx_dlss*.dll</code> or Streamline DLLs.</p></div>
            <div class="row-inline">
              <button class="btn btn-sm btn-primary" id="v-dll-file">${icon("plus")} Import DLL / Zip</button>
              <button class="btn btn-sm btn-secondary" id="v-dll-dir">${icon("folder")} Import Folder</button>
            </div>
          </div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>DLL</th><th>Role</th><th>Version</th><th>Generation</th><th>Size</th><th></th></tr></thead>
            <tbody>
              ${state.dlssVault.length ? state.dlssVault.map((d) => `<tr><td class="mono"><strong>${esc(d.name)}</strong></td><td class="dim">${esc(d.label)}</td><td class="mono">${esc(d.file_version || "—")}</td><td><span class="pill pill-accent">${esc(d.generation)}</span></td><td class="muted">${d.size_mb} MB</td><td style="text-align:right"><button class="btn btn-xs btn-danger" data-vdel="${d.id}">${icon("trash")}</button></td></tr>`).join("") : `<tr><td colspan="6" class="muted">Your DLL Vault is empty.</td></tr>`}
            </tbody>
          </table></div>
        </div>

        <div class="panel">
          <div class="panel-head"><div><h3 class="panel-title">${icon("shield")} Modification Safety Center</h3><p class="panel-desc">Original DLLs, OptiScaler overrides, Engine.ini, and config files are backed up inside <code>.antigravity_backup/</code>.</p></div></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Game</th><th>Category</th><th>Files</th><th>Size</th><th></th></tr></thead>
            <tbody>
              ${safety.length ? safety.map((s) => `<tr><td><strong>${esc(s.game_title)}</strong></td><td><span class="pill">${esc(s.category)}</span></td><td>${s.file_count}</td><td class="muted">${fmtBytes(s.size_bytes)}</td><td style="text-align:right"><button class="btn btn-xs btn-ghost" data-sopen="${esc(s.path)}">${icon("folder")} Open</button></td></tr>`).join("") : `<tr><td colspan="5" class="muted">No modification backups recorded yet.</td></tr>`}
            </tbody>
          </table></div>
        </div>
      </div>
    `;
    $("#v-opti-zip").onclick = async () => { const r = await state.api.inspect_optiscaler("", "file"); if (!r.cancelled) { toast(r.ok ? `Loaded ${r.name}` : r.error, r.ok ? "success" : "error"); renderVaultView(vp); } };
    $("#v-opti-dir").onclick = async () => { const r = await state.api.inspect_optiscaler("", "folder"); if (!r.cancelled) { toast(r.ok ? `Loaded ${r.name}` : r.error, r.ok ? "success" : "error"); renderVaultView(vp); } };
    if ($("#v-opti-pre")) $("#v-opti-pre").onchange = (e) => { state.optiIncludePre = e.target.checked; };
    if ($("#v-opti-check")) $("#v-opti-check").onclick = async () => {
      $("#v-opti-check").disabled = true;
      $("#v-opti-check").innerHTML = `${icon("refresh")} Checking…`;
      const r = await state.api.get_optiscaler_releases(true, !!state.optiIncludePre);
      state.optiReleases = r;
      toast(r.ok && r.latest ? `Latest OptiScaler: ${r.latest.tag} (${r.latest.size_mb} MB)` : (r.error || "No releases found."), r.ok ? "success" : "error");
      renderVaultView(vp, tok);
    };
    if ($("#v-opti-dl")) $("#v-opti-dl").onclick = async () => {
      const lat = state.optiReleases?.latest;
      if (!lat) return;
      $("#v-opti-dl").disabled = true;
      $("#v-opti-dl").innerHTML = `${icon("refresh")} Downloading…`;
      const r = await state.api.download_optiscaler_release(lat.tag, lat.asset_name, lat.download_url, lat.size_bytes || 0);
      if (r.ok) {
        toast(`Downloaded OptiScaler ${lat.tag} (${r.size_mb} MB) and set as default!`, "success");
        state.optiReleases = await state.api.get_optiscaler_releases(false, !!state.optiIncludePre);
      } else {
        toast(r.error || "Download failed.", "error", 5000);
      }
      renderVaultView(vp, tok);
    };
    $("#v-pick-nr").onclick = async () => { const p = await state.api.pick_file("Select nvngx_dlssnr.dll", ["DLL files (*.dll)", "All files (*.*)"]); if (p) { await state.api.update_settings({ dlss_nr_source_path: p }); toast("Saved DLSS 5 NR path.", "success"); renderVaultView(vp); } };
    $("#v-dll-file").onclick = async () => { const r = await state.api.import_dlss_vault("", "file"); if (!r.cancelled) { toast(r.ok ? `Imported ${r.added?.length || 0} DLL(s).` : r.error, r.ok ? "success" : "error"); renderVaultView(vp); } };
    $("#v-dll-dir").onclick = async () => { const r = await state.api.import_dlss_vault("", "folder"); if (!r.cancelled) { toast(r.ok ? `Imported ${r.added?.length || 0} DLL(s).` : r.error, r.ok ? "success" : "error"); renderVaultView(vp); } };
    $$("[data-vdel]", vp).forEach((b) => { b.onclick = async () => { await state.api.remove_dlss_vault(b.dataset.vdel); renderVaultView(vp); }; });
    $$("[data-sopen]", vp).forEach((b) => { b.onclick = () => state.api.open_in_explorer(b.dataset.sopen); });
  }

  // ================= SETTINGS VIEW (10 Themes: 5 Dark + 5 Light!) =================
  async function renderSettingsView(vp, tok = state.mainToken) {
    const s = state.settings;
    const hw = state.hardware || (await state.api.get_hardware(false));
    if (tok !== state.mainToken) return;
    state.hardware = hw;

    const themeCards = (grp) => THEMES.filter((t) => t.group === grp).map((t) => `
      <button class="theme-card ${s.theme === t.id ? "active" : ""}" data-set-theme="${t.id}">
        <div class="theme-preview" style="background:${t.grad || t.bg}">
          <div class="theme-preview-top">
            <span class="theme-preview-dot" style="background:${t.accent}"></span>
            <span class="theme-preview-bar" style="background:${t.surface}"></span>
          </div>
          <div style="display:flex;gap:4px">
            <span style="height:10px;width:45%;border-radius:3px;background:${t.surface}"></span>
            <span style="height:10px;width:30%;border-radius:3px;background:${t.accent}"></span>
          </div>
        </div>
        <strong>${esc(t.name)}</strong>
        <span>${esc(t.desc)}</span>
      </button>
    `).join("");

    const mediaFolders = Array.isArray(s.media_folders) ? s.media_folders : [];
    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar">
          <h2 class="toolbar-title">Settings &amp; Personalization</h2>
          <div class="toolbar-spacer"></div>
          <button class="btn btn-xs btn-secondary" id="btn-rerun-ob">${icon("sparkles")} Setup Wizard</button>
          ${runtimePillHtml(true)}
          <span class="pill pill-accent mono">v${esc(state.appVersion)}</span>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("sliders")} Interface Mode &amp; Language</h3>
              <p class="panel-desc">Choose between a calm, streamlined launcher or the full modding &amp; tuning workstation, and switch English / فارسی (RTL).</p>
            </div>
            <div class="row-inline" style="gap:10px">
              <select id="set-lang" class="select" style="width:170px;height:30px;font-size:12px" data-no-i18n>
                <option value="en" ${(s.language || "en") === "en" ? "selected" : ""}>English (LTR)</option>
                <option value="fa" ${s.language === "fa" ? "selected" : ""}>فارسی (Persian — RTL)</option>
              </select>
              <div class="mode-switch" id="set-mode-switch">
                <button data-set-uimode="simple" class="${(s.ui_mode || "detailed") === "simple" ? "active" : ""}">Simple</button>
                <button data-set-uimode="detailed" class="${(s.ui_mode || "detailed") !== "simple" ? "active" : ""}">Detailed</button>
              </div>
            </div>
          </div>
          <div class="field-grid">
            <div class="notice notice-info" style="margin:0">${icon("info")}<div><strong>Simple Mode:</strong> Library, Favorites, Trophies, Tier Lists &amp; Captures — clean cards and zero technical clutter.</div></div>
            <div class="notice notice-info" style="margin:0">${icon("cpu")}<div><strong>Detailed Mode:</strong> Adds OptiScaler &amp; DLSS 5, DLSS Swapper, Ultra+ Unreal Engine tweaker, Post-FX configs, Backups &amp; Stats.</div></div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head"><h3 class="panel-title">${icon("palette")} Dark Themes</h3></div>
          <div class="theme-grid">${themeCards("dark")}</div>
          <div class="panel-head mt-3"><h3 class="panel-title">${icon("sparkles")} Light Themes</h3></div>
          <div class="theme-grid">${themeCards("light")}</div>

          <div class="field-grid mt-3">
            <div class="field"><label>Custom Accent Color Override</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <input id="set-accent" type="color" value="${/^#[0-9a-f]{6}$/i.test(s.custom_accent || "") ? esc(s.custom_accent) : getThemeMeta(s.theme).accent}" style="width:42px;height:34px;border:1px solid var(--border);border-radius:var(--radius-xs);background:var(--bg-elev);cursor:pointer;padding:2px" />
                <input id="set-accent-hex" class="input mono" placeholder="Theme default" value="${esc(s.custom_accent || "")}" />
                <button class="btn btn-xs btn-ghost" id="set-accent-reset">Reset</button>
              </div>
            </div>
            <div class="field"><label>UI Scale</label>
              <select id="set-uiscale" class="select">
                <option value="90" ${Number(s.ui_scale || 100) === 90 ? "selected" : ""}>90% — Compact</option>
                <option value="100" ${Number(s.ui_scale || 100) === 100 ? "selected" : ""}>100% — Default</option>
                <option value="110" ${Number(s.ui_scale || 100) === 110 ? "selected" : ""}>110% — Comfortable</option>
                <option value="120" ${Number(s.ui_scale || 100) === 120 ? "selected" : ""}>120% — Large</option>
              </select>
            </div>
            <div class="field"><label>Corner Roundness</label>
              <select id="set-roundness" class="select">
                <option value="sharp" ${s.roundness === "sharp" ? "selected" : ""}>Sharp</option>
                <option value="balanced" ${(s.roundness || "balanced") === "balanced" ? "selected" : ""}>Balanced</option>
                <option value="rounded" ${s.roundness === "rounded" ? "selected" : ""}>Rounded</option>
              </select>
            </div>
            <div class="field"><label>Animations / Motion</label>
              <select id="set-motion" class="select">
                <option value="full" ${s.motion === "full" ? "selected" : ""}>Full Smooth Animations</option>
                <option value="reduced" ${s.motion === "reduced" ? "selected" : ""}>Reduced Motion</option>
                <option value="instant" ${s.motion === "instant" ? "selected" : ""}>Instant (Zero Transition)</option>
              </select>
            </div>
            <div class="field"><label>Poster Card Size</label>
              <select id="set-cardsize" class="select">
                <option value="compact" ${s.card_size === "compact" ? "selected" : ""}>Compact</option>
                <option value="medium" ${s.card_size === "medium" ? "selected" : ""}>Medium</option>
                <option value="large" ${s.card_size === "large" ? "selected" : ""}>Large</option>
              </select>
            </div>
            <div class="field"><label>Startup View</label>
              <select id="set-startup" class="select">
                <option value="library" ${(s.startup_view || "library") === "library" ? "selected" : ""}>Main Library</option>
                <option value="favorites" ${s.startup_view === "favorites" ? "selected" : ""}>Favorites</option>
                <option value="trophies" ${s.startup_view === "trophies" ? "selected" : ""}>Trophies</option>
                <option value="rankings" ${s.startup_view === "rankings" ? "selected" : ""}>Tier List & Top 10</option>
                <option value="backups" ${s.startup_view === "backups" ? "selected" : ""}>Backups & Saves</option>
                <option value="stats" ${s.startup_view === "stats" ? "selected" : ""}>Stats & History</option>
                <option value="perf" ${s.startup_view === "perf" ? "selected" : ""}>Can I Run It?</option>
              </select>
            </div>
          </div>

          <div class="field-grid mt-3">
            <label class="switch"><input type="checkbox" id="set-adaptive" ${s.adaptive_accent ? "checked" : ""} /><span class="switch-track"></span><span>Adaptive cover ambient glow</span></label>
            <label class="switch"><input type="checkbox" id="set-smoothscroll" ${s.smooth_scroll !== false ? "checked" : ""} /><span class="switch-track"></span><span>High-Hz smooth wheel scrolling</span></label>
            <label class="switch"><input type="checkbox" id="set-showhero" ${s.show_hero !== false ? "checked" : ""} /><span class="switch-track"></span><span>Show featured hero banner</span></label>
            <label class="switch"><input type="checkbox" id="set-badges" ${s.show_card_badges !== false ? "checked" : ""} /><span class="switch-track"></span><span>Show status badges on cards</span></label>
            <label class="switch"><input type="checkbox" id="set-playtime" ${s.show_card_playtime !== false ? "checked" : ""} /><span class="switch-track"></span><span>Show playtime on cards</span></label>
            <label class="switch"><input type="checkbox" id="set-keepsb" ${s.keep_sidebar_in_detail !== false ? "checked" : ""} /><span class="switch-track"></span><span>Keep sidebar visible in game details</span></label>
            <label class="switch"><input type="checkbox" id="set-tpop" ${s.trophy_popups !== false ? "checked" : ""} /><span class="switch-track"></span><span>PS5-style trophy unlock pop-ups</span></label>
            <label class="switch"><input type="checkbox" id="set-tsnd" ${s.trophy_sound !== false ? "checked" : ""} /><span class="switch-track"></span><span>Trophy unlock chime sound</span></label>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head"><h3 class="panel-title">${icon("shield")} Automatic Save Backups & Launch Behavior</h3></div>
          <div class="field-grid">
            <label class="switch"><input type="checkbox" id="set-prebak" ${s.auto_backup_on_launch ? "checked" : ""} /><span class="switch-track"></span><span>Auto-backup saves before launch</span></label>
            <label class="switch"><input type="checkbox" id="set-postbak" ${s.auto_backup_on_exit ? "checked" : ""} /><span class="switch-track"></span><span>Auto-backup saves after exit</span></label>
            <label class="switch"><input type="checkbox" id="set-minlaunch" ${s.minimize_on_launch ? "checked" : ""} /><span class="switch-track"></span><span>Minimize launcher while playing</span></label>
            <label class="switch"><input type="checkbox" id="set-restoreexit" ${s.restore_on_exit ? "checked" : ""} /><span class="switch-track"></span><span>Restore launcher when game exits</span></label>
            <div class="field"><label>Keep Last N Unpinned Backups</label><input id="set-ret" type="number" min="1" max="100" class="input" value="${s.backup_retention ?? 15}" /></div>
            <div class="field"><label>Break Reminder (minutes, 0 = off)</label><input id="set-break" type="number" min="0" max="480" class="input" value="${s.break_reminder_minutes ?? 0}" /></div>
            <div class="field"><label>When Closing Window</label>
              <select id="set-close-action" class="select">
                <option value="ask" ${(s.close_action || "ask") === "ask" ? "selected" : ""}>Ask every time</option>
                <option value="tray" ${s.close_action === "tray" ? "selected" : ""}>Minimize to hidden taskbar tray</option>
                <option value="exit" ${s.close_action === "exit" ? "selected" : ""}>Exit completely</option>
              </select>
            </div>
          </div>
        </div>

        <div class="panel settings-advanced-only">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("sparkles")} OptiScaler &amp; DLSS Settings</h3>
              <p class="panel-desc">Unified defaults for OptiScaler installation, FSR 4 on NVIDIA, DLSS Swapper downloads, presets &amp; DLL safety.</p>
            </div>
            <div class="row-inline">
              <button class="btn btn-xs btn-secondary" id="btn-rescan-all-dlss">${icon("refresh")} Rescan All Games</button>
              <button class="btn btn-xs btn-secondary" id="btn-open-dlss-vault">${icon("folder")} DLL Vault</button>
              <button class="btn btn-xs btn-secondary" id="btn-open-opti-vault">${icon("folder")} OptiScaler Vault</button>
            </div>
          </div>
          <div class="field-grid">
            <div class="field"><label>Default OptiScaler Package (.zip / Folder)</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <input id="set-opti-src" class="input mono" readonly value="${esc(s.optiscaler_source_path || "")}" placeholder="Not selected yet" />
                <button class="btn btn-xs btn-secondary" id="set-opti-zip">.zip</button>
                <button class="btn btn-xs btn-secondary" id="set-opti-dir">Dir</button>
              </div>
            </div>
            <div class="field"><label>Default DLSS 5 NR DLL (nvngx_dlssnr.dll)</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <input id="set-opti-nr" class="input mono" readonly value="${esc(s.dlss_nr_source_path || "")}" placeholder="Optional" />
                <button class="btn btn-xs btn-secondary" id="set-opti-picknr">Browse</button>
              </div>
            </div>
            <div class="field"><label>Default Proxy DLL</label>
              <select id="set-proxy" class="select">
                ${["dxgi.dll", "winmm.dll", "version.dll", "dbghelp.dll", "d3d12.dll", "wininet.dll", "winhttp.dll"].map((p) => `<option value="${p}" ${(s.default_proxy_dll || "dxgi.dll") === p ? "selected" : ""}>${p}</option>`).join("")}
              </select>
            </div>
            <div class="field"><label>Default DX12 Upscaler</label>
              <select id="set-opti-upscaler" class="select">
                ${["auto", "dlss", "xess", "fsr31", "fsr4", "fsr22"].map((u) => `<option value="${u}" ${(s.opti_default_upscaler || "auto") === u ? "selected" : ""}>${u}</option>`).join("")}
              </select>
            </div>
            <div class="field"><label>Default DLSS SR Model Preset</label>
              <select id="set-dlss-preset" class="select">
                ${[
                  [0, "Default (Game / Driver)"],
                  [13, "M — DLSS 4.5 Performance (FP8)"],
                  [12, "L — DLSS 4.5 Ultra Perf (FP8)"],
                  [11, "K — DLSS 4 Crisp All-Rounder"],
                  [10, "J — Transformer v1"],
                  [5, "E — Latest CNN"],
                  [4, "D — Legacy CNN"],
                ].map(([val, lbl]) => `<option value="${val}" ${Number(s.dlss_default_preset ?? 11) === val ? "selected" : ""}>${lbl}</option>`).join("")}
              </select>
            </div>
            <div class="field"><label>In-Game Overlay Shortcut Key</label>
              <select id="set-opti-key" class="select">
                ${["Insert", "Home", "End", "PageUp", "F9", "F10", "F11"].map((k) => `<option value="${k}" ${(s.opti_default_overlay_key || "Insert") === k ? "selected" : ""}>${k}</option>`).join("")}
              </select>
            </div>
            <div class="field"><label>Preferred Preset Override Backend</label>
              <select id="set-dlss-backend" class="select">
                <option value="auto" ${(s.dlss_default_backend || "auto") === "auto" ? "selected" : ""}>Auto (OptiScaler if installed, else nvngx.ini)</option>
                <option value="optiscaler" ${s.dlss_default_backend === "optiscaler" ? "selected" : ""}>OptiScaler.ini</option>
                <option value="dlsstweaks" ${s.dlss_default_backend === "dlsstweaks" ? "selected" : ""}>DLSSTweaks (nvngx.ini)</option>
              </select>
            </div>
          </div>
          <div class="field-grid mt-2">
            <label class="switch"><input type="checkbox" id="set-opti-fsr4" ${s.opti_default_fsr4_nvidia ? "checked" : ""} /><span class="switch-track"></span><span>Enable FSR 4 for NVIDIA by default <span class="muted" style="font-size:10.5px">(Experimental)</span></span></label>
            <label class="switch"><input type="checkbox" id="set-opti-en-nr" ${s.opti_default_enable_nr !== false ? "checked" : ""} /><span class="switch-track"></span><span>Enable DLSS 5 NR by default</span></label>
            <label class="switch"><input type="checkbox" id="set-opti-fake" ${s.opti_default_include_fakenvapi !== false ? "checked" : ""} /><span class="switch-track"></span><span>Include FakeNVAPI by default</span></label>
            <label class="switch"><input type="checkbox" id="set-opti-dlaa" ${s.opti_default_safe_dlaa !== false ? "checked" : ""} /><span class="switch-track"></span><span>Auto-fix 1.0 → 1.01 DLAA ratio</span></label>
            <label class="switch"><input type="checkbox" id="set-opti-spoof" ${s.opti_default_spoof_gpu ? "checked" : ""} /><span class="switch-track"></span><span>Enable DXGI GPU spoofing</span></label>
            <label class="switch"><input type="checkbox" id="set-dlss-bak" ${s.dlss_auto_backup_dll !== false ? "checked" : ""} /><span class="switch-track"></span><span>Always back up original DLL before swap</span></label>
            <label class="switch"><input type="checkbox" id="set-dlss-latest" ${s.dlss_prefer_latest_vault !== false ? "checked" : ""} /><span class="switch-track"></span><span>Highlight newest version in Vault picker</span></label>
            <label class="switch"><input type="checkbox" id="set-dlss-rescan" ${s.dlss_auto_rescan_after_swap !== false ? "checked" : ""} /><span class="switch-track"></span><span>Auto-rescan versions after swap</span></label>
          </div>
          <div class="notice notice-warn mt-2" style="font-size:11.5px">${icon("alert")}<div><strong>Note on FSR 4 for RTX cards:</strong> This bypass is <strong>experimental</strong> and typically delivers <strong>worse image quality</strong> (and sometimes lower performance/stability) than native DLSS on NVIDIA GPUs.</div></div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h3 class="panel-title">${icon("image")} Cover Art, Genres &amp; API Keys</h3>
            <button class="btn btn-xs btn-secondary" id="btn-sort-genres-now">${icon("sparkles")} Auto-Sort All Genres Now</button>
          </div>
          <div class="field-grid">
            <label class="switch"><input type="checkbox" id="set-autofetch" ${s.auto_fetch_covers ? "checked" : ""} /><span class="switch-track"></span><span>Auto-fetch covers when adding games</span></label>
            <label class="switch"><input type="checkbox" id="set-autogenre" ${s.auto_fetch_genres !== false ? "checked" : ""} /><span class="switch-track"></span><span>Auto-fetch genres &amp; sort into folders</span></label>
            <div class="field"><label>SteamGridDB API Key (Optional)</label><input id="set-sgdb" type="password" class="input" placeholder="Paste key from steamgriddb.com" value="${esc(s.steamgriddb_api_key || "")}" /></div>
            <div class="field"><label>Steam Web API Key (Optional — Trophies)</label><input id="set-steamkey" type="password" class="input" placeholder="Optional; public Steam stats page works without a key" value="${esc(s.steam_api_key || "")}" /></div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("camera")} Custom Media Capture Folders</h3><p class="panel-desc">Extra folders to scan alongside <code>Videos\\NVIDIA</code> and <code>Videos\\Captures</code> (supported image &amp; video formats only).</p></div>
            <button class="btn btn-xs btn-secondary" id="btn-add-media-dir">${icon("plus")} Add Folder</button>
          </div>
          ${mediaFolders.length
            ? `<div class="col-gap" style="display:flex;flex-direction:column;gap:6px">${mediaFolders.map((mf, i) => `<div class="row-inline" style="justify-content:space-between;padding:7px 10px;border-radius:var(--radius-xs);background:var(--bg-elev);border:1px solid var(--border)"><span class="mono truncate" style="font-size:12px">${esc(mf)}</span><button class="btn btn-xs btn-ghost" data-del-mf="${i}">${icon("trash")}</button></div>`).join("")}</div>`
            : `<p class="muted" style="font-size:12px">No extra capture folders added — using default NVIDIA & Windows Captures folders.</p>`}
        </div>

        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("cpu")} Detected System Hardware</h3>
              <p class="panel-desc">Detailed specs used for Ultra+ presets, relative online rating, and approximate game performance estimates.</p>
            </div>
            <div class="row-inline">
              <button class="btn btn-xs btn-secondary" id="btn-perf-est">${icon("chart")} Game Estimator</button>
              <button class="btn btn-xs btn-primary" id="btn-rate-hw">${icon("sparkles")} Rate Hardware (Online)</button>
              <button class="btn btn-xs btn-ghost" id="btn-refresh-hw">${icon("refresh")} Re-detect</button>
            </div>
          </div>
          <div class="hw-detail-grid">
            <div class="hw-spec-card">
              <div class="hw-k">Graphics Card (GPU)</div>
              <div class="hw-v">${esc(hw.gpu?.name)}</div>
              <div class="hw-sub">
                ${hw.gpu?.rtx_gen ? `<span class="pill pill-accent" style="font-size:10px;padding:1px 6px">${esc(hw.gpu.rtx_gen)}</span> ` : ""}
                ${hw.gpu?.supports_native_fp8 ? `<span class="pill pill-success" style="font-size:10px;padding:1px 6px">Native FP8</span>` : ""}
                ${hw.gpu?.driver_version ? `<div class="mt-1 mono">Driver ${esc(hw.gpu.driver_version)}${hw.gpu.driver_date ? ` (${esc(hw.gpu.driver_date)})` : ""}</div>` : ""}
                ${(hw.gpu?.all_gpus || []).length > 1 ? `<div class="mt-1 muted">+${hw.gpu.all_gpus.length - 1} other adapter(s): ${esc(hw.gpu.all_gpus.filter((x) => x.name !== hw.gpu.name).map((x) => x.name).join(", "))}</div>` : ""}
              </div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Video Memory &amp; Display</div>
              <div class="hw-v">${hw.gpu?.vram_gb || "?"} GB VRAM</div>
              <div class="hw-sub">
                ${hw.display?.resolution ? `Primary: <strong>${esc(hw.display.resolution)}</strong>${hw.display.refresh_hz ? ` @ ${hw.display.refresh_hz} Hz` : ""}` : "Display info unavailable"}
                ${hw.display?.monitors > 1 ? ` · ${hw.display.monitors} monitors` : ""}
              </div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Processor (CPU)</div>
              <div class="hw-v">${esc(hw.cpu)}</div>
              <div class="hw-sub">${hw.cpu_cores} Cores / ${hw.cpu_threads} Threads${hw.cpu_max_ghz ? ` · ${hw.cpu_max_ghz} GHz base` : ""}</div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Memory (RAM)</div>
              <div class="hw-v">${hw.ram_gb} GB Total</div>
              <div class="hw-sub">${hw.ram_available_gb != null ? `${hw.ram_available_gb} GB available (${hw.ram_used_pct}% used)` : ""}</div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Operating System</div>
              <div class="hw-v">${esc(hw.os)}</div>
              <div class="hw-sub">Architecture: ${esc(hw.arch || "AMD64")}</div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Storage &amp; Ultra+ Tier</div>
              <div class="hw-v">${esc(hw.recommendation?.label)}</div>
              <div class="hw-sub">
                Pool ${hw.recommendation?.recommended_pool_mb} MB
                ${(hw.drives || []).length ? `<div class="drive-mini-list">${hw.drives.slice(0, 4).map((d) => `<div class="drive-mini-row mono">${esc(d.mount)} ${d.free_gb} / ${d.total_gb} GB free (${d.fstype || "local"})</div>`).join("")}</div>` : ""}
              </div>
            </div>
          </div>
          <div id="hw-rating-slot">
            ${state.hwRating ? renderHwRatingHtml(state.hwRating) : `<div class="notice notice-info mt-2" style="font-size:11.5px">${icon("info")}<div>Click <strong>Rate Hardware (Online)</strong> for a <strong>relative</strong> gaming tier rating (baseline 100 = RTX 3060 / Ryzen 5 5600 / 16 GB RAM), or open <strong>Game Estimator</strong> to guess how installed &amp; other titles will run.</div></div>`}
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("cloud")} Library Backup, Cloud Sync &amp; Portability</h3><p class="panel-desc">Sync saves, achievements, covers &amp; settings to Google Drive, OneDrive, Dropbox, or export a JSON snapshot.</p></div>
            <button class="btn btn-sm btn-primary" id="btn-open-cloud">${icon("cloud")} Open Cloud Sync</button>
          </div>
          <div class="row-inline">
            <button class="btn btn-secondary btn-sm" id="btn-export-lib">${icon("download")} Export Library & Rankings JSON</button>
            <button class="btn btn-secondary btn-sm" id="btn-import-lib">${icon("upload")} Import Backup JSON</button>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("refresh")} Software Updates &amp; Storage</h3><p class="panel-desc">User data is stored independently from app binaries so updates keep all games, saves, trophies &amp; settings intact.</p></div>
            <div class="row-inline" style="gap:6px">${runtimePillHtml(true)}<span class="pill pill-accent mono" style="font-size:11.5px">v${esc(state.appVersion)}</span></div>
          </div>
          <div class="field-grid">
            <div class="field"><label>Update Channel</label>
              <select id="set-upd-ch" class="select">
                <option value="stable" ${(s.update_channel || "stable") === "stable" ? "selected" : ""}>Stable Releases</option>
                <option value="beta" ${s.update_channel === "beta" ? "selected" : ""}>Beta / Pre-releases</option>
              </select>
            </div>
            <div class="field"><label>GitHub Update Repo (optional, owner/repo)</label><input id="set-upd-repo" class="input mono" placeholder="praetor-git/kestrel-launcher" value="${esc(s.update_github_repo || "")}" /></div>
            <div class="field" style="grid-column:1 / -1"><label>Custom Update Manifest URL (optional HTTPS JSON)</label><input id="set-upd-url" class="input mono" placeholder="https://example.com/kestrel-update.json" value="${esc(s.update_manifest_url || "")}" /></div>
          </div>
          <div class="row-inline mt-2" style="justify-content:space-between">
            <label class="switch"><input type="checkbox" id="set-upd-auto" ${s.auto_check_updates !== false ? "checked" : ""} /><span class="switch-track"></span><span>Auto-check for updates</span></label>
            <div class="row-inline">
              <button class="btn btn-xs btn-ghost" id="btn-open-data">${icon("folder")} Open Data Folder</button>
              <button class="btn btn-sm btn-secondary" id="btn-apply-local-upd">${icon("upload")} Install Update File…</button>
              <button class="btn btn-sm btn-primary" id="btn-check-upd">${icon("refresh")} Check for Updates</button>
            </div>
          </div>
          <div id="upd-status-box" class="mt-2"></div>
        </div>

        <div class="panel">
          <div class="about-ver-row">
            <div class="row-inline" style="gap:12px">
              <div class="brand-ico" style="width:36px;height:36px"><img src="assets/kestrel_mark.png" alt="Kestrel" style="width:36px;height:36px;border-radius:10px" onerror="this.parentElement.innerHTML=window.AG_ICONS.logo" /></div>
              <div>
                <strong style="font-size:14.5px;display:block">Kestrel Launcher</strong>
                <span class="muted" style="font-size:12px">Fast local DRM-free game launcher, save backup vault &amp; PC tuning suite.</span>
              </div>
            </div>
            <div class="row-inline" style="gap:6px">${runtimePillHtml(false)}<span class="pill pill-accent mono" style="font-size:12px">Version ${esc(state.appVersion)}</span></div>
          </div>
          <div class="about-links">
            <button class="btn btn-sm btn-secondary" id="btn-about-github">${icon("github")} GitHub Page</button>
            <button class="btn btn-sm btn-secondary" id="btn-about-releases">${icon("download")} Releases</button>
            <button class="btn btn-sm btn-primary" id="btn-about-bug">${icon("alert")} Report a Bug</button>
            <button class="btn btn-sm btn-secondary" id="btn-about-feedback">${icon("sparkles")} Send Feedback</button>
            <button class="btn btn-sm btn-ghost" id="btn-about-issues">${icon("external")} Issues</button>
            <span class="muted mono" style="font-size:11.5px;margin-left:auto">${esc(state.repoSlug)}</span>
          </div>
        </div>
      </div>
    `;

    $$("[data-set-theme]", vp).forEach((b) => {
      b.onclick = async () => {
        applyTheme(b.dataset.setTheme);
        applyAppearance();
        await state.api.update_settings({ theme: b.dataset.setTheme });
        renderSettingsView(vp, tok);
      };
    });
    const bindSave = (id, key, type = "bool", onAfter = null) => {
      const el = $(id);
      if (!el) return;
      el.onchange = async () => {
        const val = type === "bool" ? el.checked : type === "num" ? Number(el.value) : el.value;
        state.settings[key] = val;
        if (key === "motion") applyMotion(val);
        if (key === "adaptive_accent" && !val) setAmbientAccent(null);
        if (onAfter) onAfter(val);
        await state.api.update_settings({ [key]: val });
        toast("Setting saved", "success", 1500);
      };
    };
    bindSave("#set-adaptive", "adaptive_accent");
    bindSave("#set-smoothscroll", "smooth_scroll");
    bindSave("#set-showhero", "show_hero", "bool", () => { state.libraryDirty = true; });
    bindSave("#set-badges", "show_card_badges", "bool", applyAppearance);
    bindSave("#set-playtime", "show_card_playtime", "bool", applyAppearance);
    bindSave("#set-keepsb", "keep_sidebar_in_detail", "bool", applyAppearance);
    bindSave("#set-tpop", "trophy_popups");
    bindSave("#set-tsnd", "trophy_sound");
    bindSave("#set-uiscale", "ui_scale", "num", applyAppearance);
    bindSave("#set-roundness", "roundness", "str", applyAppearance);
    bindSave("#set-startup", "startup_view", "str");
    bindSave("#set-motion", "motion", "str");
    bindSave("#set-cardsize", "card_size", "str", () => { state.libraryDirty = true; });
    bindSave("#set-prebak", "auto_backup_on_launch");
    bindSave("#set-postbak", "auto_backup_on_exit");
    bindSave("#set-minlaunch", "minimize_on_launch");
    bindSave("#set-restoreexit", "restore_on_exit");
    bindSave("#set-ret", "backup_retention", "num");
    bindSave("#set-break", "break_reminder_minutes", "num");
    bindSave("#set-close-action", "close_action", "str");
    bindSave("#set-autofetch", "auto_fetch_covers");
    bindSave("#set-autogenre", "auto_fetch_genres");
    bindSave("#set-proxy", "default_proxy_dll", "str");
    bindSave("#set-opti-upscaler", "opti_default_upscaler", "str");
    bindSave("#set-opti-key", "opti_default_overlay_key", "str");
    bindSave("#set-opti-fsr4", "opti_default_fsr4_nvidia");
    bindSave("#set-opti-en-nr", "opti_default_enable_nr");
    bindSave("#set-opti-fake", "opti_default_include_fakenvapi");
    bindSave("#set-opti-dlaa", "opti_default_safe_dlaa");
    bindSave("#set-opti-spoof", "opti_default_spoof_gpu");
    bindSave("#set-dlss-preset", "dlss_default_preset", "num");
    bindSave("#set-dlss-backend", "dlss_default_backend", "str");
    bindSave("#set-dlss-bak", "dlss_auto_backup_dll");
    bindSave("#set-dlss-latest", "dlss_prefer_latest_vault");
    bindSave("#set-dlss-rescan", "dlss_auto_rescan_after_swap");
    bindSave("#set-sgdb", "steamgriddb_api_key", "str");
    bindSave("#set-steamkey", "steam_api_key", "str");

    if ($("#btn-rerun-ob")) $("#btn-rerun-ob").onclick = () => openOnboardingWizard(true);
    if ($("#set-lang")) $("#set-lang").onchange = async (e) => {
      const lang = e.target.value === "fa" ? "fa" : "en";
      state.settings.language = lang;
      await state.api.update_settings({ language: lang });
      if (lang === "fa") {
        window.KESTREL_I18N?.setLanguage("fa");
        renderSidebar();
        renderSettingsView(vp, tok);
        toast("زبان برنامه به فارسی تغییر یافت", "success", 2200);
      } else {
        window.location.reload();
      }
    };
    $$("[data-set-uimode]", vp).forEach((b) => {
      b.onclick = () => {
        applyUiMode(b.dataset.setUimode, true);
        renderSettingsView(vp, tok);
      };
    });
    if ($("#set-opti-zip")) $("#set-opti-zip").onclick = async () => { const r = await state.api.inspect_optiscaler("", "file"); if (!r.cancelled && r.ok) { state.settings.optiscaler_source_path = r.path; toast(`Saved ${r.name}`, "success"); renderSettingsView(vp, tok); } };
    if ($("#set-opti-dir")) $("#set-opti-dir").onclick = async () => { const r = await state.api.inspect_optiscaler("", "folder"); if (!r.cancelled && r.ok) { state.settings.optiscaler_source_path = r.path; toast(`Saved ${r.name}`, "success"); renderSettingsView(vp, tok); } };
    if ($("#set-opti-picknr")) $("#set-opti-picknr").onclick = async () => { const p = await state.api.pick_file("Select nvngx_dlssnr.dll", ["DLL files (*.dll)", "All files (*.*)"]); if (p) { state.settings.dlss_nr_source_path = p; await state.api.update_settings({ dlss_nr_source_path: p }); toast("Saved DLSS 5 NR DLL", "success"); renderSettingsView(vp, tok); } };
    if ($("#btn-open-opti-vault")) $("#btn-open-opti-vault").onclick = () => state.api.open_vault_folder("optiscaler");
    if ($("#btn-open-dlss-vault")) $("#btn-open-dlss-vault").onclick = () => state.api.open_vault_folder("dlss");
    if ($("#btn-rescan-all-dlss")) $("#btn-rescan-all-dlss").onclick = async () => { const r = await state.api.rescan_all_dlss(); toast(r.queued ? `Scanning DLSS DLLs across ${r.queued} games…` : "No games to scan.", "info"); };

    const saveAccent = async (hex) => {
      state.settings.custom_accent = hex;
      if ($("#set-accent-hex")) $("#set-accent-hex").value = hex;
      if ($("#set-accent") && /^#[0-9a-f]{6}$/i.test(hex)) $("#set-accent").value = hex;
      applyAppearance();
      await state.api.update_settings({ custom_accent: hex });
      toast(hex ? "Accent updated" : "Accent reset to theme default", "success", 1500);
    };
    $("#set-accent").onchange = (e) => saveAccent(e.target.value);
    $("#set-accent-hex").onchange = (e) => {
      const v = e.target.value.trim();
      if (!v || /^#[0-9a-f]{6}$/i.test(v)) saveAccent(v);
      else toast("Enter a 6-digit hex color like #58a6ff", "error");
    };
    $("#set-accent-reset").onclick = () => saveAccent("");

    $("#btn-sort-genres-now").onclick = async () => {
      const res = await state.api.auto_sort_all_genres(true);
      toast(res.queued ? `Re-fetching genres online for ${res.queued} game(s)…` : (res.message || "Nothing to sort."), "info");
    };
    $("#btn-add-media-dir").onclick = async () => {
      const p = await state.api.pick_folder("Select extra captures / screenshots folder");
      if (!p) return;
      const next = Array.from(new Set([...(state.settings.media_folders || []), p]));
      state.settings.media_folders = next;
      await state.api.update_settings({ media_folders: next });
      renderSettingsView(vp, tok);
    };
    $$("[data-del-mf]", vp).forEach((b) => {
      b.onclick = async () => {
        const idx = Number(b.dataset.delMf);
        const next = (state.settings.media_folders || []).filter((_, i) => i !== idx);
        state.settings.media_folders = next;
        await state.api.update_settings({ media_folders: next });
        renderSettingsView(vp, tok);
      };
    });

    $("#btn-refresh-hw").onclick = async () => { state.hardware = await state.api.get_hardware(true); state.hwRating = null; renderSidebar(); renderSettingsView(vp, tok); };
    if ($("#btn-rate-hw")) $("#btn-rate-hw").onclick = async () => {
      const btn = $("#btn-rate-hw");
      btn.disabled = true;
      btn.innerHTML = `${icon("refresh")} Rating…`;
      try {
        const res = await state.api.rate_hardware(true);
        if (tok !== state.mainToken) return;
        state.hwRating = res;
        const slot = $("#hw-rating-slot");
        if (slot) slot.innerHTML = renderHwRatingHtml(res);
        toast(`Rated ${res.overall?.grade} (relative score ${res.overall?.score})`, "success", 2800);
      } catch (e) {
        toast("Could not rate hardware.", "error");
      } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = `${icon("sparkles")} Rate Hardware (Online)`; }
      }
    };
    if ($("#btn-perf-est")) $("#btn-perf-est").onclick = () => { state.view = "perf"; renderSidebar(); renderMain(); };
    bindSave("#set-upd-ch", "update_channel", "str");
    bindSave("#set-upd-repo", "update_github_repo", "str");
    bindSave("#set-upd-url", "update_manifest_url", "str");
    bindSave("#set-upd-auto", "auto_check_updates");
    if ($("#btn-open-data")) $("#btn-open-data").onclick = () => state.api.open_data_folder();
    if ($("#btn-apply-local-upd")) $("#btn-apply-local-upd").onclick = async () => {
      const r = await state.api.apply_local_update();
      if (r.cancelled) return;
      toast(r.ok ? (r.message || "Launching updater…") : (r.error || "Update failed."), r.ok ? "success" : "error", 5000);
    };
    if ($("#btn-about-github")) $("#btn-about-github").onclick = () => state.api.open_url(state.repoUrl);
    if ($("#btn-about-releases")) $("#btn-about-releases").onclick = () => state.api.open_url(`${state.repoUrl}/releases`);
    if ($("#btn-about-bug")) $("#btn-about-bug").onclick = () => openBugReportModal("bug");
    if ($("#btn-about-feedback")) $("#btn-about-feedback").onclick = () => openBugReportModal("feedback");
    if ($("#btn-about-issues")) $("#btn-about-issues").onclick = () => state.api.open_url(`${state.repoUrl}/issues`);
    if ($("#btn-check-upd")) $("#btn-check-upd").onclick = async () => {
      const box = $("#upd-status-box");
      const btn = $("#btn-check-upd");
      // Flush any unsaved text edits in the update fields before checking
      const patch = {};
      if ($("#set-upd-ch")) patch.update_channel = $("#set-upd-ch").value;
      if ($("#set-upd-repo")) patch.update_github_repo = $("#set-upd-repo").value.trim();
      if ($("#set-upd-url")) patch.update_manifest_url = $("#set-upd-url").value.trim();
      if (Object.keys(patch).length) {
        Object.assign(state.settings, patch);
        await state.api.update_settings(patch);
      }
      btn.disabled = true;
      btn.innerHTML = `${icon("refresh")} Checking…`;
      const r = await state.api.check_app_updates();
      btn.disabled = false;
      btn.innerHTML = `${icon("refresh")} Check for Updates`;
      if (!r.ok) {
        if (box) box.innerHTML = `<div class="notice notice-warn">${icon("alert")}<div>${esc(r.error || "Update check failed.")}</div></div>`;
        return;
      }
      if (!r.configured) {
        if (box) box.innerHTML = `<div class="notice notice-info">${icon("info")}<div>${esc(r.message)}</div></div>`;
        return;
      }
      if (r.update_available) {
        if (box) box.innerHTML = `<div class="notice notice-ok" style="justify-content:space-between;align-items:center"><div><strong>Update ${esc(r.latest_version)} available!</strong>${r.notes ? `<div class="muted" style="font-size:11px;margin-top:2px">${esc(r.notes.slice(0, 180))}</div>` : ""}</div><button class="btn btn-xs btn-primary" id="btn-do-upd">${icon("download")} Download &amp; Restart</button></div>`;
        if ($("#btn-do-upd")) $("#btn-do-upd").onclick = async () => {
          $("#btn-do-upd").disabled = true;
          $("#btn-do-upd").textContent = "Downloading…";
          const dr = await state.api.install_app_update(r.download_url, r.sha256 || "", r.latest_version || "");
          toast(dr.ok ? (dr.message || "Restarting to install update…") : (dr.error || "Update failed."), dr.ok ? "success" : "error", 5500);
        };
      } else {
        if (box) box.innerHTML = `<div class="notice notice-ok">${icon("check")}<div>You are on the latest version (<strong>v${esc(r.current_version)}</strong>).</div></div>`;
      }
    };
    if ($("#btn-open-cloud")) $("#btn-open-cloud").onclick = () => { state.view = "backups"; renderMain(); };
    $("#btn-export-lib").onclick = async () => { const r = await state.api.export_library_bundle(); if (!r.cancelled) toast(r.ok ? `Exported ${r.games} games!` : r.error, r.ok ? "success" : "error"); };
    $("#btn-import-lib").onclick = async () => {
      const r = await state.api.import_library_bundle();
      if (!r.cancelled && r.ok) {
        const boot = await state.api.get_bootstrap();
        state.games = boot.games; state.settings = boot.settings; state.rankings = boot.rankings || state.rankings;
        applyTheme(state.settings.theme); renderSidebar(); toast(`Imported ${r.games} games!`, "success");
      } else if (!r.cancelled) toast(r.error || "Import failed.", "error");
    };
  }

  // ================= GAME DETAIL OVERLAY (seamless zero-refresh return!) =================
  async function openDetail(gameId, tab = "overview", opts = {}) {
    const g = getGame(gameId);
    if (!g) return;
    const isSameGame = state.selectedGameId === gameId && !$("#detail-overlay").classList.contains("hidden");
    state.selectedGameId = gameId;
    state.detailTab = tab;
    if (!isSameGame) {
      state.detailCache = {};
      state.ueDraft = {};
      state.ueSubtab = "presets";
      state.ueTargetCustom = false;
      state.selectedConfigFile = "";
      state.mediaFilter = "all";
      state.achFilter = "all";
    }
    if (!opts.skipHistory) pushNav({ view: state.view, gameId, tab });
    setAmbientAccent(g.accent_color);
    const ov = $("#detail-overlay");
    ov.classList.remove("hidden", "closing");
    await renderDetail();
  }

  function closeDetail(opts = {}) {
    const ov = $("#detail-overlay");
    if (ov.classList.contains("hidden")) return;
    const finish = () => {
      ov.classList.add("hidden");
      ov.classList.remove("closing");
      state.selectedGameId = null;
      state.detailCache = {};
      state.ueDraft = {};
      renderSidebar();
      // Only rebuild the library grid if a game was actually added/removed/filtered out!
      // Otherwise reveal the exact already-rendered library DOM seamlessly with ZERO flicker!
      if (state.libraryDirty && (["library", "favorites"].includes(state.view) || state.view.startsWith("collection:"))) {
        state.libraryDirty = false;
        renderLibraryResults();
      }
      if (!opts.skipHistory) pushNav({ view: state.view, gameId: null, tab: null });
    };
    if (state.settings.motion === "instant") return finish();
    ov.classList.add("closing");
    setTimeout(finish, 155);
  }

  function renderDetailHeader() {
    const g = getGame(state.selectedGameId);
    if (!g) return;
    const panel = $("#detail-panel");
    const heroEl = $(".detail-hero", panel);
    const html = `
      <div class="detail-hero-bg" style="background-image:${g.hero_url ? `url('${esc(g.hero_url)}')` : g.cover_url ? `url('${esc(g.cover_url)}')` : "none"}"></div>
      <div class="detail-hero-scrim"></div>
      <div class="detail-hero-inner">
        <div class="detail-top-row">
          <button class="btn btn-ghost btn-sm" id="detail-back">${icon("back")} Back</button>
          <div class="detail-cover-thumb" id="detail-edit-cover" title="Change cover art">
            ${g.cover_url ? `<img src="${esc(g.cover_url)}" alt="" />` : `<div class="card-placeholder" style="padding:4px"><strong style="font-size:20px">${esc(initials(g.title))}</strong></div>`}
          </div>
          <div class="detail-head-info">
            <h2 class="detail-title">${esc(g.title)}</h2>
            <div class="detail-pills">
              <span class="pill">${esc(g.engine || "PC Game")}</span>
              ${(g.genres || []).slice(0, 3).map((gn) => `<span class="pill">${esc(gn)}</span>`).join("")}
              ${g.release_year ? `<span class="pill">${esc(g.release_year)}</span>` : ""}
              <span class="pill">${icon("clock")} ${fmtPlaytime(g.playtime_sec)}</span>
              ${g.dlss_info?.version ? `<span class="pill pill-accent">DLSS ${esc(g.dlss_info.version)}${g.dlss_info.preset ? ` · ${esc(g.dlss_info.preset)}` : ""}</span>` : ""}
              ${g.optiscaler?.installed ? `<span class="pill pill-accent">OptiScaler${g.optiscaler.dlss_nr ? " + DLSS 5" : ""}</span>` : ""}
              ${g.flags?.ca_disabled ? `<span class="pill pill-success">CA Off</span>` : ""}
              ${g.flags?.ue_tweaked ? `<span class="pill pill-accent">Ultra+</span>` : ""}
              ${g.hltb?.main_hrs ? `<span class="pill" title="HowLongToBeat Main Story">HLTB ~${g.hltb.main_hrs}h</span>` : ""}
            </div>
          </div>
          <div class="detail-actions">
            ${!g.is_running && (g.launch_profiles || []).length ? `
              <select id="d-profile-sel" class="select" style="width:155px;height:36px;font-size:12px" title="Choose Launch Profile">
                <option value="">Default Profile</option>
                ${(g.launch_profiles || []).map((pr) => `<option value="${esc(pr.id)}">${esc(pr.name)}</option>`).join("")}
              </select>
            ` : ""}
            <button class="btn ${g.is_running ? "btn-danger" : "btn-play"}" id="d-play">${icon(g.is_running ? "stop" : "play")} ${g.is_running ? "Stop" : "Play"}</button>
            <button class="btn btn-secondary" id="d-mods">${icon("mods")} Mods</button>
            <button class="btn btn-ghost btn-sm" id="d-fav" title="Favorite">${icon(g.favorite ? "heartFill" : "heart")}</button>
          </div>
        </div>
        <div class="detail-tabs">
          ${DETAIL_TABS.map((t) => `<button class="detail-tab ${state.detailTab === t.id ? "active" : ""}" data-dtab="${t.id}">${icon(t.icon)} ${esc(t.label)}</button>`).join("")}
        </div>
      </div>
    `;
    if (heroEl) heroEl.innerHTML = html;
    else {
      panel.innerHTML = `<div class="detail-hero">${html}</div><div class="detail-body" id="detail-body"></div>`;
      attachSmoothWheel($("#detail-body"));
    }

    $("#detail-back").onclick = navBack;
    $("#detail-edit-cover").onclick = () => openCoverPickerModal(g);
    $("#d-play").onclick = () => togglePlayGame(g.id, $("#d-profile-sel") ? $("#d-profile-sel").value : "");
    $("#d-mods").onclick = () => openMods(g.id);
    $("#d-fav").onclick = async () => {
      const r = await state.api.update_game(g.id, { favorite: !g.favorite });
      if (r.ok) { upsertGame(r.game); if (!patchGameCardInPlace(g.id) || state.view === "favorites") state.libraryDirty = true; }
      renderDetailHeader();
      renderSidebar();
    };
    $$("[data-dtab]", panel).forEach((b) => {
      b.onclick = () => {
        if (state.detailTab === b.dataset.dtab) return;
        state.detailTab = b.dataset.dtab;
        pushNav({ view: state.view, gameId: g.id, tab: state.detailTab });
        renderDetail();
      };
    });
  }

  async function renderDetail() {
    state.detailToken += 1;
    const tok = state.detailToken;
    renderDetailHeader();
    const body = $("#detail-body");
    const g = getGame(state.selectedGameId);
    if (!g || !body) return;
    body.scrollTop = 0;
    body.innerHTML = `<div class="dim">Loading…</div>`;
    const guard = () => tok === state.detailToken && state.selectedGameId === g.id;
    switch (state.detailTab) {
      case "overview": return renderTabOverview(g, body, guard);
      case "media": return renderTabMedia(g, body, guard);
      case "saves": return renderTabSaves(g, body, guard);
      case "achievements": return renderTabAchievements(g, body, guard);
      case "optiscaler":
      case "dlss": return renderTabOptiScaler(g, body, guard);
      case "ue": return renderTabUE(g, body, guard);
      case "postfx": return renderTabPostFx(g, body, guard);
    }
  }

  // ---- TAB: CAPTURES & MEDIA (NVIDIA + Captures folders + Lightbox!) ----
  // ---- TAB: CAPTURES & MEDIA (Supported image & video formats only, Copy + Windows App Chooser!) ----
  async function renderTabMedia(g, body, guard = () => true) {
    const data = state.detailCache.media || await state.api.get_game_media(g.id);
    if (!guard()) return;
    state.detailCache.media = data;
    const f = state.mediaFilter || "all";
    const items = f === "image" ? data.screenshots : f === "video" ? data.videos : data.items;

    body.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">${icon("camera")} Captures &amp; Media (${data.counts.total})</h3>
            <p class="panel-desc">${data.matched_folders.length ? data.matched_folders.map((p) => `<code class="mono">${esc(p)}</code>`).join(" · ") : "Auto-scans C:\\Users\\Videos\\NVIDIA and C:\\Users\\Videos\\Captures (PNG/JPG/WebP/BMP/GIF & MP4/MKV/WebM/MOV/AVI)"}</p>
          </div>
          <div class="row-inline">
            ${data.matched_folders[0] ? `<button class="btn btn-xs btn-secondary" id="md-open-dir">${icon("folder")} Open Folder</button>` : ""}
            <button class="btn btn-xs btn-ghost" id="md-rescan">${icon("refresh")} Rescan</button>
          </div>
        </div>
        <div class="filter-chips" style="margin-bottom:14px">
          <button class="filter-chip ${f === "all" ? "active" : ""}" data-mf="all">All (${data.counts.total})</button>
          <button class="filter-chip ${f === "image" ? "active" : ""}" data-mf="image">Screenshots (${data.counts.screenshots})</button>
          <button class="filter-chip ${f === "video" ? "active" : ""}" data-mf="video">Videos (${data.counts.videos})</button>
        </div>
        ${items.length ? `
          <div class="media-grid">
            ${items.map((it, i) => `
              <div class="media-card" data-midx="${i}">
                <div class="media-thumb">
                  ${it.kind === "video"
                    ? `<video src="${esc(it.url)}#t=0.5" preload="metadata" muted></video><div class="media-play-overlay">${icon("play")}</div>`
                    : `<img src="${esc(it.thumb_url)}" loading="lazy" alt="${esc(it.name)}" />`}
                  <div class="media-badges">
                    <span class="mini-badge">${esc(it.source)}</span>
                    ${it.kind === "video" ? `<span class="mini-badge running">${esc(it.ext)}</span>` : ""}
                  </div>
                  <div class="media-card-actions">
                    ${it.kind === "image" ? `<button class="media-act-btn" data-mcopy="${i}" title="Copy picture to clipboard">${icon("copy")} Copy</button>` : ""}
                    <button class="media-act-btn" data-medit="${i}" title="Edit in another app (Windows App Chooser)">${icon("editApp")} Open With</button>
                  </div>
                </div>
                <div class="media-meta">
                  <span class="truncate" title="${esc(it.name)}">${esc(it.name)}</span>
                  <span class="muted">${fmtBytes(it.size_bytes)}</span>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<div class="notice">${icon("camera")}<span>No supported captures or videos found for <strong>${esc(g.title)}</strong> inside <code>Videos\\NVIDIA</code> or <code>Videos\\Captures</code> yet.</span></div>`}
      </div>
    `;
    if ($("#md-open-dir")) $("#md-open-dir").onclick = () => state.api.open_in_explorer(data.matched_folders[0]);
    $("#md-rescan").onclick = () => { delete state.detailCache.media; renderTabMedia(g, body, guard); };
    $$("[data-mf]", body).forEach((b) => { b.onclick = () => { state.mediaFilter = b.dataset.mf; renderTabMedia(g, body, guard); }; });
    $$("[data-mcopy]", body).forEach((b) => {
      b.onclick = async (e) => {
        e.stopPropagation();
        const it = items[Number(b.dataset.mcopy)];
        const r = await state.api.copy_image_clipboard(it.path);
        toast(r.ok ? "Copied picture to clipboard!" : (r.error || "Copy failed."), r.ok ? "success" : "error");
      };
    });
    $$("[data-medit]", body).forEach((b) => {
      b.onclick = async (e) => {
        e.stopPropagation();
        const it = items[Number(b.dataset.medit)];
        const r = await state.api.open_file_with_chooser(it.path);
        if (!r.ok) toast(r.error || "Could not open app chooser.", "error");
      };
    });
    $$("[data-midx]", body).forEach((el) => {
      el.onclick = () => openLightbox(items, Number(el.dataset.midx), g, body, guard);
    });
  }

  function openLightbox(items, idx, game, body, guard) {
    state.lightboxItems = items;
    state.lightboxIdx = idx;
    const render = () => {
      const it = state.lightboxItems[state.lightboxIdx];
      if (!it) return closeLightbox();
      let lb = $("#ag-lightbox");
      if (!lb) {
        lb = document.createElement("div");
        lb.id = "ag-lightbox";
        lb.className = "lightbox-backdrop";
        document.body.appendChild(lb);
      }
      lb.innerHTML = `
        <div class="lightbox-bar">
          <div style="min-width:0">
            <strong class="truncate" style="display:block">${esc(it.name)}</strong>
            <span style="font-size:11px;color:#9aa4b6">${esc(it.source)} · ${fmtBytes(it.size_bytes)} · ${fmtDate(it.mtime)} · ${state.lightboxIdx + 1} / ${state.lightboxItems.length}</span>
          </div>
          <div class="row-inline">
            ${it.kind === "image" ? `<button class="btn btn-xs btn-primary" id="lb-copy">${icon("copy")} Copy Image</button>` : ""}
            <button class="btn btn-xs btn-secondary" id="lb-edit">${icon("editApp")} Open With…</button>
            <button class="btn btn-xs btn-secondary" id="lb-open">${icon("external")} Open</button>
            <button class="btn btn-xs btn-secondary" id="lb-reveal">${icon("folder")} Explorer</button>
            <button class="btn btn-xs btn-danger" id="lb-del">${icon("trash")} Delete</button>
            <button class="btn btn-xs btn-ghost" id="lb-close" style="color:#fff">${icon("close")}</button>
          </div>
        </div>
        <div class="lightbox-stage">
          <button class="lightbox-nav prev" id="lb-prev">${icon("back")}</button>
          ${it.kind === "video"
            ? `<video src="${esc(it.url)}" controls autoplay style="max-width:100%;max-height:100%"></video>`
            : `<img src="${esc(it.url)}" alt="${esc(it.name)}" />`}
          <button class="lightbox-nav next" id="lb-next">${icon("forward")}</button>
        </div>
      `;
      $("#lb-close").onclick = closeLightbox;
      $("#lb-prev").onclick = () => stepLightbox(-1);
      $("#lb-next").onclick = () => stepLightbox(1);
      if ($("#lb-copy")) $("#lb-copy").onclick = async () => {
        const r = await state.api.copy_image_clipboard(it.path);
        toast(r.ok ? "Copied picture to clipboard!" : (r.error || "Copy failed."), r.ok ? "success" : "error");
      };
      $("#lb-edit").onclick = () => state.api.open_file_with_chooser(it.path);
      $("#lb-open").onclick = () => state.api.open_in_explorer(it.path);
      $("#lb-reveal").onclick = () => state.api.open_in_explorer(it.path);
      $("#lb-del").onclick = async () => {
        const r = await state.api.delete_media_file(it.path);
        if (!r.ok) return toast(r.error || "Could not delete.", "error");
        state.lightboxItems.splice(state.lightboxIdx, 1);
        delete state.detailCache.media;
        toast("Deleted capture.", "info");
        if (!state.lightboxItems.length) closeLightbox();
        else { state.lightboxIdx = Math.min(state.lightboxIdx, state.lightboxItems.length - 1); render(); }
        renderTabMedia(game, body, guard);
      };
      lb.querySelector(".lightbox-stage").onclick = (e) => { if (e.target.classList.contains("lightbox-stage")) closeLightbox(); };
    };
    state._lbRender = render;
    render();
  }

  function stepLightbox(delta) {
    if (!state.lightboxItems.length) return;
    state.lightboxIdx = (state.lightboxIdx + delta + state.lightboxItems.length) % state.lightboxItems.length;
    if (state._lbRender) state._lbRender();
  }

  function closeLightbox() {
    const lb = $("#ag-lightbox");
    if (lb) lb.remove();
    state.lightboxItems = [];
    state.lightboxIdx = -1;
  }

  // ---- TAB 1: OVERVIEW ----
  async function renderTabOverview(g, body, guard = () => true) {
    const history = await state.api.get_history(g.id, 15);
    if (!guard()) return;
    body.innerHTML = `
      <div class="notice notice-info simple-mode-hint" style="justify-content:space-between;align-items:center">
        <span>${icon("sliders")} <strong>Simple Mode active</strong> — OptiScaler, DLSS Swapper, Unreal Engine &amp; Post-FX tabs are tucked away.</span>
        <button class="btn btn-xs btn-primary" id="ov-switch-detailed">Switch to Detailed Mode</button>
      </div>
      <div class="two-col">
        <div class="panel">
          <div class="panel-head"><h3 class="panel-title">${icon("settings")} Game Configuration</h3></div>
          <div class="field-grid">
            <div class="field"><label>Title</label><input id="ov-title" class="input" value="${esc(g.title)}" /></div>
            <div class="field"><label>Status</label>
              <select id="ov-status" class="select">${["Backlog", "Playing", "Completed", "On Hold"].map((st) => `<option ${g.status === st ? "selected" : ""}>${st}</option>`).join("")}</select>
            </div>
            <div class="field"><label>Launch Arguments</label><input id="ov-args" class="input mono" placeholder="-dx12 -novid" value="${esc(g.launch_args || "")}" /></div>
            <div class="field"><label>Steam AppID (optional)</label><input id="ov-appid" class="input mono" placeholder="e.g. 1091500" value="${esc(g.steam_appid || "")}" /></div>
          </div>
          <div class="field mt-2"><label>Executable Path</label>
            <div class="row-inline" style="flex-wrap:nowrap"><input id="ov-exe" class="input mono" value="${esc(g.exe_path)}" /><button class="btn btn-sm btn-secondary" id="ov-pick-exe">Browse</button></div>
          </div>
          <div class="field mt-2"><label>Nexus Mods Page URL</label>
            <div class="row-inline" style="flex-wrap:nowrap"><input id="ov-nexus" class="input mono" value="${esc(g.nexus_url || "")}" placeholder="https://www.nexusmods.com/..." /><button class="btn btn-sm btn-secondary" id="ov-resolve-nexus" title="Auto-find">${icon("refresh")}</button><button class="btn btn-sm btn-primary" id="ov-open-nexus">${icon("external")} Open</button></div>
          </div>
          <div class="row-inline mt-2" style="justify-content:space-between">
            <label class="switch"><input type="checkbox" id="ov-admin" ${g.run_as_admin ? "checked" : ""} /><span class="switch-track"></span><span>Run as Administrator</span></label>
            <button class="btn btn-primary btn-sm" id="ov-save">${icon("check")} Save Changes</button>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><h3 class="panel-title">${icon("layers")} Quick Actions & Collections</h3></div>
          <div class="row-inline mb-2">
            <button class="btn btn-sm btn-secondary" id="ov-open-dir">${icon("folder")} Game Folder</button>
            <button class="btn btn-sm btn-secondary" id="ov-open-bin">${icon("folder")} Binaries Folder</button>
            <button class="btn btn-sm btn-secondary" id="ov-cover">${icon("image")} Cover Art Picker</button>
            <button class="btn btn-sm btn-secondary" id="ov-fetch-genres">${icon("sparkles")} Fetch Genres</button>
            <button class="btn btn-sm btn-secondary" id="ov-perf-est">${icon("chart")} Can I Run It?</button>
            <button class="btn btn-sm btn-secondary" id="ov-shortcut">${icon("shortcut")} Desktop Shortcut</button>
          </div>
          ${(g.developer || g.description || (g.genres || []).length) ? `
            <div class="notice notice-info mt-2" style="flex-direction:column;gap:4px">
              <div class="row-inline" style="gap:6px">
                ${(g.genres || []).map((gn) => `<span class="pill pill-accent">${esc(gn)}</span>`).join("")}
                ${g.developer ? `<span class="muted" style="font-size:11.5px">by ${esc(g.developer)}</span>` : ""}
                ${g.release_year ? `<span class="muted" style="font-size:11.5px">· ${esc(g.release_year)}</span>` : ""}
              </div>
              ${g.description ? `<p class="dim" style="font-size:11.5px;margin:2px 0 0">${esc(g.description)}</p>` : ""}
            </div>` : ""}
          <div class="field mt-2"><label>Genres &amp; Folders</label><div class="row-inline">${state.collections.map((c) => `<button class="filter-chip ${(g.collections || []).includes(c) ? "active" : ""}" data-tcol="${esc(c)}">${esc(c)}</button>`).join("")}</div></div>
          <div class="field mt-2"><label>Personal Notes</label><textarea id="ov-notes" class="textarea" style="font-family:var(--font-sans);min-height:80px" placeholder="Mod load order notes, boss tips…">${esc(g.notes || "")}</textarea></div>
          <div class="row-inline mt-2" style="justify-content:space-between"><span class="muted" style="font-size:11px">Added ${fmtDate(g.added_at)} · ${g.play_count || 0} sessions</span><button class="btn btn-danger btn-xs" id="ov-delete">${icon("trash")} Remove from Library</button></div>
        </div>
      </div>
      <div class="panel mt-2">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">${icon("rocket")} Launch Profiles (${(g.launch_profiles || []).length})</h3>
            <p class="panel-desc">Save alternate executables, launch flags, or admin modes (e.g. Couch 4K HDR vs Desk 1440p).</p>
          </div>
          <button class="btn btn-xs btn-primary" id="ov-add-profile">${icon("plus")} New Profile</button>
        </div>
        ${(g.launch_profiles || []).length ? `
          <div class="profile-list">
            ${(g.launch_profiles || []).map((pr) => `
              <div class="profile-row">
                <div class="profile-row-info">
                  <strong>${esc(pr.name)} ${pr.run_as_admin ? `<span class="pill" style="font-size:9.5px;padding:1px 5px">Admin</span>` : ""}</strong>
                  <span class="mono">${esc(pr.exe_path || g.exe_path)}${pr.launch_args ? ` · ${esc(pr.launch_args)}` : ""}</span>
                </div>
                <div class="row-inline" style="gap:5px">
                  <button class="btn btn-xs btn-play" data-pr-play="${esc(pr.id)}">${icon("play")} Launch</button>
                  <button class="btn btn-xs btn-secondary" data-pr-edit="${esc(pr.id)}">Edit</button>
                  <button class="btn btn-xs btn-ghost" data-pr-del="${esc(pr.id)}">${icon("trash")}</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<p class="muted" style="font-size:12px">No custom profiles yet — click <strong>New Profile</strong> to add one.</p>`}
      </div>
      <div class="panel mt-2">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">${icon("clock")} HowLongToBeat / Completion Estimate</h3>
            <p class="panel-desc">Track your progress against typical Main Story, Main + Extras, and Completionist hours.</p>
          </div>
          <div class="row-inline" style="gap:6px">
            <button class="btn btn-xs btn-secondary" id="ov-hltb-open">${icon("external")} Search on HLTB</button>
            <button class="btn btn-xs btn-primary" id="ov-hltb-edit">Edit Manually</button>
          </div>
        </div>
        ${g.hltb?.ok ? (() => {
          const playedH = Math.round(((g.playtime_sec || 0) / 3600) * 10) / 10;
          const mainH = Number(g.hltb.main_hrs || 0);
          const pct = mainH > 0 ? Math.min(100, Math.round((playedH / mainH) * 100)) : 0;
          return `
            <div class="hltb-grid">
              <div class="hltb-card"><div class="ht-lbl">Main Story</div><div class="ht-val">${mainH ? `${mainH}h` : "—"}</div></div>
              <div class="hltb-card"><div class="ht-lbl">Main + Extras</div><div class="ht-val">${g.hltb.extra_hrs ? `${g.hltb.extra_hrs}h` : "—"}</div></div>
              <div class="hltb-card"><div class="ht-lbl">Completionist</div><div class="ht-val">${g.hltb.comp_hrs ? `${g.hltb.comp_hrs}h` : "—"}</div></div>
            </div>
            ${mainH > 0 ? `
              <div class="mt-2">
                <div class="row-inline" style="justify-content:space-between;font-size:11px;margin-bottom:4px">
                  <span class="dim">Progress vs Main Story (${playedH}h / ${mainH}h)</span>
                  <span class="mono muted">${pct}%${g.hltb.manual ? " · Manual" : ""}</span>
                </div>
                <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
              </div>
            ` : ""}
          `;
        })() : `<p class="muted" style="font-size:12px">No completion estimate saved yet — click <strong>Search on HLTB</strong> to view times in your browser, then <strong>Edit Manually</strong>.</p>`}
      </div>
      <div class="panel mt-2">
        <div class="panel-head"><h3 class="panel-title">${icon("clock")} Play History</h3></div>
        ${history.length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Started</th><th>Duration</th><th>Profile</th><th>Exit Code</th><th>Backups</th></tr></thead><tbody>${history.map((s) => `<tr><td>${fmtDate(s.started_at)}</td><td><strong>${fmtPlaytime(s.duration_sec)}</strong></td><td>${s.profile_name ? `<span class="pill">${esc(s.profile_name)}</span>` : `<span class="muted">Default</span>`}</td><td class="mono muted">${s.exit_code ?? 0}${s.crashed ? ` <span class="pill pill-danger" style="font-size:9.5px">Crash?</span>` : ""}</td><td>${s.backup_pre ? `<span class="pill">Pre</span> ` : ""}${s.backup_post ? `<span class="pill pill-success">Post</span>` : (!s.backup_pre ? "—" : "")}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">No sessions recorded yet. Hit Play to start tracking!</p>`}
      </div>
    `;
    if ($("#ov-switch-detailed")) $("#ov-switch-detailed").onclick = () => applyUiMode("detailed", true);
    $("#ov-save").onclick = async () => {
      const r = await state.api.update_game(g.id, { title: $("#ov-title").value.trim() || g.title, status: $("#ov-status").value, launch_args: $("#ov-args").value, steam_appid: $("#ov-appid").value.trim(), exe_path: $("#ov-exe").value.trim(), nexus_url: $("#ov-nexus").value.trim(), run_as_admin: $("#ov-admin").checked, notes: $("#ov-notes").value });
      if (r.ok) { upsertGame(r.game); renderDetailHeader(); renderSidebar(); toast("Game settings saved!", "success"); }
    };
    $("#ov-pick-exe").onclick = async () => { const p = await state.api.pick_file("Select game executable", ["Executables (*.exe)", "All files (*.*)"]); if (p) $("#ov-exe").value = p; };
    $("#ov-resolve-nexus").onclick = async () => { toast("Checking Nexus Mods…", "info", 1800); const r = await state.api.resolve_nexus(g.id); if (r.ok) { upsertGame(r.game); $("#ov-nexus").value = r.url; toast(r.verified ? `Verified: ${r.slug}` : `Best match: ${r.slug}`, "success"); } };
    $("#ov-open-nexus").onclick = () => openMods(g.id);
    $("#ov-open-dir").onclick = () => state.api.open_in_explorer(g.install_dir);
    $("#ov-open-bin").onclick = () => state.api.open_in_explorer(g.binary_dir || g.install_dir);
    $("#ov-cover").onclick = () => openCoverPickerModal(g);
    $("#ov-fetch-genres").onclick = async () => {
      toast("Fetching genre details online…", "info", 1800);
      const r = await state.api.fetch_single_game_genres(g.id);
      if (r.ok && r.game) {
        upsertGame(r.game);
        const boot = await state.api.get_bootstrap();
        state.collections = boot.collections || state.collections;
        renderSidebar();
        renderDetailHeader();
        renderTabOverview(r.game, body, guard);
        toast(`Sorted into: ${(r.genres || []).join(", ")}`, "success");
      } else {
        toast(r.error || "Could not fetch genres online.", "error");
      }
    };
    $("#ov-shortcut").onclick = async () => { const r = await state.api.create_desktop_shortcut(g.id); toast(r.ok ? "Created Desktop shortcut!" : r.error, r.ok ? "success" : "error"); };
    if ($("#ov-perf-est")) $("#ov-perf-est").onclick = () => openPerfEstimatorModal(g);
    if ($("#ov-hltb-open")) $("#ov-hltb-open").onclick = () => {
      state.api.open_url(`https://howlongtobeat.com/?q=${encodeURIComponent(g.title || "")}`);
    };
    if ($("#ov-hltb-edit")) $("#ov-hltb-edit").onclick = () => openHltbEditModal(g, () => { renderDetailHeader(); renderTabOverview(getGame(g.id), body, guard); });
    if ($("#ov-add-profile")) $("#ov-add-profile").onclick = () => openLaunchProfileModal(g, null, () => { renderDetailHeader(); renderTabOverview(getGame(g.id), body, guard); });
    $$("[data-pr-play]", body).forEach((b) => { b.onclick = () => togglePlayGame(g.id, b.dataset.prPlay); });
    $$("[data-pr-edit]", body).forEach((b) => {
      b.onclick = () => {
        const pr = (g.launch_profiles || []).find((x) => x.id === b.dataset.prEdit);
        if (pr) openLaunchProfileModal(g, pr, () => { renderDetailHeader(); renderTabOverview(getGame(g.id), body, guard); });
      };
    });
    $$("[data-pr-del]", body).forEach((b) => {
      b.onclick = async () => {
        const r = await state.api.delete_launch_profile(g.id, b.dataset.prDel);
        if (r.ok && r.game) {
          upsertGame(r.game);
          renderDetailHeader();
          renderTabOverview(r.game, body, guard);
          toast("Profile removed", "info");
        }
      };
    });
    $("#ov-delete").onclick = async () => { await state.api.delete_game(g.id); state.games = state.games.filter((x) => x.id !== g.id); closeDetail(); toast(`Removed ${g.title}.`, "info"); };
    $$("[data-tcol]", body).forEach((btn) => { btn.onclick = async () => { const col = btn.dataset.tcol; const cur = new Set(g.collections || []); if (cur.has(col)) cur.delete(col); else cur.add(col); const r = await state.api.update_game(g.id, { collections: Array.from(cur) }); if (r.ok) { upsertGame(r.game); renderSidebar(); renderTabOverview(r.game, body); } }; });
  }

  // ---- COVER PICKER ----
  async function openCoverPickerModal(g) {
    openModal(`
      <div class="panel-head"><div><h3 class="panel-title">${icon("image")} Cover Art Picker — ${esc(g.title)}</h3><p class="panel-desc">Searches Steam Store, GOG Catalog, and SteamGridDB.</p></div><button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button></div>
      <div class="row-inline"><input id="cp-q" class="input" style="flex:1" value="${esc(g.title)}" /><button class="btn btn-primary btn-sm" id="cp-search">${icon("search")} Search</button><button class="btn btn-secondary btn-sm" id="cp-local">${icon("upload")} Local</button><button class="btn btn-secondary btn-sm" id="cp-auto">${icon("sparkles")} Auto</button></div>
      <div class="row-inline mt-2"><input id="cp-url" class="input" style="flex:1" placeholder="Or paste direct image URL (https://...)" /><button class="btn btn-ghost btn-sm" id="cp-apply-url">Use URL</button></div>
      <div id="cp-results" class="cover-search-grid mt-2"><div class="muted">Searching…</div></div>
    `);
    const runSearch = async () => {
      const box = $("#cp-results");
      box.innerHTML = `<div class="muted">Searching Steam / GOG…</div>`;
      const cands = await state.api.search_covers($("#cp-q").value.trim() || g.title);
      if (!cands.length) { box.innerHTML = `<div class="muted">No candidates found.</div>`; return; }
      box.innerHTML = cands.map((c, i) => `<div class="cover-cand" data-cand="${i}"><img src="${esc(c.cover_url || c.header_url)}" onerror="this.src='${esc(c.cover_fallback || c.header_url || "")}'" /><div class="cover-cand-cap"><strong>${esc(c.source)}</strong> · ${esc(c.name)}</div></div>`).join("");
      $$("[data-cand]", box).forEach((el) => { el.onclick = async () => { toast("Downloading artwork…", "info", 1800); const r = await state.api.apply_cover_candidate(g.id, cands[Number(el.dataset.cand)]); if (r.ok && r.game) { upsertGame(r.game); setAmbientAccent(r.game.accent_color); closeModal(); renderDetailHeader(); toast("Cover updated!", "success"); } else toast(r.error || "Download failed.", "error"); }; });
    };
    $("#cp-search").onclick = runSearch;
    $("#cp-q").onkeydown = (e) => { if (e.key === "Enter") runSearch(); };
    $("#cp-local").onclick = async () => { const r = await state.api.pick_local_cover(g.id, "cover"); if (!r.cancelled && r.ok) { upsertGame(r.game); setAmbientAccent(r.game.accent_color); closeModal(); renderDetailHeader(); toast("Custom cover applied!", "success"); } };
    $("#cp-auto").onclick = async () => { toast("Auto-fetching…", "info", 1600); const r = await state.api.fetch_game_cover(g.id); if (r.ok && r.game) { upsertGame(r.game); setAmbientAccent(r.game.accent_color); closeModal(); renderDetailHeader(); toast(`Fetched from ${r.source}!`, "success"); } };
    $("#cp-apply-url").onclick = async () => { const r = await state.api.set_url_cover(g.id, $("#cp-url").value.trim(), "cover"); if (r.ok && r.game) { upsertGame(r.game); setAmbientAccent(r.game.accent_color); closeModal(); renderDetailHeader(); toast("Cover set!", "success"); } else toast(r.error || "Failed.", "error"); };
    runSearch();
  }

  // ---- TAB 2: SAVES & BACKUPS ----
  async function renderTabSaves(g, body, guard = () => true) {
    const backups = await state.api.get_game_backups(g.id);
    if (!guard()) return;
    const paths = g.save_paths || [];
    body.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <div><h3 class="panel-title">${icon("folder")} Configured Save Paths</h3><p class="panel-desc">Checks <code>Users\\Public\\Documents</code>, <code>AppData</code>, <code>LocalLow</code>, <code>Saved Games</code>, <code>Documents\\My Games</code>, <code>ProgramData</code> & game folder.</p></div>
          <div class="row-inline">
            <label class="switch"><input type="checkbox" id="sv-auto" ${g.auto_backup !== false ? "checked" : ""} /><span class="switch-track"></span><span>Auto-Backup</span></label>
            <button class="btn btn-sm btn-primary" id="sv-scan">${icon("search")} Scan Save Paths</button>
            <button class="btn btn-sm btn-secondary" id="sv-add-manual">${icon("plus")} Add Folder</button>
          </div>
        </div>
        <div>${paths.length ? paths.map((p, idx) => `<div class="fx-card"><div class="fx-card-info" style="min-width:0;flex:1"><strong><span class="pill pill-accent">${esc(p.source || "Custom")}</span> ${esc(p.label || "")}</strong><div class="mono muted truncate" title="${esc(p.path)}">${esc(p.path)}</div></div><div class="row-inline"><button class="btn btn-xs btn-ghost" data-svopen="${esc(p.path)}">${icon("folder")}</button><button class="btn btn-xs btn-danger" data-svdel="${idx}">${icon("trash")}</button></div></div>`).join("") : `<div class="notice notice-warn">${icon("alert")}<div>No save path attached yet. Click <strong>Scan Save Paths</strong> to auto-detect.</div></div>`}</div>
        <div id="sv-discovered" class="mt-2"></div>
      </div>
      <div class="panel">
        <div class="panel-head">
          <div><h3 class="panel-title">${icon("shield")} Backup Snapshots (${backups.length})</h3><p class="panel-desc">Restoring always creates a safety snapshot of current saves first.</p></div>
          <div class="row-inline"><input id="sv-note" class="input" placeholder="Optional note" style="width:200px" /><button class="btn btn-sm btn-primary" id="sv-bak-now">${icon("save")} Backup Now</button></div>
        </div>
        ${backups.length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Date</th><th>Trigger</th><th>Files</th><th>Size</th><th>Note</th><th></th></tr></thead><tbody>${backups.map((b) => `<tr><td>${fmtDate(b.created_at)}</td><td><span class="pill ${b.pinned ? "pill-warning" : ""}">${b.pinned ? "PINNED · " : ""}${esc(b.trigger)}</span></td><td>${b.file_count}</td><td class="muted">${fmtBytes(b.zip_size)}</td><td class="dim">${esc(b.note || "—")}</td><td style="text-align:right;white-space:nowrap"><button class="btn btn-xs btn-ghost" data-bpin="${b.id}">${icon("pin")}</button> <button class="btn btn-xs btn-success" data-bres="${b.id}">${icon("restore")} Restore</button> <button class="btn btn-xs btn-danger" data-bdel="${b.id}">${icon("trash")}</button></td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">No backups created yet.</p>`}
      </div>
    `;
    $("#sv-auto").onchange = async (e) => { const r = await state.api.update_game(g.id, { auto_backup: e.target.checked }); if (r.ok) upsertGame(r.game); };
    $("#sv-scan").onclick = async () => {
      const box = $("#sv-discovered"); box.innerHTML = `<div class="dim">Scanning…</div>`;
      const cands = await state.api.discover_saves(g.id);
      if (!cands.length) { box.innerHTML = `<div class="notice">${icon("alert")}<span>No matching save folders found automatically. Check <strong>Backups & Saves → Public Documents Explorer</strong>.</span></div>`; return; }
      box.innerHTML = `<div class="panel-title mb-2" style="font-size:13px">Discovered Candidates (${cands.length})</div>` + cands.map((c, i) => `<div class="fx-card"><div class="fx-card-info" style="min-width:0;flex:1"><strong><span class="pill ${c.source.includes("Public") ? "pill-warning" : "pill-accent"}">${esc(c.source)}</span> ${esc(c.reason)} <span class="pill">${c.score}%</span></strong><div class="mono muted truncate">${esc(c.path)}</div><div class="muted" style="font-size:11px">${c.file_count} files · ${fmtBytes(c.size_bytes)} · ${fmtAgo(c.newest_mtime)}</div></div><button class="btn btn-sm btn-primary" data-addcand="${i}">${icon("plus")} Attach</button></div>`).join("");
      $$("[data-addcand]", box).forEach((btn) => { btn.onclick = async () => { const c = cands[Number(btn.dataset.addcand)]; const cur = [...(getGame(g.id).save_paths || [])]; if (cur.some((x) => x.path.toLowerCase() === c.path.toLowerCase())) return toast("Already attached.", "info"); cur.push({ path: c.path, label: c.reason, source: c.source, enabled: true }); const r = await state.api.update_game(g.id, { save_paths: cur }); if (r.ok) { upsertGame(r.game); toast("Save path attached!", "success"); renderTabSaves(r.game, body); } }; });
    };
    $("#sv-add-manual").onclick = async () => { const p = await state.api.pick_folder("Select save folder"); if (!p) return; const cur = [...(g.save_paths || []), { path: p, label: "Manual", source: "Custom", enabled: true }]; const r = await state.api.update_game(g.id, { save_paths: cur }); if (r.ok) { upsertGame(r.game); renderTabSaves(r.game, body); } };
    $$("[data-svopen]", body).forEach((b) => { b.onclick = () => state.api.open_in_explorer(b.dataset.svopen); });
    $$("[data-svdel]", body).forEach((b) => { b.onclick = async () => { const cur = [...(g.save_paths || [])]; cur.splice(Number(b.dataset.svdel), 1); const r = await state.api.update_game(g.id, { save_paths: cur }); if (r.ok) { upsertGame(r.game); renderTabSaves(r.game, body); } }; });
    $("#sv-bak-now").onclick = async () => { const res = await state.api.backup_game_now(g.id, $("#sv-note").value.trim(), true); toast(res.ok && !res.skipped ? `Backup created (${fmtBytes(res.backup.zip_size)})` : (res.reason || res.error), res.ok && !res.skipped ? "success" : "error"); renderTabSaves(getGame(g.id), body); };
    $$("[data-bpin]", body).forEach((b) => { b.onclick = async () => { await state.api.pin_game_backup(g.id, b.dataset.bpin); renderTabSaves(getGame(g.id), body); }; });
    $$("[data-bdel]", body).forEach((b) => { b.onclick = async () => { const r = await state.api.delete_game_backup(g.id, b.dataset.bdel); if (!r.ok) toast(r.error, "error"); renderTabSaves(getGame(g.id), body); }; });
    $$("[data-bres]", body).forEach((b) => { b.onclick = async () => { const r = await state.api.restore_game_backup(g.id, b.dataset.bres); toast(r.ok ? `Restored ${r.restored_files} files.` : r.error, r.ok ? "success" : "error"); renderTabSaves(getGame(g.id), body); }; });
  }

  // ---- TAB: PLAYSTATION-STYLE TROPHIES ----
  async function renderTabAchievements(g, body, guard = () => true) {
    const data = await state.api.get_achievements(g.id);
    if (!guard()) return;
    const f = state.achFilter || "all";
    const sortBy = state.achSort || "default";
    const items = data.items || [];
    const filtered = items.filter((it) => {
      if (f === "unlocked") return it.unlocked;
      if (f === "locked") return !it.unlocked;
      if (f === "manual") return it.unlocked && (it.is_manual || it.unlock_source === "Manual");
      if (f === "gold" || f === "silver" || f === "bronze") return it.grade === f;
      return true;
    });
    if (sortBy === "date_desc") {
      filtered.sort((a, b) => (b.unlocked_at || 0) - (a.unlocked_at || 0) || (b.unlocked ? 1 : 0) - (a.unlocked ? 1 : 0));
    } else if (sortBy === "date_asc") {
      filtered.sort((a, b) => {
        const ua = a.unlocked_at || 0, ub = b.unlocked_at || 0;
        if (ua && ub) return ua - ub;
        if (ua) return -1;
        if (ub) return 1;
        return 0;
      });
    } else if (sortBy === "rarity") {
      filtered.sort((a, b) => (a.global_percent ?? 999) - (b.global_percent ?? 999));
    } else if (sortBy === "unlocked") {
      filtered.sort((a, b) => (b.unlocked ? 1 : 0) - (a.unlocked ? 1 : 0) || (b.unlocked_at || 0) - (a.unlocked_at || 0));
    } else if (sortBy === "name") {
      filtered.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
    }
    const ec = data.earned_counts || { platinum: 0, gold: 0, silver: 0, bronze: 0 };
    const tc = data.total_counts || { platinum: 0, gold: 0, silver: 0, bronze: 0 };
    const plat = data.platinum;
    const syncText = data.synced
      ? `Synced from <strong>${esc(data.source)}</strong>${data.appid ? ` (AppID <code>${esc(data.appid)}</code>)` : ""} · ${fmtAgo(data.synced_at)}`
      : "Sync titles, descriptions, icons &amp; rarity from Steam — automatically graded into Platinum, Gold, Silver &amp; Bronze.";

    body.innerHTML = `
      ${plat ? `
        <div class="plat-banner ${plat.unlocked ? "unlocked" : ""}">
          <div class="plat-ico">${trophyIcon("platinum")}</div>
          <div style="flex:1;min-width:0">
            <div class="row-inline" style="gap:8px">
              <strong style="font-size:15px">${esc(plat.name)}</strong>
              <span class="grade-badge platinum">${plat.unlocked ? "EARNED ✓" : "LOCKED"} · +300 PTS</span>
            </div>
            <p class="dim" style="font-size:12px;margin:2px 0 0">${esc(plat.description)}${plat.unlocked && plat.unlocked_at ? ` · Earned ${fmtDate(plat.unlocked_at)}` : ` · ${data.regular_unlocked} / ${data.regular_total} trophies completed`}</p>
          </div>
          <div class="trophy-mini-row" style="font-size:12px">
            <span>${trophyIcon("gold")} ${ec.gold}/${tc.gold}</span>
            <span>${trophyIcon("silver")} ${ec.silver}/${tc.silver}</span>
            <span>${trophyIcon("bronze")} ${ec.bronze}/${tc.bronze}</span>
          </div>
        </div>
      ` : ""}

      <div class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">${icon("trophy")} Trophies (${data.unlocked} / ${data.total})</h3>
            <p class="panel-desc">${syncText}</p>
          </div>
          <span class="pill pill-accent mono">${data.percent}% · ${data.earned_points || 0} / ${data.total_points || 0} pts</span>
        </div>

        <div class="row-inline mb-2" style="gap:8px">
          <input id="ach-appid" class="input mono" style="width:155px" placeholder="Steam AppID (auto)" value="${esc(data.appid || g.steam_appid || "")}" />
          <button class="btn btn-sm btn-primary" id="ach-sync">${icon("refresh")} Sync from Steam</button>
          <button class="btn btn-sm btn-secondary" id="ach-link">${icon("folder")} Link File</button>
          <button class="btn btn-sm btn-secondary" id="ach-import">${icon("upload")} Import JSON</button>
          ${data.emulator_label ? `<span class="pill">${esc(data.emulator_label)}</span>` : ""}
        </div>

        <div class="progress-bar mb-2"><div class="progress-fill" style="width:${data.percent}%${plat?.unlocked ? ";background:#9ad0ff" : ""}"></div></div>

        ${data.local_sources?.length ? `<div class="notice notice-ok mt-2">${icon("check")}<div>Detected local unlock file(s): ${data.local_sources.map((s) => `<code class="mono">${esc(s)}</code>`).join(" · ")}</div></div>` : `<div class="notice notice-info mt-2">${icon("info")}<div>Reads <code>achievements.json</code> / <code>achievements.ini</code> from CODEX, RUNE, Goldberg/GSE, FLT, TENOKE &amp; SmartSteamEmu automatically. Click any trophy to mark it earned (unlocks Platinum automatically at 100%).</div></div>`}

        ${items.length ? `
          <div class="ach-controls-bar mt-2">
            <div class="filter-chips" style="margin-bottom:0">
              <button class="filter-chip ${f === "all" ? "active" : ""}" data-af="all">All (${items.length})</button>
              <button class="filter-chip ${f === "gold" ? "active" : ""}" data-af="gold">Gold (${items.filter((x) => x.grade === "gold").length})</button>
              <button class="filter-chip ${f === "silver" ? "active" : ""}" data-af="silver">Silver (${items.filter((x) => x.grade === "silver").length})</button>
              <button class="filter-chip ${f === "bronze" ? "active" : ""}" data-af="bronze">Bronze (${items.filter((x) => x.grade === "bronze").length})</button>
              <button class="filter-chip ${f === "unlocked" ? "active" : ""}" data-af="unlocked">Earned (${items.filter((x) => x.unlocked).length})</button>
              <button class="filter-chip ${f === "manual" ? "active" : ""}" data-af="manual">Manual (${items.filter((x) => x.unlocked && (x.is_manual || x.unlock_source === "Manual")).length})</button>
              <button class="filter-chip ${f === "locked" ? "active" : ""}" data-af="locked">Unearned (${items.filter((x) => !x.unlocked).length})</button>
            </div>
            <select id="ach-sort" class="select" style="width:205px;height:30px;font-size:12px">
              <option value="default" ${sortBy === "default" ? "selected" : ""}>Sort: Default Order</option>
              <option value="date_desc" ${sortBy === "date_desc" ? "selected" : ""}>Sort: Date Acquired (Newest)</option>
              <option value="date_asc" ${sortBy === "date_asc" ? "selected" : ""}>Sort: Date Acquired (Oldest)</option>
              <option value="rarity" ${sortBy === "rarity" ? "selected" : ""}>Sort: Rarity (Rarest First)</option>
              <option value="unlocked" ${sortBy === "unlocked" ? "selected" : ""}>Sort: Earned First</option>
              <option value="name" ${sortBy === "name" ? "selected" : ""}>Sort: Name (A–Z)</option>
            </select>
          </div>
          <div class="ach-grid mt-2">
            ${filtered.map((a) => {
              const isManual = !!(a.unlocked && (a.is_manual || a.unlock_source === "Manual"));
              return `
              <div class="ach-card clickable grade-${a.grade} ${a.unlocked ? "unlocked" : ""} ${isManual ? "is-manual" : ""}" data-achtog="${esc(a.id)}" data-achun="${a.unlocked ? "1" : "0"}" title="${isManual ? "Manually unlocked — click to undo" : "Click to toggle earned state"}">
                ${a.icon ? `<img class="ach-icon-img" src="${esc(a.icon)}" loading="lazy" alt="" onerror="this.style.display='none'" />` : `<div class="ach-ico">${trophyIcon(a.grade)}</div>`}
                <div class="ach-info" style="min-width:0;flex:1">
                  <div class="row-inline" style="justify-content:space-between;flex-wrap:nowrap;gap:4px">
                    <strong class="truncate">${esc(a.name)} ${a.unlocked ? "✓" : ""}</strong>
                    <span class="ach-grade-pip" title="${esc(a.grade)} (+${a.points} pts)">${trophyIcon(a.grade)}</span>
                  </div>
                  <span>${esc(a.description || "No description provided.")}</span>
                  <div class="ach-meta-row">
                    <span class="grade-badge ${a.grade}">${esc(a.grade)} · +${a.points}</span>
                    ${a.global_percent !== null && a.global_percent !== undefined ? `<span class="ach-rarity">${esc(a.rarity_label)} ${Number(a.global_percent).toFixed(1)}%</span>` : ""}
                    ${isManual
                      ? `<span class="ach-manual-pill" title="Unlocked manually in Kestrel">Manual</span>`
                      : (a.unlock_source ? `<span class="pill pill-success" style="font-size:10px;padding:1px 6px">${esc(a.unlock_source)}</span>` : "")}
                  </div>
                  ${a.unlocked && a.unlocked_at ? `<span class="ach-date">${isManual ? "Marked" : "Earned"} ${fmtDate(a.unlocked_at)}</span>` : ""}
                </div>
              </div>
            `;
            }).join("")}
          </div>
        ` : ""}
      </div>

      <div class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">${icon("star")} Custom Trophies (${(data.custom || []).length})</h3>
            <p class="panel-desc">Add your own Bronze, Silver, or Gold trophies — they count toward your Trophy Level and Platinum.</p>
          </div>
        </div>
        <div class="row-inline mb-2">
          <input id="ach-name" class="input" style="flex:1" placeholder="Trophy title (e.g. Beat on Hard)" />
          <input id="ach-desc" class="input" style="flex:1" placeholder="Requirement (optional)" />
          <select id="ach-grade" class="select" style="width:120px">
            <option value="bronze">Bronze (+15)</option>
            <option value="silver">Silver (+30)</option>
            <option value="gold">Gold (+90)</option>
          </select>
          <button class="btn btn-sm btn-primary" id="ach-add">${icon("plus")} Add</button>
        </div>
        ${(data.custom || []).length ? `
          <div class="ach-grid">
            ${data.custom.map((a) => `
              <div class="ach-card clickable grade-${a.grade} ${a.unlocked ? "unlocked is-manual" : ""}" style="justify-content:space-between">
                <div class="row-inline" style="flex:1;min-width:0" data-cachtog="${esc(a.id)}">
                  <div class="ach-ico">${trophyIcon(a.grade)}</div>
                  <div class="ach-info" style="min-width:0">
                    <strong>${esc(a.name)} ${a.unlocked ? "✓" : ""}</strong>
                    <span>${esc(a.description || `${a.grade} · +${a.points} pts`)}</span>
                    ${a.unlocked ? `<div class="ach-meta-row"><span class="ach-manual-pill">Manual</span>${a.unlocked_at ? `<span class="ach-date" style="margin:0">${fmtDate(a.unlocked_at)}</span>` : ""}</div>` : ""}
                  </div>
                </div>
                <button class="btn btn-xs btn-ghost" data-cachdel="${esc(a.id)}">${icon("trash")}</button>
              </div>
            `).join("")}
          </div>
        ` : `<p class="muted" style="font-size:12px">No custom trophies yet.</p>`}
      </div>
    `;

    $("#ach-sync").onclick = async () => {
      const btn = $("#ach-sync");
      const overrideId = $("#ach-appid").value.trim();
      btn.disabled = true;
      btn.innerHTML = `${icon("refresh")} Syncing…`;
      const r = await state.api.sync_achievements(g.id, overrideId);
      if (r.ok) {
        if (r.appid && r.appid !== g.steam_appid) {
          const fresh = await state.api.get_game_record(g.id);
          if (fresh) upsertGame(fresh);
          renderDetailHeader();
        }
        refreshTrophyBadge();
        toast(`Synced ${r.count} trophies from ${r.source}!`, "success");
        renderTabAchievements(getGame(g.id), body, guard);
      } else {
        btn.disabled = false;
        btn.innerHTML = `${icon("refresh")} Sync from Steam`;
        toast(r.error || "Could not sync trophies from Steam.", "error", 5200);
      }
    };
    $("#ach-link").onclick = async () => {
      const r = await state.api.link_achievement_file(g.id);
      if (r.cancelled) return;
      if (r.ok) { toast("Linked achievement file!", "success"); renderTabAchievements(getGame(g.id), body, guard); }
      else toast(r.error || "Could not link file.", "error");
    };
    $("#ach-import").onclick = async () => {
      const r = await state.api.import_trophies_json(g.id);
      if (r.cancelled) return;
      if (r.ok) {
        refreshTrophyBadge();
        toast(`Imported ${r.count} trophies from ${r.source}!`, "success");
        renderTabAchievements(getGame(g.id), body, guard);
      } else {
        toast(r.error || "Import failed.", "error");
      }
    };
    $$("[data-af]", body).forEach((b) => { b.onclick = () => { state.achFilter = b.dataset.af; renderTabAchievements(g, body, guard); }; });
    if ($("#ach-sort")) $("#ach-sort").onchange = (e) => { state.achSort = e.target.value; renderTabAchievements(g, body, guard); };
    $$("[data-achtog]", body).forEach((el) => {
      el.onclick = async () => {
        const r = await state.api.toggle_achievement(g.id, el.dataset.achtog, el.dataset.achun === "1");
        if (r.ok && r.unlocked && r.trophy) showTrophyToast(r.trophy, g.title);
        if (r.ok && r.platinum_unlocked && r.platinum) {
          setTimeout(() => showTrophyToast(r.platinum, g.title), 650);
        }
        refreshTrophyBadge();
        renderTabAchievements(getGame(g.id), body, guard);
      };
    });
    $("#ach-add").onclick = async () => {
      const n = $("#ach-name").value.trim();
      if (!n) return;
      await state.api.add_custom_achievement(g.id, n, $("#ach-desc").value.trim(), $("#ach-grade").value);
      refreshTrophyBadge();
      renderTabAchievements(g, body, guard);
    };
    $$("[data-cachtog]", body).forEach((el) => {
      el.onclick = async () => {
        const r = await state.api.toggle_custom_achievement(g.id, el.dataset.cachtog);
        if (r.ok && r.item?.unlocked) showTrophyToast(r.item, g.title);
        if (r.ok && r.platinum_unlocked && r.platinum) setTimeout(() => showTrophyToast(r.platinum, g.title), 650);
        refreshTrophyBadge();
        renderTabAchievements(getGame(g.id), body, guard);
      };
    });
    $$("[data-cachdel]", body).forEach((el) => {
      el.onclick = async () => {
        await state.api.delete_custom_achievement(g.id, el.dataset.cachdel);
        refreshTrophyBadge();
        renderTabAchievements(g, body, guard);
      };
    });
  }

  // ---- UNIFIED TAB: OPTISCALER & DLSS STUDIO (SR + Scale + FG + RR + FSR4 NVIDIA + DLSS Swapper!) ----
  const SR_PRESET_BAR = [
    ["auto", "Auto"], ["13", "M"], ["12", "L"], ["11", "K"], ["10", "J"],
    ["6", "F"], ["5", "E"], ["4", "D"], ["3", "C"], ["2", "B"], ["1", "A"],
  ];
  const RR_PRESET_BAR = [
    ["auto", "Auto"], ["5", "E"], ["4", "D"], ["3", "C"], ["2", "B"], ["1", "A"],
  ];
  const QUALITY_TIERS = [
    { key: "dlaa", label: "DLAA", defaultPct: 100 },
    { key: "ultra_quality", label: "Ultra Quality", defaultPct: 77 },
    { key: "quality", label: "Quality", defaultPct: 67 },
    { key: "balanced", label: "Balanced", defaultPct: 59 },
    { key: "performance", label: "Performance", defaultPct: 50 },
    { key: "ultra_performance", label: "Ultra Performance", defaultPct: 33 },
  ];

  async function renderTabOptiScaler(g, body, guard = () => true) {
    const [st, scan, vault] = await Promise.all([
      state.api.get_optiscaler_status(g.id),
      state.api.scan_dlss(g.id),
      state.api.get_dlss_vault(),
    ]);
    if (!guard()) return;
    state.dlssVault = vault || [];
    const s = state.settings;
    const stu = st.studio || {};
    const sc = st.scale_overrides || {};
    const mf = st.manifest || {};
    const sub = state.studioSubtab || (st.installed ? "sr" : "install");

    const pctFromRatio = (raw, fallback) => {
      const f = parseFloat(raw);
      return Number.isFinite(f) && f >= 1 ? Math.max(33, Math.min(100, Math.round(100 / f))) : fallback;
    };
    const ratioFromPct = (pct, safeDlaa) => (pct >= 100 ? (safeDlaa ? "1.01" : "1.0") : (100 / Math.max(25, Math.min(100, pct))).toFixed(2));
    const pillBarHtml = (group, choices, activeVal) => {
      const cur = String(activeVal || "auto").toLowerCase();
      return `<div class="preset-pill-bar" data-pbar="${group}">${choices.map(([val, lbl]) => `<button type="button" class="preset-pill ${cur === val || (cur === "0" && val === "auto") ? "active" : ""}" data-pval="${val}">${lbl}</button>`).join("")}</div>`;
    };

    const draft = {
      sr_mode: st.ini_path ? (stu.sr_mode || "off") : ((state.studioSrModeDraft && state.studioSrModeDraft[g.id]) || stu.sr_mode || "off"),
      sr_all: stu.sr_all || (String(s.dlss_default_preset || "11") !== "0" ? String(s.dlss_default_preset) : "auto"),
      sr_dlaa: stu.sr_dlaa || "auto",
      sr_ultra_quality: stu.sr_ultra_quality || "auto",
      sr_quality: stu.sr_quality || "auto",
      sr_balanced: stu.sr_balanced || "auto",
      sr_performance: stu.sr_performance || "auto",
      sr_ultra_performance: stu.sr_ultra_performance || "auto",
      global_ratio: sc.global_value && sc.global_value !== "auto" ? sc.global_value : "1.50",
      scale_dlaa: sc.dlaa || "auto",
      scale_ultra_quality: sc.ultra_quality || "auto",
      scale_quality: sc.quality || "auto",
      scale_balanced: sc.balanced || "auto",
      scale_performance: sc.performance || "auto",
      scale_ultra_performance: sc.ultra_performance || "auto",
      drs_lock: stu.sr_mode === "off" ? true : !!(sc.drs_min_override || sc.drs_max_override),
      safe_dlaa: s.opti_default_safe_dlaa !== false,
      output_enabled: !!sc.output_enabled,
      output_multiplier: sc.output_multiplier || "1.0",
      sharpness_override: !!stu.sharpness_override,
      sharpness: stu.sharpness || "0.30",
      dx12_upscaler: stu.dx12_upscaler || s.opti_default_upscaler || "auto",
      vulkan_upscaler: stu.vulkan_upscaler || "auto",
      fsr4_nvidia_enabled: st.ini_path ? !!stu.fsr4_nvidia_enabled : !!s.opti_default_fsr4_nvidia,
      fsr4_mode: stu.fsr4_mode || "fsr31",
      fsr4_nonlinear: !!stu.fsr4_nonlinear,
      fg_type: stu.fg_type || "auto",
      fg_input: stu.fg_input || "auto",
      fg_output: stu.fg_output || "auto",
      fg_enabled: !!stu.fg_enabled,
      fg_multiplier: stu.fg_multiplier || "auto",
      fg_preset: stu.fg_preset || "auto",
      fg_dynamic_mfg: !!stu.fg_dynamic_mfg,
      fg_hudfix: !!stu.fg_hudfix,
      fg_hudfix_limit: stu.fg_hudfix_limit || "1",
      fg_async: !!stu.fg_async,
      fg_scale_depth: !!stu.fg_scale_depth,
      fg_resource_flip: !!stu.fg_resource_flip,
      framerate_limit: stu.framerate_limit || "auto",
      rr_override: !!stu.rr_override,
      rr_all: stu.rr_all || "auto",
      rr_dlaa: stu.rr_dlaa || "auto",
      rr_quality: stu.rr_quality || "auto",
      rr_balanced: stu.rr_balanced || "auto",
      rr_performance: stu.rr_performance || "auto",
      rr_ultra_performance: stu.rr_ultra_performance || "auto",
      nr_enabled: stu.nr_enabled ?? (s.opti_default_enable_nr !== false),
      nr_scale: stu.nr_scale || "1.0",
      nr_interval: stu.nr_interval || "1",
      nr_before_upscaler: stu.nr_before_upscaler !== false,
      nr_anti_ghosting: stu.nr_anti_ghosting !== false,
    };

    const subtabNav = `
      <div class="studio-subtabs">
        <button type="button" class="studio-subtab ${sub === "sr" ? "active" : ""}" data-ssub="sr">${icon("sliders")} Super Res &amp; FSR 4</button>
        <button type="button" class="studio-subtab ${sub === "fg_rr" ? "active" : ""}" data-ssub="fg_rr">${icon("layers")} Frame Gen &amp; Ray Recon</button>
        <button type="button" class="studio-subtab ${sub === "install" ? "active" : ""}" data-ssub="install">${icon("sparkles")} Install &amp; Proxy</button>
        <button type="button" class="studio-subtab ${sub === "swapper" ? "active" : ""}" data-ssub="swapper">${icon("download")} DLSS Swapper</button>
        <button type="button" class="studio-subtab ${sub === "raw" ? "active" : ""}" data-ssub="raw">${icon("fileText")} Raw INI</button>
      </div>
    `;

    let panelHtml = "";
    if (sub === "sr") {
      const globalPct = pctFromRatio(draft.global_ratio, 67);
      panelHtml = `
        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("sliders")} DLSS Super Resolution — Model &amp; Scale</h3>
              <p class="panel-desc">Writes unified <code>[DLSS]</code>, <code>[UpscaleRatio]</code>, <code>[QualityOverrides]</code>, <code>[Sharpness]</code>, <code>[Upscalers]</code> &amp; <code>[FSR]</code> sections into <code>OptiScaler.ini</code>.</p>
            </div>
            <div class="row-inline">
              <label class="switch"><input type="checkbox" id="st-safe-dlaa" ${draft.safe_dlaa ? "checked" : ""} /><span class="switch-track"></span><span>Safe DLAA (<code>1.01×</code>)</span></label>
              <label class="switch"><input type="checkbox" id="st-drs-lock" ${draft.drs_lock ? "checked" : ""} /><span class="switch-track"></span><span>DRS Lock</span></label>
            </div>
          </div>

          <div class="sr-mode-grid">
            ${[
              ["off", "Game Default", "No preset or resolution override"],
              ["preset_only", "1 · Preset Only", "Override DLSS model across all modes"],
              ["global_scale_preset", "2 · Global Scale + Preset", "One custom % slider & model for all"],
              ["per_quality", "3 · Per-Quality Model & Scale", "Customize each tier independently"],
            ].map(([id, t, d]) => `<button type="button" class="sr-mode-card ${draft.sr_mode === id ? "active" : ""}" data-srmode="${id}"><strong>${t}</strong><span>${d}</span></button>`).join("")}
          </div>

          <div id="st-sr-body">
            ${(draft.sr_mode === "preset_only" || draft.sr_mode === "global_scale_preset") ? `
              <div class="pq-card mb-2">
                <div class="pq-card-head"><strong>Global Model Preset</strong><span class="muted" style="font-size:11px">K = DLSS 4 · M/L = DLSS 4.5 FP8</span></div>
                ${pillBarHtml("sr_all", SR_PRESET_BAR, draft.sr_all)}
                ${draft.sr_mode === "global_scale_preset" ? `
                  <div class="pq-scale-row mt-2">
                    <span class="muted" style="font-size:11.5px;min-width:62px">Scale %</span>
                    <input type="range" id="st-global-slider" min="33" max="100" step="1" value="${globalPct}" />
                    <span id="st-global-readout" class="pq-scale-readout">${globalPct}% (${ratioFromPct(globalPct, draft.safe_dlaa)}×)</span>
                  </div>
                ` : ""}
              </div>
            ` : draft.sr_mode === "per_quality" ? `
              <div class="pq-grid">
                ${QUALITY_TIERS.map((q) => {
                  const sVal = draft[`scale_${q.key}`];
                  const curPct = pctFromRatio(sVal, q.defaultPct);
                  return `<div class="pq-card">
                    <div class="pq-card-head"><strong>${esc(q.label)}</strong><span class="muted mono" style="font-size:10.5px">Model + Scale</span></div>
                    ${pillBarHtml(`sr_${q.key}`, SR_PRESET_BAR, draft[`sr_${q.key}`])}
                    <div class="pq-scale-row">
                      <input type="range" min="33" max="100" step="1" value="${curPct}" data-qslider="${q.key}" />
                      <span class="pq-scale-readout" id="qs-read-${q.key}">${sVal && sVal !== "auto" ? `${curPct}% (${sVal}×)` : `Auto (${q.defaultPct}%)`}</span>
                    </div>
                  </div>`;
                }).join("")}
              </div>
            ` : `<div class="notice notice-info">${icon("info")}<div>Game Default active — choose mode <strong>1</strong>, <strong>2</strong>, or <strong>3</strong> above to override DLSS SR models and resolution scale.</div></div>`}
          </div>

          <div class="fsr4-box mt-3">
            <div class="panel-head" style="margin-bottom:6px">
              <div>
                <h4 class="panel-title" style="font-size:13.5px">${icon("sparkles")} FSR 4 for NVIDIA (RTX) Cards</h4>
                <p class="panel-desc" style="margin:2px 0 0">Forces <code>Fsr4Update=true</code> + <code>Fsr4GpuSupport=2</code> to bypass AMD RDNA4 hardware checks on RTX 20/30/40/50 GPUs.</p>
              </div>
              <label class="switch"><input type="checkbox" id="st-fsr4-on" ${draft.fsr4_nvidia_enabled ? "checked" : ""} /><span class="switch-track"></span><span>Enable FSR 4</span></label>
            </div>
            <div class="field-grid mt-2" style="align-items:end">
              <div class="field"><label>FSR 4 Injection Mode</label>
                <select id="st-fsr4-mode" class="select">
                  <option value="fsr31" ${draft.fsr4_mode === "fsr31" ? "selected" : ""}>FSR 3.1 + Fsr4Update (Recommended)</option>
                  <option value="fsr4" ${draft.fsr4_mode === "fsr4" ? "selected" : ""}>Direct Dx12Upscaler = fsr4</option>
                </select>
              </div>
              <label class="switch" style="padding-bottom:6px"><input type="checkbox" id="st-fsr4-nl" ${draft.fsr4_nonlinear ? "checked" : ""} /><span class="switch-track"></span><span>Non-Linear sRGB Input (Fix HUD/Cutscenes)</span></label>
            </div>
            <div class="notice notice-warn mt-2" style="font-size:11.5px">${icon("alert")}<div><strong>Experimental — Worse quality than DLSS:</strong> Enabling FSR 4 on NVIDIA RTX cards uses an unofficial bypass. Expect <strong>lower image quality</strong> (more shimmering/artifacts), possible instability, and potentially lower performance compared to native DLSS.</div></div>
            <p class="muted" style="font-size:11px;margin:8px 0 0">Place your FSR 4 INT8 <code>amd_fidelityfx_upscaler_dx12.dll</code> beside the game executable and select DLSS or FSR 2/3 in-game.</p>
          </div>

          <div class="field-grid mt-3" style="align-items:end">
            <div class="field"><label>DX12 Upscaler</label><select id="st-dx12-up" class="select">${["auto", "dlss", "xess", "fsr31", "fsr4", "fsr22"].map((u) => `<option value="${u}" ${draft.dx12_upscaler === u ? "selected" : ""}>${u}</option>`).join("")}</select></div>
            <div class="field"><label>Vulkan Upscaler</label><select id="st-vk-up" class="select">${["auto", "dlss", "xess", "fsr31", "fsr22"].map((u) => `<option value="${u}" ${draft.vulkan_upscaler === u ? "selected" : ""}>${u}</option>`).join("")}</select></div>
            <div class="field"><label>Sharpening Override (<span id="st-sharp-val">${draft.sharpness}</span>)</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <label class="switch"><input type="checkbox" id="st-sharp-on" ${draft.sharpness_override ? "checked" : ""} /><span class="switch-track"></span></label>
                <input id="st-sharp" type="range" min="0" max="1" step="0.05" value="${draft.sharpness}" style="flex:1;accent-color:var(--accent)" />
              </div>
            </div>
          </div>

          <div class="field-grid mt-3" style="align-items:end">
            <label class="switch"><input type="checkbox" id="st-nr-on" ${draft.nr_enabled ? "checked" : ""} /><span class="switch-track"></span><span>DLSS 5 Neural Rendering</span></label>
            <div class="field"><label>NR Res Scale</label><input id="st-nr-scale" class="input mono" value="${esc(draft.nr_scale)}" /></div>
            <div class="field"><label>NR Interval Pass</label><input id="st-nr-int" type="number" min="1" max="4" class="input mono" value="${esc(draft.nr_interval)}" /></div>
          </div>

          <div class="row-inline mt-3" style="justify-content:flex-end">
            <button class="btn btn-primary" id="st-save-all">${icon("check")} Save OptiScaler &amp; DLSS Settings</button>
          </div>
        </div>
      `;
    } else if (sub === "fg_rr") {
      panelHtml = `
        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("layers")} Frame Generation (FG) — Preset, Multiplier &amp; OptiFG</h3>
              <p class="panel-desc">Controls <code>[FrameGen]</code>, <code>[OptiFG]</code>, <code>[DLSSG]</code>, and <code>[Framerate]</code> in <code>OptiScaler.ini</code>.</p>
            </div>
            <label class="switch"><input type="checkbox" id="st-fg-en" ${draft.fg_enabled ? "checked" : ""} /><span class="switch-track"></span><span>OptiFG Enabled</span></label>
          </div>

          <div class="field mb-2">
            <label>Quick FG Profile</label>
            <div class="row-inline">
              <button type="button" class="btn btn-xs btn-secondary" data-fgprof="auto">Auto / Native</button>
              <button type="button" class="btn btn-xs btn-secondary" data-fgprof="optifg-ue">OptiFG · Unreal Engine</button>
              <button type="button" class="btn btn-xs btn-secondary" data-fgprof="optifg-rr">OptiFG + RR Depth Fix</button>
              <button type="button" class="btn btn-xs btn-secondary" data-fgprof="nukems">Nukem DLSSG → FSR3</button>
              <button type="button" class="btn btn-xs btn-secondary" data-fgprof="xefg">OptiFG → XeFG</button>
            </div>
          </div>

          <div class="field mb-3">
            <label>Frame Generation Multiplier (Multi-Frame Gen)</label>
            <div class="mfg-bar">
              ${[["auto", "Auto"], ["1", "2× (1 interp)"], ["2", "3× MFG (2 interp)"], ["3", "4× MFG (3 interp)"]].map(([v, lbl]) => `<button type="button" class="mfg-btn ${draft.fg_multiplier === v ? "active" : ""}" data-mfg="${v}">${lbl}</button>`).join("")}
            </div>
          </div>

          <div class="field-grid">
            <div class="field"><label>FG Type</label><select id="st-fg-type" class="select">${["auto", "nofg", "optifg", "nukems"].map((v) => `<option value="${v}" ${draft.fg_type === v ? "selected" : ""}>${v}</option>`).join("")}</select></div>
            <div class="field"><label>FG Input</label><select id="st-fg-in" class="select">${["auto", "dlssg", "fsrfg", "xefg", "upscaler", "nvngxfg"].map((v) => `<option value="${v}" ${draft.fg_input === v ? "selected" : ""}>${v}</option>`).join("")}</select></div>
            <div class="field"><label>FG Output</label><select id="st-fg-out" class="select">${["auto", "fsrfg", "xefg", "dlssg"].map((v) => `<option value="${v}" ${draft.fg_output === v ? "selected" : ""}>${v}</option>`).join("")}</select></div>
            <div class="field"><label>DLSS-G Preset</label><select id="st-fg-preset" class="select">${[["auto", "Auto"], ["1", "Preset A"], ["2", "Preset B"], ["3", "Preset C"]].map(([v, lbl]) => `<option value="${v}" ${draft.fg_preset === v ? "selected" : ""}>${lbl}</option>`).join("")}</select></div>
            <div class="field"><label>Framerate Limit (FPS, auto = off)</label><input id="st-fps-lim" class="input mono" value="${esc(draft.framerate_limit)}" placeholder="auto" /></div>
            <div class="field"><label>HUDFix Limit</label><input id="st-hud-lim" type="number" min="1" max="30" class="input mono" value="${esc(draft.fg_hudfix_limit)}" /></div>
          </div>

          <div class="field-grid mt-2">
            <label class="switch"><input type="checkbox" id="st-fg-dmfg" ${draft.fg_dynamic_mfg ? "checked" : ""} /><span class="switch-track"></span><span>Dynamic MFG</span></label>
            <label class="switch"><input type="checkbox" id="st-fg-hud" ${draft.fg_hudfix ? "checked" : ""} /><span class="switch-track"></span><span>HUDFix</span></label>
            <label class="switch"><input type="checkbox" id="st-fg-async" ${draft.fg_async ? "checked" : ""} /><span class="switch-track"></span><span>Allow Async Compute</span></label>
            <label class="switch"><input type="checkbox" id="st-fg-sd" ${draft.fg_scale_depth ? "checked" : ""} /><span class="switch-track"></span><span>ScaleDepth (RR Depth Fix)</span></label>
            <label class="switch"><input type="checkbox" id="st-fg-rf" ${draft.fg_resource_flip ? "checked" : ""} /><span class="switch-track"></span><span>ResourceFlip</span></label>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("sparkles")} Ray Reconstruction (RR / <code>[DLSSD]</code>) Presets</h3>
              <p class="panel-desc">Override the DLSS Ray Reconstruction denoiser model globally or per quality preset.</p>
            </div>
            <label class="switch"><input type="checkbox" id="st-rr-on" ${draft.rr_override ? "checked" : ""} /><span class="switch-track"></span><span>RR Override Enabled</span></label>
          </div>
          <div class="pq-card mb-2">
            <div class="pq-card-head"><strong>All Modes (Global RR Preset)</strong><span class="muted" style="font-size:11px">E = Latest · D = Classic Transformer</span></div>
            ${pillBarHtml("rr_all", RR_PRESET_BAR, draft.rr_all)}
          </div>
          <div class="pq-grid">
            ${[["dlaa", "DLAA"], ["quality", "Quality"], ["balanced", "Balanced"], ["performance", "Performance"], ["ultra_performance", "Ultra Performance"]].map(([k, lbl]) => `
              <div class="pq-card">
                <div class="pq-card-head"><strong>${lbl}</strong></div>
                ${pillBarHtml(`rr_${k}`, RR_PRESET_BAR, draft[`rr_${k}`])}
              </div>
            `).join("")}
          </div>
          <div class="row-inline mt-3" style="justify-content:flex-end">
            <button class="btn btn-primary" id="st-save-all">${icon("check")} Save FG &amp; RR Settings</button>
          </div>
        </div>
      `;
    } else if (sub === "install") {
      panelHtml = `
        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("sparkles")} OptiScaler ${st.installed ? `<span class="pill pill-success">INSTALLED</span>` : `<span class="pill">Not Installed</span>`} ${st.has_dlss_nr ? `<span class="pill pill-accent">DLSS 5 NR Ready</span>` : ""}</h3>
              <p class="panel-desc">Target binary folder: <code class="mono">${esc(st.target_dir)}</code></p>
            </div>
            <div class="row-inline">
              <button class="btn btn-xs btn-ghost" id="op-open-target">${icon("folder")} Open</button>
              ${st.installed ? `<button class="btn btn-sm btn-danger" id="op-remove">${icon("trash")} Remove OptiScaler</button>` : ""}
            </div>
          </div>
          ${st.installed ? `
            <div class="notice notice-ok">${icon("check")}<div>Installed <strong>${esc(mf.package_name || "OptiScaler")}</strong> via <code>${esc(mf.proxy_dll || "auto")}</code> (${mf.installed_files?.length || "?"} tracked files). Press <strong>${esc(s.opti_default_overlay_key || "Insert")}</strong> in-game for overlay.</div></div>
          ` : `
            <div class="opti-release-card">
              <div class="opti-release-head">
                <div>
                  <strong style="font-size:13px;display:flex;align-items:center;gap:6px">${icon("download")} Latest OptiScaler (GitHub)</strong>
                  <div class="opti-release-meta">${state.optiReleases?.latest ? `<strong>${esc(state.optiReleases.latest.tag)}</strong> · ${esc(state.optiReleases.latest.published_at)} · ${state.optiReleases.latest.size_mb} MB` : "Fetch the latest official release directly from GitHub (.7z / .zip)."}</div>
                </div>
                <div class="row-inline">
                  <button type="button" class="btn btn-xs btn-secondary" id="op-check-rel">${icon("refresh")} Check Latest</button>
                  ${state.optiReleases?.latest ? `<button type="button" class="btn btn-xs btn-primary" id="op-dl-install">${icon("download")} ${state.optiReleases.latest.downloaded ? `Use ${esc(state.optiReleases.latest.tag)}` : `Download &amp; Install ${esc(state.optiReleases.latest.tag)}`}</button>` : ""}
                </div>
              </div>
            </div>
            <div class="field-grid">
              <div class="field"><label>OptiScaler Package (.zip, .7z, or folder)</label><div class="row-inline" style="flex-wrap:nowrap"><input id="op-src" class="input mono" value="${esc(s.optiscaler_source_path || "")}" placeholder="Select downloaded OptiScaler archive/folder" /><button class="btn btn-sm btn-secondary" id="op-pick-zip">Archive</button><button class="btn btn-sm btn-secondary" id="op-pick-dir">Dir</button></div></div>
              <div class="field"><label>Proxy DLL Name</label><select id="op-proxy" class="select">${(st.proxy_choices || ["dxgi.dll", "winmm.dll", "version.dll"]).map((p) => `<option value="${p}" ${p === (s.default_proxy_dll || "dxgi.dll") ? "selected" : ""}>${p}</option>`).join("")}</select></div>
              <div class="field"><label>DLSS 5 Neural Rendering DLL (Optional)</label><div class="row-inline" style="flex-wrap:nowrap"><input id="op-nr" class="input mono" value="${esc(s.dlss_nr_source_path || "")}" placeholder="Optional nvngx_dlssnr.dll" /><button class="btn btn-sm btn-secondary" id="op-pick-nr">Browse</button></div></div>
              <div class="field"><label>Default DX12 Upscaler</label><select id="op-backend" class="select">${["auto", "dlss", "xess", "fsr31", "fsr4", "fsr22"].map((u) => `<option value="${u}" ${(s.opti_default_upscaler || "auto") === u ? "selected" : ""}>${u}</option>`).join("")}</select></div>
            </div>
            ${st.existing_proxies?.length ? `<div class="notice notice-warn mt-2">${icon("alert")}<div>Existing proxy DLL(s) detected: ${st.existing_proxies.map((x) => `<code>${esc(x.name)}</code> (${x.size_mb} MB)`).join(", ")}. Pick a different proxy!</div></div>` : ""}
            <div class="field-grid mt-2">
              <label class="switch"><input type="checkbox" id="op-enable-nr" ${s.opti_default_enable_nr !== false ? "checked" : ""} /><span class="switch-track"></span><span>Enable DLSS 5 Neural Rendering</span></label>
              <label class="switch"><input type="checkbox" id="op-fake" ${s.opti_default_include_fakenvapi !== false ? "checked" : ""} /><span class="switch-track"></span><span>Include FakeNVAPI</span></label>
              <label class="switch"><input type="checkbox" id="op-spoof" ${s.opti_default_spoof_gpu ? "checked" : ""} /><span class="switch-track"></span><span>DXGI GPU spoofing</span></label>
              <label class="switch"><input type="checkbox" id="op-preset-k" ${Number(s.dlss_default_preset ?? 11) === 11 ? "checked" : ""} /><span class="switch-track"></span><span>Force DLSS Preset K on install</span></label>
            </div>
            <div class="row-inline mt-3" style="justify-content:flex-end"><button class="btn btn-primary" id="op-install">${icon("download")} Install OptiScaler${s.dlss_nr_source_path ? " + DLSS 5" : ""}</button></div>
          `}
        </div>
      `;
    } else if (sub === "swapper") {
      const m = state.swapperManifest;
      const sk = state.swapperKind || "sr";
      const sq = (state.swapperSearch || "").trim().toLowerCase();
      const onlineRows = (m?.items?.[sk] || []).filter((r) => !sq || r.version.toLowerCase().includes(sq) || (r.additional_label || "").toLowerCase().includes(sq)).slice(0, 60);
      panelHtml = `
        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("layers")} Installed Game DLSS / Streamline DLLs (${scan.dlls.length})</h3><p class="panel-desc">PE binary version read directly from each DLL. Auto-backup: ${s.dlss_auto_backup_dll !== false ? "ON" : "OFF"}.</p></div>
            <div class="row-inline">
              <button class="btn btn-xs btn-ghost" id="dp-reg-on">Indicator ON .reg</button>
              <button class="btn btn-xs btn-ghost" id="dp-reg-off">Indicator OFF .reg</button>
              <button class="btn btn-xs btn-secondary" id="dlss-rescan">${icon("refresh")} Rescan</button>
            </div>
          </div>
          <div class="table-wrap"><table class="data-table"><thead><tr><th>DLL</th><th>Version</th><th>Generation</th><th>Size</th><th>Location</th><th></th></tr></thead><tbody>
            ${scan.dlls.length ? scan.dlls.map((d, i) => `<tr><td class="mono"><strong>${esc(d.name)}</strong><div class="muted" style="font-size:10.5px">${esc(d.label)}</div></td><td class="mono">${esc(d.file_version || "—")}${d.has_backup ? `<div class="muted" style="font-size:10px">Orig: ${esc(d.original_version)}</div>` : ""}</td><td><span class="pill pill-accent">${esc(d.generation)}</span></td><td class="muted">${d.size_mb} MB</td><td class="mono muted truncate" style="max-width:190px">${esc(d.rel_path)}</td><td style="text-align:right;white-space:nowrap"><button class="btn btn-xs btn-primary" data-dswap="${i}">Swap</button>${d.has_backup ? ` <button class="btn btn-xs btn-secondary" data-drev="${i}">Revert</button>` : ""}</td></tr>`).join("") : `<tr><td colspan="6" class="muted">No <code>nvngx_dlss*.dll</code> or Streamline DLLs found.</td></tr>`}
          </tbody></table></div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("download")} DLSS Swapper Online Library</h3><p class="panel-desc">Fetches official <code>beeradmoore/dlss-swapper</code> manifest with MD5-verified direct downloads into your local Vault.</p></div>
            <button class="btn btn-xs btn-primary" id="sw-refresh">${icon("refresh")} ${m ? "Refresh Manifest" : "Load Online Versions"}</button>
          </div>
          <div class="row-inline mb-2" style="justify-content:space-between">
            <div class="filter-chips" style="margin:0">
              <button type="button" class="filter-chip ${sk === "sr" ? "active" : ""}" data-swk="sr">DLSS SR ${m?.counts?.sr ? `(${m.counts.sr})` : ""}</button>
              <button type="button" class="filter-chip ${sk === "fg" ? "active" : ""}" data-swk="fg">Frame Gen FG ${m?.counts?.fg ? `(${m.counts.fg})` : ""}</button>
              <button type="button" class="filter-chip ${sk === "rr" ? "active" : ""}" data-swk="rr">Ray Recon RR ${m?.counts?.rr ? `(${m.counts.rr})` : ""}</button>
            </div>
            <input id="sw-search" class="input mono" style="width:190px;height:30px" placeholder="Filter version…" value="${esc(state.swapperSearch || "")}" />
          </div>
          ${!m ? `<div class="notice notice-info">${icon("info")}<div>Click <strong>Load Online Versions</strong> to browse &amp; download official signed DLSS SR, FG &amp; RR DLLs directly from DLSS Swapper.</div></div>`
            : !m.ok ? `<div class="notice notice-warn">${icon("alert")}<div>${esc(m.error || "Could not load manifest.")}</div></div>`
            : `<div class="swapper-scroll"><table class="data-table"><thead><tr><th>Version</th><th>Size</th><th>Date</th><th>Status</th><th></th></tr></thead><tbody>
                ${onlineRows.map((it, ri) => `<tr>
                  <td class="mono"><strong>${esc(it.version)}</strong> ${it.is_dev_file ? `<span class="pill">DEV</span>` : ""} ${it.is_signature_valid ? `<span class="pill pill-success">SIGNED</span>` : ""} ${it.additional_label ? `<span class="muted" style="font-size:10.5px">${esc(it.additional_label)}</span>` : ""}</td>
                  <td class="muted">${it.zip_size_mb} MB</td>
                  <td class="muted" style="font-size:11px">${esc((it.signed_datetime || "").slice(0, 10))}</td>
                  <td>${it.downloaded ? `<span class="pill pill-accent">In Vault</span>` : `<span class="muted">Online</span>`}</td>
                  <td style="text-align:right;white-space:nowrap">
                    ${it.downloaded
                      ? `<button class="btn btn-xs btn-primary" data-swuse="${ri}">Use in Game</button>`
                      : `<button class="btn btn-xs btn-secondary" data-swdl="${ri}">${icon("download")} Download</button>`}
                  </td>
                </tr>`).join("")}
              </tbody></table></div>`}
        </div>
      `;
    } else {
      panelHtml = `
        <div class="panel">
          <div class="panel-head">
            <div><h3 class="panel-title">${icon("fileText")} Raw OptiScaler.ini Editor</h3><p class="panel-desc mono">${esc(st.ini_path || `${st.target_dir}\\OptiScaler.ini`)}</p></div>
            <button class="btn btn-primary btn-sm" id="opi-save-raw">${icon("save")} Save Raw INI</button>
          </div>
          <textarea id="opi-raw" class="textarea" style="width:100%;min-height:360px">${esc(st.ini_raw || "")}</textarea>
        </div>
      `;
    }

    body.innerHTML = `
      <div class="notice notice-warn">${icon("alert")}<div><strong>Single-player / Offline only:</strong> Never inject OptiScaler, DLSS 5 NR, or swapped DLLs into online multiplayer games with anti-cheat.</div></div>
      ${subtabNav}
      ${panelHtml}
    `;

    $$("[data-ssub]", body).forEach((b) => {
      b.onclick = () => { state.studioSubtab = b.dataset.ssub; renderTabOptiScaler(g, body, guard); };
    });

    // Helper for saving unified studio draft
    const bindUnifiedSave = () => {
      const btn = $("#st-save-all");
      if (!btn) return;
      btn.onclick = async () => {
        if ($("#st-safe-dlaa")) draft.safe_dlaa = $("#st-safe-dlaa").checked;
        if ($("#st-drs-lock")) draft.drs_lock = $("#st-drs-lock").checked;
        if ($("#st-fsr4-on")) draft.fsr4_nvidia_enabled = $("#st-fsr4-on").checked;
        if ($("#st-fsr4-mode")) draft.fsr4_mode = $("#st-fsr4-mode").value;
        if ($("#st-fsr4-nl")) draft.fsr4_nonlinear = $("#st-fsr4-nl").checked;
        if ($("#st-dx12-up")) draft.dx12_upscaler = $("#st-dx12-up").value;
        if ($("#st-vk-up")) draft.vulkan_upscaler = $("#st-vk-up").value;
        if ($("#st-sharp-on")) draft.sharpness_override = $("#st-sharp-on").checked;
        if ($("#st-sharp")) draft.sharpness = $("#st-sharp").value;
        if ($("#st-nr-on")) draft.nr_enabled = $("#st-nr-on").checked;
        if ($("#st-nr-scale")) draft.nr_scale = $("#st-nr-scale").value.trim() || "1.0";
        if ($("#st-nr-int")) draft.nr_interval = Number($("#st-nr-int").value) || 1;
        if ($("#st-fg-en")) draft.fg_enabled = $("#st-fg-en").checked;
        if ($("#st-fg-type")) draft.fg_type = $("#st-fg-type").value;
        if ($("#st-fg-in")) draft.fg_input = $("#st-fg-in").value;
        if ($("#st-fg-out")) draft.fg_output = $("#st-fg-out").value;
        if ($("#st-fg-preset")) draft.fg_preset = $("#st-fg-preset").value;
        if ($("#st-fps-lim")) draft.framerate_limit = $("#st-fps-lim").value.trim() || "auto";
        if ($("#st-hud-lim")) draft.fg_hudfix_limit = $("#st-hud-lim").value.trim() || "1";
        if ($("#st-fg-dmfg")) draft.fg_dynamic_mfg = $("#st-fg-dmfg").checked;
        if ($("#st-fg-hud")) draft.fg_hudfix = $("#st-fg-hud").checked;
        if ($("#st-fg-async")) draft.fg_async = $("#st-fg-async").checked;
        if ($("#st-fg-sd")) draft.fg_scale_depth = $("#st-fg-sd").checked;
        if ($("#st-fg-rf")) draft.fg_resource_flip = $("#st-fg-rf").checked;
        if ($("#st-rr-on")) draft.rr_override = $("#st-rr-on").checked;

        const r = await state.api.apply_unified_opti_dlss(g.id, draft);
        if (r.ok) {
          const fresh = await state.api.get_game_record(g.id);
          if (fresh) upsertGame(fresh);
          renderDetailHeader();
          toast("Saved unified OptiScaler & DLSS settings!", "success");
        } else toast(r.error || "Could not save OptiScaler.ini.", "error");
      };
    };

    // Bind interactive preset pill bars
    $$("[data-pbar]", body).forEach((bar) => {
      const grp = bar.dataset.pbar;
      $$(".preset-pill", bar).forEach((pill) => {
        pill.onclick = () => {
          draft[grp] = pill.dataset.pval;
          $$(".preset-pill", bar).forEach((x) => x.classList.toggle("active", x === pill));
        };
      });
    });

    if (sub === "sr") {
      $$("[data-srmode]", body).forEach((card) => {
        card.onclick = async () => {
          draft.sr_mode = card.dataset.srmode;
          state.studioSrModeDraft = state.studioSrModeDraft || {};
          state.studioSrModeDraft[g.id] = draft.sr_mode;
          if (st.installed) await state.api.apply_unified_opti_dlss(g.id, draft);
          renderTabOptiScaler(g, body, guard);
        };
      });
      if ($("#st-global-slider")) {
        $("#st-global-slider").oninput = (e) => {
          const pct = Number(e.target.value);
          const safe = $("#st-safe-dlaa")?.checked ?? true;
          const ratio = ratioFromPct(pct, safe);
          draft.global_ratio = ratio;
          $("#st-global-readout").textContent = `${pct}% (${ratio}×)`;
        };
      }
      $$("[data-qslider]", body).forEach((sl) => {
        sl.oninput = () => {
          const key = sl.dataset.qslider;
          const pct = Number(sl.value);
          const safe = $("#st-safe-dlaa")?.checked ?? true;
          const ratio = ratioFromPct(pct, safe);
          draft[`scale_${key}`] = ratio;
          const rd = $(`#qs-read-${key}`);
          if (rd) rd.textContent = `${pct}% (${ratio}×)`;
        };
      });
      if ($("#st-sharp")) $("#st-sharp").oninput = (e) => { $("#st-sharp-val").textContent = e.target.value; };
      bindUnifiedSave();
    } else if (sub === "fg_rr") {
      $$("[data-mfg]", body).forEach((b) => {
        b.onclick = () => {
          draft.fg_multiplier = b.dataset.mfg;
          $$("[data-mfg]", body).forEach((x) => x.classList.toggle("active", x === b));
        };
      });
      const fgProfiles = {
        auto: { fg_type: "auto", fg_input: "auto", fg_output: "auto", fg_enabled: false, fg_hudfix: false, fg_async: false, fg_scale_depth: false },
        "optifg-ue": { fg_type: "optifg", fg_input: "upscaler", fg_output: "fsrfg", fg_enabled: true, fg_hudfix: true, fg_async: true, fg_scale_depth: false },
        "optifg-rr": { fg_type: "optifg", fg_input: "upscaler", fg_output: "fsrfg", fg_enabled: true, fg_hudfix: true, fg_async: true, fg_scale_depth: true },
        nukems: { fg_type: "nukems", fg_input: "dlssg", fg_output: "fsrfg", fg_enabled: true, fg_hudfix: false, fg_async: false, fg_scale_depth: false },
        xefg: { fg_type: "optifg", fg_input: "upscaler", fg_output: "xefg", fg_enabled: true, fg_hudfix: true, fg_async: true, fg_scale_depth: false },
      };
      $$("[data-fgprof]", body).forEach((b) => {
        b.onclick = () => {
          const pr = fgProfiles[b.dataset.fgprof];
          if (!pr) return;
          Object.assign(draft, pr);
          if ($("#st-fg-en")) $("#st-fg-en").checked = pr.fg_enabled;
          if ($("#st-fg-type")) $("#st-fg-type").value = pr.fg_type;
          if ($("#st-fg-in")) $("#st-fg-in").value = pr.fg_input;
          if ($("#st-fg-out")) $("#st-fg-out").value = pr.fg_output;
          if ($("#st-fg-hud")) $("#st-fg-hud").checked = pr.fg_hudfix;
          if ($("#st-fg-async")) $("#st-fg-async").checked = pr.fg_async;
          if ($("#st-fg-sd")) $("#st-fg-sd").checked = pr.fg_scale_depth;
          toast(`Loaded FG profile "${b.textContent}"`, "info", 1600);
        };
      });
      bindUnifiedSave();
    } else if (sub === "install") {
      if ($("#op-open-target")) $("#op-open-target").onclick = () => state.api.open_in_explorer(st.target_dir);
      if ($("#op-remove")) $("#op-remove").onclick = async () => { const r = await state.api.remove_optiscaler(g.id); if (r.ok) { const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); toast(`Removed ${r.removed} files, restored ${r.restored}.`, "success"); renderTabOptiScaler(getGame(g.id), body, guard); } else toast(r.error, "error"); };
      if ($("#op-check-rel")) $("#op-check-rel").onclick = async () => {
        $("#op-check-rel").disabled = true;
        $("#op-check-rel").innerHTML = `${icon("refresh")} Checking…`;
        const r = await state.api.get_optiscaler_releases(true, !!state.optiIncludePre);
        state.optiReleases = r;
        toast(r.ok && r.latest ? `Found OptiScaler ${r.latest.tag} (${r.latest.size_mb} MB)` : (r.error || "Could not check GitHub."), r.ok ? "success" : "error");
        renderTabOptiScaler(getGame(g.id), body, guard);
      };
      if ($("#op-dl-install")) $("#op-dl-install").onclick = async () => {
        const lat = state.optiReleases?.latest;
        if (!lat) return;
        const btn = $("#op-dl-install");
        btn.disabled = true;
        btn.innerHTML = `${icon("refresh")} Working…`;
        let pkgPath = lat.local_path || "";
        if (!lat.downloaded || !pkgPath) {
          const dl = await state.api.download_optiscaler_release(lat.tag, lat.asset_name, lat.download_url, lat.size_bytes || 0);
          if (!dl.ok) { btn.disabled = false; return toast(dl.error || "Download failed.", "error", 5000); }
          pkgPath = dl.path;
          state.settings.optiscaler_source_path = pkgPath;
          state.optiReleases = await state.api.get_optiscaler_releases(false, !!state.optiIncludePre);
        }
        const ir = await state.api.install_optiscaler(g.id, {
          source_path: pkgPath, dlss_nr_path: $("#op-nr").value.trim(), proxy_dll: $("#op-proxy").value,
          options: { dx12_upscaler: $("#op-backend").value, enable_dlss_nr: $("#op-enable-nr").checked, include_fakenvapi: $("#op-fake").checked, spoof_dlss_inputs: $("#op-spoof").checked, dlss_preset_override: $("#op-preset-k").checked, dlss_preset_value: "11", overlay_key: s.opti_default_overlay_key || "Insert" },
        });
        if (ir.ok) {
          const fresh = await state.api.get_game_record(g.id);
          if (fresh) upsertGame(fresh);
          renderDetailHeader();
          state.studioSubtab = "sr";
          toast(`Installed OptiScaler ${lat.tag} (${ir.file_count} files)!`, "success");
          renderTabOptiScaler(getGame(g.id), body, guard);
        } else {
          btn.disabled = false;
          toast(ir.error || "Install failed.", "error", 5000);
        }
      };
      if ($("#op-pick-zip")) $("#op-pick-zip").onclick = async () => { const r = await state.api.inspect_optiscaler("", "file"); if (!r.cancelled && r.ok) { $("#op-src").value = r.path; state.settings.optiscaler_source_path = r.path; toast(`Verified ${r.name}`, "success"); } };
      if ($("#op-pick-dir")) $("#op-pick-dir").onclick = async () => { const r = await state.api.inspect_optiscaler("", "folder"); if (!r.cancelled && r.ok) { $("#op-src").value = r.path; state.settings.optiscaler_source_path = r.path; toast(`Verified ${r.name}`, "success"); } };
      if ($("#op-pick-nr")) $("#op-pick-nr").onclick = async () => { const p = await state.api.pick_file("Select nvngx_dlssnr.dll", ["DLL files (*.dll)", "All files (*.*)"]); if (p) { $("#op-nr").value = p; await state.api.update_settings({ dlss_nr_source_path: p }); } };
      if ($("#op-install")) $("#op-install").onclick = async () => {
        const r = await state.api.install_optiscaler(g.id, {
          source_path: $("#op-src").value.trim(), dlss_nr_path: $("#op-nr").value.trim(), proxy_dll: $("#op-proxy").value,
          options: { dx12_upscaler: $("#op-backend").value, enable_dlss_nr: $("#op-enable-nr").checked, include_fakenvapi: $("#op-fake").checked, spoof_dlss_inputs: $("#op-spoof").checked, dlss_preset_override: $("#op-preset-k").checked, dlss_preset_value: "11", overlay_key: s.opti_default_overlay_key || "Insert" },
        });
        if (r.ok) { const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); state.studioSubtab = "sr"; toast(`Installed OptiScaler (${r.file_count} files)!`, "success"); renderTabOptiScaler(getGame(g.id), body, guard); }
        else toast(r.error || "Install failed.", "error");
      };
    } else if (sub === "swapper") {
      $("#dlss-rescan").onclick = () => renderTabOptiScaler(g, body, guard);
      $("#dp-reg-on").onclick = async () => { const r = await state.api.export_dlss_indicator(true); if (!r.cancelled && r.ok) toast("Exported Enable_DLSS_Indicator.reg", "success"); };
      $("#dp-reg-off").onclick = async () => { const r = await state.api.export_dlss_indicator(false); if (!r.cancelled && r.ok) toast("Exported Disable_DLSS_Indicator.reg", "success"); };
      $$("[data-dswap]", body).forEach((btn) => {
        btn.onclick = () => {
          const d = scan.dlls[Number(btn.dataset.dswap)];
          let matchingVault = state.dlssVault.filter((v) => v.name.toLowerCase() === d.name.toLowerCase() || v.kind === d.kind);
          if (state.settings.dlss_prefer_latest_vault !== false) {
            const vk = (v) => String(v.file_version || "").split(".").map((n) => parseInt(n, 10) || 0);
            matchingVault = [...matchingVault].sort((a, b) => {
              const ka = vk(a), kb = vk(b);
              for (let i = 0; i < Math.max(ka.length, kb.length); i++) if ((kb[i] || 0) !== (ka[i] || 0)) return (kb[i] || 0) - (ka[i] || 0);
              return 0;
            });
          }
          openModal(`<div class="panel-head"><div><h3 class="panel-title">Swap ${esc(d.name)}</h3><p class="panel-desc">Current: ${esc(d.file_version)}</p></div><button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button></div>
            ${matchingVault.length ? matchingVault.map((v, vi) => `<div class="fx-card"><div class="fx-card-info"><strong>${esc(v.name)} · v${esc(v.file_version)} ${vi === 0 && state.settings.dlss_prefer_latest_vault !== false ? `<span class="pill pill-success">NEWEST</span>` : ""}</strong><p>${esc(v.generation)} · ${v.size_mb} MB</p></div><button class="btn btn-sm btn-primary" data-pickv="${esc(v.path)}">Use</button></div>`).join("") : `<div class="notice">${icon("alert")}<span>No matching DLL in vault yet. Download one below or browse manually.</span></div>`}
            <div class="row-inline mt-2" style="justify-content:space-between"><button class="btn btn-secondary btn-sm" id="swap-browse">${icon("folder")} Browse DLL…</button><button class="btn btn-ghost" onclick="window.__closeModal()">Cancel</button></div>`);
          $$("[data-pickv]").forEach((b) => { b.onclick = async () => { const r = await state.api.replace_dlss_dll(g.id, d.path, b.dataset.pickv); closeModal(); toast(r.ok ? `Updated to ${r.new_version}` : r.error, r.ok ? "success" : "error"); renderDetailHeader(); renderTabOptiScaler(getGame(g.id), body, guard); }; });
          $("#swap-browse").onclick = async () => { const r = await state.api.replace_dlss_dll(g.id, d.path, ""); if (r.cancelled) return; closeModal(); toast(r.ok ? `Updated to ${r.new_version}` : r.error, r.ok ? "success" : "error"); renderDetailHeader(); renderTabOptiScaler(getGame(g.id), body, guard); };
        };
      });
      $$("[data-drev]", body).forEach((btn) => { btn.onclick = async () => { const d = scan.dlls[Number(btn.dataset.drev)]; const r = await state.api.revert_dlss_dll(g.id, d.path); toast(r.ok ? `Reverted to ${r.restored_version}` : r.error, r.ok ? "success" : "error"); renderDetailHeader(); renderTabOptiScaler(getGame(g.id), body, guard); }; });

      $("#sw-refresh").onclick = async () => {
        $("#sw-refresh").disabled = true;
        $("#sw-refresh").innerHTML = `${icon("refresh")} Loading…`;
        const res = await state.api.get_dlss_swapper_manifest(!!state.swapperManifest);
        state.swapperManifest = res;
        toast(res.ok ? `Loaded ${res.counts.sr} SR · ${res.counts.fg} FG · ${res.counts.rr} RR versions` : (res.error || "Could not load manifest."), res.ok ? "success" : "error");
        renderTabOptiScaler(g, body, guard);
      };
      $$("[data-swk]", body).forEach((b) => { b.onclick = () => { state.swapperKind = b.dataset.swk; renderTabOptiScaler(g, body, guard); }; });
      if ($("#sw-search")) $("#sw-search").onchange = (e) => { state.swapperSearch = e.target.value; renderTabOptiScaler(g, body, guard); };

      const m = state.swapperManifest;
      const sk = state.swapperKind || "sr";
      const sq = (state.swapperSearch || "").trim().toLowerCase();
      const onlineRows = (m?.items?.[sk] || []).filter((r) => !sq || r.version.toLowerCase().includes(sq) || (r.additional_label || "").toLowerCase().includes(sq)).slice(0, 60);
      $$("[data-swdl]", body).forEach((b) => {
        b.onclick = async () => {
          const it = onlineRows[Number(b.dataset.swdl)];
          b.disabled = true;
          b.textContent = "Downloading…";
          const r = await state.api.download_dlss_from_swapper(it.kind, it.version, it.download_url, it.zip_md5_hash || "", it.md5_hash || "", !!it.is_dev_file);
          if (r.ok) {
            toast(`Downloaded ${r.entry.name} v${r.version}${r.verified ? " (MD5 verified)" : ""}!`, "success");
            const vault = await state.api.get_dlss_vault();
            state.dlssVault = vault || state.dlssVault;
            state.swapperManifest = await state.api.get_dlss_swapper_manifest(false);
            renderTabOptiScaler(g, body, guard);
          } else {
            b.disabled = false;
            b.textContent = "Download";
            toast(r.error || "Download failed.", "error", 5000);
          }
        };
      });
      $$("[data-swuse]", body).forEach((b) => {
        b.onclick = async () => {
          const it = onlineRows[Number(b.dataset.swuse)];
          const target = scan.dlls.find((d) => d.kind === it.kind);
          if (!target) return toast(`No ${it.kind.toUpperCase()} DLL found inside this game folder to replace.`, "error");
          const r = await state.api.replace_dlss_dll(g.id, target.path, it.local_path);
          toast(r.ok ? `Swapped ${target.name} → v${r.new_version}!` : r.error, r.ok ? "success" : "error");
          renderDetailHeader();
          renderTabOptiScaler(getGame(g.id), body, guard);
        };
      });
    } else if (sub === "raw") {
      $("#opi-save-raw").onclick = async () => {
        const r = await state.api.save_optiscaler_ini(g.id, null, $("#opi-raw").value);
        toast(r.ok ? "Saved OptiScaler.ini!" : r.error, r.ok ? "success" : "error");
      };
    }
  }

  // ---- TAB 6: UNREAL ENGINE (ULTRA+) ----
  async function renderTabUE(g, body, guard = () => true) {
    const info = await state.api.get_ue_info(g.id);
    if (!guard()) return;
    if (!Object.keys(state.ueDraft).length) state.ueDraft = { ...(info.current_values || {}) };
    state.ueReadOnly = !!info.read_only;
    const hw = info.hardware || state.hardware || {};
    const cats = info.categories || [];
    const presets = info.presets || {};
    const activeIni = state.detailCache.manualUeIni || info.engine_ini || "";

    const subContent = state.ueSubtab === "presets"
      ? `<div class="preset-grid">${Object.entries(presets).map(([pid, pr]) => `<button class="preset-card" data-uepreset="${pid}"><strong>${esc(pr.name)} ${hw.recommendation?.tier === pid ? `<span class="pill pill-accent">Recommended</span>` : ""}</strong><span>${esc(pr.desc)}</span></button>`).join("")}</div>
         <div class="notice notice-info mt-3">${icon("cpu")}<div><strong>Auto-detect:</strong> ${esc(hw.recommendation?.label)} (${esc(hw.gpu?.name || "GPU")}, ${hw.gpu?.vram_gb || "?"} GB VRAM). Recommended Pool: <strong>${hw.recommendation?.recommended_pool_mb} MB</strong>.</div></div>`
      : (() => {
          const cat = cats.find((c) => c.id === state.ueSubtab) || cats[0];
          return `<p class="panel-desc mb-2">${esc(cat.desc)}</p>` + cat.controls.map((ctrl) => {
            const val = state.ueDraft[ctrl.cvar] ?? "";
            const inputHtml = ctrl.type === "number"
              ? `<div class="row-inline" style="flex-wrap:nowrap"><input type="number" class="input" data-cvar="${ctrl.cvar}" value="${esc(val)}" placeholder="Default" min="${ctrl.min}" max="${ctrl.max}" step="${ctrl.step}" style="width:120px" />${ctrl.cvar === "r.Streaming.PoolSize" ? `<button class="btn btn-xs btn-secondary" id="ue-autopool">Auto (${hw.recommendation?.recommended_pool_mb})</button>` : ""}</div>`
              : `<select class="select" data-cvar="${ctrl.cvar}" style="width:100%">${ctrl.options.map((o) => `<option value="${esc(o.v)}" ${String(val) === String(o.v) ? "selected" : ""}>${esc(o.l)}</option>`).join("")}</select>`;
            return `<div class="cvar-row"><div><span class="cvar-name">${esc(ctrl.label)}</span><code class="cvar-code">${esc(ctrl.cvar)}</code><div class="cvar-note">${esc(ctrl.note)}</div></div><div>${inputHtml}</div></div>`;
          }).join("");
        })();

    body.innerHTML = `
      ${info.ultraplus_mod_detected ? `<div class="notice notice-warn">${icon("alert")}<div><strong>Ultra+ Mod detected!</strong> Target <code>${esc(info.ultraplus_custom_ini)}</code> to avoid conflicts. <label class="switch" style="margin-left:8px"><input type="checkbox" id="ue-target-custom" ${state.ueTargetCustom ? "checked" : ""} /><span class="switch-track"></span><span>CustomSettings.ini</span></label></div></div>` : ""}
      <div class="panel">
        <div class="panel-head">
          <div><h3 class="panel-title">${icon("cpu")} Unreal Engine Tweaker (Ultra+ Inspired)</h3><p class="panel-desc mono">${activeIni ? esc(activeIni) : "UE Saved/Config not found yet — launch once or browse Engine.ini."}</p></div>
          <div class="row-inline"><button class="btn btn-xs btn-secondary" id="ue-pick-ini">Browse INI</button>${activeIni ? `<button class="btn btn-xs btn-ghost" id="ue-open-ini">${icon("folder")}</button>` : ""}<button class="btn btn-xs btn-danger" id="ue-restore">${icon("restore")} Restore</button></div>
        </div>
        <div class="subtabs"><button class="subtab ${state.ueSubtab === "presets" ? "active" : ""}" data-uesub="presets">Presets</button>${cats.map((c) => `<button class="subtab ${state.ueSubtab === c.id ? "active" : ""}" data-uesub="${c.id}">${esc(c.title)}</button>`).join("")}</div>
        <div>${subContent}</div>
        <div class="row-inline mt-3" style="justify-content:space-between;border-top:1px solid var(--border);padding-top:12px">
          <label class="switch"><input type="checkbox" id="ue-ro" ${state.ueReadOnly ? "checked" : ""} /><span class="switch-track"></span><span>Lock Engine.ini Read-Only</span></label>
          <div class="row-inline"><button class="btn btn-ghost btn-sm" id="ue-clear">Clear</button><button class="btn btn-primary btn-sm" id="ue-apply">${icon("check")} Apply ${Object.values(state.ueDraft).filter((v) => String(v).trim() !== "").length} Tweaks</button></div>
        </div>
      </div>
    `;
    $$("[data-uesub]", body).forEach((b) => { b.onclick = () => { state.ueSubtab = b.dataset.uesub; renderTabUE(g, body); }; });
    $$("[data-uepreset]", body).forEach((b) => { b.onclick = () => { const pr = presets[b.dataset.uepreset]; state.ueDraft = { ...pr.values }; toast(`Loaded "${pr.name}"!`, "info"); renderTabUE(g, body); }; });
    $$("[data-cvar]", body).forEach((el) => { el.onchange = () => { const v = el.value.trim(); if (v === "") delete state.ueDraft[el.dataset.cvar]; else state.ueDraft[el.dataset.cvar] = v; $("#ue-apply").innerHTML = `${icon("check")} Apply ${Object.values(state.ueDraft).filter((x) => String(x).trim() !== "").length} Tweaks`; }; });
    if ($("#ue-autopool")) $("#ue-autopool").onclick = () => { state.ueDraft["r.Streaming.PoolSize"] = String(hw.recommendation?.recommended_pool_mb || 4096); renderTabUE(g, body); };
    if ($("#ue-target-custom")) $("#ue-target-custom").onchange = (e) => { state.ueTargetCustom = e.target.checked; };
    $("#ue-clear").onclick = () => { state.ueDraft = {}; renderTabUE(g, body); };
    $("#ue-pick-ini").onclick = async () => { const p = await state.api.pick_file("Select Engine.ini", ["INI files (*.ini)", "All files (*.*)"]); if (p) { state.detailCache.manualUeIni = p; renderTabUE(g, body); } };
    if ($("#ue-open-ini")) $("#ue-open-ini").onclick = () => state.api.open_in_explorer(activeIni);
    $("#ue-ro").onchange = async (e) => { state.ueReadOnly = e.target.checked; if (activeIni && info.engine_ini_exists) await state.api.toggle_ue_readonly(activeIni, e.target.checked); };
    $("#ue-apply").onclick = async () => { const r = await state.api.apply_ue_tweaks(g.id, { values: state.ueDraft, engine_ini_path: activeIni, read_only: $("#ue-ro").checked, target_custom_ini: state.ueTargetCustom }); if (r.ok) { const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); toast(`Applied ${r.applied_count} tweaks!`, "success"); } else toast(r.error, "error"); };
    $("#ue-restore").onclick = async () => { const r = await state.api.restore_ue_tweaks(g.id, activeIni); if (r.ok) { state.ueDraft = {}; const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); toast("Restored Engine.ini!", "success"); renderTabUE(getGame(g.id), body); } else toast(r.error, "error"); };
  }

  // ---- TAB 7: POST-PROCESSING & CONFIG EDITOR ----
  async function renderTabPostFx(g, body, guard = () => true) {
    const scan = await state.api.scan_configs_fx(g.id);
    if (!guard()) return;
    if (!state.selectedConfigFile && scan.files.length) state.selectedConfigFile = scan.files[0].path;
    const rawRes = state.selectedConfigFile ? await state.api.read_config_file(state.selectedConfigFile) : null;
    body.innerHTML = `
      <div class="panel">
        <div class="panel-head"><div><h3 class="panel-title">${icon("eyeOff")} Post-Processing Override Center</h3><p class="panel-desc">Disables hidden post-processing settings across Unreal, RE Engine, REDengine, Creation Engine, JSON, XML & INI configs — spotlighting <strong>Chromatic Aberration</strong>.</p></div><button class="btn btn-sm btn-primary" id="fx-kill-all">${icon("eyeOff")} Kill All Annoying Post-FX</button></div>
        ${scan.effects.map((eff) => `<div class="fx-card ${eff.highlight ? "highlight" : ""}"><div class="fx-card-info" style="flex:1;min-width:0"><strong>${eff.highlight ? `<span class="pill pill-accent">PRIORITY</span>` : ""}${esc(eff.title)} <span class="pill ${eff.state === "off" ? "pill-success" : eff.state === "on" ? "pill-danger" : ""}">${eff.state === "off" ? "OFF" : eff.state === "on" ? "ON" : eff.can_inject_ue ? "UE Injectable" : "Not Found"}</span></strong><p>${esc(eff.desc)}</p>${eff.matches.length ? `<div class="fx-matches">${eff.matches.slice(0, 3).map((m) => `${esc(m.file_name)}:${m.line} (${esc(m.key)}=${esc(m.value)})`).join("  ·  ")}</div>` : ""}</div><div class="row-inline">${eff.matches.length || eff.can_inject_ue ? `<button class="btn btn-sm ${eff.state === "off" ? "btn-secondary" : "btn-primary"}" data-fxoff="${eff.id}">Disable</button>${eff.matches.length ? `<button class="btn btn-sm btn-ghost" data-fxon="${eff.id}">Enable</button>` : ""}` : `<span class="muted" style="font-size:11px">No key</span>`}</div></div>`).join("")}
      </div>
      <div class="panel">
        <div class="panel-head"><div><h3 class="panel-title">${icon("fileText")} Config Files (${scan.files.length})</h3><p class="panel-desc">Original backed up before saving.</p></div>
          <div class="row-inline"><select id="cfg-select" class="select mono" style="max-width:340px">${scan.files.length ? scan.files.map((f) => `<option value="${esc(f.path)}" ${f.path === state.selectedConfigFile ? "selected" : ""}>[${esc(f.source)}] ${esc(f.name)} (${f.size_kb} KB)</option>`).join("") : `<option value="">No config files</option>`}</select>${state.selectedConfigFile ? `<button class="btn btn-xs btn-ghost" id="cfg-open">${icon("folder")}</button><button class="btn btn-xs btn-danger" id="cfg-restore">${icon("restore")} Revert</button>` : ""}</div>
        </div>
        ${rawRes?.ok ? `<textarea id="cfg-editor" class="textarea" style="width:100%;min-height:240px">${esc(rawRes.content)}</textarea><div class="row-inline mt-2" style="justify-content:space-between"><span class="mono muted" style="font-size:11px">${esc(rawRes.path)}</span><button class="btn btn-primary btn-sm" id="cfg-save">${icon("save")} Save Config</button></div>` : `<p class="muted">${esc(rawRes?.error || "Select a config file to inspect.")}</p>`}
      </div>
    `;
    $("#fx-kill-all").onclick = async () => { const r = await state.api.apply_post_fx(g.id, ["chromatic_aberration", "film_grain", "motion_blur", "lens_flare", "vignette", "depth_of_field"], true, true); if (r.ok) { const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); toast(r.count ? `Applied ${r.count} disables!` : "No matching keys found.", r.count ? "success" : "info"); renderTabPostFx(getGame(g.id), body); } };
    $$("[data-fxoff]", body).forEach((b) => { b.onclick = async () => { const r = await state.api.apply_post_fx(g.id, [b.dataset.fxoff], true, true); if (r.ok) { const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); toast(r.count ? `Disabled (${r.count})!` : "No key found.", r.count ? "success" : "info"); renderTabPostFx(getGame(g.id), body); } }; });
    $$("[data-fxon]", body).forEach((b) => { b.onclick = async () => { const r = await state.api.apply_post_fx(g.id, [b.dataset.fxon], false, false); if (r.ok) { const fresh = await state.api.get_game_record(g.id); if (fresh) upsertGame(fresh); renderDetailHeader(); toast("Re-enabled.", "info"); renderTabPostFx(getGame(g.id), body); } }; });
    $("#cfg-select").onchange = (e) => { state.selectedConfigFile = e.target.value; renderTabPostFx(g, body); };
    if ($("#cfg-open")) $("#cfg-open").onclick = () => state.api.open_in_explorer(state.selectedConfigFile);
    if ($("#cfg-restore")) $("#cfg-restore").onclick = async () => { const r = await state.api.restore_config_file(g.id, state.selectedConfigFile); toast(r.ok ? "Restored!" : r.error, r.ok ? "success" : "error"); renderTabPostFx(g, body); };
    if ($("#cfg-save")) $("#cfg-save").onclick = async () => { const r = await state.api.save_config_file(g.id, state.selectedConfigFile, $("#cfg-editor").value); toast(r.ok ? "Saved!" : r.error, r.ok ? "success" : "error"); };
  }

  // ================= COMMAND PALETTE (Ctrl+K) =================
  function buildCommands(query) {
    const q = (query || "").trim().toLowerCase();
    const cmds = [];
    for (const g of state.games) {
      cmds.push({ label: `Play ${g.title}`, sub: g.engine || "Game", action: () => togglePlayGame(g.id) });
      cmds.push({ label: `Open ${g.title} Tweaks`, sub: "Manage", action: () => openDetail(g.id, "overview") });
      cmds.push({ label: `${g.title} → Nexus Mods`, sub: "Mods", action: () => openMods(g.id) });
      cmds.push({ label: `${g.title} → Backup Saves`, sub: "Save Backup", action: () => quickBackup(g.id) });
    }
    cmds.push({ label: "Go to Main Library", sub: "Home (Alt+H)", action: goHomeLibrary });
    cmds.push({ label: "Switch to Simple Mode", sub: "UI Mode", action: () => applyUiMode("simple", true) });
    cmds.push({ label: "Switch to Detailed Mode", sub: "UI Mode", action: () => applyUiMode("detailed", true) });
    cmds.push({ label: "Run First-Start Setup Wizard", sub: "Themes & Mode", action: () => openOnboardingWizard(true) });
    cmds.push({ label: "Open Trophy Case (PlayStation Style)", sub: "Trophies", action: () => { closeDetail(); state.view = "trophies"; renderSidebar(); renderMain(); } });
    cmds.push({ label: "Auto-Sort All Games by Genre", sub: "Action", action: async () => { const r = await state.api.auto_sort_all_genres(false); toast(r.queued ? `Fetching genres for ${r.queued} game(s)…` : (r.message || "All sorted!"), "info"); } });
    cmds.push({ label: "Open Tier List & Top 10 Maker", sub: "Rankings", action: () => { closeDetail(); state.view = "rankings"; renderSidebar(); renderMain(); } });
    cmds.push({ label: "Scan Games Library Folder", sub: "Action", action: runLibraryScanModal });
    cmds.push({ label: "Backup All Games Now", sub: "Action", action: async () => { const r = await state.api.backup_all_games(); toast(`Created ${r.created} backup(s).`, "success"); } });
    cmds.push({ label: "Open Backups & Public Documents Explorer", sub: "View", action: () => { closeDetail(); state.view = "backups"; renderSidebar(); renderMain(); } });
    cmds.push({ label: "Open Stats & Play History", sub: "View", action: () => { closeDetail(); state.view = "stats"; renderSidebar(); renderMain(); } });
    cmds.push({ label: "Open DLSS & OptiScaler Vault", sub: "View", action: () => { closeDetail(); state.view = "vault"; renderSidebar(); renderMain(); } });
    cmds.push({ label: "Open Settings & Personalization", sub: `v${state.appVersion} · ${runtimeName()}`, action: () => { closeDetail(); state.view = "settings"; renderSidebar(); renderMain(); } });
    for (const t of THEMES) {
      cmds.push({ label: `Theme: ${t.name} (${t.group})`, sub: t.desc, action: async () => { applyTheme(t.id); await state.api.update_settings({ theme: t.id }); } });
    }
    return q ? cmds.filter((c) => c.label.toLowerCase().includes(q) || c.sub.toLowerCase().includes(q)).slice(0, 14) : cmds.slice(0, 14);
  }

  function renderCmdResults(q) {
    const list = buildCommands(q);
    state.cmdIndex = Math.min(state.cmdIndex, Math.max(0, list.length - 1));
    const host = $("#cmd-results");
    host.innerHTML = list.length
      ? list.map((c, i) => `<button class="cmd-item ${i === state.cmdIndex ? "selected" : ""}" data-ci="${i}"><span>${esc(c.label)}</span><span class="cmd-item-sub">${esc(c.sub)}</span></button>`).join("")
      : `<div class="muted" style="padding:16px;text-align:center">No matching commands.</div>`;
    $$("[data-ci]", host).forEach((btn) => { btn.onclick = () => { closeCommandPalette(); list[Number(btn.dataset.ci)].action(); }; });
    return list;
  }

  function openCommandPalette() { $("#cmd-backdrop").classList.remove("hidden"); const inp = $("#cmd-input"); inp.value = ""; state.cmdIndex = 0; renderCmdResults(""); inp.focus(); }
  function closeCommandPalette() { $("#cmd-backdrop").classList.add("hidden"); }

  $("#cmd-backdrop").addEventListener("click", (e) => { if (e.target.id === "cmd-backdrop") closeCommandPalette(); });
  $("#cmd-input").addEventListener("input", (e) => { state.cmdIndex = 0; renderCmdResults(e.target.value); });
  $("#cmd-input").addEventListener("keydown", (e) => {
    const list = buildCommands(e.target.value);
    if (e.key === "ArrowDown") { e.preventDefault(); state.cmdIndex = Math.min(list.length - 1, state.cmdIndex + 1); renderCmdResults(e.target.value); }
    else if (e.key === "ArrowUp") { e.preventDefault(); state.cmdIndex = Math.max(0, state.cmdIndex - 1); renderCmdResults(e.target.value); }
    else if (e.key === "Enter" && list[state.cmdIndex]) { closeCommandPalette(); list[state.cmdIndex].action(); }
  });

  // ================= FIRST-START ONBOARDING WIZARD =================
  function openOnboardingWizard(isRerun = false) {
    const backdrop = $("#onboarding-backdrop");
    if (!backdrop) return;
    let step = 0;
    const draft = {
      ui_mode: state.settings.ui_mode || "detailed",
      theme: state.settings.theme || "obsidian",
      roundness: state.settings.roundness || "balanced",
      motion: state.settings.motion || "full",
      auto_backup_on_launch: state.settings.auto_backup_on_launch !== false,
      auto_backup_on_exit: state.settings.auto_backup_on_exit !== false,
      auto_fetch_covers: state.settings.auto_fetch_covers !== false,
      auto_fetch_genres: state.settings.auto_fetch_genres !== false,
      trophy_popups: state.settings.trophy_popups !== false,
      trophy_sound: state.settings.trophy_sound !== false,
    };

    const closeWizard = () => {
      backdrop.classList.add("hidden");
      backdrop.innerHTML = "";
    };

    const finish = async (scanAfter = false) => {
      Object.assign(state.settings, draft, { onboarding_completed: true });
      applyTheme(draft.theme);
      applyMotion(draft.motion);
      applyAppearance();
      applyUiMode(draft.ui_mode, false);
      await state.api.update_settings({ ...draft, onboarding_completed: true });
      closeWizard();
      renderSidebar();
      renderMain({ skipHistory: true });
      toast(isRerun ? "Preferences updated!" : "Welcome to Kestrel Launcher!", "success");
      if (scanAfter) runLibraryScanModal();
    };

    const renderStep = () => {
      let bodyHtml = "";
      if (step === 0) {
        bodyHtml = `
          <h3 style="margin:0 0 4px;font-size:16px">How would you like Kestrel to feel?</h3>
          <p class="dim" style="margin:0 0 12px;font-size:12.5px">You can toggle this anytime from the top titlebar.</p>
          <div class="ob-mode-grid">
            <button type="button" class="ob-mode-card ${draft.ui_mode === "simple" ? "active" : ""}" data-ob-mode="simple">
              <strong>Simple Mode ${draft.ui_mode === "simple" ? `<span class="pill pill-accent">Selected</span>` : ""}</strong>
              <p>A calm, distraction-free console-style launcher focused on playing your games.</p>
              <ul class="ob-mode-list">
                <li>Clean Library, Favorites &amp; Tier Lists</li>
                <li>PlayStation-style Trophies &amp; Captures</li>
                <li>Automatic background save backups</li>
                <li>Zero modding/tuning clutter</li>
              </ul>
            </button>
            <button type="button" class="ob-mode-card ${draft.ui_mode === "detailed" ? "active" : ""}" data-ob-mode="detailed">
              <strong>Detailed Mode ${draft.ui_mode === "detailed" ? `<span class="pill pill-accent">Selected</span>` : ""}</strong>
              <p>Full power-user PC launcher &amp; optimization workstation.</p>
              <ul class="ob-mode-list">
                <li>Everything in Simple Mode</li>
                <li>OptiScaler (+ DLSS 5 NR) &amp; scale overrides</li>
                <li>DLSS Swapper, Vault &amp; preset overrides</li>
                <li>Ultra+ Unreal Engine &amp; Post-FX config tools</li>
              </ul>
            </button>
          </div>
        `;
      } else if (step === 1) {
        const themeGroup = (grp, label) => `
          <div style="font-size:10.5px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:var(--text-muted);margin:${grp === "dark" ? "6px" : "14px"} 0 8px">${label}</div>
          <div class="ob-theme-grid">
            ${THEMES.filter((t) => t.group === grp).map((t) => `
              <button type="button" class="ob-theme-btn ${draft.theme === t.id ? "active" : ""}" data-ob-theme="${t.id}">
                <div class="ob-theme-swatch" style="background:${t.grad || t.bg};--sw-accent:${t.accent}"></div>
                <strong>${esc(t.name)}</strong>
              </button>
            `).join("")}
          </div>
        `;
        bodyHtml = `
          <h3 style="margin:0 0 4px;font-size:16px">Pick your theme</h3>
          <p class="dim" style="margin:0 0 8px;font-size:12.5px">Click any theme to preview it live across the entire launcher.</p>
          ${themeGroup("dark", "Dark Themes (5)")}
          ${themeGroup("light", "Light Themes (5)")}
          <div class="field-grid mt-3">
            <div class="field"><label>Corner Roundness</label>
              <select id="ob-round" class="select">
                <option value="sharp" ${draft.roundness === "sharp" ? "selected" : ""}>Sharp</option>
                <option value="balanced" ${draft.roundness === "balanced" ? "selected" : ""}>Balanced</option>
                <option value="rounded" ${draft.roundness === "rounded" ? "selected" : ""}>Rounded</option>
              </select>
            </div>
            <div class="field"><label>Animations</label>
              <select id="ob-motion" class="select">
                <option value="full" ${draft.motion === "full" ? "selected" : ""}>Full Smooth Animations</option>
                <option value="reduced" ${draft.motion === "reduced" ? "selected" : ""}>Reduced Motion</option>
                <option value="instant" ${draft.motion === "instant" ? "selected" : ""}>Instant</option>
              </select>
            </div>
          </div>
        `;
      } else {
        bodyHtml = `
          <h3 style="margin:0 0 4px;font-size:16px">Quick defaults</h3>
          <p class="dim" style="margin:0 0 14px;font-size:12.5px">All options can be fine-tuned anytime inside Settings.</p>
          <div class="field-grid" style="gap:14px">
            <label class="switch"><input type="checkbox" id="ob-prebak" ${draft.auto_backup_on_launch ? "checked" : ""} /><span class="switch-track"></span><span>Auto-backup saves before launch</span></label>
            <label class="switch"><input type="checkbox" id="ob-postbak" ${draft.auto_backup_on_exit ? "checked" : ""} /><span class="switch-track"></span><span>Auto-backup saves after exit</span></label>
            <label class="switch"><input type="checkbox" id="ob-covers" ${draft.auto_fetch_covers ? "checked" : ""} /><span class="switch-track"></span><span>Auto-fetch cover art online</span></label>
            <label class="switch"><input type="checkbox" id="ob-genres" ${draft.auto_fetch_genres ? "checked" : ""} /><span class="switch-track"></span><span>Auto-sort games into genre folders</span></label>
            <label class="switch"><input type="checkbox" id="ob-tpop" ${draft.trophy_popups ? "checked" : ""} /><span class="switch-track"></span><span>PS5-style trophy pop-ups</span></label>
            <label class="switch"><input type="checkbox" id="ob-tsnd" ${draft.trophy_sound ? "checked" : ""} /><span class="switch-track"></span><span>Trophy unlock chime sound</span></label>
          </div>
          ${!state.games.length ? `<div class="notice notice-info mt-3">${icon("folder")}<div>No games added yet — you can scan your Games folder right after finishing setup.</div></div>` : `<div class="notice notice-ok mt-3">${icon("check")}<div>Your existing library of <strong>${state.games.length}</strong> game(s) is ready and untouched.</div></div>`}
        `;
      }

      backdrop.innerHTML = `
        <div class="onboarding-card">
          <div class="ob-head">
            <div class="ob-brand">
              <img src="assets/kestrel_mark.png" alt="Kestrel" onerror="this.style.display='none'" />
              <div>
                <h2>Welcome to Kestrel</h2>
                <p>Personalize your launcher · v${esc(state.appVersion)} · ${runtimeName()}</p>
              </div>
            </div>
            <div class="ob-steps">
              ${[0, 1, 2].map((i) => `<span class="ob-step-dot ${i === step ? "active" : i < step ? "done" : ""}"></span>`).join("")}
            </div>
          </div>
          ${bodyHtml}
          <div class="ob-foot">
            <div>
              ${step > 0 ? `<button type="button" class="btn btn-ghost btn-sm" id="ob-back">${icon("back")} Back</button>` : isRerun ? `<button type="button" class="btn btn-ghost btn-sm" id="ob-cancel">Cancel</button>` : `<button type="button" class="btn btn-ghost btn-sm" id="ob-skip">Skip for now</button>`}
            </div>
            <div class="row-inline">
              ${step < 2
                ? `<button type="button" class="btn btn-primary" id="ob-next">Continue ${icon("forward")}</button>`
                : `${!state.games.length ? `<button type="button" class="btn btn-secondary" id="ob-finish-scan">${icon("folder")} Finish &amp; Scan Games</button>` : ""}<button type="button" class="btn btn-primary" id="ob-finish">${icon("check")} Start Using Kestrel</button>`}
            </div>
          </div>
        </div>
      `;

      $$("[data-ob-mode]", backdrop).forEach((b) => {
        b.onclick = () => {
          draft.ui_mode = b.dataset.obMode;
          applyUiMode(draft.ui_mode, false);
          renderStep();
        };
      });
      $$("[data-ob-theme]", backdrop).forEach((b) => {
        b.onclick = () => {
          draft.theme = b.dataset.obTheme;
          applyTheme(draft.theme);
          renderStep();
        };
      });
      if ($("#ob-round")) $("#ob-round").onchange = (e) => { draft.roundness = e.target.value; state.settings.roundness = draft.roundness; applyAppearance(); };
      if ($("#ob-motion")) $("#ob-motion").onchange = (e) => { draft.motion = e.target.value; applyMotion(draft.motion); };
      if ($("#ob-prebak")) $("#ob-prebak").onchange = (e) => { draft.auto_backup_on_launch = e.target.checked; };
      if ($("#ob-postbak")) $("#ob-postbak").onchange = (e) => { draft.auto_backup_on_exit = e.target.checked; };
      if ($("#ob-covers")) $("#ob-covers").onchange = (e) => { draft.auto_fetch_covers = e.target.checked; };
      if ($("#ob-genres")) $("#ob-genres").onchange = (e) => { draft.auto_fetch_genres = e.target.checked; };
      if ($("#ob-tpop")) $("#ob-tpop").onchange = (e) => { draft.trophy_popups = e.target.checked; };
      if ($("#ob-tsnd")) $("#ob-tsnd").onchange = (e) => { draft.trophy_sound = e.target.checked; };

      if ($("#ob-back")) $("#ob-back").onclick = () => { step -= 1; renderStep(); };
      if ($("#ob-cancel")) $("#ob-cancel").onclick = () => { applyTheme(state.settings.theme); applyMotion(state.settings.motion); applyAppearance(); applyUiMode(state.settings.ui_mode, false); closeWizard(); };
      if ($("#ob-skip")) $("#ob-skip").onclick = async () => { state.settings.onboarding_completed = true; await state.api.update_settings({ onboarding_completed: true }); closeWizard(); };
      if ($("#ob-next")) $("#ob-next").onclick = () => { step += 1; renderStep(); };
      if ($("#ob-finish")) $("#ob-finish").onclick = () => finish(false);
      if ($("#ob-finish-scan")) $("#ob-finish-scan").onclick = () => finish(true);
    };

    backdrop.classList.remove("hidden");
    renderStep();
  }

  // ================= v1.1: HARDWARE RATING, GAME ESTIMATOR & BUG REPORTS =================
  function renderHwRatingHtml(res) {
    if (!res || !res.ok) return "";
    const barW = (sc) => Math.max(4, Math.min(100, Math.round((Number(sc || 0) / 300) * 100)));
    const spec = res.online_specs;
    return `
      <div class="hw-rating-box">
        <div class="row-inline" style="gap:14px;align-items:center;justify-content:space-between">
          <div class="row-inline" style="gap:12px;align-items:center;flex:1;min-width:220px">
            <div class="hw-grade-badge">${esc(res.overall?.grade || "B")}</div>
            <div>
              <div class="row-inline" style="gap:6px">
                <strong style="font-size:14.5px">${esc(res.overall?.label || "")}</strong>
                <span class="pill pill-accent mono">${res.overall?.score} pts (Relative)</span>
                <span class="pill">${esc(res.overall?.percentile || "")}</span>
              </div>
              <div class="dim" style="font-size:11.5px;margin-top:2px">Sweet spot: <strong>${esc(res.sweet_spot || "")}</strong> · Source: ${esc(res.source || "")}</div>
            </div>
          </div>
        </div>
        <div class="mt-2">
          <div class="hw-score-row"><strong>GPU (Raster)</strong><div class="hw-bar"><div class="hw-bar-fill" style="width:${barW(res.gpu?.score)}%"></div></div><span class="mono muted">${res.gpu?.grade} · ${res.gpu?.score}</span></div>
          ${res.rt ? `<div class="hw-score-row" title="${esc(res.rt.note || "")}"><strong>Ray Tracing</strong><div class="hw-bar"><div class="hw-bar-fill" style="width:${barW(res.rt.score)}%;background:linear-gradient(90deg,var(--accent),#38bdf8)"></div></div><span class="mono muted">${res.rt.grade} · ${res.rt.score}</span></div>` : ""}
          ${res.pt ? `<div class="hw-score-row" title="${esc(res.pt.note || "")}"><strong>Path Tracing</strong><div class="hw-bar"><div class="hw-bar-fill" style="width:${barW(res.pt.score)}%;background:linear-gradient(90deg,#a855f7,var(--accent))"></div></div><span class="mono muted">${res.pt.grade} · ${res.pt.score}</span></div>` : ""}
          <div class="hw-score-row"><strong>CPU</strong><div class="hw-bar"><div class="hw-bar-fill" style="width:${barW(res.cpu?.score)}%"></div></div><span class="mono muted">${res.cpu?.grade} · ${res.cpu?.score}</span></div>
          <div class="hw-score-row"><strong>RAM</strong><div class="hw-bar"><div class="hw-bar-fill" style="width:${barW(res.ram?.score)}%"></div></div><span class="mono muted">${res.ram?.grade} · ${res.ram?.gb} GB</span></div>
        </div>
        ${(res.rt || res.pt) ? `
          <div class="mt-2 dim" style="font-size:11px">
            ${res.rt ? `<strong>Ray Tracing:</strong> ${esc(res.rt.label)} (${esc(res.rt.note)})` : ""}
            ${res.pt ? `<br/><strong>Path Tracing:</strong> ${esc(res.pt.label)} (${esc(res.pt.note)})` : ""}
          </div>
        ` : ""}
        ${spec ? `
          <div class="mt-2 muted" style="font-size:11px">
            Online GPU DB match: <strong>${esc(spec.matched_name)}</strong>
            ${spec.architecture ? ` · ${esc(spec.architecture)}` : ""}
            ${spec.release_year ? ` (${esc(spec.release_year)})` : ""}
            ${spec.fp32_tflops ? ` · ${spec.fp32_tflops} TFLOPS FP32` : ""}
            ${spec.bandwidth_gbps ? ` · ${spec.bandwidth_gbps} GB/s` : ""}
            ${spec.cores ? ` · ${spec.cores} cores` : ""}
          </div>
        ` : ""}
        <p class="muted" style="font-size:10.5px;margin:8px 0 0">${esc(res.note || "")} (${esc(res.baseline_label || "")})</p>
      </div>
    `;
  }

  function renderPerfResultHtml(r) {
    if (!r || !r.ok) {
      return `<div class="notice notice-warn mt-2">${icon("alert")}<div>${esc(r?.error || "Could not estimate performance.")}</div></div>`;
    }
    const badgeCls = r.badge === "danger" ? "pill-danger" : r.badge === "warn" ? "pill-warn" : r.badge === "accent" ? "pill-accent" : "pill-success";
    const req = r.requirements || {};
    const est = r.estimates || {};
    return `
      <div class="hw-rating-box">
        <div class="row-inline" style="justify-content:space-between;align-items:flex-start;gap:12px">
          <div style="flex:1;min-width:200px">
            <div class="row-inline" style="gap:6px">
              <strong style="font-size:15px">${esc(r.title)}</strong>
              ${r.installed ? `<span class="pill">Installed</span>` : `<span class="pill pill-accent">Online Lookup</span>`}
              <span class="pill ${badgeCls}">${esc(r.verdict)}</span>
            </div>
            <div class="dim" style="font-size:11.5px;margin-top:3px">
              Target preset: <strong>${esc(r.preset)}</strong> · ${esc(r.source)}
              ${r.release_year ? ` · ${r.release_year}` : ""}
            </div>
          </div>
          <div style="text-align:right">
            <div class="mono" style="font-size:13px;font-weight:700">${r.pct_of_recommended}% of Rec.</div>
            <div class="muted mono" style="font-size:11px">${r.pct_of_minimum}% of Min.</div>
          </div>
        </div>
        <div class="perf-fps-grid">
          <div class="perf-fps-cell"><div class="pf-res">1080p High</div><div class="pf-val">${esc(est["1080p_high"] || "?")}</div></div>
          <div class="perf-fps-cell"><div class="pf-res">1440p High</div><div class="pf-val">${esc(est["1440p_high"] || "?")}</div></div>
          <div class="perf-fps-cell"><div class="pf-res">1440p Upscaled</div><div class="pf-val">${esc(est["1440p_upscaled"] || "?")}</div></div>
          <div class="perf-fps-cell"><div class="pf-res">4K High</div><div class="pf-val">${esc(est["4k_high"] || "?")}</div></div>
          <div class="perf-fps-cell"><div class="pf-res">4K Upscaled</div><div class="pf-val">${esc(est["4k_upscaled"] || "?")}</div></div>
        </div>
        <div class="mt-2" style="font-size:11.5px">
          <strong>Bottleneck / Headroom:</strong> ${(r.bottlenecks || []).map((b) => esc(b)).join(" · ")}
        </div>
        ${(req.min_gpu || req.rec_gpu || req.min_ram_gb || req.rec_ram_gb) ? `
          <div class="field-grid mt-2" style="font-size:11px">
            <div><span class="muted">Minimum (Steam)</span><div class="dim">${esc(req.min_gpu || "—")}${req.min_ram_gb ? ` · ${req.min_ram_gb} GB RAM` : ""}${req.min_storage_gb ? ` · ${req.min_storage_gb} GB disk` : ""}</div></div>
            <div><span class="muted">Recommended (Steam)</span><div class="dim">${esc(req.rec_gpu || "—")}${req.rec_ram_gb ? ` · ${req.rec_ram_gb} GB RAM` : ""}${req.rec_storage_gb ? ` · ${req.rec_storage_gb} GB disk` : ""}</div></div>
          </div>
        ` : ""}
        <p class="muted" style="font-size:10.5px;margin:8px 0 0">${esc(r.note || "")}</p>
      </div>
    `;
  }

  function openPerfEstimatorModal(presetGame = null) {
    const installedOpts = [...state.games].sort((a, b) => a.title.localeCompare(b.title));
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("chart")} Approximate Game Performance Estimator</h3>
          <p class="panel-desc">Guess roughly how installed games or any other title may run on your detected hardware (relative estimate).</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="field-grid">
        <div class="field"><label>Installed Game</label>
          <select id="pe-installed" class="select">
            <option value="">— Select from library —</option>
            ${installedOpts.map((g) => `<option value="${esc(g.id)}" ${presetGame && presetGame.id === g.id ? "selected" : ""}>${esc(g.title)}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label>Or Search Any Other Title (Steam)</label>
          <div class="row-inline" style="flex-wrap:nowrap">
            <input id="pe-query" class="input" placeholder="e.g. Cyberpunk 2077, Elden Ring, Black Myth…" value="${esc(presetGame ? presetGame.title : "")}" />
            <button class="btn btn-sm btn-secondary" id="pe-search-btn">${icon("search")} Search</button>
          </div>
        </div>
      </div>
      <div class="row-inline mt-2" style="justify-content:space-between">
        <span class="muted" style="font-size:11px">Upscaled estimates approximate DLSS/FSR/XeSS Quality mode.</span>
        <button class="btn btn-sm btn-primary" id="pe-run-btn">${icon("sparkles")} Estimate Performance</button>
      </div>
      <div id="pe-search-list"></div>
      <div id="pe-result" class="mt-2"></div>
    `);

    const runEst = async (gameId = "", title = "", appid = "") => {
      const box = $("#pe-result");
      if (box) box.innerHTML = `<div class="muted mt-2">Checking requirements &amp; estimating…</div>`;
      const res = await state.api.estimate_game_perf(gameId, title, appid, false);
      if (box) box.innerHTML = renderPerfResultHtml(res);
    };

    const doSearch = async () => {
      const q = $("#pe-query").value.trim();
      const listEl = $("#pe-search-list");
      if (q.length < 2) { toast("Enter at least 2 characters to search.", "info"); return; }
      listEl.innerHTML = `<div class="muted mt-1" style="font-size:11.5px">Searching Steam Store…</div>`;
      const items = await state.api.search_perf_titles(q);
      if (!items.length) {
        listEl.innerHTML = `<div class="muted mt-1" style="font-size:11.5px">No matching titles found online. You can still click Estimate Performance for a generic guess.</div>`;
        return;
      }
      listEl.innerHTML = `<div class="perf-search-results">${items.map((it) => `
        <button type="button" class="perf-search-item" data-pe-aid="${esc(it.appid)}" data-pe-name="${esc(it.name)}">
          ${it.tiny_image ? `<img src="${esc(it.tiny_image)}" alt="" />` : ""}
          <span style="font-size:12.5px;font-weight:600;flex:1">${esc(it.name)}</span>
          <span class="muted mono" style="font-size:10.5px">AppID ${esc(it.appid)}</span>
        </button>
      `).join("")}</div>`;
      $$("[data-pe-aid]", listEl).forEach((b) => {
        b.onclick = () => {
          $("#pe-installed").value = "";
          $("#pe-query").value = b.dataset.peName;
          listEl.innerHTML = "";
          runEst("", b.dataset.peName, b.dataset.peAid);
        };
      });
    };

    $("#pe-search-btn").onclick = doSearch;
    $("#pe-query").onkeydown = (e) => { if (e.key === "Enter") doSearch(); };
    $("#pe-installed").onchange = () => {
      const gid = $("#pe-installed").value;
      const gm = getGame(gid);
      if (gm) {
        $("#pe-query").value = gm.title;
        $("#pe-search-list").innerHTML = "";
        runEst(gm.id, gm.title, gm.steam_appid || "");
      }
    };
    $("#pe-run-btn").onclick = () => {
      const gid = $("#pe-installed").value;
      const q = $("#pe-query").value.trim();
      if (gid) {
        const gm = getGame(gid);
        runEst(gid, gm?.title || q, gm?.steam_appid || "");
      } else {
        runEst("", q, "");
      }
    };

    if (presetGame) {
      runEst(presetGame.id, presetGame.title, presetGame.steam_appid || "");
    }
  }

  function openBugReportModal(defaultKind = "bug") {
    let kind = defaultKind === "feedback" ? "feedback" : "bug";
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon(kind === "bug" ? "alert" : "sparkles")} Bug Report &amp; Feedback</h3>
          <p class="panel-desc">Opens a pre-filled GitHub Issue on <code>${esc(state.repoSlug)}</code> or copies a sanitized diagnostic report.</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="field-grid">
        <div class="field"><label>Type</label>
          <select id="br-kind" class="select">
            <option value="bug" ${kind === "bug" ? "selected" : ""}>Bug Report</option>
            <option value="feedback" ${kind === "feedback" ? "selected" : ""}>Feedback / Feature Idea</option>
          </select>
        </div>
        <div class="field"><label>Short Title</label><input id="br-title" class="input" placeholder="${kind === "bug" ? "e.g. Crash when opening saves tab" : "e.g. Add controller support"}" /></div>
      </div>
      <div class="field mt-2">
        <label>Details</label>
        <textarea id="br-details" class="textarea" style="font-family:var(--font-sans);min-height:110px" placeholder="Steps to reproduce, what you expected, or your feedback…"></textarea>
      </div>
      <div class="row-inline mt-2" style="gap:16px">
        <label class="switch"><input type="checkbox" id="br-hw" checked /><span class="switch-track"></span><span>Include basic hardware specs</span></label>
        <label class="switch"><input type="checkbox" id="br-logs" ${kind === "bug" ? "checked" : ""} /><span class="switch-track"></span><span>Include sanitized recent log (no username)</span></label>
      </div>
      <div class="row-inline mt-3" style="justify-content:flex-end">
        <button class="btn btn-sm btn-secondary" id="br-copy">${icon("copy")} Copy Report</button>
        <button class="btn btn-sm btn-primary" id="br-open-gh">${icon("github")} Open on GitHub</button>
      </div>
    `);
    const makePayload = () => state.api.build_bug_report(
      $("#br-kind").value,
      $("#br-title").value.trim(),
      $("#br-details").value.trim(),
      $("#br-hw").checked,
      $("#br-logs").checked,
    );
    $("#br-copy").onclick = async () => {
      const p = await makePayload();
      const text = `# ${p.title}\n\n${p.body}`;
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        await state.api.copy_to_clipboard(text);
      }
      toast("Sanitized report copied to clipboard!", "success");
    };
    $("#br-open-gh").onclick = async () => {
      const p = await makePayload();
      await state.api.open_url(p.issue_url);
      toast("Opened pre-filled issue on GitHub!", "success");
    };
  }

  // ================= v1.1: LAUNCH PROFILES, CRASH WATCHDOG & BIG PICTURE =================
  function openLaunchProfileModal(g, existing = null, onSaved = null) {
    const pr = existing || { id: "", name: "", exe_path: g.exe_path || "", launch_args: g.launch_args || "", working_dir: "", run_as_admin: false };
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("rocket")} ${existing ? "Edit" : "New"} Launch Profile — ${esc(g.title)}</h3>
          <p class="panel-desc">Override executable, arguments, working folder, or admin rights for this profile.</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="field-grid">
        <div class="field"><label>Profile Name</label><input id="lp-name" class="input" placeholder="e.g. Couch 4K HDR" value="${esc(pr.name)}" /></div>
        <div class="field"><label>Launch Arguments</label><input id="lp-args" class="input mono" placeholder="-dx12 -fullscreen" value="${esc(pr.launch_args || "")}" /></div>
      </div>
      <div class="field mt-2"><label>Executable Path</label>
        <div class="row-inline" style="flex-wrap:nowrap">
          <input id="lp-exe" class="input mono" value="${esc(pr.exe_path || g.exe_path || "")}" />
          <button class="btn btn-sm btn-secondary" id="lp-pick-exe">Browse</button>
        </div>
      </div>
      <div class="field mt-2"><label>Working Directory (Optional)</label>
        <input id="lp-wd" class="input mono" placeholder="Defaults to executable folder" value="${esc(pr.working_dir || "")}" />
      </div>
      <div class="row-inline mt-3" style="justify-content:space-between">
        <label class="switch"><input type="checkbox" id="lp-admin" ${pr.run_as_admin ? "checked" : ""} /><span class="switch-track"></span><span>Run as Administrator</span></label>
        <div class="row-inline">
          <button class="btn btn-sm btn-ghost" onclick="window.__closeModal()">Cancel</button>
          <button class="btn btn-sm btn-primary" id="lp-save">${icon("check")} Save Profile</button>
        </div>
      </div>
    `);
    $("#lp-name").focus();
    $("#lp-pick-exe").onclick = async () => {
      const p = await state.api.pick_file("Select executable for profile", ["Executables (*.exe)", "All files (*.*)"]);
      if (p) $("#lp-exe").value = p;
    };
    $("#lp-save").onclick = async () => {
      const name = $("#lp-name").value.trim();
      if (!name) { toast("Enter a profile name.", "error"); return; }
      const r = await state.api.save_launch_profile(g.id, {
        id: pr.id || "",
        name,
        exe_path: $("#lp-exe").value.trim() || g.exe_path,
        launch_args: $("#lp-args").value,
        working_dir: $("#lp-wd").value.trim(),
        run_as_admin: $("#lp-admin").checked,
      });
      if (r.ok && r.game) {
        upsertGame(r.game);
        closeModal();
        toast(`Saved profile "${name}"`, "success");
        if (onSaved) onSaved(r.game);
      } else {
        toast(r.error || "Could not save profile.", "error");
      }
    };
  }

  function openCrashWatchdogModal(ev) {
    const g = getGame(ev.game_id);
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("alert")} Possible Early Crash — ${esc(ev.title || g?.title || "Game")}</h3>
          <p class="panel-desc">Session ended after <strong>${ev.duration_sec}s</strong> with exit code <code class="mono">${ev.exit_code}</code>${ev.profile_name ? ` (profile: <strong>${esc(ev.profile_name)}</strong>)` : ""}.</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="notice notice-warn">
        ${icon("alert")}
        <div>If the game crashed right after launch, try inspecting the log, disabling OptiScaler / Unreal Engine tweaks, or restoring your pre-launch save backup.</div>
      </div>
      <div class="row-inline mt-3" style="flex-wrap:wrap">
        ${g ? `<button class="btn btn-sm btn-secondary" id="cw-folder">${icon("folder")} Open Game Folder</button>` : ""}
        <button class="btn btn-sm btn-secondary" id="cw-log">${icon("fileText")} Open App Log</button>
        ${g ? `<button class="btn btn-sm btn-secondary" id="cw-opti">${icon("sparkles")} OptiScaler &amp; DLSS</button>` : ""}
        ${g ? `<button class="btn btn-sm btn-secondary" id="cw-saves">${icon("shield")} Saves &amp; Backups</button>` : ""}
        <button class="btn btn-sm btn-ghost" id="cw-bug">${icon("github")} Report Issue</button>
        <button class="btn btn-sm btn-primary" style="margin-left:auto" onclick="window.__closeModal()">Dismiss</button>
      </div>
    `);
    if ($("#cw-folder") && g) $("#cw-folder").onclick = () => state.api.open_in_explorer(g.install_dir);
    if ($("#cw-log")) $("#cw-log").onclick = () => state.api.open_app_log();
    if ($("#cw-opti") && g) $("#cw-opti").onclick = () => { closeModal(); openDetail(g.id, "optiscaler"); };
    if ($("#cw-saves") && g) $("#cw-saves").onclick = () => { closeModal(); openDetail(g.id, "saves"); };
    if ($("#cw-bug")) $("#cw-bug").onclick = () => { closeModal(); openBugReportModal("bug"); };
  }

  // ---- Big Picture & Native Gamepad (XInput / DualSense / Switch Pro) Navigation ----
  const gpState = { active: false, focusEl: null, rafId: 0, lastBtn: {}, lastMoveAt: 0 };

  function toggleBigPicture(forceVal = null) {
    const next = forceVal === null ? !document.body.classList.contains("big-picture") : !!forceVal;
    document.body.classList.toggle("big-picture", next);
    const btn = $("#btn-big-picture");
    if (btn) btn.classList.toggle("active", next);
    const bar = $("#bp-hint-bar");
    if (bar) bar.classList.toggle("hidden", !next);
    if (next) {
      if (!state.maximized) toggleMaximize();
      ensureGpFocus();
      startGamepadLoop();
      toast("Big Picture Mode enabled (F11 or Y to exit)", "info", 2400);
    } else {
      clearGpFocus();
      if (!hasConnectedGamepad()) stopGamepadLoop();
    }
  }

  function hasConnectedGamepad() {
    try {
      const gps = navigator.getGamepads ? navigator.getGamepads() : [];
      return Array.from(gps).some((g) => g && g.connected);
    } catch {
      return false;
    }
  }

  function getFocusableScope() {
    if (!$("#modal-backdrop").classList.contains("hidden")) return $("#modal-box");
    if (!$("#detail-overlay").classList.contains("hidden")) return $("#detail-panel");
    return $("#main-viewport");
  }

  function getFocusableElements() {
    const scope = getFocusableScope();
    const sel = ".game-card, .list-row, .detail-tab, .ach-card, .btn:not([disabled]), .nav-item, .perf-search-item, select, input[type='text']";
    return $$(sel, scope).filter((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
    });
  }

  function clearGpFocus() {
    if (gpState.focusEl) gpState.focusEl.classList.remove("gp-focus");
    gpState.focusEl = null;
  }

  function setGpFocus(el) {
    if (!el) return;
    if (gpState.focusEl && gpState.focusEl !== el) gpState.focusEl.classList.remove("gp-focus");
    gpState.focusEl = el;
    el.classList.add("gp-focus");
    el.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
  }

  function ensureGpFocus() {
    if (gpState.focusEl && document.body.contains(gpState.focusEl)) return gpState.focusEl;
    const list = getFocusableElements();
    if (list.length) {
      setGpFocus(list[0]);
      return list[0];
    }
    return null;
  }

  function moveGpFocus(dx, dy) {
    const cur = ensureGpFocus();
    const list = getFocusableElements();
    if (!list.length) return;
    if (!cur) return setGpFocus(list[0]);
    const cr = cur.getBoundingClientRect();
    const cx = cr.left + cr.width / 2;
    const cy = cr.top + cr.height / 2;
    let best = null;
    let bestScore = Infinity;
    for (const el of list) {
      if (el === cur) continue;
      const r = el.getBoundingClientRect();
      const ex = r.left + r.width / 2;
      const ey = r.top + r.height / 2;
      const vx = ex - cx;
      const vy = ey - cy;
      if (dx !== 0 && Math.sign(vx) !== dx) continue;
      if (dy !== 0 && Math.sign(vy) !== dy) continue;
      const primary = dx !== 0 ? Math.abs(vx) : Math.abs(vy);
      const secondary = dx !== 0 ? Math.abs(vy) : Math.abs(vx);
      const score = primary + secondary * 2.4;
      if (score < bestScore) {
        bestScore = score;
        best = el;
      }
    }
    if (best) setGpFocus(best);
  }

  function cycleGpTab(dir) {
    if (!$("#detail-overlay").classList.contains("hidden")) {
      const tabs = $$(".detail-tab", $("#detail-panel")).filter((b) => getComputedStyle(b).display !== "none");
      if (!tabs.length) return;
      const idx = tabs.findIndex((b) => b.classList.contains("active"));
      const next = tabs[(idx + dir + tabs.length) % tabs.length];
      if (next) next.click();
    } else {
      const views = ["library", "favorites", "trophies", "rankings", "backups", "stats", "perf", "vault", "settings"];
      const idx = Math.max(0, views.indexOf(state.view));
      const nextView = views[(idx + dir + views.length) % views.length];
      state.view = nextView;
      renderSidebar();
      renderMain();
      setTimeout(() => { clearGpFocus(); ensureGpFocus(); }, 120);
    }
  }

  function pollGamepads() {
    gpState.rafId = 0;
    const gps = navigator.getGamepads ? navigator.getGamepads() : [];
    const pad = Array.from(gps).find((g) => g && g.connected);
    if (!pad) {
      if (!document.body.classList.contains("big-picture")) return;
      gpState.rafId = requestAnimationFrame(pollGamepads);
      return;
    }

    const now = performance.now();
    const pressed = (idx) => !!(pad.buttons[idx] && pad.buttons[idx].pressed);
    const justPressed = (idx) => {
      const cur = pressed(idx);
      const prev = !!gpState.lastBtn[idx];
      gpState.lastBtn[idx] = cur;
      return cur && !prev;
    };

    const ax = pad.axes[0] || 0;
    const ay = pad.axes[1] || 0;
    let dx = 0, dy = 0;
    if (pressed(14) || ax < -0.55) dx = -1;
    else if (pressed(15) || ax > 0.55) dx = 1;
    else if (pressed(12) || ay < -0.55) dy = -1;
    else if (pressed(13) || ay > 0.55) dy = 1;

    if ((dx || dy) && (now - gpState.lastMoveAt) > 190) {
      gpState.lastMoveAt = now;
      moveGpFocus(dx, dy);
    }
    if (justPressed(0)) { // A -> Select / Open
      const el = ensureGpFocus();
      if (el) el.click();
    }
    if (justPressed(1)) { // B -> Back / Close
      if (!$("#modal-backdrop").classList.contains("hidden")) closeModal();
      else if ($("#ag-lightbox")) closeLightbox();
      else navBack();
      setTimeout(() => { clearGpFocus(); ensureGpFocus(); }, 140);
    }
    if (justPressed(2)) { // X -> Play / Stop focused game
      const el = gpState.focusEl;
      const gid = el?.dataset?.open || el?.dataset?.play || state.selectedGameId;
      if (gid) togglePlayGame(gid);
    }
    if (justPressed(3)) { // Y -> Toggle Big Picture
      toggleBigPicture();
    }
    if (justPressed(4)) cycleGpTab(-1); // LB
    if (justPressed(5)) cycleGpTab(1);  // RB
    if (justPressed(9)) { // Start -> Settings
      closeModal();
      closeDetail({ skipHistory: true });
      state.view = "settings";
      renderSidebar();
      renderMain();
      setTimeout(() => { clearGpFocus(); ensureGpFocus(); }, 120);
    }

    gpState.rafId = requestAnimationFrame(pollGamepads);
  }

  function startGamepadLoop() {
    if (!gpState.rafId) gpState.rafId = requestAnimationFrame(pollGamepads);
  }

  function stopGamepadLoop() {
    if (gpState.rafId) {
      cancelAnimationFrame(gpState.rafId);
      gpState.rafId = 0;
    }
  }

  window.addEventListener("gamepadconnected", (e) => {
    toast(`Controller connected: ${(e.gamepad?.id || "Gamepad").slice(0, 38)}`, "success", 2800);
    startGamepadLoop();
  });
  window.addEventListener("gamepaddisconnected", () => {
    toast("Controller disconnected", "info", 2000);
    if (!hasConnectedGamepad() && !document.body.classList.contains("big-picture")) stopGamepadLoop();
  });

  // ================= v1.1.1: CLOSE BEHAVIOR & TRAY + CAN I RUN IT? VIEW =================
  function handleCloseRequest() {
    const pref = state.settings.close_action || "ask";
    if (pref === "tray") return state.api.win_hide_to_tray();
    if (pref === "exit") return state.api.win_close();
    openCloseConfirmModal();
  }

  function openCloseConfirmModal() {
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("close")} Close Kestrel Launcher?</h3>
          <p class="panel-desc">Choose whether to keep Kestrel tucked in the hidden taskbar tray or exit completely.</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <label class="switch mt-2">
        <input type="checkbox" id="cc-remember" />
        <span class="switch-track"></span>
        <span>Remember my choice <span class="muted" style="font-size:11px">(can be changed later in Settings)</span></span>
      </label>
      <div class="row-inline mt-3" style="justify-content:flex-end;gap:8px">
        <button class="btn btn-sm btn-ghost" onclick="window.__closeModal()">Cancel</button>
        <button class="btn btn-sm btn-secondary" id="cc-tray">${icon("layers")} Minimize to Tray</button>
        <button class="btn btn-sm btn-danger" id="cc-exit">${icon("close")} Exit Completely</button>
      </div>
    `);
    const finish = async (action) => {
      if ($("#cc-remember")?.checked) {
        state.settings.close_action = action;
        await state.api.update_settings({ close_action: action });
      }
      closeModal();
      if (action === "tray") await state.api.win_hide_to_tray();
      else await state.api.win_close();
    };
    $("#cc-tray").onclick = () => finish("tray");
    $("#cc-exit").onclick = () => finish("exit");
  }

  async function renderPerfView(vp, tok = state.mainToken) {
    const hw = state.hardware || (await state.api.get_hardware(false));
    if (tok !== state.mainToken) return;
    state.hardware = hw;
    if (!state.hwRating) {
      try {
        state.hwRating = await state.api.rate_hardware(false);
        if (tok !== state.mainToken) return;
      } catch {}
    }
    const installedOpts = [...state.games].sort((a, b) => a.title.localeCompare(b.title));
    vp.innerHTML = `
      <div class="view-enter">
        <div class="toolbar">
          <h2 class="toolbar-title">${icon("cpu")} Can I Run It? — Specs, Rating &amp; Estimator</h2>
          <div class="toolbar-spacer"></div>
          <button class="btn btn-sm btn-primary" id="pv-rate-online">${icon("sparkles")} Refresh Rating (Online)</button>
          <button class="btn btn-sm btn-secondary" id="pv-refresh-hw">${icon("refresh")} Re-detect Specs</button>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("cpu")} Your System Specs &amp; Relative Capability</h3>
              <p class="panel-desc">Includes raster, <strong>Ray Tracing</strong>, and <strong>Path Tracing</strong> relative ratings (approximate estimates).</p>
            </div>
          </div>
          <div class="hw-detail-grid">
            <div class="hw-spec-card">
              <div class="hw-k">Graphics Card (GPU)</div>
              <div class="hw-v">${esc(hw.gpu?.name)}</div>
              <div class="hw-sub">
                ${hw.gpu?.rtx_gen ? `<span class="pill pill-accent" style="font-size:10px;padding:1px 6px">${esc(hw.gpu.rtx_gen)}</span> ` : ""}
                ${hw.gpu?.supports_native_fp8 ? `<span class="pill pill-success" style="font-size:10px;padding:1px 6px">Native FP8</span>` : ""}
                ${hw.gpu?.driver_version ? `<div class="mt-1 mono">Driver ${esc(hw.gpu.driver_version)}${hw.gpu.driver_date ? ` (${esc(hw.gpu.driver_date)})` : ""}</div>` : ""}
              </div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">VRAM &amp; Display</div>
              <div class="hw-v">${hw.gpu?.vram_gb || "?"} GB VRAM</div>
              <div class="hw-sub">${hw.display?.resolution ? `${esc(hw.display.resolution)}${hw.display.refresh_hz ? ` @ ${hw.display.refresh_hz} Hz` : ""}` : "Display info unavailable"}${hw.display?.monitors > 1 ? ` · ${hw.display.monitors} monitors` : ""}</div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Processor (CPU)</div>
              <div class="hw-v">${esc(hw.cpu)}</div>
              <div class="hw-sub">${hw.cpu_cores}C / ${hw.cpu_threads}T${hw.cpu_max_ghz ? ` · ${hw.cpu_max_ghz} GHz base` : ""}</div>
            </div>
            <div class="hw-spec-card">
              <div class="hw-k">Memory &amp; OS</div>
              <div class="hw-v">${hw.ram_gb} GB RAM</div>
              <div class="hw-sub">${esc(hw.os)}</div>
            </div>
          </div>
          <div id="pv-rating-slot">${state.hwRating ? renderHwRatingHtml(state.hwRating) : ""}</div>
        </div>

        <div class="panel mt-2">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">${icon("chart")} Estimate How a Game Will Run</h3>
              <p class="panel-desc">Pick an installed game from your library or search any other title on Steam for an approximate FPS &amp; preset estimate.</p>
            </div>
          </div>
          <div class="field-grid">
            <div class="field"><label>Installed Game</label>
              <select id="pv-installed" class="select">
                <option value="">— Select from library —</option>
                ${installedOpts.map((g) => `<option value="${esc(g.id)}">${esc(g.title)}</option>`).join("")}
              </select>
            </div>
            <div class="field"><label>Or Search Any Other Title (Steam)</label>
              <div class="row-inline" style="flex-wrap:nowrap">
                <input id="pv-query" class="input" placeholder="e.g. Cyberpunk 2077, Alan Wake 2, Elden Ring…" />
                <button class="btn btn-sm btn-secondary" id="pv-search-btn">${icon("search")} Search</button>
              </div>
            </div>
          </div>
          <div class="row-inline mt-2" style="justify-content:space-between">
            <span class="muted" style="font-size:11px">Upscaled columns approximate DLSS / FSR / XeSS Quality mode.</span>
            <button class="btn btn-sm btn-primary" id="pv-run-btn">${icon("sparkles")} Estimate Performance</button>
          </div>
          <div id="pv-search-list"></div>
          <div id="pv-result" class="mt-2"></div>
        </div>
      </div>
    `;

    const runEst = async (gameId = "", title = "", appid = "") => {
      const box = $("#pv-result");
      if (box) box.innerHTML = `<div class="muted mt-2">Checking requirements &amp; estimating…</div>`;
      const res = await state.api.estimate_game_perf(gameId, title, appid, false);
      if (tok !== state.mainToken) return;
      if (box) box.innerHTML = renderPerfResultHtml(res);
    };
    const doSearch = async () => {
      const q = $("#pv-query").value.trim();
      const listEl = $("#pv-search-list");
      if (q.length < 2) { toast("Enter at least 2 characters to search.", "info"); return; }
      listEl.innerHTML = `<div class="muted mt-1" style="font-size:11.5px">Searching Steam Store…</div>`;
      const items = await state.api.search_perf_titles(q);
      if (tok !== state.mainToken) return;
      if (!items.length) {
        listEl.innerHTML = `<div class="muted mt-1" style="font-size:11.5px">No matching titles found online. You can still click Estimate Performance for a generic guess.</div>`;
        return;
      }
      listEl.innerHTML = `<div class="perf-search-results">${items.map((it) => `
        <button type="button" class="perf-search-item" data-pv-aid="${esc(it.appid)}" data-pv-name="${esc(it.name)}">
          ${it.tiny_image ? `<img src="${esc(it.tiny_image)}" alt="" />` : ""}
          <span style="font-size:12.5px;font-weight:600;flex:1">${esc(it.name)}</span>
          <span class="muted mono" style="font-size:10.5px">AppID ${esc(it.appid)}</span>
        </button>
      `).join("")}</div>`;
      $$("[data-pv-aid]", listEl).forEach((b) => {
        b.onclick = () => {
          $("#pv-installed").value = "";
          $("#pv-query").value = b.dataset.pvName;
          listEl.innerHTML = "";
          runEst("", b.dataset.pvName, b.dataset.pvAid);
        };
      });
    };
    $("#pv-refresh-hw").onclick = async () => { state.hardware = await state.api.get_hardware(true); state.hwRating = null; renderSidebar(); renderPerfView(vp, tok); };
    $("#pv-rate-online").onclick = async () => {
      const btn = $("#pv-rate-online");
      btn.disabled = true; btn.innerHTML = `${icon("refresh")} Rating…`;
      try {
        const res = await state.api.rate_hardware(true);
        if (tok !== state.mainToken) return;
        state.hwRating = res;
        $("#pv-rating-slot").innerHTML = renderHwRatingHtml(res);
        toast(`Rated ${res.overall?.grade} · RT ${res.rt?.grade} · PT ${res.pt?.grade}`, "success", 2800);
      } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = `${icon("sparkles")} Refresh Rating (Online)`; }
      }
    };
    $("#pv-search-btn").onclick = doSearch;
    $("#pv-query").onkeydown = (e) => { if (e.key === "Enter") doSearch(); };
    $("#pv-installed").onchange = () => {
      const gm = getGame($("#pv-installed").value);
      if (gm) { $("#pv-query").value = gm.title; $("#pv-search-list").innerHTML = ""; runEst(gm.id, gm.title, gm.steam_appid || ""); }
    };
    $("#pv-run-btn").onclick = () => {
      const gid = $("#pv-installed").value;
      const q = $("#pv-query").value.trim();
      if (gid) { const gm = getGame(gid); runEst(gid, gm?.title || q, gm?.steam_appid || ""); }
      else runEst("", q, "");
    };
  }

  // ================= v1.2.0: HOWLONGTOBEAT MODAL =================
  function openHltbEditModal(g, onSaved = null) {
    const h = g.hltb || {};
    openModal(`
      <div class="panel-head">
        <div>
          <h3 class="panel-title">${icon("clock")} Completion Time — ${esc(g.title)}</h3>
          <p class="panel-desc">Enter approximate hours manually (useful offline or for mods/replays).</p>
        </div>
        <button class="tb-icon-btn" onclick="window.__closeModal()">${icon("close")}</button>
      </div>
      <div class="field-grid">
        <div class="field"><label>Main Story (hours)</label><input id="hb-main" type="number" min="0" step="0.5" class="input mono" value="${h.main_hrs || ""}" placeholder="e.g. 25" /></div>
        <div class="field"><label>Main + Extras (hours)</label><input id="hb-extra" type="number" min="0" step="0.5" class="input mono" value="${h.extra_hrs || ""}" placeholder="e.g. 60" /></div>
        <div class="field"><label>Completionist (hours)</label><input id="hb-comp" type="number" min="0" step="0.5" class="input mono" value="${h.comp_hrs || ""}" placeholder="e.g. 105" /></div>
      </div>
      <div class="row-inline mt-3" style="justify-content:flex-end">
        <button class="btn btn-sm btn-ghost" onclick="window.__closeModal()">Cancel</button>
        <button class="btn btn-sm btn-primary" id="hb-save">${icon("check")} Save Estimate</button>
      </div>
    `);
    $("#hb-save").onclick = async () => {
      const r = await state.api.save_game_hltb(
        g.id,
        Number($("#hb-main").value || 0),
        Number($("#hb-extra").value || 0),
        Number($("#hb-comp").value || 0),
      );
      if (r.ok && r.game) {
        upsertGame(r.game);
        closeModal();
        toast("Saved completion estimate!", "success");
        if (onSaved) onSaved(r.game);
      }
    };
  }

  // ================= INIT =================
  async function init() {
    hydrateChromeIcons();
    try {
      state.api = await waitForApi();
      const boot = await state.api.get_bootstrap();
      state.appVersion = boot.app_version || "1.2.0";
      state.runtime = String(boot.runtime || "python").toLowerCase();
      state.repoSlug = boot.repo_slug || state.repoSlug;
      state.repoUrl = boot.repo_url || state.repoUrl;
      state.settings = boot.settings || {};
      state.games = boot.games || [];
      state.collections = boot.collections || [];
      state.collectionColors = boot.collection_colors || {};
      state.running = boot.running || [];
      state.backupStats = boot.backup_stats || { total_bytes: 0, total_count: 0, by_game: {} };
      state.dlssVault = boot.dlss_vault || [];
      state.optiPackages = boot.optiscaler_packages || [];
      state.rankings = boot.rankings || { tier_lists: [], top_lists: [] };

      applyTheme(state.settings.theme);
      applyMotion(state.settings.motion);
      if (window.KESTREL_I18N) {
        window.KESTREL_I18N.setLanguage(state.settings.language || "en");
      }
      if (state.settings.sidebar_collapsed) {
        $("#sidebar").classList.add("collapsed");
        document.body.classList.add("sb-collapsed");
      }
      applyAppearance();
      applyUiMode(state.settings.ui_mode || "detailed", false);

      const validStartViews = new Set(["library", "favorites", "trophies", "rankings", "backups", "stats", "perf", "vault", "settings"]);
      if (validStartViews.has(state.settings.startup_view)) {
        state.view = state.settings.startup_view;
        state.navHistory = [{ view: state.view, gameId: null, tab: null }];
        state.navIndex = 0;
      }

      bindChrome();
      const winInit = await state.api.win_init_chrome();
      setMaximizedUI(winInit?.maximized);

      renderSidebar();
      renderMain({ skipHistory: true });
      updateHistoryButtons();

      state.api.get_hardware(false).then((hw) => { state.hardware = hw; renderSidebar(); });
      refreshTrophyBadge();
      setInterval(() => { if (state.running.length > 0) refreshRunning(); }, 5000);

      // Show gorgeous First-Start Onboarding Wizard if user hasn't picked preferences yet!
      if (!state.settings.onboarding_completed) {
        setTimeout(() => openOnboardingWizard(false), 180);
      } else if (state.settings.auto_check_updates !== false && (state.settings.update_github_repo || state.settings.update_manifest_url)) {
        setTimeout(async () => {
          try {
            const r = await state.api.check_app_updates();
            if (r?.ok && r.update_available && r.latest_version) {
              toast(`Update ${r.latest_version} available — open Settings → Software Updates.`, "info", 6000);
            }
          } catch {}
        }, 3500);
      }
    } catch (err) {
      document.body.innerHTML = `<div style="padding:40px;color:#fff;font-family:sans-serif"><h2>Startup Error</h2><pre>${esc(err.stack || err)}</pre></div>`;
    }
  }

  window.addEventListener("DOMContentLoaded", init);
})();
