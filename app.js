// Velvet Onion portal.
// Sections: prefs/theme/i18n · desktop (RFB) · status & lock · Tor tools ·
// favorites & sync · clipboard/files · account security · guest · panic/reset.
import { getPasskey } from "./passkey-ui.js";
import {
  webURL, normalizeFavorites, normalizeRecent, encryptSyncPayload,
  decryptSyncPayload, bookmarksToHtml, parseBookmarksHtml, MAX_FAVORITES,
} from "./favorites.js";
import { t, getLang, setLang, applyI18n } from "./i18n.js";

const byId = id => document.getElementById(id);
const screen = byId("screen");
const welcome = byId("welcome");
const statusEl = byId("status");
const connect = byId("connect");
const check = byId("check");
const fullscreen = byId("fullscreen");
const keyboard = byId("keyboard-dialog");
const shortcuts = [...document.querySelectorAll("[data-shortcut]")];
const controls = [...shortcuts, check, fullscreen, byId("home"), byId("keyboard"),
  byId("touch-help"), byId("print"), byId("screenshot")];
const CTRL = 0xffe3;
const SHIFT = 0xffe1;
const RETURN = 0xff0d;
const SEARCH_URLS = {
  duckduckgo: "https://duckduckgo.com/?q=",
  "duckduckgo-onion": "https://duckduckgoogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion/?q=",
  brave: "https://search.brave.com/search?q=",
  startpage: "https://www.startpage.com/sp/search?query=",
};
const QUALITY = {
  saver: { qualityLevel: 2, compressionLevel: 9 },
  balanced: { qualityLevel: 6, compressionLevel: 6 },
  sharp: { qualityLevel: 9, compressionLevel: 2 },
};
const keyCombinations = {
  address: [CTRL, 0x6c],
  tab: [CTRL, 0x74],
  bookmarks: [CTRL, 0x62],
  history: [CTRL, 0x68],
  private: [CTRL, SHIFT, 0x70],
  print: [CTRL, 0x70],
};

let idleSeconds = 900;
let passkeyEnabled = false;
let unlocked = false;
let lastTouch = 0;
let pollInFlight = false;
let lockKnown = false;
let session;
let RFB;
let idleTimer;
let disconnectMessage;
let pendingDestination;
let booting = false;
let revision = 0;
let demoMode = false;
let audioExperimental = false;
let autoWipeAt = null;
let lastInfo = null;
let settingsApplied = false;
let onionDestination = null;
let favorites = normalizeFavorites(readStored("favorites"));
let recent = normalizeRecent(readStored("recent"));

const guestToken = new URLSearchParams(location.search).get("token");
const isGuest = Boolean(guestToken);
let guestValid = false;

function readStored(key) {
  try { return JSON.parse(sessionStorage.getItem(key)) ?? []; } catch { return []; }
}
function pref(key, fallback) {
  try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; }
}
function setPref(key, value) {
  try { localStorage.setItem(key, value); } catch { /* ignore */ }
}

// ---------- theme, language, drawer, mobile toolbar ----------
function updateThemeButton() {
  byId("theme-toggle").textContent =
    document.documentElement.dataset.theme === "dark" ? "Light" : "Dark";
}
byId("theme-toggle").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  setPref("velvet-theme", next);
  updateThemeButton();
});
byId("lang-toggle").addEventListener("click", () => {
  setLang(getLang() === "hi" ? "en" : "hi");
  updateThemeButton();
  connect.textContent = session ? t("disconnect") : t("connect");
  if (lastInfo) updateLock(lastInfo);
  renderLists();
});
function setToolsOpen(open) {
  byId("tools").hidden = !open;
  byId("tools-toggle").setAttribute("aria-expanded", String(open));
}
byId("tools-toggle").addEventListener("click", () => setToolsOpen(byId("tools").hidden));
byId("tools-close").addEventListener("click", () => setToolsOpen(false));
byId("more-toggle").addEventListener("click", () => {
  const bar = byId("controls");
  bar.classList.toggle("expanded");
  byId("more-toggle").setAttribute("aria-expanded", String(bar.classList.contains("expanded")));
});

// ---------- API helpers (graceful 404/503: backend may lag the portal) ----------
function friendlyError(response, body) {
  if (body?.error) return body.error;
  if (response.status === 404) return "This feature is not available on this server yet (404).";
  if (response.status === 503) return "The workspace service is temporarily unavailable (503). Try again shortly.";
  if (response.status === 401 || response.status === 403) return "Locked or not authorized. Unlock the workspace first.";
  return `Request failed (${response.status})`;
}
async function request(path, options) {
  const response = await fetch(path, { cache: "no-store", ...options });
  const text = await response.text();
  let body = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = null; }
  if (!response.ok) throw new Error(friendlyError(response, body));
  return body;
}
const postJson = (path, body) => request(path, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body ?? {}),
});
function downloadBlob(blob, name) {
  const href = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = href;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}
