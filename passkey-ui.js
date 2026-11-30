function fromBase64url(text) {
  const base64 = text.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), char => char.charCodeAt(0));
}

function toBase64url(buffer) {
  return btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

export async function getPasskey({ enrolling, options }) {
  options.challenge = fromBase64url(options.challenge);
  for (const key of ["allowCredentials", "excludeCredentials"]) {
    for (const item of options[key] ?? []) item.id = fromBase64url(item.id);
  }
  if (enrolling) options.user.id = fromBase64url(options.user.id);
  const credential = await navigator.credentials[enrolling ? "create" : "get"]({ publicKey: options });
  if (!credential) throw new Error("No passkey response was returned.");
  const response = {};
  for (const field of ["clientDataJSON", "attestationObject", "authenticatorData", "signature", "userHandle"]) {
    if (credential.response[field]) response[field] = toBase64url(credential.response[field]);
  }
  return {
    id: credential.id, rawId: toBase64url(credential.rawId), type: credential.type, response,
    clientExtensionResults: credential.getClientExtensionResults(),
  };
}
