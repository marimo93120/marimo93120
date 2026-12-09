(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const form = $("form");
  const input = $("url");
  const go = $("go");
  const status = $("status");
  const bar = $("bar");
  const result = $("result");
  const video = $("video");
  const text = $("text");
  const passwordBox = $("password");
  const setupBox = $("setup");

  // Le mot de passe arrive dans l'adresse (?key=…) via le QR code. On le laisse
  // dans l'adresse : « Sur l'écran d'accueil » le gardera ainsi.
  const params = new URLSearchParams(location.search);
  let key = params.get("key") || "";
  try {
    if (key) localStorage.setItem("key", key);
    else key = localStorage.getItem("key") || "";
  } catch (_) {}

  let pendingUrl = "";
  let timer = null;

  function withKey(path) {
    return key ? `${path}${path.includes("?") ? "&" : "?"}key=${encodeURIComponent(key)}` : path;
  }

  async function api(path, options = {}) {
    const response = await fetch(withKey(path), {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    });
    if (response.status === 401) {
      passwordBox.hidden = false;
      $("key").focus();
      throw new Error("Mot de passe requis : rescanne le QR code affiché sur l'ordinateur.");
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `Erreur ${response.status}`);
    return data;
  }

  function setStatus(message, { error = false, progress = null } = {}) {
    status.textContent = message || "";
    status.classList.toggle("error", error);
    bar.hidden = progress === null;
    if (progress !== null) bar.firstElementChild.style.width = Math.max(4, progress * 100) + "%";
  }

  function busy(on) {
    go.disabled = on;
    input.disabled = on;
  }

  /* -------------------------------------------------------------- */
  /* Première utilisation : clé Groq                                 */
  /* -------------------------------------------------------------- */

  async function checkSetup() {
    try {
      const health = await (await fetch("/api/health")).json();
      const needsKey = !health.groq_key;
      setupBox.hidden = !needsKey;
      busy(needsKey);
      return !needsKey;
    } catch (_) {
      setStatus("Le serveur ne répond pas. L'ordinateur est-il allumé, fenêtre ouverte ?", { error: true });
      return false;
    }
  }

  async function saveGroqKey() {
    const value = $("groqKey").value.trim();
    if (!value) return;
    $("groqBtn").disabled = true;
    setStatus("Vérification de la clé…");
    try {
      await api("/api/setup", { method: "POST", body: JSON.stringify({ groq_api_key: value }) });
      setupBox.hidden = true;
      busy(false);
      setStatus("C'est prêt. Colle le lien d'une vidéo.");
      input.focus();
    } catch (error) {
      setStatus(error.message, { error: true });
    } finally {
      $("groqBtn").disabled = false;
    }
  }

  /* -------------------------------------------------------------- */
  /* Traduction d'un lien                                            */
  /* -------------------------------------------------------------- */

  async function start(url) {
    url = (url || "").trim();
    if (!url) return;
    pendingUrl = url;
    clearTimeout(timer);
    result.hidden = true;
    video.removeAttribute("src");
    video.replaceChildren();
    video.load();
    busy(true);
    setStatus("Envoi du lien…", { progress: 0.02 });
    try {
      const job = await api("/api/jobs", { method: "POST", body: JSON.stringify({ url }) });
      poll(job.id);
    } catch (error) {
      busy(false);
      setStatus(error.message, { error: true });
    }
  }

  function poll(id) {
    const tick = async () => {
      try {
        const job = await api(`/api/jobs/${id}`);
        if (job.status === "done" && job.result) return show(id, job.result);
        if (job.status === "error" || job.status === "cancelled") {
          busy(false);
          return setStatus(job.error || "La traduction a échoué.", { error: true });
        }
        setStatus(job.step || "…", { progress: job.progress || 0 });
      } catch (error) {
        setStatus(error.message, { error: true });
        return busy(false);
      }
      timer = setTimeout(tick, 1500);
    };
    tick();
  }

  function show(id, data) {
    busy(false);
    setStatus("");

    const track = document.createElement("track");
    track.kind = "subtitles";
    track.srclang = "fr";
    track.label = "Français";
    track.default = true;
    track.src = withKey(`/api/jobs/${id}/fr.vtt`);
    video.replaceChildren(track);
    video.src = withKey(`/api/jobs/${id}/video.mp4`);
    // Certains navigateurs n'activent la piste qu'une fois la vidéo chargée.
    video.addEventListener("loadedmetadata", () => {
      for (const t of video.textTracks) t.mode = "showing";
    }, { once: true });

    text.replaceChildren();
    for (const paragraph of (data.text || "").split(/\n{2,}/)) {
      if (!paragraph.trim()) continue;
      const p = document.createElement("p");
      p.textContent = paragraph.trim();
      text.appendChild(p);
    }

    result.hidden = false;
    result.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* -------------------------------------------------------------- */
  /* Événements                                                      */
  /* -------------------------------------------------------------- */

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    start(input.value);
  });

  // Coller un lien lance directement la traduction.
  input.addEventListener("paste", () => {
    setTimeout(() => {
      if (!input.disabled && /https?:\/\/\S+/.test(input.value)) start(input.value);
    }, 0);
  });

  $("groqBtn").addEventListener("click", saveGroqKey);
  $("groqKey").addEventListener("keydown", (event) => {
    if (event.key === "Enter") saveGroqKey();
  });

  $("keyBtn").addEventListener("click", () => {
    key = $("key").value.trim();
    try { localStorage.setItem("key", key); } catch (_) {}
    passwordBox.hidden = true;
    if (pendingUrl) start(pendingUrl);
  });

  // Lien reçu via le menu Partager (Android) ou ?url=…
  const shared = params.get("url") || params.get("text");

  checkSetup().then((ready) => {
    if (!ready || !shared) return;
    const match = shared.match(/https?:\/\/\S+/);
    input.value = match ? match[0] : shared;
    params.delete("url");
    params.delete("text");
    const rest = params.toString();
    history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : ""));
    start(input.value);
  });
})();
