/**
 * BETA TOOL — Lọc & Gom link video TikTok, Instagram, Facebook, YouTube.
 * Tích hợp tự động cuộn trang (Auto-scroll) thông minh.
 */
(function () {
  "use strict";

  var host = (location.hostname || "").replace(/^(www|m|web)\./i, "").toLowerCase();
  var isIg = host === "instagram.com" || host === "instagr.am";
  var isFb = host === "facebook.com" || host === "fb.com" || host === "fb.watch";
  var isTt = host === "tiktok.com" || host === "vt.tiktok.com" || host === "vm.tiktok.com";
  var isYt = host === "youtube.com" || host === "youtu.be";

  if (!isIg && !isFb && !isTt && !isYt) return;

  var STORAGE_KEY = "loc_link_bag";
  var MSG = "loc_links";
  var bag = Object.create(null);
  var saveTimer = null;
  var dirty = false;

  // Auto-scroll state
  var isAutoScrolling = false;
  var scrollIntervalTimer = null;
  var scrollSpeedMs = 2300;
  var overlayEl = null;

  function isIgShortcode(code) {
    if (!code || code.length < 8 || code.length > 15) return false;
    if (!/^[A-Za-z0-9_-]+$/.test(code)) return false;
    if (/^(en_us|en_gb|es_la|pt_br|zh_cn|zh_tw|zh_hk|fr_ca)$/i.test(code)) return false;
    return true;
  }

  function normalize(raw) {
    if (!raw || typeof raw !== "string") return "";
    raw = raw.trim().replace(/^[\d+.\-*•\s]+/, "").replace(/[.,;!?)\]>"'`]+$/, "");
    if (!raw) return "";

    if (!/^https?:\/\//i.test(raw)) {
      if (/^(?:www\.|m\.|web\.)?(?:instagram\.com|facebook\.com|fb\.com|fb\.watch|tiktok\.com|vt\.tiktok\.com|vm\.tiktok\.com|youtube\.com|youtu\.be)\//i.test(raw)) {
        raw = "https://" + raw;
      } else {
        try {
          raw = new URL(raw, location.href).href;
        } catch (e) {
          return "";
        }
      }
    }

    try {
      var u = new URL(raw);
      var h = u.hostname.replace(/^(www|m|web)\./i, "").toLowerCase();

      // YouTube
      if (h === "youtube.com" || h === "youtu.be") {
        if (h === "youtu.be") {
          var yid = u.pathname.replace(/^\//, "").split("/")[0];
          if (yid && yid.length >= 10 && yid.length <= 12) {
            return "https://www.youtube.com/watch?v=" + yid;
          }
        }
        if (u.pathname.indexOf("/shorts/") === 0) {
          var sid = u.pathname.split("/shorts/")[1].split("/")[0].split("?")[0];
          if (sid) return "https://www.youtube.com/shorts/" + sid;
        }
        var v = u.searchParams.get("v");
        if (v && v.length >= 10 && v.length <= 12) {
          return "https://www.youtube.com/watch?v=" + v;
        }
      }

      // TikTok
      if (h === "tiktok.com" || h === "vt.tiktok.com" || h === "vm.tiktok.com") {
        if (h === "vt.tiktok.com" || h === "vm.tiktok.com") {
          var tPath = u.pathname.replace(/\/+$/, "");
          return "https://" + h + tPath + "/";
        }
        var tVid = u.pathname.match(/\/(@[\w.-]+)\/video\/(\d+)/i);
        if (tVid) return "https://www.tiktok.com/" + tVid[1] + "/video/" + tVid[2];
        var tPhoto = u.pathname.match(/\/(@[\w.-]+)\/photo\/(\d+)/i);
        if (tPhoto) return "https://www.tiktok.com/" + tPhoto[1] + "/photo/" + tPhoto[2];
      }

      // Instagram
      if (h === "instagram.com" || h === "instagr.am") {
        var ig = u.pathname.match(/\/(reel|p|tv)\/([A-Za-z0-9_-]{8,15})/i);
        if (ig && isIgShortcode(ig[2])) {
          return "https://www.instagram.com/" + ig[1].toLowerCase() + "/" + ig[2] + "/";
        }
      }

      // Facebook
      if (h === "facebook.com" || h === "fb.com" || h === "fb.watch") {
        if (h === "fb.watch") {
          var fbWid = u.pathname.replace(/^\//, "").split("/")[0];
          if (fbWid) return "https://fb.watch/" + fbWid;
        }
        var fbReel = u.pathname.match(/\/(?:reel|reels)\/(\d+)/i);
        if (fbReel) return "https://www.facebook.com/reel/" + fbReel[1];
        var fbV = u.searchParams.get("v");
        if (fbV) return "https://www.facebook.com/watch/?v=" + fbV;
        var fbShare = u.pathname.match(/\/share\/(v|r)\/([A-Za-z0-9_-]+)/i);
        if (fbShare) return "https://www.facebook.com/share/" + fbShare[1] + "/" + fbShare[2];
        var fbVid = u.pathname.match(/\/videos\/(\d+)/i);
        if (fbVid) return "https://www.facebook.com/watch/?v=" + fbVid[1];
      }
    } catch (e) {}

    return "";
  }

  function add(raw) {
    var n = normalize(raw);
    if (!n || bag[n]) return false;
    bag[n] = 1;
    dirty = true;
    scheduleSave();
    updateFloatingOverlay();
    return true;
  }

  function harvestDom() {
    document.querySelectorAll("a[href]").forEach(function (a) {
      if (a.href) add(a.href);
    });
    document.querySelectorAll("[href]").forEach(function (el) {
      var h = el.getAttribute("href");
      if (h) add(h);
    });
    // Check current page URL itself (especially when navigating Reels)
    if (location.href) add(location.href);
  }

  function scheduleSave() {
    if (saveTimer) return;
    saveTimer = setTimeout(flushSave, 400);
  }

  function flushSave() {
    saveTimer = null;
    if (!dirty) return;
    dirty = false;
    var list = Object.keys(bag);
    if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) return;
    chrome.storage.local.get(STORAGE_KEY, function (data) {
      var all = (data && data[STORAGE_KEY]) || {};
      var entry = all[host] || { links: [] };
      var merged = Object.create(null);
      (entry.links || []).forEach(function (u) { merged[u] = 1; });
      list.forEach(function (u) { merged[u] = 1; });
      all[host] = { links: Object.keys(merged), ts: Date.now(), page: location.href };
      chrome.storage.local.set({ [STORAGE_KEY]: all });
    });
  }

  function loadBag() {
    if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) return;
    chrome.storage.local.get(STORAGE_KEY, function (data) {
      var all = (data && data[STORAGE_KEY]) || {};
      var entry = all[host];
      if (entry && entry.links) {
        entry.links.forEach(function (u) {
          var n = normalize(u);
          if (n) bag[n] = 1;
        });
      }
      harvestDom();
    });
  }

  // ── Auto-scroll Implementation ──
  function ensureOverlayStyles() {
    if (document.getElementById("c2v-overlay-style")) return;
    var style = document.createElement("style");
    style.id = "c2v-overlay-style";
    style.textContent = [
      "#c2v-scroll-overlay {",
      "  position: fixed !important;",
      "  bottom: 24px !important;",
      "  right: 24px !important;",
      "  z-index: 2147483647 !important;",
      "  display: flex !important;",
      "  align-items: center !important;",
      "  gap: 10px !important;",
      "  background: #ffffff !important;",
      "  border: 2px solid #2563eb !important;",
      "  border-radius: 999px !important;",
      "  padding: 8px 16px !important;",
      "  box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.25), 0 8px 10px -6px rgba(0, 0, 0, 0.2) !important;",
      "  font-family: 'Segoe UI', system-ui, -apple-system, sans-serif !important;",
      "  font-size: 13px !important;",
      "  font-weight: 700 !important;",
      "  color: #0f172a !important;",
      "  user-select: none !important;",
      "  transition: all 0.2s ease !important;",
      "}",
      "#c2v-scroll-overlay .c2v-dot {",
      "  width: 10px !important;",
      "  height: 10px !important;",
      "  border-radius: 50% !important;",
      "  background: #dc2626 !important;",
      "  box-shadow: 0 0 8px #dc2626 !important;",
      "  animation: c2v-pulse 1s infinite alternate !important;",
      "}",
      "@keyframes c2v-pulse {",
      "  0% { transform: scale(0.9); opacity: 0.6; }",
      "  100% { transform: scale(1.25); opacity: 1; }",
      "}",
      "#c2v-scroll-overlay .c2v-brand {",
      "  color: #2563eb !important;",
      "  font-weight: 900 !important;",
      "  letter-spacing: -0.2px !important;",
      "}",
      "#c2v-scroll-overlay .c2v-count {",
      "  background: #eff6ff !important;",
      "  color: #1d4ed8 !important;",
      "  border: 1px solid #bfdbfe !important;",
      "  padding: 2px 10px !important;",
      "  border-radius: 999px !important;",
      "  font-weight: 800 !important;",
      "}",
      "#c2v-scroll-overlay button.c2v-stop-btn {",
      "  background: #dc2626 !important;",
      "  color: #ffffff !important;",
      "  border: 1px solid #b91c1c !important;",
      "  border-radius: 999px !important;",
      "  padding: 4px 12px !important;",
      "  font-size: 12px !important;",
      "  font-weight: 800 !important;",
      "  cursor: pointer !important;",
      "  transition: background 0.15s ease !important;",
      "}",
      "#c2v-scroll-overlay button.c2v-stop-btn:hover {",
      "  background: #b91c1c !important;",
      "}"
    ].join("\n");
    (document.head || document.documentElement).appendChild(style);
  }

  function createFloatingOverlay() {
    ensureOverlayStyles();
    if (!overlayEl) {
      overlayEl = document.createElement("div");
      overlayEl.id = "c2v-scroll-overlay";
      overlayEl.innerHTML = [
        '<span class="c2v-dot"></span>',
        '<span class="c2v-brand">BETA TOOL</span>',
        '<span class="c2v-status">Đang tự cuộn:</span>',
        '<span class="c2v-count" id="c2v-overlay-count">' + Object.keys(bag).length + ' video</span>',
        '<button type="button" class="c2v-stop-btn" id="c2v-btn-stop-overlay">⏹ Dừng</button>'
      ].join("");
      document.body.appendChild(overlayEl);

      var btnStop = document.getElementById("c2v-btn-stop-overlay");
      if (btnStop) {
        btnStop.addEventListener("click", function (e) {
          e.stopPropagation();
          stopAutoScroll();
        });
      }
    } else {
      overlayEl.style.display = "flex";
      updateFloatingOverlay();
    }
  }

  function updateFloatingOverlay() {
    if (!overlayEl) return;
    var countEl = document.getElementById("c2v-overlay-count");
    if (countEl) {
      countEl.textContent = Object.keys(bag).length + " video";
    }
  }

  function removeFloatingOverlay() {
    if (overlayEl) {
      overlayEl.style.display = "none";
    }
  }

  function doScrollStep() {
    if (!isAutoScrolling) return;

    // 1. Dispatch ArrowDown key (crucial for TikTok, Instagram Reels, YouTube Shorts next-video snapping)
    try {
      var target = document.activeElement || document.body || window;
      var evOpts = {
        key: "ArrowDown",
        code: "ArrowDown",
        keyCode: 40,
        which: 40,
        bubbles: true,
        cancelable: true
      };
      target.dispatchEvent(new KeyboardEvent("keydown", evOpts));
      target.dispatchEvent(new KeyboardEvent("keyup", evOpts));
    } catch (e) {}

    // 2. Perform smooth scroll on window
    var stepSize = Math.min(window.innerHeight || 800, 750);
    window.scrollBy({ top: stepSize, behavior: "smooth" });

    // 3. Scroll common social feed containers
    try {
      var specialContainers = document.querySelectorAll(
        '#shorts-container, [role="feed"], main, .reels-video-container'
      );
      specialContainers.forEach(function (c) {
        if (c && typeof c.scrollBy === "function") {
          c.scrollBy({ top: stepSize, behavior: "smooth" });
        }
      });
    } catch (e) {}

    // 4. Harvest links after scrolling animation completes
    setTimeout(function () {
      harvestDom();
      updateFloatingOverlay();
    }, 500);
  }

  function startAutoScroll(speed) {
    if (isAutoScrolling) return;
    isAutoScrolling = true;
    scrollSpeedMs = (speed && Number(speed) >= 1000) ? Number(speed) : 2300;

    createFloatingOverlay();
    harvestDom();
    doScrollStep();

    scrollIntervalTimer = setInterval(doScrollStep, scrollSpeedMs);
  }

  function stopAutoScroll() {
    if (!isAutoScrolling && !scrollIntervalTimer) return;
    isAutoScrolling = false;
    if (scrollIntervalTimer) {
      clearInterval(scrollIntervalTimer);
      scrollIntervalTimer = null;
    }
    harvestDom();
    flushSave();

    if (overlayEl) {
      var countEl = document.getElementById("c2v-overlay-count");
      if (countEl) {
        countEl.textContent = Object.keys(bag).length + " video (Đã dừng)";
      }
      setTimeout(removeFloatingOverlay, 3000);
    }
  }

  // ── Extension Message Listener ──
  if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.onMessage) {
    chrome.runtime.onMessage.addListener(function (msg, _sender, sendResponse) {
      if (!msg || msg.a !== MSG) return;

      if (msg.op === "get") {
        harvestDom();
        flushSave();
        var platform = "other";
        if (isIg) platform = "instagram";
        else if (isFb) platform = "facebook";
        else if (isTt) platform = "tiktok";
        else if (isYt) platform = "youtube";

        sendResponse({
          links: Object.keys(bag).sort(),
          host: host,
          page: location.href,
          platform: platform,
          isScrolling: isAutoScrolling
        });
        return true;
      }

      if (msg.op === "start_scroll") {
        startAutoScroll(msg.speed);
        sendResponse({
          ok: true,
          isScrolling: true,
          count: Object.keys(bag).length
        });
        return true;
      }

      if (msg.op === "stop_scroll") {
        stopAutoScroll();
        sendResponse({
          ok: true,
          isScrolling: false,
          count: Object.keys(bag).length
        });
        return true;
      }

      if (msg.op === "get_scroll_state") {
        sendResponse({
          ok: true,
          isScrolling: isAutoScrolling,
          count: Object.keys(bag).length,
          host: host
        });
        return true;
      }

      if (msg.op === "clear") {
        bag = Object.create(null);
        dirty = false;
        if (chrome.storage && chrome.storage.local) {
          chrome.storage.local.get(STORAGE_KEY, function (data) {
            var all = (data && data[STORAGE_KEY]) || {};
            delete all[host];
            chrome.storage.local.set({ [STORAGE_KEY]: all }, function () {
              sendResponse({ ok: true });
            });
          });
        } else {
          sendResponse({ ok: true });
        }
        return true;
      }
    });
  }

  function start() {
    loadBag();
    try {
      var obs = new MutationObserver(function () { harvestDom(); });
      obs.observe(document.documentElement || document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["href"]
      });
    } catch (e) {}
    window.addEventListener("scroll", function () { harvestDom(); }, { passive: true, capture: true });
    setInterval(harvestDom, 1500);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
