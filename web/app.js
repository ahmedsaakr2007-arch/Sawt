"use strict";
const $ = (s) => document.querySelector(s);
const main = $("#main");
const S = { me: null, st: null, view: "login", chat: null, contacts: [], last: 0, rec: null, draft: "", lang: localStorage.getItem("sawt_lang") || "ar", theme: localStorage.getItem("sawt_theme") || "system", palette: localStorage.getItem("sawt_palette") || "a", size: localStorage.getItem("sawt_size") || "xl", regMode: false, poll: null, srHinted: false };

function t(k, v) {
  let s = (I18N[S.lang] && I18N[S.lang][k]) || I18N.en[k] || k;
  for (const [a, b] of Object.entries(v || {})) s = s.replaceAll("{" + a + "}", b);
  return s;
}
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, ""); else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
}
const ICONS = {
  speaker: '<path d="M3 9v6h4l5 4V5L7 9H3z"/><path d="M16 8.5a5 5 0 010 7M18.5 6a8.5 8.5 0 010 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  back: '<path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>',
  mic: '<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  rec: '<circle cx="12" cy="12" r="7"/>',
  send: '<path d="M3 20l18-8L3 4v6l11 2-11 2z"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5" fill="var(--cam, #fff)"/>',
  book: '<path d="M4 5h7v14H4zM13 5h7v14h-7z"/>',
  gear: '<path d="M10 2h4l.6 2.8 2.1 1.2 2.7-.9 2 3.4-2.1 1.9v2.4l2.1 1.9-2 3.4-2.7-.9-2.1 1.2L14 22h-4l-.6-2.8-2.1-1.2-2.7.9-2-3.4 2.1-1.9v-2.4L2.6 8.7l2-3.4 2.7.9 2.1-1.2z"/><circle cx="12" cy="12" r="3" fill="var(--cam, #fff)"/>',
  sun: '<circle cx="12" cy="12" r="5"/><path d="M12 1v4M12 19v4M1 12h4M19 12h4M4 4l3 3M17 17l3 3M20 4l-3 3M7 17l-3 3" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 019.5 4 8.5 8.5 0 1020 14.5z"/>',
  check: '<path d="M5 12l5 5 9-10" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>',
  cross: '<path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="3.5" stroke-linecap="round"/>',
};
function icon(n) { const e = document.createElement("span"); e.className = "ic"; e.setAttribute("aria-hidden", "true"); e.innerHTML = '<svg viewBox="0 0 24 24" width="1.3em" height="1.3em" fill="currentColor">' + ICONS[n] + "</svg>"; return e; }
function lbl(n, text) { return [icon(n), h("span", {}, text)]; }
function toast(msg) { const el = $("#toast"); el.textContent = msg; el.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => (el.hidden = true), 3500); speak(msg); }

/* ---------- speech out ---------- */
const TTS = window.speechSynthesis || null;
let voices = [];
function loadVoices() { if (TTS) voices = TTS.getVoices(); }
if (TTS) { loadVoices(); TTS.onvoiceschanged = loadVoices; }
function setting(k, d) { return S.st ? S.st[k] : d; }
function pickVoice() {
  const want = setting("voice", "");
  let v = voices.find((x) => x.voiceURI === want || x.name === want);
  if (!v) v = voices.find((x) => x.lang.toLowerCase().startsWith(S.lang)) || null;
  return v;
}
function showSpeaking(text, on) {
  $("#speaking").classList.toggle("on", on);
  $("#speakingText").textContent = on ? text : "";
}
function speak(text, opt) {
  opt = opt || {};
  if (!text) return;
  if (srOn()) { showSpeaking("", false); return; }
  showSpeaking(text, true);
  if (!TTS) return;
  if (!opt.queue) TTS.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const v = pickVoice();
  if (v) { u.voice = v; u.lang = v.lang; } else u.lang = S.lang === "ar" ? "ar-SA" : "en-US";
  u.rate = setting("rate", 1); u.pitch = setting("pitch", 1); u.volume = setting("volume", 1);
  u.onend = u.onerror = () => { if (!TTS.speaking && !TTS.pending) showSpeaking("", false); };
  TTS.speak(u);
}
function stopSpeaking() { if (TTS) TTS.cancel(); showSpeaking("", false); }

