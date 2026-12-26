"use strict";
const $ = (id) => document.getElementById(id);
const main = document.querySelector("main");
const headings = [...$("sort").children];
const fields = ["Name", "CPU", "Memory"];
const samples = [];
let snapshot,
  sampleTime = 0,
  lastArrival = 0,
  delay,
  request,
  generation = 0;
let grouped = true,
  sort = 1,
  direction = -1,
  selection,
  pending = false;
let status = "Connecting",
  failure = "",
  elapsed = 0,
  first = 0,
  opening = performance.now();
const age = () => Date.now() - sampleTime;
const fresh = () => snapshot && age() >= 0 && age() < 4000 && status === "Live";
const visible = () => snapshot && age() >= 0 && age() < 5700;
const mem = (n) =>
  n >= 1024 ? (n / 1024).toFixed(1) + " GB" : Math.round(n) + " MB";
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function action(text, fn, cls) {
  const b = element("button", text, cls);
  b.onclick = fn;
  return b;
}

const android = navigator.userAgent.includes("PulseAndroid");
let key = /^#[A-Za-z0-9_-]{43}$/.test(location.hash)
  ? location.hash.slice(1)
  : "";
if (!android) {
  try {
    if (key) sessionStorage.setItem("pairing", key);
    else key = sessionStorage.getItem("pairing") || "";
  } catch {}
}
const auth = key ? { "X-Pulse-Key": key } : {};
if (key) history.replaceState(null, "", "/");
const panel = element("section", null, "block");
panel.id = "pair";
panel.hidden = true;
main.before(panel);
let pairState = "",
  tab = "overview",
  seen = 0;
const icons = new Map();
let loadCount = 0;
function iconFor(code, badge) {
  if (!code || !/^[a-f0-9]{16}$/.test(code)) return;
  if (!icons.has(code) && loadCount < 4 && icons.size < 512) {
    loadCount++;
    icons.set(code, null);
    fetch("/icon/" + code, {
      headers: auth,
      signal: AbortSignal.timeout?.(3500),
      redirect: "error",
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.blob();
      })
      .then((b) => icons.set(code, URL.createObjectURL(b)))
      .catch(() => icons.delete(code))
      .finally(() => loadCount--);
  }
  if (icons.get(code)) {
    const img = element("img");
    img.width = 24;
    img.height = 24;
    img.alt = "";
    img.src = icons.get(code);
    badge.style.background = "transparent";
    badge.replaceChildren(img);
  }
}
function pairing(d) {
  if (!d || JSON.stringify(d) === pairState) return;
  pairState = JSON.stringify(d);
  const text = element("div");
  text.append(element("h2", "Pair your phone"), element("p", d.message));
  if (d.host) text.append(element("p", d.host));
  if (d.url && /^https:\/\/(login\.|admin\.)?tailscale\.com\//.test(d.url)) {
    const a = element(
      "a",
      d.url.includes("download") ? "Get Tailscale →" : "Enable HTTPS →",
    );
    a.href = d.url;
    a.target = "_blank";
    a.rel = "noreferrer";
    text.append(a);
  }
  text.append(
    element(
      "small",
      d.enabled
        ? "End Task enabled for paired devices"
        : "Read only · Open the tray menu to enable End Task",
    ),
  );
  panel.hidden = false;
  panel.replaceChildren(text);
  if (d.ready) {
    const img = element("img");
    img.alt = "Private pairing code";
    img.id = "qr";
    const toggle = action("Hide pairing code", () => {
      img.hidden = !img.hidden;
      toggle.textContent = img.hidden
        ? "Show pairing code"
        : "Hide pairing code";
    });
    text.append(toggle);
    panel.prepend(img);
    fetch("/pair.png", { headers: auth, redirect: "error" })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.blob();
      })
      .then((blob) => {
        img.src = URL.createObjectURL(blob);
        img.onload = () => URL.revokeObjectURL(img.src);
      })
      .catch(() => (pairState = ""));
  }
}
function showTab(name) {
  tab = name;
  document.body.dataset.tab = name;
  for (const b of document.querySelectorAll("#tabs button")) {
    const on = b.dataset.page === name;
    $(b.dataset.page).classList.toggle("active", on);
    b.setAttribute("aria-current", on ? "page" : "false");
  }
  if (visible()) render(snapshot);
  window.scrollTo(0, 0);
}
function handleBack() {
  if ($("sheet").open) $("sheet").close();
  else if (tab !== "overview") showTab("overview");
  else return false;
  return true;
}
for (const b of document.querySelectorAll("#tabs button"))
  b.onclick = () => showTab(b.dataset.page);
