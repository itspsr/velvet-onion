// Favorites model + encrypted sync payloads + Netscape bookmark HTML.
//
// A favorite is { url, folder, tags[] }. Older storage / sync payloads used
// plain URL strings; normalizeFavorite() upgrades those transparently.
// Sync payload v1 was a bare array of URL strings; v2 is
// { version: 2, favorites: [...], recent: [...] } so recent destinations can
// ride along in the encrypted blob when the user opts in to session restore.

const encoder = new TextEncoder();
const decoder = new TextDecoder();
export const MAX_FAVORITES = 100;

export function webURL(value) {
  const text = String(value ?? "").trim();
  if (!text || text.length > 2048 || /\s/.test(text)) return null;
  try {
    const url = new URL(/^[a-z][a-z\d+.-]*:\/\//i.test(text) ? text : `https://${text}`);
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password ||
        !url.hostname.includes(".")) return null;
    return url.href;
  } catch {
    return null;
  }
}

function cleanText(value, max = 60) {
  return typeof value === "string" ? value.trim().slice(0, max) : "";
}

/** Upgrade a string or partial object to { url, folder, tags[] }, or null. */
export function normalizeFavorite(entry) {
  const raw = typeof entry === "string" ? { url: entry } : entry;
  if (!raw || typeof raw !== "object") return null;
  const url = webURL(raw.url ?? "");
  if (!url) return null;
  const tags = Array.isArray(raw.tags)
    ? [...new Set(raw.tags.map(tag => cleanText(tag, 40)).filter(Boolean))].slice(0, 10)
    : [];
  return { url, folder: cleanText(raw.folder), tags };
}

export function normalizeFavorites(list) {
  if (!Array.isArray(list)) return [];
  const seen = new Set();
  const result = [];
  for (const entry of list) {
    const favorite = normalizeFavorite(entry);
    if (favorite && !seen.has(favorite.url)) {
      seen.add(favorite.url);
      result.push(favorite);
    }
    if (result.length >= MAX_FAVORITES) break;
  }
  return result;
}

export function normalizeRecent(list) {
  if (!Array.isArray(list)) return [];
  return [...new Set(list.map(value => webURL(value ?? "")).filter(Boolean))].slice(0, 8);
}

function base64(bytes) {
  let result = "";
  for (const byte of new Uint8Array(bytes)) result += String.fromCharCode(byte);
  return btoa(result);
}

function bytes(text) {
  return Uint8Array.from(atob(text), character => character.charCodeAt(0));
}

async function keyFor(passphrase, salt) {
  const input = await crypto.subtle.importKey("raw", encoder.encode(passphrase), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt, iterations: 600000, hash: "SHA-256" },
    input, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"],
  );
}

/** Encrypt any JSON payload (v1 array or v2 object) for sync/backup. */
export async function encryptSyncPayload(payload, passphrase, revision) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await keyFor(passphrase, salt);
  const ciphertext = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv }, key, encoder.encode(JSON.stringify(payload)),
  );
  return { revision, salt: base64(salt), iv: base64(iv), ciphertext: base64(ciphertext) };
}

/**
 * Decrypt a sync/backup record. Accepts v1 (array of URL strings or favorite
 * objects) and v2 ({ favorites, recent }). Always returns
 * { favorites: [{url,folder,tags}], recent: [url...], version }.
 */
export async function decryptSyncPayload(record, passphrase) {
  const key = await keyFor(passphrase, bytes(record.salt));
  const plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: bytes(record.iv) }, key, bytes(record.ciphertext),
  );
  const values = JSON.parse(decoder.decode(plain));
  if (Array.isArray(values)) {
    if (values.length > MAX_FAVORITES) throw new Error("Invalid favorites");
    const favorites = normalizeFavorites(values);
    if (favorites.length !== values.length) throw new Error("Invalid favorites");
    return { favorites, recent: [], version: 1 };
  }
  if (values && typeof values === "object" && Array.isArray(values.favorites)) {
    if (values.favorites.length > MAX_FAVORITES) throw new Error("Invalid favorites");
    const favorites = normalizeFavorites(values.favorites);
    if (favorites.length !== values.favorites.length) throw new Error("Invalid favorites");
    return { favorites, recent: normalizeRecent(values.recent), version: 2 };
  }
  throw new Error("Invalid favorites");
}

// Backwards-compatible names (pre-v0.5.0 callers).
export const encryptFavorites = encryptSyncPayload;
export async function decryptFavorites(record, passphrase) {
  return (await decryptSyncPayload(record, passphrase)).favorites;
}

// ---- Netscape bookmark HTML import/export ----

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

export function bookmarksToHtml(favorites) {
  const byFolder = new Map();
  for (const favorite of normalizeFavorites(favorites)) {
    const folder = favorite.folder || "";
    if (!byFolder.has(folder)) byFolder.set(folder, []);
    byFolder.get(folder).push(favorite);
  }
  const lines = [
    "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
    '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
    "<TITLE>Bookmarks</TITLE>",
    "<H1>Bookmarks</H1>",
    "<DL><p>",
  ];
  const stamp = Math.floor(Date.now() / 1000);
  const item = favorite => {
    const tags = favorite.tags.length ? ` TAGS="${escapeHtml(favorite.tags.join(","))}"` : "";
    return `    <DT><A HREF="${escapeHtml(favorite.url)}" ADD_DATE="${stamp}"${tags}>${escapeHtml(favorite.url)}</A>`;
  };
  for (const [folder, items] of byFolder) {
    if (!folder) { lines.push(...items.map(item)); continue; }
    lines.push(`    <DT><H3 ADD_DATE="${stamp}">${escapeHtml(folder)}</H3>`, "    <DL><p>",
      ...items.map(item), "    </DL><p>");
  }
  lines.push("</DL><p>", "");
  return lines.join("\n");
}

/** Parse a Netscape bookmark file (browser export) into favorite objects. */
export function parseBookmarksHtml(html) {
  const doc = new DOMParser().parseFromString(String(html), "text/html");
  const favorites = [];
  const walk = (node, folder) => {
    for (const child of node.children ?? []) {
      if (child.tagName === "DT") {
        const heading = child.querySelector(":scope > H3");
        const anchor = child.querySelector(":scope > A");
        if (anchor) {
          const tags = (anchor.getAttribute("TAGS") ?? "").split(",").map(tag => tag.trim()).filter(Boolean);
          const favorite = normalizeFavorite({ url: anchor.getAttribute("HREF") ?? "", folder, tags });
          if (favorite) favorites.push(favorite);
        }
        const nested = child.querySelector(":scope > DL");
        if (nested) walk(nested, heading ? heading.textContent.trim() : folder);
      } else if (child.tagName === "DL" || child.tagName === "P") {
        walk(child, folder);
      }
    }
  };
  walk(doc.body, "");
  return normalizeFavorites(favorites);
}
