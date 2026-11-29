const screen = document.querySelector("#screen");
const welcome = document.querySelector("#welcome");
const status = document.querySelector("#status");
const connect = document.querySelector("#connect");
const check = document.querySelector("#check");
const fullscreen = document.querySelector("#fullscreen");
const shortcuts = [...document.querySelectorAll("[data-shortcut]")];
const controls = [...shortcuts, check, fullscreen];

const CTRL = 0xffe3;
const SHIFT = 0xffe1;
const RETURN = 0xff0d;
const keyCombinations = {
  address: [CTRL, 0x6c],
  tab: [CTRL, 0x74],
  bookmarks: [CTRL, 0x62],
  history: [CTRL, 0x68],
  private: [CTRL, SHIFT, 0x70],
};

let session;
let RFB;

function render(state, message) {
  const connected = state === "connected";
  const connecting = state === "connecting";
  status.dataset.state = state;
  status.textContent = message;
  screen.hidden = !connected && !connecting;
  welcome.hidden = !screen.hidden;
  connect.disabled = connecting || !RFB;
  connect.textContent = connected ? "Disconnect" : "Connect";
  for (const button of controls) button.disabled = !connected;
  fullscreen.disabled ||= !screen.requestFullscreen;
}

function chord(keys) {
  for (const key of keys) session.sendKey(key, null, true);
  for (const key of [...keys].reverse()) session.sendKey(key, null, false);
}

connect.addEventListener("click", () => {
  if (session) {
    connect.disabled = true;
    session.disconnect();
    return;
  }
  const url = new URL("/socket", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  render("connecting", "Connecting to desktop…");
  try {
    session = new RFB(screen, url.href);
  } catch {
    render("error", "Desktop connection could not start");
    return;
  }

  session.scaleViewport = true;
  session.clipViewport = true;
  session.addEventListener("connect", () => render("connected", "Desktop connected"));
  session.addEventListener("disconnect", ({ detail }) => {
    session = undefined;
    screen.replaceChildren();
    render(detail.clean ? "idle" : "error", detail.clean ? "Desktop disconnected" : "Desktop connection lost");
  });
});

for (const button of shortcuts) {
  button.addEventListener("click", () => {
    chord(keyCombinations[button.dataset.shortcut]);
    session.focus();
  });
}

check.addEventListener("click", () => {
  chord(keyCombinations.tab);
  chord(keyCombinations.address);
  for (const character of "https://check.torproject.org/") {
    session.sendKey(character.charCodeAt(0), null);
  }
  session.sendKey(RETURN, null);
  session.focus();
});

fullscreen.addEventListener("click", async () => {
  try {
    await screen.requestFullscreen();
    session?.focus();
  } catch {
    status.textContent = "Full screen unavailable";
  }
});

import("/novnc/core/rfb.js").then((module) => {
  RFB = module.default;
  render("idle", "Desktop disconnected");
}).catch(() => render("error", "Desktop client unavailable"));
