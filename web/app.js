(() => {
  "use strict";

  const state = {
    view: "modules",
    filter: "all",
    modules: [],
    tasks: [],
    mirrors: null,
    datahub: null,
    hubParentDir: "",
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  async function api(path, opts = {}) {
    const method = opts.method || "GET";
    const headers = { ...(opts.headers || {}) };
    if (method !== "GET") {
      headers["X-SR-Request"] = "1";
      headers["Content-Type"] = "application/json";
    }
    const resp = await fetch(path, {
      method,
      headers,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) {
      throw new Error(data.error || `请求失败 (HTTP ${resp.status})`);
    }
    return data;
  }

  function toast(msg, kind = "info") {
    const wrap = $("#toast-wrap");
    const el = document.createElement("div");
    el.className = `toast ${kind === "ok" ? "ok" : kind === "err" ? "err" : ""}`;
    el.textContent = msg;
    wrap.appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  function setStatusMsg(text) {
    const el = $("#status-msg");
    if (el) el.textContent = text;
  }

  function fmtBytes(n) {
    const num = Number(n || 0);
    if (num <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let v = num;
    let idx = 0;
    while (v >= 1024 && idx < units.length - 1) {
      v /= 1024;
      idx++;
    }
    return `${v.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function switchView(view) {
    state.view = view;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
  }

  /* ---------- 模块中心渲染 ---------- */
  function renderModules() {
    const mods = state.modules;
    const cntAll = mods.length;
    const cntInstalled = mods.filter((m) => m.installed).length;
    const cntUpdatable = mods.filter((m) => m.hasUpdate).length;
    const cntAvail = mods.filter((m) => !m.installed).length;

    $("#cnt-all").textContent = cntAll;
    $("#cnt-installed").textContent = cntInstalled;
    $("#cnt-updatable").textContent = cntUpdatable;
    $("#cnt-available").textContent = cntAvail;
    $("#badge-modules").textContent = `${cntInstalled}/${cntAll}`;

    const filtered = mods.filter((m) => {
      if (state.filter === "installed") return m.installed;
      if (state.filter === "updatable") return m.hasUpdate;
      if (state.filter === "available") return !m.installed;
      return true;
    });

    const grid = $("#module-grid");
    if (!filtered.length) {
      grid.innerHTML = `<div class="empty-box">当前筛选条件下暂无模块</div>`;
      return;
    }

    grid.innerHTML = filtered.map((m) => {
      const statusTag = m.status === "planned"
        ? `<span class="tag tag-planned">规划中</span>`
        : m.running
          ? `<span class="tag tag-running">● 运行中 :${m.runningPort}</span>`
          : m.installed
            ? `<span class="tag">○ 已安装</span>`
            : `<span class="tag">未安装</span>`;

      const devTag = m.devMode ? `<span class="tag tag-dev">开发态 .git</span>` : "";
      const updTag = m.hasUpdate ? `<span class="tag tag-update">新版本 v${esc(m.latestVersion)}</span>` : "";

      const verText = m.installed
        ? `v${esc(m.version)}${m.latestVersion ? ` · 最新 v${esc(m.latestVersion)}` : ""}`
        : (m.latestVersion ? `最新 v${esc(m.latestVersion)}` : "尚未安装");

      const depChips = [
        ...(m.provides || []).map((p) => `<span class="dep-chip provide">提供: ${esc(p)}</span>`),
        ...(m.dependencies || []).map((d) => `<span class="dep-chip ${d.ready ? "ok" : "miss"}">依赖: ${esc(d.id)} ${d.ready ? "✓" : "✕"}</span>`),
        ...(m.optionalDeps || []).map((d) => `<span class="dep-chip ${d.ready ? "ok" : ""}">联动: ${esc(d.id)} ${d.ready ? "✓" : "○"}</span>`),
      ].join("");

      let primaryBtn = "";
      if (m.status === "planned") {
        primaryBtn = `<button class="btn btn-secondary btn-sm" disabled>敬请期待</button>`;
      } else if (m.installed) {
        const launchLabel = m.running ? "前置窗口" : "启动";
        primaryBtn = `<button class="btn ${m.running ? "btn-gold" : "btn-primary"} btn-sm" data-act="launch" data-id="${esc(m.id)}">${launchLabel}</button>`;
      } else {
        primaryBtn = `<button class="btn btn-primary btn-sm" data-act="install" data-id="${esc(m.id)}">一键安装</button>`;
      }

      const updateBtn = (m.installed && m.hasUpdate)
        ? `<button class="btn btn-gold btn-sm" data-act="install" data-id="${esc(m.id)}" ${m.devMode ? 'disabled title="开发态仓库（含 .git）已禁止覆盖，请使用 git pull"' : ""}>更新</button>`
        : "";

      const dirBtn = m.installed && m.installDir
        ? `<button class="btn btn-secondary btn-sm" data-act="open-dir" data-path="${esc(m.installDir)}">目录</button>`
        : "";

      const importBtn = m.status !== "planned"
        ? `<button class="btn btn-secondary btn-sm" data-act="import" data-id="${esc(m.id)}" ${m.devMode ? 'disabled title="开发态仓库已禁止覆盖"' : ""}>导入 ZIP</button>`
        : "";

      const uninstallBtn = m.installed
        ? `<button class="btn btn-danger btn-sm" data-act="uninstall" data-id="${esc(m.id)}" ${m.devMode ? 'disabled title="开发态仓库（含 .git）已禁止卸载"' : ""}>卸载</button>`
        : "";

      return `
        <article class="mod-card">
          <div class="mod-top">
            <div>
              <div class="mod-name">${esc(m.name)}</div>
              <div class="mod-meta">
                <span>${verText}</span>
                ${devTag}
                ${updTag}
              </div>
            </div>
            ${statusTag}
          </div>
          <p class="mod-desc">${esc(m.description)}</p>
          <div class="mod-deps">${depChips}</div>
          <div class="mod-actions">
            ${primaryBtn}
            ${updateBtn}
            ${dirBtn}
            <span class="spacer"></span>
            ${importBtn}
            ${uninstallBtn}
          </div>
        </article>
      `;
    }).join("");
  }

  /* ---------- 任务渲染 ---------- */
  function renderTasks() {
    const tasks = state.tasks;
    const active = tasks.filter((t) => t.status === "running").length;
    const badge = $("#badge-tasks");
    if (active > 0) {
      badge.hidden = false;
      badge.textContent = String(active);
    } else {
      badge.hidden = true;
    }

    const list = $("#task-list");
    if (!tasks.length) {
      list.innerHTML = `<div class="empty-box">暂无下载或安装任务</div>`;
      return;
    }

    list.innerHTML = tasks.map((t) => {
      const pct = t.dlTotal > 0 ? Math.min(100, Math.round((t.dlDone / t.dlTotal) * 100)) : (t.status === "done" ? 100 : 12);
      const speed = t.speedBps > 0 ? `${fmtBytes(t.speedBps)}/s` : "";
      const sizeStr = t.dlTotal > 0 ? `${fmtBytes(t.dlDone)} / ${fmtBytes(t.dlTotal)} (${pct}%)` : (t.dlDone > 0 ? fmtBytes(t.dlDone) : "");
      const statusTag = t.status === "done"
        ? `<span class="tag tag-running">完成</span>`
        : t.status === "error"
          ? `<span class="tag" style="color:#ff9ba5;border-color:rgba(239,111,124,.4)">失败</span>`
          : t.status === "cancelled"
            ? `<span class="tag tag-dev">已取消</span>`
            : `<span class="tag tag-update">进行中</span>`;

      const actionBtn = t.status === "running"
        ? `<button class="btn btn-secondary btn-sm" data-cancel-task="${esc(t.id)}">取消（保留断点）</button>`
        : (t.status === "error" || t.status === "cancelled")
          ? `<button class="btn btn-primary btn-sm" data-retry-mod="${esc(t.moduleId)}">断点续传重试</button>`
          : "";

      return `
        <div class="task-card">
          <div class="task-head">
            <div class="task-title">${esc(t.moduleName)} <span style="color:var(--dim);font-weight:400;font-size:12px;">(${esc(t.moduleId)})</span></div>
            <div style="display:flex;align-items:center;gap:8px;">
              ${statusTag}
              ${actionBtn}
            </div>
          </div>
          <div class="task-sub">
            <span>${esc(t.stageLabel || "")}</span>
            ${t.mirror ? `<span>镜像：${esc(t.mirror)}</span>` : ""}
            ${sizeStr ? `<span>${sizeStr}</span>` : ""}
            ${speed ? `<span style="color:var(--gold);">${speed}</span>` : ""}
          </div>
          <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
          ${t.error ? `<div style="color:#ff9ba5;font-size:12px;">${esc(t.error)}</div>` : ""}
        </div>
      `;
    }).join("");
  }

  /* ---------- 共享底库渲染 ---------- */
  function renderDatahub() {
    const d = state.datahub;
    if (!d) return;

    const dot = $("#dot-datahub");
    const txt = $("#txt-datahub");
    dot.className = `dot ${d.ready ? "ok" : "warn"}`;
    txt.textContent = d.ready ? `底库: 已就绪 (${d.sourceKind})` : "底库: 未就绪";

    const st = d.stats || {};
    const inv = d.inventory || {};

    $("#datahub-panel").innerHTML = `
      <div class="info-card">
        <div class="card-title">生态统一数据目录（bootstrap.json）</div>
        <div class="card-sub">遵循 <code>ECOSYSTEM-SPEC v1.0</code>：C 盘仅保留 ~100B 门牌号指针 <code>bootstrap.json</code>，数据、存档、缓存与日志全部落盘至自选 <code>&lt;dataRoot&gt;</code>。</div>
        <div class="kv-list">
          <div class="kv-row"><span>当前 dataRoot</span><span>${esc(d.dataRoot || "—")}</span></div>
          <div class="kv-row"><span>生效来源</span><span><code>${esc(d.dataRootSource || "fallback")}</code>${d.bootstrapConfigured ? "（已配置 bootstrap.json）" : "（尚未自定义，建议选择非 C 盘目录）"}</span></div>
          <div class="kv-row"><span>门牌号文件</span><span>${esc(d.bootstrapPath || "—")}</span></div>
        </div>
      </div>

      <div class="info-card">
        <div class="card-title">核心游戏数据底库（core-data）</div>
        <div class="card-sub">按 <code>STARRAIL_DATA_DIR</code> → <code>&lt;dataRoot&gt;/data</code> → 平级 <code>StarRail-MagicData/web</code> 自动探测。</div>
        <div class="stat-grid">
          <div class="stat-box"><div class="stat-num">${st.characters || 0}</div><div class="stat-lbl">角色</div></div>
          <div class="stat-box"><div class="stat-num">${st.lightCones || 0}</div><div class="stat-lbl">光锥</div></div>
          <div class="stat-box"><div class="stat-num">${st.relics || 0}</div><div class="stat-lbl">遗器</div></div>
          <div class="stat-box"><div class="stat-num">${st.items || 0}</div><div class="stat-lbl">材料/道具</div></div>
        </div>
        <div class="kv-list">
          <div class="kv-row"><span>状态</span><span style="color:${d.ready ? "var(--ok)" : "var(--warn)"}">${d.ready ? "已就绪" : "未检测到数据底库（请安装 MagicData 或 DataHub）"}</span></div>
          <div class="kv-row"><span>生效路径</span><span>${esc(d.dataDir || "未找到")}</span></div>
          <div class="kv-row"><span>底库更新时间</span><span>${esc(st.updatedAt || "—")}</span></div>
        </div>
      </div>

      <div class="info-card">
        <div class="card-title">共享背包与开拓力（user/inventory.json）</div>
        <div class="card-sub">供 <code>StarRailOCR</code> 写入，并由 <code>StarRail-Calc</code> 与 <code>StarRail-MagicData</code> 实时读取。</div>
        <div class="kv-list">
          <div class="kv-row"><span>文件状态</span><span style="color:${inv.exists ? "var(--ok)" : "var(--dim)"}">${inv.exists ? `已同步 (rev ${inv.rev || 0})` : "尚未生成（运行 StarRailOCR 后自动创建）"}</span></div>
          <div class="kv-row"><span>已记录材料种数</span><span>${inv.itemCount || 0}</span></div>
          <div class="kv-row"><span>当前开拓力</span><span>${esc(inv.staminaText || "—")}</span></div>
          <div class="kv-row"><span>最后同步</span><span>${esc(inv.updatedAt || "—")}</span></div>
          <div class="kv-row"><span>文件路径</span><span>${esc(inv.path || "—")}</span></div>
        </div>
      </div>
    `;
  }

  /* ---------- 镜像与测速渲染 ---------- */
  function renderMirrors() {
    const m = state.mirrors;
    if (!m) return;

    const pillTxt = $("#txt-mirror");
    if (m.bestName) {
      const lat = m.bestLatencyMs >= 0 ? ` ${m.bestLatencyMs}ms` : "";
      pillTxt.textContent = `镜像: ${m.bestName}${lat}`;
    } else {
      pillTxt.textContent = "镜像: 待测速";
    }

    $("#mirror-strategy-desc").textContent = m.selectedId === "auto"
      ? "当前模式：自动选优（优先使用测速延迟最低的可用国内镜像，失败自动切源）。"
      : `当前模式：已手动锁定「${m.bestName || m.selectedId}」（失败时仍会自动回退其他备用源）。`;

    const tbody = $("#mirror-tbody");
    tbody.innerHTML = (m.sources || []).map((s) => {
      const isSelected = m.selectedId === s.id;
      const isBest = m.bestId === s.id;
      let statusHtml = `<span style="color:var(--muted)">未测速</span>`;
      if (!s.enabled) {
        statusHtml = `<span style="color:var(--muted)">未启用（预留）</span>`;
      } else if (s.ok === true) {
        statusHtml = `<span style="color:var(--ok);font-weight:600;">● 可用 · ${s.latencyMs} ms</span>`;
      } else if (s.ok === false) {
        statusHtml = `<span style="color:#ff9ba5;">✕ 不可达 (${esc(s.error || "超时")})</span>`;
      }

      const btn = !s.enabled
        ? `<button class="btn btn-secondary btn-sm" disabled>未启用</button>`
        : isSelected
          ? `<span class="tag tag-dev">已锁定</span>`
          : `<button class="btn btn-secondary btn-sm" data-select-mirror="${esc(s.id)}">锁定此源</button>`;

      return `
        <tr>
          <td>
            <strong>${esc(s.name)}</strong>
            ${isBest ? `<span class="tag tag-running" style="margin-left:6px;">当前优选</span>` : ""}
          </td>
          <td><code>${esc(s.kind)}</code></td>
          <td>${statusHtml}</td>
          <td>${s.priority}</td>
          <td class="r">${btn}</td>
        </tr>
      `;
    }).join("");
  }

  /* ---------- 数据刷新（渐进式非阻塞渲染） ---------- */
  async function loadAll() {
    const jobs = [
      api("/api/status").then((st) => {
        $("#tb-version").textContent = `v${st.version || "0.1.0"}`;
        state.hubParentDir = st.hubParentDir || "";
        $("#status-root").textContent = `生态父目录：${state.hubParentDir}`;
      }),
      api("/api/modules").then((mods) => {
        state.modules = mods.modules || [];
        renderModules();
      }),
      api("/api/tasks").then((tasks) => {
        state.tasks = tasks.tasks || [];
        renderTasks();
      }),
      api("/api/mirrors").then((mir) => {
        state.mirrors = mir;
        renderMirrors();
      }),
      api("/api/datahub").then((dh) => {
        state.datahub = dh;
        renderDatahub();
      }),
    ];
    const results = await Promise.allSettled(jobs);
    const firstErr = results.find((r) => r.status === "rejected");
    if (firstErr) {
      toast(firstErr.reason?.message || "部分数据加载失败", "err");
    }
  }

  async function pollTasksAndRunning() {
    try {
      const prevActive = state.tasks.filter((t) => t.status === "running").length;
      const tRes = await api("/api/tasks");
      state.tasks = tRes.tasks || [];
      renderTasks();
      const nowActive = state.tasks.filter((t) => t.status === "running").length;
      if (prevActive > 0 && nowActive < prevActive) {
        // 有任务完成，自动刷新模块与底库状态
        const [mods, dh] = await Promise.all([api("/api/modules"), api("/api/datahub")]);
        state.modules = mods.modules || [];
        state.datahub = dh;
        renderModules();
        renderDatahub();
      }
    } catch (_) {}
  }

  /* ---------- 事件绑定 ---------- */
  function bindEvents() {
    $$(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    $("#pill-datahub").addEventListener("click", () => switchView("datahub"));
    $("#pill-mirror").addEventListener("click", () => switchView("mirrors"));

    $("#filter-bar").addEventListener("click", (e) => {
      const chip = e.target.closest(".chip");
      if (!chip) return;
      state.filter = chip.dataset.filter;
      $$("#filter-bar .chip").forEach((c) => c.classList.toggle("active", c === chip));
      renderModules();
    });

    // 窗口三键
    $("#win-min").addEventListener("click", () => window.pywebview?.api?.minimize());
    $("#win-max").addEventListener("click", () => window.pywebview?.api?.toggle_maximize());
    $("#win-close").addEventListener("click", () => window.pywebview?.api?.close());

    $("#btn-open-hub").addEventListener("click", async () => {
      await api("/api/open-dir", { method: "POST", body: { path: state.hubParentDir } }).catch((e) => toast(e.message, "err"));
    });
    $("#btn-open-datadir").addEventListener("click", async () => {
      const p = state.datahub?.dataDir || state.datahub?.dataRoot || state.hubParentDir;
      await api("/api/open-dir", { method: "POST", body: { path: p } }).catch((e) => toast(e.message, "err"));
    });
    $("#btn-set-dataroot").addEventListener("click", async () => {
      let folder = "";
      if (window.pywebview?.api?.pick_folder) {
        folder = await window.pywebview.api.pick_folder();
      } else {
        folder = window.prompt("请输入生态共享数据目录路径（建议非 C 盘，如 D:\\StarRailHubData）：", state.datahub?.dataRoot || "") || "";
      }
      if (!folder) return;
      try {
        state.datahub = await api("/api/datahub/set-root", { method: "POST", body: { dataRoot: folder } });
        renderDatahub();
        toast("已更新 bootstrap.json 共享数据目录", "ok");
      } catch (e) {
        toast(e.message, "err");
      }
    });

    const doCheckUpdates = async () => {
      setStatusMsg("正在查询 GitHub 最新 Release…");
      try {
        await api("/api/modules/check-updates", { method: "POST" });
        const mods = await api("/api/modules");
        state.modules = mods.modules || [];
        renderModules();
        toast("已完成全部模块版本检查", "ok");
        setStatusMsg("版本检查完成");
      } catch (e) {
        toast(e.message, "err");
        setStatusMsg("版本检查失败");
      }
    };
    $("#btn-check-updates").addEventListener("click", doCheckUpdates);
    $("#btn-check-all").addEventListener("click", doCheckUpdates);
    $("#btn-refresh-modules").addEventListener("click", loadAll);
    $("#btn-refresh-datahub").addEventListener("click", loadAll);

    // 模块卡片动作
    $("#module-grid").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-act]");
      if (!btn || btn.disabled) return;
      const act = btn.dataset.act;
      const id = btn.dataset.id;

      try {
        if (act === "launch") {
          const res = await api(`/api/modules/${id}/launch`, { method: "POST" });
          toast(res.mode === "focused" ? "已前置运行中的窗口" : "已启动模块程序", "ok");
          setTimeout(loadAll, 1200);
        } else if (act === "install") {
          await api(`/api/modules/${id}/install`, { method: "POST" });
          toast("已加入下载安装队列", "ok");
          switchView("tasks");
          pollTasksAndRunning();
        } else if (act === "open-dir") {
          await api("/api/open-dir", { method: "POST", body: { path: btn.dataset.path } });
        } else if (act === "import") {
          let zipPath = "";
          if (window.pywebview?.api?.pick_zip_file) {
            zipPath = await window.pywebview.api.pick_zip_file();
          } else {
            zipPath = window.prompt("请输入本地模块 .zip 文件完整路径：") || "";
          }
          if (!zipPath) return;
          setStatusMsg(`正在导入本地包 ${id}…`);
          const res = await api(`/api/modules/${id}/import`, { method: "POST", body: { zipPath } });
          toast(`导入成功：${res.name} v${res.version}（${res.files} 个文件）`, "ok");
          loadAll();
        } else if (act === "uninstall") {
          if (!window.confirm(`确认卸载模块「${id}」？此操作会删除其安装目录。`)) return;
          await api(`/api/modules/${id}`, { method: "DELETE" });
          toast(`已卸载模块 ${id}`, "ok");
          loadAll();
        }
      } catch (err) {
        toast(err.message, "err");
      }
    });

    // 任务取消与重试
    $("#task-list").addEventListener("click", async (e) => {
      const cbtn = e.target.closest("button[data-cancel-task]");
      if (cbtn) {
        await api(`/api/tasks/${cbtn.dataset.cancelTask}/cancel`, { method: "POST" }).catch((err) => toast(err.message, "err"));
        pollTasksAndRunning();
        return;
      }
      const rbtn = e.target.closest("button[data-retry-mod]");
      if (rbtn) {
        await api(`/api/modules/${rbtn.dataset.retryMod}/install`, { method: "POST" }).catch((err) => toast(err.message, "err"));
        pollTasksAndRunning();
      }
    });

    // 镜像测速与选择
    $("#btn-probe-mirrors").addEventListener("click", async () => {
      setStatusMsg("正在并发测速全部镜像源…");
      try {
        state.mirrors = await api("/api/mirrors/probe", { method: "POST" });
        renderMirrors();
        toast("镜像并发测速完成", "ok");
        setStatusMsg("镜像测速完成");
      } catch (e) {
        toast(e.message, "err");
      }
    });

    $("#btn-mirror-auto").addEventListener("click", async () => {
      state.mirrors = await api("/api/mirrors/select", { method: "POST", body: { id: "auto" } });
      renderMirrors();
      toast("已切换为自动选优模式", "ok");
    });

    $("#btn-refresh-mirror-cfg").addEventListener("click", async () => {
      try {
        state.mirrors = await api("/api/mirrors/refresh", { method: "POST" });
        renderMirrors();
        toast("镜像表已热更新", "ok");
      } catch (e) {
        toast(e.message, "err");
      }
    });

    $("#mirror-tbody").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-select-mirror]");
      if (!btn) return;
      state.mirrors = await api("/api/mirrors/select", { method: "POST", body: { id: btn.dataset.selectMirror } });
      renderMirrors();
      toast(`已锁定镜像源：${btn.dataset.selectMirror}`, "ok");
    });
  }

  bindEvents();
  loadAll();
  setInterval(pollTasksAndRunning, 1000);
  setInterval(async () => {
    try {
      const mir = await api("/api/mirrors");
      state.mirrors = mir;
      renderMirrors();
    } catch (_) {}
  }, 8000);
})();
