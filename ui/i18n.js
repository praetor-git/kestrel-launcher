/* Kestrel Launcher — English / Persian (فارسی) i18n dictionary & safe RTL DOM translator */
(function () {
  "use strict";

  const FA_EXACT = {
    // ---- Chrome & Topbar ----
    "KESTREL": "کسترل",
    "Simple": "ساده",
    "Detailed": "پیشرفته",
    "Search games, mods, tweaks...": "جستجوی بازی، ماد، تنظیمات…",
    "Type a game name, action, theme, or tool...": "نام بازی، دستور، پوسته یا ابزار را بنویسید…",
    "Toggle sidebar": "نمایش/مخفی کردن نوار کناری",
    "Back (Mouse Back / Alt+←)": "بازگشت (دکمه عقب ماوس / Alt+←)",
    "Forward (Mouse Forward / Alt+→)": "جلو (دکمه جلو ماوس / Alt+→)",
    "Go to Main Library (Alt+H)": "رفتن به کتابخانه اصلی (Alt+H)",
    "Quick Search & Commands (Ctrl+K)": "جستجوی سریع و فرمان‌ها (Ctrl+K)",
    "Switch between Simple & Detailed Mode": "تغییر بین حالت ساده و پیشرفته",
    "Big Picture / Controller Mode (F11)": "حالت تصویر بزرگ / کنترلر (F11)",
    "Switch Theme": "تغییر پوسته",
    "Minimize": "کوچک کردن",
    "Maximize / Restore": "بزرگ کردن / بازگرداندن",
    "Close": "بستن",
    "Auto-fetch genres online & sort games": "دریافت خودکار ژانرها و دسته‌بندی بازی‌ها",
    "New folder / collection": "پوشه / مجموعه جدید",

    // ---- Sidebar Navigation ----
    "Library": "کتابخانه",
    "Favorites": "علاقه‌مندی‌ها",
    "Trophies": "تروفی‌ها",
    "Tier List & Top 10": "تایر لیست و ۱۰ برتر",
    "Backups & Cloud": "پشتیبان و ابری",
    "Stats & History": "آمار و تاریخچه",
    "Can I Run It?": "اجرا می‌شود؟",
    "DLL & OptiScaler": "DLSS و OptiScaler",
    "Settings": "تنظیمات",
    "GENRES & FOLDERS": "ژانرها و پوشه‌ها",
    "GENRES & FOLDERS ": "ژانرها و پوشه‌ها",

    // ---- Library & Cards ----
    "Main Library": "کتابخانه اصلی",
    "All Games": "همه بازی‌ها",
    "Add Game": "افزودن بازی",
    "Add Executable": "افزودن فایل اجرایی",
    "Scan Folder": "اسکن پوشه",
    "Filter games...": "فیلتر بازی‌ها…",
    "All": "همه",
    "Installed": "نصب‌شده",
    "Playing": "در حال اجرا",
    "Recently Played": "اخیراً بازی شده",
    "Last Played": "آخرین بازی",
    "Playtime": "زمان بازی",
    "Title": "عنوان",
    "Date Added": "تاریخ افزودن",
    "Play": "اجرا",
    "Stop": "توقف",
    "Mods": "مادها",
    "Manage": "مدیریت",
    "Back": "بازگشت",
    "Edit Art": "ویرایش کاور",
    "Backup": "پشتیبان‌گیری",
    "Backup saves now": "پشتیبان‌گیری فوری از سیوها",
    "Open Nexus Mods page": "باز کردن صفحه Nexus Mods",
    "Toggle Favorite": "افزودن/حذف علاقه‌مندی",
    "PLAYING": "در حال اجرا",
    "Continue Playing": "ادامه بازی",
    "Featured Game": "بازی ویژه",
    "No games yet": "هنوز بازی‌ای اضافه نشده",
    "No matching games": "بازی مطابقی پیدا نشد",
    "Fetch Covers": "دریافت کاورها",
    "Sort Genres": "مرتب‌سازی ژانرها",
    "Backlog": "در انتظار",
    "Completed": "تمام‌شده",
    "On Hold": "متوقف‌شده",

    // ---- Detail Tabs ----
    "Overview": "نمای کلی",
    "Media": "رسانه و تصاویر",
    "Saves & Backups": "سیوها و پشتیبان‌ها",
    "OptiScaler & DLSS": "OptiScaler و DLSS",
    "Unreal Engine (Ultra+)": "آنریل انجین (Ultra+)",
    "Post-FX & Configs": "تنظیمات تصویر و کانفیگ",

    // ---- Overview, Launch Profiles & Crash Watchdog ----
    "Game Configuration": "تنظیمات بازی",
    "Status": "وضعیت",
    "Launch Arguments": "آرگومان‌های اجرا",
    "Steam AppID (optional)": "شناسه Steam (اختیاری)",
    "Executable Path": "مسیر فایل اجرایی",
    "Browse": "مرور",
    "Nexus Mods Page URL": "آدرس صفحه Nexus Mods",
    "Open": "باز کردن",
    "Run as Administrator": "اجرا با دسترسی مدیر",
    "Save Changes": "ذخیره تغییرات",
    "Quick Actions & Collections": "عملیات سریع و مجموعه‌ها",
    "Game Folder": "پوشه بازی",
    "Binaries Folder": "پوشه باینری‌ها",
    "Cover Art Picker": "انتخاب کاور",
    "Fetch Genres": "دریافت ژانرها",
    "Desktop Shortcut": "میانبر دسکتاپ",
    "Genres & Folders": "ژانرها و پوشه‌ها",
    "Personal Notes": "یادداشت‌های شخصی",
    "Remove from Library": "حذف از کتابخانه",
    "Play History": "تاریخچه بازی",
    "Started": "شروع",
    "Duration": "مدت",
    "Profile": "پروفایل",
    "Exit Code": "کد خروج",
    "Backups": "پشتیبان‌ها",
    "Default": "پیش‌فرض",
    "Default Profile": "پروفایل پیش‌فرض",
    "Launch Profiles": "پروفایل‌های اجرا",
    "New Profile": "پروفایل جدید",
    "Edit": "ویرایش",
    "Launch": "اجرا",
    "Cancel": "انصراف",
    "Save Profile": "ذخیره پروفایل",
    "Profile Name": "نام پروفایل",
    "Working Directory (Optional)": "پوشه کاری (اختیاری)",
    "Dismiss": "بستن",
    "Open Game Folder": "باز کردن پوشه بازی",
    "Open App Log": "باز کردن گزارش برنامه",
    "Report Issue": "گزارش مشکل",
    "Crash?": "کرش؟",
    "Switch to Detailed Mode": "تغییر به حالت پیشرفته",

    // ---- Achievements / Trophies ----
    "Sync from Steam": "همگام‌سازی از استیم",
    "Link File": "اتصال فایل",
    "Import JSON": "ورود JSON",
    "Earned": "کسب‌شده",
    "Unearned": "کسب‌نشده",
    "Manual": "دستی",
    "Gold": "طلایی",
    "Silver": "نقره‌ای",
    "Bronze": "برنزی",
    "Platinum": "پلاتینیوم",
    "Custom Trophies": "تروفی‌های سفارشی",
    "Add": "افزودن",
    "Sort: Default Order": "مرتب‌سازی: ترتیب پیش‌فرض",
    "Sort: Date Acquired (Newest)": "مرتب‌سازی: تاریخ دریافت (جدیدترین)",
    "Sort: Date Acquired (Oldest)": "مرتب‌سازی: تاریخ دریافت (قدیمی‌ترین)",
    "Sort: Rarity (Rarest First)": "مرتب‌سازی: کمیاب‌ترین",
    "Sort: Earned First": "مرتب‌سازی: کسب‌شده‌ها اول",
    "Sort: Name (A–Z)": "مرتب‌سازی: نام (الف تا ی)",

    // ---- Can I Run It? & Hardware ----
    "Can I Run It? — Specs, Rating & Estimator": "اجرا می‌شود؟ — مشخصات، امتیاز و تخمین عملکرد",
    "Refresh Rating (Online)": "بروزرسانی امتیاز (آنلاین)",
    "Re-detect Specs": "تشخیص مجدد سخت‌افزار",
    "Re-detect": "تشخیص مجدد",
    "Game Estimator": "تخمین عملکرد بازی",
    "Rate Hardware (Online)": "امتیازدهی سخت‌افزار (آنلاین)",
    "Your System Specs & Relative Capability": "مشخصات سیستم و توانایی نسبی",
    "Graphics Card (GPU)": "کارت گرافیک (GPU)",
    "Video Memory & Display": "حافظه گرافیکی و نمایشگر",
    "VRAM & Display": "حافظه گرافیکی و نمایشگر",
    "Processor (CPU)": "پردازنده (CPU)",
    "Memory (RAM)": "حافظه رم (RAM)",
    "Memory & OS": "رم و سیستم‌عامل",
    "Operating System": "سیستم‌عامل",
    "Storage & Ultra+ Tier": "فضای ذخیره‌سازی و سطح Ultra+",
    "Ray Tracing": "ری‌ترسینگ (RT)",
    "Path Tracing": "پث‌ترسینگ (PT)",
    "GPU (Raster)": "گرافیک (رستر)",
    "CPU": "پردازنده",
    "RAM": "رم",
    "Estimate How a Game Will Run": "تخمین تقریبی عملکرد بازی",
    "Installed Game": "بازی نصب‌شده",
    "— Select from library —": "— انتخاب از کتابخانه —",
    "Or Search Any Other Title (Steam)": "یا جستجوی هر بازی دیگر (استیم)",
    "Search": "جستجو",
    "Estimate Performance": "تخمین عملکرد",
    "Approximate Game Performance Estimator": "تخمین‌گر تقریبی عملکرد بازی",
    "1080p High": "1080p بالا",
    "1440p High": "1440p بالا",
    "1440p Upscaled": "1440p آپ‌اسکیل",
    "4K High": "4K بالا",
    "4K Upscaled": "4K آپ‌اسکیل",
    "Minimum (Steam)": "حداقل سیستم (استیم)",
    "Recommended (Steam)": "سیستم پیشنهادی (استیم)",
    "Online Lookup": "جستجوی آنلاین",
    "Below Minimum": "پایین‌تر از حداقل",
    "Playable (Low–Medium)": "قابل بازی (پایین تا متوسط)",
    "Good (Medium–High)": "خوب (متوسط تا بالا)",
    "Smooth (High)": "روان (بالا)",
    "Runs Great (High/Ultra)": "عالی (بالا/اولترا)",
    "Effortless (Ultra / High-Hz)": "فوق‌العاده (اولترا / نرخ بالا)",

    // ---- Settings ----
    "Settings & Personalization": "تنظیمات و شخصی‌سازی",
    "Setup Wizard": "راهنمای راه‌اندازی",
    "Language": "زبان برنامه",
    "Interface Mode": "حالت رابط کاربری",
    "Interface Mode & Language": "حالت رابط کاربری و زبان",
    "Appearance & Themes": "ظاهر و پوسته‌ها",
    "Dark Themes": "پوسته‌های تیره",
    "Light Themes": "پوسته‌های روشن",
    "UI Scale": "اندازه رابط کاربری",
    "Corner Roundness": "گردی گوشه‌ها",
    "Sharp": "تیز",
    "Balanced": "متوازن",
    "Rounded": "گرد",
    "Animations / Motion": "انیمیشن‌ها",
    "Full Smooth Animations": "انیمیشن‌های کامل و روان",
    "Reduced Motion": "حرکت محدود",
    "Instant (Zero Transition)": "فوری (بدون انیمیشن)",
    "Poster Card Size": "اندازه کارت‌ها",
    "Compact": "فشرده",
    "Medium": "متوسط",
    "Large": "بزرگ",
    "Startup View": "صفحه شروع",
    "Backups & Saves": "پشتیبان‌ها و سیوها",
    "Adaptive cover ambient glow": "نورپردازی هوشمند از رنگ کاور",
    "High-Hz smooth wheel scrolling": "اسکرول نرم با نرخ تازه‌سازی بالا",
    "Show featured hero banner": "نمایش بنر ویژه در بالای کتابخانه",
    "Show status badges on cards": "نمایش نشان‌های وضعیت روی کارت",
    "Show playtime on cards": "نمایش زمان بازی روی کارت",
    "Keep sidebar visible in game details": "نگه داشتن نوار کناری در جزئیات بازی",
    "PS5-style trophy unlock pop-ups": "نمایش اعلان تروفی به سبک PS5",
    "Trophy unlock chime sound": "پخش صدای دریافت تروفی",
    "Automatic Save Backups & Launch Behavior": "پشتیبان‌گیری خودکار و رفتار اجرا",
    "Auto-backup saves before launch": "پشتیبان‌گیری خودکار قبل از اجرا",
    "Auto-backup saves after exit": "پشتیبان‌گیری خودکار پس از خروج",
    "Minimize launcher while playing": "کوچک کردن لانچر هنگام بازی",
    "Restore launcher when game exits": "بازگرداندن لانچر پس از خروج بازی",
    "Keep Last N Unpinned Backups": "نگهداری N پشتیبان غیرپین‌شده آخر",
    "Break Reminder (minutes, 0 = off)": "یادآور استراحت (دقیقه، ۰ = خاموش)",
    "When Closing Window": "هنگام بستن پنجره",
    "Ask every time": "هر بار بپرس",
    "Minimize to hidden taskbar tray": "انتقال به سینی مخفی نوار وظیفه",
    "Exit completely": "خروج کامل",
    "OptiScaler & DLSS Settings": "تنظیمات OptiScaler و DLSS",
    "Cover Art, Genres & API Keys": "کاور، ژانرها و کلیدهای API",
    "Auto-Sort All Genres Now": "مرتب‌سازی خودکار همه ژانرها",
    "Auto-fetch covers when adding games": "دریافت خودکار کاور هنگام افزودن بازی",
    "Auto-fetch genres & sort into folders": "دریافت خودکار ژانرها و دسته‌بندی",
    "Custom Media Capture Folders": "پوشه‌های سفارشی تصاویر و ویدیوها",
    "Add Folder": "افزودن پوشه",
    "Detected System Hardware": "سخت‌افزار شناسایی‌شده سیستم",
    "Library Backup, Cloud Sync & Portability": "پشتیبان کتابخانه و همگام‌سازی ابری",
    "Open Cloud Sync": "باز کردن همگام‌سازی ابری",
    "Export Library & Rankings JSON": "خروجی گرفتن JSON از کتابخانه",
    "Import Backup JSON": "ورود فایل پشتیبان JSON",
    "Software Updates & Storage": "بروزرسانی نرم‌افزار و فضای ذخیره",
    "Update Channel": "کانال بروزرسانی",
    "Stable Releases": "نسخه‌های پایدار",
    "Beta / Pre-releases": "نسخه‌های آزمایشی (بتا)",
    "Auto-check for updates": "بررسی خودکار بروزرسانی",
    "Open Data Folder": "باز کردن پوشه داده‌ها",
    "Install Update File…": "نصب فایل بروزرسانی…",
    "Check for Updates": "بررسی بروزرسانی",
    "GitHub Page": "صفحه گیت‌هاب",
    "Releases": "نسخه‌ها",
    "Report a Bug": "گزارش خطا",
    "Send Feedback": "ارسال بازخورد",
    "Issues": "گزارش‌ها",
    "Run Setup Wizard Again": "اجرای مجدد راهنمای شروع",
    "Reset": "بازنشانی",
    "Apply": "اعمال",
    "Save": "ذخیره",
    "Delete": "حذف",
    "Close Kestrel Launcher?": "بستن لانچر کسترل؟",
    "Minimize to Tray": "انتقال به سینی سیستم",
    "Exit Completely": "خروج کامل",
    "Bug Report & Feedback": "گزارش خطا و بازخورد",
    "Type": "نوع",
    "Bug Report": "گزارش خطا",
    "Feedback / Feature Idea": "بازخورد / پیشنهاد ویژگی",
    "Short Title": "عنوان کوتاه",
    "Details": "توضیحات",
    "Include basic hardware specs": "پیوست کردن مشخصات پایه سخت‌افزار",
    "Include sanitized recent log (no username)": "پیوست کردن گزارش خطای اخیر (بدون نام کاربری)",
    "Copy Report": "کپی گزارش",
    "Open on GitHub": "باز کردن در گیت‌هاب",

    // ---- Controller / Big Picture Hint Bar ----
    "Navigate": "حرکت",
    "Select": "انتخاب",
    "Play / Stop": "اجرا / توقف",
    "Switch Tabs": "تغییر تب",
    "Exit Big Picture": "خروج از تصویر بزرگ",
    "D-Pad / Stick": "D-Pad / استیک",

    // ---- Misc Common UI ----
    "Fast local DRM-free game launcher, save backup vault & PC tuning suite.": "لانچر سریع بازی‌های محلی بدون قفل، پشتیبان‌گیری سیو و بهینه‌سازی سیستم.",
    "Choose whether to keep Kestrel tucked in the hidden taskbar tray or exit completely.": "انتخاب کنید کسترل در سینی مخفی نوار وظیفه باقی بماند یا کاملاً بسته شود.",
    "Remember my choice": "انتخاب من را به خاطر بسپار",
    "No custom profiles yet — click": "هنوز پروفایل سفارشی ندارید — روی",
    "Loading…": "در حال بارگذاری…",
    "Checking…": "در حال بررسی…",
    "Rating…": "در حال امتیازدهی…",
    "Syncing…": "در حال همگام‌سازی…",
    "Setting saved": "تنظیم ذخیره شد",
    "Super Res & FSR 4": "رزولوشن بالا و FSR 4",
    "DLSS Swapper": "DLSS Swapper",
    "Enable FSR 4": "فعال‌سازی FSR 4",
    "Tier List": "تایر لیست",
    "Top 10": "۱۰ برتر",
    "Cloud Sync": "همگام‌سازی ابری",
  };

  function getLang() {
    return document.documentElement.getAttribute("lang") === "fa" ? "fa" : "en";
  }

  function t(text, fallback) {
    if (getLang() !== "fa") return fallback !== undefined ? fallback : text;
    return FA_EXACT[text] !== undefined ? FA_EXACT[text] : (fallback !== undefined ? fallback : text);
  }

  function translateString(str) {
    if (getLang() !== "fa" || !str) return str;
    const raw = String(str);
    const trimmed = raw.trim();
    if (!trimmed) return raw;
    if (FA_EXACT[trimmed]) {
      const lead = raw.match(/^\s*/)[0];
      const trail = raw.match(/\s*$/)[0];
      return lead + FA_EXACT[trimmed] + trail;
    }
    // Handle dynamic Version / Launch Profiles / Custom Trophies / Trophies counters cleanly
    let m;
    if ((m = trimmed.match(/^Version\s+([\d.]+)$/))) return raw.replace(trimmed, `نسخه ${m[1]}`);
    if ((m = trimmed.match(/^Launch Profiles\s*\((\d+)\)$/))) return raw.replace(trimmed, `پروفایل‌های اجرا (${m[1]})`);
    if ((m = trimmed.match(/^Custom Trophies\s*\((\d+)\)$/))) return raw.replace(trimmed, `تروفی‌های سفارشی (${m[1]})`);
    if ((m = trimmed.match(/^Trophies\s*\(([^)]+)\)$/))) return raw.replace(trimmed, `تروفی‌ها (${m[1]})`);
    if ((m = trimmed.match(/^All\s*\((\d+)\)$/))) return raw.replace(trimmed, `همه (${m[1]})`);
    if ((m = trimmed.match(/^Gold\s*\((\d+)\)$/))) return raw.replace(trimmed, `طلایی (${m[1]})`);
    if ((m = trimmed.match(/^Silver\s*\((\d+)\)$/))) return raw.replace(trimmed, `نقره‌ای (${m[1]})`);
    if ((m = trimmed.match(/^Bronze\s*\((\d+)\)$/))) return raw.replace(trimmed, `برنزی (${m[1]})`);
    if ((m = trimmed.match(/^Earned\s*\((\d+)\)$/))) return raw.replace(trimmed, `کسب‌شده (${m[1]})`);
    if ((m = trimmed.match(/^Unearned\s*\((\d+)\)$/))) return raw.replace(trimmed, `کسب‌نشده (${m[1]})`);
    if ((m = trimmed.match(/^Manual\s*\((\d+)\)$/))) return raw.replace(trimmed, `دستی (${m[1]})`);
    if ((m = trimmed.match(/^([\d.]+)\s*GB Total$/))) return raw.replace(trimmed, `${m[1]} گیگابایت کل`);
    if ((m = trimmed.match(/^([\d.]+)\s*GB VRAM$/))) return raw.replace(trimmed, `${m[1]} گیگابایت VRAM`);
    if ((m = trimmed.match(/^([\d.]+)\s*GB RAM$/))) return raw.replace(trimmed, `${m[1]} گیگابایت رم`);
    if ((m = trimmed.match(/^(\d+)% of Rec\.$/))) return raw.replace(trimmed, `${m[1]}% از پیشنهادی`);
    if ((m = trimmed.match(/^(\d+)% of Min\.$/))) return raw.replace(trimmed, `${m[1]}% از حداقل`);
    return raw;
  }

  const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "CODE", "PRE", "KBD", "TEXTAREA"]);
  const SKIP_CLASSES = ["mono", "card-title", "detail-title", "hero-title", "rank-tile-cap", "ver-mini", "brand-text"];

  function shouldSkipEl(el) {
    if (!el || el.nodeType !== 1) return true;
    if (SKIP_TAGS.has(el.tagName)) return true;
    for (const c of SKIP_CLASSES) {
      if (el.classList && el.classList.contains(c)) return true;
    }
    if (el.dataset && el.dataset.noI18n !== undefined) return true;
    return false;
  }

  function applyDom(root) {
    if (getLang() !== "fa" || !root) return;
    // Translate placeholders & titles
    root.querySelectorAll("[placeholder]").forEach((el) => {
      if (shouldSkipEl(el) && el.tagName !== "INPUT" && el.tagName !== "TEXTAREA") return;
      const ph = el.getAttribute("placeholder");
      const tr = translateString(ph);
      if (tr !== ph) el.setAttribute("placeholder", tr);
    });
    root.querySelectorAll("[title]").forEach((el) => {
      const ti = el.getAttribute("title");
      const tr = translateString(ti);
      if (tr !== ti) el.setAttribute("title", tr);
    });
    // Walk text nodes safely
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        let p = node.parentElement;
        while (p && p !== root) {
          if (shouldSkipEl(p)) return NodeFilter.FILTER_REJECT;
          p = p.parentElement;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const n of nodes) {
      const tr = translateString(n.nodeValue);
      if (tr !== n.nodeValue) n.nodeValue = tr;
    }
  }

  let observer = null;
  let rafQueued = false;

  function applyAllNow() {
    if (getLang() === "fa") {
      applyDom(document.body);
    }
  }

  function startObserver() {
    if (observer || !document.body) return;
    observer = new MutationObserver(() => {
      if (getLang() !== "fa" || rafQueued) return;
      rafQueued = true;
      requestAnimationFrame(() => {
        rafQueued = false;
        applyDom(document.body);
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  function setLanguage(lang) {
    const isFa = lang === "fa";
    document.documentElement.setAttribute("lang", isFa ? "fa" : "en");
    document.documentElement.setAttribute("dir", isFa ? "rtl" : "ltr");
    if (isFa) {
      startObserver();
      applyAllNow();
    }
  }

  window.KESTREL_I18N = { t, getLang, setLanguage, applyDom, applyAllNow, startObserver, FA_EXACT };
})();
