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

  let key = "";
  try { key = localStorage.getItem("key") || ""; } catch (_) {}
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
      throw new Error("Mot de passe requis.");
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

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    start(input.value);
  });

  // Coller un lien lance directement la traduction.
  input.addEventListener("paste", () => {
    setTimeout(() => {
      if (/^\s*\S*https?:\/\/\S+/.test(input.value)) start(input.value);
    }, 0);
  });

  $("keyBtn").addEventListener("click", () => {
    key = $("key").value.trim();
    try { localStorage.setItem("key", key); } catch (_) {}
    passwordBox.hidden = true;
    if (pendingUrl) start(pendingUrl);
  });

  // Lien reçu via le menu Partager (Android) ou ?url=…
  const params = new URLSearchParams(location.search);
  const shared = params.get("url") || params.get("text");
  if (shared) {
    const match = shared.match(/https?:\/\/\S+/);
    input.value = match ? match[0] : shared;
    history.replaceState(null, "", location.pathname);
    start(input.value);
  }
})();
