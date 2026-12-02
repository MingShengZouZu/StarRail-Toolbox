(() => {
  "use strict";

  const SHORT_TAGLINES = {
    magicdata: "角色、光锥与遗器离线图鉴",
    calc: "角色与光锥养成材料规划",
    ocr: "背包材料与开拓力自动识别",
    runner: "消费刷取计划，驱动外部小助手",
  };

  const state = {
    view: "my-modules",       // "my-modules" | "embed" | "store" | "tasks" | "datahub" | "settings"
    activeEmbedId: "",
    openTabOrder: [],
    embeddedFrames: {},       // modId -> { url, frameEl }
    ctxTabId: "",
    filter: "all",
    modules: [],
    tasks: [],
    mirrors: null,
    datahub: null,
    settings: {
      defaultOpenMode: "embedded",
      sidebarCompact: false,
    },
    appVersion: "0.2.0",
    hubParentDir: "",
    selfUpdateCheck: null,
    selfUpdateState: null,
    selfUpdateTimer: null,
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
    setTimeout(() => el.remove(), 3200);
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

  function getMod(id) {
    return state.modules.find((m) => m.id === id) || null;
  }

  function getShortTagline(m) {
    if (SHORT_TAGLINES[m.id]) return SHORT_TAGLINES[m.id];
    const raw = String(m.description || "").split(/[：:。；;]/)[0].trim();
    return raw.length > 22 ? raw.slice(0, 22) + "…" : raw;
  }

  /* ---------- 侧边栏折叠状态 ---------- */
  function applySidebarCompact() {
    const compact = Boolean(state.settings.sidebarCompact);
    $("#sidebar").classList.toggle("compact", compact);
    $("#btn-toggle-sidebar").title = compact ? "展开侧边栏" : "切换精简图标模式";
    $("#sb-toggle-txt").textContent = compact ? "展开侧栏" : "精简侧栏";
  }

  /* ---------- 顶栏 Windows 资源管理器风格标签页渲染 ---------- */
  function renderTabStrip() {
    const strip = $("#tab-strip");
    if (!state.openTabOrder.length) {
      strip.innerHTML = "";
    } else {
      strip.innerHTML = state.openTabOrder.map((mid) => {
        const m = getMod(mid);
        const isActive = state.view === "embed" && state.activeEmbedId === mid;
        const iconUrl = m?.iconUrl || `/api/modules/${mid}/icon`;
        const name = m?.name || mid;
        return `
          <div class="exp-tab ${isActive ? "active" : ""}" data-tab-id="${esc(mid)}" role="tab" aria-selected="${isActive}" title="${esc(name)}">
            <img class="exp-tab-icon" src="${esc(iconUrl)}" alt="" />
            <span class="exp-tab-title">${esc(name)}</span>
            <button class="exp-tab-close" data-tab-close="${esc(mid)}" title="关闭标签页">✕</button>
          </div>
        `;
      }).join("");
    }

    $("#tb-tab-tools").hidden = !(state.view === "embed" && state.activeEmbedId);
  }

  function switchView(view, embedId = "") {
    state.view = view;
    state.activeEmbedId = view === "embed" ? embedId : "";

    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));

    Object.entries(state.embeddedFrames).forEach(([mid, entry]) => {
      entry.frameEl.classList.toggle("active", view === "embed" && mid === state.activeEmbedId);
    });

    renderTabStrip();
  }

  /* ---------- 模块打开 / 内嵌标签页 / 弹出独立窗口 / 关闭 ---------- */
  async function openModule(modId, forceMode = "") {
    const mod = getMod(modId);
    if (!mod || !mod.installed) return;

    const wantMode = forceMode || (mod.supportsEmbed ? state.settings.defaultOpenMode : "window");
    if (wantMode === "window" || !mod.supportsEmbed) {
      try {
        const res = await api(`/api/modules/${modId}/launch`, { method: "POST" });
        toast(res.mode === "focused" ? `已前置「${mod.name}」窗口` : `已打开独立窗口：${mod.name}`, "ok");
        setTimeout(refreshModules, 1000);
      } catch (err) {
        toast(err.message, "err");
      }
      return;
    }

    if (state.embeddedFrames[modId]) {
      if (!state.openTabOrder.includes(modId)) {
        state.openTabOrder.push(modId);
      }
      switchView("embed", modId);
      return;
    }

    if (!state.openTabOrder.includes(modId)) {
      state.openTabOrder.push(modId);
    }
    switchView("embed", modId);

    const loading = $("#embed-loading");
    $("#embed-loading-txt").textContent = `正在启动 ${mod.name}…`;
    loading.hidden = false;

    try {
      const res = await api(`/api/modules/${modId}/embed`, { method: "POST" });
      const frame = document.createElement("iframe");
      frame.className = "embed-frame active";
      frame.dataset.modId = modId;
      frame.src = res.url;
      frame.addEventListener("load", () => {
        if (state.activeEmbedId === modId) {
          loading.hidden = true;
        }
      }, { once: true });
      $("#embed-host").appendChild(frame);
      state.embeddedFrames[modId] = { url: res.url, frameEl: frame };
      setTimeout(() => {
        if (state.activeEmbedId === modId) loading.hidden = true;
      }, 1800);
      renderTabStrip();
      refreshModules();
    } catch (err) {
      loading.hidden = true;
      state.openTabOrder = state.openTabOrder.filter((x) => x !== modId);
      if (state.openTabOrder.length > 0) {
        switchView("embed", state.openTabOrder[state.openTabOrder.length - 1]);
      } else {
        switchView("my-modules");
      }
      toast(`内嵌启动失败：${err.message}`, "err");
    }
  }

  async function closeEmbedded(modId) {
    const idx = state.openTabOrder.indexOf(modId);
    state.openTabOrder = state.openTabOrder.filter((x) => x !== modId);
    const entry = state.embeddedFrames[modId];
    if (entry) {
      entry.frameEl.remove();
      delete state.embeddedFrames[modId];
    }
    await api(`/api/modules/${modId}/close-embed`, { method: "POST" }).catch(() => {});

    if (state.view === "embed" && state.activeEmbedId === modId) {
      if (state.openTabOrder.length > 0) {
        const nextIdx = Math.min(Math.max(0, idx), state.openTabOrder.length - 1);
        switchView("embed", state.openTabOrder[nextIdx]);
      } else {
        switchView("my-modules");
      }
    } else {
      renderTabStrip();
    }
    refreshModules();
  }

  async function closeOtherTabs(keepModId) {
    const others = state.openTabOrder.filter((x) => x !== keepModId);
    for (const mid of others) {
      await closeEmbedded(mid);
    }
    if (state.embeddedFrames[keepModId]) {
      switchView("embed", keepModId);
    }
  }

  async function popoutModule(modId) {
    const mod = getMod(modId);
    const idx = state.openTabOrder.indexOf(modId);
    state.openTabOrder = state.openTabOrder.filter((x) => x !== modId);
    const entry = state.embeddedFrames[modId];
    if (entry) {
      entry.frameEl.remove();
      delete state.embeddedFrames[modId];
    }
    if (state.view === "embed" && state.activeEmbedId === modId) {
      if (state.openTabOrder.length > 0) {
        const nextIdx = Math.min(Math.max(0, idx), state.openTabOrder.length - 1);
        switchView("embed", state.openTabOrder[nextIdx]);
      } else {
        switchView("my-modules");
      }
    } else {
      renderTabStrip();
    }
    try {
      await api(`/api/modules/${modId}/popout`, { method: "POST" });
      toast(`已弹出独立窗口：${mod?.name || modId}`, "ok");
      setTimeout(refreshModules, 1000);
    } catch (err) {
      toast(err.message, "err");
    }
  }

  /* ---------- 方案 A：我的模块（大图标视觉启动磁贴） ---------- */
  function renderMyModules() {
    const grid = $("#launcher-grid");
    const installed = state.modules.filter((m) => m.installed && m.status !== "planned");
    if (!installed.length) {
      grid.innerHTML = `
        <div class="empty-box" style="grid-column:1/-1;">
          <div>尚未安装任何工具模块</div>
          <button class="btn btn-primary btn-sm" id="btn-go-store">前往模块商店</button>
        </div>
      `;
      $("#btn-go-store")?.addEventListener("click", () => switchView("store"));
      return;
    }

    grid.innerHTML = installed.map((m) => {
      const isEmbedded = Boolean(state.embeddedFrames[m.id]);
      const isLive = Boolean(isEmbedded || m.running);
      const ctaText = isEmbedded ? "切到标签" : (m.running ? "聚焦窗口" : "打开");
      const metaHint = [m.version ? `v${m.version}` : "", m.port ? `:${m.port}` : ""].filter(Boolean).join(" · ");
      return `
        <div class="launch-tile ${isLive ? "live" : ""}" data-tile-open="${esc(m.id)}" role="button" tabindex="0">
          ${isLive ? `<span class="tile-live-dot" title="运行中"></span>` : ""}
          <button class="tile-popout-btn" data-tile-popout="${esc(m.id)}" title="以独立窗口打开">↗</button>
          <div class="tile-icon-wrap">
            <img class="tile-icon" src="${esc(m.iconUrl)}" alt="${esc(m.name)}" />
          </div>
          <div class="tile-name">${esc(m.name)}</div>
          <div class="tile-sub">${esc(getShortTagline(m))}</div>
          <div class="tile-footer">
            <span class="tile-launch-pill">${ctaText}</span>
          </div>
          ${metaHint ? `<span class="tile-ver-hint">${esc(metaHint)}</span>` : ""}
        </div>
      `;
    }).join("");
  }

  /* ---------- 模块商店（紧凑横向管理列表） ---------- */
  function renderStore() {
    const mods = state.modules;
    const cntAll = mods.length;
    const cntInstalled = mods.filter((m) => m.installed).length;
    const cntUpdatable = mods.filter((m) => m.hasUpdate).length;
    const cntAvail = mods.filter((m) => !m.installed).length;

    $("#cnt-all").textContent = cntAll;
    $("#cnt-installed").textContent = cntInstalled;
    $("#cnt-updatable").textContent = cntUpdatable;
    $("#cnt-available").textContent = cntAvail;
    $("#dot-updates").hidden = cntUpdatable === 0;

    const filtered = mods.filter((m) => {
      if (state.filter === "installed") return m.installed;
      if (state.filter === "updatable") return m.hasUpdate;
      if (state.filter === "available") return !m.installed;
      return true;
    });

    const list = $("#store-list");
    if (!filtered.length) {
      list.innerHTML = `<div class="empty-box" style="border:none;">当前筛选条件下暂无模块</div>`;
      return;
    }

    list.innerHTML = filtered.map((m) => {
      const isEmbedded = Boolean(state.embeddedFrames[m.id]);
      const statusTag = m.status === "planned"
        ? `<span class="tag tag-planned">规划中</span>`
        : isEmbedded
          ? `<span class="tag tag-running">● 标签已开</span>`
          : m.running
            ? `<span class="tag tag-running">● 运行中</span>`
            : m.installed
              ? `<span class="tag">已安装</span>`
              : `<span class="tag">未安装</span>`;

      const updTag = m.hasUpdate ? `<span class="tag tag-update">新版 v${esc(m.latestVersion)}</span>` : "";
      const devTag = m.devMode ? `<span class="tag tag-accent" title="本地源码仓库，已开启防误删保护">源码</span>` : "";
      const verText = m.installed
        ? `v${esc(m.version)}`
        : (m.latestVersion ? `v${esc(m.latestVersion)}` : "");

      let primaryBtn = "";
      if (m.status === "planned") {
        primaryBtn = `<button class="btn btn-ghost btn-sm" disabled>敬请期待</button>`;
      } else if (m.installed) {
        primaryBtn = `<button class="btn btn-primary btn-sm" data-act="open" data-id="${esc(m.id)}">${isEmbedded ? "切换" : "打开"}</button>`;
      } else {
        primaryBtn = `<button class="btn btn-primary btn-sm" data-act="install" data-id="${esc(m.id)}">安装</button>`;
      }

      const updateBtn = (m.installed && m.hasUpdate)
        ? `<button class="btn btn-gold btn-sm" data-act="install" data-id="${esc(m.id)}" ${m.devMode ? 'disabled title="本地源码仓库已禁止覆盖"' : ""}>更新</button>`
        : "";

      const dirBtn = m.installed && m.installDir
        ? `<button class="btn btn-ghost btn-sm" data-act="open-dir" data-path="${esc(m.installDir)}">目录</button>`
        : "";

      const importBtn = m.status !== "planned" && !m.devMode
        ? `<button class="btn btn-ghost btn-sm" data-act="import" data-id="${esc(m.id)}">导入</button>`
        : "";

      const uninstallBtn = m.installed && !m.devMode
        ? `<button class="btn btn-danger btn-sm" data-act="uninstall" data-id="${esc(m.id)}">卸载</button>`
        : "";

      return `
        <div class="store-row">
          <img class="store-icon" src="${esc(m.iconUrl)}" alt="${esc(m.name)}" />
          <div class="store-info">
            <div class="store-title-line">
              <span class="store-name">${esc(m.name)}</span>
              ${verText ? `<span class="store-ver">${verText}</span>` : ""}
              ${statusTag}
              ${devTag}
              ${updTag}
            </div>
            <div class="store-desc" title="${esc(m.description)}">${esc(m.description)}</div>
          </div>
          <div class="store-actions">
            ${primaryBtn}
            ${updateBtn}
            ${dirBtn}
            ${importBtn}
            ${uninstallBtn}
          </div>
        </div>
      `;
    }).join("");
  }

  function renderAllModulesViews() {
    renderMyModules();
    renderStore();
    renderTabStrip();
  }

  /* ---------- 下载任务渲染 ---------- */
  function renderTasks() {
    const tasks = state.tasks || [];
    const runningCnt = tasks.filter((t) => t.status === "running").length;
    const badge = $("#badge-tasks");
    badge.hidden = runningCnt === 0;
    badge.textContent = String(runningCnt);

    const list = $("#task-list");
    if (!tasks.length) {
      list.innerHTML = `<div class="empty-box">暂无下载任务</div>`;
      return;
    }

    // §5.4 标准阶段状态机中文标签
    const stageBadge = {
      connecting: "连接镜像",
      downloading: "下载中",
      verifying: "SHA256 校验",
      extracting: "解压落盘",
      done: "已完成",
      error: "失败",
      cancelled: "已取消",
    };

    list.innerHTML = tasks.map((t) => {
      const stage = t.stage || (t.status === "done" ? "done" : "connecting");
      const isRunning = t.status === "running" && !t.done;
      const isError = t.status === "error" || t.status === "failed" || stage === "error";
      const isCancelled = t.status === "cancelled" || stage === "cancelled";
      const dlDone = Number(t.downloadedBytes ?? t.dlDone ?? 0);
      const dlTotal = Number(t.totalBytes ?? t.dlTotal ?? 0);
      const speedBps = Number(t.speedBps || 0);
      const mirror = String(t.mirror || t.mirrorName || "").trim();
      const rawPct = t.percent != null
        ? Number(t.percent)
        : (dlTotal > 0 ? (dlDone / dlTotal) * 100 : 0);
      const pct = Math.max(0, Math.min(100, Number.isFinite(rawPct) ? rawPct : 0));
      const indeterminate = isRunning && (
        stage === "connecting"
        || stage === "verifying"
        || (stage === "downloading" && dlTotal <= 0 && pct <= 0)
        || (stage === "extracting" && pct <= 0)
      );

      const speedText = speedBps > 0 ? `${fmtBytes(speedBps)}/s` : "";
      const sizeText = dlTotal > 0
        ? `${fmtBytes(dlDone)} / ${fmtBytes(dlTotal)}`
        : (dlDone > 0 ? fmtBytes(dlDone) : "");
      const pctText = indeterminate ? "…" : `${pct.toFixed(1)}%`;
      const statsText = [sizeText, speedText, pctText].filter(Boolean).join(" · ");
      const labelText = t.error
        ? `错误：${t.error}`
        : (t.stageLabel || t.message || stageBadge[stage] || "");

      const stageTagCls = isError ? "tag tag-error" : (stage === "done" ? "tag tag-running" : "tag");
      const retryPacksAttr = Array.isArray(t.targetPacks) && t.targetPacks.length
        ? ` data-retry-packs="${esc(t.targetPacks.join(","))}"`
        : "";

      return `
        <div class="task-card${isError ? " is-error" : ""}">
          <div class="task-top">
            <div class="task-head">
              <strong>${esc(t.moduleName || t.moduleId)}</strong>
              <span class="${stageTagCls}">${esc(stageBadge[stage] || stage)}</span>
              ${mirror ? `<span class="tag tag-mirror" title="当前命中镜像源">${esc(mirror)}</span>` : ""}
            </div>
            <div class="task-actions">
              ${isRunning
                ? `<button class="btn btn-danger btn-sm" data-cancel-task="${esc(t.id)}">取消</button>`
                : (isError || isCancelled)
                  ? `<button class="btn btn-ghost btn-sm" data-retry-mod="${esc(t.moduleId)}" data-retry-action="${esc(t.action || "install")}"${retryPacksAttr}>切换镜像重试</button>`
                  : `<span class="tag tag-running">完成</span>`}
            </div>
          </div>
          <div class="progress-track">
            <div class="progress-fill${indeterminate ? " is-indeterminate" : ""}${isError ? " is-error" : ""}" style="width:${pct.toFixed(1)}%"></div>
          </div>
          <div class="task-meta">
            <span class="task-label${isError ? " is-error" : ""}" title="${esc(labelText)}">${esc(labelText)}</span>
            <span class="task-stats">${esc(statsText)}</span>
          </div>
        </div>
      `;
    }).join("");
  }

  /* ---------- 共享数据页渲染 ---------- */
  function renderDatahub() {
    const d = state.datahub;
    if (!d) return;
    $("#dot-datahub-warn").hidden = Boolean(d.ready);

    const panel = $("#datahub-panel");
    const st = d.stats || {};
    const inv = d.inventory || {};
    const fp = d.farmPlan || {};
    const cp = d.corePacks || {};
    const packs = cp.packs || [];

    const packRowsHtml = packs.map((p) => {
      const badge = p.installed
        ? `<span class="tag tag-ok">已就绪</span>`
        : `<span class="tag">未下载</span>`;
      const verTag = p.version ? `<span class="tag">v${esc(p.version)}</span>` : "";
      const btnText = p.installed ? "校验更新" : "立即下载";
      return `
        <div class="pack-row">
          <div class="pack-info">
            <div class="pack-title">${esc(p.name)} ${badge} ${verTag}</div>
            <div class="pack-desc">${esc(p.desc)}</div>
          </div>
          <button class="btn btn-ghost btn-sm" data-sync-pack="${esc(p.id)}">${btnText}</button>
        </div>
      `;
    }).join("");

    // §8.6 一体式毛玻璃星穹资源状态微胶囊（优先 StarRailCore 原版图标，无素材回退 16×16 单色线性 SVG，严禁彩色 Emoji）
    const RES_SVGS = {
      power: '<svg class="sr-res-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M8 1.5L9.9 6.1L14.5 8L9.9 9.9L8 14.5L6.1 9.9L1.5 8L6.1 6.1Z"/></svg>',
      reserved: '<svg class="sr-res-svg is-dim" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="5.8"/><path d="M8 4.8V8L10.3 9.5"/></svg>',
      fuel: '<svg class="sr-res-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="3.5" width="8" height="10.5" rx="1.6"/><path d="M6.2 2H9.8"/><path d="M8 6.4V10.6M6.3 8.5H9.7"/></svg>',
      jade: '<svg class="sr-res-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><polygon points="8,1.8 13.4,6.4 8,14.2 2.6,6.4"/><path d="M2.6 6.4H13.4"/></svg>',
    };
    const renderResIcon = (itemId, svgKey) => `
      <img class="sr-res-img" src="/api/core-icon/${itemId}.png" alt="" hidden onload="this.hidden=false;if(this.nextElementSibling)this.nextElementSibling.hidden=true;" onerror="this.remove();" />
      ${RES_SVGS[svgKey]}
    `;
    let resourceBarHtml = "";
    if (inv.exists && inv.stamina && typeof inv.stamina === "object") {
      const stm = inv.stamina;
      const cur = Number(stm.power ?? stm.current ?? 0);
      const mx = Number(stm.powerMax ?? stm.max ?? 300);
      const resv = stm.reservedPower ?? stm.reserve;
      const fuel = stm.fuel;
      const jade = stm.stellarJade;
      const totalAvail = Number(
        stm.totalAvailablePower
        ?? (cur + (Number(resv) || 0) + (Number(fuel) || 0) * 60)
      );
      const tipParts = [
        inv.updatedAt ? `上次同步：${inv.updatedAt}` : "",
        `折合总可用开拓力：${totalAvail}`,
      ].filter(Boolean);
      const items = [
        `<span class="sr-res-item">${renderResIcon(11, "power")}<span class="sr-res-lbl">开拓力</span><span class="sr-res-val">${cur}/${mx}</span></span>`,
      ];
      if (resv != null) {
        items.push(`<span class="sr-res-item">${renderResIcon(12, "reserved")}<span class="sr-res-lbl">后备</span><span class="sr-res-val">${resv}</span></span>`);
      }
      if (fuel != null) {
        items.push(`<span class="sr-res-item">${renderResIcon(201, "fuel")}<span class="sr-res-lbl">燃料</span><span class="sr-res-val">${fuel}</span></span>`);
      }
      if (jade != null) {
        items.push(`<span class="sr-res-item">${renderResIcon(1, "jade")}<span class="sr-res-lbl">星琼</span><span class="sr-res-val">${jade}</span></span>`);
      }
      resourceBarHtml = `<div class="sr-resource-bar" title="${esc(tipParts.join(" · "))}">${items.join('<span class="sr-res-div"></span>')}</div>`;
    }

    panel.innerHTML = `
      <div class="info-card">
        <h3>StarRailCore 共享数据底库 ${cp.version ? `<span class="tag tag-accent">v${esc(cp.version)}</span>` : ""}</h3>
        <div class="stat-row">
          <div class="stat-box"><div class="stat-num">${st.characters || 0}</div><div class="stat-lbl">角色</div></div>
          <div class="stat-box"><div class="stat-num">${st.lightCones || 0}</div><div class="stat-lbl">光锥</div></div>
          <div class="stat-box"><div class="stat-num">${st.relics || 0}</div><div class="stat-lbl">遗器</div></div>
          <div class="stat-box"><div class="stat-num">${st.items || 0}</div><div class="stat-lbl">材料</div></div>
        </div>
        <div class="pack-list">${packRowsHtml}</div>
        <div class="kv-list" style="margin-top:12px;">
          <div class="kv"><span class="k">状态</span><span class="v">${d.ready ? "已就绪" : "未就绪"}</span></div>
          <div class="kv"><span class="k">共享根目录</span><span class="v">${esc(d.dataRoot || "—")}</span></div>
          <div class="kv"><span class="k">底库路径</span><span class="v">${esc(d.effectiveDataDir || d.dataDir || "—")}</span></div>
          <div class="kv"><span class="k">更新时间</span><span class="v">${esc(cp.updatedAt || st.updatedAt || "—")}</span></div>
        </div>
      </div>

      <div class="info-card">
        <h3>共享用户存档（背包 / 开拓力 / 刷取计划）</h3>
        ${resourceBarHtml}
        <div class="kv-list">
          <div class="kv"><span class="k">背包库存</span><span class="v">${inv.exists ? `已同步（${inv.itemCount || 0} 项）` : "尚未生成"}</span></div>
          ${resourceBarHtml ? "" : `<div class="kv"><span class="k">开拓力</span><span class="v">${esc(inv.staminaText || "—")}</span></div>`}
          <div class="kv"><span class="k">刷取计划</span><span class="v">${fp.exists ? `已就绪（${fp.rows || 0} 条路线）` : "尚未生成"}</span></div>
          <div class="kv"><span class="k">最近写入</span><span class="v">${esc(inv.updatedAt || "—")}</span></div>
          <div class="kv"><span class="k">文件路径</span><span class="v">${esc(inv.path || "—")}</span></div>
        </div>
      </div>
    `;
  }

  /* ---------- 设置页渲染 ---------- */
  function renderSettings() {
    const mode = state.settings?.defaultOpenMode || "embedded";
    $$("#open-mode-cards .mode-card").forEach((c) => {
      c.classList.toggle("active", c.dataset.openMode === mode);
    });
    $("#about-hub-dir").textContent = state.hubParentDir || "";
  }

  function renderMirrors() {
    const m = state.mirrors;
    if (!m) return;

    const desc = $("#mirror-strategy-desc");
    if (m.selectedId && m.selectedId !== "auto") {
      desc.textContent = `手动锁定：${m.selectedId}（失败时仍会自动回退备用源）`;
    } else {
      desc.textContent = "自动选优：优先选择最近测速延迟最低的可用节点。";
    }

    const tbody = $("#mirror-tbody");
    tbody.innerHTML = (m.sources || []).map((s) => {
      const isSelected = m.selectedId === s.id;
      const isBest = m.bestId === s.id;
      let statusHtml = `<span style="color:var(--muted)">未测速</span>`;
      if (!s.enabled) {
        statusHtml = `<span style="color:var(--muted-2)">未启用</span>`;
      } else if (s.ok === true) {
        statusHtml = `<span style="color:var(--ok);font-weight:600;">● ${s.latencyMs} ms</span>`;
      } else if (s.ok === false) {
        statusHtml = `<span style="color:var(--danger);">✕ ${esc(s.error || "不可达")}</span>`;
      }

      const btn = !s.enabled
        ? `<button class="btn btn-ghost btn-sm" disabled>未启用</button>`
        : isSelected
          ? `<span class="tag tag-accent">已锁定</span>`
          : `<button class="btn btn-ghost btn-sm" data-select-mirror="${esc(s.id)}">锁定</button>`;

      return `
        <tr>
          <td>
            <strong>${esc(s.name)}</strong>
            ${isBest ? `<span class="tag tag-running" style="margin-left:6px;">优选</span>` : ""}
          </td>
          <td><code>${esc(s.kind)}</code></td>
          <td>${statusHtml}</td>
          <td class="r">${btn}</td>
        </tr>
      `;
    }).join("");
  }

  /* ---------- 渐进式数据刷新 ---------- */
  async function refreshModules() {
    try {
      const mods = await api("/api/modules");
      state.modules = mods.modules || [];
      renderAllModulesViews();
    } catch (_) {}
  }

  async function loadAll() {
    const jobs = [
      api("/api/status").then((st) => {
        const ver = st.version || "0.2.0";
        state.appVersion = ver;
        $("#tb-version").textContent = `v${ver}`;
        const topVer = $("#tb-ver-txt");
        if (topVer) topVer.textContent = `v${ver}`;
        state.hubParentDir = st.hubParentDir || "";
        renderSettings();
      }),
      api("/api/settings").then((cfg) => {
        state.settings = {
          defaultOpenMode: cfg.defaultOpenMode || "embedded",
          sidebarCompact: Boolean(cfg.sidebarCompact),
        };
        applySidebarCompact();
        renderSettings();
      }),
      api("/api/modules").then((mods) => {
        state.modules = mods.modules || [];
        renderAllModulesViews();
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

  async function pollTasks() {
    try {
      const prevActive = state.tasks.filter((t) => t.status === "running").length;
      const tRes = await api("/api/tasks");
      state.tasks = tRes.tasks || [];
      renderTasks();
      const nowActive = state.tasks.filter((t) => t.status === "running").length;
      if (prevActive > 0 && nowActive < prevActive) {
        const [mods, dh] = await Promise.all([api("/api/modules"), api("/api/datahub")]);
        state.modules = mods.modules || [];
        state.datahub = dh;
        renderAllModulesViews();
        renderDatahub();
      }
    } catch (_) {}
  }

  /* ---------- 标签页右键菜单 ---------- */
  function hideCtxMenu() {
    $("#tab-ctx-menu").hidden = true;
    state.ctxTabId = "";
  }

  function showCtxMenu(x, y, modId) {
    state.ctxTabId = modId;
    const menu = $("#tab-ctx-menu");
    menu.hidden = false;
    const mw = menu.offsetWidth || 168;
    const mh = menu.offsetHeight || 140;
    const left = Math.min(x, window.innerWidth - mw - 8);
    const top = Math.min(y, window.innerHeight - mh - 8);
    menu.style.left = `${Math.max(6, left)}px`;
    menu.style.top = `${Math.max(6, top)}px`;
  }

  /* ---------- 事件绑定 ---------- */
  function bindEvents() {
    // 窗口三键
    $("#win-min").addEventListener("click", () => window.pywebview?.api?.minimize());
    $("#win-max").addEventListener("click", () => window.pywebview?.api?.toggle_maximize());
    $("#win-close").addEventListener("click", () => window.pywebview?.api?.close());

    // 侧边栏导航 & 折叠切换
    $$(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    $("#btn-toggle-sidebar").addEventListener("click", async () => {
      const next = !state.settings.sidebarCompact;
      state.settings.sidebarCompact = next;
      applySidebarCompact();
      api("/api/settings", { method: "POST", body: { sidebarCompact: next } }).catch(() => {});
    });

    // 顶栏标签页：点击切换、点 × 关闭、中键关闭、右键菜单
    const strip = $("#tab-strip");
    strip.addEventListener("click", (e) => {
      const closeBtn = e.target.closest("[data-tab-close]");
      if (closeBtn) {
        e.stopPropagation();
        closeEmbedded(closeBtn.dataset.tabClose);
        return;
      }
      const tab = e.target.closest("[data-tab-id]");
      if (tab) {
        switchView("embed", tab.dataset.tabId);
      }
    });
    strip.addEventListener("auxclick", (e) => {
      if (e.button !== 1) return;
      const tab = e.target.closest("[data-tab-id]");
      if (tab) {
        e.preventDefault();
        closeEmbedded(tab.dataset.tabId);
      }
    });
    strip.addEventListener("contextmenu", (e) => {
      const tab = e.target.closest("[data-tab-id]");
      if (!tab) return;
      e.preventDefault();
      showCtxMenu(e.clientX, e.clientY, tab.dataset.tabId);
    });

    $("#tab-ctx-menu").addEventListener("click", (e) => {
      const item = e.target.closest("[data-ctx]");
      if (!item || !state.ctxTabId) return;
      const mid = state.ctxTabId;
      const act = item.dataset.ctx;
      hideCtxMenu();
      if (act === "popout") popoutModule(mid);
      else if (act === "reload") {
        const entry = state.embeddedFrames[mid];
        if (entry) entry.frameEl.src = entry.url;
      } else if (act === "close") closeEmbedded(mid);
      else if (act === "close-others") closeOtherTabs(mid);
    });
    document.addEventListener("click", hideCtxMenu);
    window.addEventListener("blur", hideCtxMenu);

    // 顶栏右侧快捷按钮（刷新 & 弹出独立窗口）
    $("#btn-embed-reload").addEventListener("click", () => {
      const entry = state.embeddedFrames[state.activeEmbedId];
      if (entry) entry.frameEl.src = entry.url;
    });
    $("#btn-embed-popout").addEventListener("click", () => {
      if (state.activeEmbedId) popoutModule(state.activeEmbedId);
    });

    // 我的模块：大图标磁贴点击启动 / 右上角 ↗ 弹出独立窗口
    $("#launcher-grid").addEventListener("click", (e) => {
      const pop = e.target.closest("[data-tile-popout]");
      if (pop) {
        e.stopPropagation();
        popoutModule(pop.dataset.tilePopout);
        return;
      }
      const tile = e.target.closest("[data-tile-open]");
      if (tile) {
        openModule(tile.dataset.tileOpen);
      }
    });

    // 模块商店筛选 & 列表操作
    $("#filter-bar").addEventListener("click", (e) => {
      const chip = e.target.closest(".chip");
      if (!chip) return;
      state.filter = chip.dataset.filter;
      $$("#filter-bar .chip").forEach((c) => c.classList.toggle("active", c === chip));
      renderStore();
    });

    $("#btn-refresh-modules").addEventListener("click", refreshModules);
    $("#btn-check-all").addEventListener("click", async () => {
      try {
        await api("/api/modules/check-updates", { method: "POST" });
        await refreshModules();
        toast("已完成版本检查", "ok");
      } catch (e) {
        toast(e.message, "err");
      }
    });

    $("#store-list").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-act]");
      if (!btn || btn.disabled) return;
      const act = btn.dataset.act;
      const id = btn.dataset.id;

      try {
        if (act === "open") {
          await openModule(id);
        } else if (act === "install") {
          await api(`/api/modules/${id}/install`, { method: "POST" });
          toast("已加入下载队列", "ok");
          switchView("tasks");
          pollTasks();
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
          const res = await api(`/api/modules/${id}/import`, { method: "POST", body: { zipPath } });
          toast(`导入成功：${res.name} v${res.version}`, "ok");
          loadAll();
        } else if (act === "uninstall") {
          if (!window.confirm(`确认卸载模块「${id}」？此操作会删除其安装目录。`)) return;
          if (state.embeddedFrames[id]) {
            await closeEmbedded(id);
          }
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
        pollTasks();
        return;
      }
      const rbtn = e.target.closest("button[data-retry-mod]");
      if (rbtn) {
        const modId = rbtn.dataset.retryMod;
        const action = rbtn.dataset.retryAction || "install";
        if (modId === "core" || action === "sync") {
          const packsRaw = (rbtn.dataset.retryPacks || "").trim();
          const packs = packsRaw ? packsRaw.split(",").filter(Boolean) : undefined;
          await api("/api/coredata/sync", {
            method: "POST",
            body: { packs, switchMirror: true },
          }).catch((err) => toast(err.message, "err"));
        } else {
          await api(`/api/modules/${modId}/install`, {
            method: "POST",
            body: { switchMirror: true },
          }).catch((err) => toast(err.message, "err"));
        }
        toast("已切换镜像并重新启动下载", "ok");
        pollTasks();
      }
    });

    // 共享数据页按钮
    $("#btn-refresh-datahub").addEventListener("click", async () => {
      state.datahub = await api("/api/datahub");
      renderDatahub();
      toast("已刷新共享数据状态", "ok");
    });

    $("#btn-sync-coredata").addEventListener("click", async () => {
      try {
        await api("/api/coredata/sync", { method: "POST", body: {} });
        toast("已加入 StarRailCore 底库同步队列", "ok");
        switchView("tasks");
        pollTasks();
      } catch (e) {
        toast(e.message, "err");
      }
    });

    $("#datahub-panel").addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-sync-pack]");
      if (!btn) return;
      const pid = btn.dataset.syncPack;
      try {
        await api("/api/coredata/sync", { method: "POST", body: { packs: [pid] } });
        toast(`已加入分包 ${pid} 同步队列`, "ok");
        switchView("tasks");
        pollTasks();
      } catch (err) {
        toast(err.message, "err");
      }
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
        folder = window.prompt("请输入生态共享数据目录路径（建议非 C 盘）：", state.datahub?.dataRoot || "") || "";
      }
      if (!folder) return;
      try {
        state.datahub = await api("/api/datahub/set-root", { method: "POST", body: { dataRoot: folder } });
        renderDatahub();
        toast("已更新共享数据目录", "ok");
      } catch (e) {
        toast(e.message, "err");
      }
    });

    // 设置页：默认打开方式
    $("#open-mode-cards").addEventListener("click", async (e) => {
      const card = e.target.closest("[data-open-mode]");
      if (!card) return;
      const mode = card.dataset.openMode;
      try {
        state.settings = {
          ...state.settings,
          ...(await api("/api/settings", { method: "POST", body: { defaultOpenMode: mode } })),
        };
        renderSettings();
        toast(mode === "embedded" ? "已设为默认内嵌标签页" : "已设为默认独立窗口打开", "ok");
      } catch (err) {
        toast(err.message, "err");
      }
    });

    // 设置页：镜像测速与选择
    $("#btn-probe-mirrors").addEventListener("click", async () => {
      try {
        state.mirrors = await api("/api/mirrors/probe", { method: "POST" });
        renderMirrors();
        toast("镜像测速完成", "ok");
      } catch (e) {
        toast(e.message, "err");
      }
    });
    $("#btn-mirror-auto").addEventListener("click", async () => {
      state.mirrors = await api("/api/mirrors/select", { method: "POST", body: { id: "auto" } });
      renderMirrors();
      toast("已恢复自动选优", "ok");
    });
    $("#btn-refresh-mirror-cfg").addEventListener("click", async () => {
      try {
        state.mirrors = await api("/api/mirrors/refresh", { method: "POST" });
        renderMirrors();
        toast("镜像表已更新", "ok");
      } catch (e) {
        toast(e.message, "err");
      }
    });
    $("#mirror-tbody").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-select-mirror]");
      if (!btn) return;
      state.mirrors = await api("/api/mirrors/select", { method: "POST", body: { id: btn.dataset.selectMirror } });
      renderMirrors();
      toast(`已锁定节点：${btn.dataset.selectMirror}`, "ok");
    });

    $("#btn-open-hub").addEventListener("click", async () => {
      await api("/api/open-dir", { method: "POST", body: { path: state.hubParentDir } }).catch((e) => toast(e.message, "err"));
    });

    // 本体自更新入口（顶栏版本号徽标 + 设置页「关于与本体更新」）
    $("#tb-ver-badge")?.addEventListener("click", () => openSelfUpdateModal());
    $("#btn-app-check")?.addEventListener("click", () => checkSelfUpdate(true));
    $("#btn-app-update")?.addEventListener("click", () => openSelfUpdateModal(true));
    $("#btn-modal-su-close")?.addEventListener("click", () => closeSelfUpdateModal());
    $("#modal-self-update")?.addEventListener("click", (e) => {
      if (e.target === $("#modal-self-update")) closeSelfUpdateModal();
    });

    // 自更新操作委托（弹窗与设置内联面板共用）
    const handleSelfUpdateAction = async (e) => {
      const actBtn = e.target.closest("[data-su-act]");
      if (!actBtn) return;
      const act = actBtn.dataset.suAct;
      if (act === "check") {
        await checkSelfUpdate(true);
      } else if (act === "update") {
        await startSelfUpdate(false);
      } else if (act === "retry") {
        await startSelfUpdate(true);
      } else if (act === "cancel") {
        await api("/api/app/update/cancel", { method: "POST" }).catch((err) => toast(err.message, "err"));
        await pollSelfUpdateStatus();
      } else if (act === "restart") {
        actBtn.disabled = true;
        actBtn.textContent = "正在安全重启…";
        await api("/api/app/restart", { method: "POST" }).catch((err) => {
          actBtn.disabled = false;
          actBtn.textContent = "立即安全重启";
          toast(err.message, "err");
        });
      } else if (act === "open-release") {
        const url = actBtn.dataset.url || state.selfUpdateCheck?.releaseUrl || "https://github.com/MingShengZouZu/StarRailToolbox/releases/latest";
        await api("/api/open-url", { method: "POST", body: { url } }).catch((err) => toast(err.message, "err"));
      } else if (act === "sync-core") {
        closeSelfUpdateModal();
        try {
          await api("/api/coredata/sync", { method: "POST", body: {} });
          toast("已启动 StarRailCore 底库同步", "ok");
          switchView("tasks");
          pollTasks();
        } catch (err) {
          toast(err.message, "err");
        }
      } else if (act === "change-dataroot") {
        closeSelfUpdateModal();
        $("#btn-set-dataroot")?.click();
      }
    };
    $("#modal-self-update")?.addEventListener("click", handleSelfUpdateAction);
    $("#self-update-inline")?.addEventListener("click", handleSelfUpdateAction);
  }

  /* ---------- 本体自更新闭环（对齐 CONTRACT.md §5.4） ---------- */
  function buildSelfUpdateProgressHtml(st) {
    if (!st || st.status === "idle") return "";
    const stageBadge = {
      connecting: "连接镜像",
      downloading: "下载中",
      verifying: "SHA256 校验",
      extracting: "备份并应用补丁",
      done: "已完成",
      error: "失败",
      cancelled: "已取消",
    };
    const stage = st.stage || "connecting";
    const isRunning = st.status === "running" && !st.done;
    const isError = st.status === "error" || stage === "error";
    const isCancelled = st.status === "cancelled" || stage === "cancelled";
    const dlDone = Number(st.downloadedBytes || 0);
    const dlTotal = Number(st.totalBytes || 0);
    const speedBps = Number(st.speedBps || 0);
    const pct = Math.max(0, Math.min(100, Number(st.percent || 0)));
    const indeterminate = isRunning && (
      stage === "connecting" || stage === "verifying" || stage === "extracting" || (stage === "downloading" && dlTotal <= 0 && pct <= 0)
    );
    const sizeText = dlTotal > 0 ? `${fmtBytes(dlDone)} / ${fmtBytes(dlTotal)}` : (dlDone > 0 ? fmtBytes(dlDone) : "");
    const speedText = speedBps > 0 ? `${fmtBytes(speedBps)}/s` : "";
    const pctText = indeterminate ? "…" : `${pct.toFixed(1)}%`;
    const statsText = [sizeText, speedText, pctText].filter(Boolean).join(" · ");
    const labelText = st.error ? `错误：${st.error}` : (st.stageLabel || stageBadge[stage] || "");
    const stageCls = isError ? "tag tag-error" : (stage === "done" ? "tag tag-running" : "tag");

    return `
      <div class="task-card${isError ? " is-error" : ""}">
        <div class="task-top">
          <div class="task-head">
            <span class="${stageCls}">${esc(stageBadge[stage] || stage)}</span>
            ${st.mirror ? `<span class="tag tag-mirror">${esc(st.mirror)}</span>` : ""}
          </div>
          <div class="task-actions">
            ${isRunning ? `<button class="btn btn-danger btn-sm" data-su-act="cancel">取消</button>` : ""}
            ${(isError || isCancelled) ? `<button class="btn btn-ghost btn-sm" data-su-act="retry">切换镜像重试</button>` : ""}
            ${st.needRestart ? `<button class="btn btn-primary btn-sm" data-su-act="restart">立即安全重启</button>` : ""}
          </div>
        </div>
        <div class="progress-track">
          <div class="progress-fill${indeterminate ? " is-indeterminate" : ""}${isError ? " is-error" : ""}" style="width:${pct.toFixed(1)}%"></div>
        </div>
        <div class="task-meta">
          <span class="task-label${isError ? " is-error" : ""}" title="${esc(labelText)}">${esc(labelText)}</span>
          <span class="task-stats">${esc(statsText)}</span>
        </div>
      </div>
    `;
  }

  function renderSelfUpdateUI() {
    const info = state.selfUpdateCheck;
    const st = state.selfUpdateState;
    const hasUpdate = Boolean(info && info.ok && info.hasUpdate);

    // 顶栏与侧栏星轨金点（静默提示，不弹窗强行打断）
    $("#dot-app-update-top").hidden = !hasUpdate;
    $("#dot-app-update-nav").hidden = !hasUpdate;
    $("#tb-ver-badge")?.classList.toggle("has-update", hasUpdate);

    // 设置页「关于与本体更新」摘要
    const pill = $("#about-update-status");
    const updBtn = $("#btn-app-update");
    if (pill) {
      pill.classList.toggle("has-update", hasUpdate);
      if (!info) {
        pill.textContent = "等待检测版本";
      } else if (!info.ok) {
        pill.textContent = "暂无法连接 GitHub";
      } else if (hasUpdate) {
        pill.textContent = info.devMode
          ? `发现新版 v${info.latestVersion}（开发仓请 git pull）`
          : `发现新版本 v${info.latestVersion}`;
      } else {
        pill.textContent = "已是最新版本";
      }
    }
    if (updBtn) {
      updBtn.hidden = !(hasUpdate && !info.devMode);
    }

    // 设置页内联进度面板
    const inlineBox = $("#self-update-inline");
    if (inlineBox) {
      if (st && st.status !== "idle") {
        inlineBox.hidden = false;
        inlineBox.innerHTML = buildSelfUpdateProgressHtml(st);
      } else {
        inlineBox.hidden = true;
        inlineBox.innerHTML = "";
      }
    }

    // §8.6.2 极简更新双卡片模态弹窗渲染（① 软件本体 + ② StarRailCore 底库）
    const modal = $("#modal-self-update");
    if (modal && !modal.hidden) {
      const verLine = $("#modal-su-ver-line");
      const body = $("#modal-su-body");
      const foot = $("#modal-su-foot");
      const curVer = info?.currentVersion || state.appVersion;
      if (verLine) {
        verLine.textContent = hasUpdate
          ? `当前版本 v${curVer}  →  最新版本 v${info.latestVersion}`
          : `当前版本 v${curVer}`;
      }

      const appCardLines = [];
      if (!info) {
        appCardLines.push(`<div style="font-size:12.5px;color:var(--sr-dim);">正在查询 GitHub Releases 最新版本…</div>`);
      } else if (!info.ok) {
        appCardLines.push(`<div class="task-label is-error">${esc(info.error || "检查更新失败")}</div>`);
      } else if (!hasUpdate) {
        appCardLines.push(`<div style="font-size:12.5px;color:var(--sr-txt-2);">已是最新版本 <strong>v${esc(curVer)}</strong>，无需更新。</div>`);
      } else {
        if (info.devMode) {
          appCardLines.push(`<div class="tag tag-accent" style="align-self:flex-start;">检测到开发仓（含 .git），请使用 git pull 更新</div>`);
        } else if (!info.hasPatch) {
          appCardLines.push(`<div style="font-size:12.5px;color:var(--sr-warn);">v${esc(info.latestVersion)} 无增量补丁包，请前往下载最新完整绿色包。</div>`);
        } else {
          const sizeHint = info.patchSize ? `（${fmtBytes(info.patchSize)}，SHA256 校验与失败自动回滚）` : "";
          appCardLines.push(`<div style="font-size:12.5px;color:var(--sr-txt-2);">可用增量补丁 <code>${esc(info.patchName)}</code> ${esc(sizeHint)}</div>`);
        }
        if (info.releaseNotes) {
          appCardLines.push(`<div class="modal-notes">${esc(info.releaseNotes)}</div>`);
        }
      }
      if (st && st.status !== "idle") {
        appCardLines.push(buildSelfUpdateProgressHtml(st));
      }

      // 卡片 ②：StarRailCore 底库版本与三包就绪徽章
      const cp = state.datahub?.corePacks || {};
      const packs = cp.packs || [];
      const coreVerText = cp.version ? `v${cp.version}` : "未就绪";
      const packBadgesHtml = packs.length
        ? packs.map((p) => `<span class="tag ${p.installed ? "tag-running" : ""}">${esc(p.id)}${p.installed ? " ✓" : " 未装"}</span>`).join("")
        : `<span class="tag">等待检测</span>`;

      body.innerHTML = `
        <div class="su-dual-cards">
          <div class="su-card">
            <div class="su-card-head">
              <div class="su-card-title">
                <span>① 软件本体</span>
                <span class="tag tag-accent">v${esc(curVer)}</span>
              </div>
              ${hasUpdate ? `<span class="tag tag-update">新版 v${esc(info.latestVersion)}</span>` : `<span class="tag tag-running">最新</span>`}
            </div>
            ${appCardLines.join("")}
          </div>

          <div class="su-card">
            <div class="su-card-head">
              <div class="su-card-title">
                <span>② StarRailCore 底库</span>
                <span class="tag">${esc(coreVerText)}</span>
              </div>
              <div class="su-card-actions">
                <button class="btn btn-ghost btn-sm" data-su-act="change-dataroot">切换目录</button>
                <button class="btn btn-ghost btn-sm" data-su-act="sync-core">同步底库</button>
              </div>
            </div>
            <div class="su-pack-badges">${packBadgesHtml}</div>
          </div>
        </div>
      `;

      const isRunning = Boolean(st && st.status === "running" && !st.done);
      const btns = [];
      btns.push(`<button class="btn btn-ghost btn-sm" data-su-act="check" ${isRunning ? "disabled" : ""}>重新检测</button>`);
      if (st?.needRestart) {
        btns.push(`<button class="btn btn-primary btn-sm" data-su-act="restart">立即安全重启</button>`);
      } else if (hasUpdate && !info.devMode) {
        if (info.hasPatch) {
          btns.push(`<button class="btn btn-primary btn-sm" data-su-act="update" ${isRunning ? "disabled" : ""}>${isRunning ? "更新中…" : "一键增量更新"}</button>`);
        } else {
          btns.push(`<button class="btn btn-primary btn-sm" data-su-act="open-release" data-url="${esc(info.releaseUrl || "")}">前往下载完整包 ↗</button>`);
        }
      }
      foot.innerHTML = btns.join("");
    }
  }

  async function checkSelfUpdate(force = false) {
    try {
      const res = await fetch(`/api/app/check${force ? "?force=1" : ""}`);
      const data = await res.json().catch(() => ({ ok: false, error: "响应解析失败" }));
      state.selfUpdateCheck = data;
      renderSelfUpdateUI();
      if (force) {
        if (!data.ok) {
          toast(data.error || "检查更新失败", "err");
        } else if (data.hasUpdate) {
          toast(`发现 StarRailToolbox 新版本 v${data.latestVersion}`, "ok");
        } else {
          toast(`当前已是最新版本 v${data.currentVersion}`, "ok");
        }
      }
    } catch (e) {
      if (force) toast(e.message || "检查更新失败", "err");
    }
  }

  async function pollSelfUpdateStatus() {
    try {
      const st = await api("/api/app/update/status");
      state.selfUpdateState = st;
      renderSelfUpdateUI();
      if (st.status !== "running" || st.done) {
        if (state.selfUpdateTimer) {
          clearInterval(state.selfUpdateTimer);
          state.selfUpdateTimer = null;
        }
      }
    } catch (_) {}
  }

  async function startSelfUpdate(switchMirror = false) {
    try {
      const st = await api("/api/app/update", { method: "POST", body: { switchMirror } });
      state.selfUpdateState = st;
      renderSelfUpdateUI();
      if (!state.selfUpdateTimer) {
        state.selfUpdateTimer = setInterval(pollSelfUpdateStatus, 250);
      }
    } catch (e) {
      toast(e.message || "启动更新失败", "err");
    }
  }

  function openSelfUpdateModal(autoStart = false) {
    const modal = $("#modal-self-update");
    if (!modal) return;
    modal.hidden = false;
    renderSelfUpdateUI();
    if (!state.selfUpdateCheck) {
      checkSelfUpdate(false);
    }
    if (autoStart && state.selfUpdateCheck?.hasUpdate && state.selfUpdateCheck?.hasPatch && !state.selfUpdateCheck?.devMode) {
      startSelfUpdate(false);
    }
  }

  function closeSelfUpdateModal() {
    const modal = $("#modal-self-update");
    if (modal) modal.hidden = true;
  }

  bindEvents();
  loadAll();
  setTimeout(() => checkSelfUpdate(false), 1800);
  setInterval(pollTasks, 1200);
  setInterval(async () => {
    if (state.view !== "settings") return;
    try {
      state.mirrors = await api("/api/mirrors");
      renderMirrors();
    } catch (_) {}
  }, 8000);
})();
