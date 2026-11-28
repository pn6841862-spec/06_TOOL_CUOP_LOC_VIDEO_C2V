/**
 * C2V Lọc Link — Tiện ích lọc & làm sạch link video mạng xã hội
 */
(function () {
  "use strict";

  var STORAGE_KEY = "loc_link_bag";
  var MSG = "loc_links";

  // State
  var allLinks = []; // Array of { url: string, platform: string, type: string }
  var duplicatesCount = 0;
  var mode = "all";

  // Elements
  var out = document.getElementById("out");
  var statusEl = document.getElementById("status");
  var siteBadge = document.getElementById("siteBadge");
  var countShow = document.getElementById("countShow");
  var countTotal = document.getElementById("countTotal");
  var countDuplicates = document.getElementById("countDuplicates");

  var chipAll = document.getElementById("chipAll");
  var chipTikTok = document.getElementById("chipTikTok");
  var chipIg = document.getElementById("chipIg");
  var chipFb = document.getElementById("chipFb");
  var chipYt = document.getElementById("chipYt");

  var btnFilter = document.getElementById("btnFilter");
  var btnCopy = document.getElementById("btnCopy");
  var btnPaste = document.getElementById("btnPaste");
  var btnScanTab = document.getElementById("btnScanTab");
  var btnClear = document.getElementById("btnClear");
  var filtersContainer = document.getElementById("filters");

  var btnAutoScroll = document.getElementById("btnAutoScroll");
  var iconAutoScroll = document.getElementById("iconAutoScroll");
  var lblAutoScroll = document.getElementById("lblAutoScroll");
  var selScrollSpeed = document.getElementById("selScrollSpeed");
  var isAutoScrollingActive = false;

  function setStatus(msg, kind) {
    statusEl.textContent = msg || "";
    statusEl.className = "status" + (kind ? " " + kind : "");
  }

  function isIgShortcode(code) {
    if (!code || code.length < 8 || code.length > 15) return false;
    if (!/^[A-Za-z0-9_-]+$/.test(code)) return false;
    if (/^(en_us|en_gb|es_la|pt_br|zh_cn|zh_tw|zh_hk|fr_ca)$/i.test(code)) return false;
    return true;
  }

  function cleanLink(raw) {
    if (!raw || typeof raw !== "string") return null;
    raw = raw.trim();
    // Strip common numbering / bullet points
    raw = raw.replace(/^[\d+.\-*•\s]+/, "");
    // Strip trailing punctuation
    raw = raw.replace(/[.,;!?)\]>"'`]+$/, "");
    if (!raw) return null;

    if (!/^https?:\/\//i.test(raw)) {
      if (/^(?:www\.|m\.|web\.)?(?:instagram\.com|facebook\.com|fb\.com|fb\.watch|tiktok\.com|vt\.tiktok\.com|vm\.tiktok\.com|youtube\.com|youtu\.be)\//i.test(raw)) {
        raw = "https://" + raw;
      } else {
        return null;
      }
    }

    try {
      var u = new URL(raw);
      var host = u.hostname.replace(/^(www|m|web)\./i, "").toLowerCase();

      // YouTube
      if (host === "youtube.com" || host === "youtu.be") {
        if (host === "youtu.be") {
          var yid = u.pathname.replace(/^\//, "").split("/")[0];
          if (yid && yid.length >= 10 && yid.length <= 12) {
            return { platform: "youtube", type: "video", url: "https://www.youtube.com/watch?v=" + yid };
          }
        }
        if (u.pathname.indexOf("/shorts/") === 0) {
          var sid = u.pathname.split("/shorts/")[1].split("/")[0].split("?")[0];
          if (sid) return { platform: "youtube", type: "shorts", url: "https://www.youtube.com/shorts/" + sid };
        }
        var v = u.searchParams.get("v");
        if (v && v.length >= 10 && v.length <= 12) {
          return { platform: "youtube", type: "video", url: "https://www.youtube.com/watch?v=" + v };
        }
      }

      // TikTok
      if (host === "tiktok.com" || host === "vt.tiktok.com" || host === "vm.tiktok.com") {
        if (host === "vt.tiktok.com" || host === "vm.tiktok.com") {
          var tPath = u.pathname.replace(/\/+$/, "");
          return { platform: "tiktok", type: "short", url: "https://" + host + tPath + "/" };
        }
        var tVid = u.pathname.match(/\/(@[\w.-]+)\/video\/(\d+)/i);
        if (tVid) return { platform: "tiktok", type: "video", url: "https://www.tiktok.com/" + tVid[1] + "/video/" + tVid[2] };
        var tPhoto = u.pathname.match(/\/(@[\w.-]+)\/photo\/(\d+)/i);
        if (tPhoto) return { platform: "tiktok", type: "photo", url: "https://www.tiktok.com/" + tPhoto[1] + "/photo/" + tPhoto[2] };
      }

      // Instagram
      if (host === "instagram.com" || host === "instagr.am") {
        var ig = u.pathname.match(/\/(reel|p|tv)\/([A-Za-z0-9_-]{8,15})/i);
        if (ig && isIgShortcode(ig[2])) {
          var kind = ig[1].toLowerCase() === "reel" ? "reel" : "post";
          return { platform: "instagram", type: kind, url: "https://www.instagram.com/" + ig[1].toLowerCase() + "/" + ig[2] + "/" };
        }
      }

      // Facebook
      if (host === "facebook.com" || host === "fb.com" || host === "fb.watch") {
        if (host === "fb.watch") {
          var fbWid = u.pathname.replace(/^\//, "").split("/")[0];
          if (fbWid) return { platform: "facebook", type: "watch", url: "https://fb.watch/" + fbWid };
        }
        var fbReel = u.pathname.match(/\/(?:reel|reels)\/(\d+)/i);
        if (fbReel) return { platform: "facebook", type: "reel", url: "https://www.facebook.com/reel/" + fbReel[1] };
        var fbV = u.searchParams.get("v");
        if (fbV) return { platform: "facebook", type: "watch", url: "https://www.facebook.com/watch/?v=" + fbV };
        var fbShare = u.pathname.match(/\/share\/(v|r)\/([A-Za-z0-9_-]+)/i);
        if (fbShare) return { platform: "facebook", type: fbShare[1] === "r" ? "reel" : "video", url: "https://www.facebook.com/share/" + fbShare[1] + "/" + fbShare[2] };
        var fbVid = u.pathname.match(/\/videos\/(\d+)/i);
        if (fbVid) return { platform: "facebook", type: "video", url: "https://www.facebook.com/watch/?v=" + fbVid[1] };
      }
    } catch (e) {}

    return null;
  }

  function extractLinksFromText(text) {
    if (!text || typeof text !== "string") return { list: [], duplicates: 0 };
    var regex = /(?:https?:\/\/|(?:www\.|m\.|web\.)?(?:instagram\.com|facebook\.com|fb\.com|fb\.watch|tiktok\.com|vt\.tiktok\.com|vm\.tiktok\.com|youtube\.com|youtu\.be)\/)[^\s<>'"`]+/gi;
    var matches = text.match(regex) || [];
    var found = [];
    var seen = Object.create(null);
    var dupes = 0;

    matches.forEach(function (raw) {
      var parsed = cleanLink(raw);
      if (parsed) {
        if (!seen[parsed.url]) {
          seen[parsed.url] = true;
          found.push(parsed);
        } else {
          dupes++;
        }
      }
    });

    return { list: found, duplicates: dupes };
  }

  function filterLinks() {
    return allLinks.filter(function (item) {
      if (mode === "tiktok") return item.platform === "tiktok";
      if (mode === "instagram") return item.platform === "instagram";
      if (mode === "facebook") return item.platform === "facebook";
      if (mode === "youtube") return item.platform === "youtube";
      return true;
    });
  }

  function updateCounters() {
    var counts = { all: allLinks.length, tiktok: 0, instagram: 0, facebook: 0, youtube: 0 };
    allLinks.forEach(function (item) {
      if (counts[item.platform] !== undefined) {
        counts[item.platform]++;
      }
    });

    chipAll.textContent = String(counts.all);
    chipTikTok.textContent = String(counts.tiktok);
    chipIg.textContent = String(counts.instagram);
    chipFb.textContent = String(counts.facebook);
    chipYt.textContent = String(counts.youtube);

    countTotal.textContent = String(allLinks.length);
    countDuplicates.textContent = String(duplicatesCount);
  }

  function render(skipTextUpdate) {
    var shown = filterLinks();
    updateCounters();
    countShow.textContent = String(shown.length);

    if (!skipTextUpdate) {
      out.value = shown.map(function (item) { return item.url; }).join("\n");
    }

    btnCopy.disabled = shown.length === 0;
    btnClear.disabled = allLinks.length === 0 && !out.value.trim();
    return shown;
  }

  function performFilter(showStatusNotice) {
    var rawText = out.value || "";
    if (!rawText.trim()) {
      allLinks = [];
      duplicatesCount = 0;
      render();
      if (showStatusNotice) {
        setStatus("Hãy dán link hoặc đoạn văn bản vào ô trước khi bấm Lọc.", "warn");
      }
      return;
    }

    var result = extractLinksFromText(rawText);
    allLinks = result.list;
    duplicatesCount = result.duplicates;
    var shown = render(false);

    if (showStatusNotice) {
      if (allLinks.length === 0) {
        setStatus("Không tìm thấy link video hợp lệ nào (TikTok, IG, FB, YouTube).", "warn");
      } else {
        var msg = "✓ Đã lọc được " + allLinks.length + " link sạch";
        if (duplicatesCount > 0) {
          msg += " (đã loại " + duplicatesCount + " link trùng & rác)";
        }
        msg += ". Sẵn sàng copy dán vào BETA TOOL!";
        setStatus(msg, "ok");
      }
    }
  }

  // Event Listeners
  btnFilter.addEventListener("click", function () {
    performFilter(true);
  });

  btnCopy.addEventListener("click", function () {
    var shown = filterLinks();
    if (!shown.length) {
      setStatus("Không có link nào để copy.", "warn");
      return;
    }
    var text = shown.map(function (item) { return item.url; }).join("\n");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        setStatus("✓ Đã copy " + shown.length + " link sạch vào clipboard!", "ok");
      }).catch(function () {
        fallbackCopy(text, shown.length);
      });
    } else {
      fallbackCopy(text, shown.length);
    }
  });

  function fallbackCopy(text, count) {
    out.focus();
    out.select();
    try {
      document.execCommand("copy");
      setStatus("✓ Đã copy " + count + " link sạch vào clipboard!", "ok");
    } catch (e) {
      setStatus("Copy thất bại — hãy bôi đen ô rồi ấn Ctrl+C.", "err");
    }
  }

  btnPaste.addEventListener("click", function () {
    if (navigator.clipboard && navigator.clipboard.readText) {
      navigator.clipboard.readText().then(function (text) {
        if (!text) {
          setStatus("Clipboard trống.", "warn");
          return;
        }
        out.value = text;
        performFilter(true);
      }).catch(function () {
        setStatus("Vui lòng ấn Ctrl+V trực tiếp vào ô để dán.", "warn");
        out.focus();
      });
    } else {
      setStatus("Vui lòng ấn Ctrl+V trực tiếp vào ô để dán.", "warn");
      out.focus();
    }
  });

  btnClear.addEventListener("click", function () {
    out.value = "";
    allLinks = [];
    duplicatesCount = 0;
    render();
    clearStorageForCurrentTab();
    setStatus("Đã xóa sạch ô nhập và bộ nhớ link.", "ok");
  });

  filtersContainer.addEventListener("click", function (ev) {
    var btn = ev.target.closest(".chip");
    if (!btn) return;
    mode = btn.getAttribute("data-mode") || "all";
    document.querySelectorAll(".chip").forEach(function (c) {
      c.classList.toggle("active", c === btn);
    });
    render(false);
  });

  out.addEventListener("input", function () {
    btnClear.disabled = !out.value.trim() && allLinks.length === 0;
    btnCopy.disabled = !out.value.trim() && allLinks.length === 0;
  });

  // ── Auto-scroll Controller ──
  function updateAutoScrollButton(isScrolling) {
    isAutoScrollingActive = !!isScrolling;
    if (!btnAutoScroll || !lblAutoScroll || !iconAutoScroll) return;
    if (isAutoScrollingActive) {
      btnAutoScroll.classList.add("active");
      iconAutoScroll.textContent = "⏹";
      lblAutoScroll.textContent = "Dừng tự động cuộn (Đang gom...)";
    } else {
      btnAutoScroll.classList.remove("active");
      iconAutoScroll.textContent = "▶";
      lblAutoScroll.textContent = "Tự động cuộn trang & gom link";
    }
  }

  if (btnAutoScroll) {
    btnAutoScroll.addEventListener("click", function () {
      if (!hasChromeTabs) {
        setStatus("Tự động cuộn chỉ hoạt động khi mở tiện ích trên tab mạng xã hội.", "warn");
        return;
      }

      chrome.tabs.query({ active: true, currentWindow: true }, function (tabs) {
        var tab = tabs && tabs[0];
        if (!tab || !tab.id) {
          setStatus("Không tìm thấy tab hiện tại.", "err");
          return;
        }

        var isSupported = /tiktok|instagram|facebook|fb\.com|fb\.watch|youtube|youtu\.be/i.test(tab.url || "");
        if (!isSupported) {
          setStatus("Vui lòng mở tab TikTok, Instagram Reels, Facebook Watch hoặc YouTube Shorts rồi bấm Tự cuộn!", "warn");
          return;
        }

        if (isAutoScrollingActive) {
          chrome.tabs.sendMessage(tab.id, { a: MSG, op: "stop_scroll" }, function (res) {
            void chrome.runtime.lastError;
            updateAutoScrollButton(false);
            scanCurrentTab(false);
            setStatus("✓ Đã dừng tự động cuộn. Toàn bộ link đã được gom vào ô!", "ok");
          });
        } else {
          var speed = parseInt((selScrollSpeed && selScrollSpeed.value) || "2300", 10);
          chrome.tabs.sendMessage(tab.id, { a: MSG, op: "start_scroll", speed: speed }, function (res) {
            if (chrome.runtime.lastError) {
              setStatus("Không thể kết nối với tab này (hãy bấm F5 tải lại trang mạng xã hội rồi thử lại).", "err");
              return;
            }
            updateAutoScrollButton(true);
            setStatus("▶ Đang tự cuộn & gom video... Bạn có thể đóng popup để xem web tự cuộn!", "ok");
          });
        }
      });
    });
  }

  // Browser extension integration
  var hasChromeTabs = typeof chrome !== "undefined" && chrome.tabs && typeof chrome.tabs.query === "function";
  var hasChromeStorage = typeof chrome !== "undefined" && chrome.storage && chrome.storage.local;

  function clearStorageForCurrentTab() {
    if (!hasChromeTabs || !hasChromeStorage) return;
    chrome.tabs.query({ active: true, currentWindow: true }, function (tabs) {
      var tab = tabs && tabs[0];
      if (tab && tab.id) {
        chrome.tabs.sendMessage(tab.id, { a: MSG, op: "clear" }, function () {
          void chrome.runtime.lastError;
        });
      }
      var host = getHostname(tab && tab.url);
      if (host) {
        chrome.storage.local.get(STORAGE_KEY, function (data) {
          var bag = (data && data[STORAGE_KEY]) || {};
          delete bag[host];
          chrome.storage.local.set({ [STORAGE_KEY]: bag });
        });
      }
    });
  }

  function getHostname(url) {
    try {
      return new URL(url).hostname.replace(/^(www|m|web)\./i, "").toLowerCase();
    } catch (e) {
      return "";
    }
  }

  function setBadge(tabUrl) {
    siteBadge.className = "site";
    if (!tabUrl || /^(chrome|edge|about|chrome-extension|file):/i.test(tabUrl)) {
      siteBadge.textContent = "Chế độ: Dán & Lọc thủ công";
      siteBadge.classList.add("ready");
      return;
    }
    if (/tiktok\.com/i.test(tabUrl)) {
      siteBadge.textContent = "Tab: TikTok (Sẵn sàng quét)";
      siteBadge.classList.add("tt");
      return;
    }
    if (/instagram\.com|instagr\.am/i.test(tabUrl)) {
      siteBadge.textContent = "Tab: Instagram (Sẵn sàng quét)";
      siteBadge.classList.add("ig");
      return;
    }
    if (/facebook\.com|fb\.com|fb\.watch/i.test(tabUrl)) {
      siteBadge.textContent = "Tab: Facebook (Sẵn sàng quét)";
      siteBadge.classList.add("fb");
      return;
    }
    if (/youtube\.com|youtu\.be/i.test(tabUrl)) {
      siteBadge.textContent = "Tab: YouTube (Sẵn sàng quét)";
      siteBadge.classList.add("yt");
      return;
    }
    siteBadge.textContent = "Chế độ: Dán & Lọc link";
    siteBadge.classList.add("ready");
  }

  function scanCurrentTab(explicitUserClick) {
    if (!hasChromeTabs) {
      if (explicitUserClick) {
        setStatus("Đang mở độc lập không qua extension — hãy dùng chức năng Dán & Lọc.", "warn");
      }
      return;
    }

    setStatus("Đang quét tab…");
    chrome.tabs.query({ active: true, currentWindow: true }, function (tabs) {
      var tab = tabs && tabs[0];
      if (!tab || !tab.id) {
        setBadge(null);
        if (explicitUserClick) setStatus("Không đọc được tab hiện tại.", "err");
        return;
      }

      setBadge(tab.url);
      var isSupported = /tiktok|instagram|facebook|fb\.com|fb\.watch|youtube|youtu\.be/i.test(tab.url || "");

      var fromMsg = null;
      var fromStore = null;
      var pending = 2;

      function onBothDone() {
        pending--;
        if (pending > 0) return;

        var mergedRaw = [].concat(fromMsg || [], fromStore || []);
        if (mergedRaw.length > 0) {
          var textToParse = mergedRaw.join("\n") + "\n" + (out.value || "");
          var result = extractLinksFromText(textToParse);
          allLinks = result.list;
          duplicatesCount = result.duplicates;
          render(false);
          setStatus("✓ Đã gom & lọc được " + allLinks.length + " link sạch từ trang web!", "ok");
        } else {
          if (explicitUserClick) {
            if (!isSupported) {
              setStatus("Tab này không phải TikTok/IG/FB/YouTube. Hãy mở trang video rồi quét lại!", "warn");
            } else {
              setStatus("Chưa thấy link video trên tab — hãy cuộn trang xuống một đoạn rồi bấm Quét lại.", "warn");
            }
          }
        }
      }

      chrome.tabs.sendMessage(tab.id, { a: MSG, op: "get" }, function (res) {
        if (chrome.runtime.lastError) {
          fromMsg = [];
        } else {
          fromMsg = (res && res.links) || [];
          if (res && res.isScrolling !== undefined) {
            updateAutoScrollButton(res.isScrolling);
          }
        }
        onBothDone();
      });

      if (hasChromeStorage) {
        var host = getHostname(tab.url || "");
        chrome.storage.local.get(STORAGE_KEY, function (data) {
          var bag = (data && data[STORAGE_KEY]) || {};
          var links = [];
          if (host && bag[host] && bag[host].links) {
            links = links.concat(bag[host].links);
          }
          fromStore = links;
          onBothDone();
        });
      } else {
        fromStore = [];
        onBothDone();
      }
    });
  }

  btnScanTab.addEventListener("click", function () {
    scanCurrentTab(true);
  });

  // Init
  render();
  if (out.value && out.value.trim()) {
    performFilter(false);
  }
  if (hasChromeTabs) {
    scanCurrentTab(false);
  } else {
    setBadge(null);
    setStatus("Sẵn sàng! Dán link vào ô bên trên rồi bấm '⚡ Lọc & Làm sạch'.", "ok");
  }
})();