function formatBytes(size) {
  if (!Number.isFinite(size)) return "";
  const units = ["B", "KiB", "MiB", "GiB"];
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value.toFixed(unit ? 1 : 0)} ${units[unit]}`;
}
function toDate(value) {
  if (value == null) return null;
  if (typeof value === "number") return new Date(value > 1e12 ? value : value * 1000);
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}
const formatWhen = value => toDate(value)?.toLocaleString() ?? "—";

// ---------- desktop session (noVNC RFB) ----------
function render(state, message) {
  const connected = state === "connected";
  statusEl.dataset.state = state;
  statusEl.textContent = message;
  screen.hidden = !connected && state !== "connecting";
  welcome.hidden = !screen.hidden;
  connect.disabled = ["connecting", "closing", "resetting"].includes(state) || !RFB ||
    (isGuest ? !guestValid : !lockKnown || (passkeyEnabled && !unlocked));
  connect.textContent = connected ? t("disconnect") : t("connect");
  for (const button of controls) button.disabled = !connected;
  fullscreen.disabled ||= !screen.requestFullscreen;
}

function activateIdleTimer() {
  if (statusEl.dataset.state !== "connected" || isGuest) return;
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    if (passkeyEnabled) void lockWorkspace();
    else disconnect("Disconnected after inactivity");
  }, idleSeconds * 1000);
  const now = Date.now();
  if (passkeyEnabled && unlocked && now - lastTouch >= 10000) {
    lastTouch = now;
    void request("/api/touch", { method: "POST" }).catch(pollTor);
  }
}

function chord(keys) {
  if (!session) return;
  for (const key of keys) session.sendKey(key, null, true);
  for (const key of [...keys].reverse()) session.sendKey(key, null, false);
}
function sendText(text) {
  for (const character of text) {
    const point = character.codePointAt(0);
    session.sendKey(point < 256 ? point : (0x01000000 | point), null);
  }
}
function navigate(value) {
  chord(keyCombinations.tab);
  chord(keyCombinations.address);
  sendText(value);
  session.sendKey(RETURN, null);
  session.focus();
}
function searchUrl(terms) {
  const engine = byId("search-engine").value in SEARCH_URLS
    ? byId("search-engine").value : "duckduckgo";
  return SEARCH_URLS[engine] + encodeURIComponent(terms);
}
function disconnect(message) {
  if (!session || ["closing", "resetting"].includes(statusEl.dataset.state)) return;
  disconnectMessage = message;
  render("closing", "Disconnecting…");
  session.disconnect();
}
function applyDisplayPrefs() {
  if (!session) return;
  const scaling = byId("scaling").value;
  session.scaleViewport = scaling === "fit";
  session.resizeSession = scaling === "resize";
  session.clipViewport = scaling !== "resize";
  const quality = QUALITY[byId("quality").value] ?? QUALITY.balanced;
  session.qualityLevel = quality.qualityLevel;
  session.compressionLevel = quality.compressionLevel;
}
function openDesktop() {
  if (!RFB || session || booting) return;
  if (isGuest ? !guestValid : !lockKnown || (passkeyEnabled && !unlocked)) return;
  const url = new URL(isGuest ? "/guest-socket" : "/socket", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  if (isGuest) url.searchParams.set("token", guestToken);
  render("connecting", "Connecting to desktop…");
  try {
    session = new RFB(screen, url.href);
  } catch {
    pendingDestination = undefined;
    render("error", "Desktop connection could not start");
    return;
  }
  session.viewOnly = isGuest;
  applyDisplayPrefs();
  session.addEventListener("connect", () => {
    render("connected", isGuest ? "Guest view connected (read-only)" : "Desktop connected");
    activateIdleTimer();
    if (pendingDestination && !isGuest) {
      navigate(pendingDestination);
      pendingDestination = undefined;
    }
  });
  session.addEventListener("clipboard", ({ detail }) => {
    if (detail?.text != null) byId("clipboard-text").value = detail.text;
  });
  session.addEventListener("disconnect", ({ detail }) => {
    session = undefined;
    pendingDestination = undefined;
    clearTimeout(idleTimer);
    if (keyboard.open) keyboard.close();
    screen.replaceChildren();
    if (!booting) {
      render(detail.clean ? "idle" : "error",
        disconnectMessage ?? (detail.clean ? "Desktop disconnected" : "Desktop connection lost"));
    }
    disconnectMessage = undefined;
  });
}

connect.addEventListener("click", () => session ? disconnect() : openDesktop());
byId("home").addEventListener("click", () => disconnect());
for (const event of ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"]) {
  document.addEventListener(event, activateIdleTimer, { passive: true });
}
for (const button of shortcuts) {
  button.addEventListener("click", () => {
    chord(keyCombinations[button.dataset.shortcut]);
    session?.focus();
  });
}
check.addEventListener("click", () => navigate("https://check.torproject.org/"));
fullscreen.addEventListener("click", async () => {
  try {
    await screen.requestFullscreen();
    session?.focus();
  } catch {
    statusEl.textContent = "Full screen unavailable";
  }
});
byId("touch-help").addEventListener("click", () => byId("touch-dialog").showModal());
byId("keyboard").addEventListener("click", () => keyboard.showModal());
byId("close-keyboard").addEventListener("click", () => keyboard.close());
byId("keyboard-form").addEventListener("submit", event => {
  event.preventDefault();
  if (session) sendText(byId("typed").value);
  byId("typed").value = "";
});
byId("enter").addEventListener("click", () => session?.sendKey(RETURN, null));
keyboard.addEventListener("close", () => { byId("typed").value = ""; });
for (const id of ["scaling", "quality"]) {
  byId(id).addEventListener("change", () => {
    setPref(`velvet-${id}`, byId(id).value);
    applyDisplayPrefs();
  });
}
function printPage() {
  if (!session) {
    byId("tools-status").textContent = "Connect to the desktop first, then use Print / Save PDF.";
    return;
  }
  chord(keyCombinations.print);
  session.focus();
}
byId("print").addEventListener("click", printPage);
byId("print-2").addEventListener("click", printPage);

// ---------- status, lock, demo, auto-wipe ----------
async function lockWorkspace() {
  try {
    await request("/api/lock", { method: "POST" });
    await pollTor();
  } catch (error) {
    disconnect("Viewer disconnected");
    byId("lock-status").textContent = error.message;
  }
}
function updateLock(info) {
  lockKnown = true;
  passkeyEnabled = Boolean(info.passkeyEnabled);
  unlocked = Boolean(info.unlocked);
  idleSeconds = info.idleSeconds ?? 900;
  const locked = passkeyEnabled && !unlocked;
  byId("unlock").hidden = !locked;
  byId("unlock").textContent = info.enrolled
    ? (getLang() === "hi" ? "पासकी से अनलॉक करें" : "Unlock with passkey")
    : (getLang() === "hi" ? "पासकी पंजीकृत करें" : "Enroll a passkey");
  byId("alt-unlock").hidden = !locked || !info.enrolled;
  byId("lock").hidden = !passkeyEnabled || !unlocked;
  byId("launch-tools").hidden = locked;
  byId("reset").disabled = booting || locked;
  byId("panic").disabled = locked;
  byId("new-identity").disabled = locked;
  byId("new-identity-2").disabled = locked;
  byId("add-passkey").hidden = !(passkeyEnabled && unlocked && info.enrolled);
  if (locked && session) disconnect("Workspace locked");
  if (!session && !booting) connect.disabled = !RFB || locked;
}
function renderCircuit(info) {
  byId("circuit-ip").textContent = info.exitIp ?? "—";
  byId("circuit-country").textContent = info.exitCountry ?? "—";
  byId("circuit-bootstrap").textContent =
    info.bootstrap == null ? "—" : `${info.bootstrap}${String(info.bootstrap).includes("%") ? "" : "%"}`;
  byId("circuit-verified").textContent = formatWhen(info.lastVerifiedAt);
  const hops = info.hops ?? info.relays ?? info.circuit;
  byId("circuit-hops").replaceChildren(...(Array.isArray(hops) ? hops.map(hop => {
    const item = document.createElement("li");
    item.textContent = typeof hop === "string" ? hop
      : [hop.nickname ?? hop.name, hop.country, hop.ip ?? hop.address].filter(Boolean).join(" · ");
    return item;
  }) : []));
}
function applySettingsValues(values) {
  if (!values) return;
  if (["standard", "safer", "safest"].includes(values.securityLevel)) {
    byId("security-level").value = values.securityLevel;
  }
  if (values.searchEngine in SEARCH_URLS) {
    byId("search-engine").value = values.searchEngine;
    setPref("velvet-search-engine", values.searchEngine);
  }
  if (typeof values.fingerprint === "boolean") byId("fingerprint").checked = values.fingerprint;
}
function applyStatus(info) {
  lastInfo = info;
  updateLock(info);
  demoMode = Boolean(info.demoMode);
  audioExperimental = Boolean(info.audioExperimental);
  autoWipeAt = toDate(info.autoWipeAt);
  byId("demo-banner").hidden = !demoMode;
  for (const id of ["pull", "push", "export", "import", "guest-create"]) {
    byId(id).disabled = demoMode;
  }
  byId("audio").disabled = !audioExperimental;
  byId("audio-note").textContent = audioExperimental
    ? "Audio streaming is experimental on this server and may not produce sound yet."
    : "Audio is not available on this server (experimental feature, currently off).";
  byId("version-line").textContent = info.version ? `Velvet Onion ${info.version}` : "";
  renderCircuit(info);
  if (!settingsApplied && (info.securityLevel || info.searchEngine || info.fingerprint != null)) {
    applySettingsValues(info);
    settingsApplied = true;
  }
  updateAutoWipe();
}
function updateAutoWipe() {
  const element = byId("auto-wipe");
  if (!autoWipeAt) {
    element.hidden = true;
    byId("demo-wipe").textContent = "";
    return;
  }
  const seconds = Math.max(0, Math.round((autoWipeAt - Date.now()) / 1000));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  const label = `${t("autoWipe")} ${hours ? `${hours}h ` : ""}${minutes}m ${String(rest).padStart(2, "0")}s`;
  element.textContent = label;
  element.hidden = false;
  byId("demo-wipe").textContent = demoMode ? ` ${label}.` : "";
}
setInterval(updateAutoWipe, 1000);

async function pollTor() {
  if (pollInFlight || isGuest) return;
  pollInFlight = true;
  const element = byId("tor-state");
  const notice = byId("tor-notice");
  try {
    const info = await request("/api/status");
    applyStatus(info);
    const { tor, checkedAt, lastVerifiedAt } = info;
    element.textContent = {
      verified: "Tor route verified", lost: "Tor connection lost", connecting: "Tor connecting",
    }[tor] ?? "Tor status unavailable";
    element.title = checkedAt ? `Last check ${formatWhen(checkedAt)}` : "";
    notice.hidden = tor === "verified";
    notice.textContent = tor === "lost"
      ? `Tor is unavailable. Last verified at ${formatWhen(lastVerifiedAt)}. Waiting for recovery.`
      : "Waiting for the Tor route to verify.";
  } catch {
    element.textContent = "Tor status unavailable";
    notice.textContent = "The workspace status could not be reached. Retrying automatically.";
    notice.hidden = false;
    element.title = "";
  } finally {
    pollInFlight = false;
  }
}
byId("lock").addEventListener("click", lockWorkspace);

async function passkeyFlow(requestBody) {
  if (!window.PublicKeyCredential) throw new Error("Passkeys require HTTPS and a supported browser.");
  const reply = await postJson("/api/passkey/options", requestBody);
  // Backend replies { enrolling, options }; tolerate a bare options object.
  const wrapped = reply?.options ? reply : { enrolling: true, options: reply };
  const credential = await getPasskey(wrapped);
  await postJson("/api/passkey/verify", credential);
}
byId("unlock").addEventListener("click", async () => {
  const button = byId("unlock");
  button.disabled = true;
  try {
    await passkeyFlow({});
    byId("lock-status").textContent = "Workspace unlocked.";
    await pollTor();
  } catch (error) {
    byId("lock-status").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
byId("add-passkey").addEventListener("click", async () => {
  const label = byId("account-status");
  try {
    await passkeyFlow({ purpose: "add" });
    label.textContent = "Another passkey was added. You can now unlock with either passkey.";
    await pollTor();
  } catch (error) {
    label.textContent = error.message;
  }
});
for (const [formId, inputId, path] of [
  ["recovery-verify-form", "recovery-code", "/api/recovery/verify"],
  ["totp-verify-form", "totp-code", "/api/totp/verify"],
]) {
  byId(formId).addEventListener("submit", async event => {
    event.preventDefault();
    const label = byId("alt-unlock-status");
    try {
      await postJson(path, { code: byId(inputId).value.trim() });
      byId(inputId).value = "";
      label.textContent = "Workspace unlocked.";
      await pollTor();
    } catch (error) {
      label.textContent = error.message;
    }
  });
}

// ---------- Tor tools: new identity, circuit, settings, leak, onion ----------
async function newIdentity() {
  if (!window.confirm("Start a new Tor identity? Open tabs may close and your exit IP will change.")) return;
  const label = byId("tools-status");
  try {
    await postJson("/api/new-identity", {});
    label.textContent = "New identity requested. The Tor circuit is being rebuilt.";
    await pollTor();
    await refreshCircuit();
  } catch (error) {
    label.textContent = error.message;
  }
}
byId("new-identity").addEventListener("click", newIdentity);
byId("new-identity-2").addEventListener("click", newIdentity);

async function refreshCircuit() {
  try {
    renderCircuit({ ...(lastInfo ?? {}), ...(await request("/api/circuit")) });
  } catch (error) {
    byId("tools-status").textContent = error.message;
  }
}
byId("circuit-refresh").addEventListener("click", refreshCircuit);

async function saveSettings() {
  const values = {
    securityLevel: byId("security-level").value,
    searchEngine: byId("search-engine").value,
    fingerprint: byId("fingerprint").checked,
  };
  setPref("velvet-search-engine", values.searchEngine);
  const label = byId("settings-status");
  try {
    applySettingsValues(await postJson("/api/settings", values));
    settingsApplied = true;
    label.textContent = "Settings saved. Some changes apply to new tabs or after reconnecting.";
  } catch (error) {
    label.textContent = `${error.message} Search engine choice still applies in this portal.`;
  }
}
for (const id of ["security-level", "search-engine", "fingerprint"]) {
  byId(id).addEventListener("change", saveSettings);
}
async function loadSettings() {
  try {
    applySettingsValues(await request("/api/settings"));
    settingsApplied = true;
  } catch {
    // Status payload already carries the same fields; keep those values.
  }
}

byId("leak-run").addEventListener("click", async () => {
  const label = byId("leak-status");
  const list = byId("leak-results");
  label.textContent = "Running leak test…";
  try {
    const result = await request("/api/leak-test");
    const rows = [];
    const walk = (value, prefix) => {
      if (value && typeof value === "object" && !Array.isArray(value)) {
        for (const [key, entry] of Object.entries(value)) walk(entry, prefix ? `${prefix} · ${key}` : key);
      } else {
        rows.push([prefix, Array.isArray(value) ? value.join(", ") : String(value)]);
      }
    };
    walk(result, "");
    list.replaceChildren(...rows.flatMap(([key, value]) => {
      const term = document.createElement("dt");
      term.textContent = key;
      const detail = document.createElement("dd");
      detail.textContent = value;
      if (/^(true|ok|pass|passed|safe|no leak)/i.test(value)) detail.className = "good";
      if (/^(false|fail|failed|leak|exposed)/i.test(value)) detail.className = "bad";
      return [term, detail];
    }));
    label.textContent = rows.length ? "Leak test finished." : "Leak test returned no details.";
  } catch (error) {
    list.replaceChildren();
    label.textContent = error.message;
  }
});

let onionTimer;
let onionCheckedFor = "";
byId("url").addEventListener("input", () => {
  byId("url").setCustomValidity("");
  clearTimeout(onionTimer);
  const url = webURL(byId("url").value);
  if (!url || new URL(url).hostname.endsWith(".onion")) {
    byId("onion-hint").hidden = true;
    onionDestination = null;
    return;
  }
  onionTimer = setTimeout(async () => {
    onionCheckedFor = url;
    try {
      const reply = await postJson("/api/onion-location", { url });
      if (onionCheckedFor !== url) return;
      const candidate = reply?.onionLocation ?? reply?.onion ?? reply?.location ?? reply?.url;
      const onion = candidate ? webURL(candidate) : null;
      onionDestination = onion && new URL(onion).hostname.endsWith(".onion") ? onion : null;
      byId("onion-hint").hidden = !onionDestination;
      if (onionDestination) byId("onion-hint-url").textContent = onionDestination;
    } catch {
      // Background check: stay silent when the backend has no such endpoint.
      byId("onion-hint").hidden = true;
      onionDestination = null;
    }
  }, 600);
});
byId("onion-open").addEventListener("click", () => {
  if (onionDestination) openFromStart(onionDestination);
});

// ---------- favorites (objects), recent, destination ----------
function renderLists() {
  sessionStorage.setItem("favorites", JSON.stringify(favorites));
  sessionStorage.setItem("recent", JSON.stringify(recent));
  const filter = byId("folder-filter");
  const selected = filter.value;
  const folders = [...new Set(favorites.map(favorite => favorite.folder).filter(Boolean))].sort();
  filter.replaceChildren(
    new Option(t("allFolders"), ""),
    ...folders.map(folder => new Option(folder, folder)),
  );
  filter.value = folders.includes(selected) ? selected : "";
  const visible = favorites.filter(favorite => !filter.value || favorite.folder === filter.value);
  byId("favorites").replaceChildren(...visible.map(favorite => {
    const item = document.createElement("li");
    const open = document.createElement("button");
    open.textContent = favorite.url;
    open.addEventListener("click", () => openFromStart(favorite.url));
    item.append(open);
    if (favorite.folder) {
      const meta = document.createElement("span");
      meta.className = "fav-meta";
      meta.textContent = favorite.folder;
      item.append(meta);
    }
    for (const tag of favorite.tags) {
      const chip = document.createElement("span");
      chip.className = "tag";
      chip.textContent = tag;
      item.append(chip);
    }
    const remove = document.createElement("button");
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", `Remove ${favorite.url}`);
    remove.addEventListener("click", () => {
      favorites = favorites.filter(entry => entry.url !== favorite.url);
      renderLists();
    });
    item.append(remove);
    return item;
  }));
  byId("recent").replaceChildren(...recent.map(value => {
    const item = document.createElement("li");
    const open = document.createElement("button");
    open.textContent = value;
    open.addEventListener("click", () => openFromStart(value));
    item.append(open);
    return item;
  }));
}
byId("folder-filter").addEventListener("change", renderLists);

function openFromStart(value) {
  if (!RFB || booting || isGuest || !value.trim()) return;
  const url = webURL(value);
  pendingDestination = url ?? searchUrl(value.trim());
  if (url) {
    recent = [url, ...recent.filter(entry => entry !== url)].slice(0, 8);
    renderLists();
  }
  if (session) {
    navigate(pendingDestination);
    pendingDestination = undefined;
  } else {
    openDesktop();
  }
}
byId("destination").addEventListener("submit", event => {
  event.preventDefault();
  openFromStart(byId("url").value);
});
byId("pin").addEventListener("click", () => {
  const input = byId("url");
  const url = webURL(input.value);
  input.setCustomValidity(url ? "" : "Enter a website or .onion URL to pin it.");
  if (!input.reportValidity()) return;
  const tags = byId("pin-tags").value.split(",").map(tag => tag.trim()).filter(Boolean);
  favorites = normalizeFavorites([
    { url, folder: byId("pin-folder").value.trim(), tags },
    ...favorites.filter(entry => entry.url !== url),
  ]);
  renderLists();
});

// ---------- encrypted sync / backup / bookmark HTML ----------
function syncPayload() {
  return {
    version: 2,
    favorites,
    recent: byId("session-restore").checked ? recent : [],
  };
}
function passphraseOrWarn(label) {
  const phrase = byId("phrase");
  if (phrase.value.length < 12 || !globalThis.crypto?.subtle) {
    label.textContent = "Use a secure connection and a passphrase of at least 12 characters.";
    return null;
  }
  const passphrase = phrase.value;
  phrase.value = "";
  return passphrase;
}
async function backup(operation, file) {
  const label = byId("sync-status");
  const passphrase = passphraseOrWarn(label);
  if (!passphrase) return;
  try {
    if (operation === "export") {
      const payload = await encryptSyncPayload(syncPayload(), passphrase, 0);
      downloadBlob(new Blob([JSON.stringify({ format: "velvet-favorites-v2", payload })],
        { type: "application/json" }), "velvet-favorites.encrypted.json");
      label.textContent = "Encrypted backup exported.";
    } else {
      if (!file || file.size > 256 * 1024) throw new Error("Choose a valid encrypted backup under 256 KiB.");
      const { format, payload } = JSON.parse(await file.text());
      if (!["velvet-favorites-v1", "velvet-favorites-v2"].includes(format)) {
        throw new Error("Unsupported backup format.");
      }
      const restored = await decryptSyncPayload(payload, passphrase);
      favorites = normalizeFavorites([...restored.favorites, ...favorites]);
      if (restored.recent.length && byId("session-restore").checked) {
        recent = normalizeRecent([...restored.recent, ...recent]);
      }
      renderLists();
      label.textContent = "Favorites restored to this device.";
    }
  } catch (error) {
    label.textContent = error.name === "OperationError" ? "Could not decrypt with that passphrase." : error.message;
  }
}
byId("export").addEventListener("click", () => backup("export"));
byId("import").addEventListener("change", event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (file) void backup("import", file);
});
for (const operation of ["pull", "push"]) {
  byId(operation).addEventListener("click", async () => {
    const label = byId("sync-status");
    if (demoMode) { label.textContent = "Encrypted sync is disabled in demo mode."; return; }
    const passphrase = passphraseOrWarn(label);
    if (!passphrase) return;
    byId("pull").disabled = true;
    byId("push").disabled = true;
    try {
      if (operation === "pull") {
        const record = await request("/api/bookmarks");
        if (record) {
          const restored = await decryptSyncPayload(record, passphrase);
          favorites = restored.favorites;
          if (restored.recent.length && byId("session-restore").checked) recent = restored.recent;
          revision = record.revision;
          renderLists();
        }
        label.textContent = record ? "Favorites pulled." : "No encrypted favorites saved yet.";
      } else {
        const record = await encryptSyncPayload(syncPayload(), passphrase, revision);
        ({ revision } = await request("/api/bookmarks", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(record),
        }));
        label.textContent = "Encrypted favorites saved.";
      }
    } catch (error) {
      label.textContent = error.name === "OperationError" ? "Could not decrypt with that passphrase." : error.message;
    } finally {
      byId("pull").disabled = demoMode;
      byId("push").disabled = demoMode;
    }
  });
}
byId("bookmark-export").addEventListener("click", () => {
  downloadBlob(new Blob([bookmarksToHtml(favorites)], { type: "text/html" }), "velvet-bookmarks.html");
  byId("sync-status").textContent = `Exported ${favorites.length} bookmarks as HTML.`;
});
byId("bookmark-import").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  const label = byId("sync-status");
  try {
    if (file.size > 2 * 1024 * 1024) throw new Error("Bookmark file is too large (over 2 MiB).");
    const imported = parseBookmarksHtml(await file.text());
    if (!imported.length) throw new Error("No bookmarks found in that file.");
    const before = favorites.length;
    favorites = normalizeFavorites([...imported, ...favorites]);
    renderLists();
    label.textContent = `Imported ${favorites.length - before} new bookmarks ` +
      `(${imported.length} in file, keeping at most ${MAX_FAVORITES}).`;
  } catch (error) {
    label.textContent = error.message;
  }
});

// ---------- clipboard, files, screenshot, audio ----------
byId("clipboard-copy").addEventListener("click", async () => {
  const label = byId("clipboard-status");
  try {
    const reply = await request("/api/clipboard");
    const text = reply?.text ?? reply?.clipboard ?? "";
    byId("clipboard-text").value = text;
    try {
      await navigator.clipboard.writeText(text);
      label.textContent = "Remote clipboard copied to this device.";
    } catch {
      label.textContent = "Remote clipboard loaded above; copy it manually (browser blocked clipboard access).";
    }
  } catch (error) {
    label.textContent = error.message;
  }
});
byId("clipboard-paste").addEventListener("click", async () => {
  const label = byId("clipboard-status");
  const text = byId("clipboard-text").value;
  try {
    await postJson("/api/clipboard", { text });
    session?.clipboardPasteFrom?.(text);
    label.textContent = "Sent to the remote clipboard. Paste inside Firefox with Ctrl+V.";
  } catch (error) {
    label.textContent = error.message;
  }
});
byId("clipboard-type").addEventListener("click", () => {
  const label = byId("clipboard-status");
  if (!session) { label.textContent = "Connect to the desktop first."; return; }
  sendText(byId("clipboard-text").value);
  session.focus();
  label.textContent = "Typed into the remote desktop.";
});

async function refreshFiles() {
  const label = byId("files-status");
  try {
    const reply = await request("/api/files");
    const files = reply?.files ?? [];
    byId("file-list").replaceChildren(...files.map(file => {
      const item = document.createElement("li");
      const name = document.createElement("span");
      name.textContent = file.name;
      const meta = document.createElement("span");
      meta.className = "file-meta";
      meta.textContent = [file.dir, formatBytes(file.size),
        file.modified ? formatWhen(file.modified) : ""].filter(Boolean).join(" · ");
      const download = document.createElement("a");
      download.textContent = "Download";
      download.href = `/api/files/download?name=${encodeURIComponent(file.name)}` +
        `&dir=${encodeURIComponent(file.dir ?? "")}`;
      download.download = file.name;
      const remove = document.createElement("button");
      remove.textContent = "Delete";
      remove.setAttribute("aria-label", `Delete ${file.name}`);
      remove.addEventListener("click", async () => {
        if (!window.confirm(`Delete ${file.name} from the remote workspace?`)) return;
        try {
          await postJson("/api/files/delete", { name: file.name, dir: file.dir ?? "" });
          label.textContent = `Deleted ${file.name}.`;
          await refreshFiles();
        } catch (error) {
          label.textContent = error.message;
        }
      });
      item.append(name, meta, download, remove);
      return item;
    }));
    label.textContent = files.length ? `${files.length} file(s) in the remote workspace.` : "No files yet.";
  } catch (error) {
    byId("file-list").replaceChildren();
    label.textContent = error.message;
  }
}
byId("files-refresh").addEventListener("click", refreshFiles);
byId("file-upload-btn").addEventListener("click", async () => {
  const label = byId("files-status");
  const file = byId("file-upload").files[0];
  if (!file) { label.textContent = "Choose a file to upload first."; return; }
  try {
    label.textContent = `Uploading ${file.name} (${formatBytes(file.size)})…`;
    await request(`/api/files/upload?name=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { "Content-Type": file.type || "application/octet-stream" },
      body: file,
    });
    byId("file-upload").value = "";
    label.textContent = `Uploaded ${file.name}.`;
    await refreshFiles();
  } catch (error) {
    label.textContent = error.message;
  }
});

