/* Traducteur vidéo — logique de l'interface (PWA). */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const STORE_KEY = "tv.settings";

  const el = {
    form: $("linkForm"),
    url: $("urlInput"),
    paste: $("pasteBtn"),
    submit: $("submitBtn"),
    formCard: $("formCard"),
    progressCard: $("progressCard"),
    progressStep: $("progressStep"),
    progressUrl: $("progressUrl"),
    bar: $("barFill"),
    cancel: $("cancelBtn"),
    errorCard: $("errorCard"),
    errorText: $("errorText"),
    retry: $("retryBtn"),
    resultCard: $("resultCard"),
    title: $("resultTitle"),
    sub: $("resultSub"),
    chips: $("resultChips"),
    thumb: $("thumb"),
    summary: $("summaryBox"),
    text: $("textBox"),
    copy: $("copyBtn"),
    share: $("shareBtn"),
    download: $("downloadBtn"),
    openVideo: $("openVideoBtn"),
    history: $("historyList"),
    historySection: $("historySection"),
    health: $("healthLine"),
    dialog: $("settingsDialog"),
    settingsBtn: $("settingsBtn"),
    apiBase: $("apiBase"),
    apiKey: $("apiKey"),
    toast: $("toast"),
  };

  let settings = loadSettings();
  let current = null; // { id, result }
  let pollTimer = null;
  let lastUrl = "";
  let view = "fr";

  /* ---------------------------------------------------------------- */
  /* Réglages                                                          */
  /* ---------------------------------------------------------------- */

  function loadSettings() {
    try {
      return Object.assign({ base: "", key: "" }, JSON.parse(localStorage.getItem(STORE_KEY) || "{}"));
    } catch {
      return { base: "", key: "" };
    }
  }

  function saveSettings() {
    localStorage.setItem(STORE_KEY, JSON.stringify(settings));
  }

  function apiUrl(path) {
    const base = (settings.base || "").replace(/\/+$/, "");
    return base + path;
  }

  async function api(path, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    if (settings.key) headers["X-API-Key"] = settings.key;
    const response = await fetch(apiUrl(path), Object.assign({}, options, { headers }));
    if (!response.ok) {
      let detail = `Erreur ${response.status}`;
      try {
        const body = await response.json();
        if (body && body.detail) detail = body.detail;
      } catch { /* réponse non JSON */ }
      throw new Error(detail);
    }
    return response.status === 204 ? null : response.json();
  }

  /* ---------------------------------------------------------------- */
  /* Affichage                                                         */
  /* ---------------------------------------------------------------- */

  function show(node, visible) {
    node.classList.toggle("hidden", !visible);
  }

  function toast(message) {
    el.toast.textContent = message;
    show(el.toast, true);
    clearTimeout(toast._t);
    toast._t = setTimeout(() => show(el.toast, false), 2200);
  }

  function setBusy(busy) {
    el.submit.disabled = busy;
    el.submit.textContent = busy ? "En cours…" : "Traduire en français";
    show(el.progressCard, busy);
  }

  function showError(message) {
    el.errorText.textContent = message;
    show(el.errorCard, true);
    show(el.progressCard, false);
    setBusy(false);
  }

  function chip(label) {
    const span = document.createElement("span");
    span.className = "chip";
    span.textContent = label;
    return span;
  }

  const SOURCE_LABELS = {
    subtitles: "sous-titres officiels",
    "auto-captions": "sous-titres automatiques",
    audio: "transcription audio",
  };

  function renderResult(result) {
    current = current || {};
    current.result = result;
    const video = result.video || {};
    const french = result.french || {};
    const transcript = result.transcript || {};

    el.title.textContent = video.title_fr || video.title || "Traduction";
    const bits = [video.uploader, video.duration_label, video.platform].filter(Boolean);
    el.sub.textContent = bits.join(" · ");

    if (video.thumbnail) {
      el.thumb.src = video.thumbnail;
      show(el.thumb, true);
    } else {
      show(el.thumb, false);
    }

    el.chips.replaceChildren();
    if (transcript.language) el.chips.appendChild(chip("langue : " + languageLabel(transcript.language)));
    if (transcript.source) el.chips.appendChild(chip(SOURCE_LABELS[transcript.source] || transcript.source));
    el.chips.appendChild(chip((french.blocks || []).length + " passages"));

    if (french.summary) {
      el.summary.innerHTML = miniMarkdown(french.summary);
      show(el.summary, true);
    } else {
      show(el.summary, false);
    }

    el.openVideo.href = video.url || "#";
    renderView();

    show(el.resultCard, true);
    show(el.progressCard, false);
    show(el.errorCard, false);
    setBusy(false);
    el.resultCard.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function renderView() {
    if (!current || !current.result) return;
    const french = current.result.french || {};
    const transcript = current.result.transcript || {};
    el.text.replaceChildren();

    if (view === "fr") {
      for (const paragraph of (french.text || "").split(/\n{2,}/)) {
        if (!paragraph.trim()) continue;
        const p = document.createElement("p");
        p.textContent = paragraph.trim();
        el.text.appendChild(p);
      }
    } else if (view === "timecoded") {
      for (const block of french.blocks || []) {
        const p = document.createElement("p");
        const tc = document.createElement("span");
        tc.className = "tc";
        tc.textContent = "[" + block.timecode + "]";
        p.appendChild(tc);
        p.appendChild(document.createTextNode(block.fr));
        el.text.appendChild(p);
      }
    } else if (view === "bilingual") {
      for (const block of french.blocks || []) {
        const pair = document.createElement("div");
        pair.className = "pair";
        const tc = document.createElement("span");
        tc.className = "tc";
        tc.textContent = block.timecode;
        const src = document.createElement("p");
        src.className = "src";
        src.dir = "auto";
        src.lang = sourceLang(transcript);
        src.textContent = block.source;
        const fr = document.createElement("p");
        fr.className = "fr";
        fr.textContent = block.fr;
        pair.append(tc, src, fr);
        el.text.appendChild(pair);
      }
    } else {
      // Transcription d'origine, découpée en passages pour rester lisible.
      const blocks = french.blocks || [];
      const passages = blocks.length ? blocks.map((b) => b.source) : [transcript.text || "(indisponible)"];
      for (const passage of passages) {
        const p = document.createElement("p");
        p.className = "src";
        p.dir = "auto";
        p.lang = sourceLang(transcript);
        p.textContent = passage;
        el.text.appendChild(p);
      }
    }

    const format = view === "fr" ? "txt" : view;
    el.download.href = apiUrl(
      `/api/jobs/${current.id}/export?format=${format}&download=true` +
        (settings.key ? `&key=${encodeURIComponent(settings.key)}` : "")
    );
  }

  const LANGUAGE_NAMES = { ar: "arabe", fr: "français", en: "anglais", es: "espagnol", tr: "turc", ur: "ourdou", fa: "persan", de: "allemand", it: "italien" };

  function languageLabel(raw) {
    return LANGUAGE_NAMES[sourceLang({ language: raw })] || raw;
  }

  /** Code langue de la transcription (Whisper renvoie « arabic », les sous-titres « ar »). */
  function sourceLang(transcript) {
    const raw = (transcript.language || "").toLowerCase();
    if (!raw) return "";
    const byName = { arabic: "ar", french: "fr", english: "en", spanish: "es", turkish: "tr", urdu: "ur", persian: "fa", german: "de", italian: "it" };
    return byName[raw] || raw.slice(0, 2);
  }

  function currentText() {
    if (!current || !current.result) return "";
    const french = current.result.french || {};
    if (view === "original") {
      const blocks = french.blocks || [];
      return blocks.length ? blocks.map((b) => b.source).join("\n\n") : current.result.transcript?.text || "";
    }
    if (view === "bilingual") {
      return (french.blocks || [])
        .map((b) => `[${b.timecode}]\n${b.source}\n${b.fr}`)
        .join("\n\n");
    }
    if (view === "timecoded") {
      return (french.blocks || []).map((b) => `[${b.timecode}] ${b.fr}`).join("\n\n");
    }
    return french.text || "";
  }

  /** Rendu minimal du markdown du résumé (gras + puces). */
  function miniMarkdown(source) {
    const escaped = source
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    return escaped
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/^- (.+)$/gm, "• $1")
      .replace(/\n/g, "<br>");
  }

  /* ---------------------------------------------------------------- */
  /* Traitement d'un lien                                              */
  /* ---------------------------------------------------------------- */

  async function submitUrl(url, force = false) {
    url = (url || "").trim();
    if (!url) return;
    lastUrl = url;
    show(el.errorCard, false);
    show(el.resultCard, false);
    setBusy(true);
    el.bar.style.width = "3%";
    el.progressStep.textContent = "Envoi du lien…";
    el.progressUrl.textContent = url;

    try {
      const created = await api("/api/jobs", {
        method: "POST",
        body: JSON.stringify({ url, force }),
      });
      current = { id: created.id, result: null };
      if (created.cached) el.progressStep.textContent = "Traduction déjà en mémoire…";
      poll(created.id);
    } catch (error) {
      showError(error.message);
    }
  }

  function poll(jobId) {
    clearTimeout(pollTimer);
    const tick = async () => {
      try {
        const job = await api(`/api/jobs/${jobId}`);
        el.progressStep.textContent = job.step || "…";
        el.bar.style.width = Math.max(3, Math.round((job.progress || 0) * 100)) + "%";

        if (job.status === "done" && job.result) {
          current = { id: job.id, result: job.result };
          renderResult(job.result);
          refreshHistory();
          return;
        }
        if (job.status === "error") {
          showError(job.error || "Erreur inconnue.");
          refreshHistory();
          return;
        }
        if (job.status === "cancelled") {
          setBusy(false);
          toast("Traduction annulée");
          refreshHistory();
          return;
        }
        pollTimer = setTimeout(tick, 1500);
      } catch (error) {
        showError(error.message);
      }
    };
    pollTimer = setTimeout(tick, 700);
  }

  /* ---------------------------------------------------------------- */
  /* Historique                                                        */
  /* ---------------------------------------------------------------- */

  async function refreshHistory() {
    try {
      const data = await api("/api/jobs?limit=25");
      const jobs = data.jobs || [];
      el.history.replaceChildren();
      show(el.historySection, jobs.length > 0);

      for (const job of jobs) {
        const li = document.createElement("li");

        const dot = document.createElement("span");
        dot.className =
          "dot " + (job.status === "done" ? "done" : job.status === "error" ? "error" : "running");
        li.appendChild(dot);

        const main = document.createElement("div");
        main.className = "h-main";
        const title = document.createElement("div");
        title.className = "h-title";
        title.textContent = (job.video && (job.video.title_fr || job.video.title)) || job.url;
        const sub = document.createElement("div");
        sub.className = "h-sub";
        sub.textContent =
          job.status === "done"
            ? new Date(job.created_at * 1000).toLocaleString("fr-FR")
            : job.status === "error"
              ? job.error || "échec"
              : job.step || "en cours";
        main.append(title, sub);
        main.addEventListener("click", () => openJob(job.id));
        li.appendChild(main);

        const del = document.createElement("button");
        del.className = "h-del";
        del.textContent = "×";
        del.setAttribute("aria-label", "Supprimer");
        del.addEventListener("click", async (event) => {
          event.stopPropagation();
          await api(`/api/jobs/${job.id}`, { method: "DELETE" }).catch(() => {});
          refreshHistory();
        });
        li.appendChild(del);

        el.history.appendChild(li);
      }
    } catch {
      show(el.historySection, false);
    }
  }

  async function openJob(jobId) {
    try {
      const job = await api(`/api/jobs/${jobId}`);
      if (job.status === "done" && job.result) {
        current = { id: job.id, result: job.result };
        renderResult(job.result);
      } else if (job.status === "error") {
        showError(job.error || "Erreur inconnue.");
      } else {
        current = { id: job.id, result: null };
        setBusy(true);
        el.progressUrl.textContent = job.url;
        poll(job.id);
      }
    } catch (error) {
      showError(error.message);
    }
  }

  /* ---------------------------------------------------------------- */
  /* Événements                                                        */
  /* ---------------------------------------------------------------- */

  el.form.addEventListener("submit", (event) => {
    event.preventDefault();
    el.url.blur();
    submitUrl(el.url.value);
  });

  el.paste.addEventListener("click", async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        el.url.value = text.trim();
        toast("Lien collé");
      }
    } catch {
      toast("Autorise l'accès au presse-papiers, ou colle à la main");
    }
  });

  el.cancel.addEventListener("click", async () => {
    clearTimeout(pollTimer);
    if (current && current.id) {
      await api(`/api/jobs/${current.id}`, { method: "DELETE" }).catch(() => {});
    }
    setBusy(false);
    refreshHistory();
  });

  el.retry.addEventListener("click", () => submitUrl(lastUrl, true));

  el.copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(currentText());
      toast("Texte copié");
    } catch {
      toast("Copie impossible sur ce navigateur");
    }
  });

  el.share.addEventListener("click", async () => {
    const text = currentText();
    const title = el.title.textContent;
    if (navigator.share) {
      try {
        await navigator.share({ title, text });
      } catch { /* partage annulé */ }
    } else {
      await navigator.clipboard.writeText(text).catch(() => {});
      toast("Texte copié (partage indisponible)");
    }
  });

  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      view = tab.dataset.view;
      renderView();
    });
  }

  el.settingsBtn.addEventListener("click", () => {
    el.apiBase.value = settings.base;
    el.apiKey.value = settings.key;
    el.dialog.showModal();
  });

  el.dialog.addEventListener("close", () => {
    if (el.dialog.returnValue === "save") {
      settings.base = el.apiBase.value.trim().replace(/\/+$/, "");
      settings.key = el.apiKey.value.trim();
      saveSettings();
      toast("Réglages enregistrés");
      checkHealth();
      refreshHistory();
    }
  });

  /* ---------------------------------------------------------------- */
  /* Démarrage                                                         */
  /* ---------------------------------------------------------------- */

  async function checkHealth() {
    try {
      const health = await api("/api/health");
      const problems = [];
      if (!health.stt_key) problems.push("clé de transcription manquante");
      if (!health.anthropic_key) problems.push("clé Anthropic manquante");
      if (!health.ffmpeg) problems.push("ffmpeg absent");
      el.health.textContent = problems.length
        ? "⚠︎ " + problems.join(" · ")
        : `✓ prêt — ${health.stt_model} + ${health.translation_model}`;
    } catch {
      el.health.textContent = "⚠︎ serveur injoignable — vérifie l'adresse dans les réglages";
    }
  }

  function bootstrapFromQuery() {
    const params = new URLSearchParams(location.search);
    const shared = params.get("url") || params.get("text") || params.get("lien");
    if (shared) {
      const match = shared.match(/https?:\/\/\S+/);
      const url = match ? match[0] : shared;
      el.url.value = url;
      history.replaceState(null, "", location.pathname);
      submitUrl(url);
    }
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
  }

  checkHealth();
  refreshHistory();
  bootstrapFromQuery();
})();