/* ---------- screen reader mode ----------
 * Two voices must never talk at once. When the device screen reader is running,
 * or the user turns the mode on, Sawt keeps quiet and leaves the talking to the
 * screen reader, which reads the labels, roles and states that are on every
 * control. Nothing is announced on its own except through #srLive, a polite
 * region the screen reader picks up at its own pace. */
function srOn() { return !!(S.st && S.st.sr_mode); }
const srQueue = [];
let srBusy = false;
/* Announcements go through a queue, one at a time, with a pause between them.
 * Two messages that arrive together are both read, in order: a region whose text
 * is simply replaced would announce only the last one. */
function srAnnounce(text) {
  const live = $("#srLive");
  if (!live || !text) return;
  srQueue.push(text);
  if (srBusy) return;
  srBusy = true;
  const next = () => {
    const say = srQueue.shift();
    if (say === undefined) { srBusy = false; live.textContent = ""; return; }
    live.textContent = "";
    setTimeout(() => {
      live.textContent = say;
      setTimeout(next, Math.min(6000, 1200 + say.length * 30));
    }, 60);
  };
  next();
}

/* ---------- api ---------- */
async function api(method, url, body) {
  const r = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined, credentials: "same-origin" });
  let data = null; try { data = await r.json(); } catch (e) { /* empty */ }
  if (!r.ok) { const e = new Error((data && data.message) || r.statusText); e.code = data && data.error; e.status = r.status; throw e; }
  return data;
}

/* ---------- appearance ---------- */
function resolvedTheme() { return S.theme === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : S.theme; }
function applyLook() {
  const root = document.documentElement;
  root.lang = S.lang; root.dir = S.lang === "ar" ? "rtl" : "ltr";
  root.dataset.theme = resolvedTheme(); root.dataset.palette = S.palette; root.dataset.size = S.size;
  $("#btnBack").replaceChildren(...lbl("back", t("back")));
  $("#btnRead").replaceChildren(...lbl("speaker", t("readScreen")));
  $("#btnStop").replaceChildren(...lbl("stop", t("stop")));
  const tn = t("theme_" + resolvedTheme());
  $("#btnTheme").replaceChildren(icon(resolvedTheme() === "light" ? "sun" : "moon"));
  $("#btnTheme").setAttribute("aria-label", t("themeBtn", { t: tn }));
  $("#skip").textContent = t("skip");
  $("#title").textContent = S.view === "chat" && S.chat ? t("chatWith", { n: S.chat.display_name }) : S.view === "settings" ? t("settings") : t("app") + " · " + t("tagline");
  $("#btnBack").hidden = !["chat", "settings"].includes(S.view);
}
async function saveSetting(patch) {
  Object.assign(S.st || {}, patch);
  if (patch.lang) { S.lang = patch.lang; localStorage.setItem("sawt_lang", S.lang); }
  if (patch.theme) { S.theme = patch.theme; localStorage.setItem("sawt_theme", S.theme); }
  if (patch.palette) { S.palette = patch.palette; localStorage.setItem("sawt_palette", S.palette); }
  if (patch.text_size) { S.size = patch.text_size; localStorage.setItem("sawt_size", S.size); }
  applyLook();
  if (S.me) { try { S.st = await api("PUT", "/api/settings", patch); } catch (e) { /* keep local */ } }
}
$("#btnTheme").onclick = () => {
  const next = resolvedTheme() === "dark" ? "light" : "dark";
  saveSetting({ theme: next }).then(() => speak(t("theme_" + next)));
};
$("#btnBack").onclick = () => go("chats");
$("#btnRead").onclick = () => readScreen();
$("#btnStop").onclick = stopSpeaking;