async function screenshot() {
  const label = byId("tools-status");
  try {
    const response = await fetch("/api/screenshot", { method: "POST", cache: "no-store" });
    if (!response.ok) {
      throw new Error(friendlyError(response, await response.json().catch(() => null)));
    }
    downloadBlob(await response.blob(),
      `velvet-screenshot-${new Date().toISOString().replace(/[:.]/g, "-")}.png`);
    label.textContent = "Screenshot downloaded.";
  } catch (error) {
    label.textContent = error.message;
  }
}
byId("screenshot").addEventListener("click", screenshot);
byId("screenshot-2").addEventListener("click", screenshot);
byId("audio").addEventListener("click", () => {
  byId("audio-note").textContent = audioExperimental
    ? "Audio is experimental on this server; streaming is best-effort and may be silent."
    : "Audio is not available on this server (experimental feature, currently off).";
});

// ---------- guest links, recovery codes, TOTP, activity, updates ----------
byId("guest-create").addEventListener("click", async () => {
  const label = byId("guest-status");
  if (demoMode) { label.textContent = "Guest links are disabled in demo mode."; return; }
  try {
    const minutes = Number(byId("guest-minutes").value);
    const reply = await postJson("/api/guest/create", { minutes });
    if (!reply?.token) throw new Error("The server did not return a guest token.");
    const link = `${location.origin}/guest?token=${encodeURIComponent(reply.token)}`;
    byId("guest-url").value = link;
    byId("guest-url").hidden = false;
    byId("guest-copy").hidden = false;
    label.textContent = `View-only guest link created${reply.expiresAt ? `, expires ${formatWhen(reply.expiresAt)}` : ""}. ` +
      "Anyone with this link can watch the desktop until it expires.";
  } catch (error) {
    label.textContent = error.message;
  }
});
byId("guest-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("guest-url").value);
    byId("guest-status").textContent = "Guest link copied.";
  } catch {
    byId("guest-url").select();
    byId("guest-status").textContent = "Copy the selected guest link manually.";
  }
});

