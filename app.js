import { getPasskey } from "./passkey-ui.js";
import { webURL, encryptFavorites, decryptFavorites } from "./favorites.js";

const byId = id => document.getElementById(id);
const screen = byId("screen");
const welcome = byId("welcome");
const status = byId("status");
const connect = byId("connect");
const check = byId("check");
const fullscreen = byId("fullscreen");
const keyboard = byId("keyboard-dialog");
const shortcuts = [...document.querySelectorAll("[data-shortcut]")];
const controls = [...shortcuts, check, fullscreen, byId("home"), byId("keyboard"), byId("touch-help")];
const CTRL = 0xffe3;
const SHIFT = 0xffe1;
const RETURN = 0xff0d;
let idleSeconds = 900;
let passkeyEnabled = false;
let unlocked = false;
let lastTouch = 0;
let pollInFlight = false;
let lockKnown = false;
const keyCombinations = {
  address: [CTRL, 0x6c],
  tab: [CTRL, 0x74],
  bookmarks: [CTRL, 0x62],
  history: [CTRL, 0x68],
  private: [CTRL, SHIFT, 0x70],
};

let session;
let RFB;
let idleTimer;
let disconnectMessage;
let pendingDestination;
let booting = false;
let revision = 0;
let favorites = readList("favorites");
let recent = readList("recent");

function readList(key) {
  try {
    const list = JSON.parse(sessionStorage.getItem(key));
    return Array.isArray(list) ? list.filter(value => typeof value === "string").slice(0, 30) : [];
  } catch {
    return [];
  }
}

function render(state, message) {
  const connected = state === "connected";
  status.dataset.state = state;
  status.textContent = message;
  screen.hidden = !connected && state !== "connecting";
  welcome.hidden = !screen.hidden;
  connect.disabled = ["connecting", "closing", "resetting"].includes(state) || !RFB || !lockKnown ||
    (passkeyEnabled && !unlocked);
  connect.textContent = connected ? "Disconnect" : "Connect";
  for (const button of controls) button.disabled = !connected;
  fullscreen.disabled ||= !screen.requestFullscreen;
}

function activateIdleTimer() {
  if (status.dataset.state !== "connected") return;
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

function disconnect(message) {
  if (!session || ["closing", "resetting"].includes(status.dataset.state)) return;
  disconnectMessage = message;
  render("closing", "Disconnecting…");
  session.disconnect();
}

function openDesktop() {
  if (!RFB || !lockKnown || session || booting || (passkeyEnabled && !unlocked)) return;
  const url = new URL("/socket", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  render("connecting", "Connecting to desktop…");
  try {
    session = new RFB(screen, url.href);
  } catch {
    pendingDestination = undefined;
    render("error", "Desktop connection could not start");
    return;
  }
  session.scaleViewport = true;
  session.clipViewport = true;
  session.addEventListener("connect", () => {
    render("connected", "Desktop connected");
    activateIdleTimer();
    if (pendingDestination) {
      navigate(pendingDestination);
      pendingDestination = undefined;
    }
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
    session.focus();
  });
}
check.addEventListener("click", () => navigate("https://check.torproject.org/"));
fullscreen.addEventListener("click", async () => {
  try {
    await screen.requestFullscreen();
    session?.focus();
  } catch {
    status.textContent = "Full screen unavailable";
  }
});
byId("touch-help").addEventListener("click", () => byId("touch-dialog").showModal());
byId("keyboard").addEventListener("click", () => keyboard.showModal());
byId("close-keyboard").addEventListener("click", () => keyboard.close());
byId("keyboard-form").addEventListener("submit", event => {
  event.preventDefault();
  sendText(byId("typed").value);
  byId("typed").value = "";
});
byId("enter").addEventListener("click", () => session.sendKey(RETURN, null));
keyboard.addEventListener("close", () => { byId("typed").value = ""; });

async function request(path, options) {
  const response = await fetch(path, { cache: "no-store", ...options });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error ?? `Request failed (${response.status})`);
  }
  return response.json();
}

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
  passkeyEnabled = info.passkeyEnabled;
  unlocked = info.unlocked;
  idleSeconds = info.idleSeconds ?? 900;
  byId("unlock").hidden = !passkeyEnabled || unlocked;
  byId("unlock").textContent = info.enrolled ? "Unlock with passkey" : "Enroll a passkey";
  byId("lock").hidden = !passkeyEnabled || !unlocked;
  byId("launch-tools").hidden = passkeyEnabled && !unlocked;
  byId("reset").disabled = booting || (passkeyEnabled && !unlocked);
  if (passkeyEnabled && !unlocked && session) disconnect("Workspace locked");
  if (!session && !booting) connect.disabled = !RFB || (passkeyEnabled && !unlocked);
}

