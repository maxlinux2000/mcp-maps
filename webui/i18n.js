/* Copyright (C) 2026 maxlinux2000 · SPDX-License-Identifier: GPL-3.0-or-later */
/* Idiomas del visor (es por defecto; en, fr, it, de) y puente con KASAII (lang, theme). */
(function () {
  "use strict";
  const SUP = ["es", "en", "fr", "it", "de"];
  const norm = (v) => { v = String(v || "").toLowerCase().slice(0, 2); return SUP.includes(v) ? v : null; };
  const q = new URLSearchParams(location.search);
  // Las traducciones viven en i18n/{en,fr,it,de}.json (clave = frase española); el servidor las inyecta aquí al servir /i18n.js.
  const TR = /*__TR__*/{};
  let lang = norm(q.get("lang")) || norm((navigator.languages || [navigator.language])[0]) || "en";
  try { if (!q.get("lang") && localStorage.getItem("mcpmaps.lang")) lang = norm(localStorage.getItem("mcpmaps.lang")) || lang; } catch (_) {}

  /** Traduce una frase en español (la clave es el propio texto español); {0},{1}… se sustituyen. */
  function _(s, ...a) {
    let t = lang === "es" ? s : ((TR[s] || {})[lang] || s);
    if (t.startsWith("rt:")) t = t.slice(3);
    a.forEach((x, i) => { t = t.split("{" + i + "}").join(x); });
    return t;
  }
  function applyDom(root) {
    (root || document).querySelectorAll("[data-i18n],[data-i18n-title],[data-i18n-ph],[data-i18n-html]").forEach((e) => {
      if (e.dataset.i18n !== undefined) { e.dataset.es = e.dataset.es || e.dataset.i18n || e.textContent.trim(); e.textContent = _(e.dataset.es); }
      if (e.dataset.i18nHtml !== undefined) { e.dataset.esHtml = e.dataset.esHtml || e.innerHTML.trim(); e.innerHTML = _(e.dataset.esHtml); }
      if (e.dataset.i18nTitle !== undefined) { e.dataset.esTitle = e.dataset.esTitle || e.dataset.i18nTitle; e.title = _(e.dataset.esTitle); e.setAttribute("aria-label", e.title); }
      if (e.dataset.i18nPh !== undefined) { e.dataset.esPh = e.dataset.esPh || e.dataset.i18nPh; e.placeholder = _(e.dataset.esPh); }
    });
    document.documentElement.lang = lang;
  }
  function setLang(l) {
    const n = norm(l); if (!n || n === lang) return;
    lang = n; applyDom();
    window.dispatchEvent(new CustomEvent("kasaii-lang", { detail: n }));
  }
  function setTheme(t) {
    const light = t === "light";
    document.documentElement.classList.toggle("light", light);
    window.dispatchEvent(new CustomEvent("kasaii-theme", { detail: light ? "light" : "dark" }));
  }
  // Idioma en cada petición al servidor (contrato KASAII: X-Kasaii-Lang)
  const _fetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    try {
      const url = typeof input === "string" ? input : input.url;
      if (!/^https?:/i.test(url) || new URL(url).origin === location.origin || /^http:\/\/(127\.0\.0\.1|localhost)/.test(url)) {
        init = Object.assign({}, init); const h = new Headers(init.headers || {}); h.set("X-Kasaii-Lang", lang); init.headers = h;
      }
    } catch (_) {}
    return _fetch(input, init);
  };
  window.addEventListener("message", (e) => {
    const d = e.data || {};
    if (d.type === "kasaii:lang") setLang(d.lang);
    else if (d.type === "kasaii:theme") setTheme(d.theme);
  });
  /** Número con los decimales del idioma activo (coma en es, fr, it; punto en en). */
  function num(n, d) {
    n = Number(n); if (!isFinite(n)) return String(n);
    d = d == null ? 0 : d;
    try { return new Intl.NumberFormat(lang, { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: false }).format(n); }
    catch (_e) { return n.toFixed(d); }
  }
  window.I18N = { _: _, num, lang: () => lang, setLang, setTheme, applyDom };
  window._ = _;
  setTheme(q.get("theme") === "light" ? "light" : "dark");
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => applyDom()); else applyDom();
})();
