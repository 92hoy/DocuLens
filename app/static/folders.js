/* Modular sidebar tab & local folder incremental sync UI controller. */
(() => {
  "use strict";

  const tabBtnUpload = document.getElementById("tab-btn-upload");
  const tabBtnFolders = document.getElementById("tab-btn-folders");
  const panelUpload = document.getElementById("tab-panel-upload");
  const panelFolders = document.getElementById("tab-panel-folders");
  const form = document.getElementById("folder-add-form");
  const input = document.getElementById("folder-path-input");
  const rootsLabel = document.getElementById("folder-allowed-roots");
  const listEl = document.getElementById("folder-list");

  if (!tabBtnUpload || !tabBtnFolders || !form) return;

  const ACTIVE_TAB_CLS =
    "px-2 py-1.5 rounded-lg text-[11px] font-semibold bg-white dark:bg-[#1E293B] text-indigo-600 dark:text-indigo-300 shadow-sm transition-all";
  const INACTIVE_TAB_CLS =
    "px-2 py-1.5 rounded-lg text-[11px] font-medium text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 transition-all";

  function notify(msg, variant = "info") {
    window.DocuLensApp?.showToast(msg, variant);
  }

  function switchTab(target, focusTab = false) {
    const isFolders = target === "folders";
    panelUpload.hidden = isFolders;
    panelFolders.hidden = !isFolders;
    tabBtnUpload.className = isFolders ? INACTIVE_TAB_CLS : ACTIVE_TAB_CLS;
    tabBtnFolders.className = isFolders ? ACTIVE_TAB_CLS : INACTIVE_TAB_CLS;
    tabBtnUpload.setAttribute("aria-selected", String(!isFolders));
    tabBtnFolders.setAttribute("aria-selected", String(isFolders));
    if (isFolders) {
      loadFolders();
      if (focusTab) tabBtnFolders.focus();
    } else if (focusTab) {
      tabBtnUpload.focus();
    }
  }

  function renderFolders(folders) {
    if (!folders.length) {
      const li = document.createElement("li");
      li.className = "text-[11px] text-slate-400 dark:text-slate-500 py-2 text-center";
      li.textContent = "연결된 내 컴퓨터 폴더가 없습니다.";
      listEl.replaceChildren(li);
      return;
    }

    const frag = document.createDocumentFragment();
    folders.forEach((folder) => {
      const li = document.createElement("li");
      li.className =
        "rounded-lg border border-[#E2E8F0] dark:border-[#334155] bg-slate-50/70 dark:bg-[#1E293B]/50 px-2.5 py-2";

      const top = document.createElement("div");
      top.className = "flex items-center justify-between gap-2";

      const name = document.createElement("span");
      name.className = "text-[11px] font-semibold text-slate-800 dark:text-slate-100 truncate";
      name.textContent = folder.display_name;
      name.title = folder.folder_path;

      const btns = document.createElement("div");
      btns.className = "flex items-center gap-1 shrink-0";

      const syncBtn = document.createElement("button");
      syncBtn.type = "button";
      syncBtn.className =
        "px-1.5 py-0.5 rounded text-[11px] font-semibold text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-950/60";
      syncBtn.textContent = "↻";
      syncBtn.title = "변경 파일 다시 가져오기";
      syncBtn.setAttribute("aria-label", `${folder.display_name} 다시 동기화`);
      syncBtn.addEventListener("click", () => resyncFolder(folder.id));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className =
        "px-1.5 py-0.5 rounded text-[11px] text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40";
      delBtn.textContent = "✕";
      delBtn.title = "폴더 연결 해제";
      delBtn.setAttribute("aria-label", `${folder.display_name} 연결 해제`);
      delBtn.addEventListener("click", () => deleteFolder(folder.id, folder.display_name));

      btns.append(syncBtn, delBtn);
      top.append(name, btns);

      const meta = document.createElement("div");
      meta.className = "mt-1 text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate";
      meta.textContent = `${folder.file_count}파일 · +${folder.last_added} / ~${folder.last_updated} / -${folder.last_removed}`;

      li.append(top, meta);
      frag.appendChild(li);
    });
    listEl.replaceChildren(frag);
  }

  async function loadFolders() {
    try {
      const res = await fetch("/api/folders");
      if (!res.ok) return;
      const data = await res.json();
      if (rootsLabel) {
        const names = (data.allowed_roots || []).map((r) => r.split("/").slice(-1)[0] || r);
        rootsLabel.textContent = `안전 허용 폴더: ${names.join(", ") || "없음"}`;
        rootsLabel.title = (data.allowed_roots || []).join("\n");
      }
      renderFolders(data.folders || []);
    } catch (_) {
      // Non-blocking error.
    }
  }

  async function resyncFolder(folderId) {
    try {
      const res = await fetch(`/api/folders/${folderId}/sync`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "동기화 실패");
      notify(
        `동기화 완료: +${data.added} 추가 / ~${data.updated} 갱신 / -${data.removed} 삭제`,
        "success"
      );
      await Promise.all([loadFolders(), window.DocuLensApp?.refresh()]);
    } catch (err) {
      notify(err.message || "동기화 오류", "error");
    }
  }

  async function deleteFolder(folderId, label) {
    if (!window.confirm(`'${label}' 폴더 연결을 해제하고 가져온 문서를 제거할까요?`)) return;
    try {
      const res = await fetch(`/api/folders/${folderId}`, { method: "DELETE" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "연결 해제 실패");
      notify(data.message || "폴더 연결이 해제되었습니다.", "success");
      await Promise.all([loadFolders(), window.DocuLensApp?.refresh()]);
    } catch (err) {
      notify(err.message || "연결 해제 오류", "error");
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const pathVal = input.value.trim();
    if (!pathVal) {
      notify("연결할 폴더 경로를 입력해 주세요.", "info");
      return;
    }
    try {
      const res = await fetch("/api/folders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ folder_path: pathVal }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "폴더 연결 실패");
      input.value = "";
      notify(
        `폴더 연결 완료: +${data.added} 추가 / ~${data.updated} 갱신 / ${data.skipped} 유지`,
        "success"
      );
      await Promise.all([loadFolders(), window.DocuLensApp?.refresh()]);
    } catch (err) {
      notify(err.message || "폴더 연결 오류", "error");
    }
  });

  tabBtnUpload.addEventListener("click", () => switchTab("upload"));
  tabBtnFolders.addEventListener("click", () => switchTab("folders"));
  [tabBtnUpload, tabBtnFolders].forEach((tab) => {
    tab.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        switchTab(tab === tabBtnUpload ? "folders" : "upload", true);
      }
    });
  });
})();
