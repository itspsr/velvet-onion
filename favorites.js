const encoder = new TextEncoder();
const decoder = new TextDecoder();

export function webURL(value) {
  const text = value.trim();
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

export async function encryptFavorites(favorites, passphrase, revision) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await keyFor(passphrase, salt);
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, encoder.encode(JSON.stringify(favorites)));
  return { revision, salt: base64(salt), iv: base64(iv), ciphertext: base64(ciphertext) };
}

export async function decryptFavorites(record, passphrase) {
  const key = await keyFor(passphrase, bytes(record.salt));
  const plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: bytes(record.iv) }, key, bytes(record.ciphertext),
  );
  const values = JSON.parse(decoder.decode(plain));
  if (!Array.isArray(values) || values.length > 30 || !values.every(value =>
    typeof value === "string" && webURL(value) === value)) {
    throw new Error("Invalid favorites");
  }
  return values;
}
