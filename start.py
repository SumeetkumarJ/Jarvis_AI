"""Launch a localhost-only Jarvis development instance with python3 start.py."""

import hashlib
import os
import shutil
import subprocess
import sys
import time
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"


def bootstrap():
    """Keep dependencies isolated and avoid installing packages on every launch."""
    if sys.version_info < (3, 10):
        sys.exit("Jarvis requires Python 3.10 or later. Python 3.12 is recommended.")
    python = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print("Creating Jarvis's Python environment…", flush=True)
        venv.create(ENV, with_pip=True)
    requirements = ROOT / "requirements.txt"
    stamp = ENV / ".jarvis-dependencies"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if not stamp.exists() or stamp.read_text() != digest:
        subprocess.run([python, "-m", "pip", "install", "-r", requirements], check=True)
        stamp.write_text(digest)
    if Path(sys.prefix).resolve() != ENV.resolve():
        os.execv(str(python), [str(python), str(ROOT / "start.py")])


def prepare_ollama(settings, children):
    from core.ollama import model_status

    state = model_status()
    if state == "ready":
        return
    if settings.OLLAMA_URL not in ("http://127.0.0.1:11434", "http://localhost:11434"):
        sys.exit("Start the configured Ollama server and install the model there first.")

    executable = shutil.which("ollama")
    mac_binary = Path("/Applications/Ollama.app/Contents/Resources/ollama")
    if not executable and mac_binary.is_file():
        executable = str(mac_binary)
    if not executable:
        sys.exit("Install and open Ollama from https://ollama.com/download then rerun start.py.")

    env = dict(os.environ, OLLAMA_HOST=settings.OLLAMA_URL, OLLAMA_NO_CLOUD="1")
    if state == "offline":
        print("Starting Ollama locally…", flush=True)
        server = subprocess.Popen([executable, "serve"], env=env, stderr=subprocess.DEVNULL)
        children.append(server)
        for _ in range(40):
            time.sleep(0.25)
            state = model_status()
            if state != "offline" or server.poll() is not None:
                break
    if state == "offline":
        sys.exit("Ollama could not start. Run 'ollama serve' to check the error.")
    if state == "missing":
        print(f"Downloading {settings.OLLAMA_MODEL} for local use…", flush=True)
        subprocess.run([executable, "pull", settings.OLLAMA_MODEL], env=env, check=True)
        if model_status() != "ready":
            sys.exit("Model unavailable after download. Check 'ollama list' and OLLAMA_MODEL.")


def main():
    os.chdir(ROOT)
    bootstrap()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "jarvis_ai.settings")
    import django
    from django.conf import settings
    from django.core.management import call_command

    django.setup()
    if not settings.DEBUG:
        sys.exit("This launcher is for local development. See the deployment guide in README.md.")
    children = []
    try:
        if settings.AI_PROVIDER == "ollama":
            prepare_ollama(settings, children)
            print(f"Ollama ready · {settings.OLLAMA_MODEL}", flush=True)
        call_command("migrate", interactive=False, verbosity=0)
        print("Open http://127.0.0.1:8000/ in your browser. Ctrl+C stops Jarvis.", flush=True)
        call_command("runserver", "127.0.0.1:8000", use_reloader=False)
    finally:
        # Leave an existing Ollama desktop app or server running.
        for server in children:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Setup failed (exit {exc.returncode}). Check the output above and retry.")