let recoveryCodes = [];
byId("recovery-generate").addEventListener("click", async () => {
  const label = byId("account-status");
  if (!window.confirm("Generate new recovery codes? Any previous codes stop working.")) return;
  try {
    const reply = await postJson("/api/recovery/generate", {});
    recoveryCodes = reply?.codes ?? [];
    if (!recoveryCodes.length) throw new Error("The server returned no recovery codes.");
    byId("recovery-codes-text").textContent = recoveryCodes.join("\n");
    byId("recovery-codes").hidden = false;
    label.textContent = "Recovery codes generated. Save them somewhere safe — shown only once.";
  } catch (error) {
    label.textContent = error.message;
  }
});
byId("recovery-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(recoveryCodes.join("\n"));
    byId("account-status").textContent = "Recovery codes copied.";
  } catch {
    byId("account-status").textContent = "Select and copy the codes manually.";
  }
});
byId("recovery-download").addEventListener("click", () => {
  downloadBlob(new Blob([`Velvet Onion recovery codes\n${recoveryCodes.join("\n")}\n`],
    { type: "text/plain" }), "velvet-recovery-codes.txt");
});
byId("totp-setup").addEventListener("click", async () => {
  const label = byId("account-status");
  try {
    const reply = await postJson("/api/totp/setup", {});
    if (!reply?.secret) throw new Error("The server did not return a TOTP secret.");
    byId("totp-secret").textContent = reply.secret;
    byId("totp-otpauth").textContent = reply.otpauth ?? "";
    byId("totp-secret-box").hidden = false;
    label.textContent = "Authenticator secret created. Add it to your app, then test it from the lock screen.";
  } catch (error) {
    label.textContent = error.message;
  }
});