/* ---------- helpers ---------- */
function colList(cols) { return cols.map((c) => t("col_" + c)).join(S.lang === "ar" ? " و" : " and "); }
function autoDescription(m) {
  const x = m.meta || {};
  if (!x.colors) return "";
  const o = t("orient_" + x.orientation), b = t("bright_" + x.brightness);
  if (x.colors.length === 1) return t("descSame", { o, b, c: colList(x.colors) });
  const C = (k) => t("col_" + x[k]);
  return t("descTpl", { o, b, c: colList(x.colors), top: C("top"), bottom: C("bottom"), left: C("left"), right: C("right"), centre: C("centre") });
}
function msgSpeech(m, name) {
  const who = m.mine ? t("me") : name;
  if (m.kind === "image") {
    let s = (m.mine ? t("imgMine") : t("imgFrom", { n: name })) + " ";
    if (m.body) s += t("imgSender", { n: who, c: m.body }) + " ";
    return s + t("imgAuto", { d: autoDescription(m) });
  }
  return t("from", { n: who }) + ": " + m.body;
}
function fmtTime(s) { const d = new Date(s.replace(" ", "T") + "Z"); return d.toLocaleTimeString(S.lang === "ar" ? "ar-EG" : "en-GB", { hour: "2-digit", minute: "2-digit" }); }
function screenText() {
  if (S.view === "login") return t("screen_login");
  if (S.view === "settings") return t("screen_settings");
  if (S.view === "chats") return t("screen_chats", { c: S.contacts.length }) + " " + summaryLine();
  if (S.view === "chat") return t("chatWith", { n: S.chat.display_name });
  return "";
}
function readScreen() {
  if (srOn()) { main.focus({ preventScroll: true }); return; }
  const parts = [screenText()];
  if (S.view === "chats") S.contacts.forEach((c) => parts.push(contactLabel(c)));
  if (S.view === "chat") { parts.push(...(S.msgs || []).slice(-5).map((m) => msgSpeech(m, S.chat.display_name))); }
  stopSpeaking(); parts.forEach((p) => speak(p, { queue: true }));
}
function go(view, chat) {
  S.view = view; if (chat) S.chat = chat;
  applyLook(); main.innerHTML = "";
  ({ login: viewLogin, chats: viewChats, chat: viewChat, settings: viewSettings })[view]();
  main.focus({ preventScroll: true });
  setTimeout(() => speak(screenText()), 150);
}

