"""Lancement tout-en-un : serveur, adresse publique pour l'iPhone, QR code.

    python -m backend.app.launch

1. Crée un mot de passe aléatoire (APP_API_KEY) : l'adresse publique ne sert
   à rien sans lui. Il est glissé dans le QR code, l'iPhone n'a rien à taper.
2. Ouvre un tunnel Cloudflare gratuit (sans compte) : une adresse https://…
   joignable depuis l'iPhone, en Wi-Fi comme en 4G/5G. Les vidéos restent
   téléchargées par cet ordinateur, que YouTube et Instagram ne bloquent pas.
3. Vérifie que l'adresse répond vraiment, puis ouvre une page avec le QR code.
4. Empêche l'ordinateur de se mettre en veille tant que la fenêtre est ouverte.
"""

from __future__ import annotations

import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
import webbrowser
from html import escape
from pathlib import Path

import httpx

from .config import REPO_ROOT, read_env_value, save_env_value

TOOLS_DIR = REPO_ROOT / ".tools"
CONNECT_PAGE = REPO_ROOT / "data" / "connect.html"
CLOUDFLARED_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/{asset}"
# L'adresse donnée par cloudflared (en excluant l'API, citée dans ses messages d'erreur).
TUNNEL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
TUNNEL_TIMEOUT = 60.0
REACHABLE_TIMEOUT = 120.0
LINE = "─" * 60


def say(message: str = "") -> None:
    print(message, flush=True)


# --------------------------------------------------------------------------
# Mot de passe et port
# --------------------------------------------------------------------------


def ensure_app_key() -> str:
    key = read_env_value("APP_API_KEY")
    if not key:
        key = secrets.token_urlsafe(12)
        save_env_value("APP_API_KEY", key)
    return key


def free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("Aucun port libre entre 8000 et 8019.")


def lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def keep_awake() -> None:
    """Empêche la mise en veille automatique tant que le programme tourne."""
    system = platform.system()
    if system == "Darwin" and shutil.which("caffeinate"):
        subprocess.Popen(
            ["caffeinate", "-i", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    elif system == "Windows":
        import ctypes

        es_continuous, es_system_required = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | es_system_required)


# --------------------------------------------------------------------------
# Tunnel Cloudflare
# --------------------------------------------------------------------------


def cloudflared_asset() -> tuple[str, str]:
    """(fichier à télécharger, nom local) selon le système."""
    system = platform.system()
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if system == "Windows":
        return "cloudflared-windows-amd64.exe", "cloudflared.exe"
    if system == "Darwin":
        return ("cloudflared-darwin-arm64.tgz" if arm else "cloudflared-darwin-amd64.tgz"), "cloudflared"
    return ("cloudflared-linux-arm64" if arm else "cloudflared-linux-amd64"), "cloudflared"


def cloudflared_path() -> Path:
    installed = shutil.which("cloudflared")
    if installed:
        return Path(installed)
    asset, name = cloudflared_asset()
    target = TOOLS_DIR / name
    if target.exists():
        return target

    say("Téléchargement de cloudflared (une seule fois)…")
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    download = TOOLS_DIR / (asset + ".part")
    with httpx.stream("GET", CLOUDFLARED_URL.format(asset=asset), follow_redirects=True, timeout=120) as response:
        response.raise_for_status()
        with download.open("wb") as handle:
            for chunk in response.iter_bytes():
                handle.write(chunk)

    if asset.endswith(".tgz"):
        with tarfile.open(download, "r:gz") as archive:
            member = next(
                m for m in archive.getmembers() if m.isfile() and Path(m.name).name == "cloudflared"
            )
            extracted = archive.extractfile(member)
            assert extracted is not None
            target.write_bytes(extracted.read())
        download.unlink()
    else:
        download.replace(target)
    if os.name != "nt":
        target.chmod(0o755)
    return target


class Tunnel:
    """Un tunnel « quick » de Cloudflare : gratuit, sans compte, adresse aléatoire."""

    def __init__(self, binary: Path, port: int) -> None:
        self.binary = binary
        self.port = port
        self.process: subprocess.Popen | None = None
        self.url: str | None = None
        self.log: list[str] = []
        self.closed = False
        self._ready = threading.Event()
        self._lock = threading.Lock()

    def start(self) -> str | None:
        with self._lock:
            if self.closed:
                return None
            self._stop_process()
            self._spawn()
        self._ready.wait(TUNNEL_TIMEOUT)
        if self.url is None:
            with self._lock:
                self._stop_process()
        return self.url

    def _spawn(self) -> None:
        self.url = None
        self.log = []
        self._ready.clear()
        self.process = subprocess.Popen(
            [str(self.binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        threading.Thread(target=self._read, args=(self.process,), daemon=True).start()

    def _read(self, process: subprocess.Popen) -> None:
        # On lit tout jusqu'au bout : un tuyau plein bloquerait cloudflared.
        # Un ancien processus (avant reconnexion) ne touche plus à l'état.
        assert process.stdout is not None
        for line in process.stdout:
            if process is not self.process:
                continue
            self.log = (self.log + [line.rstrip()])[-30:]
            if self.url is None:
                match = TUNNEL_RE.search(line)
                if match:
                    self.url = match.group(0)
                    self._ready.set()
        if process is self.process:
            self._ready.set()

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        """Arrêt définitif : plus aucun tunnel ne sera rouvert."""
        with self._lock:
            self.closed = True
            self._stop_process()

    def _stop_process(self) -> None:
        # Détaché d'abord : son lecteur ignore aussitôt ce qu'il écrit encore.
        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()


def wait_until_ok(base_url: str, timeout: float) -> bool:
    """Attend que le serveur réponde à cette adresse (locale ou publique)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = httpx.get(f"{base_url}/api/health", timeout=10)
            if response.status_code == 200 and response.json().get("status") == "ok":
                return True
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(2)
    return False


# --------------------------------------------------------------------------
# Page « scanne-moi »
# --------------------------------------------------------------------------


def connect_page_html(phone_url: str, *, public: bool) -> str:
    import segno

    qr = segno.make(phone_url, error="m").svg_inline(scale=8, border=2, dark="#111111", light="#ffffff")
    where = (
        "Ça marche en Wi-Fi comme en 4G/5G, même loin de chez toi."
        if public
        else "Ton iPhone doit être connecté au même Wi-Fi que cet ordinateur."
    )
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Traducteur — ouvrir sur l'iPhone</title>
<style>
  body {{ margin: 0; background: #f7f6f3; color: #1b1b1a;
         font: 18px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  main {{ max-width: 560px; margin: 0 auto; padding: 48px 24px; text-align: center; }}
  h1 {{ font-size: 1.5rem; margin: 0 0 8px; }}
  .qr {{ display: inline-block; margin: 24px 0; padding: 12px; background: #fff;
         border-radius: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .qr svg {{ display: block; width: 300px; height: 300px; }}
  ol {{ text-align: left; display: inline-block; margin: 0; padding-left: 1.2em; }}
  li {{ margin: 6px 0; }}
  .url {{ margin-top: 28px; font-size: .85rem; color: #76746f; word-break: break-all; }}
  .url a {{ color: inherit; }}
  .note {{ margin-top: 20px; font-size: .9rem; color: #76746f; }}
</style>
</head>
<body>
<main>
  <h1>Ouvre le Traducteur sur ton iPhone</h1>
  <div class="qr">{qr}</div>
  <ol>
    <li>Ouvre l'appareil photo de l'iPhone et vise ce code.</li>
    <li>Touche le lien qui apparaît en bas de l'écran.</li>
  </ol>
  <p class="note">{where}<br>Laisse la fenêtre noire ouverte et l'ordinateur allumé.</p>
  <p class="url">Adresse : <a href="{escape(phone_url)}">{escape(phone_url)}</a></p>
</main>
</body>
</html>
"""


def show_connect_page(phone_url: str, *, public: bool) -> None:
    CONNECT_PAGE.parent.mkdir(parents=True, exist_ok=True)
    CONNECT_PAGE.write_text(connect_page_html(phone_url, public=public), encoding="utf-8")
    try:
        webbrowser.open(CONNECT_PAGE.resolve().as_uri())
    except Exception:
        pass
    say()
    say(LINE)
    say("  C'est prêt.")
    say("  Sur ton iPhone : scanne le QR code affiché dans ton navigateur,")
    say("  ou ouvre cette adresse :")
    say(f"  {phone_url}")
    say()
    say("  Laisse cette fenêtre ouverte et l'ordinateur allumé.")
    say("  Pour arrêter : ferme cette fenêtre.")
    say(LINE)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def announce(port: int, key: str, tunnel: Tunnel | None) -> None:
    """Attend le serveur, vérifie l'adresse publique, montre le QR, surveille le tunnel."""
    if not wait_until_ok(f"http://127.0.0.1:{port}", 60):
        say("Le serveur ne démarre pas. Ferme cette fenêtre et relance.")
        return

    if tunnel is None or tunnel.url is None:
        show_connect_page(f"http://{lan_ip()}:{port}/?key={key}", public=False)
        return

    say("Vérification de l'adresse publique…")
    if not wait_until_ok(tunnel.url, REACHABLE_TIMEOUT):
        say("L'adresse publique met du temps à répondre ; elle devrait marcher d'ici une minute.")
    show_connect_page(f"{tunnel.url}/?key={key}", public=True)

    # Si le tunnel tombe (coupure réseau, mise en veille…), on en rouvre un.
    while not tunnel.closed:
        time.sleep(5)
        if tunnel.closed or tunnel.alive():
            continue
        say("Connexion perdue, nouvelle adresse en cours…")
        while tunnel.start() is None:
            if tunnel.closed:
                return
            time.sleep(30)
        wait_until_ok(tunnel.url, REACHABLE_TIMEOUT)
        if tunnel.closed:
            return
        say("Nouvelle adresse : rescanne le QR code avec ton iPhone.")
        show_connect_page(f"{tunnel.url}/?key={key}", public=True)


def main() -> None:
    os.chdir(REPO_ROOT)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass

    say("Traducteur : démarrage…")
    key = ensure_app_key()
    port = free_port(int(os.environ.get("PORT", "8000")))
    keep_awake()

    tunnel: Tunnel | None = None
    if os.environ.get("NO_TUNNEL") != "1":
        try:
            tunnel = Tunnel(cloudflared_path(), port)
            say("Ouverture de l'adresse publique…")
            if tunnel.start() is None:
                say("Adresse publique indisponible : " + " / ".join(tunnel.log[-3:]))
                tunnel = None
        except Exception as exc:  # pas d'internet, antivirus…
            say(f"Adresse publique indisponible ({exc}).")
            tunnel = None

    # Avec le tunnel, le serveur n'écoute que l'ordinateur lui-même : rien à
    # autoriser dans le pare-feu. Sans tunnel, il s'ouvre au Wi-Fi local.
    host = "127.0.0.1" if tunnel else "0.0.0.0"
    threading.Thread(target=announce, args=(port, key, tunnel), daemon=True).start()

    import uvicorn

    try:
        uvicorn.run("backend.app.main:app", host=host, port=port, log_level="warning")
    finally:
        if tunnel:
            tunnel.stop()


if __name__ == "__main__":
    main()