function renderActivity(events) {
  const renderInto = (id, list) => byId(id).replaceChildren(...list.slice(0, 50).map(event => {
    const item = document.createElement("li");
    const text = `${event.type ?? "event"}${event.detail ? ` — ${event.detail}` : ""}`;
    if (/fail|denied|invalid|reject/i.test(text)) item.className = "failed";
    const time = document.createElement("time");
    time.textContent = formatWhen(event.at);
    item.append(time, document.createTextNode(text));
    return item;
  }));
  const loginEvents = events.filter(event =>
    /login|auth|unlock|lock|passkey|totp|recovery|guest/i.test(`${event.type} ${event.detail ?? ""}`));
  renderInto("login-activity", loginEvents);
  renderInto("activity-log", events);
  return loginEvents.length;
}
byId("activity-refresh").addEventListener("click", async () => {
  const label = byId("activity-status");
  try {
    const reply = await request("/api/activity");
    const events = reply?.events ?? [];
    const logins = renderActivity(events);
    label.textContent = events.length
      ? `${events.length} event(s), ${logins} login-related. Failed attempts are highlighted.`
      : "No activity recorded yet.";
  } catch (error) {
    label.textContent = error.message;
  }
});

byId("update-check").addEventListener("click", async () => {
  const label = byId("update-status");
  label.textContent = "Checking for updates…";
  try {
    const reply = await request("/api/update-check");
    label.replaceChildren();
    const summary = document.createElement("span");
    summary.textContent = reply.updateAvailable
      ? `Update available: ${reply.current ?? "?"} → ${reply.latest ?? "?"}. `
      : `You are on the latest version (${reply.current ?? reply.latest ?? "unknown"}). `;
    label.append(summary);
    if (reply.url && webURL(reply.url)) {
      const link = document.createElement("a");
      link.href = reply.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "Release notes";
      label.append(link);
    }
  } catch (error) {
    label.textContent = error.message;
  }
});