async function pollTor() {
  if (pollInFlight) return;
  pollInFlight = true;
  const element = byId("tor-state");
  const notice = byId("tor-notice");
  try {
    const info = await request("/api/status");
    const { tor, checkedAt, lastVerifiedAt } = info;
    updateLock(info);
    element.textContent = {
      verified: "Tor route verified", lost: "Tor connection lost", connecting: "Tor connecting",
    }[tor] ?? "Tor status unavailable";
    element.title = checkedAt ? `Last check ${new Date(checkedAt * 1000).toLocaleTimeString()}` : "";
    notice.hidden = tor === "verified";
    notice.textContent = tor === "lost"
      ? `Tor is unavailable. Last verified at ${new Date(lastVerifiedAt * 1000).toLocaleTimeString()}. Waiting for recovery.`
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
byId("unlock").addEventListener("click", async () => {
  const button = byId("unlock");
  const status = byId("lock-status");
  button.disabled = true;
  try {
    if (!window.PublicKeyCredential) throw new Error("Passkeys require HTTPS and a supported browser.");
    const options = await request("/api/passkey/options", { method: "POST" });
    const credential = await getPasskey(options);
    await request("/api/passkey/verify", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(credential),
    });
    status.textContent = "Workspace unlocked.";
    await pollTor();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
void pollTor();
setInterval(pollTor, 10000);

function renderLists() {
  sessionStorage.setItem("favorites", JSON.stringify(favorites));
  sessionStorage.setItem("recent", JSON.stringify(recent));
  for (const [id, values] of [["favorites", favorites], ["recent", recent]]) {
    byId(id).replaceChildren(...values.map(value => {
      const item = document.createElement("li");
      const open = document.createElement("button");
      open.textContent = value;
      open.addEventListener("click", () => openFromStart(value));
      item.append(open);
      if (id === "favorites") {
        const remove = document.createElement("button");
        remove.textContent = "Remove";
        remove.setAttribute("aria-label", `Remove ${value}`);
        remove.addEventListener("click", () => {
          favorites = favorites.filter(entry => entry !== value);
          renderLists();
        });
        item.append(remove);
      }
      return item;
    }));
  }
}

function openFromStart(value) {
  if (!RFB || booting || !value.trim()) return;
  const url = webURL(value);
  pendingDestination = url ?? value.trim();
  if (url) {
    recent = [url, ...recent.filter(entry => entry !== url)].slice(0, 8);
    renderLists();
  }
  openDesktop();
}
byId("destination").addEventListener("submit", event => {
  event.preventDefault();
  openFromStart(byId("url").value);
});
byId("url").addEventListener("input", () => byId("url").setCustomValidity(""));
byId("pin").addEventListener("click", () => {
  const input = byId("url");
  const url = webURL(input.value);
  input.setCustomValidity(url ? "" : "Enter a website or .onion URL to pin it.");
  if (!input.reportValidity()) return;
  favorites = [url, ...favorites.filter(entry => entry !== url)].slice(0, 30);
  renderLists();
});
renderLists();

async function backup(operation, file) {
  const phrase = byId("phrase");
  const label = byId("sync-status");
  if (phrase.value.length < 12 || !globalThis.crypto?.subtle) {
    label.textContent = "Enter the backup passphrase (at least 12 characters).";
    return;
  }
  const passphrase = phrase.value;
  phrase.value = "";
  try {
    if (operation === "export") {
      const payload = await encryptFavorites(favorites, passphrase, 0);
      const href = URL.createObjectURL(new Blob([JSON.stringify({ format: "velvet-favorites-v1", payload })],
        { type: "application/json" }));
      const link = document.createElement("a");
      link.href = href;
      link.download = "velvet-favorites.encrypted.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(href), 1000);
      label.textContent = "Encrypted backup exported.";
    } else {
      if (!file || file.size > 128 * 1024) throw new Error("Choose a valid encrypted backup under 128 KiB.");
      const { format, payload } = JSON.parse(await file.text());
      if (format !== "velvet-favorites-v1") throw new Error("Unsupported backup format.");
      const restored = await decryptFavorites(payload, passphrase);
      favorites = [...new Set([...restored, ...favorites])].slice(0, 30);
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
    const phrase = byId("phrase");
    const label = byId("sync-status");
    if (phrase.value.length < 12 || !globalThis.crypto?.subtle) {
      label.textContent = "Use a secure connection and a passphrase of at least 12 characters.";
      return;
    }
    const passphrase = phrase.value;
    phrase.value = "";
    byId("pull").disabled = true;
    byId("push").disabled = true;
    try {
      if (operation === "pull") {
        const record = await request("/api/bookmarks");
        if (record) {
          favorites = await decryptFavorites(record, passphrase);
          revision = record.revision;
          renderLists();
        }
        label.textContent = record ? "Favorites pulled." : "No encrypted favorites saved yet.";
      } else {
        const record = await encryptFavorites(favorites, passphrase, revision);
        ({ revision } = await request("/api/bookmarks", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(record),
        }));
        label.textContent = "Encrypted favorites saved.";
      }
    } catch (error) {
      label.textContent = error.name === "OperationError" ? "Could not decrypt with that passphrase." : error.message;
    } finally {
      byId("pull").disabled = false;
      byId("push").disabled = false;
    }
  });
}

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
        const status = await request("/api/status");
        if (status.session !== previousSession) {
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

import("/novnc/core/rfb.js").then(module => {
  RFB = module.default;
  render("idle", "Desktop disconnected");
}).catch(() => render("error", "Desktop client unavailable"));