/* ---------- views ---------- */
function field(id, label, type, val) {
  return h("div", {}, h("label", { for: id }, label), h("input", { id, type: type || "text", value: val || "", autocomplete: type === "password" ? (S.regMode ? "new-password" : "current-password") : id === "u" ? "username" : id === "n" ? "name" : "off", autocapitalize: "off", spellcheck: "false" }));
}
function viewLogin() {
  const reg = S.regMode;
  const form = h("form", { class: "stack", onsubmit: async (e) => {
    e.preventDefault();
    const body = { username: $("#u").value, password: $("#p").value };
    try {
      if (reg) { body.display_name = $("#n").value; body.lang = S.lang; await api("POST", "/api/register", body); } else await api("POST", "/api/login", body);
      await boot();
    } catch (er) { toast(er.code === "credentials" ? t("badLogin") : er.code === "taken" ? t("taken") : er.code === "rate" ? t("tooMany") : (er.code === "username" || er.code === "name" || er.code === "password") ? t("bad_" + er.code) : t("netErr")); }
  } },
    h("div", { class: "brand" }, h("img", { src: "logo.png", alt: "" }), h("div", {}, h("h2", {}, reg ? t("register") : t("signin")))),
    reg ? field("n", t("name")) : null, field("u", t("username")), field("p", t("password"), "password"),
    h("button", { class: "primary", type: "submit" }, reg ? t("doRegister") : t("doSignin")),
    h("button", { type: "button", onclick: () => { S.regMode = !reg; go("login"); } }, reg ? t("toSignin") : t("toRegister")),
    h("div", { class: "row" },
      h("button", { type: "button", "aria-label": "العربية", onclick: () => { S.lang = "ar"; localStorage.setItem("sawt_lang", "ar"); go("login"); } }, "العربية"),
      h("button", { type: "button", "aria-label": "English", onclick: () => { S.lang = "en"; localStorage.setItem("sawt_lang", "en"); go("login"); } }, "English")),
  );
  main.append(form);
}
function summaryLine() {
  const unread = S.contacts.reduce((a, c) => a + c.unread, 0);
  const chats = S.contacts.filter((c) => c.unread).length;
  if (!unread) return t("chatSummaryNone");
  return unread === 1 && chats === 1 ? t("chatSummary1") : t("chatSummary", { u: unread, c: chats });
}
function contactLabel(c) {
  const sub = c.last ? (c.last.kind === "image" ? "[" + t("sendImage") + "] " + (c.last.body || "") : c.last.body) : t("noMsgs");
  const line = t("openChat", { n: c.display_name, u: c.unread ? t("unread", { n: c.unread }) : "" }) + (c.unread ? "" : " " + sub);
  return line.replace(/ {2,}/g, " ").trim();
}
async function refreshContacts() { S.contacts = await api("GET", "/api/contacts"); }
async function findPerson(name) {
  const v = (name || "").trim();
  if (!v) { toast(t("findHint")); return; }
  try {
    const c = await api("GET", "/api/find?username=" + encodeURIComponent(v));
    go("chat", { id: c.id, username: c.username, display_name: c.display_name, unread: 0, last: null });
  } catch (e) { toast(e.status === 404 ? t("noSuchUser") : e.message); }
}
async function viewChats() {
  main.append(h("h2", {}, t("chats")), h("p", { class: "summary", id: "summary", "aria-live": "polite" }, summaryLine()));
  const list = h("div", { class: "stack", id: "list" });
  const findIn = h("input", { id: "findu", type: "text", placeholder: t("findHint"), "aria-label": t("findHint"), autocapitalize: "off", spellcheck: "false" });
  main.append(list,
    h("form", { class: "row", onsubmit: (e) => { e.preventDefault(); findPerson(findIn.value); } },
      findIn, h("button", { type: "submit" }, t("find"))),
    h("div", { class: "row" }, h("button", { onclick: () => go("settings") }, lbl("gear", t("settings"))), h("button", { class: "danger", onclick: logout }, t("logout"))));
  try { await refreshContacts(); } catch (e) { return toast(t("netErr")); }
  drawContacts();
}
function drawContacts() {
  const sum = $("#summary"); if (sum) sum.textContent = summaryLine();
  const list = $("#list"); if (!list) return; list.innerHTML = "";
  if (!S.contacts.length) list.append(h("p", {}, t("noPeople")));
  S.contacts.forEach((c) => {
    const sub = c.last ? (c.last.kind === "image" ? "[" + t("sendImage") + "] " + (c.last.body || "") : c.last.body) : t("noMsgs");
    list.append(h("button", { class: "contact", "aria-label": contactLabel(c), onclick: () => go("chat", c) },
      h("span", { class: "avatar", "aria-hidden": "true" }, c.display_name.trim()[0].toUpperCase()),
      h("span", { style: "flex:1" }, h("div", { class: "name" }, c.display_name), h("div", { class: "sub" }, sub.slice(0, 60))),
      c.unread ? h("span", { class: "badge" }, c.unread) : null));
  });
}
async function logout() { try { await api("POST", "/api/logout"); } catch (e) { /* ignore */ } clearInterval(S.poll); S.me = null; S.st = null; go("login"); }