// ---------- panic & end session ----------
async function reloadAfterWipe(previousSession) {
  await new Promise(resolve => setTimeout(resolve, 1500));
  for (let attempt = 0; attempt < 15; attempt += 1) {
    try {
      const info = await request("/api/status");
      if (previousSession == null || info.session !== previousSession) {
        location.reload();
        return;
      }
    } catch {
      // Gateway may be waiting for the browser container to restart.
    }
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  location.reload();
}
async function panic() {
  if (booting || isGuest) return;
  if (!window.confirm("Panic wipe now? This immediately ends the session and deletes remote files, tabs, cookies and history. This cannot be undone.")) return;
  booting = true;
  render("resetting", "Panic wipe in progress…");
  try {
    const previousSession = lastInfo?.session;
    await postJson("/api/panic", {});
    favorites = [];
    recent = [];
    revision = 0;
    renderLists();
    await reloadAfterWipe(previousSession);
  } catch (error) {
    booting = false;
    render(session ? "connected" : "error", `Panic wipe not confirmed: ${error.message}`);
  }
}
byId("panic").addEventListener("click", panic);
document.addEventListener("keydown", event => {
  if (event.ctrlKey && event.shiftKey && event.key === "Backspace") {
    event.preventDefault();
    event.stopPropagation();
    void panic();
  }
}, true);

byId("reset").addEventListener("click", async () => {
  if (booting || !window.confirm("End this remote session? This permanently deletes files in the remote Downloads folder and clears open tabs, cookies, and browsing history. Save anything you need before continuing.")) return;
  booting = true;
  byId("reset").disabled = true;
  render("resetting", "Ending session…");
  try {
    const { previousSession } = await request("/api/reset", { method: "POST", body: "" });
    favorites = [];
    recent = [];
    revision = 0;
    renderLists();
    byId("url").value = "";
    await new Promise(resolve => setTimeout(resolve, 3500));
    for (let attempt = 0; attempt < 12; attempt += 1) {
      try {
        const info = await request("/api/status");
        if (info.session !== previousSession) {
          location.reload();
          return;
        }
      } catch {
        // The gateway may be waiting for the browser container to restart.
      }
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
    render("error", "Workspace is restarting. Refresh to reconnect.");
  } catch {
    render(session ? "connected" : "error", "Could not confirm the session reset");
  } finally {
    booting = false;
    byId("reset").disabled = false;
  }
});

// ---------- guest mode & init ----------
function setupGuestUi() {
  document.body.classList.add("guest-mode");
  byId("guest-badge").hidden = false;
  for (const id of ["new-identity", "tools-toggle", "theme-toggle", "lang-toggle",
    "reset", "panic", "more-toggle", "lock", "unlock", "alt-unlock", "launch-tools"]) {
    byId(id).hidden = true;
  }
  for (const button of document.querySelectorAll("#controls button")) {
    if (button.id !== "fullscreen") button.hidden = true;
  }
  byId("tor-state").textContent = t("guestMode");
  byId("lock-status").textContent = "You have a view-only guest link. Press Connect to watch the desktop.";
}
async function validateGuest() {
  try {
    const reply = await request(`/api/guest/validate?token=${encodeURIComponent(guestToken)}`);
    guestValid = reply?.valid !== false && reply?.ok !== false;
    if (!guestValid) throw new Error("This guest link is invalid or has expired.");
    byId("lock-status").textContent =
      `View-only guest link accepted${reply?.expiresAt ? ` (expires ${formatWhen(reply.expiresAt)})` : ""}. Press Connect.`;
  } catch (error) {
    guestValid = false;
    byId("lock-status").textContent = error.message;
    render("error", "Guest link invalid or expired");
    return;
  }
  render("idle", "Desktop disconnected");
}

applyI18n();
updateThemeButton();
byId("scaling").value = ["fit", "resize", "actual"].includes(pref("velvet-scaling", "fit"))
  ? pref("velvet-scaling", "fit") : "fit";
byId("quality").value = pref("velvet-quality", "balanced") in QUALITY
  ? pref("velvet-quality", "balanced") : "balanced";
if (pref("velvet-search-engine", "duckduckgo") in SEARCH_URLS) {
  byId("search-engine").value = pref("velvet-search-engine", "duckduckgo");
}
byId("session-restore").checked = pref("velvet-session-restore", "") === "1";
byId("session-restore").addEventListener("change", () =>
  setPref("velvet-session-restore", byId("session-restore").checked ? "1" : "0"));
renderLists();

if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => { /* PWA is optional */ });
}
if (isGuest) {
  setupGuestUi();
  void validateGuest();
} else {
  void pollTor().then(loadSettings);
  setInterval(pollTor, 10000);
}

import("/novnc/core/rfb.js").then(module => {
  RFB = module.default;
  if (!session) render("idle", "Desktop disconnected");
}).catch(() => render("error", "Desktop client unavailable"));