$("more").onclick = () => showTab("processes");
showTab("overview");
function line(label, text) {
  const el = element("div", null, "spread");
  el.append(element("span", label), element("span", text));
  return el;
}
function block(title, ...children) {
  const el = element("article", null, "block");
  el.append(element("h3", title), ...children);
  return el;
}
function up(ts) {
  if (!ts) return "Unknown";
  const m = Math.max(0, Math.floor((Date.now() / 1000 - ts) / 60));
  return (
    (m >= 1440 ? Math.floor(m / 1440) + "d " : "") +
    Math.floor((m % 1440) / 60) +
    "h " +
    (m % 60) +
    "m"
  );
}
function hardware(s) {
  const m = s.machine || {};
  const list = [
    block(
      m.cpu || "Processor",
      line("Operating system", m.os || "—"),
      line("Cores / threads", (m.cores || "—") + " / " + (m.threads || "—")),
      line("Clock reported", m.mhz ? m.mhz + " MHz" : "—"),
      line("Running for", up(m.boot)),
      line("Memory", s.gb + " GB"),
      line("Available", ((s.gb * (100 - s.ram)) / 100).toFixed(1) + " GB"),
    ),
  ];
  if (m.battery)
    list.push(
      block(
        "Battery",
        line(
          m.battery[1] ? "Plugged in" : "On battery",
          Math.round(m.battery[0]) + "%",
        ),
      ),
    );
  for (const [name, g, w, t, used, total, fan] of s.cards || []) {
    const card = block(name);
    for (const [label, x, u] of [
      ["Utilization", g, "%"],
      ["Board power", w, " W"],
      ["Temperature", t, " °C"],
      ["Fan", fan, "%"],
    ])
      if (x != null) card.append(line(label, x + u));
    if (used != null && total)
      card.append(line("Video memory", mem(used) + " / " + mem(total)));
    list.push(card);
  }
  if (m.disks?.length)
    list.push(
      block(
        "Storage",
        ...m.disks.map(([d, f, t]) => line(d, f + " GB free of " + t + " GB")),
      ),
    );
  const units = {
    Temperature: " °C",
    Power: " W",
    Fan: " RPM",
    Clock: " MHz",
    Load: "%",
    Voltage: " V",
  };
  const groups = new Map();
  for (const [id, name, type, v] of s.sensors || []) {
    if (!groups.has(type)) groups.set(type, block(type));
    groups.get(type).append(line(name, v + (units[type] || "")));
  }
  list.push(...groups.values());
  list.push(
    block(
      "About readings",
      element(
        "p",
        "Power is measured per component. It excludes the rest of the PC and power supply losses.",
      ),
      element(
        "p",
        "For more sensors, run LibreHardwareMonitor on Windows. NVIDIA readings use nvidia-smi. Available readings depend on the hardware and drivers.",
      ),
    ),
  );
  $("specs").replaceChildren(...list);
}
function alerts(s) {
  const prefs = block(
    "Thermal and load alerts",
    line("CPU / memory", "95% / 90%"),
    line("CPU / GPU temperature", "90 °C / 85 °C"),
    element(
      "p",
      "An event is recorded after 20 seconds above a threshold. Repeat events have a five-minute cooldown.",
    ),
  );
  if (android)
    prefs.append(
      action(
        window.alertsEnabled
          ? "Turn off background alerts"
          : "Enable background alerts",
        () => location.assign("/toggle-alerts"),
      ),
      element(
        "small",
        "Android checks every 15 minutes or longer. Keep Tailscale connected.",
      ),
    );
  const history = block("Recent events");
  if (!s.alerts?.length)
    history.append(element("p", "No alerts since Pulse started."));
  for (const a of s.alerts || [])
    history.append(line(a.text, new Date(a.at).toLocaleString()));
  if (!$("notices").matches(":active"))
    $("notices").replaceChildren(prefs, history);
}
function graph(index, color, percent) {
  const points = samples.map((s) => s[index]);
  const peak = percent
    ? 100
    : Math.max(0.01, ...points.filter(Number.isFinite));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 59 36");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "chart");
  svg.style.color = color;
  let start = 0,
    path = "";
  function finish(last) {
    if (!path) return;
    const fill = document.createElementNS(svg.namespaceURI, "path");
    fill.setAttribute("d", path + " L" + last + " 36 L" + start + " 36Z");
    fill.setAttribute("fill", "currentColor");
    fill.setAttribute("opacity", ".12");
    const stroke = document.createElementNS(svg.namespaceURI, "path");
    stroke.setAttribute("d", path);
    stroke.setAttribute("stroke", "currentColor");
    stroke.setAttribute("vector-effect", "non-scaling-stroke");
    stroke.setAttribute("stroke-width", "1.7");
    svg.append(fill, stroke);
    path = "";
  }
  points.forEach((n, i) => {
    const x = 60 - points.length + i;
    if (!Number.isFinite(n)) {
      finish(x - 1);
      return;
    }
    if (!path) start = x;
    path += (path ? "L" : "M") + x + " " + (34 - (32 * n) / peak).toFixed(2);
  });
  finish(59);
  return svg;
}
function card(label, value, unit, extra, color, index, percent = true) {
  const box = action(
    null,
    () => openSheet({ name: label, index, color, unit, percent }),
    "card",
  );
  box.style.setProperty("--c", color);
  const reading = element("div", value, "value");
  reading.append(element("span", unit));
  box.append(
    element("div", label, "label"),
    reading,
    element("small", extra),
    graph(index, color, percent),
  );
  return box;
}
function displayMetric(box, item) {
  const { index, color, unit, percent } = item;
  const values = samples.map((s) => s[index]).filter(Number.isFinite);
  if (!values.length) return box.append(element("p", "Waiting for readings…"));
  const avg = values.reduce((a, b) => a + b, 0) / values.length;
  const current = samples[samples.length - 1][index];
  box.append(
    element("p", "Last minute · " + values.length + " readings"),
    graph(index, color, percent),
    line(
      "Current",
      current == null ? "Unavailable" : current.toFixed(1) + " " + unit,
    ),
    line("Average", avg.toFixed(1) + " " + unit),
    line("Minimum", Math.min(...values).toFixed(1) + " " + unit),
    line("Peak", Math.max(...values).toFixed(1) + " " + unit),
  );
}
function render(s) {
  pairing(s.desktop);
  const newAlert = s.alerts?.[0]?.at || 0;
  if (tab === "alerts") seen = newAlert;
  document
    .querySelector("[data-page=alerts]")
    .classList.toggle("new", newAlert > seen);
  if (tab === "overview" || selection?.index != null) performanceView(s);
  if (tab === "overview" || tab === "processes") processList();
  if (tab === "hardware") hardware(s);
  if (tab === "alerts") alerts(s);
  if ($("sheet").open && selection) details();
}
function performanceView(s) {
  const [rx, tx, read, write] = s.rates;
  const [gpu, watts, temp] = s.gpu || [];
  const disk = read + write,
    net = rx + tx;
  const [power, heat] = s.package || [];
  const cpuInfo = [
    heat != null ? Math.round(heat) + " °C" : "",
    power != null ? power.toFixed(1) + " W" : "",
  ]
    .filter(Boolean)
    .join("  ·  ");
  if (s.history) samples.splice(0, samples.length, ...s.history);
  else samples.push([s.cpu, s.ram, disk, net, gpu ?? 0]);
  if (samples.length > 60) samples.shift();
  const combined = power != null && watts != null;
  const total =
    power != null || watts != null ? (power ?? 0) + (watts ?? 0) : null;
  $("powerLabel").textContent = combined
    ? "CPU + GPU power"
    : power != null
      ? "CPU package power"
      : watts != null
        ? "GPU board power"
        : "System uptime";
  $("power").replaceChildren(
    total != null ? total.toFixed(1) : up(s.machine?.boot),
    element("span", total != null ? " W" : ""),
  );
  $("parts").textContent = combined
    ? "CPU " + power.toFixed(1) + " W  ·  GPU " + watts.toFixed(1) + " W"
    : s.machine?.threads
      ? s.machine.threads + " threads  ·  " + s.gb + " GB RAM"
      : s.rows.length + " processes";
  const cards = [
    card(
      "CPU",
      s.cpu.toFixed(1),
      "%",
      cpuInfo || s.rows.length + " processes",
      "#48d9fa",
      0,
    ),
    card(
      "Memory",
      s.ram.toFixed(1),
      "%",
      ((s.ram * s.gb) / 100).toFixed(1) + " / " + s.gb + " GB",
      "#ae96ff",
      1,
    ),
    card(
      "Disk",
      disk.toFixed(1),
      "MB/s",
      "R " + read.toFixed(1) + "  ·  W " + write.toFixed(1),
      "#ffbd58",
      2,
      false,
    ),
    card(
      "Network",
      net.toFixed(1),
      "MB/s",
      "↓ " + rx.toFixed(1) + "  ·  ↑ " + tx.toFixed(1),
      "#4cde96",
      3,
      false,
    ),
  ];
  if (s.gpu)
    cards.push(
      card(
        "GPU",
        gpu ?? "—",
        "%",
        [temp != null ? temp + " °C" : "", watts != null ? watts + " W" : ""]
          .filter(Boolean)
          .join("  ·  ") || "Engine load",
        "#ff87aa",
        4,
      ),
    );
  if (power != null)
    cards.push(
      card("CPU power", power.toFixed(1), "W", "Package", "#73e7cf", 5, false),
    );
  if (watts != null)
    cards.push(
      card("GPU power", watts.toFixed(1), "W", "Board", "#ffbf84", 6, false),
    );
  if (heat != null)
    cards.push(
      card(
        "CPU thermal",
        heat.toFixed(1),
        "°C",
        "Package",
        "#ff8e86",
        7,
        false,
      ),
    );
  if (temp != null)
    cards.push(
      card("GPU thermal", temp.toFixed(1), "°C", "Core", "#ff97be", 8, false),
    );
  if (!$("metrics").matches(":active")) $("metrics").replaceChildren(...cards);
}
function processList() {
  if (!visible() || $("list").matches(":active")) return;
  const compact = tab === "overview" && innerWidth < 820;
  if ($("top").matches(":active")) return;
  const q = compact ? "" : $("query").value.trim().toLowerCase();
  const groups = new Map();
  for (const r of snapshot.rows) {
    const [name, pid, cpu, ram, born] = r;
    if (!name.toLowerCase().includes(q) && !String(pid).includes(q)) continue;
    const key = grouped || compact ? name : pid;
    if (!groups.has(key))
      groups.set(key, { values: [name, 0, 0], ids: [], icon: r[6] });
    const g = groups.get(key);
    g.values[1] += cpu;
    g.values[2] += ram;
    g.ids.push([pid, born]);
  }
  const rows = [...groups.values()].sort(
    (a, b) =>
      direction *
        (sort === 0
          ? a.values[0].localeCompare(b.values[0])
          : a.values[sort] - b.values[sort]) || a.ids[0][0] - b.ids[0][0],
  );
  if (compact)
    rows.sort((a, b) => b.values[1] - a.values[1] || b.values[2] - a.values[2]);
  $("count").textContent = snapshot.rows.length;
  headings.forEach((h, i) => {
    h.textContent =
      fields[i] + (sort === i ? (direction === 1 ? " ↑" : " ↓") : "");
    h.setAttribute("aria-pressed", sort === i);
  });
  const fragment = document.createDocumentFragment();
  for (const {
    values: [name, cpu, ram],
    ids,
    icon,
  } of compact ? rows.slice(0, 5) : rows) {
    const row = action(null, () => openSheet({ name, ids }), "row");
    const id = element("span");
    const title = element("span", name.replace(/\.exe$/i, ""), "name");
    if (!grouped && !compact)
      title.append(element("small", "PID " + ids[0][0]));
    else if (ids.length > 1)
      title.append(element("span", "  ×" + ids.length, "caption"));
    const badge = element("span", name[0]?.toUpperCase(), "badge");
    const hue = (name.charCodeAt(0) * 19 + name.length * 41) % 360;
    badge.style.cssText =
      "color:hsl(" + hue + " 80% 78%);background:hsl(" + hue + " 28% 21%)";
    iconFor(icon, badge);
    id.append(badge, title);
    const c = element("span", cpu.toFixed(1) + "%"),
      m = element("span", mem(ram));
    c.style.background = "rgba(255,174,55," + Math.min(0.38, cpu / 80) + ")";
    m.style.background =
      "rgba(255,174,55," + Math.min(0.38, ram / (snapshot.gb * 800)) + ")";
    row.append(id, c, m);
    fragment.append(row);
  }
  if (!rows.length) {
    const msg = element("p", "No matching processes.");
    msg.id = "empty";
    fragment.append(msg);
  }
  $(compact ? "top" : "list").replaceChildren(fragment);
}
headings.forEach(
  (h, i) =>
    (h.onclick = () => {
      direction = sort === i ? -direction : i === 0 ? 1 : -1;
      sort = i;
      processList();
    }),
);
for (const id of ["apps", "all"])
  $(id).onclick = () => {
    grouped = id === "apps";
    $("apps").setAttribute("aria-pressed", grouped);
    $("all").setAttribute("aria-pressed", !grouped);
    processList();
  };
