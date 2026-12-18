(() => {
  "use strict";

  const EMBER_GRID = [
    "....O.....",
    "...OO.....",
    "...OAAO...",
    "..OAYYAO..",
    ".OAEYYEAO.",
    ".OAYYYYAO.",
    "..OAAAAO..",
    "..OO..OO..",
  ];

  const SESSIONS = [
    {
      num: 1, tool: "claude", title: "Fix the login redirect",
      folder: "~/code/webapp", time: "03:11", bucket: "Open at crash",
      skip: true, open: false, wasOpen: true,
      cmd: "cd ~/code/webapp && claude --resume 8f3a1c02 --dangerously-skip-permissions",
    },
    {
      num: 2, tool: "gemini", title: "Draft release notes",
      folder: "~/code/relight", time: "03:04", bucket: "Open at crash",
      skip: false, open: false, wasOpen: true,
      cmd: "cd ~/code/relight && agy --conversation c91e4b20",
    },
    {
      num: 3, tool: "codex", title: "Migrate billing webhooks",
      folder: "~/code/webapp", time: "01:42", bucket: "Earlier that night",
      skip: true, open: false, wasOpen: false,
      cmd: "cd ~/code/webapp && codex resume 5b77d91e --dangerously-bypass-approvals-and-sandbox",
    },
    {
      num: 4, tool: "copilot", title: "Fix flaky e2e tests",
      folder: "~/code/api", time: "00:19", bucket: "Earlier that night",
      skip: false, open: true, wasOpen: false,
      cmd: "cd ~/code/api && copilot --resume=2a90f411",
    },
  ];

  const GROUPS = ["time", "folder", "agent"];
  let groupMode = "time";
  let selected = new Set([1, 2]);
  let activeNum = 1;

  const shell = document.getElementById("demo-shell");
  const termWin = document.getElementById("term-win");
  const listEl = document.getElementById("tui-list");
  const inspEl = document.getElementById("tui-inspector");
  const summaryEl = document.getElementById("tui-summary");
  const groupBtns = Array.from(document.querySelectorAll(".gbtn"));

  function mountEmber() {
    const host = document.getElementById("ember-ansi");
    if (!host) return;
    host.textContent = "";
    for (const row of EMBER_GRID) {
      for (const ch of row) {
        const cell = document.createElement("span");
        cell.className = ch === "." ? "px" : `px px-${ch}`;
        host.appendChild(cell);
      }
    }
  }

  function groupedSessions() {
    const map = new Map();
    for (const s of SESSIONS) {
      const key = groupMode === "time" ? s.bucket : groupMode === "folder" ? s.folder : s.tool;
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(s);
    }
    return map;
  }

  function orderedNumbers() {
    const nums = [];
    for (const items of groupedSessions().values()) {
      for (const s of items) nums.push(s.num);
    }
    return nums;
  }

  function span(cls, text) {
    const el = document.createElement("span");
    el.className = cls;
    el.textContent = text;
    return el;
  }

  function renderInspector() {
    const cur = SESSIONS.find((s) => s.num === activeNum) || SESSIONS[0];
    inspEl.textContent = "";
    const meta = document.createElement("div");
    meta.className = "insp-meta";
    const flags = [];
    if (cur.wasOpen) flags.push("open at crash");
    if (cur.skip) flags.push("skips permissions");
    if (cur.open) flags.push("already open");
    const suffix = flags.length ? ` · [${flags.join(", ")}]` : "";
    meta.textContent = `#${cur.num} · ${cur.tool} · ${cur.time} · ${cur.folder}${suffix}`;

    const cmd = document.createElement("div");
    cmd.className = "insp-cmd";
    cmd.textContent = `$ ${cur.cmd}`;
    inspEl.append(meta, cmd);
  }

  function renderList() {
    listEl.textContent = "";
    for (const [label, items] of groupedSessions()) {
      const hdr = document.createElement("div");
      hdr.className = "tui-ghdr";
      hdr.textContent = `▾ ${label} (${items.length})`;
      listEl.appendChild(hdr);

      for (const s of items) {
        const picked = selected.has(s.num);
        const isCur = s.num === activeNum;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.role = "option";
        btn.setAttribute("aria-selected", String(picked));
        btn.className = [
          "tui-row",
          isCur ? "is-cur" : "",
          picked ? "is-picked" : "",
          s.open ? "is-open" : "",
        ].filter(Boolean).join(" ");

        btn.append(
          span("r-cur", isCur ? "▸" : " "),
          span("r-box", s.open ? "[—]" : picked ? "[✓]" : "[ ]"),
          span("r-num", `#${s.num}`),
          span(`r-tool t-${s.tool}`, s.tool),
          span("r-title", s.title),
          span("r-time", s.time),
          span(s.open ? "r-badge is-open" : "r-badge", s.open ? "[open]" : s.skip ? "!skip" : "")
        );
        btn.addEventListener("click", () => {
          activeNum = s.num;
          toggle(s);
        });
        listEl.appendChild(btn);
      }
    }

    const openCount = SESSIONS.filter((s) => s.open).length;
    summaryEl.textContent = `${SESSIONS.length} sessions · ${openCount} open · ${selected.size} picked`;
    for (const gb of groupBtns) {
      const active = gb.dataset.group === groupMode;
      gb.classList.toggle("is-active", active);
      gb.setAttribute("aria-selected", String(active));
    }
    renderInspector();
  }

  function toggle(s) {
    if (!s.open) {
      if (selected.has(s.num)) selected.delete(s.num);
      else selected.add(s.num);
    }
    renderList();
  }

  groupBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      groupMode = btn.dataset.group;
      renderList();
    });
  });

  termWin.addEventListener("keydown", (e) => {
    const order = orderedNumbers();
    const idx = order.indexOf(activeNum);
    if (e.key === "j" || e.key === "ArrowDown") {
      e.preventDefault();
      activeNum = order[Math.min(order.length - 1, idx + 1)];
      renderList();
    } else if (e.key === "k" || e.key === "ArrowUp") {
      e.preventDefault();
      activeNum = order[Math.max(0, idx - 1)];
      renderList();
    } else if (e.key === " ") {
      e.preventDefault();
      const cur = SESSIONS.find((s) => s.num === activeNum);
      if (cur) toggle(cur);
    } else if (e.key === "g") {
      e.preventDefault();
      groupMode = GROUPS[(GROUPS.indexOf(groupMode) + 1) % GROUPS.length];
      renderList();
    } else if (e.key === "a") {
      e.preventDefault();
      const openable = SESSIONS.filter((s) => !s.open).map((s) => s.num);
      const allPicked = openable.every((n) => selected.has(n));
      selected = allPicked ? new Set() : new Set(openable);
      renderList();
    }
  });

  const copyBtn = document.getElementById("copy-btn");
  if (copyBtn) {
    const cmdText = "git clone https://github.com/thepixelabs/relight && cd relight && python3 -m relight";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(cmdText);
        copyBtn.textContent = "Copied ✓";
        copyBtn.classList.add("is-copied");
        setTimeout(() => {
          copyBtn.textContent = "Copy";
          copyBtn.classList.remove("is-copied");
        }, 1600);
      } catch (_) {
        copyBtn.textContent = "Select & copy";
      }
    });
  }

  mountEmber();
  renderList();
})();
