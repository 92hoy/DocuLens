/* Modular Excel analytics modal controller using Chart.js 4 with dark/light theme support. */
(() => {
  "use strict";

  const PALETTE = [
    "#4F46E5",
    "#10B981",
    "#0EA5E9",
    "#F59E0B",
    "#EC4899",
    "#8B5CF6",
    "#14B8A6",
    "#64748B",
  ];

  let chartInstances = [null, null];
  let currentPayload = null;
  let activeSheetIndex = 0;

  const modal = document.getElementById("analytics-modal");
  const titleEl = document.getElementById("analytics-title");
  const metaEl = document.getElementById("analytics-meta");
  const closeBtn = document.getElementById("analytics-close");
  const tabsEl = document.getElementById("analytics-tabs");
  const kpisEl = document.getElementById("analytics-kpis");
  const chartsGridEl = document.getElementById("analytics-charts-grid");
  const chartTitles = [
    document.getElementById("analytics-chart-1-title"),
    document.getElementById("analytics-chart-2-title"),
  ];
  const chartCanvases = [
    document.getElementById("analytics-chart-1"),
    document.getElementById("analytics-chart-2"),
  ];
  const statsWrapEl = document.getElementById("analytics-stats-wrap");
  const previewWrapEl = document.getElementById("analytics-preview-wrap");

  function destroyCharts() {
    chartInstances.forEach((inst, i) => {
      if (inst && typeof inst.destroy === "function") {
        inst.destroy();
      }
      chartInstances[i] = null;
    });
  }

  function formatNumber(value) {
    if (value === null || value === undefined || value === "") return "-";
    if (typeof value === "number") {
      return Number.isInteger(value)
        ? value.toLocaleString("ko-KR")
        : value.toLocaleString("ko-KR", { maximumFractionDigits: 2 });
    }
    return String(value);
  }

  function renderKpis(sheet) {
    const firstStat = sheet.numeric_stats && sheet.numeric_stats[0];
    const items = [
      { label: "총 행 수", value: `${sheet.total_rows.toLocaleString("ko-KR")}행` },
      { label: "총 열 수", value: `${sheet.total_columns}열` },
      { label: "결측률", value: `${sheet.missing_ratio}% (${sheet.missing_cells})` },
      firstStat
        ? { label: `${firstStat.column} 합계`, value: formatNumber(firstStat.sum) }
        : { label: "숫자 컬럼", value: `${(sheet.numeric_stats || []).length}개` },
    ];

    const frag = document.createDocumentFragment();
    items.forEach((item) => {
      const card = document.createElement("div");
      card.className =
        "rounded-xl border border-[#E2E8F0] dark:border-[#334155] bg-slate-50/70 dark:bg-[#1E293B]/60 px-3.5 py-2.5";
      const lbl = document.createElement("div");
      lbl.className = "text-[11px] font-medium text-slate-500 dark:text-slate-400 truncate";
      lbl.textContent = item.label;
      const val = document.createElement("div");
      val.className = "text-base font-bold font-mono text-slate-900 dark:text-white mt-0.5 truncate";
      val.textContent = item.value;
      card.append(lbl, val);
      frag.appendChild(card);
    });
    kpisEl.replaceChildren(frag);
  }

  function renderCharts(sheet) {
    destroyCharts();
    const charts = sheet.charts || [];
    if (!charts.length || typeof window.Chart === "undefined") {
      chartsGridEl.classList.add("hidden");
      return;
    }
    chartsGridEl.classList.remove("hidden");

    const isDark = document.documentElement.classList.contains("dark");
    const textColor = isDark ? "#CBD5E1" : "#334155";
    const gridColor = isDark ? "rgba(148, 163, 184, 0.16)" : "rgba(148, 163, 184, 0.25)";

    [0, 1].forEach((slot) => {
      const ds = charts[slot];
      const canvas = chartCanvases[slot];
      const titleNode = chartTitles[slot];
      if (!ds) {
        titleNode.textContent = "추가 차트 데이터 없음";
        canvas.classList.add("hidden");
        return;
      }
      canvas.classList.remove("hidden");
      titleNode.textContent = ds.title;

      const isDoughnut = ds.chart_type === "doughnut";
      const config = {
        type: ds.chart_type,
        data: {
          labels: ds.labels,
          datasets: [
            {
              label: ds.value_column,
              data: ds.values,
              backgroundColor: isDoughnut
                ? ds.labels.map((_, i) => PALETTE[i % PALETTE.length])
                : ds.chart_type === "line"
                ? "rgba(79, 70, 229, 0.16)"
                : "#4F46E5",
              borderColor: isDoughnut ? (isDark ? "#0F172A" : "#FFFFFF") : "#4F46E5",
              borderWidth: isDoughnut ? 2 : 2,
              fill: ds.chart_type === "line",
              tension: 0.32,
              borderRadius: ds.chart_type === "bar" ? 6 : 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: {
              display: isDoughnut,
              position: "bottom",
              labels: { color: textColor, boxWidth: 10, font: { size: 11 } },
            },
            tooltip: { enabled: true },
          },
          scales: isDoughnut
            ? {}
            : {
                x: {
                  ticks: { color: textColor, font: { size: 11 } },
                  grid: { color: gridColor },
                },
                y: {
                  beginAtZero: true,
                  ticks: { color: textColor, font: { size: 11 } },
                  grid: { color: gridColor },
                },
              },
        },
      };

      chartInstances[slot] = new window.Chart(canvas.getContext("2d"), config);
    });
  }

  function buildTable(headers, rows) {
    const table = document.createElement("table");
    table.className = "w-full text-xs text-left border-collapse";

    const thead = document.createElement("thead");
    thead.className = "bg-slate-100 dark:bg-[#1E293B] text-slate-600 dark:text-slate-300";
    const headTr = document.createElement("tr");
    headers.forEach((h) => {
      const th = document.createElement("th");
      th.className = "px-3 py-2 font-semibold border-b border-[#E2E8F0] dark:border-[#334155] whitespace-nowrap";
      th.textContent = h;
      headTr.appendChild(th);
    });
    thead.appendChild(headTr);

    const tbody = document.createElement("tbody");
    tbody.className = "divide-y divide-[#E2E8F0] dark:divide-[#334155]";
    rows.forEach((row) => {
      const tr = document.createElement("tr");
      tr.className = "hover:bg-slate-50 dark:hover:bg-slate-800/40";
      row.forEach((cell) => {
        const td = document.createElement("td");
        td.className = "px-3 py-2 font-mono whitespace-nowrap text-slate-700 dark:text-slate-200";
        td.textContent = formatNumber(cell);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    table.append(thead, tbody);
    return table;
  }

  function renderSheet(index) {
    if (!currentPayload || !currentPayload.sheets[index]) return;
    activeSheetIndex = index;
    const sheet = currentPayload.sheets[index];

    // Update tab active styles
    tabsEl.querySelectorAll("button").forEach((btn, idx) => {
      const isActive = idx === index;
      btn.className = isActive
        ? "px-3 py-2 text-xs font-semibold border-b-2 border-indigo-600 text-indigo-600 dark:border-indigo-400 dark:text-indigo-400 whitespace-nowrap"
        : "px-3 py-2 text-xs font-medium border-b-2 border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200 whitespace-nowrap";
    });

    renderKpis(sheet);
    renderCharts(sheet);

    if (sheet.numeric_stats && sheet.numeric_stats.length) {
      const statRows = sheet.numeric_stats.map((s) => [
        s.column,
        s.count,
        s.missing,
        s.sum,
        s.mean,
        s.median,
        s.min,
        s.max,
      ]);
      statsWrapEl.replaceChildren(
        buildTable(["컬럼명", "건수", "결측", "합계", "평균", "중앙값", "최소", "최대"], statRows)
      );
    } else {
      const empty = document.createElement("p");
      empty.className = "p-4 text-xs text-slate-500 dark:text-slate-400";
      empty.textContent = "자동 탐지된 숫자 컬럼이 없습니다.";
      statsWrapEl.replaceChildren(empty);
    }

    if (sheet.preview_rows && sheet.preview_rows.length) {
      previewWrapEl.replaceChildren(buildTable(sheet.columns, sheet.preview_rows));
    } else {
      const empty = document.createElement("p");
      empty.className = "p-4 text-xs text-slate-500 dark:text-slate-400";
      empty.textContent = "표시할 미리보기 행이 없습니다.";
      previewWrapEl.replaceChildren(empty);
    }
  }

  function closeModal() {
    destroyCharts();
    if (typeof modal.close === "function" && modal.open) {
      modal.close();
    } else {
      modal.removeAttribute("open");
    }
  }

  async function openAnalyticsModal(docId, notifyError) {
    try {
      const res = await fetch(`/api/documents/${docId}/analytics`);
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.detail || "엑셀 지표를 불러오지 못했습니다.");
      }
      currentPayload = payload;
      titleEl.textContent = `${payload.filename} — 지표 대시보드`;
      metaEl.textContent = `${payload.total_sheets} sheet(s) · Auto-profiled`;

      const tabFrag = document.createDocumentFragment();
      payload.sheets.forEach((sheet, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = `${sheet.sheet_name} (${sheet.total_rows}행)`;
        btn.addEventListener("click", () => renderSheet(idx));
        tabFrag.appendChild(btn);
      });
      tabsEl.replaceChildren(tabFrag);

      if (typeof modal.showModal === "function") {
        modal.showModal();
      } else {
        modal.setAttribute("open", "");
      }
      renderSheet(0);
    } catch (err) {
      if (typeof notifyError === "function") {
        notifyError(err.message || "지표 분석 오류", "error");
      }
    }
  }

  closeBtn.addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });
  modal.addEventListener("close", destroyCharts);

  window.DocuLensAnalytics = {
    open: openAnalyticsModal,
    refreshTheme: () => {
      if (modal.open && currentPayload) {
        renderSheet(activeSheetIndex);
      }
    },
  };
})();
