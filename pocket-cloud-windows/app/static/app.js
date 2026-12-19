"use strict";

(function () {
  const CHUNK_THRESHOLD_BYTES = 50 * 1024 * 1024;

  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") || "" : "";
  const maxUploadBytes = Number(document.body.dataset.maxUploadBytes || String(2048 * 1024 * 1024));

  const state = {
    currentPath: "",
    entries: [],
    searchEntries: null,
    breadcrumbs: [{ name: "Home", path: "" }],
    search: "",
    deepSearch: false,
    filterType: "all",
    sort: "name-asc",
    viewMode: (function () {
      try {
        return window.localStorage.getItem("pv_view_mode") === "list" ? "list" : "grid";
      } catch (_err) {
        return "grid";
      }
    })(),
    moveSource: null,
    moveBrowsePath: "",
    previewEntry: null,
  };

  const els = {
    sidebar: document.getElementById("sidebar"),
    sidebarToggle: document.getElementById("btn-sidebar-toggle"),
    sidebarBackdrop: document.getElementById("sidebar-backdrop"),
    sidebarNewFolder: document.getElementById("sidebar-new-folder"),
    sideAll: document.getElementById("side-filter-all"),
    sideVideos: document.getElementById("side-filter-videos"),
    sidePhotos: document.getElementById("side-filter-photos"),
    sideAudio: document.getElementById("side-filter-audio"),
    sideFiles: document.getElementById("side-filter-files"),
    countAll: document.getElementById("count-all"),
    countVideos: document.getElementById("count-videos"),
    countPhotos: document.getElementById("count-photos"),
    countAudio: document.getElementById("count-audio"),
    countFiles: document.getElementById("count-files"),

    diskStatus: document.getElementById("disk-status"),
    storageBarFill: document.getElementById("storage-bar-fill"),
    btnAdminSessions: document.getElementById("btn-admin-sessions"),
    btnRefresh: document.getElementById("btn-refresh"),
    btnLogout: document.getElementById("btn-logout"),
    fileInput: document.getElementById("file-input"),
    audioInput: document.getElementById("audio-input"),
    btnNewFolder: document.getElementById("btn-new-folder"),
    btnDownloadZip: document.getElementById("btn-download-zip"),
    searchInput: document.getElementById("search-input"),
    searchDeepToggle: document.getElementById("search-deep-toggle"),
    btnClearSearch: document.getElementById("btn-clear-search"),
    btnFilterAll: document.getElementById("btn-filter-all"),
    btnVideosOnly: document.getElementById("btn-videos-only"),
    btnPhotosOnly: document.getElementById("btn-photos-only"),
    btnAudioOnly: document.getElementById("btn-audio-only"),
    btnFilesOnly: document.getElementById("btn-files-only"),
    btnViewToggle: document.getElementById("btn-view-toggle"),
    sortSelect: document.getElementById("sort-select"),
    btnNavUp: document.getElementById("btn-nav-up"),
    breadcrumbs: document.getElementById("breadcrumbs"),
    folderStats: document.getElementById("folder-stats"),
    continueSection: document.getElementById("continue-section"),
    continueRail: document.getElementById("continue-rail"),
    dropzone: document.getElementById("dropzone"),
    dockNewFolder: document.getElementById("dock-new-folder"),
    dockVideosOnly: document.getElementById("dock-videos-only"),
    dockUpBtn: document.getElementById("dock-up-btn"),
    uploadQueue: document.getElementById("upload-queue"),
    uploadList: document.getElementById("upload-list"),
    btnClearUploads: document.getElementById("btn-clear-uploads"),
    emptyState: document.getElementById("empty-state"),
    fileList: document.getElementById("file-list"),
    toastContainer: document.getElementById("toast-container"),

    inputModal: document.getElementById("input-modal"),
    inputModalTitle: document.getElementById("input-modal-title"),
    inputModalLabel: document.getElementById("input-modal-label"),
    inputModalField: document.getElementById("input-modal-field"),
    inputModalForm: document.getElementById("input-modal-form"),
    inputModalCancel: document.getElementById("input-modal-cancel"),
    inputModalSubmit: document.getElementById("input-modal-submit"),

    moveModal: document.getElementById("move-modal"),
    moveItemName: document.getElementById("move-item-name"),
    moveCurrentPath: document.getElementById("move-current-path"),
    moveUpBtn: document.getElementById("move-up-btn"),
    moveFolderList: document.getElementById("move-folder-list"),
    moveCancel: document.getElementById("move-modal-cancel"),
    moveConfirm: document.getElementById("move-modal-confirm"),

    previewModal: document.getElementById("preview-modal"),
    previewTitle: document.getElementById("preview-modal-title"),
    previewBody: document.getElementById("preview-body"),
    previewPrevBtn: document.getElementById("preview-prev-btn"),
    previewNextBtn: document.getElementById("preview-next-btn"),
    previewDownload: document.getElementById("preview-download-link"),
    previewClose: document.getElementById("preview-close-btn"),

    streamModal: document.getElementById("stream-modal"),
    streamTitle: document.getElementById("stream-modal-title"),
    streamMeta: document.getElementById("stream-meta"),
    streamPrevBtn: document.getElementById("stream-prev-btn"),
    streamNextBtn: document.getElementById("stream-next-btn"),
    streamDownload: document.getElementById("stream-download-link"),
    streamClose: document.getElementById("stream-close-btn"),
    streamVideo: document.getElementById("stream-video"),
    streamSeekRow: document.getElementById("stream-seek-row"),
    streamTimeCurrent: document.getElementById("stream-time-current"),
    streamSeekSlider: document.getElementById("stream-seek-slider"),
    streamTimeTotal: document.getElementById("stream-time-total"),
    streamBackBtn: document.getElementById("stream-back-btn"),
    streamFwdBtn: document.getElementById("stream-fwd-btn"),
    streamAutoNextToggle: document.getElementById("stream-autonext-toggle"),
    streamQualitySelect: document.getElementById("stream-quality-select"),
    streamSpeedSelect: document.getElementById("stream-speed-select"),
    streamCommentsCount: document.getElementById("stream-comments-count"),
    streamCommentForm: document.getElementById("stream-comment-form"),
    streamCommentInput: document.getElementById("stream-comment-input"),
    streamCommentSubmit: document.getElementById("stream-comment-submit"),
    streamCommentsList: document.getElementById("stream-comments-list"),

    sessionsModal: document.getElementById("sessions-modal"),
    sessionsSummary: document.getElementById("sessions-summary"),
    sessionsList: document.getElementById("sessions-list"),
    sessionsRefreshBtn: document.getElementById("sessions-refresh-btn"),
    sessionsCloseBtn: document.getElementById("sessions-close-btn"),
  };

  function closeMobileSidebar() {
    if (els.sidebar) els.sidebar.classList.remove("open");
    if (els.sidebarBackdrop) els.sidebarBackdrop.classList.add("hidden");
  }

  if (els.sidebarToggle) {
    els.sidebarToggle.addEventListener("click", function () {
      const opening = !els.sidebar.classList.contains("open");
      els.sidebar.classList.toggle("open", opening);
      if (els.sidebarBackdrop) els.sidebarBackdrop.classList.toggle("hidden", !opening);
    });
  }
  if (els.sidebarBackdrop) {
    els.sidebarBackdrop.addEventListener("click", closeMobileSidebar);
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let val = bytes;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return (idx === 0 ? String(val) : val.toFixed(1)) + " " + units[idx];
  }

  function formatDate(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleString([], {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function showToast(message, type) {
    const toast = document.createElement("div");
    toast.className = "toast " + (type === "error" ? "toast-error" : "toast-ok");
    toast.textContent = message;
    els.toastContainer.appendChild(toast);
    window.setTimeout(function () {
      toast.remove();
    }, 3800);
  }

  async function apiJson(url, options) {
    const opts = Object.assign({ credentials: "same-origin" }, options || {});
    const headers = Object.assign({}, opts.headers || {});
    if (opts.method && opts.method !== "GET" && opts.method !== "HEAD") {
      headers["X-CSRF-Token"] = csrfToken;
    }
    opts.headers = headers;

    const resp = await fetch(url, opts);
    if (resp.status === 401) {
      window.location.assign("/login");
      throw new Error("Session expired");
    }

    let data = null;
    try {
      data = await resp.json();
    } catch (_err) {}

    if (!resp.ok) {
      const msg = data && typeof data.detail === "string" ? data.detail : "Request failed (" + resp.status + ")";
      throw new Error(msg);
    }
    return data;
  }

  function iconLabel(entry) {
    if (entry.is_dir) return "DIR";
    if (entry.is_video || entry.streamable) return "VID";
    const mime = entry.mime_type || "";
    if (mime.startsWith("image/")) return "IMG";
    if (mime.startsWith("video/")) return "VID";
    if (mime.startsWith("audio/")) return "AUD";
    if (mime === "application/pdf") return "PDF";
    if (mime.startsWith("text/")) return "TXT";
    return "FILE";
  }

  function iconClass(entry) {
    if (entry.is_dir) return "file-icon dir";
    if (entry.is_video || entry.streamable) return "file-icon vid";
    const mime = entry.mime_type || "";
    if (mime.startsWith("image/")) return "file-icon img";
    if (mime.startsWith("video/")) return "file-icon vid";
    if (mime.startsWith("audio/")) return "file-icon aud";
    if (mime === "application/pdf") return "file-icon pdf";
    if (mime.startsWith("text/")) return "file-icon txt";
    return "file-icon";
  }

  function parentRelPath(relPath) {
    const parts = (relPath || "").split("/").filter(Boolean);
    parts.pop();
    return parts.join("/");
  }

  function updateNavControls() {
    const hasParent = Boolean(state.currentPath);
    if (els.btnNavUp) els.btnNavUp.classList.toggle("hidden", !hasParent);
    if (els.dockUpBtn) els.dockUpBtn.disabled = !hasParent;
  }

  function applyViewMode() {
    const isGrid = state.viewMode === "grid";
    els.fileList.classList.toggle("media-grid", isGrid);
    if (els.btnViewToggle) {
      els.btnViewToggle.textContent = isGrid ? "List" : "Cards";
      els.btnViewToggle.setAttribute("aria-pressed", isGrid ? "true" : "false");
    }
  }

  function syncFilterUi() {
    const f = state.filterType;
    const pills = [
      { el: els.btnFilterAll, key: "all" },
      { el: els.btnVideosOnly, key: "videos" },
      { el: els.btnPhotosOnly, key: "photos" },
      { el: els.btnAudioOnly, key: "audio" },
      { el: els.btnFilesOnly, key: "files" },
    ];
    pills.forEach(function (item) {
      if (!item.el) return;
      const active = f === item.key;
      item.el.classList.toggle("pill-active", active);
      item.el.setAttribute("aria-pressed", active ? "true" : "false");
    });

    const sideLinks = [
      { el: els.sideAll, key: "all" },
      { el: els.sideVideos, key: "videos" },
      { el: els.sidePhotos, key: "photos" },
      { el: els.sideAudio, key: "audio" },
      { el: els.sideFiles, key: "files" },
    ];
    sideLinks.forEach(function (item) {
      if (!item.el) return;
      item.el.classList.toggle("is-active", f === item.key);
    });

    if (els.dockVideosOnly) {
      const vidActive = f === "videos";
      els.dockVideosOnly.classList.toggle("dock-btn-active", vidActive);
      els.dockVideosOnly.setAttribute("aria-pressed", vidActive ? "true" : "false");
    }
  }

  const AUDIO_EXT_RE = /\.(mp3|mp2|wav|ogg|oga|opus|m4a|m4b|m4p|aac|flac|weba|amr|wma|aiff|aif|caf|3ga|mid|midi)$/i;

  function isImageEntry(entry) {
    return !entry.is_dir && ((entry.mime_type || "").startsWith("image/"));
  }

  function isVideoEntry(entry) {
    return !entry.is_dir && Boolean(entry.is_video || entry.streamable);
  }

  function isAudioEntry(entry) {
    if (entry.is_dir) return false;
    return (entry.mime_type || "").startsWith("audio/") || AUDIO_EXT_RE.test(entry.name || "");
  }

  function getSavedProgressInfo(relPath) {
    try {
      const raw = window.localStorage.getItem("pv_video_pos:" + relPath);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      const pos = Number(parsed && parsed.pos ? parsed.pos : 0);
      const dur = Number(parsed && parsed.dur ? parsed.dur : 0);
      if (pos >= 5 && (dur <= 0 || pos < dur - 8)) {
        const ratio = dur > 10 ? Math.max(0.04, Math.min(0.98, pos / dur)) : 0.15;
        return { pos, dur, ratio };
      }
    } catch (_err) {}
    return null;
  }

  function getSavedProgressRatio(relPath) {
    const info = getSavedProgressInfo(relPath);
    return info ? info.ratio : 0;
  }

  function updateSidebarCounts() {
    const list = state.entries || [];
    if (els.countAll) els.countAll.textContent = String(list.length);
    if (els.countVideos) els.countVideos.textContent = String(list.filter(isVideoEntry).length);
    if (els.countPhotos) els.countPhotos.textContent = String(list.filter(isImageEntry).length);
    if (els.countAudio) els.countAudio.textContent = String(list.filter(isAudioEntry).length);
    if (els.countFiles) {
      els.countFiles.textContent = String(
        list.filter(function (e) { return !isVideoEntry(e) && !isImageEntry(e) && !isAudioEntry(e); }).length
      );
    }
  }

  function renderContinueWatching() {
    if (!els.continueSection || !els.continueRail) return;
    const resumable = (state.entries || [])
      .filter(function (entry) {
        return isVideoEntry(entry) && getSavedProgressInfo(entry.path) !== null;
      })
      .slice(0, 8);

    els.continueRail.textContent = "";
    if (resumable.length === 0) {
      els.continueSection.classList.add("hidden");
      return;
    }

    els.continueSection.classList.remove("hidden");
    resumable.forEach(function (entry) {
      const prog = getSavedProgressInfo(entry.path);
      const card = document.createElement("button");
      card.type = "button";
      card.className = "continue-card";

      const title = document.createElement("div");
      title.className = "continue-title";
      title.textContent = entry.name;

      const meta = document.createElement("div");
      meta.className = "continue-meta";
      meta.textContent = "Resume at " + formatClock(prog.pos) + (prog.dur > 0 ? " / " + formatClock(prog.dur) : "");

      const track = document.createElement("div");
      track.className = "continue-track";
      const fill = document.createElement("div");
      fill.className = "continue-fill";
      fill.style.width = Math.round(prog.ratio * 100) + "%";
      track.appendChild(fill);

      card.appendChild(title);
      card.appendChild(meta);
      card.appendChild(track);
      card.addEventListener("click", function () {
        openVideoStream(entry);
      });
      els.continueRail.appendChild(card);
    });
  }

  // Video frame thumbnail generator
  const videoThumbCache = new Map();
  let thumbQueue = [];
  let thumbBusy = false;
  let thumbObserver = null;
  let activeThumbCleanup = null;
  let renderSeq = 0;

  function clearThumbQueue() {
    thumbQueue = [];
    if (activeThumbCleanup) {
      activeThumbCleanup();
      activeThumbCleanup = null;
    }
    if (thumbObserver) {
      thumbObserver.disconnect();
      thumbObserver = null;
    }
  }

  function thumbCacheKey(entry) {
    return entry.path + ":" + String(entry.modified_ts || 0);
  }

  function captureSingleVideoThumb(task) {
    return new Promise(function (resolve) {
      if (task.seq !== renderSeq || !task.entry.native_streamable) {
        resolve();
        return;
      }

      const key = thumbCacheKey(task.entry);
      if (videoThumbCache.has(key)) {
        const cached = videoThumbCache.get(key);
        if (cached.url) {
          task.imgEl.src = cached.url;
          task.mediaEl.classList.add("has-thumb");
        }
        if (cached.duration > 0 && task.badgeEl) {
          task.badgeEl.textContent = formatClock(cached.duration);
        }
        resolve();
        return;
      }

      const video = document.createElement("video");
      video.muted = true;
      video.playsInline = true;
      video.preload = "metadata";

      let settled = false;
      const timer = window.setTimeout(cleanup, 7500);

      function cleanup() {
        if (settled) return;
        settled = true;
        if (activeThumbCleanup === cleanup) activeThumbCleanup = null;
        window.clearTimeout(timer);
        video.onloadedmetadata = null;
        video.onseeked = null;
        video.onloadeddata = null;
        video.onerror = null;
        try {
          video.pause();
          video.removeAttribute("src");
          video.load();
        } catch (_err) {}
        resolve();
      }
      activeThumbCleanup = cleanup;

      function snapshotFrame() {
        if (settled) return;
        const vw = video.videoWidth || 0;
        const vh = video.videoHeight || 0;
        if (vw <= 0 || vh <= 0) {
          cleanup();
          return;
        }
        const targetW = 360;
        const targetH = Math.max(120, Math.round((targetW * vh) / vw));
        const canvas = document.createElement("canvas");
        canvas.width = targetW;
        canvas.height = targetH;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          cleanup();
          return;
        }
        ctx.drawImage(video, 0, 0, targetW, targetH);
        const dur = Number.isFinite(video.duration) ? video.duration : 0;
        canvas.toBlob(
          function (blob) {
            if (!settled && blob) {
              const url = URL.createObjectURL(blob);
              videoThumbCache.set(key, { url, duration: dur });
              if (task.seq === renderSeq && document.body.contains(task.imgEl)) {
                task.imgEl.src = url;
                task.mediaEl.classList.add("has-thumb");
                if (dur > 0 && task.badgeEl) {
                  task.badgeEl.textContent = formatClock(dur);
                }
              }
            }
            cleanup();
          },
          "image/jpeg",
          0.76
        );
      }

      video.onloadedmetadata = function () {
        if (settled || task.seq !== renderSeq) {
          cleanup();
          return;
        }
        const dur = Number.isFinite(video.duration) ? video.duration : 0;
        if (dur > 0 && task.badgeEl) task.badgeEl.textContent = formatClock(dur);
        const seekTarget = dur > 0.6 ? Math.min(1.5, dur * 0.12) : 0;
        if (seekTarget > 0) {
          video.onseeked = snapshotFrame;
          try {
            video.currentTime = seekTarget;
          } catch (_err) {
            video.onloadeddata = snapshotFrame;
          }
        } else {
          video.onloadeddata = snapshotFrame;
        }
      };

      video.onerror = cleanup;
      video.src = "/api/files/stream?path=" + encodeURIComponent(task.entry.path) + "&quality=original";
    });
  }

  async function pumpThumbQueue() {
    if (thumbBusy) return;
    thumbBusy = true;
    try {
      while (thumbQueue.length > 0) {
        const next = thumbQueue.shift();
        if (!next || next.seq !== renderSeq) continue;
        await captureSingleVideoThumb(next);
      }
    } finally {
      thumbBusy = false;
    }
  }

  function observeVideoThumb(mediaEl, imgEl, badgeEl, entry, seq) {
    if (!entry.native_streamable) return;
    const key = thumbCacheKey(entry);
    if (videoThumbCache.has(key)) {
      const cached = videoThumbCache.get(key);
      if (cached.url) {
        imgEl.src = cached.url;
        mediaEl.classList.add("has-thumb");
      }
      if (cached.duration > 0 && badgeEl) badgeEl.textContent = formatClock(cached.duration);
      return;
    }

    const task = { mediaEl, imgEl, badgeEl, entry, seq };
    if (typeof IntersectionObserver !== "function") {
      thumbQueue.push(task);
      pumpThumbQueue();
      return;
    }
    if (!thumbObserver) {
      thumbObserver = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (obs) {
            if (obs.isIntersecting) {
              thumbObserver.unobserve(obs.target);
              if (obs.target._thumbTask) {
                thumbQueue.push(obs.target._thumbTask);
                delete obs.target._thumbTask;
                pumpThumbQueue();
              }
            }
          });
        },
        { rootMargin: "160px 0px" }
      );
    }
    mediaEl._thumbTask = task;
    thumbObserver.observe(mediaEl);
  }

  function closeAllCardMenus() {
    document.querySelectorAll(".card-menu.open").forEach(function (menu) {
      menu.classList.remove("open");
    });
  }

  function renderBreadcrumbs() {
    els.breadcrumbs.textContent = "";
    state.breadcrumbs.forEach(function (crumb, index) {
      if (index > 0) {
        const sep = document.createElement("span");
        sep.className = "crumb-sep";
        sep.textContent = "/";
        els.breadcrumbs.appendChild(sep);
      }
      const btn = document.createElement("button");
      btn.type = "button";
      const isLast = index === state.breadcrumbs.length - 1;
      btn.className = isLast ? "crumb-btn crumb-current" : "crumb-btn";
      btn.textContent = crumb.name;
      if (!isLast) {
        btn.addEventListener("click", function () {
          loadDirectory(crumb.path);
        });
      }
      els.breadcrumbs.appendChild(btn);
    });
    updateNavControls();
  }

  function sortedAndFilteredEntries() {
    const query = state.search.trim().toLowerCase();
    const baseList = state.searchEntries !== null ? state.searchEntries : state.entries;
    const filtered = baseList.filter(function (item) {
      if (state.filterType === "videos" && !isVideoEntry(item)) return false;
      if (state.filterType === "photos" && !isImageEntry(item)) return false;
      if (state.filterType === "audio" && !isAudioEntry(item)) return false;
      if (state.filterType === "files" && (isVideoEntry(item) || isImageEntry(item) || isAudioEntry(item))) return false;
      if (state.searchEntries !== null) return true;
      return !query || item.name.toLowerCase().includes(query);
    });

    filtered.sort(function (a, b) {
      if (a.is_dir !== b.is_dir) return a.is_dir ? -1 : 1;
      if (state.sort === "name-desc") return b.name.localeCompare(a.name, undefined, { sensitivity: "base" });
      if (state.sort === "date-desc") return b.modified_ts - a.modified_ts;
      if (state.sort === "size-desc") return b.size - a.size;
      return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
    });
    return filtered;
  }

  function renderFiles() {
    const items = sortedAndFilteredEntries();
    const currentSeq = ++renderSeq;
    clearThumbQueue();
    closeAllCardMenus();
    els.fileList.textContent = "";

    updateSidebarCounts();
    renderContinueWatching();

    if (els.folderStats) {
      if (state.searchEntries !== null) {
        els.folderStats.textContent = items.length + " match(es) across folders";
      } else {
        const totalCount = state.entries.length;
        if (totalCount === 0) {
          els.folderStats.textContent = "Empty";
        } else if (items.length !== totalCount) {
          els.folderStats.textContent = items.length + " of " + totalCount + " shown";
        } else {
          const folderCount = items.filter(function (e) { return e.is_dir; }).length;
          const itemLabel = totalCount === 1 ? "1 item" : totalCount + " items";
          els.folderStats.textContent = folderCount > 0 ? itemLabel + " (" + folderCount + " folders)" : itemLabel;
        }
      }
    }

    if (items.length === 0) {
      els.emptyState.classList.remove("hidden");
      return;
    }
    els.emptyState.classList.add("hidden");

    items.forEach(function (entry) {
      const isVid = isVideoEntry(entry);
      const isImg = isImageEntry(entry);
      const isAud = isAudioEntry(entry);

      const li = document.createElement("li");
      li.className = entry.is_dir
        ? "file-row is-folder"
        : isVid
          ? "file-row is-video"
          : isImg
            ? "file-row is-image"
            : isAud
              ? "file-row is-audio"
              : "file-row is-doc";

      const main = document.createElement("div");
      main.className = "file-main";
      main.setAttribute("role", "button");
      main.setAttribute("tabindex", "0");

      const mediaStage = document.createElement("div");
      mediaStage.className = "card-media" + (entry.is_dir ? " is-folder" : isVid ? " is-video" : isImg ? " is-image" : isAud ? " is-audio" : " is-doc");

      const icon = document.createElement("div");
      icon.className = iconClass(entry);
      icon.textContent = iconLabel(entry);
      mediaStage.appendChild(icon);

      if (isAud) {
        const extMatch = (entry.name || "").match(/\.([A-Za-z0-9]{2,5})$/);
        const badge = document.createElement("span");
        badge.className = "media-badge";
        badge.textContent = extMatch ? extMatch[1].toUpperCase() : "AUDIO";
        mediaStage.appendChild(badge);
      }

      if (isImg) {
        const img = document.createElement("img");
        img.className = "card-thumb-img";
        img.alt = entry.name;
        img.loading = "lazy";
        img.decoding = "async";
        img.addEventListener("load", function () { mediaStage.classList.add("has-thumb"); });
        img.addEventListener("error", function () { img.remove(); });
        img.src = "/api/files/preview?path=" + encodeURIComponent(entry.path);
        mediaStage.appendChild(img);

        const badge = document.createElement("span");
        badge.className = "media-badge";
        badge.textContent = "PHOTO";
        mediaStage.appendChild(badge);
      } else if (isVid) {
        const img = document.createElement("img");
        img.className = "card-thumb-img";
        img.alt = entry.name;
        mediaStage.appendChild(img);

        const playPill = document.createElement("span");
        playPill.className = "play-pill";
        playPill.setAttribute("aria-hidden", "true");
        const tri = document.createElement("span");
        tri.className = "play-triangle";
        playPill.appendChild(tri);
        mediaStage.appendChild(playPill);

        const badge = document.createElement("span");
        badge.className = "media-badge";
        badge.textContent = "STREAM";
        mediaStage.appendChild(badge);

        const ratio = getSavedProgressRatio(entry.path);
        if (ratio > 0) {
          const track = document.createElement("div");
          track.className = "resume-track";
          const fill = document.createElement("div");
          fill.className = "resume-fill";
          fill.style.width = Math.round(ratio * 100) + "%";
          track.appendChild(fill);
          mediaStage.appendChild(track);
        }

        observeVideoThumb(mediaStage, img, badge, entry, currentSeq);
      }

      const info = document.createElement("div");
      info.className = "file-info";

      const nameEl = document.createElement("div");
      nameEl.className = "file-name";
      nameEl.textContent = entry.name;

      const subEl = document.createElement("div");
      subEl.className = "file-sub";
      const pathHint = state.searchEntries !== null && entry.path.includes("/") ? parentRelPath(entry.path) + " • " : "";
      subEl.textContent = entry.is_dir
        ? pathHint + "Folder • " + formatDate(entry.modified_at)
        : pathHint + formatBytes(entry.size) + " • " + formatDate(entry.modified_at);

      info.appendChild(nameEl);
      info.appendChild(subEl);
      main.appendChild(mediaStage);
      main.appendChild(info);

      function openPrimary() {
        if (entry.is_dir) {
          loadDirectory(entry.path);
        } else if (isVid) {
          openVideoStream(entry);
        } else if (entry.previewable) {
          openPreview(entry);
        } else {
          triggerDownload(entry.path);
        }
      }

      main.addEventListener("click", openPrimary);
      main.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openPrimary();
        }
      });

      const actions = document.createElement("div");
      actions.className = "file-actions";

      if (entry.is_dir) {
        const zipBtn = document.createElement("a");
        zipBtn.className = "btn btn-ghost btn-sm";
        zipBtn.textContent = "Zip";
        zipBtn.href = "/api/files/download-zip?path=" + encodeURIComponent(entry.path);
        actions.appendChild(zipBtn);
      } else {
        const dlLink = document.createElement("a");
        dlLink.className = "btn btn-secondary btn-sm";
        dlLink.textContent = "Download";
        dlLink.href = "/api/files/download?path=" + encodeURIComponent(entry.path);
        actions.appendChild(dlLink);
      }

      const menuWrap = document.createElement("div");
      menuWrap.className = "card-menu-wrap";

      const moreBtn = document.createElement("button");
      moreBtn.type = "button";
      moreBtn.className = "btn btn-ghost btn-sm btn-more";
      moreBtn.textContent = "•••";
      moreBtn.setAttribute("aria-label", "More options for " + entry.name);

      const menu = document.createElement("div");
      menu.className = "card-menu";
      menu.setAttribute("role", "menu");

      if (!entry.is_dir && (isVid || entry.previewable)) {
        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "card-menu-item";
        openBtn.textContent = isVid ? "Watch Stream" : "Preview";
        openBtn.addEventListener("click", function () {
          closeAllCardMenus();
          openPrimary();
        });
        menu.appendChild(openBtn);
      }

      // Note: Rename option intentionally omitted. Only Move is offered here.
      const moveBtn = document.createElement("button");
      moveBtn.type = "button";
      moveBtn.className = "card-menu-item";
      moveBtn.textContent = "Move";
      moveBtn.addEventListener("click", function () {
        closeAllCardMenus();
        openMoveModal(entry);
      });
      menu.appendChild(moveBtn);

      moreBtn.addEventListener("click", function (e) {
        e.stopPropagation();
        const wasOpen = menu.classList.contains("open");
        closeAllCardMenus();
        if (!wasOpen) menu.classList.add("open");
      });

      menuWrap.appendChild(moreBtn);
      menuWrap.appendChild(menu);
      actions.appendChild(menuWrap);

      li.appendChild(main);
      li.appendChild(actions);
      els.fileList.appendChild(li);
    });
  }

  function triggerDownload(relPath) {
    window.location.assign("/api/files/download?path=" + encodeURIComponent(relPath));
  }

  async function loadDirectory(relPath) {
    try {
      const data = await apiJson("/api/files?path=" + encodeURIComponent(relPath || ""));
      state.currentPath = data.path;
      state.entries = data.entries || [];
      state.searchEntries = null;
      state.breadcrumbs = data.breadcrumbs || [{ name: "Home", path: "" }];
      if (data.disk) {
        const free = Number(data.disk.free_bytes || 0);
        const total = Number(data.disk.total_bytes || 0);
        els.diskStatus.textContent = total > 0
          ? formatBytes(free) + " free of " + formatBytes(total)
          : formatBytes(free) + " free";
        if (els.storageBarFill && total > 0) {
          const usedPct = Math.max(2, Math.min(100, Math.round(((total - free) / total) * 100)));
          els.storageBarFill.style.width = usedPct + "%";
        }
      }
      renderBreadcrumbs();
      if (state.deepSearch && state.search.trim()) {
        await runDeepSearch();
      } else {
        renderFiles();
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  let searchTimer = null;
  async function runDeepSearch() {
    const q = state.search.trim();
    if (!state.deepSearch || !q) {
      state.searchEntries = null;
      renderFiles();
      return;
    }
    try {
      const data = await apiJson(
        "/api/files/search?q=" + encodeURIComponent(q) + "&path=" + encodeURIComponent(state.currentPath || "")
      );
      state.searchEntries = data.entries || [];
      renderFiles();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ------------------------------------------------------------------
  // Uploads (standard XHR <= 50MB, automatic chunking > 50MB)
  // ------------------------------------------------------------------

  function createUploadRow(filename, totalSize) {
    els.uploadQueue.classList.remove("hidden");
    const row = document.createElement("div");
    row.className = "upload-item";
    const top = document.createElement("div");
    top.className = "upload-item-top";
    const nameEl = document.createElement("span");
    nameEl.className = "upload-name";
    nameEl.textContent = filename;
    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "btn btn-ghost btn-sm";
    cancelBtn.textContent = "Cancel";
    top.appendChild(nameEl);
    top.appendChild(cancelBtn);

    const track = document.createElement("div");
    track.className = "progress-track";
    const bar = document.createElement("div");
    bar.className = "progress-bar";
    track.appendChild(bar);

    const meta = document.createElement("div");
    meta.className = "upload-meta";
    meta.textContent = "Queued (" + formatBytes(totalSize) + ")";

    row.appendChild(top);
    row.appendChild(track);
    row.appendChild(meta);
    els.uploadList.prepend(row);

    return {
      row,
      bar,
      meta,
      cancelBtn,
      setProgress(loaded) {
        const pct = totalSize > 0 ? Math.min(100, Math.round((loaded / totalSize) * 100)) : 100;
        bar.style.width = pct + "%";
        meta.textContent = formatBytes(loaded) + " / " + formatBytes(totalSize) + " (" + pct + "%)";
      },
      markDone() {
        bar.style.width = "100%";
        bar.classList.add("done");
        meta.textContent = "Completed (" + formatBytes(totalSize) + ")";
        cancelBtn.remove();
        row.dataset.finished = "1";
      },
      markError(msg) {
        bar.classList.add("error");
        meta.textContent = msg;
        cancelBtn.remove();
        row.dataset.finished = "1";
      },
    };
  }

  function uploadSmallFile(file, destDir, ui) {
    return new Promise(function (resolve, reject) {
      const form = new FormData();
      form.append("files", file, file.name);
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/files/upload?path=" + encodeURIComponent(destDir));
      xhr.withCredentials = true;
      xhr.setRequestHeader("X-CSRF-Token", csrfToken);

      ui.cancelBtn.addEventListener("click", function () { xhr.abort(); });
      xhr.upload.onprogress = function (evt) {
        if (evt.lengthComputable) ui.setProgress(evt.loaded);
      };
      xhr.onload = function () {
        if (xhr.status === 401) {
          window.location.assign("/login");
          reject(new Error("Session expired"));
          return;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          ui.markDone();
          resolve();
          return;
        }
        let msg = "Upload failed (" + xhr.status + ")";
        try {
          const parsed = JSON.parse(xhr.responseText);
          if (parsed && parsed.detail) msg = parsed.detail;
        } catch (_err) {}
        ui.markError(msg);
        reject(new Error(msg));
      };
      xhr.onerror = function () { ui.markError("Network error during upload"); reject(new Error("Network error")); };
      xhr.onabort = function () { ui.markError("Upload cancelled"); reject(new Error("Cancelled")); };
      xhr.send(form);
    });
  }

  async function uploadChunkedFile(file, destDir, ui) {
    let aborted = false;
    let activeXhr = null;
    let uploadId = null;

    ui.cancelBtn.addEventListener("click", function () {
      aborted = true;
      if (activeXhr) activeXhr.abort();
      if (uploadId) {
        apiJson("/api/files/upload/" + encodeURIComponent(uploadId), { method: "DELETE" }).catch(function () {});
      }
    });

    const init = await apiJson("/api/files/upload/init", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        path: destDir,
        filename: file.name,
        total_size: file.size,
        overwrite: false,
      }),
    });

    uploadId = init.upload_id;
    if (aborted) {
      apiJson("/api/files/upload/" + encodeURIComponent(uploadId), { method: "DELETE" }).catch(function () {});
      throw new Error("Cancelled");
    }
    const chunkSize = init.chunk_size || 20 * 1024 * 1024;
    let offset = 0;

    while (offset < file.size) {
      if (aborted) {
        apiJson("/api/files/upload/" + encodeURIComponent(uploadId), { method: "DELETE" }).catch(function () {});
        throw new Error("Cancelled");
      }
      const end = Math.min(file.size, offset + chunkSize);
      const blob = file.slice(offset, end);

      await new Promise(function (resolve, reject) {
        const xhr = new XMLHttpRequest();
        activeXhr = xhr;
        xhr.open("POST", "/api/files/upload/chunk?upload_id=" + encodeURIComponent(uploadId) + "&offset=" + offset);
        xhr.withCredentials = true;
        xhr.setRequestHeader("X-CSRF-Token", csrfToken);
        xhr.setRequestHeader("Content-Type", "application/octet-stream");
        xhr.upload.onprogress = function (evt) {
          if (evt.lengthComputable) ui.setProgress(offset + evt.loaded);
        };
        xhr.onload = function () {
          activeXhr = null;
          if (xhr.status === 401) {
            window.location.assign("/login");
            reject(new Error("Session expired"));
            return;
          }
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve();
            return;
          }
          let msg = "Chunk failed (" + xhr.status + ")";
          try {
            const parsed = JSON.parse(xhr.responseText);
            if (parsed && parsed.detail) msg = parsed.detail;
          } catch (_err) {}
          reject(new Error(msg));
        };
        xhr.onerror = function () { activeXhr = null; reject(new Error("Network error")); };
        xhr.onabort = function () { activeXhr = null; reject(new Error("Cancelled")); };
        xhr.send(blob);
      });

      offset = end;
      ui.setProgress(offset);
    }

    if (aborted) {
      apiJson("/api/files/upload/" + encodeURIComponent(uploadId), { method: "DELETE" }).catch(function () {});
      throw new Error("Cancelled");
    }

    await apiJson("/api/files/upload/complete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ upload_id: uploadId }),
    });
    ui.markDone();
  }

  async function handleFilesUpload(fileList) {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;
    const targetDir = state.currentPath;
    for (const file of files) {
      if (file.size > maxUploadBytes) {
        showToast(file.name + " exceeds max size of " + formatBytes(maxUploadBytes), "error");
        continue;
      }
      const ui = createUploadRow(file.name, file.size);
      try {
        if (file.size > CHUNK_THRESHOLD_BYTES) {
          await uploadChunkedFile(file, targetDir, ui);
        } else {
          await uploadSmallFile(file, targetDir, ui);
        }
        showToast("Uploaded " + file.name, "ok");
      } catch (err) {
        ui.markError(err.message);
        if (err.message !== "Cancelled") showToast("Failed: " + file.name + " — " + err.message, "error");
      }
    }
    await loadDirectory(state.currentPath);
  }

  // ------------------------------------------------------------------
  // Modals: New Folder / Move / Preview
  // ------------------------------------------------------------------

  let inputSubmitHandler = null;
  function openInputModal(opts) {
    els.inputModalTitle.textContent = opts.title;
    els.inputModalLabel.textContent = opts.label;
    els.inputModalField.value = opts.initialValue || "";
    inputSubmitHandler = opts.onSubmit;
    els.inputModal.classList.remove("hidden");
    els.inputModalField.focus();
    els.inputModalField.select();
  }
  function closeInputModal() {
    els.inputModal.classList.add("hidden");
    inputSubmitHandler = null;
  }
  els.inputModalCancel.addEventListener("click", closeInputModal);
  els.inputModalForm.addEventListener("submit", async function (e) {
    e.preventDefault();
    if (!inputSubmitHandler || els.inputModalSubmit.disabled) return;
    const val = els.inputModalField.value.trim();
    if (!val) return;
    els.inputModalSubmit.disabled = true;
    try {
      await inputSubmitHandler(val);
      closeInputModal();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      els.inputModalSubmit.disabled = false;
    }
  });

  function openNewFolderModal() {
    closeMobileSidebar();
    openInputModal({
      title: "Create New Folder",
      label: "Folder name",
      initialValue: "",
      onSubmit: async function (name) {
        await apiJson("/api/files/mkdir", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ parent: state.currentPath, name }),
        });
        showToast("Created folder " + name, "ok");
        await loadDirectory(state.currentPath);
      },
    });
  }

  async function loadMoveFolderBrowser(relPath) {
    const data = await apiJson("/api/files?path=" + encodeURIComponent(relPath || ""));
    state.moveBrowsePath = data.path;
    els.moveCurrentPath.textContent = data.path ? "Home/" + data.path : "Home";
    els.moveUpBtn.disabled = !data.path;
    els.moveFolderList.textContent = "";
    const dirs = (data.entries || []).filter(function (e) { return e.is_dir; });
    if (dirs.length === 0) {
      const li = document.createElement("li");
      li.className = "muted";
      li.style.padding = "10px";
      li.textContent = "No subfolders here";
      els.moveFolderList.appendChild(li);
      return;
    }
    dirs.forEach(function (dir) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "move-folder-btn";
      btn.textContent = "[DIR] " + dir.name;
      if (state.moveSource && state.moveSource.is_dir && dir.path === state.moveSource.path) {
        btn.disabled = true;
      }
      btn.addEventListener("click", function () {
        loadMoveFolderBrowser(dir.path).catch(function (err) { showToast(err.message, "error"); });
      });
      li.appendChild(btn);
      els.moveFolderList.appendChild(li);
    });
  }

  function openMoveModal(entry) {
    state.moveSource = entry;
    els.moveItemName.textContent = "Moving: " + entry.name;
    els.moveModal.classList.remove("hidden");
    loadMoveFolderBrowser(state.currentPath).catch(function (err) { showToast(err.message, "error"); });
  }

  els.moveUpBtn.addEventListener("click", function () {
    const parts = state.moveBrowsePath.split("/").filter(Boolean);
    parts.pop();
    loadMoveFolderBrowser(parts.join("/")).catch(function (err) { showToast(err.message, "error"); });
  });
  els.moveCancel.addEventListener("click", function () {
    els.moveModal.classList.add("hidden");
    state.moveSource = null;
  });
  els.moveConfirm.addEventListener("click", async function () {
    if (!state.moveSource || els.moveConfirm.disabled) return;
    els.moveConfirm.disabled = true;
    try {
      await apiJson("/api/files/move", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: state.moveSource.path, dest_dir: state.moveBrowsePath }),
      });
      showToast("Moved " + state.moveSource.name, "ok");
      els.moveModal.classList.add("hidden");
      state.moveSource = null;
      await loadDirectory(state.currentPath);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      els.moveConfirm.disabled = false;
    }
  });

  function getPreviewPlaylist() {
    return sortedAndFilteredEntries().filter(function (item) {
      return !item.is_dir && item.previewable && !(item.is_video || item.streamable);
    });
  }

  function updatePreviewNavButtons() {
    if (!state.previewEntry) {
      els.previewPrevBtn.classList.add("hidden");
      els.previewNextBtn.classList.add("hidden");
      return;
    }
    const list = getPreviewPlaylist();
    const idx = list.findIndex(function (item) { return item.path === state.previewEntry.path; });
    const showNav = list.length > 1 && idx >= 0;
    els.previewPrevBtn.classList.toggle("hidden", !showNav);
    els.previewNextBtn.classList.toggle("hidden", !showNav);
    els.previewPrevBtn.disabled = idx <= 0;
    els.previewNextBtn.disabled = idx < 0 || idx >= list.length - 1;
  }

  async function openPreview(entry) {
    state.previewEntry = entry;
    const previewUrl = "/api/files/preview?path=" + encodeURIComponent(entry.path);
    const downloadUrl = "/api/files/download?path=" + encodeURIComponent(entry.path);
    const mime = entry.mime_type || "";

    els.previewTitle.textContent = entry.name;
    els.previewDownload.href = downloadUrl;
    els.previewBody.textContent = "";
    els.previewModal.classList.remove("hidden");
    updatePreviewNavButtons();

    if (mime.startsWith("image/")) {
      const img = document.createElement("img");
      img.src = previewUrl;
      img.alt = entry.name;
      els.previewBody.appendChild(img);
    } else if (mime.startsWith("audio/")) {
      const audio = document.createElement("audio");
      audio.controls = true;
      audio.src = previewUrl;
      els.previewBody.appendChild(audio);
    } else if (mime === "application/pdf") {
      const wrap = document.createElement("div");
      wrap.className = "stack";
      const note = document.createElement("p");
      note.textContent = "PDF preview opens best in a dedicated browser tab.";
      const openBtn = document.createElement("a");
      openBtn.className = "btn btn-primary";
      openBtn.href = previewUrl;
      openBtn.target = "_blank";
      openBtn.rel = "noopener noreferrer";
      openBtn.textContent = "Open PDF in New Tab";
      wrap.appendChild(note);
      wrap.appendChild(openBtn);
      els.previewBody.appendChild(wrap);
    } else if (mime.startsWith("text/")) {
      const pre = document.createElement("pre");
      pre.className = "preview-text";
      pre.textContent = "Loading preview...";
      els.previewBody.appendChild(pre);
      try {
        if (entry.size > 1024 * 1024) {
          pre.textContent = "Text file is larger than 1 MB; please download it to view.";
          return;
        }
        const resp = await fetch(previewUrl, { credentials: "same-origin" });
        if (!resp.ok) throw new Error("Could not load preview");
        pre.textContent = await resp.text();
      } catch (err) {
        pre.textContent = err.message;
      }
    }
  }

  function closePreview() {
    const media = els.previewBody.querySelector("video, audio");
    if (media && typeof media.pause === "function") media.pause();
    state.previewEntry = null;
    els.previewBody.textContent = "";
    els.previewModal.classList.add("hidden");
  }

  function stepPreview(delta) {
    if (!state.previewEntry) return;
    const list = getPreviewPlaylist();
    const idx = list.findIndex(function (item) { return item.path === state.previewEntry.path; });
    const nextIdx = idx + delta;
    if (idx >= 0 && nextIdx >= 0 && nextIdx < list.length) openPreview(list[nextIdx]);
  }

  els.previewPrevBtn.addEventListener("click", function () { stepPreview(-1); });
  els.previewNextBtn.addEventListener("click", function () { stepPreview(1); });
  els.previewClose.addEventListener("click", closePreview);

  // ------------------------------------------------------------------
  // Video Streaming Player
  // ------------------------------------------------------------------

  const streamState = {
    entry: null,
    info: null,
    quality: "original",
    lastWorkingQuality: "original",
    baseStart: 0,
    duration: 0,
    seekingSlider: false,
    fallbackTried: false,
    pendingDirectSeek: 0,
    wantAutoplay: false,
    switchingSrc: false,
    lastSavedSec: -10,
    token: 0,
  };

  function formatClock(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
    const total = Math.floor(seconds);
    const hrs = Math.floor(total / 3600);
    const mins = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    const pad = function (n) { return n < 10 ? "0" + n : String(n); };
    return hrs > 0 ? hrs + ":" + pad(mins) + ":" + pad(secs) : mins + ":" + pad(secs);
  }

  function resumeStorageKey(relPath) { return "pv_video_pos:" + relPath; }

  function loadSavedPosition(relPath) {
    try {
      const raw = window.localStorage.getItem(resumeStorageKey(relPath));
      if (!raw) return 0;
      const parsed = JSON.parse(raw);
      const pos = Number(parsed && parsed.pos ? parsed.pos : 0);
      const dur = Number(parsed && parsed.dur ? parsed.dur : 0);
      if (pos >= 5 && (dur <= 0 || pos < dur - 10)) return pos;
    } catch (_err) {}
    return 0;
  }

  function saveVideoPosition(relPath, pos, dur) {
    if (!relPath || !Number.isFinite(pos)) return;
    try {
      const key = resumeStorageKey(relPath);
      if (dur > 15 && pos >= dur - 8) {
        window.localStorage.removeItem(key);
        return;
      }
      if (pos < 5) return;
      window.localStorage.setItem(key, JSON.stringify({ pos: Math.floor(pos), dur: Math.floor(dur || 0) }));
    } catch (_err) {}
  }

  function getStreamPlaylist() {
    return sortedAndFilteredEntries().filter(function (item) {
      return item.is_video || item.streamable;
    });
  }

  function currentStreamPos() {
    return streamState.baseStart + (els.streamVideo.currentTime || 0);
  }

  function buildStreamUrl(relPath, quality, startSec) {
    let url = "/api/files/stream?path=" + encodeURIComponent(relPath) + "&quality=" + encodeURIComponent(quality);
    if (startSec && startSec > 0) url += "&start=" + encodeURIComponent(String(Math.floor(startSec)));
    return url;
  }

  function updateStreamSeekUi() {
    const cur = currentStreamPos();
    const dur = streamState.duration || (Number.isFinite(els.streamVideo.duration) ? els.streamVideo.duration : 0);
    els.streamTimeCurrent.textContent = formatClock(cur);
    if (dur > 0) {
      els.streamSeekRow.classList.remove("hidden");
      els.streamTimeTotal.textContent = formatClock(dur);
      els.streamSeekSlider.max = String(Math.floor(dur));
      if (!streamState.seekingSlider) {
        els.streamSeekSlider.value = String(Math.min(Math.floor(dur), Math.floor(cur)));
      }
    } else {
      els.streamSeekRow.classList.add("hidden");
    }
  }

  function startStreamPlayback(quality, startSec, autoplay) {
    if (!streamState.entry) return;
    streamState.quality = quality;
    streamState.wantAutoplay = Boolean(autoplay);
    const useDirectNative = quality === "original" && streamState.info && streamState.info.native_streamable;

    streamState.switchingSrc = true;
    try {
      els.streamVideo.pause();
      els.streamVideo.removeAttribute("src");
      els.streamVideo.load();
      if (useDirectNative) {
        streamState.baseStart = 0;
        streamState.pendingDirectSeek = startSec > 0 ? startSec : 0;
        els.streamVideo.src = buildStreamUrl(streamState.entry.path, "original", 0);
      } else {
        streamState.baseStart = Math.max(0, Math.floor(startSec || 0));
        streamState.pendingDirectSeek = 0;
        els.streamVideo.src = buildStreamUrl(streamState.entry.path, quality, streamState.baseStart);
      }
      els.streamVideo.playbackRate = Number(els.streamSpeedSelect.value || "1") || 1;
      els.streamVideo.load();
    } finally {
      streamState.switchingSrc = false;
    }
    updateStreamSeekUi();
    if (streamState.wantAutoplay) els.streamVideo.play().catch(function () {});
  }

  function seekStreamTo(targetSec) {
    if (!streamState.entry) return;
    const dur = streamState.duration || (Number.isFinite(els.streamVideo.duration) ? els.streamVideo.duration : 0);
    let clamped = Math.max(0, targetSec);
    if (dur > 1) clamped = Math.min(dur - 1, clamped);
    if (streamState.quality === "original" && streamState.info && streamState.info.native_streamable && streamState.baseStart === 0) {
      els.streamVideo.currentTime = clamped;
      updateStreamSeekUi();
      return;
    }
    startStreamPlayback(streamState.quality, clamped, true);
  }

  function updatePlaylistButtons() {
    if (!streamState.entry) {
      els.streamPrevBtn.disabled = true;
      els.streamNextBtn.disabled = true;
      return;
    }
    const list = getStreamPlaylist();
    const idx = list.findIndex(function (item) { return item.path === streamState.entry.path; });
    els.streamPrevBtn.disabled = idx <= 0;
    els.streamNextBtn.disabled = idx < 0 || idx >= list.length - 1;
  }

  async function openVideoStream(entry) {
    clearThumbQueue();
    const token = ++streamState.token;
    streamState.entry = entry;
    streamState.info = null;
    streamState.baseStart = 0;
    streamState.duration = 0;
    streamState.fallbackTried = false;
    streamState.pendingDirectSeek = 0;
    streamState.lastSavedSec = -10;

    els.streamTitle.textContent = entry.name;
    els.streamMeta.textContent = formatBytes(entry.size) + " • Preparing stream...";
    els.streamDownload.href = "/api/files/download?path=" + encodeURIComponent(entry.path);
    els.streamQualitySelect.textContent = "";
    els.streamSeekRow.classList.add("hidden");
    renderVideoComments([]);
    if (els.streamCommentInput) els.streamCommentInput.value = "";
    els.streamModal.classList.remove("hidden");
    updatePlaylistButtons();
    loadVideoComments(entry.path, token);

    try {
      const info = await apiJson("/api/files/video-info?path=" + encodeURIComponent(entry.path));
      if (token !== streamState.token) return;
      streamState.info = info;
      streamState.duration = info.duration || 0;

      const metaParts = [formatBytes(entry.size)];
      if (info.width && info.height) metaParts.push(info.width + "x" + info.height);
      if (info.video_codec) metaParts.push(info.video_codec.toUpperCase());
      if (info.duration) metaParts.push(formatClock(info.duration));
      els.streamMeta.textContent = metaParts.join(" • ");

      const qualities = info.qualities && info.qualities.length
        ? info.qualities
        : [{ id: "original", label: "Original (Direct)" }];
      qualities.forEach(function (q) {
        const opt = document.createElement("option");
        opt.value = q.id;
        opt.textContent = q.label;
        els.streamQualitySelect.appendChild(opt);
      });

      const initialQuality = qualities[0].id;
      streamState.lastWorkingQuality = initialQuality;
      els.streamQualitySelect.value = initialQuality;

      const resumeSec = loadSavedPosition(entry.path);
      if (resumeSec > 0) showToast("Resuming from " + formatClock(resumeSec), "ok");
      startStreamPlayback(initialQuality, resumeSec, true);
    } catch (err) {
      if (token !== streamState.token) return;
      showToast(err.message, "error");
      closeStreamModal();
    }
  }

  function closeStreamModal() {
    if (streamState.entry) {
      saveVideoPosition(streamState.entry.path, currentStreamPos(), streamState.duration);
    }
    streamState.token += 1;
    streamState.wantAutoplay = false;
    streamState.switchingSrc = true;
    els.streamVideo.pause();
    els.streamVideo.removeAttribute("src");
    els.streamVideo.load();
    streamState.switchingSrc = false;
    streamState.entry = null;
    streamState.info = null;
    renderVideoComments([]);
    els.streamModal.classList.add("hidden");
    renderContinueWatching();
  }

  function renderVideoComments(comments) {
    if (!els.streamCommentsList || !els.streamCommentsCount) return;
    const items = Array.isArray(comments) ? comments : [];
    els.streamCommentsCount.textContent = String(items.length);
    els.streamCommentsList.textContent = "";
    if (items.length === 0) {
      const empty = document.createElement("li");
      empty.className = "comment-empty muted";
      empty.textContent = "No comments yet. Be the first to comment.";
      els.streamCommentsList.appendChild(empty);
      return;
    }
    items.slice().reverse().forEach(function (c) {
      const li = document.createElement("li");
      li.className = "comment-item";
      const meta = document.createElement("div");
      meta.className = "comment-meta";
      const author = document.createElement("strong");
      author.className = "comment-author";
      author.textContent = c.author || "User";
      const details = document.createElement("span");
      details.className = "muted";
      details.textContent = (c.device ? " • " + c.device : "") + (c.created_at ? " • " + formatDate(c.created_at) : "");
      meta.appendChild(author);
      meta.appendChild(details);
      const body = document.createElement("div");
      body.className = "comment-text";
      body.textContent = c.text || "";
      li.appendChild(meta);
      li.appendChild(body);
      els.streamCommentsList.appendChild(li);
    });
  }

  async function loadVideoComments(relPath, token) {
    try {
      const data = await apiJson("/api/files/comments?path=" + encodeURIComponent(relPath));
      if (token !== streamState.token) return;
      renderVideoComments(data.comments || []);
    } catch (_err) {}
  }

  if (els.streamCommentForm) {
    els.streamCommentForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (!streamState.entry || els.streamCommentSubmit.disabled) return;
      const text = (els.streamCommentInput.value || "").trim();
      if (!text) return;
      const targetPath = streamState.entry.path;
      const token = streamState.token;
      els.streamCommentSubmit.disabled = true;
      try {
        const res = await apiJson("/api/files/comments", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ path: targetPath, text }),
        });
        if (token === streamState.token) {
          els.streamCommentInput.value = "";
          renderVideoComments(res.comments || []);
        }
        showToast("Comment posted", "ok");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        els.streamCommentSubmit.disabled = false;
      }
    });
  }

  els.streamClose.addEventListener("click", closeStreamModal);
  els.streamPrevBtn.addEventListener("click", function () {
    if (!streamState.entry) return;
    const list = getStreamPlaylist();
    const idx = list.findIndex(function (item) { return item.path === streamState.entry.path; });
    if (idx > 0) {
      saveVideoPosition(streamState.entry.path, currentStreamPos(), streamState.duration);
      openVideoStream(list[idx - 1]);
    }
  });
  els.streamNextBtn.addEventListener("click", function () {
    if (!streamState.entry) return;
    const list = getStreamPlaylist();
    const idx = list.findIndex(function (item) { return item.path === streamState.entry.path; });
    if (idx >= 0 && idx < list.length - 1) {
      saveVideoPosition(streamState.entry.path, currentStreamPos(), streamState.duration);
      openVideoStream(list[idx + 1]);
    }
  });
  els.streamQualitySelect.addEventListener("change", function () {
    startStreamPlayback(els.streamQualitySelect.value, currentStreamPos(), true);
  });
  els.streamSpeedSelect.addEventListener("change", function () {
    els.streamVideo.playbackRate = Number(els.streamSpeedSelect.value || "1") || 1;
  });
  els.streamBackBtn.addEventListener("click", function () { seekStreamTo(currentStreamPos() - 15); });
  els.streamFwdBtn.addEventListener("click", function () { seekStreamTo(currentStreamPos() + 15); });
  els.streamSeekSlider.addEventListener("input", function () {
    streamState.seekingSlider = true;
    els.streamTimeCurrent.textContent = formatClock(Number(els.streamSeekSlider.value));
  });
  els.streamSeekSlider.addEventListener("change", function () {
    streamState.seekingSlider = false;
    seekStreamTo(Number(els.streamSeekSlider.value));
  });

  els.streamVideo.addEventListener("loadedmetadata", function () {
    if (!streamState.duration && Number.isFinite(els.streamVideo.duration)) {
      streamState.duration = els.streamVideo.duration;
    }
    if (streamState.pendingDirectSeek > 0) {
      const target = streamState.pendingDirectSeek;
      streamState.pendingDirectSeek = 0;
      if (Number.isFinite(els.streamVideo.duration) && target < els.streamVideo.duration - 2) {
        els.streamVideo.currentTime = target;
      }
    }
    updateStreamSeekUi();
  });

  els.streamVideo.addEventListener("timeupdate", function () {
    updateStreamSeekUi();
    if (!streamState.entry) return;
    const cur = currentStreamPos();
    if (Math.abs(cur - streamState.lastSavedSec) >= 3) {
      streamState.lastSavedSec = cur;
      saveVideoPosition(streamState.entry.path, cur, streamState.duration);
    }
  });

  els.streamVideo.addEventListener("canplay", function () {
    if (streamState.entry && streamState.wantAutoplay && els.streamVideo.paused) {
      els.streamVideo.play().catch(function () {});
    }
  });
  els.streamVideo.addEventListener("playing", function () {
    if (streamState.entry) streamState.lastWorkingQuality = streamState.quality;
  });
  els.streamVideo.addEventListener("pause", function () {
    if (streamState.switchingSrc || !streamState.entry) return;
    if (!els.streamVideo.seeking && els.streamVideo.readyState >= 2) streamState.wantAutoplay = false;
    saveVideoPosition(streamState.entry.path, currentStreamPos(), streamState.duration);
  });
  els.streamVideo.addEventListener("ended", function () {
    streamState.wantAutoplay = false;
    if (!streamState.entry) return;
    saveVideoPosition(streamState.entry.path, streamState.duration || currentStreamPos(), streamState.duration);
    if (els.streamAutoNextToggle && els.streamAutoNextToggle.checked) {
      const list = getStreamPlaylist();
      const idx = list.findIndex(function (item) { return item.path === streamState.entry.path; });
      if (idx >= 0 && idx < list.length - 1) openVideoStream(list[idx + 1]);
    }
  });

  els.streamVideo.addEventListener("loadeddata", function () {
    if (!streamState.entry) return;
    if (streamState.wantAutoplay && els.streamVideo.paused) els.streamVideo.play().catch(function () {});
    if (
      els.streamVideo.videoWidth === 0 &&
      els.streamVideo.videoHeight === 0 &&
      streamState.quality === "original" &&
      !streamState.fallbackTried &&
      streamState.info &&
      streamState.info.ffmpeg_available
    ) {
      streamState.fallbackTried = true;
      els.streamQualitySelect.value = "compat";
      showToast("Switching to Compat stream...", "ok");
      startStreamPlayback("compat", currentStreamPos(), true);
    }
  });

  els.streamVideo.addEventListener("error", function () {
    if (streamState.switchingSrc || !streamState.entry) return;
    if (streamState.quality === "original" && !streamState.fallbackTried && streamState.info && streamState.info.ffmpeg_available) {
      streamState.fallbackTried = true;
      els.streamQualitySelect.value = "compat";
      showToast("Switching to Compat stream for your browser...", "ok");
      startStreamPlayback("compat", currentStreamPos(), true);
      return;
    }
    if (streamState.quality !== "original") {
      const targetFallback =
        streamState.lastWorkingQuality && streamState.lastWorkingQuality !== streamState.quality
          ? streamState.lastWorkingQuality
          : streamState.info && streamState.info.native_streamable
            ? "original"
            : null;
      if (targetFallback) {
        const failedQuality = streamState.quality;
        els.streamQualitySelect.value = targetFallback;
        showToast("Could not switch to " + failedQuality + " — staying on " + targetFallback, "error");
        startStreamPlayback(targetFallback, currentStreamPos(), true);
      }
    }
  });

  // ------------------------------------------------------------------
  // Host Browser: Connected Devices (View Only)
  // ------------------------------------------------------------------

  function formatIdle(seconds) {
    if (!Number.isFinite(seconds) || seconds < 10) return "Active now";
    if (seconds < 60) return seconds + "s ago";
    if (seconds < 3600) return Math.floor(seconds / 60) + "m ago";
    return Math.floor(seconds / 3600) + "h ago";
  }

  function updateOnlineBadge(count) {
    if (!els.btnAdminSessions || !Number.isFinite(count)) return;
    els.btnAdminSessions.textContent = "Online (" + count + ")";
  }

  async function refreshSessionsModal() {
    const data = await apiJson("/api/admin/sessions");
    const list = data.sessions || [];
    updateOnlineBadge(data.count);
    els.sessionsSummary.textContent = data.count === 1 ? "1 device currently connected" : data.count + " devices currently connected";
    els.sessionsList.textContent = "";
    list.forEach(function (item) {
      const li = document.createElement("li");
      li.className = "session-row";
      const title = document.createElement("div");
      title.className = "session-title";
      const labelSpan = document.createElement("span");
      labelSpan.textContent = item.device_label || "Device";
      title.appendChild(labelSpan);
      if (item.is_current) {
        const badge = document.createElement("span");
        badge.className = "session-badge-self";
        badge.textContent = "This host";
        title.appendChild(badge);
      }
      const sub = document.createElement("div");
      sub.className = "file-sub";
      sub.textContent = item.username + " • IP " + item.client_ip + " • " + formatIdle(item.idle_seconds) + " • Signed in " + formatDate(item.created_at);
      li.appendChild(title);
      li.appendChild(sub);
      els.sessionsList.appendChild(li);
    });
  }

  function closeSessionsModal() { els.sessionsModal.classList.add("hidden"); }
  els.btnAdminSessions.addEventListener("click", async function () {
    els.sessionsModal.classList.remove("hidden");
    try { await refreshSessionsModal(); } catch (err) { showToast(err.message, "error"); }
  });
  els.sessionsCloseBtn.addEventListener("click", closeSessionsModal);
  els.sessionsRefreshBtn.addEventListener("click", function () {
    refreshSessionsModal().catch(function (err) { showToast(err.message, "error"); });
  });

  async function initAdminStatus() {
    try {
      const me = await apiJson("/api/me");
      if (me && me.is_admin) {
        els.btnAdminSessions.classList.remove("hidden");
        updateOnlineBadge(me.active_sessions || 1);
        window.setInterval(function () {
          apiJson("/api/me").then(function (latest) {
            if (latest && latest.is_admin) updateOnlineBadge(latest.active_sessions || 1);
          }).catch(function () {});
        }, 15000);
      }
    } catch (_err) {}
  }

  // Keyboard shortcuts
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && document.activeElement !== els.searchInput && document.activeElement.tagName !== "INPUT") {
      e.preventDefault();
      els.searchInput.focus();
      return;
    }
    if (e.key === "ArrowLeft" && !els.previewModal.classList.contains("hidden")) { stepPreview(-1); return; }
    if (e.key === "ArrowRight" && !els.previewModal.classList.contains("hidden")) { stepPreview(1); return; }
    if (e.key !== "Escape") return;
    closeMobileSidebar();
    if (!els.sessionsModal.classList.contains("hidden")) closeSessionsModal();
    if (!els.streamModal.classList.contains("hidden")) closeStreamModal();
    if (!els.previewModal.classList.contains("hidden")) closePreview();
    if (!els.inputModal.classList.contains("hidden")) closeInputModal();
    if (!els.moveModal.classList.contains("hidden")) {
      els.moveModal.classList.add("hidden");
      state.moveSource = null;
    }
  });

  function bindBackdropClose(modalEl, onClose) {
    modalEl.addEventListener("click", function (e) { if (e.target === modalEl) onClose(); });
  }
  bindBackdropClose(els.inputModal, closeInputModal);
  bindBackdropClose(els.moveModal, function () { els.moveModal.classList.add("hidden"); state.moveSource = null; });
  bindBackdropClose(els.previewModal, closePreview);
  bindBackdropClose(els.streamModal, closeStreamModal);
  bindBackdropClose(els.sessionsModal, closeSessionsModal);

  function bindHorizontalSwipe(el, onSwipeLeft, onSwipeRight) {
    let startX = 0;
    let startY = 0;
    el.addEventListener("touchstart", function (e) {
      if (e.touches.length !== 1) return;
      startX = e.touches[0].clientX;
      startY = e.touches[0].clientY;
    }, { passive: true });
    el.addEventListener("touchend", function (e) {
      if (e.changedTouches.length !== 1) return;
      const dx = e.changedTouches[0].clientX - startX;
      const dy = e.changedTouches[0].clientY - startY;
      if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.6) {
        if (dx < 0) onSwipeLeft(); else onSwipeRight();
      }
    }, { passive: true });
  }
  bindHorizontalSwipe(els.previewBody, function () { stepPreview(1); }, function () { stepPreview(-1); });

  // Event wiring
  els.btnRefresh.addEventListener("click", async function () {
    els.btnRefresh.disabled = true;
    els.btnRefresh.textContent = "Syncing...";
    try { await loadDirectory(state.currentPath); } finally {
      els.btnRefresh.disabled = false;
      els.btnRefresh.textContent = "Refresh";
    }
  });

  els.btnLogout.addEventListener("click", async function () {
    try { await apiJson("/api/logout", { method: "POST" }); } catch (_err) {}
    window.location.assign("/login");
  });

  els.btnNewFolder.addEventListener("click", openNewFolderModal);
  if (els.sidebarNewFolder) els.sidebarNewFolder.addEventListener("click", openNewFolderModal);
  if (els.dockNewFolder) els.dockNewFolder.addEventListener("click", openNewFolderModal);

  function goUpDirectory() { if (state.currentPath) loadDirectory(parentRelPath(state.currentPath)); }
  if (els.btnNavUp) els.btnNavUp.addEventListener("click", goUpDirectory);
  if (els.dockUpBtn) els.dockUpBtn.addEventListener("click", goUpDirectory);

  els.btnDownloadZip.addEventListener("click", function () {
    window.location.assign("/api/files/download-zip?path=" + encodeURIComponent(state.currentPath));
  });

  els.fileInput.addEventListener("change", function (e) {
    handleFilesUpload(e.target.files);
    els.fileInput.value = "";
  });
  if (els.audioInput) {
    els.audioInput.addEventListener("change", function (e) {
      handleFilesUpload(e.target.files);
      els.audioInput.value = "";
    });
  }

  els.searchInput.addEventListener("input", function (e) {
    state.search = e.target.value;
    if (els.btnClearSearch) els.btnClearSearch.classList.toggle("hidden", !state.search);
    if (state.deepSearch) {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(runDeepSearch, 220);
    } else {
      state.searchEntries = null;
      renderFiles();
    }
  });

  if (els.searchDeepToggle) {
    els.searchDeepToggle.addEventListener("change", function (e) {
      state.deepSearch = Boolean(e.target.checked);
      if (state.deepSearch && state.search.trim()) {
        runDeepSearch();
      } else {
        state.searchEntries = null;
        renderFiles();
      }
    });
  }

  if (els.btnClearSearch) {
    els.btnClearSearch.addEventListener("click", function () {
      state.search = "";
      state.searchEntries = null;
      els.searchInput.value = "";
      els.btnClearSearch.classList.add("hidden");
      els.searchInput.focus();
      renderFiles();
    });
  }

  function setFilterType(nextType) {
    state.filterType = nextType;
    syncFilterUi();
    renderFiles();
    closeMobileSidebar();
  }

  [els.btnFilterAll, els.sideAll].forEach(function (btn) {
    if (btn) btn.addEventListener("click", function () { setFilterType("all"); });
  });
  [els.btnVideosOnly, els.sideVideos, els.dockVideosOnly].forEach(function (btn) {
    if (btn) btn.addEventListener("click", function () { setFilterType(state.filterType === "videos" ? "all" : "videos"); });
  });
  [els.btnPhotosOnly, els.sidePhotos].forEach(function (btn) {
    if (btn) btn.addEventListener("click", function () { setFilterType(state.filterType === "photos" ? "all" : "photos"); });
  });
  [els.btnAudioOnly, els.sideAudio].forEach(function (btn) {
    if (btn) btn.addEventListener("click", function () { setFilterType(state.filterType === "audio" ? "all" : "audio"); });
  });
  [els.btnFilesOnly, els.sideFiles].forEach(function (btn) {
    if (btn) btn.addEventListener("click", function () { setFilterType(state.filterType === "files" ? "all" : "files"); });
  });

  document.addEventListener("click", function (e) {
    if (!e.target.closest(".card-menu-wrap")) closeAllCardMenus();
  });

  if (els.btnViewToggle) {
    els.btnViewToggle.addEventListener("click", function () {
      state.viewMode = state.viewMode === "grid" ? "list" : "grid";
      try { window.localStorage.setItem("pv_view_mode", state.viewMode); } catch (_err) {}
      applyViewMode();
    });
  }

  els.sortSelect.addEventListener("change", function (e) {
    state.sort = e.target.value;
    renderFiles();
  });

  els.dropzone.addEventListener("click", function () { els.fileInput.click(); });
  els.dropzone.addEventListener("keydown", function (e) {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); els.fileInput.click(); }
  });
  els.btnClearUploads.addEventListener("click", function () {
    Array.from(els.uploadList.children).forEach(function (child) {
      if (child.dataset.finished === "1") child.remove();
    });
    if (els.uploadList.children.length === 0) els.uploadQueue.classList.add("hidden");
  });

  ["dragenter", "dragover"].forEach(function (evtName) {
    els.dropzone.addEventListener(evtName, function (e) { e.preventDefault(); els.dropzone.classList.add("drag-over"); });
  });
  ["dragleave", "drop"].forEach(function (evtName) {
    els.dropzone.addEventListener(evtName, function (e) { e.preventDefault(); els.dropzone.classList.remove("drag-over"); });
  });
  els.dropzone.addEventListener("drop", function (e) {
    if (e.dataTransfer && e.dataTransfer.files) handleFilesUpload(e.dataTransfer.files);
  });

  applyViewMode();
  syncFilterUi();
  initAdminStatus();
  loadDirectory("");
})();
