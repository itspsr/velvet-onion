// Velvet Onion UI strings: English + Hindi.
// Static labels use data-i18n / data-i18n-placeholder / data-i18n-aria in
// index.html; dynamic messages in app.js use t(key).

const STRINGS = {
  en: {
    connect: "Connect", disconnect: "Disconnect", newIdentity: "New identity",
    tools: "Tools", theme: "Theme", language: "हिन्दी",
    welcomeTitle: "Open your remote browser",
    welcomeText: "Search, open websites, or enter an onion address in the remote Firefox address bar.",
    destinationLabel: "Website or search terms",
    destinationPlaceholder: "example.org or a .onion address",
    open: "Open", pin: "Pin link", folder: "Folder (optional)", tags: "Tags, comma separated (optional)",
    favorites: "Favorites", recent: "Recently opened here", allFolders: "All folders",
    syncTitle: "Encrypted favorites sync", syncPhrase: "Sync passphrase",
    pull: "Pull", push: "Push", exportBackup: "Export encrypted backup",
    importBackup: "Restore encrypted backup",
    sessionRestore: "Include recent destinations in encrypted sync (session restore)",
    bookmarkImport: "Import bookmarks (HTML)", bookmarkExport: "Export bookmarks (HTML)",
    unlock: "Unlock workspace", lock: "Lock workspace",
    recoveryVerifyTitle: "Use a recovery code", recoveryCode: "Recovery code",
    totpVerifyTitle: "Use an authenticator code", totpCode: "6-digit code", verify: "Verify",
    address: "Address", newTab: "New tab", bookmarks: "Bookmarks", history: "History",
    privateWindow: "Private window", checkTor: "Check Tor", keyboard: "Keyboard",
    startPage: "Start page", touchGestures: "Touch gestures", endSession: "End session",
    fullScreen: "Full screen", more: "More", panic: "Panic",
    printPdf: "Print / Save PDF", screenshot: "Screenshot",
    circuit: "Tor circuit", refresh: "Refresh", exitIp: "Exit IP", exitCountry: "Exit country",
    bootstrap: "Bootstrap", lastVerified: "Last verified",
    securitySearch: "Security & search", securityLevel: "Security level",
    standard: "Standard", safer: "Safer", safest: "Safest",
    searchEngine: "Search engine", fingerprint: "Fingerprint protection",
    display: "Display", scaling: "Resolution / scaling", quality: "Quality",
    scaleFit: "Scale to fit window", resizeRemote: "Resize remote desktop", actualSize: "Actual size (1:1)",
    saver: "Data saver", balanced: "Balanced", sharp: "Sharp",
    clipboard: "Clipboard", copyFromRemote: "Copy from remote", pasteToRemote: "Paste to remote",
    typeIntoRemote: "Type into remote",
    files: "Files", upload: "Upload", leakTest: "Leak test", runLeakTest: "Run leak test",
    guestLink: "Guest link (view only)", createGuest: "Create guest link", copyLink: "Copy link",
    accountSecurity: "Passkeys, recovery & authenticator",
    addPasskey: "Add another passkey", genRecovery: "Generate recovery codes",
    setupTotp: "Set up authenticator (TOTP)",
    loginActivity: "Login activity", activityLog: "Activity log",
    updates: "Updates", checkUpdates: "Check for updates",
    demoBanner: "Demo mode: this workspace auto-wipes, and encrypted sync and guest links are disabled.",
    autoWipe: "Auto-wipe in", guestMode: "Guest view (read-only)",
    onionAvailable: "This site also has an onion address:", openOnion: "Open onion version",
    audioExperimental: "Audio (experimental)",
    close: "Close", copyCodes: "Copy codes", downloadCodes: "Download codes", guestMinutes: "Guest link duration", clipboardText: "Clipboard text", sendText: "Send text", enter: "Enter", typeIntoFirefox: "Type into Firefox",
    touchTitle: "Touch gestures",
  },
  hi: {
    connect: "कनेक्ट करें", disconnect: "डिस्कनेक्ट करें", newIdentity: "नई पहचान",
    tools: "टूल्स", theme: "थीम", language: "English",
    welcomeTitle: "अपना रिमोट ब्राउज़र खोलें",
    welcomeText: "रिमोट Firefox के एड्रेस बार में खोजें, वेबसाइट खोलें या onion पता डालें।",
    destinationLabel: "वेबसाइट या खोज शब्द",
    destinationPlaceholder: "example.org या .onion पता",
    open: "खोलें", pin: "लिंक पिन करें", folder: "फ़ोल्डर (वैकल्पिक)", tags: "टैग, कॉमा से अलग (वैकल्पिक)",
    favorites: "पसंदीदा", recent: "हाल में यहाँ खोले गए", allFolders: "सभी फ़ोल्डर",
    syncTitle: "एन्क्रिप्टेड पसंदीदा सिंक", syncPhrase: "सिंक पासफ़्रेज़",
    pull: "लाएँ (Pull)", push: "भेजें (Push)", exportBackup: "एन्क्रिप्टेड बैकअप निर्यात करें",
    importBackup: "एन्क्रिप्टेड बैकअप बहाल करें",
    sessionRestore: "एन्क्रिप्टेड सिंक में हाल के गंतव्य शामिल करें (सत्र बहाली)",
    bookmarkImport: "बुकमार्क आयात करें (HTML)", bookmarkExport: "बुकमार्क निर्यात करें (HTML)",
    unlock: "वर्कस्पेस अनलॉक करें", lock: "वर्कस्पेस लॉक करें",
    recoveryVerifyTitle: "रिकवरी कोड का उपयोग करें", recoveryCode: "रिकवरी कोड",
    totpVerifyTitle: "ऑथेंटिकेटर कोड का उपयोग करें", totpCode: "6-अंकों का कोड", verify: "सत्यापित करें",
    address: "एड्रेस", newTab: "नया टैब", bookmarks: "बुकमार्क", history: "इतिहास",
    privateWindow: "निजी विंडो", checkTor: "Tor जाँचें", keyboard: "कीबोर्ड",
    startPage: "प्रारंभ पृष्ठ", touchGestures: "टच जेस्चर", endSession: "सत्र समाप्त करें",
    fullScreen: "फ़ुल स्क्रीन", more: "और", panic: "पैनिक",
    printPdf: "प्रिंट / PDF सहेजें", screenshot: "स्क्रीनशॉट",
    circuit: "Tor सर्किट", refresh: "ताज़ा करें", exitIp: "एग्ज़िट IP", exitCountry: "एग्ज़िट देश",
    bootstrap: "बूटस्ट्रैप", lastVerified: "अंतिम सत्यापन",
    securitySearch: "सुरक्षा और खोज", securityLevel: "सुरक्षा स्तर",
    standard: "मानक", safer: "अधिक सुरक्षित", safest: "सबसे सुरक्षित",
    searchEngine: "खोज इंजन", fingerprint: "फ़िंगरप्रिंट सुरक्षा",
    display: "डिस्प्ले", scaling: "रिज़ॉल्यूशन / स्केलिंग", quality: "गुणवत्ता",
    scaleFit: "विंडो के अनुसार स्केल करें", resizeRemote: "रिमोट डेस्कटॉप का आकार बदलें", actualSize: "वास्तविक आकार (1:1)",
    saver: "डेटा सेवर", balanced: "संतुलित", sharp: "स्पष्ट (Sharp)",
    clipboard: "क्लिपबोर्ड", copyFromRemote: "रिमोट से कॉपी करें", pasteToRemote: "रिमोट पर पेस्ट करें",
    typeIntoRemote: "रिमोट में टाइप करें",
    files: "फ़ाइलें", upload: "अपलोड करें", leakTest: "लीक परीक्षण", runLeakTest: "लीक परीक्षण चलाएँ",
    guestLink: "अतिथि लिंक (केवल देखें)", createGuest: "अतिथि लिंक बनाएँ", copyLink: "लिंक कॉपी करें",
    accountSecurity: "पासकी, रिकवरी और ऑथेंटिकेटर",
    addPasskey: "एक और पासकी जोड़ें", genRecovery: "रिकवरी कोड बनाएँ",
    setupTotp: "ऑथेंटिकेटर सेट करें (TOTP)",
    loginActivity: "लॉगिन गतिविधि", activityLog: "गतिविधि लॉग",
    updates: "अपडेट", checkUpdates: "अपडेट जाँचें",
    demoBanner: "डेमो मोड: यह वर्कस्पेस अपने आप मिट जाता है, और एन्क्रिप्टेड सिंक व अतिथि लिंक बंद हैं।",
    autoWipe: "ऑटो-वाइप में शेष", guestMode: "अतिथि दृश्य (केवल पढ़ने के लिए)",
    onionAvailable: "इस साइट का onion पता भी है:", openOnion: "Onion संस्करण खोलें",
    audioExperimental: "ऑडियो (प्रयोगात्मक)",
    close: "बंद करें", copyCodes: "कोड कॉपी करें", downloadCodes: "कोड डाउनलोड करें", guestMinutes: "अतिथि लिंक अवधि", clipboardText: "क्लिपबोर्ड पाठ", sendText: "पाठ भेजें", enter: "Enter", typeIntoFirefox: "Firefox में टाइप करें",
    touchTitle: "टच जेस्चर",
  },
};

let lang = "en";
try {
  const stored = localStorage.getItem("velvet-lang");
  if (stored === "hi" || stored === "en") lang = stored;
} catch { /* storage unavailable */ }

export function getLang() { return lang; }

export function t(key) {
  return STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
}

export function setLang(next) {
  lang = next === "hi" ? "hi" : "en";
  try { localStorage.setItem("velvet-lang", lang); } catch { /* ignore */ }
  applyI18n();
  return lang;
}

export function applyI18n(root = document) {
  document.documentElement.lang = lang;
  for (const el of root.querySelectorAll("[data-i18n]")) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of root.querySelectorAll("[data-i18n-placeholder]")) {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  }
  for (const el of root.querySelectorAll("[data-i18n-aria]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nAria));
  }
}