$("query").oninput = processList;
function openSheet(item) {
  selection = item;
  $("title").textContent = item?.name ?? "Connection";
  $("actions").replaceChildren();
  details();
  $("sheet").showModal();
}
$("state").onclick = () => openSheet(null);
$("done").onclick = () => $("sheet").close();
function details() {
  const box = $("details");
  if (box.matches(":active")) return;
  box.replaceChildren();
  if (!selection) {
    const retry = action("Reconnect now", () => {
      $("sheet").close();
      restart();
    });
    box.append(
      element("p", location.host),
      element(
        "p",
        status +
          (first
            ? " · First reading in " + (first / 1000).toFixed(2) + " s"
            : "") +
          (lastArrival ? " · Last request " + elapsed + " ms" : ""),
      ),
      element(
        "p",
        "Updates every second while open. Keep the PC awake and both devices connected to Tailscale.",
      ),
      retry,
    );
    if (navigator.userAgent.includes("PulseAndroid")) {
      box.append(action("Change PC", () => location.assign("/change-pc")));
    }
    return;
  }
  if (!visible()) return;
  if (selection.index != null) return displayMetric(box, selection);
  const rows = new Map(snapshot.rows.map((r) => [r[1], r]));
  for (const [pid, born] of selection.ids) {
    const r = rows.get(pid);
    if (!r || r[4] !== born) continue;
    const line = element("div", null, "spread");
    line.append(
      element("span", "PID " + pid),
      element("span", r[2].toFixed(1) + "%  ·  " + mem(r[3])),
    );
    if (r[5] && snapshot.control) {
      const stop = action("End", () => endTask(r), "danger");
      stop.disabled = pending || !fresh();
      line.append(stop);
    } else line.append(element("small", "Read only"));
    const info = element("div");
    info.append(
      line,
      element(
        "small",
        r[9] + " threads  ·  Parent " + r[10] + "  ·  " + up(r[4]),
      ),
      element(
        "small",
        "I/O  ·  Read " + r[7] + " MB/s  ·  Write " + r[8] + " MB/s",
      ),
    );
    box.append(info);
  }
  if (!box.children.length) box.append(element("p", "Process has exited."));
  else if (!snapshot.control)
    box.append(
      element(
        "p",
        "To enable End Task, pair by QR and turn on Allow End Task from the Windows tray.",
      ),
    );
}
async function endTask(r) {
  if (
    pending ||
    !fresh() ||
    !confirm(
      "Force quit " + r[0] + " (PID " + r[1] + ")? Unsaved work will be lost.",
    )
  )
    return;
  if (!fresh()) {
    $("actions").textContent =
      "The reading expired. Confirm again with a fresh reading.";
    restart();
    return;
  }
  pending = true;
  details();
  const ctrl = new AbortController(),
    timer = setTimeout(() => ctrl.abort(), 3500);
  let result;
  try {
    const res = await fetch("/end", {
      method: "POST",
      redirect: "error",
      headers: { ...auth, "Content-Type": "application/json" },
      signal: ctrl.signal,
      body: JSON.stringify([r[1], r[4]]),
    });
    result = res.ok
      ? "End request accepted."
      : "Process unavailable or access denied.";
  } catch {
    result = "Result unknown. Check the process list.";
  } finally {
    clearTimeout(timer);
    pending = false;
  }
  if (selection?.ids.some(([pid]) => pid === r[1]))
    $("actions").textContent = result;
  restart();
}
function paint() {
  const live = fresh(),
    show = visible();
  main.hidden = !show;
  $("tabs").hidden = !show;
  $("state").className = live ? "live" : "";
  $("state").textContent = live
    ? "Live"
    : status === "Live"
      ? "Reconnecting"
      : status;
  $("latency").textContent = live
    ? "1 s updates  ·  " + elapsed + " ms"
    : show
      ? "Last reading " + Math.floor(age() / 1000) + " s ago"
      : "Waiting for your PC";
  $("note").hidden = show;
  if (!show) {
    if (selection && $("sheet").open) $("sheet").close();
    const msg = failure || "Looking for your PC…";
    if ($("note").dataset.msg !== msg) {
      $("note").dataset.msg = msg;
      $("note").replaceChildren(
        element("p", msg),
        action("Retry now", restart),
      );
      if (android)
        $("note").append(
          action("Change PC", () => location.assign("/change-pc")),
        );
    }
    if (snapshot) {
      samples.length = 0;
      snapshot = null;
      for (const id of ["list", "top", "specs", "metrics", "notices"])
        $(id).replaceChildren();
    }
  }
  if (!show && !panel.hidden) {
    panel.hidden = true;
    pairState = "";
    panel.replaceChildren();
  }
  if (show && !live) {
    const panel = $("metrics");
    panel.style.opacity = ".55";
    panel.querySelectorAll("small").forEach((el) => {
      if (el.textContent.includes("°C") || el.textContent.includes(" W"))
        el.textContent = "Awaiting sensor";
    });
  } else $("metrics").style.opacity = "";
  if ($("sheet").open)
    for (const b of $("details").querySelectorAll(".danger"))
      b.disabled = pending || !live;
}
async function poll(id, attempt = 0) {
  const start = performance.now(),
    wall = Date.now();
  const ctrl = (request = new AbortController());
  const timeout = setTimeout(() => ctrl.abort(), 3200);
  let next;
  try {
    const res = await fetch("/live", {
      headers: auth,
      cache: "no-store",
      signal: ctrl.signal,
      redirect: "error",
    });
    if (!res.ok) throw Error(String(res.status));
    const s = await res.json();
    if (id !== generation) return;
    const now = Date.now();
    if (s.version !== 2) throw Error("upgrade");
    if (
      !Number.isFinite(s.age) ||
      s.age < 0 ||
      now - wall + s.age * 1000 >= 4000 ||
      now < wall
    )
      throw Error("stale");
    if (now - lastArrival > 4000) samples.length = 0;
    elapsed = Math.round(performance.now() - start);
    if (!first) first = performance.now() - opening;
    // Anchor to request start so transit time never makes a sample appear younger.
    sampleTime = wall - s.age * 1000;
    lastArrival = now;
    snapshot = s;
    status = "Live";
    failure = "";
    $("host").textContent = s.host;
    render(s);
    next = Math.max(80, 1000 - elapsed);
    attempt = 0;
  } catch (e) {
    if (id !== generation) return;
    status = e.message === "403" ? "Access denied" : "Reconnecting";
    failure =
      e.message === "upgrade"
        ? "Update Pulse on the PC to match the phone."
        : e.message === "403"
          ? "Use the same Tailscale account as your PC."
          : "Trying again automatically. Check Tailscale and make sure Pulse is running on your PC.";
    next = [200, 500, 1000, 1600][Math.min(attempt++, 3)];
  } finally {
    clearTimeout(timeout);
  }
  if (id === generation) {
    paint();
    delay = setTimeout(() => poll(id, attempt), next);
  }
}
function restart() {
  generation++;
  clearTimeout(delay);
  request?.abort();
  if (document.hidden) return;
  opening = performance.now();
  first = 0;
  status = visible() ? "Reconnecting" : "Connecting";
  failure = "";
  paint();
  poll(generation);
}
$("sheet").onclose = () => {
  selection = null;
  processList();
};
document.addEventListener("visibilitychange", restart);
window.addEventListener("online", restart);
window.addEventListener("resize", () => {
  if (visible()) processList();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) restart();
});
navigator.connection?.addEventListener("change", () => {
  if (!fresh()) restart();
});
setInterval(() => {
  if (!document.hidden) paint();
}, 150);
restart();
if ("serviceWorker" in navigator && !android && location.protocol === "https:")
  navigator.serviceWorker.register("/sw.js").catch(() => {});
