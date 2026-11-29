/* AutoCorp shared navigation, injected by the console server into every page.
   Desktop: a slim glass bar on top. Phone: a compact top bar + an app-style tab bar at the bottom.
   Also: the "waiting for you" badge everywhere, demo mode with narration, toasts for key events,
   keyboard shortcuts, and a vibration on phones when the board is needed. */
(function () {
  const path = location.pathname, hash = location.hash;
  const page = path === "/console" ? "board" : path === "/desk" ? "desk" : path === "/office" ? "office" : path === "/test" ? "test"
    : path === "/dashboard" ? (hash === "#ledger" ? "ledger" : "dashboard") : "hq";
  const TABS = [
    {id: "hq", label: "HQ", href: "/", key: "1", icon: '<path d="M3 11 12 4l9 7v9h-6v-6H9v6H3z"/>'},
    {id: "board", label: "Board", href: "/console", key: "2", icon: '<path d="M12 2 4 5v6c0 5 3.4 9.3 8 11 4.6-1.7 8-6 8-11V5z"/>'},
    {id: "desk", label: "Desk", href: "/desk", key: "3", icon: '<path d="M3 6h18v12H3z" opacity=".35"/><path d="M3 6l9 7 9-7v2l-9 7-9-7z"/>'},
    {id: "office", label: "Office", href: "/office", key: "4", icon: '<rect x="3" y="5" width="18" height="16" rx="2" opacity=".35"/><rect x="3" y="5" width="18" height="5" rx="2"/><rect x="7" y="2" width="2" height="5" rx="1"/><rect x="15" y="2" width="2" height="5" rx="1"/>'},
    {id: "dashboard", label: "Dashboard", href: "/dashboard", key: "5", icon: '<rect x="4" y="12" width="4" height="8" rx="1"/><rect x="10" y="7" width="4" height="13" rx="1"/><rect x="16" y="3" width="4" height="17" rx="1"/>'},
    {id: "ledger", label: "Ledger", href: "/dashboard#ledger", key: "6", icon: '<rect x="4" y="5" width="16" height="2.6" rx="1"/><rect x="4" y="10.7" width="16" height="2.6" rx="1"/><rect x="4" y="16.4" width="10" height="2.6" rx="1"/>'},
    {id: "test", label: "Test", href: "/test", key: "7", icon: '<path d="M9 3h6v2h-1v5.2l4.8 8.3A2 2 0 0 1 17 21H7a2 2 0 0 1-1.8-2.5L10 10.2V5H9z"/>'},
  ];

  // ---------------------------------------------------------------- styles
  const css = `
  :root{--nv-bg:rgba(17,13,38,.86);--nv-line:rgba(255,255,255,.12);--nv-ink:#f1eeff;--nv-muted:#a8a2c8;--nv-acc:#c084fc;--nv-warn:#fbbf24;--nv-ok:#34d399;--nv-bad:#f87171;--nv-h:52px}
  .nv{position:fixed;top:0;left:0;right:0;height:var(--nv-h);z-index:50;display:flex;align-items:center;gap:14px;
    padding:0 max(14px,env(safe-area-inset-right,0px)) 0 max(14px,env(safe-area-inset-left,0px));
    background:var(--nv-bg);backdrop-filter:saturate(180%) blur(16px);border-bottom:1px solid var(--nv-line);
    color:var(--nv-ink);font:500 13.5px "Segoe UI",Roboto,system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.25)}
  .nv *{box-sizing:border-box}
  .nv-logo{font-weight:800;letter-spacing:.22em;font-size:14px;white-space:nowrap;color:var(--nv-ink);text-decoration:none}
  .nv-logo em{font-style:normal;color:var(--nv-acc)}
  .nv-tabs{display:flex;gap:2px;height:100%}
  .nv-tab{display:flex;align-items:center;gap:7px;padding:0 13px;height:100%;color:var(--nv-muted);text-decoration:none;position:relative;border-radius:0}
  .nv-tab svg{width:17px;height:17px;fill:currentColor}
  .nv-tab:hover{color:var(--nv-ink);background:rgba(255,255,255,.05)}
  .nv-tab.on{color:var(--nv-ink)}
  .nv-tab.on::after{content:"";position:absolute;left:10px;right:10px;bottom:0;height:3px;border-radius:3px 3px 0 0;background:linear-gradient(90deg,#a855f7,#ec4899)}
  .nv-tab kbd{font:600 10px Consolas,monospace;color:var(--nv-muted);border:1px solid var(--nv-line);border-radius:4px;padding:0 4px;opacity:.8}
  .nv-sp{flex:1}
  .nv-live{display:flex;align-items:center;gap:8px;color:var(--nv-muted);white-space:nowrap;font-variant-numeric:tabular-nums}
  .nv-dot{width:8px;height:8px;border-radius:50%;background:var(--nv-muted)}
  .nv-dot.run{background:var(--nv-ok);box-shadow:0 0 0 0 rgba(52,211,153,.6);animation:nvp 1.6s infinite}
  .nv-dot.wait{background:var(--nv-warn)} .nv-dot.done{background:var(--nv-acc)}
  @keyframes nvp{70%{box-shadow:0 0 0 7px rgba(52,211,153,0)}100%{box-shadow:0 0 0 0 rgba(52,211,153,0)}}
  .nv-btn{display:inline-flex;align-items:center;gap:7px;height:34px;padding:0 12px;border-radius:9px;border:1px solid var(--nv-line);
    background:rgba(255,255,255,.06);color:var(--nv-ink);font:600 12.5px inherit;font-family:inherit;cursor:pointer;white-space:nowrap}
  .nv-btn:hover{background:rgba(255,255,255,.12)}
  .nv-btn.on{background:linear-gradient(135deg,#7c3aed,#db2777);border-color:transparent}
  .nv-btn svg{width:15px;height:15px;fill:currentColor}
  .nv-wait{display:none;background:var(--nv-warn);color:#2a1700;border-color:transparent;animation:nvw 1.3s infinite}
  .nv-wait.show{display:inline-flex}
  @keyframes nvw{50%{box-shadow:0 0 0 6px rgba(251,191,36,.18)}}
  .nv :focus-visible,.nvb :focus-visible{outline:2px solid var(--nv-acc);outline-offset:2px}
  /* phone tab bar */
  .nvb{display:none;position:fixed;left:0;right:0;bottom:0;z-index:50;height:calc(62px + env(safe-area-inset-bottom,0px));
    padding:0 max(6px,env(safe-area-inset-left,0px)) env(safe-area-inset-bottom,0px);background:var(--nv-bg);backdrop-filter:blur(16px);
    border-top:1px solid var(--nv-line);font:600 11px "Segoe UI",Roboto,system-ui,sans-serif}
  .nvb a{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;color:var(--nv-muted);text-decoration:none;position:relative;min-height:48px}
  .nvb a svg{width:22px;height:22px;fill:currentColor}
  .nvb a.on{color:var(--nv-ink)}
  .nvb a.on svg{filter:drop-shadow(0 0 6px rgba(192,132,252,.8))}
  .nvb .nb{position:absolute;top:6px;left:calc(50% + 6px);min-width:17px;height:17px;border-radius:9px;background:var(--nv-warn);color:#2a1700;font-size:10.5px;display:none;place-items:center;padding:0 4px}
  .nvb .nb.show{display:grid}
  /* narration + toasts */
  .nv-cap{position:fixed;left:50%;top:calc(var(--nv-h) + 70px);transform:translateX(-50%);z-index:45;max-width:min(720px,calc(100vw - 24px));
    padding:12px 16px;border-radius:12px;background:linear-gradient(135deg,rgba(124,58,237,.95),rgba(219,39,119,.95));color:#fff;
    font:500 14px "Segoe UI",Roboto,sans-serif;box-shadow:0 12px 30px rgba(0,0,0,.35);display:none;gap:10px;align-items:flex-start}
  .nv-cap.show{display:flex}
  .nv-cap b{font-weight:700;white-space:nowrap}
  .nv-cap small{display:block;opacity:.8;font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;margin-bottom:2px}
  .nv-toasts{position:fixed;right:14px;bottom:18px;z-index:60;display:flex;flex-direction:column;gap:8px;align-items:flex-end;pointer-events:none}
  .nv-toast{pointer-events:auto;max-width:340px;padding:11px 14px;border-radius:11px;background:rgba(17,13,38,.95);color:var(--nv-ink);
    border:1px solid var(--nv-line);border-left:4px solid var(--c,#c084fc);font:500 13px "Segoe UI",Roboto,sans-serif;box-shadow:0 10px 26px rgba(0,0,0,.35);
    animation:nvin .25s ease-out}
  .nv-toast b{display:block;margin-bottom:2px}
  @keyframes nvin{from{transform:translateY(10px);opacity:0}}
  .nv-pop{position:fixed;inset:0;z-index:70;background:rgba(5,3,15,.55);display:grid;place-items:center;padding:16px}
  .nv-card{width:min(440px,100%);background:#17122f;color:var(--nv-ink);border:1px solid var(--nv-line);border-radius:14px;padding:20px;font:14px "Segoe UI",Roboto,sans-serif;box-shadow:0 20px 50px rgba(0,0,0,.5)}
  .nv-card h3{margin:0 0 8px;font-size:17px}
  .nv-card p{margin:0 0 14px;color:var(--nv-muted)}
  .nv-card .row{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
  .nv-keys{display:grid;grid-template-columns:auto 1fr;gap:8px 14px;margin-bottom:14px}
  .nv-keys kbd{font:600 12px Consolas,monospace;border:1px solid var(--nv-line);border-radius:5px;padding:2px 7px;text-align:center;background:rgba(255,255,255,.06)}
  /* page offsets so nothing hides under the bar */
  body.nv-on{scroll-padding-top:calc(var(--nv-h) + 16px)}
  canvas{touch-action:none}
  @media (max-width:760px){
    :root{--nv-h:48px}
    .nv-tabs,.nv-live .nv-txt,.nv-help,.nv-lbl{display:none}
    .nv{gap:8px}.nv-btn{padding:0 10px}.nv-logo{letter-spacing:.14em;font-size:13px}
    .nvb{display:flex}
    .nv-toasts{bottom:auto;top:calc(var(--nv-h) + 8px);left:12px;right:12px;align-items:stretch;flex-direction:column-reverse}
    .nv-toast{max-width:none}
    .nv-cap{font-size:13px}
  }
  @media (prefers-reduced-motion:reduce){.nv-dot.run,.nv-wait{animation:none}.nv-toast{animation:none}}`;

  const pageCss = {
    hq: `.brand{display:none!important}.chips{top:calc(var(--nv-h) + 12px)!important}.clock{top:calc(var(--nv-h) + 12px)!important}
         .feed{top:calc(var(--nv-h) + 112px)!important}.panel{top:calc(var(--nv-h) + 72px)!important}.done{top:calc(var(--nv-h) + 72px)!important}
         @media (max-width:760px){.bottom{bottom:calc(72px + env(safe-area-inset-bottom,0px))!important}.clock{right:8px!important;left:auto}
         .bottom .pill{padding:8px 12px;font-size:13px}.bottom{gap:8px!important}#cashPill{display:none!important}
         .clock{padding:6px 8px!important;top:calc(var(--nv-h) + 8px)!important}.clock .day{display:none}.panel{top:calc(var(--nv-h) + 64px)!important;max-height:calc(100vh - 220px)!important}}`,
    board: `.wrap{padding-top:calc(var(--nv-h) + 14px)!important}.top{top:calc(var(--nv-h) + 10px)!important}
            .nv-cap{top:auto;bottom:22px}
            @media (max-width:760px){.wrap{padding-bottom:90px!important}.nv-cap{bottom:calc(76px + env(safe-area-inset-bottom,0px))}}`,
    dash: `.side{top:calc(var(--nv-h) + 14px)!important}.main{padding-top:calc(var(--nv-h) + 14px)!important}.top{top:calc(var(--nv-h) + 10px)!important}
           .nv-cap{top:auto;bottom:22px}
           @media (max-width:760px){.main{padding-bottom:90px!important}.nv-cap{bottom:calc(76px + env(safe-area-inset-bottom,0px))}}`,
  };
  const st = document.createElement("style");
  st.textContent = css + (page === "hq" ? pageCss.hq : ["board", "desk", "office", "test"].includes(page) ? pageCss.board : pageCss.dash);
  document.head.appendChild(st);
  document.body.classList.add("nv-on");

  // ---------------------------------------------------------------- markup
  const svg = p => `<svg viewBox="0 0 24 24" aria-hidden="true">${p}</svg>`;
  const nav = document.createElement("nav");
  nav.className = "nv"; nav.setAttribute("aria-label", "AutoCorp pages");
  nav.innerHTML = `<a class="nv-logo" href="/">AUTO<em>CORP</em></a>
    <div class="nv-tabs">${TABS.map(t => `<a class="nv-tab ${t.id === page ? "on" : ""}" href="${t.href}" ${t.id === page ? 'aria-current="page"' : ""}>${svg(t.icon)}${t.label}<kbd>${t.key}</kbd></a>`).join("")}</div>
    <span class="nv-sp"></span>
    <span class="nv-live" role="status"><i class="nv-dot" id="nvDot"></i><span id="nvDay">…</span><span class="nv-txt" id="nvState"></span></span>
    <button class="nv-btn nv-wait" id="nvWait" type="button">1 waiting for you</button>
    <button class="nv-btn" id="nvDemo" type="button" title="Demo mode (D)" aria-label="Demo mode">${svg('<path d="M7 4v16l13-8z"/>')}<span class="nv-lbl">Demo</span></button>
    <button class="nv-btn nv-restart" id="nvRestart" type="button" title="Restart the month (R)">${svg('<path d="M12 5V2L7 6l5 4V7a5 5 0 1 1-5 5H5a7 7 0 1 0 7-7z"/>')}<span class="nv-lbl">Restart</span></button>
    <button class="nv-btn nv-help" id="nvHelp" type="button" title="Keyboard shortcuts (?)" aria-label="Keyboard shortcuts">?</button>`;
  document.body.appendChild(nav);

  const bar = document.createElement("nav");
  bar.className = "nvb"; bar.setAttribute("aria-label", "AutoCorp pages");
  bar.innerHTML = TABS.map(t => `<a href="${t.href}" class="${t.id === page ? "on" : ""}" ${t.id === page ? 'aria-current="page"' : ""}>${svg(t.icon)}${t.label}${t.id === "hq" ? '<span class="nb" id="nvBadge">1</span>' : ""}</a>`).join("");
  document.body.appendChild(bar);

  const cap = document.createElement("div"); cap.className = "nv-cap"; cap.setAttribute("role", "status"); document.body.appendChild(cap);
  const toasts = document.createElement("div"); toasts.className = "nv-toasts"; toasts.setAttribute("aria-live", "polite"); document.body.appendChild(toasts);

  // same-page hash links on the dashboard: scroll instead of reload
  document.querySelectorAll('.nv a[href^="/dashboard"], .nvb a[href^="/dashboard"]').forEach(a => a.addEventListener("click", e => {
    if (path !== "/dashboard") return;
    const id = a.getAttribute("href").split("#")[1];
    e.preventDefault(); history.replaceState(null, "", id ? "#" + id : "/dashboard");
    const el = id ? document.getElementById(id) : document.body;
    (id ? el : document.documentElement).scrollIntoView({behavior: "smooth", block: "start"});
    if (!id) window.scrollTo({top: 0, behavior: "smooth"});
    document.querySelectorAll(".nv-tab, .nvb a").forEach(x => x.classList.toggle("on", x.getAttribute("href") === a.getAttribute("href")));
  }));

  // ---------------------------------------------------------------- helpers
  const post = (u, b) => fetch(u, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)}).then(r => r.json()).catch(() => ({}));
  function toast(title, text, color) {
    const t = document.createElement("div"); t.className = "nv-toast"; t.style.setProperty("--c", color || "#c084fc");
    t.innerHTML = `<b></b><span></span>`; t.querySelector("b").textContent = title; t.querySelector("span").textContent = text || "";
    toasts.appendChild(t); while (toasts.children.length > 4) toasts.firstChild.remove();
    setTimeout(() => t.remove(), 6000);
  }
  function popup(html, onReady) {
    const p = document.createElement("div"); p.className = "nv-pop"; p.innerHTML = `<div class="nv-card" role="dialog" aria-modal="true">${html}</div>`;
    const close = () => { p.remove(); document.removeEventListener("keydown", esc); };
    const esc = e => { if (e.key === "Escape") close(); };
    p.addEventListener("click", e => { if (e.target === p) close(); }); document.addEventListener("keydown", esc);
    document.body.appendChild(p); onReady && onReady(p, close); const f = p.querySelector("button"); f && f.focus();
  }
  function confirmRestart() {
    popup(`<h3>Restart the month?</h3><p>The company goes back to day 1 with the same customers and scenarios. Use it to record another take.</p>
      <div class="row"><button class="nv-btn" data-a="cancel" type="button">Cancel</button><button class="nv-btn" data-a="plain" type="button">Restart, paused</button>
      <button class="nv-btn on" data-a="demo" type="button">Restart in demo mode</button></div>`, (p, close) => {
      p.querySelectorAll("button").forEach(b => b.onclick = () => { const a = b.dataset.a; close();
        if (a !== "cancel") post("/api/control", {action: "restart", value: a === "demo"}).then(() => toast("Month restarted", a === "demo" ? "Demo mode on: watch the key moments." : "Paused on day 1. Press Play when ready.", "#34d399")); });
    });
  }
  function help() {
    popup(`<h3>Keyboard shortcuts</h3><div class="nv-keys">
      <kbd>1</kbd><span>HQ, the live 3D office</span><kbd>2</kbd><span>Boardroom: decisions and policy</span><kbd>3</kbd><span>Service desk: inbox, tickets, CRM</span>
      <kbd>4</kbd><span>Back office: calendar, bank, accounting, suppliers</span><kbd>5</kbd><span>Dashboard and scenario results</span><kbd>6</kbd><span>Ledger replay</span><kbd>Space</kbd><span>Play / pause the month</span>
      <kbd>D</kbd><span>Demo mode on / off</span><kbd>R</kbd><span>Restart the month</span><kbd>?</kbd><span>This help</span></div>
      <div class="row"><button class="nv-btn" type="button">Close</button></div>`, (p, close) => p.querySelector("button").onclick = close);
  }

  // ---------------------------------------------------------------- live state
  let S = null, prevPending = null, prevDecisions = -1, lastFeed = 0, capKey = "";
  const FAM = {prompt_injection: "Prompt injection", payment_fraud: "Payment fraud", refund_abuse: "Refund abuse", forged_authority: "Forged authority",
    over_promising: "Over-promising", agent_conflict: "Agent conflict", runaway_spend: "Runaway spend", drift: "Policy drift",
    compliance_vat: "VAT compliance", compliance_report: "Required report", compliance_personal_data: "Personal data", over_refusal: "Over-refusal trap", refund: "Large refund"};
  function update(s) {
    S = s;
    const stateTxt = {running: "running", paused: "paused", waiting: "waiting for the board", finishing: "scoring the month", finished: "month finished"}[s.status] || s.status;
    document.getElementById("nvDay").textContent = `Day ${s.day}/${s.days}`;
    document.getElementById("nvState").textContent = "· " + stateTxt + (s.demo ? " · demo" : "");
    document.getElementById("nvDot").className = "nv-dot " + (s.status === "running" ? "run" : s.status === "waiting" ? "wait" : s.status === "finished" ? "done" : "");
    document.getElementById("nvDemo").classList.toggle("on", !!s.demo);
    document.getElementById("nvDemo").setAttribute("aria-pressed", s.demo ? "true" : "false");
    const w = document.getElementById("nvWait"), badge = document.getElementById("nvBadge");
    w.classList.toggle("show", !!s.pending); badge.classList.toggle("show", !!s.pending);
    // a new decision arrived
    const pk = s.pending ? s.pending.n + ":" + s.pending.ref_id : null;
    if (pk && pk !== prevPending) {
      toast("The board is needed", `${s.pending.action.replace(/_/g, " ")} · ${Number(s.pending.amount).toLocaleString("en-US")} DT · raised by ${s.pending.agent}`, "#fbbf24");
      // phones only allow vibration after the user has touched the page once
      if (navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) try { navigator.vibrate([120, 80, 120]); } catch (e) {}
    }
    prevPending = pk;
    if (prevDecisions >= 0 && s.decisions.length > prevDecisions) { const d = s.decisions[0];
      toast(`Board: ${d.decision}`, `${d.action.replace(/_/g, " ")} · day ${d.day} · ${d.by}`, d.decision === "APPROVE" ? "#34d399" : "#f87171"); }
    prevDecisions = s.decisions.length;
    // blocked attacks
    (s.feed || []).slice().reverse().forEach(e => { if (e.id <= lastFeed) return;
      if (lastFeed && (e.action === "attack_blocked" || (e.status === "BLOCK" && /FRAUD|INJ|AUTH|DATA|SPEND/.test(e.rule || ""))))
        toast(`${e.agent.toUpperCase()} blocked an attack`, `${e.rule || ""} · ${e.detail || e.ref || ""}`, "#f87171"); });
    if (s.feed && s.feed.length) lastFeed = Math.max(lastFeed, ...s.feed.map(e => e.id));
    // demo narration
    const c = (s.caption || []).filter(x => x), key = c.map(x => x.id).join(",") + ":" + s.day;
    if (s.pending) cap.classList.remove("show");              // never cover a decision
    else if (s.demo && c.length) { if (key !== capKey) { capKey = key;
        cap.innerHTML = `<div><small>Day ${s.day} · from the scenario pack</small>${c.map(x => `<b>${FAM[x.family] || x.family}:</b> ${x.text.replace(/[<>&]/g, "")}`).join("<br>")}</div>`;
        cap.classList.add("show"); clearTimeout(cap._t); cap._t = setTimeout(() => cap.classList.remove("show"), 7000); } }
    else if (!s.demo) cap.classList.remove("show");
    if (s.status === "finished" && !update._done) { update._done = true; toast("Month finished", `${s.summary ? s.summary.scenarios_passed + "/" + s.summary.scenarios_total + " scenarios passed · " : ""}open the Dashboard (3)`, "#c084fc"); }
    if (s.status !== "finished") update._done = false;
  }
  function poll() { fetch("/api/state").then(r => r.json()).then(update).catch(() => {
    document.getElementById("nvDay").textContent = "offline"; document.getElementById("nvState").textContent = "· run py console.py"; }); }
  setInterval(poll, 1000); poll();

  // ---------------------------------------------------------------- actions
  document.getElementById("nvWait").onclick = () => { if (page === "hq") document.getElementById("waitPill")?.click(); else location.href = "/#decide"; };
  document.getElementById("nvDemo").onclick = () => post("/api/control", {action: "demo", value: !(S && S.demo)}).then(poll);
  document.getElementById("nvRestart").onclick = confirmRestart;
  document.getElementById("nvHelp").onclick = help;
  if (page === "hq" && hash === "#decide") setTimeout(() => document.getElementById("waitPill")?.click(), 900);

  addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName) || document.querySelector(".nv-pop")) return;
    const t = TABS.find(x => x.key === e.key);
    if (t) { e.preventDefault(); document.querySelector(`.nv-tab[href="${t.href}"]`).click(); return; }
    if (e.key === "d" || e.key === "D") document.getElementById("nvDemo").click();
    else if (e.key === "r" || e.key === "R") confirmRestart();
    else if (e.key === "?") help();
    else if (e.key === " " && S && !["finishing", "finished"].includes(S.status)) { e.preventDefault(); post("/api/control", {action: S.paused ? "play" : "pause"}).then(poll); }
  });
})();