/* chat */
function msgNode(m) {
  const name = S.chat.display_name;
  const kids = [h("div", { class: "who" }, m.mine ? t("me") : name)];
  if (m.kind === "image") {
    kids.push(h("img", { src: m.image_url, alt: autoDescription(m) }));
    if (m.body) kids.push(h("div", {}, "“" + m.body + "”"));
    kids.push(h("div", { class: "desc" }, t("imgAuto", { d: autoDescription(m) })));
  } else kids.push(h("div", {}, m.body));
  kids.push(h("div", { class: "time" }, fmtTime(m.created_at)));
  return h("div", { class: "msg" + (m.mine ? " mine" : ""), tabindex: "0", role: "article", "data-say": msgSpeech(m, name) + " " + t("at", { t: fmtTime(m.created_at) }), "data-id": m.id }, kids);
}
async function viewChat() {
  S.msgs = []; S.draft = "";
  const list = h("div", { class: "msgs", id: "msgs", "aria-live": "off" });
  const ta = h("textarea", { id: "draft", rows: "1", placeholder: t("typeHere"), "aria-label": t("typeHere"), oninput: (e) => (S.draft = e.target.value) });
  const file = h("input", { type: "file", id: "file", accept: "image/*", hidden: true, onchange: pickImage });
  const mic = h("button", { id: "mic", class: "mic primary", onclick: toggleRec, "aria-label": t("mic") }, lbl("mic", t("mic")));
  const comp = h("div", { class: "composer" },
    h("div", { class: "row" }, mic, h("button", { class: "primary", id: "sendBtn", onclick: sendDraft, style: "flex:.8" }, lbl("send", t("send")))),
    ta,
    h("div", { class: "row small" },
      h("button", { onclick: () => file.click() }, lbl("camera", t("sendImage"))),
      h("button", { onclick: () => S.msgs.length && speak(msgSpeech(S.msgs[S.msgs.length - 1], S.chat.display_name)) }, lbl("speaker", t("readLast"))),
      h("button", { onclick: () => { stopSpeaking(); S.msgs.slice(-10).forEach((m) => speak(msgSpeech(m, S.chat.display_name), { queue: true })); } }, lbl("book", t("readAll")))), file);
  main.append(list, comp);
  try { S.msgs = await api("GET", "/api/messages/" + S.chat.id + "?mark=1"); } catch (e) { S.msgs = []; return toast(t("netErr")); }
  if (S.view !== "chat" || !$("#msgs")) return;
  S.msgs.forEach((m) => list.append(msgNode(m)));
  window.scrollTo(0, document.body.scrollHeight);
  list.querySelectorAll("img").forEach((im) => im.addEventListener("load", () => window.scrollTo(0, document.body.scrollHeight)));
}
function appendMsg(m) {
  if (S.msgs.some((x) => x.id === m.id)) return;
  S.msgs.push(m); const l = $("#msgs"); if (l) { l.append(msgNode(m)); window.scrollTo(0, document.body.scrollHeight); }
}
async function sendDraft() {
  const body = ($("#draft") ? $("#draft").value : S.draft).trim();
  if (!body) return speak(t("empty"));
  if (sendDraft.busy) return;
  sendDraft.busy = true;
  try { const m = await api("POST", "/api/messages/" + S.chat.id, { body }); $("#draft").value = ""; S.draft = ""; appendMsg(m); speak(t("sent")); }
  catch (e) { toast(e.code === "rate" ? t("tooMany") : t("netErr")); }
  finally { sendDraft.busy = false; }
}
function toggleRec() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = $("#mic");
  if (S.rec) { S.rec.stop(); return; }
  if (!SR) { speak(t("noSpeech")); $("#draft").focus(); return; }
  stopSpeaking();
  const r = new SR(); r.lang = S.lang === "ar" ? "ar-EG" : "en-US"; r.interimResults = false; r.maxAlternatives = 1;
  S.rec = r;
  mic.classList.add("rec"); mic.replaceChildren(...lbl("rec", t("micStop")));
  r.onstart = () => speak(t("listening"), { queue: true });
  r.onresult = (ev) => {
    const text = ev.results[0][0].transcript.trim();
    const cmd = text.toLowerCase().replace(/[.!؟?]/g, "");
    if (S.draft && ["send", "ارسل", "أرسل", "ارسال", "إرسال"].includes(cmd)) return sendDraft();
    S.draft = text; $("#draft").value = text; speak(t("heard", { t: text })); $("#sendBtn").focus();
  };
  r.onerror = () => speak(t("noSpeech"));
  r.onend = () => { S.rec = null; const m = $("#mic"); if (m) { m.classList.remove("rec"); m.replaceChildren(...lbl("mic", t("mic"))); } };
  try { r.start(); } catch (e) { S.rec = null; }
}
function shrinkImage(file) {
  // phone photos are often 8 MB+; shrink to at most 1600 px JPEG before upload
  return new Promise((resolve, reject) => {
    const u = URL.createObjectURL(file), im = new Image();
    im.onload = () => {
      const k = Math.min(1, 1600 / Math.max(im.naturalWidth, im.naturalHeight));
      const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(im.naturalWidth * k)); c.height = Math.max(1, Math.round(im.naturalHeight * k));
      const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(im, 0, 0, c.width, c.height);
      URL.revokeObjectURL(u); resolve(c.toDataURL("image/jpeg", 0.85));
    };
    im.onerror = () => { URL.revokeObjectURL(u); reject(new Error("img")); };
    im.src = u;
  });
}
async function pickImage(ev) {
  const f = ev.target.files[0]; if (!f) return;
  ev.target.value = "";
  let url;
  try { url = await shrinkImage(f); } catch (e) { return toast(t("imgBad")); }
  {
    const ta = h("textarea", { id: "cap", rows: "2", "aria-label": t("imgDescribe") });
    const opener = document.activeElement;
    const close = () => { modal.remove(); document.removeEventListener("keydown", onKey); if (opener && opener.focus) opener.focus(); };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    const modal = h("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-label": t("imgSend") }, h("div", { class: "card stack" },
      h("img", { src: url, alt: "" }), h("label", { for: "cap" }, t("imgDescribe")), ta,
      h("div", { class: "row" },
        h("button", { class: "primary", onclick: async () => {
          try { const m = await api("POST", "/api/messages/" + S.chat.id, { body: ta.value, image_b64: url.split(",")[1] }); appendMsg(m); close(); speak(t("sent")); } catch (e) { toast(e.code === "too_big" ? t("imgBig") : e.code === "image" ? t("imgBad") : t("netErr")); }
        } }, t("imgSend")),
        h("button", { onclick: close }, t("imgCancel")))));
    document.addEventListener("keydown", onKey);
    document.body.append(modal); ta.focus(); speak(t("imgDescribe"));
  }
}

