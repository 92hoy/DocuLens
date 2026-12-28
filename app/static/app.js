(() => {
  "use strict";

  const THEME_STORAGE_KEY = "doculens-theme";

  const state = {
    documents: [],
    selectedDocIds: new Set(),
    allDocsSelected: true,
    selectedFileType: "all",
    lastQuery: "",
    modalRawText: "",
    recommendedAlpha: 0.55,
  };

  const els = {
    themeToggle: document.getElementById("theme-toggle"),
    statDocs: document.getElementById("stat-docs"),
    statChunks: document.getElementById("stat-chunks"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    uploadProgressWrap: document.getElementById("upload-progress-wrap"),
    uploadProgressBar: document.getElementById("upload-progress-bar"),
    uploadProgressLabel: document.getElementById("upload-progress-label"),
    toggleSelectAll: document.getElementById("toggle-select-all"),
    documentList: document.getElementById("document-list"),
    filterIndicator: document.getElementById("filter-indicator"),
    searchForm: document.getElementById("search-form"),
    searchInput: document.getElementById("search-input"),
    settingsTrigger: document.getElementById("settings-trigger"),
    settingsPopover: document.getElementById("settings-popover"),
    settingsClose: document.getElementById("settings-close"),
    settingTopK: document.getElementById("setting-topk"),
    settingTopKLabel: document.getElementById("setting-topk-label"),
    settingAlpha: document.getElementById("setting-alpha"),
    settingAlphaValue: document.getElementById("setting-alpha-value"),
    weightBm25Label: document.getElementById("weight-bm25-label"),
    weightTfidfLabel: document.getElementById("weight-tfidf-label"),
    settingFeedbackRerank: document.getElementById("setting-feedback-rerank"),
    fbStatsCount: document.getElementById("fb-stats-count"),
    fbStatsAlpha: document.getElementById("fb-stats-alpha"),
    applyRecommendedAlpha: document.getElementById("apply-recommended-alpha"),
    recentSearchesWrap: document.getElementById("recent-searches-wrap"),
    recentSearchesList: document.getElementById("recent-searches-list"),
    loadingSkeleton: document.getElementById("loading-skeleton"),
    welcomeState: document.getElementById("welcome-state"),
    emptyState: document.getElementById("empty-state"),
    emptyStateMessage: document.getElementById("empty-state-message"),
    resultsSection: document.getElementById("results-section"),
    resultsMeta: document.getElementById("results-meta"),
    resultsParams: document.getElementById("results-params"),
    summaryEngineBadge: document.getElementById("summary-engine-badge"),
    summaryContent: document.getElementById("summary-content"),
    sourceCards: document.getElementById("source-cards"),
    modal: document.getElementById("document-modal"),
    modalFileBadge: document.getElementById("modal-file-badge"),
    modalTitle: document.getElementById("modal-title"),
    modalMeta: document.getElementById("modal-meta"),
    modalCopy: document.getElementById("modal-copy"),
    modalClose: document.getElementById("modal-close"),
    modalBody: document.getElementById("modal-body"),
    toastContainer: document.getElementById("toast-container"),
    quickstartBanner: document.getElementById("quickstart-banner"),
    quickstartDismiss: document.getElementById("quickstart-dismiss"),
    sidebarEngineDot: document.getElementById("sidebar-engine-dot"),
    sidebarEngineStatus: document.getElementById("sidebar-engine-status"),
    loadingStatusText: document.getElementById("loading-status-text"),
    navSearch: document.getElementById("nav-search"),
    navSettings: document.getElementById("nav-settings"),
    topbarEnginePill: document.getElementById("topbar-engine-pill"),
    topbarEngineDot: document.getElementById("topbar-engine-dot"),
    topbarEngineLabel: document.getElementById("topbar-engine-label"),
    viewSearch: document.getElementById("view-search"),
    viewSettings: document.getElementById("view-settings"),
    settingsForm: document.getElementById("settings-summarizer-form"),
    providerCardExtractive: document.getElementById("provider-card-extractive"),
    providerCardOllama: document.getElementById("provider-card-ollama"),
    settingsOllamaFields: document.getElementById("settings-ollama-fields"),
    settingsOllamaUrl: document.getElementById("settings-ollama-url"),
    settingsOllamaModel: document.getElementById("settings-ollama-model"),
    settingsOllamaTimeout: document.getElementById("settings-ollama-timeout"),
    settingsSaveBtn: document.getElementById("settings-save-summarizer"),
    settingsStatusBadge: document.getElementById("settings-ollama-status"),
    settingsStatDocs: document.getElementById("settings-stat-docs"),
    settingsStatChunks: document.getElementById("settings-stat-chunks"),
    settingsStatSearches: document.getElementById("settings-stat-searches"),
    settingsStatFeedback: document.getElementById("settings-stat-feedback"),
    settingsStatAlpha: document.getElementById("settings-stat-alpha"),
    settingsAllowedRoots: document.getElementById("settings-allowed-roots"),
    settingsLimitsText: document.getElementById("settings-limits-text"),
    footerNavSearch: document.getElementById("footer-nav-search"),
    footerNavSettings: document.getElementById("footer-nav-settings"),
    settingsBackSearch: document.getElementById("settings-back-search"),
  };

  const QUICKSTART_KEY = "doculens-quickstart-dismissed";

  // Slider left (0) = exact word (alpha 1.0), slider right (1) = context (alpha 0.0).
  function getCurrentAlpha() {
    const raw = Number(els.settingAlpha?.value ?? 0.45);
    return Number(Math.max(0, Math.min(1, 1 - raw)).toFixed(2));
  }

  // --- Theme Management ---
  function applyTheme(theme) {
    const isDark = theme === "dark";
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) {
      meta.content = isDark ? "dark" : "light";
    }
    document.documentElement.classList.toggle("dark", isDark);
  }

  function toggleTheme() {
    const next = document.documentElement.classList.contains("dark") ? "light" : "dark";
    applyTheme(next);
    window.DocuLensAnalytics?.refreshTheme();
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch (_) {
      // Ignore storage errors.
    }
  }

  window.addEventListener("storage", (event) => {
    if (event.key === THEME_STORAGE_KEY) {
      applyTheme(event.newValue === "dark" ? "dark" : "light");
    }
  });

  // --- Defense-in-depth Safe Highlight Renderer (ZERO raw innerHTML sinks) ---
  function renderHighlightedSnippet(container, htmlString) {
    const safeStr = String(htmlString || "");
    if ("setHTML" in Element.prototype) {
      try {
        container.setHTML(safeStr, {
          sanitizer: { elements: ["mark"], attributes: [] },
        });
        return;
      } catch (_) {
        // Fall through to strict DOMParser walker below.
      }
    }

    const parser = new DOMParser();
    const doc = parser.parseFromString(safeStr, "text/html");
    const fragment = document.createDocumentFragment();

    const walk = (node, target) => {
      node.childNodes.forEach((child) => {
        if (child.nodeType === Node.TEXT_NODE) {
          target.appendChild(document.createTextNode(child.textContent || ""));
        } else if (child.nodeType === Node.ELEMENT_NODE) {
          if (child.tagName.toLowerCase() === "mark") {
            const mark = document.createElement("mark");
            mark.textContent = child.textContent || "";
            target.appendChild(mark);
          } else {
            // Neutralize any unexpected element by preserving plain text only.
            target.appendChild(document.createTextNode(child.textContent || ""));
          }
        }
      });
    };

    walk(doc.body, fragment);
    container.replaceChildren(fragment);
  }

  // --- Toast Notifications ---
  function showToast(message, variant = "info") {
    const colors = {
      success: "bg-emerald-600 text-white border-emerald-500",
      error: "bg-rose-600 text-white border-rose-500",
      info: "bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-700 dark:border-slate-300",
    };
    const toast = document.createElement("div");
    toast.className = `pointer-events-auto rounded-xl border px-4 py-2.5 text-xs font-medium shadow-lg transition-all duration-200 ${colors[variant] || colors.info}`;
    toast.textContent = message;
    els.toastContainer.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(4px)";
      setTimeout(() => toast.remove(), 220);
    }, 3200);
  }

  // --- Utilities ---
  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  function badgeClassForType(fileType) {
    const ft = (fileType || "").toLowerCase();
    if (ft === "pdf") return "badge-base badge-pdf";
    if (ft === "docx") return "badge-base badge-docx";
    if (ft === "xlsx") return "badge-base badge-xlsx";
    if (ft === "md") return "badge-base badge-md";
    return "badge-base badge-txt";
  }

  // --- Popover Positioning & Fallback (Progressive Enhancement) ---
  function positionSettingsPopover() {
    const triggerRect = els.settingsTrigger.getBoundingClientRect();
    const popWidth = Math.min(320, window.innerWidth - 32);
    const left = Math.max(16, Math.min(triggerRect.right - popWidth, window.innerWidth - popWidth - 16));
    const top = Math.min(triggerRect.bottom + 10, window.innerHeight - 280);
    els.settingsPopover.style.left = `${left}px`;
    els.settingsPopover.style.top = `${top}px`;
  }

  function setupPopoverCompatibility() {
    const supportsNativeInvoker = "commandForElement" in HTMLButtonElement.prototype;
    const supportsNativePopover = Object.hasOwn(HTMLElement.prototype, "popover");

    if (supportsNativePopover) {
      els.settingsPopover.addEventListener("toggle", (event) => {
        if (event.newState === "open") {
          positionSettingsPopover();
        }
      });
    }

    // Only wire manual click toggles when native Invoker Commands or Popover are missing.
    if (!supportsNativeInvoker || !supportsNativePopover) {
      const toggleFallback = (forceOpen) => {
        if (supportsNativePopover) {
          const isOpen = els.settingsPopover.matches(":popover-open");
          const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : !isOpen;
          if (shouldOpen) {
            positionSettingsPopover();
            els.settingsPopover.showPopover();
          } else {
            els.settingsPopover.hidePopover();
          }
          return;
        }
        const isOpen = els.settingsPopover.classList.contains(":popover-open");
        const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : !isOpen;
        if (shouldOpen) {
          positionSettingsPopover();
          els.settingsPopover.classList.add(":popover-open");
        } else {
          els.settingsPopover.classList.remove(":popover-open");
        }
      };

      els.settingsTrigger.addEventListener("click", (e) => {
        e.preventDefault();
        toggleFallback();
      });
      els.settingsClose.addEventListener("click", (e) => {
        e.preventDefault();
        toggleFallback(false);
        els.settingsTrigger.focus();
      });
      document.addEventListener("click", (e) => {
        if (
          !supportsNativePopover &&
          els.settingsPopover.classList.contains(":popover-open") &&
          !els.settingsPopover.contains(e.target) &&
          !els.settingsTrigger.contains(e.target)
        ) {
          toggleFallback(false);
        }
      });
    }

    window.addEventListener("resize", () => {
      if (
        (supportsNativePopover && els.settingsPopover.matches(":popover-open")) ||
        els.settingsPopover.classList.contains(":popover-open")
      ) {
        positionSettingsPopover();
      }
    });
  }

  function updateSettingsLabels() {
    const topK = Number(els.settingTopK.value);
    const alpha = getCurrentAlpha();
    const bm25Pct = Math.round(alpha * 100);
    const tfidfPct = 100 - bm25Pct;
    els.settingTopKLabel.textContent = `${topK}개`;
    if (bm25Pct >= 65) {
      els.settingAlphaValue.textContent = "단어 우선";
    } else if (tfidfPct >= 65) {
      els.settingAlphaValue.textContent = "문맥 우선";
    } else {
      els.settingAlphaValue.textContent = "균형";
    }
    els.weightBm25Label.textContent = `정확한 단어 우선 ${bm25Pct}%`;
    els.weightTfidfLabel.textContent = `비슷한 문맥 우선 ${tfidfPct}%`;
  }

  // --- API Calls ---
  async function loadStats() {
    try {
      const res = await fetch("/api/stats");
      if (!res.ok) return;
      const data = await res.json();
      els.statDocs.textContent = String(data.total_documents ?? 0);
      els.statChunks.textContent = String(data.total_chunks ?? 0);
      renderRecentSearches(data.recent_searches || []);
    } catch (_) {
      // Non-blocking stat refresh failure.
    }
  }

  function renderRecentSearches(items) {
    if (!items.length) {
      els.recentSearchesWrap.classList.add("hidden");
      els.recentSearchesList.replaceChildren();
      return;
    }
    const frag = document.createDocumentFragment();
    items.slice(0, 6).forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "px-2.5 py-0.5 rounded-full text-[11px] bg-slate-100 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 hover:bg-indigo-50 hover:text-indigo-700 dark:hover:bg-indigo-950/60 dark:hover:text-indigo-300 transition-colors truncate max-w-[200px]";
      btn.textContent = item.query;
      btn.title = `${item.query} (${item.result_count}건)`;
      btn.addEventListener("click", () => {
        els.searchInput.value = item.query;
        runSearch(item.query);
      });
      frag.appendChild(btn);
    });
    els.recentSearchesList.replaceChildren(frag);
    els.recentSearchesWrap.classList.remove("hidden");
  }

  async function loadDocuments() {
    try {
      const res = await fetch("/api/documents");
      if (!res.ok) throw new Error("문서 목록 조회 실패");
      const data = await res.json();
      const previousIds = new Set(state.documents.map((d) => d.id));
      state.documents = data.documents || [];

      if (state.allDocsSelected) {
        state.selectedDocIds = new Set(state.documents.map((d) => d.id));
      } else {
        const nextSet = new Set();
        state.documents.forEach((doc) => {
          if (state.selectedDocIds.has(doc.id) || !previousIds.has(doc.id)) {
            nextSet.add(doc.id);
          }
        });
        state.selectedDocIds = nextSet;
        state.allDocsSelected =
          state.documents.length > 0 && state.selectedDocIds.size === state.documents.length;
      }

      renderDocumentList();
      updateFilterUI();
    } catch (err) {
      showToast(err.message || "문서 목록을 불러오지 못했습니다.", "error");
    }
  }

  function updateFilterUI() {
    const total = state.documents.length;
    const selected = state.selectedDocIds.size;
    els.toggleSelectAll.textContent = selected === total && total > 0 ? "전체 해제" : "전체 선택";
    if (total > 0 && selected < total) {
      els.filterIndicator.textContent = `선택 문서 ${selected}/${total}개만 검색`;
      els.filterIndicator.classList.remove("hidden");
    } else {
      els.filterIndicator.classList.add("hidden");
    }
  }

  function renderDocumentList() {
    if (!state.documents.length) {
      const li = document.createElement("li");
      li.className = "text-xs text-slate-400 dark:text-slate-500 py-6 text-center";
      li.textContent = "등록된 문서가 없습니다. 위 영역에서 파일을 업로드하세요.";
      els.documentList.replaceChildren(li);
      return;
    }

    const frag = document.createDocumentFragment();
    state.documents.forEach((doc) => {
      const li = document.createElement("li");
      li.className =
        "group rounded-xl border border-[#E2E8F0] dark:border-[#334155] bg-slate-50/50 dark:bg-[#1E293B]/40 hover:border-indigo-300 dark:hover:border-indigo-700/70 px-3 py-2.5 transition-colors";

      const row = document.createElement("div");
      row.className = "flex items-start gap-2.5";

      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = state.selectedDocIds.has(doc.id);
      checkbox.className =
        "mt-1 h-3.5 w-3.5 rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500 cursor-pointer shrink-0";
      checkbox.setAttribute("aria-label", `${doc.filename} 검색 포함`);
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) {
          state.selectedDocIds.add(doc.id);
        } else {
          state.selectedDocIds.delete(doc.id);
        }
        state.allDocsSelected = state.selectedDocIds.size === state.documents.length;
        updateFilterUI();
      });

      const info = document.createElement("div");
      info.className = "flex-1 min-w-0";

      const nameRow = document.createElement("div");
      nameRow.className = "flex items-center gap-1.5";

      const badge = document.createElement("span");
      badge.className = `${badgeClassForType(doc.file_type)} shrink-0`;
      badge.textContent = doc.file_type;

      const nameBtn = document.createElement("button");
      nameBtn.type = "button";
      nameBtn.className =
        "text-xs font-semibold text-slate-800 dark:text-slate-100 hover:text-indigo-600 dark:hover:text-indigo-400 truncate text-left";
      nameBtn.textContent = doc.filename;
      nameBtn.title = doc.filename;
      nameBtn.addEventListener("click", () => openDocumentModal(doc.id));

      nameRow.append(badge, nameBtn);

      const meta = document.createElement("div");
      meta.className = "text-[11px] text-slate-500 dark:text-slate-400 mt-1 flex items-center flex-wrap gap-1.5 font-mono";
      meta.textContent = `${doc.page_count}p · ${doc.chunk_count}조각 · ${formatBytes(doc.file_size)}`;

      info.append(nameRow, meta);

      if ((doc.file_type || "").toLowerCase() === "xlsx") {
        const analyticsRow = document.createElement("div");
        analyticsRow.className = "mt-1.5 inline-flex items-center gap-1.5";

        const analyticsBtn = document.createElement("button");
        analyticsBtn.type = "button";
        analyticsBtn.className =
          "inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950/60 dark:text-emerald-300 dark:hover:bg-emerald-900/60 border border-emerald-200/80 dark:border-emerald-800/70 transition-colors";
        analyticsBtn.textContent = "📊 지표 보기";
        analyticsBtn.addEventListener("click", () => {
          window.DocuLensAnalytics?.open(doc.id, showToast);
        });
        analyticsRow.appendChild(analyticsBtn);

        const tip = window.DocuLensTooltips?.createToggletip(
          "엑셀 파일의 시트별 합계·평균·분포를 자동으로 계산해 차트로 보여줍니다.",
          "엑셀 지표 보기"
        );
        if (tip) analyticsRow.appendChild(tip);

        info.appendChild(analyticsRow);
      }

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className =
        "p-1 rounded-md text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 opacity-70 sm:opacity-0 sm:group-hover:opacity-100 focus:opacity-100 transition-all shrink-0";
      delBtn.title = `${doc.filename} 삭제`;
      delBtn.setAttribute("aria-label", `${doc.filename} 삭제`);
      const svgNS = "http://www.w3.org/2000/svg";
      const icon = document.createElementNS(svgNS, "svg");
      icon.setAttribute("class", "w-3.5 h-3.5");
      icon.setAttribute("viewBox", "0 0 24 24");
      icon.setAttribute("fill", "none");
      icon.setAttribute("stroke", "currentColor");
      icon.setAttribute("stroke-width", "2");
      icon.setAttribute("stroke-linecap", "round");
      icon.setAttribute("stroke-linejoin", "round");
      const p1 = document.createElementNS(svgNS, "polyline");
      p1.setAttribute("points", "3 6 5 6 21 6");
      const p2 = document.createElementNS(svgNS, "path");
      p2.setAttribute("d", "M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6");
      const p3 = document.createElementNS(svgNS, "path");
      p3.setAttribute("d", "M10 11v6M14 11v6");
      icon.append(p1, p2, p3);
      delBtn.appendChild(icon);
      delBtn.addEventListener("click", () => deleteDocument(doc.id, doc.filename));

      row.append(checkbox, info, delBtn);
      li.appendChild(row);
      frag.appendChild(li);
    });

    els.documentList.replaceChildren(frag);
  }

  async function uploadFiles(fileList) {
    if (!fileList || !fileList.length) return;
    const formData = new FormData();
    Array.from(fileList).forEach((file) => formData.append("files", file));

    els.uploadProgressWrap.classList.remove("hidden");
    els.uploadProgressBar.style.width = "35%";
    els.uploadProgressLabel.textContent = `${fileList.length}개 파일 파싱 및 인덱싱 중...`;

    try {
      const res = await fetch("/api/documents/upload", {
        method: "POST",
        body: formData,
      });
      els.uploadProgressBar.style.width = "90%";
      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || "업로드에 실패했습니다.");
      }

      els.uploadProgressBar.style.width = "100%";
      showToast(`${data.total_uploaded}개 문서가 인덱싱되었습니다.`, "success");
      if (data.errors && data.errors.length) {
        showToast(`일부 파일 제외: ${data.errors.map((e) => `${e.filename} (${e.reason})`).join(", ")}`, "info");
      }

      await Promise.all([loadDocuments(), loadStats()]);
    } catch (err) {
      showToast(err.message || "업로드 처리 중 오류가 발생했습니다.", "error");
    } finally {
      els.fileInput.value = "";
      setTimeout(() => {
        els.uploadProgressWrap.classList.add("hidden");
        els.uploadProgressBar.style.width = "0%";
      }, 450);
    }
  }

  async function deleteDocument(docId, filename) {
    const confirmed = window.confirm(`'${filename}' 문서를 지식 베이스에서 삭제하시겠습니까?`);
    if (!confirmed) return;

    try {
      const res = await fetch(`/api/documents/${docId}`, { method: "DELETE" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "삭제 실패");

      state.selectedDocIds.delete(docId);
      showToast(`'${filename}' 문서가 삭제되었습니다.`, "success");
      await Promise.all([loadDocuments(), loadStats()]);

      if (state.lastQuery) {
        runSearch(state.lastQuery);
      }
    } catch (err) {
      showToast(err.message || "문서 삭제 중 오류가 발생했습니다.", "error");
    }
  }

  async function openDocumentModal(docId) {
    try {
      const res = await fetch(`/api/documents/${docId}`);
      const doc = await res.json();
      if (!res.ok) throw new Error(doc.detail || "문서를 불러올 수 없습니다.");

      state.modalRawText = doc.raw_text || "";
      els.modalFileBadge.className = `${badgeClassForType(doc.file_type)} shrink-0`;
      els.modalFileBadge.textContent = doc.file_type;
      els.modalTitle.textContent = doc.filename;
      els.modalMeta.textContent = `${doc.page_count} page(s) · ${doc.chunk_count} chunks · ${formatBytes(doc.file_size)}`;
      els.modalBody.textContent = doc.raw_text || "";

      if (typeof els.modal.showModal === "function") {
        els.modal.showModal();
      } else {
        els.modal.setAttribute("open", "");
      }
    } catch (err) {
      showToast(err.message || "원문 조회에 실패했습니다.", "error");
    }
  }

  function closeDocumentModal() {
    if (typeof els.modal.close === "function" && els.modal.open) {
      els.modal.close();
    } else {
      els.modal.removeAttribute("open");
    }
  }

  function setSearchView(view) {
    els.loadingSkeleton.classList.toggle("hidden", view !== "loading");
    els.welcomeState.classList.toggle("hidden", view !== "welcome");
    els.emptyState.classList.toggle("hidden", view !== "empty");
    els.resultsSection.classList.toggle("hidden", view !== "results");
  }

  async function runSearch(rawQuery) {
    const query = (rawQuery ?? els.searchInput.value).trim();
    if (!query) {
      showToast("검색할 질문이나 키워드를 입력해 주세요.", "info");
      els.searchInput.focus();
      return;
    }

    state.lastQuery = query;
    const topK = Number(els.settingTopK.value) || 5;
    const alpha = getCurrentAlpha();
    const useFilter =
      state.documents.length > 0 && state.selectedDocIds.size < state.documents.length;
    const documentIds = useFilter ? Array.from(state.selectedDocIds) : null;

    if (useFilter && documentIds.length === 0) {
      showToast("검색할 문서를 좌측 목록에서 1개 이상 선택해 주세요.", "info");
      return;
    }

    const fileTypes =
      state.selectedFileType && state.selectedFileType !== "all"
        ? [state.selectedFileType]
        : null;

    setSearchView("loading");

    try {
      const res = await fetch("/api/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query,
          top_k: topK,
          alpha,
          document_ids: documentIds,
          file_types: fileTypes,
          use_feedback_rerank: els.settingFeedbackRerank ? els.settingFeedbackRerank.checked : true,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "검색 요청에 실패했습니다.");
      }

      if (!data.results || data.results.length === 0) {
        els.emptyStateMessage.textContent =
          data.summary?.text || "다른 단어로 검색하거나 우측 설정에서 검색 방식을 조절해 보세요.";
        setSearchView("empty");
      } else {
        renderSearchResults(data);
        setSearchView("results");
      }

      loadStats();
    } catch (err) {
      setSearchView("empty");
      els.emptyStateMessage.textContent = err.message || "검색 중 오류가 발생했습니다.";
      showToast(err.message || "검색에 실패했습니다.", "error");
    }
  }

  function jumpToSourceCard(rank) {
    const card = document.getElementById(`source-card-${rank}`);
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.classList.remove("card-focus-pulse");
    // Trigger reflow to restart animation on repeated clicks.
    void card.offsetWidth;
    card.classList.add("card-focus-pulse");
  }

  function formatEngineBadge(engineName) {
    const raw = String(engineName || "").trim();
    if (raw.startsWith("ollama:")) {
      const model = raw.slice("ollama:".length) || "local";
      return {
        label: `로컬 LLM · ${model}`,
        cls: "summary-engine-badge summary-badge-ollama",
        title: `로컬 Ollama(${model}) 근거 검증 요약이 적용되었습니다.`,
      };
    }
    if (raw.startsWith("extractive-fallback(")) {
      return {
        label: "추출 요약 · 자동 폴백",
        cls: "summary-engine-badge summary-badge-fallback",
        title: `로컬 LLM 응답 검증/연결 실패로 추출 요약으로 자동 전환했습니다 (${raw}).`,
      };
    }
    return {
      label: "추출 요약",
      cls: "summary-engine-badge summary-badge-extractive",
      title: "검색된 문서 조각에서 핵심 문장을 추출해 요약했습니다.",
    };
  }

  function renderSearchResults(data) {
    const wordPct = Math.round(data.alpha * 100);
    const ctxPct = 100 - wordPct;
    els.resultsMeta.textContent = `검색 결과 ${data.total_hits}건 · ${data.latency_ms.toFixed(1)}ms`;
    els.resultsParams.textContent = `단어 ${wordPct}% · 문맥 ${ctxPct}% · 최대 ${data.top_k}개`;
    const badgeInfo = formatEngineBadge(data.summary?.engine);
    els.summaryEngineBadge.textContent = badgeInfo.label;
    els.summaryEngineBadge.className = badgeInfo.cls;
    els.summaryEngineBadge.title = badgeInfo.title;

    // Render grounded summary sentences with clickable [N] citations.
    const summaryFrag = document.createDocumentFragment();
    const sentences = data.summary?.sentences || [];
    if (sentences.length) {
      const p = document.createElement("p");
      p.className = "leading-7";
      sentences.forEach((sent, idx) => {
        if (idx > 0) p.appendChild(document.createTextNode(" "));
        p.appendChild(document.createTextNode(sent.text + " "));
        (sent.citations || []).forEach((rank) => {
          const badge = document.createElement("button");
          badge.type = "button";
          badge.className =
            "inline-flex items-center justify-center align-baseline px-1.5 py-0.5 mx-0.5 rounded-md text-[11px] font-mono font-semibold bg-indigo-100 hover:bg-indigo-600 text-indigo-700 hover:text-white dark:bg-indigo-900/70 dark:hover:bg-indigo-500 dark:text-indigo-200 transition-colors cursor-pointer";
          badge.textContent = `[${rank}]`;
          badge.title = `출처 #${rank} 카드로 이동`;
          badge.addEventListener("click", () => jumpToSourceCard(rank));
          p.appendChild(badge);
        });
      });
      summaryFrag.appendChild(p);
    } else {
      const p = document.createElement("p");
      p.textContent = data.summary?.text || "";
      summaryFrag.appendChild(p);
    }
    els.summaryContent.replaceChildren(summaryFrag);

    // Render source highlight cards.
    const cardsFrag = document.createDocumentFragment();
    data.results.forEach((item) => {
      const card = document.createElement("article");
      card.id = `source-card-${item.rank}`;
      card.className =
        "rounded-2xl border border-[#E2E8F0] dark:border-[#334155] bg-white dark:bg-[#111827] p-5 shadow-sm transition-colors";

      // Header row
      const header = document.createElement("div");
      header.className = "flex flex-wrap items-start justify-between gap-3 mb-3";

      const leftMeta = document.createElement("div");
      leftMeta.className = "flex items-center flex-wrap gap-2 min-w-0";

      const rankChip = document.createElement("span");
      rankChip.className =
        "inline-flex items-center justify-center px-2 py-0.5 rounded-md text-xs font-mono font-bold bg-slate-900 text-white dark:bg-indigo-500";
      rankChip.textContent = `[${item.rank}]`;

      const typeBadge = document.createElement("span");
      typeBadge.className = badgeClassForType(item.file_type);
      typeBadge.textContent = item.file_type;

      const docTitle = document.createElement("button");
      docTitle.type = "button";
      docTitle.className =
        "text-sm font-bold text-slate-900 dark:text-white hover:text-indigo-600 dark:hover:text-indigo-400 truncate max-w-[260px]";
      docTitle.textContent = item.filename;
      docTitle.title = item.filename;
      docTitle.addEventListener("click", () => openDocumentModal(item.document_id));

      leftMeta.append(rankChip, typeBadge, docTitle);

      if (item.page_number) {
        const pageChip = document.createElement("span");
        pageChip.className =
          "text-[11px] font-mono px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300";
        pageChip.textContent = `p.${item.page_number}`;
        leftMeta.appendChild(pageChip);
      }

      if (item.section_title) {
        const secChip = document.createElement("span");
        secChip.className =
          "text-[11px] font-medium px-2 py-0.5 rounded-md bg-indigo-50 dark:bg-indigo-950/50 text-indigo-700 dark:text-indigo-300 truncate max-w-[240px]";
        secChip.textContent = item.section_title;
        secChip.title = item.section_title;
        leftMeta.appendChild(secChip);
      }

      // Score progress bar
      const scoreWrap = document.createElement("div");
      scoreWrap.className = "flex items-center gap-2 shrink-0";
      scoreWrap.title = `BM25: ${(item.bm25_score * 100).toFixed(0)}% · TF-IDF: ${(item.tfidf_score * 100).toFixed(0)}%`;

      const barTrack = document.createElement("div");
      barTrack.className = "w-20 h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden";
      const barFill = document.createElement("div");
      barFill.className = "h-full rounded-full bg-indigo-600 dark:bg-indigo-400";
      barFill.style.width = `${Math.max(4, Math.min(100, item.score_percent))}%`;
      barTrack.appendChild(barFill);

      const scoreText = document.createElement("span");
      scoreText.className = "text-xs font-mono font-semibold text-indigo-700 dark:text-indigo-300 w-11 text-right";
      scoreText.textContent = `${item.score_percent.toFixed(0)}%`;

      scoreWrap.append(barTrack, scoreText);
      header.append(leftMeta, scoreWrap);

      // Highlighted snippet
      const snippet = document.createElement("div");
      snippet.className =
        "text-sm leading-relaxed text-slate-700 dark:text-slate-200 whitespace-pre-line break-words";
      renderHighlightedSnippet(snippet, item.highlighted_html);

      // Footer actions
      const actions = document.createElement("div");
      actions.className = "mt-4 pt-3 border-t border-[#E2E8F0] dark:border-[#334155] flex flex-wrap items-center justify-between gap-2";

      const actionLeft = document.createElement("div");
      actionLeft.className = "flex items-center gap-2";

      const hasContext = Boolean(item.prev_context || item.next_context);
      const contextBox = document.createElement("div");
      contextBox.className =
        "hidden mt-3 rounded-xl bg-slate-50 dark:bg-[#0F172A] border border-[#E2E8F0] dark:border-[#334155] p-3.5 space-y-2.5 text-xs text-slate-600 dark:text-slate-300";

      if (hasContext) {
        if (item.prev_context) {
          const prevBlock = document.createElement("div");
          const prevLabel = document.createElement("div");
          prevLabel.className = "text-[10px] font-mono uppercase text-slate-400 mb-0.5";
          prevLabel.textContent = "← 이전 문맥";
          const prevText = document.createElement("p");
          prevText.className = "whitespace-pre-line leading-relaxed";
          prevText.textContent = item.prev_context;
          prevBlock.append(prevLabel, prevText);
          contextBox.appendChild(prevBlock);
        }
        if (item.next_context) {
          const nextBlock = document.createElement("div");
          const nextLabel = document.createElement("div");
          nextLabel.className = "text-[10px] font-mono uppercase text-slate-400 mb-0.5";
          nextLabel.textContent = "다음 문맥 →";
          const nextText = document.createElement("p");
          nextText.className = "whitespace-pre-line leading-relaxed";
          nextText.textContent = item.next_context;
          nextBlock.append(nextLabel, nextText);
          contextBox.appendChild(nextBlock);
        }

        const ctxBtn = document.createElement("button");
        ctxBtn.type = "button";
        ctxBtn.className =
          "text-xs font-medium text-slate-600 dark:text-slate-300 hover:text-indigo-600 dark:hover:text-indigo-400 px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-indigo-50 dark:hover:bg-indigo-950/60 transition-colors";
        ctxBtn.textContent = "전후 문맥 펼치기";
        ctxBtn.setAttribute("aria-expanded", "false");
        ctxBtn.addEventListener("click", () => {
          const isHidden = contextBox.classList.toggle("hidden");
          ctxBtn.textContent = isHidden ? "전후 문맥 펼치기" : "전후 문맥 접기";
          ctxBtn.setAttribute("aria-expanded", String(!isHidden));
        });
        actionLeft.appendChild(ctxBtn);
      }

      const fullBtn = document.createElement("button");
      fullBtn.type = "button";
      fullBtn.className =
        "text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline px-1.5 py-1";
      fullBtn.textContent = "원문 전체 보기";
      fullBtn.addEventListener("click", () => openDocumentModal(item.document_id));
      actionLeft.appendChild(fullBtn);

      if ((item.file_type || "").toLowerCase() === "xlsx") {
        const cardAnalyticsBtn = document.createElement("button");
        cardAnalyticsBtn.type = "button";
        cardAnalyticsBtn.className =
          "text-xs font-semibold text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/60 hover:bg-emerald-100 dark:hover:bg-emerald-900/60 border border-emerald-200 dark:border-emerald-800 px-2.5 py-1 rounded-lg transition-colors";
        cardAnalyticsBtn.textContent = "📊 지표 보기";
        cardAnalyticsBtn.addEventListener("click", () => {
          window.DocuLensAnalytics?.open(item.document_id, showToast);
        });
        actionLeft.appendChild(cardAnalyticsBtn);

        const cardChartTip = window.DocuLensTooltips?.createToggletip(
          "엑셀 파일의 시트별 합계·평균·분포를 자동으로 계산해 차트로 보여줍니다.",
          "엑셀 지표 보기"
        );
        if (cardChartTip) actionLeft.appendChild(cardChartTip);
      }

      const rightWrap = document.createElement("div");
      rightWrap.className = "flex flex-wrap items-center gap-3";

      // Interactive 1-5 star feedback rating widget
      const ratingWrap = document.createElement("div");
      ratingWrap.className = "inline-flex items-center gap-0.5";
      ratingWrap.setAttribute("role", "group");
      ratingWrap.setAttribute("aria-label", `출처 #${item.rank} 관련도 별점 평가`);

      const statusBadge = document.createElement("span");
      statusBadge.className =
        "hidden ml-1.5 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300 border border-amber-200 dark:border-amber-800/70";
      statusBadge.textContent = "피드백 반영됨";

      const starButtons = [];
      for (let star = 1; star <= 5; star++) {
        const starBtn = document.createElement("button");
        starBtn.type = "button";
        starBtn.className = "star-btn text-sm px-0.5 cursor-pointer";
        starBtn.textContent = "★";
        starBtn.title = `${star}점 평가`;
        starBtn.setAttribute("aria-label", `${star}점`);
        starBtn.addEventListener("click", async () => {
          const ok = await submitFeedback(data.query, item, star);
          if (ok) {
            starButtons.forEach((b, idx) => {
              b.classList.toggle("star-active", idx < star);
            });
            statusBadge.classList.remove("hidden");
          }
        });
        starButtons.push(starBtn);
        ratingWrap.appendChild(starBtn);
      }
      const starTip = window.DocuLensTooltips?.createToggletip(
        "도움이 된 결과에 높은 별점을 주면 다음 비슷한 검색에서 더 정확한 문서가 위로 올라옵니다.",
        "별점 평가"
      );
      if (starTip) {
        starTip.classList.add("ml-1");
        ratingWrap.appendChild(starTip);
      }
      ratingWrap.appendChild(statusBadge);

      const scoreBreakdown = document.createElement("span");
      scoreBreakdown.className = "text-[11px] font-mono text-slate-400 dark:text-slate-500";
      const boostText =
        item.feedback_boost && Math.abs(item.feedback_boost) >= 0.001
          ? ` · 별점 ${item.feedback_boost > 0 ? "+" : ""}${(item.feedback_boost * 100).toFixed(0)}%`
          : "";
      scoreBreakdown.textContent = `결과 내 비교: 단어 ${(item.bm25_score * 100).toFixed(0)}% · 문맥 ${(item.tfidf_score * 100).toFixed(0)}%${boostText} · 조각 #${item.chunk_index}`;

      rightWrap.append(ratingWrap, scoreBreakdown);
      actions.append(actionLeft, rightWrap);
      card.append(header, snippet, contextBox, actions);
      cardsFrag.appendChild(card);
    });

    els.sourceCards.replaceChildren(cardsFrag);
  }

  // --- Event Binding ---
  function bindEvents() {
    els.themeToggle.addEventListener("click", toggleTheme);

    els.searchForm.addEventListener("submit", (e) => {
      e.preventDefault();
      runSearch();
    });

    document.querySelectorAll(".ext-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ext = btn.getAttribute("data-ext") || "all";
        state.selectedFileType = ext;
        document.querySelectorAll(".ext-chip").forEach((el) => {
          el.classList.toggle("ext-chip-active", el.getAttribute("data-ext") === ext);
        });
        if (state.lastQuery) {
          runSearch(state.lastQuery);
        }
      });
    });

    document.querySelectorAll(".sample-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.getAttribute("data-query") || "";
        els.searchInput.value = q;
        runSearch(q);
      });
    });

    els.settingTopK.addEventListener("change", updateSettingsLabels);
    els.settingAlpha.addEventListener("input", updateSettingsLabels);

    els.toggleSelectAll.addEventListener("click", () => {
      if (state.selectedDocIds.size === state.documents.length && state.documents.length > 0) {
        state.selectedDocIds.clear();
        state.allDocsSelected = false;
      } else {
        state.selectedDocIds = new Set(state.documents.map((d) => d.id));
        state.allDocsSelected = true;
      }
      renderDocumentList();
      updateFilterUI();
    });

    // Dropzone click & keyboard
    els.dropzone.addEventListener("click", () => els.fileInput.click());
    els.dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        els.fileInput.click();
      }
    });
    els.fileInput.addEventListener("change", () => uploadFiles(els.fileInput.files));

    ["dragenter", "dragover"].forEach((evtName) => {
      els.dropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        els.dropzone.classList.add("dropzone-active");
      });
    });
    ["dragleave", "drop"].forEach((evtName) => {
      els.dropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        els.dropzone.classList.remove("dropzone-active");
      });
    });
    els.dropzone.addEventListener("drop", (e) => {
      const files = e.dataTransfer?.files;
      if (files && files.length) {
        uploadFiles(files);
      }
    });

    // Native modal controls
    els.modalClose.addEventListener("click", closeDocumentModal);
    els.modal.addEventListener("click", (e) => {
      if (e.target === els.modal) closeDocumentModal();
    });
    els.modalCopy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(state.modalRawText);
        showToast("문서 원문을 클립보드에 복사했습니다.", "success");
      } catch (_) {
        showToast("클립보드 복사를 지원하지 않는 환경입니다.", "error");
      }
    });

    if (els.applyRecommendedAlpha) {
      els.applyRecommendedAlpha.addEventListener("click", () => {
        els.settingAlpha.value = String((1 - state.recommendedAlpha).toFixed(2));
        updateSettingsLabels();
        const wordPct = Math.round(state.recommendedAlpha * 100);
        showToast(`추천 검색 비율(단어 우선 ${wordPct}%)이 적용되었습니다.`, "success");
        if (state.lastQuery) {
          runSearch(state.lastQuery);
        }
      });
    }

    if (els.quickstartBanner && els.quickstartDismiss) {
      try {
        if (localStorage.getItem(QUICKSTART_KEY) === "1") {
          els.quickstartBanner.classList.add("hidden");
        }
      } catch (_) {
        // Ignore storage errors.
      }
      els.quickstartDismiss.addEventListener("click", () => {
        els.quickstartBanner.classList.add("hidden");
        try {
          localStorage.setItem(QUICKSTART_KEY, "1");
        } catch (_) {
          // Ignore storage errors.
        }
      });
    }

    // Global keyboard shortcuts ('/' or Cmd/Ctrl+K)
    document.addEventListener("keydown", (e) => {
      const tag = (document.activeElement?.tagName || "").toLowerCase();
      const isTyping = tag === "input" || tag === "textarea" || tag === "select";

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        els.searchInput.focus();
        els.searchInput.select();
        return;
      }
      if (e.key === "/" && !isTyping && !els.modal.open) {
        e.preventDefault();
        els.searchInput.focus();
      }
    });
  }

  async function loadFeedbackStats() {
    try {
      const res = await fetch("/api/feedback/stats");
      if (!res.ok) return;
      const stats = await res.json();
      state.recommendedAlpha = Number(stats.recommended_alpha ?? 0.55);
      if (els.fbStatsCount) {
        const avgLabel = stats.total_feedbacks ? ` (평균 ${stats.average_rating.toFixed(1)}★)` : "";
        els.fbStatsCount.textContent = `${stats.total_feedbacks}건${avgLabel}`;
      }
      if (els.fbStatsAlpha) {
        els.fbStatsAlpha.textContent = `${Math.round(state.recommendedAlpha * 100)}%`;
      }
    } catch (_) {
      // Non-blocking feedback stat refresh.
    }
  }

  async function submitFeedback(query, item, rating) {
    try {
      const res = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query,
          document_id: item.document_id,
          chunk_id: item.chunk_id,
          rating,
          bm25_score: item.bm25_score,
          tfidf_score: item.tfidf_score,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "피드백 저장 실패");
      const recPct = Math.round(Number(data.recommended_alpha ?? 0.55) * 100);
      showToast(`${rating}점 별점이 반영되었습니다. 추천 단어 비중 ${recPct}%`, "success");
      loadFeedbackStats();
      return true;
    } catch (err) {
      showToast(err.message || "피드백 저장 중 오류가 발생했습니다.", "error");
      return false;
    }
  }

  let selectedSettingsProvider = "extractive";

  function applyProviderSelectionUI(provider) {
    selectedSettingsProvider = provider === "ollama" ? "ollama" : "extractive";
    if (els.providerCardExtractive) {
      els.providerCardExtractive.classList.toggle("is-selected", selectedSettingsProvider === "extractive");
    }
    if (els.providerCardOllama) {
      els.providerCardOllama.classList.toggle("is-selected", selectedSettingsProvider === "ollama");
    }
    if (els.settingsOllamaFields) {
      els.settingsOllamaFields.classList.toggle("hidden", selectedSettingsProvider !== "ollama");
    }
  }

  function updateEngineIndicators(health) {
    const isOllama = health.llm_provider === "ollama";
    const model = String(health.summary_engine || "").replace(/^ollama:/, "") || "Ollama";
    const isOk = !isOllama || health.ollama_status === "ok";

    if (els.sidebarEngineDot) {
      els.sidebarEngineDot.className = `w-2 h-2 rounded-full ${isOk ? "engine-dot-ok" : "engine-dot-warn"}`;
    }
    if (els.sidebarEngineStatus) {
      els.sidebarEngineStatus.textContent = isOllama
        ? (isOk ? `로컬 LLM · ${model}` : "Ollama 연결 대기 (자동 폴백)")
        : "100% 로컬 엔진 · 추출 요약";
      els.sidebarEngineStatus.title = isOllama
        ? (isOk ? `로컬 Ollama(${model}) 연결됨` : "Ollama에 연결할 수 없어 추출 요약으로 자동 전환됩니다.")
        : "외부 API 없이 로컬에서 핵심 문장을 추출해 요약합니다.";
    }
    if (els.topbarEngineDot) {
      els.topbarEngineDot.className = `w-2 h-2 rounded-full ${isOk ? "engine-dot-ok" : "engine-dot-warn"}`;
    }
    if (els.topbarEnginePill) {
      els.topbarEnginePill.className = isOllama
        ? `topbar-engine-pill ${isOk ? "is-ollama" : "is-warn"}`
        : "topbar-engine-pill";
    }
    if (els.topbarEngineLabel) {
      els.topbarEngineLabel.textContent = isOllama
        ? (isOk ? `로컬 LLM · ${model}` : `Ollama 대기 (${model})`)
        : "추출 요약 엔진";
    }
    if (els.settingsStatusBadge) {
      if (!isOllama) {
        els.settingsStatusBadge.className = "summary-engine-badge summary-badge-extractive";
        els.settingsStatusBadge.textContent = "추출 요약 활성";
      } else if (isOk) {
        els.settingsStatusBadge.className = "summary-engine-badge summary-badge-ollama";
        els.settingsStatusBadge.textContent = `Ollama 연결됨 · ${model}`;
      } else {
        els.settingsStatusBadge.className = "summary-engine-badge summary-badge-fallback";
        els.settingsStatusBadge.textContent = `연결 실패 · 자동 폴백 대기`;
      }
    }
    if (els.loadingStatusText) {
      els.loadingStatusText.textContent =
        isOllama && isOk
          ? `문서를 검색하고 로컬 LLM(${model})으로 근거를 검증하는 중...`
          : "문서를 검색하고 근거를 정리하는 중...";
    }
  }

  async function loadHealth() {
    try {
      const res = await fetch("/api/health");
      if (!res.ok) return;
      const health = await res.json();
      updateEngineIndicators(health);
    } catch (_) {
      // Non-blocking health check refresh.
    }
  }

  async function loadSettingsView() {
    try {
      const [cfgRes, statsRes, fbRes] = await Promise.all([
        fetch("/api/settings"),
        fetch("/api/stats"),
        fetch("/api/feedback/stats"),
      ]);
      if (cfgRes.ok) {
        const cfg = await cfgRes.json();
        applyProviderSelectionUI(cfg.llm_provider);
        if (els.settingsOllamaUrl) els.settingsOllamaUrl.value = cfg.ollama_base_url || "http://localhost:11434";
        if (els.settingsOllamaModel) els.settingsOllamaModel.value = cfg.ollama_model || "qwen2.5:3b";
        if (els.settingsOllamaTimeout) els.settingsOllamaTimeout.value = String(cfg.ollama_timeout_seconds || 30);
        if (els.settingsAllowedRoots) {
          els.settingsAllowedRoots.textContent = (cfg.allowed_scan_roots || []).join(", ") || "-";
        }
        if (els.settingsLimitsText) {
          els.settingsLimitsText.textContent = `${cfg.max_file_size_mb}MB · 엑셀 ${cfg.max_xlsx_rows}행`;
        }
        updateEngineIndicators(cfg);
      }
      if (statsRes.ok) {
        const stats = await statsRes.json();
        if (els.settingsStatDocs) els.settingsStatDocs.textContent = `${stats.total_documents}건`;
        if (els.settingsStatChunks) els.settingsStatChunks.textContent = `${stats.total_chunks}개`;
        if (els.settingsStatSearches) els.settingsStatSearches.textContent = `${stats.total_searches}회`;
      }
      if (fbRes.ok) {
        const fb = await fbRes.json();
        if (els.settingsStatFeedback) {
          els.settingsStatFeedback.textContent = fb.total_feedbacks
            ? `${fb.total_feedbacks}건 (평균 ${fb.average_rating.toFixed(1)}★)`
            : "0건";
        }
        if (els.settingsStatAlpha) {
          els.settingsStatAlpha.textContent = `${Math.round(Number(fb.recommended_alpha ?? 0.55) * 100)}%`;
        }
      }
    } catch (_) {
      showToast("설정 정보를 불러오지 못했습니다.", "error");
    }
  }

  function switchView(target) {
    const showSettings = target === "settings";
    if (els.viewSearch) els.viewSearch.classList.toggle("hidden", showSettings);
    if (els.viewSettings) els.viewSettings.classList.toggle("hidden", !showSettings);

    if (els.navSearch) {
      els.navSearch.classList.toggle("is-active", !showSettings);
      if (!showSettings) els.navSearch.setAttribute("aria-current", "page");
      else els.navSearch.removeAttribute("aria-current");
    }
    if (els.navSettings) {
      els.navSettings.classList.toggle("is-active", showSettings);
      if (showSettings) els.navSettings.setAttribute("aria-current", "page");
      else els.navSettings.removeAttribute("aria-current");
    }
    if (showSettings) {
      loadSettingsView();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function bindNavigationAndSettings() {
    els.navSearch?.addEventListener("click", () => switchView("search"));
    els.navSettings?.addEventListener("click", () => switchView("settings"));
    els.topbarEnginePill?.addEventListener("click", () => switchView("settings"));
    els.footerNavSearch?.addEventListener("click", () => switchView("search"));
    els.footerNavSettings?.addEventListener("click", () => switchView("settings"));
    els.settingsBackSearch?.addEventListener("click", () => switchView("search"));

    els.providerCardExtractive?.addEventListener("click", () => applyProviderSelectionUI("extractive"));
    els.providerCardOllama?.addEventListener("click", () => applyProviderSelectionUI("ollama"));

    els.settingsForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (els.settingsSaveBtn) els.settingsSaveBtn.disabled = true;
      try {
        const body =
          selectedSettingsProvider === "ollama"
            ? {
                provider: "ollama",
                ollama_base_url: els.settingsOllamaUrl?.value.trim() || "http://localhost:11434",
                ollama_model: els.settingsOllamaModel?.value.trim() || "qwen2.5:3b",
                timeout_seconds: Number(els.settingsOllamaTimeout?.value || 30),
              }
            : { provider: "extractive" };

        const res = await fetch("/api/settings/summarizer", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "설정 적용에 실패했습니다.");
        updateEngineIndicators(data);

        if (data.llm_provider === "ollama") {
          showToast(
            data.ollama_status === "ok"
              ? `로컬 LLM(${data.ollama_model}) 연결 성공 및 적용 완료!`
              : `Ollama(${data.ollama_model}) 연결 실패 — 검색 시 추출 요약으로 자동 폴백됩니다.`,
            data.ollama_status === "ok" ? "success" : "info"
          );
        } else {
          showToast("추출 요약 엔진으로 전환되었습니다.", "success");
        }
      } catch (err) {
        showToast(err.message || "설정 저장 중 오류가 발생했습니다.", "error");
      } finally {
        if (els.settingsSaveBtn) els.settingsSaveBtn.disabled = false;
      }
    });
  }

  window.DocuLensApp = {
    refresh: () => Promise.all([loadDocuments(), loadStats(), loadHealth()]),
    switchView,
    showToast,
  };

  // --- Bootstrap ---
  updateSettingsLabels();
  setupPopoverCompatibility();
  bindEvents();
  bindNavigationAndSettings();
  loadDocuments();
  loadStats();
  loadFeedbackStats();
  loadHealth();
})();
