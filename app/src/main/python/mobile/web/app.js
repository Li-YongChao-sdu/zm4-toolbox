/* 造梦西游4 工具箱 · 手机版前端（无构建步骤，直接跑） */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const store = {
    pin: localStorage.getItem("zm4.pin") || "",
    mode: "cookie",
  };

  let state = null;
  let taskSignature = "";
  let autoScroll = true;
  let currentView = "home";
  let viewScroll = {};
  let wasBusy = false;
  let drawerPref = null;   // null / "open" / "closed"

  // ------------------------------------------------------------------ 网络
  async function api(path, body) {
    const headers = { "Content-Type": "application/json" };
    if (store.pin) headers["X-ZM4-PIN"] = store.pin;
    const response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body || {}),
      cache: "no-store",
    });
    if (response.status === 401) {
      const pin = window.prompt("请输入访问 PIN（服务端窗口里有显示）", store.pin || "");
      if (pin) {
        store.pin = pin.trim();
        localStorage.setItem("zm4.pin", store.pin);
        return api(path, body);
      }
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || "HTTP " + response.status);
    }
    return data;
  }

  // ------------------------------------------------------------------ 提示
  function toast(text, kind = "") {
    const host = $("#toast-host");
    const el = document.createElement("div");
    el.className = "toast " + kind;
    el.textContent = text;
    host.appendChild(el);
    setTimeout(() => {
      el.style.transition = "opacity .25s";
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 260);
    }, 2600);
  }

  // ------------------------------------------------------------------ 日志
  function appendLogLine(box, event, time) {
    if (!box) return;
    const empty = $(".log-empty", box);
    if (empty) empty.remove();
    const line = document.createElement("div");
    line.className = "log-line " + (event.level || "info");
    const stamp = document.createElement("time");
    stamp.textContent = time;
    const text = document.createElement("span");
    text.textContent = event.text;
    line.append(stamp, text);
    box.appendChild(line);
    while (box.childElementCount > 800) box.firstElementChild.remove();
  }

  function appendLog(event) {
    const time = event.time || new Date().toLocaleTimeString("zh-CN", { hour12: false });
    appendLogLine($("#log-box"), event, time);
    appendLogLine($("#mini-log"), event, time);
    const last = $("#drawer-last");
    if (last) {
      last.textContent = time + " " + String(event.text || "").replace(/\s+/g, " ").slice(0, 90);
    }
    const box = $("#log-box");
    if (autoScroll && box) box.scrollTop = box.scrollHeight;
    const mini = $("#mini-log");
    const drawer = $("#log-drawer");
    if (mini && drawer && drawer.classList.contains("is-open")) {
      mini.scrollTop = mini.scrollHeight;
    }
  }

  function clearLogs() {
    const box = $("#log-box");
    if (box) box.innerHTML = '<div class="log-empty">还没有日志</div>';
    const mini = $("#mini-log");
    if (mini) mini.innerHTML = "";
    const last = $("#drawer-last");
    if (last) last.textContent = "等待操作";
  }

  // ------------------------------------------------------------------ 渲染
  function render() {
    if (!state) return;

    // 顶部状态
    const subtitle = $("#subtitle");
    const parts = [];
    if (state.demo) parts.push("演示模式");
    if (state.loggedIn) parts.push("已登录 " + (state.username || ""));
    else parts.push("未登录");
    subtitle.textContent = parts.join(" · ");
    subtitle.className = "online";

    $("#demo-badge").textContent = state.demo ? "演示" : "正式";
    $("#demo-badge").className = "badge " + (state.demo ? "demo" : "ok");
    $("#demo-banner").classList.toggle("hidden", !state.demo);
    document.title = state.demo ? "造梦西游4 工具箱（演示模式）" : "造梦西游4 工具箱";

    // 登录 / 账号卡片
    $("#login-card").classList.toggle("hidden", state.loggedIn);
    $("#account-card").classList.toggle("hidden", !state.loggedIn);
    $("#save-card").classList.toggle("hidden", !state.loggedIn);
    $("#player-card").classList.toggle("hidden", !state.loggedIn);

    if (state.loggedIn) {
      $("#account-name").textContent = state.username || "—";
      $("#account-uid").textContent = state.uid || "—";
      $("#account-slot").textContent = state.slot === null || state.slot === undefined
        ? "未选择" : "槽" + state.slot;
      renderSaves();
      renderPlayer();
    }

    renderTasks();
    renderRunning();
    $$(".fbtn").forEach((button) => {
      button.disabled = Boolean(state.busy) || button.dataset.disabled === "1";
    });
    $$("#btn-slot-probe, #btn-saves-refresh").forEach((button) => {
      button.disabled = Boolean(state.busy);
    });
    $("#task-count").textContent = state.tasks ? state.tasks.length + " 项" : "";
  }

  function renderSaves() {
    const list = $("#save-list");
    list.innerHTML = "";
    (state.saves || []).forEach((save) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip" + (save.index === state.slot ? " is-active" : "");
      chip.disabled = Boolean(save.unavailable || save.empty);
      const name = document.createElement("strong");
      name.textContent = save.name || "未知";
      const meta = document.createElement("span");
      if (save.empty || save.unavailable) {
        meta.textContent = save.empty ? "空存档" : "读取失败";
      } else {
        const parts = ["槽" + save.index];
        if (save.profession && save.profession !== save.name) parts.push(save.profession);
        parts.push("Lv." + save.level);
        meta.textContent = parts.join(" · ");
      }
      chip.append(name, meta);
      chip.addEventListener("click", () => selectSlot(save.index));
      list.appendChild(chip);
    });
    if (!list.children.length) {
      list.innerHTML = '<p class="muted">没有读到存档，可以用上面的「读取该槽」手动读取</p>';
    }
  }

  function renderPlayer() {
    const player = state.player || {};
    const stats = [
      ["角色", player.name || "—"],
      ["等级", player.level || "—"],
      ["点券", player.gem === undefined || player.gem === null ? "—" : player.gem],
      ["灵魂", player.spirit === undefined || player.spirit === null ? "—" : player.spirit],
      ["VIP", player.vip === undefined || player.vip === null ? "—" : player.vip],
    ];
    const host = $("#player-stats");
    host.innerHTML = "";
    stats.forEach(([label, value]) => {
      const cell = document.createElement("div");
      cell.className = "stat";
      cell.innerHTML = '<div class="label"></div><div class="value"></div>';
      $(".label", cell).textContent = label;
      $(".value", cell).textContent = value;
      host.appendChild(cell);
    });
  }

  function renderTasks() {
    if (!state.tasks) return;
    const signature = state.tasks.map((task) => task.id).join(",");
    if (signature !== taskSignature) {
      taskSignature = signature;
      const list = $("#task-list");
      list.innerHTML = "";
      let group = "";
      state.tasks.forEach((task) => {
        if (task.group !== group) {
          group = task.group;
          const title = document.createElement("div");
          title.className = "group-title";
          title.textContent = group;
          list.appendChild(title);
        }
        list.appendChild(buildTask(task));
      });
    }
    // 忙碌状态下的按钮可用性
    const busy = Boolean(state.busy);
    $$("#task-list button[data-run]").forEach((btn) => {
      btn.disabled = busy || !state.loggedIn;
      btn.textContent = btn.dataset.running === "1" ? "运行中" : "运行";
    });
    $$("#task-list .task").forEach((card) => {
      card.classList.toggle("is-running", card.dataset.id === state.running);
    });
  }

  function buildTask(task) {
    const card = document.createElement("div");
    card.className = "task";
    card.dataset.id = task.id;

    const main = document.createElement("div");
    main.className = "task-main";
    const title = document.createElement("h3");
    title.textContent = task.name;
    const desc = document.createElement("p");
    desc.textContent = task.desc || "";
    main.append(title, desc);

    const actions = document.createElement("div");
    actions.className = "task-actions";

    (task.params || []).forEach((param) => {
      const wrap = document.createElement("label");
      wrap.className = "param";
      wrap.textContent = param.label || param.key;
      const input = document.createElement("input");
      input.type = param.type === "number" ? "number" : "text";
      input.inputMode = "numeric";
      input.value = param.default === undefined || param.default === null ? "" : param.default;
      input.dataset.param = param.key;
      if (param.hint) input.title = param.hint;
      wrap.appendChild(input);
      actions.appendChild(wrap);
    });

    const run = document.createElement("button");
    run.type = "button";
    run.dataset.run = task.id;
    run.textContent = "运行";
    actions.appendChild(run);

    card.append(main, actions);
    return card;
  }

  function openDrawer(open) {
    const drawer = $("#log-drawer");
    if (!drawer) return;
    drawer.classList.toggle("is-open", Boolean(open));
    if (open) {
      const mini = $("#mini-log");
      if (mini) mini.scrollTop = mini.scrollHeight;
    }
  }

  function renderRunning() {
    const busy = Boolean(state && state.busy);
    const spinner = $("#drawer-spinner");
    const stop = $("#btn-stop");
    const title = $("#drawer-title");
    if (spinner) spinner.classList.toggle("hidden", !busy);
    if (stop) stop.classList.toggle("hidden", !busy);
    if (title) title.textContent = busy && state.running ? "正在执行：" + state.running : "运行日志";
    if (busy && !wasBusy && drawerPref !== "closed") openDrawer(true);
    wasBusy = busy;
  }

  // ------------------------------------------------------------------ 动作
  async function selectSlot(index) {
    if (state && state.busy) return toast("任务运行中不能切换存档", "warn");
    try {
      const data = await api("/api/slot", { index });
      if (data.state) applyState(data.state);
      else refresh();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function login() {
    const mode = store.mode;
    const payload = { mode };
    if (mode === "cookie") {
      payload.cookie = $("#input-cookie").value.trim();
      if (!payload.cookie) return toast("请先粘贴 Cookie", "warn");
    } else {
      payload.username = $("#input-user").value.trim();
      payload.password = $("#input-pass").value;
      payload.cookie = $("#input-cookie-2").value.trim();
      if (!payload.username || !payload.password) return toast("请输入账号和密码", "warn");
    }
    const button = $("#btn-login");
    button.disabled = true;
    button.textContent = "登录中…";
    try {
      await api("/api/login", payload);
      toast("已开始登录，进度见底部日志", "ok");
    } catch (error) {
      toast(error.message, "error");
    } finally {
      setTimeout(() => {
        button.disabled = false;
        button.textContent = "登录并读取存档";
      }, 800);
    }
  }

  async function runTask(taskId, params) {
    try {
      await api("/api/run", { id: taskId, params });
      toast("已开始执行，日志在下方", "ok");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function runFullButton(id, name) {
    try {
      await api("/api/full/run", { id });
      toast("已开始：" + name, "ok");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function stopTask() {
    try {
      await api("/api/stop", {});
      toast("已请求停止", "warn");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function logout() {
    if (!window.confirm("退出当前账号？")) return;
    try {
      await api("/api/logout", {});
      toast("已退出", "ok");
      refresh();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function refresh() {
    try {
      const data = await api("/api/state");
      applyState(data.state);
    } catch (error) {
      $("#subtitle").textContent = "连接中断：" + error.message;
      $("#subtitle").className = "offline";
    }
  }

  function applyState(next) {
    state = next;
    render();
    collaborationState();
  }

  // ------------------------------------------------------------------ 全部功能
  const fullState = { loaded: false, loading: false, groups: [] };
  const openGroups = new Set();

  async function ensureFull(force) {
    if (fullState.loading) return;
    if (fullState.loaded && !force) return;
    fullState.loading = true;
    const list = $("#full-list");
    list.innerHTML = '<div class="f-fallback">正在读取桌面版功能…</div>';
    try {
      const data = await api("/api/full/catalog");
      fullState.groups = data.groups || [];
      fullState.loaded = true;
      renderFull();
      if (!fullState.groups.length) {
        list.innerHTML = '<div class="f-fallback">演示模式没有全部功能，请用正式模式（启动手机版.cmd）启动。</div>';
      }
    } catch (error) {
      list.innerHTML = '<div class="f-fallback">读取失败：' + error.message + "</div>";
    } finally {
      fullState.loading = false;
    }
  }

  function renderFull() {
    const list = $("#full-list");
    list.innerHTML = "";
    $("#full-count").textContent = fullState.groups.length + " 组";
    const frag = document.createDocumentFragment();
    fullState.groups.forEach((group) => frag.appendChild(buildGroup(group)));
    list.appendChild(frag);
    const query = $("#full-search").value;
    if (query) filterFull(query);
  }

  function buildGroup(group) {
    const details = document.createElement("details");
    details.className = "fgroup";
    const gid = group.path.join(" / ");
    details.dataset.gid = gid;
    details.open = openGroups.has(gid);
    details.addEventListener("toggle", () => {
      if (details.open) openGroups.add(gid);
      else openGroups.delete(gid);
    });
    const path = group.path.join(" / ");
    details.dataset.path = path.toLowerCase();
    details.dataset.search = (path + " " + group.buttons.map((b) => b.text).join(" ")).toLowerCase();

    const summary = document.createElement("summary");
    const span = document.createElement("span");
    span.className = "fg-path";
    span.textContent = path;
    const count = document.createElement("span");
    count.className = "fg-n";
    count.textContent = group.buttons.length ? group.buttons.length + " 项" : "参数";
    summary.append(span, count);
    details.appendChild(summary);

    const body = document.createElement("div");
    body.className = "fg-body";
    if (group.note) {
      const note = document.createElement("p");
      note.className = "fg-note";
      note.textContent = group.note;
      body.appendChild(note);
    }
    if (group.controls.length) {
      const controls = document.createElement("div");
      controls.className = "fg-controls";
      group.controls.forEach((control) => controls.appendChild(buildControl(control)));
      body.appendChild(controls);
    }
    // 同一行的按钮归到一组，竖着排：每行先显示这一行的说明（任务名/关卡名），再放按钮
    const rows = new Map();
    group.buttons.forEach((item) => {
      const key = item.context || "";
      if (!rows.has(key)) rows.set(key, []);
      rows.get(key).push(item);
    });
    rows.forEach((items, key) => {
      if (key) {
        const row = document.createElement("div");
        row.className = "fbtn-row";
        const title = document.createElement("div");
        title.className = "fbtn-rowctx";
        title.textContent = key;
        const box = document.createElement("div");
        box.className = "fbtn-rowbtns";
        items.forEach((item) => box.appendChild(buildFullButton(item)));
        row.append(title, box);
        body.appendChild(row);
      } else {
        const box = document.createElement("div");
        box.className = "fg-buttons";
        items.forEach((item) => box.appendChild(buildFullButton(item)));
        body.appendChild(box);
      }
    });
    if (!group.buttons.length && group.hint !== false) {
      const note = document.createElement("p");
      note.className = "fg-note";
      note.textContent = "这一页只有参数，执行按钮在上一级分组里。";
      body.appendChild(note);
    }
    details.appendChild(body);
    return details;
  }

  function buildControl(control) {
    const wrap = document.createElement("label");
    if (control.type === "textbox") {
      wrap.className = "wide";
      const title = document.createElement("span");
      title.textContent = control.label;
      const pre = document.createElement("pre");
      pre.className = "ctrl-text";
      pre.textContent = control.value || "（暂无内容，点上面的按钮加载）";
      wrap.append(title, pre);
      return wrap;
    }
    if (control.type === "toggle") {
      wrap.className = "toggle-row";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.checked = Boolean(control.value);
      input.dataset.cid = control.id;
      input.dataset.ctype = "toggle";
      const text = document.createElement("span");
      text.textContent = control.label;
      wrap.append(input, text);
      return wrap;
    }

    if (control.type === "list" || control.type === "table") {
      const multiple = control.type === "list";
      wrap.className = "wide";
      const title = document.createElement("span");
      title.textContent = control.label + (multiple ? "（可多选）" : "（选中一行）");
      const select = document.createElement("select");
      select.multiple = multiple;
      select.size = Math.min(10, Math.max(5, control.options.length));
      control.options.slice(0, 200).forEach((option) => {
        const item = document.createElement("option");
        item.value = option;
        item.textContent = option;
        const chosen = multiple
          ? (control.value || []).includes(option)
          : String(option) === String(control.value);
        if (chosen) item.selected = true;
        select.appendChild(item);
      });
      if (!control.options.length) {
        const empty = document.createElement("option");
        empty.textContent = "（列表为空，先点上面的刷新按钮）";
        empty.disabled = true;
        empty.selected = true;
        select.appendChild(empty);
      }
      select.dataset.cid = control.id;
      select.dataset.ctype = multiple ? "list" : "table";
      select.classList.add("select-list");
      wrap.append(title, select);
      return wrap;
    }

    const title = document.createElement("span");
    title.textContent = control.label;
    wrap.appendChild(title);
    if (control.type === "select" || control.type === "tabs") {
      const select = document.createElement("select");
      if (!(control.options || []).length) {
        const empty = document.createElement("option");
        empty.textContent = "（暂无选项）";
        empty.disabled = true;
        empty.selected = true;
        select.appendChild(empty);
      }
      (control.options || []).slice(0, 300).forEach((option) => {
        const item = document.createElement("option");
        item.value = option;
        item.textContent = option;
        if (String(option) === String(control.value)) item.selected = true;
        select.appendChild(item);
      });
      select.dataset.cid = control.id;
      select.dataset.ctype = "select";
      wrap.appendChild(select);
    } else {
      const input = document.createElement("input");
      input.type = "text";
      input.value = control.value === undefined || control.value === null ? "" : control.value;
      input.dataset.cid = control.id;
      input.dataset.ctype = "text";
      wrap.appendChild(input);
    }
    return wrap;
  }

  async function refreshFullData() {
    if (!fullState.loaded || fullState.loading) return;
    try {
      const data = await api("/api/full/catalog");
      fullState.groups = data.groups || [];
      const keepScroll = window.scrollY;
      renderFull();
      window.scrollTo(0, keepScroll);
      const query = $("#full-search").value;
      if (query) filterFull(query);
    } catch (_) {
      /* 静默失败：刷新失败不影响当前操作 */
    }
  }

  function buildFullButton(item) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "fbtn";
    button.dataset.bid = item.id;
    button.dataset.text = ((item.context || "") + " " + item.text).toLowerCase();
    button.dataset.disabled = item.disabled ? "1" : "";
    const label = document.createElement("span");
    label.className = "fbtn-label";
    label.textContent = item.text;
    button.appendChild(label);
    button.disabled = Boolean(item.disabled) || Boolean(state && state.busy);
    return button;
  }

  function filterFull(query) {
    const q = (query || "").trim().toLowerCase();
    let shown = 0;
    $$("#full-list .fgroup").forEach((group) => {
      const groupMatch = !q || group.dataset.search.includes(q);
      group.classList.toggle("hidden", !groupMatch);
      if (!q) {
        group.open = false;
      } else if (groupMatch) {
        group.open = true;
        shown += 1;
      }
      const pathHit = !q || group.dataset.path.includes(q);
      $$(".fbtn", group).forEach((button) => {
        button.classList.toggle("hidden", !pathHit && !button.dataset.text.includes(q));
      });
    });
    $("#full-count").textContent = q ? shown + " 组匹配" : fullState.groups.length + " 组";
  }

  async function setControl(input) {
    const value = input.dataset.ctype === "list"
      ? Array.from(input.selectedOptions).map((option) => option.value)
      : input.dataset.ctype === "toggle" ? input.checked
      : input.value;
    try {
      await api("/api/full/set", { id: input.dataset.cid, value });
      // 选择/勾选之后，桌面版可能刚把相关按钮点亮，刷新一下按钮状态
      clearTimeout(stateTimer);
      stateTimer = setTimeout(refreshStates, 250);
    } catch (error) {
      toast(error.message, "error");
    }
  }

  let stateTimer = null;

  async function refreshStates() {
    if (!fullState.loaded) return;
    try {
      const data = await api("/api/full/catalog");
      const states = {};
      (data.groups || []).forEach((group) => {
        group.buttons.forEach((item) => { states[item.id] = Boolean(item.disabled); });
      });
      $$("#full-list .fbtn").forEach((button) => {
        const disabled = Boolean(states[button.dataset.bid]);
        button.dataset.disabled = disabled ? "1" : "";
        button.disabled = disabled || Boolean(state && state.busy);
      });
    } catch (_) {
      /* 静默失败 */
    }
  }

  // ------------------------------------------------------------------ 视图
  function switchView(name, animate = false) {
    if (currentView && currentView !== name) viewScroll[currentView] = window.scrollY;
    $$(".view").forEach((view) => {
      const active = view.dataset.view === name;
      view.classList.toggle("is-active", active);
      view.classList.remove("entering");
      if (active && animate) {
        // 强制重排后再加动画类，避免首屏渲染时停在半透明帧
        void view.offsetWidth;
        view.classList.add("entering");
      }
    });
    $$(".tab").forEach((tab) => tab.classList.toggle("is-active", tab.dataset.target === name));
    if (name === "log") {
      const box = $("#log-box");
      box.scrollTop = box.scrollHeight;
    }
    if (name === "full") {
      ensureFull();
      if (fullState.loaded) refreshFullData();
    }
    currentView = name;
    try {
      localStorage.setItem("zm4.view", name);
    } catch (_) { /* 隐私模式忽略 */ }
    requestAnimationFrame(() => window.scrollTo(0, viewScroll[name] || 0));
  }

  // ------------------------------------------------------------------ SSE
  function connectEvents() {
    const url = "/api/events" + (store.pin ? "?pin=" + encodeURIComponent(store.pin) : "");
    let source;
    try {
      source = new EventSource(url);
    } catch (error) {
      return setTimeout(connectEvents, 2000);
    }
    source.onmessage = (message) => {
      let event;
      try { event = JSON.parse(message.data); } catch (_) { return; }
      switch (event.type) {
        case "hello":
          $("#subtitle").className = "online";
          break;
        case "state":
          if (event.state) applyState(event.state);
          break;
        case "log":
          appendLog(event);
          break;
        case "clear":
          clearLogs();
          break;
        case "done":
          if (state) {
            state.busy = false;
            state.running = null;
            renderRunning();
          }
          refreshFullData();
          if (event.ok && event.summary && ["submitted","needs_review"].includes(event.summary.status)) toast(event.summary.status==="needs_review"?"结果待核查，请查看日志":"执行已结束，业务结果请查看日志", "warn");
          else if (event.ok) toast(typeof event.summary === "string" ? event.summary : "任务已结束，请查看日志", "ok");
          else if (event.error !== "已停止" && event.error !== "已取消") toast("失败：" + (event.error || "未知错误"), "error");
          break;
        case "trace":
          console.debug(event.text);
          break;
        default:
          break;
      }
    };
    source.onerror = () => {
      $("#subtitle").className = "offline";
      $("#subtitle").textContent = "与电脑的连接已断开，正在重连…";
    };
  }

  // ------------------------------------------------------------------ 绑定
  function bind() {
    $$(".tab").forEach((tab) => {
      tab.addEventListener("click", () => switchView(tab.dataset.target, true));
    });

    $$("#login-mode button").forEach((button) => {
      button.addEventListener("click", () => {
        store.mode = button.dataset.mode;
        $$("#login-mode button").forEach((item) => item.classList.toggle("is-active", item === button));
        $("#field-cookie").classList.toggle("hidden", store.mode !== "cookie");
        $("#field-password").classList.toggle("hidden", store.mode !== "password");
      });
    });

    $("#btn-login").addEventListener("click", login);
    $("#btn-refresh").addEventListener("click", () => {
      const button = $("#btn-refresh");
      button.classList.add("spinning");
      refresh().finally(() => setTimeout(() => button.classList.remove("spinning"), 500));
    });
    $("#btn-logout").addEventListener("click", logout);

    $("#btn-slot-probe").addEventListener("click", async () => {
      const raw = $("#slot-input").value.trim();
      if (raw === "") return toast("请输入槽位 0-7", "warn");
      const index = Number(raw);
      if (!Number.isInteger(index) || index < 0 || index > 7) {
        return toast("槽位只能是 0-7", "warn");
      }
      try {
        await api("/api/saves/probe", { index });
        toast("正在读取槽位 " + index, "ok");
      } catch (error) {
        toast(error.message, "error");
      }
    });

    $("#btn-saves-refresh").addEventListener("click", async () => {
      try {
        await api("/api/saves/refresh", {});
        toast("正在重新扫描存档", "ok");
      } catch (error) {
        toast(error.message, "error");
      }
    });
    $("#btn-stop").addEventListener("click", stopTask);
    $("#log-drawer-toggle").addEventListener("click", (event) => {
      if (event.target.closest("#btn-stop")) return;
      const drawer = $("#log-drawer");
      const open = !drawer.classList.contains("is-open");
      drawerPref = open ? "open" : "closed";
      openDrawer(open);
    });
    $("#btn-clear-log").addEventListener("click", async () => {
      clearLogs();
      try { await api("/api/logs/clear", {}); } catch (_) { /* 忽略 */ }
    });
    $("#auto-scroll").addEventListener("change", (event) => {
      autoScroll = event.target.checked;
    });

    $("#full-search").addEventListener("input", (event) => filterFull(event.target.value));

    $("#full-list").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-bid]");
      if (!button || button.disabled) return;
      runFullButton(button.dataset.bid, button.textContent);
    });

    $("#full-list").addEventListener("change", (event) => {
      const input = event.target.closest("[data-cid]");
      if (input && (input.tagName === "SELECT" || input.type === "checkbox")) setControl(input);
    });

    let controlTimer = null;
    $("#full-list").addEventListener("input", (event) => {
      const input = event.target.closest('input[data-ctype="text"]');
      if (!input) return;
      clearTimeout(controlTimer);
      controlTimer = setTimeout(() => setControl(input), 500);
    });

    $("#task-list").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-run]");
      if (!button || button.disabled) return;
      const card = button.closest(".task");
      const params = {};
      $$("input[data-param]", card).forEach((input) => {
        params[input.dataset.param] = input.value;
      });
      button.dataset.running = "1";
      runTask(button.dataset.run, params).finally(() => {
        delete button.dataset.running;
      });
    });

    // 回车直接登录
    ["input-cookie", "input-user", "input-pass", "input-cookie-2"].forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) login();
      });
    });
  }

  // ------------------------------------------------------------------ 启动
  async function boot() {
    bind();
    clearLogs();
    const params = new URLSearchParams(location.search);
    await refresh();
    // ?noevents=1 只用于离线预览/排查，正常使用不要加
    if (!params.get("noevents")) connectEvents();
    if (params.get("drawer") === "open") openDrawer(true);
    // 支持 #tasks / #full / #log 或 ?view=full 直接打开对应页面；
    // 都没有时回到上次停留的页面
    let remembered = "";
    try { remembered = localStorage.getItem("zm4.view") || ""; } catch (_) { /* 忽略 */ }
    const initial = params.get("view") || (location.hash || "").replace("#", "") || remembered;
    const query = params.get("q");
    if (query) $("#full-search").value = query;
    if (["home", "tasks", "full", "log", "daily"].includes(initial)) switchView(initial);
    // 页面回到前台时刷一次状态
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") refresh();
    });

    // 兜底轮询：手机锁屏/切后台时 SSE 可能断，靠它把"正在执行"收回来
    setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, 6000);
  }

  let captchaId=null, dailyLoaded=false, dailySteps=[];
  function collaborationState(){
    const c=state && state.captcha;
    const panel=$("#captcha-panel");panel.hidden=!c;
    if(c && c.id!==captchaId){captchaId=c.id;$("#captcha-value").value="";$("#captcha-image").src="data:image/png;base64,"+c.image;}
    if(!c)captchaId=null;
    if(!dailyLoaded && state){dailyLoaded=true;api("/api/daily").then(r=>{dailySteps=r.steps;drawDaily();}).catch(e=>{dailyLoaded=false;toast(e.message,"error");});}
    $("#daily-save").disabled=!!(state && state.busy);$("#daily-run").disabled=!state || state.busy || !state.loggedIn || !dailySteps.length;
    $$("#daily-editor input, #daily-editor button").forEach(el=>{el.disabled=!!(state && state.busy) || el.dataset.boundary==="true";});
  }
  function drawDaily(){
    const host=$("#daily-editor");host.replaceChildren();
    const tasks=(state && state.tasks || []).filter(t=>t.id!=="daily.run");
    for(const task of tasks){
      const line=document.createElement("label"),check=document.createElement("input");check.type="checkbox";line.className="daily-choice";
      check.checked=dailySteps.some(s=>s.id===task.id);check.onchange=()=>{if(check.checked)dailySteps.push({id:task.id,params:{}});else dailySteps=dailySteps.filter(s=>s.id!==task.id);drawDaily();};
      line.append(check,document.createTextNode(task.name));host.append(line);
    }
    dailySteps.forEach((step,index)=>{
      const task=tasks.find(t=>t.id===step.id);if(!task)return;
      const line=document.createElement("div");line.className="card daily-step";
      const title=document.createElement("strong");title.textContent=(index+1)+". "+task.name;line.append(title);
      const up=document.createElement("button");up.className="ghost small";up.textContent="上移";up.disabled=index===0;up.dataset.boundary=String(index===0);up.setAttribute("aria-label","上移"+task.name);
      up.onclick=()=>{[dailySteps[index-1],dailySteps[index]]=[dailySteps[index],dailySteps[index-1]];drawDaily();};line.append(up);
      const down=document.createElement("button");down.className="ghost small";down.textContent="下移";down.disabled=index===dailySteps.length-1;down.dataset.boundary=String(down.disabled);down.setAttribute("aria-label","下移"+task.name);
      down.onclick=()=>{[dailySteps[index],dailySteps[index+1]]=[dailySteps[index+1],dailySteps[index]];drawDaily();};line.append(down);
      (task.params||[]).forEach(param=>{const input=document.createElement("input"),label=document.createElement("label");const key=param.key||param.name||param.id;if(!key)return;input.type=param.type==="number"?"number":"text";if(input.type==="number"){input.min="0";input.max="100";}label.textContent=param.label||key;input.value=step.params[key]??param.default??"";input.oninput=()=>{step.params[key]=input.value;};label.append(input);line.append(label);if(param.hint){const hint=document.createElement("small");hint.className="muted";hint.textContent=param.hint;line.append(hint);}});
      host.append(line);
    });
    $("#daily-run").disabled=!state || state.busy || !state.loggedIn || !dailySteps.length;
  }
  async function answerCaptcha(answer){if(!captchaId)return;try{await api("/api/captcha",{id:captchaId,answer});await refresh();}catch(e){toast(e.message,"error");}}
  $("#captcha-send").onclick=()=>{const value=$("#captcha-value").value.trim();if(value)answerCaptcha(value);};
  $("#captcha-value").onkeydown=event=>{if(event.key==="Enter")$("#captcha-send").click();};
  $("#captcha-refresh").onclick=()=>answerCaptcha("__REFRESH__");$("#captcha-cancel").onclick=()=>answerCaptcha("");
  async function saveDaily(){const r=await api("/api/daily/save",{steps:dailySteps});dailySteps=r.steps;drawDaily();$("#daily-result").textContent="方案已保存";}
  $("#daily-save").onclick=()=>saveDaily().catch(e=>toast(e.message,"error"));
  $("#daily-run").onclick=async()=>{try{await saveDaily();await api("/api/daily/run",{});toast("方案已开始");await refresh();}catch(e){toast(e.message,"error");}};
  boot();
})();