/* settings */
function toggle(label, key) {
  const b = h("button", { class: "toggle", role: "switch", "aria-checked": String(!!S.st[key]) });
  const paint = () => { b.setAttribute("aria-checked", String(!!S.st[key])); b.replaceChildren(h("span", {}, label), h("strong", { class: "state" }, icon(S.st[key] ? "check" : "cross"), S.st[key] ? t("on") : t("off"))); b.setAttribute("aria-label", label + ". " + (S.st[key] ? t("on") : t("off"))); };
  paint();
  b.onclick = async () => { await saveSetting({ [key]: !S.st[key] }); paint(); speak(label + ". " + (S.st[key] ? t("on") : t("off"))); };
  return b;
}
function slider(id, label, key, min, max, step) {
  const fmt = (v) => (key === "volume" ? Math.round(v * 100) + "%" : "×" + Number(v).toFixed(1));
  const out = h("strong", { id: id + "v" }, fmt(S.st[key]));
  const inp = h("input", { type: "range", id, min, max, step, value: S.st[key], "aria-label": label + " " + fmt(S.st[key]) });
  let tm;
  inp.oninput = () => {
    const v = parseFloat(inp.value); out.textContent = fmt(v); inp.setAttribute("aria-label", label + " " + fmt(v));
    S.st[key] = v; clearTimeout(tm); tm = setTimeout(() => { saveSetting({ [key]: v }); speak(t("testPhrase")); }, 350);
  };
  return h("div", {}, h("label", { for: id }, label, " ", out), inp);
}
function viewSettings() {
  const vsel = h("select", { id: "voice", "aria-label": t("voice"), onchange: (e) => { saveSetting({ voice: e.target.value }); speak(t("testPhrase")); } });
  const fill = () => {
    vsel.innerHTML = ""; vsel.append(h("option", { value: "" }, t("defaultVoice")));
    voices.filter((v) => v.lang.toLowerCase().startsWith(S.lang)).forEach((v) => vsel.append(h("option", { value: v.voiceURI, selected: v.voiceURI === S.st.voice }, v.name)));
    count.textContent = TTS ? t("voiceAvail", { n: vsel.options.length - 1 }) : t("noTTS");
  };
  const count = h("p", { class: "hint" });
  if (TTS) { const old = TTS.onvoiceschanged; TTS.onvoiceschanged = () => { loadVoices(); if (S.view === "settings") fill(); }; }
  const themeBtns = ["system", "light", "dark"].map((x) => h("button", { class: S.theme === x ? "primary" : "", "aria-pressed": String(S.theme === x), onclick: async () => { await saveSetting({ theme: x }); go("settings"); } }, t("theme_" + x)));
  const palBtns = ["a", "b", "c"].map((x) => h("button", { class: S.palette === x ? "primary" : "", "aria-pressed": String(S.palette === x), onclick: async () => { await saveSetting({ palette: x }); go("settings"); } }, t("pal_" + x)));
  const sizeBtns = ["l", "xl", "xxl"].map((x) => h("button", { class: S.size === x ? "primary" : "", "aria-pressed": String(S.size === x), onclick: async () => { await saveSetting({ text_size: x }); go("settings"); } }, t("size_" + x)));
  main.append(
    h("h2", {}, t("accessibility")),
    toggle(t("srMode"), "sr_mode"),
    h("button", { onclick: () => startTour(true) }, lbl("book", t("tourBtn"))),
    h("h2", {}, t("voiceSettings")),
    slider("rate", t("rate"), "rate", 0.5, 2, 0.1), slider("pitch", t("pitch"), "pitch", 0.5, 2, 0.1), slider("vol", t("volume"), "volume", 0, 1, 0.1),
    h("div", {}, h("label", { for: "voice" }, t("voice")), vsel, count),
    h("button", { class: "primary", onclick: () => speak(t("testPhrase")) }, lbl("speaker", t("testVoice"))),
    toggle(t("autoRead"), "auto_read"), toggle(t("readFocus"), "read_on_focus"),
    h("h2", {}, t("language")),
    h("div", { class: "row" },
      h("button", { class: S.lang === "ar" ? "primary" : "", onclick: async () => { await saveSetting({ lang: "ar" }); go("settings"); } }, "العربية"),
      h("button", { class: S.lang === "en" ? "primary" : "", onclick: async () => { await saveSetting({ lang: "en" }); go("settings"); } }, "English")),
    h("h2", {}, t("appearance")), h("div", { class: "row" }, themeBtns), h("h2", {}, t("palette")), h("div", { class: "row" }, palBtns),
    h("h2", {}, t("textSize")), h("div", { class: "row" }, sizeBtns),
    h("p", { class: "hint" }, t("shortcuts")));
  fill();
}

/* ---------- the spoken first-run tour ---------- */
const TOUR = ["1", "2", "3", "4", "5"];
function startTour(replay) {
  let i = 0;
  const title = h("h2", { id: "tourTitle", tabindex: "-1" }), body = h("p");
  const next = h("button", { class: "primary" }), back = h("button", {}), close = h("button", {});
  const box = h("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "tourTitle" },
    h("div", { class: "card stack" }, title, body, h("div", { class: "row" }, next, back, close)));
  const paint = () => {
    title.textContent = t("tour" + TOUR[i] + "t"); body.textContent = t("tour" + TOUR[i] + "b");
    title.focus({ preventScroll: true });
    next.textContent = i === TOUR.length - 1 ? t("tourDone") : t("tourNext");
    back.textContent = t("tourBack"); close.textContent = t("tourClose");
    back.hidden = i === 0;
    if (srOn()) { srAnnounce(title.textContent + ". " + body.textContent); title.focus(); }
    else speak(title.textContent + ". " + body.textContent);
  };
  const finish = async () => {
    box.remove();
    try { await saveSetting({ tour_done: true }); } catch (e) { /* keep going */ }
    if (!srOn()) speak(t("tourEnd"));
    if (replay && $("#main")) main.focus({ preventScroll: true });
  };
  next.onclick = () => { if (i < TOUR.length - 1) { i += 1; paint(); } else finish(); };
  back.onclick = () => { if (i > 0) { i -= 1; paint(); } };
  close.onclick = finish;
  document.body.append(box); paint();
}

/* ---------- announcements & polling ---------- */
async function pollInbox() {
  if (!S.me) return;
  try {
    const items = await api("GET", "/api/inbox/new?after=" + S.last);
    for (const m of items) {
      S.last = Math.max(S.last, m.id);
      const inChat = S.view === "chat" && S.chat && S.chat.id === m.sender_id;
      if (inChat) { appendMsg(m); api("GET", "/api/messages/" + m.sender_id + "?mark=1&after=" + m.id); }
      if (setting("auto_read", true)) {
        const say = msgSpeech(m, m.sender_name);
        if (srOn()) srAnnounce(say); else speak(say, { queue: true });
      }
    }
    if (items.length && S.view === "chats") { await refreshContacts(); drawContacts(); }
  } catch (e) { if (e.status === 401) logout(); }
}

/* ---------- keyboard & focus reading ---------- */
let pointerUsed = false;
document.addEventListener("pointerdown", () => { pointerUsed = true; }, { capture: true });
document.addEventListener("focusin", () => {
  if (pointerUsed || !S.me || (S.st && S.st.sr_mode) || S.srHinted || localStorage.getItem("sawt_sr_hint")) return;
  S.srHinted = true; try { localStorage.setItem("sawt_sr_hint", "1"); } catch (e) {}
  srAnnounce(t("srDetect"));
});
document.addEventListener("focusin", (e) => {
  if (!setting("read_on_focus", true) || !S.me && S.view !== "login") return;
  const el = e.target; if (el === document.body || el === main) return;
  let say = el.dataset.say || el.getAttribute("aria-label");
  if (!say) { const lab = el.id && document.querySelector('label[for="' + el.id + '"]'); say = lab ? lab.textContent : el.textContent; }
  if (el.tagName === "INPUT" && el.type !== "range" && el.type !== "file") say = (say || "") + (el.type === "password" ? "" : "");
  if (say) speak(say.trim());
});
document.addEventListener("keydown", (e) => {
  const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
  if (e.key === "Escape") stopSpeaking();
  else if (!typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
    if (e.key.toLowerCase() === "r") readScreen();
    else if (e.key.toLowerCase() === "m" && S.view === "chat") toggleRec();
  }
});

/* ---------- boot ---------- */
async function boot() {
  try {
    S.me = await api("GET", "/api/me"); S.st = S.me.settings; S.last = S.me.last_incoming_id;
    S.lang = S.st.lang; S.theme = S.st.theme; S.palette = S.st.palette; S.size = S.st.text_size;
    localStorage.setItem("sawt_palette", S.palette);
    localStorage.setItem("sawt_lang", S.lang); localStorage.setItem("sawt_theme", S.theme); localStorage.setItem("sawt_size", S.size);
    clearInterval(S.poll); S.poll = setInterval(pollInbox, 2500);
    go("chats");
    if (!S.st.tour_done) setTimeout(() => { if (S.view === "chats" && !$(".modal")) startTour(false); }, 1400);
  } catch (e) { S.me = null; go("login"); }
}
applyLook();
if (!TTS) setTimeout(() => toast(t("noTTS")), 500);
boot();
