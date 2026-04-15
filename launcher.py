from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests

DEFAULT_BACKEND_HOST = "127.0.0.1"
DEFAULT_BACKEND_PORT = 8000
DEFAULT_FRONTEND_HOST = "127.0.0.1"
DEFAULT_FRONTEND_PORT = 7860
DEFAULT_STARTUP_TIMEOUT_SECONDS = 60.0


def normalize_access_host(host: str) -> str:
    return "127.0.0.1" if host in {"0.0.0.0", "::", ""} else host


def get_ffmpeg_bin_dir(project_root: Path) -> Path:
    return project_root / "tools/ffmpeg/bin"


def ensure_local_ffmpeg(project_root: Path) -> Path:
    ffmpeg_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    ffmpeg_path = get_ffmpeg_bin_dir(project_root) / ffmpeg_name
    if not ffmpeg_path.exists():
        raise RuntimeError(f"bundled ffmpeg not found: {ffmpeg_path}")
    return ffmpeg_path


def build_runtime_env(base_env: dict[str, str], project_root: Path) -> dict[str, str]:
    env = dict(base_env)
    ffmpeg_bin = str(get_ffmpeg_bin_dir(project_root))
    current_path = env.get("PATH", "")
    env["PATH"] = ffmpeg_bin if not current_path else ffmpeg_bin + os.pathsep + current_path
    return env


def build_backend_command(python_executable: str, host: str, port: int) -> list[str]:
    return [python_executable, "-m", "uvicorn", "backend.app:app", "--host", host, "--port", str(port)]


def build_frontend_command(python_executable: str, project_root: Path) -> list[str]:
    return [python_executable, str(project_root / "frontend" / "app.py")]


def build_frontend_env(*, base_env: dict[str, str], frontend_host: str, frontend_port: int, backend_url: str, project_root: Path) -> dict[str, str]:
    env = build_runtime_env(base_env, project_root)
    env["FRONTEND_HOST"] = frontend_host
    env["FRONTEND_PORT"] = str(frontend_port)
    env["FRONTEND_BACKEND_URL"] = backend_url
    env["FRONTEND_INBROWSER"] = "false"
    return env


def is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.1)
        return sock.connect_ex((host, port)) == 0


def wait_for_http_ready(url: str, *, timeout_seconds: float, interval_seconds: float = 0.5, get=requests.get, sleep=time.sleep, monotonic=time.monotonic) -> bool:
    deadline = monotonic() + timeout_seconds
    last_error: Exception | None = None
    while monotonic() < deadline:
        try:
            response = get(url, timeout=2)
            if response.status_code < 500:
                return True
        except Exception as exc:
            last_error = exc
        sleep(interval_seconds)
    raise TimeoutError(f"Timed out waiting for {url}: {last_error}")


def terminate_process(process, timeout: float = 5.0) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return


def _start_process(command: list[str], *, cwd: Path, env: dict[str, str]):
    return subprocess.Popen(command, cwd=str(cwd), env=env)


def run_launcher() -> int:
    project_root = Path(__file__).resolve().parent
    ensure_local_ffmpeg(project_root)
    runtime_env = build_runtime_env(os.environ.copy(), project_root)
    python_executable = sys.executable
    backend_host = os.getenv("BACKEND_HOST", DEFAULT_BACKEND_HOST)
    backend_port = int(os.getenv("BACKEND_PORT", str(DEFAULT_BACKEND_PORT)))
    frontend_host = os.getenv("FRONTEND_HOST", DEFAULT_FRONTEND_HOST)
    frontend_port = int(os.getenv("FRONTEND_PORT", str(DEFAULT_FRONTEND_PORT)))
    startup_timeout = float(os.getenv("LAUNCHER_STARTUP_TIMEOUT_SECONDS", str(DEFAULT_STARTUP_TIMEOUT_SECONDS)))

    backend_access_host = normalize_access_host(backend_host)
    frontend_access_host = normalize_access_host(frontend_host)
    backend_url = f"http://{backend_access_host}:{backend_port}"
    frontend_url = f"http://{frontend_access_host}:{frontend_port}"

    if is_port_in_use(backend_access_host, backend_port):
        raise RuntimeError(f"Backend port already in use: {backend_host}:{backend_port}")
    if is_port_in_use(frontend_access_host, frontend_port):
        raise RuntimeError(f"Frontend port already in use: {frontend_host}:{frontend_port}")

    backend_process = None
    frontend_process = None
    try:
        backend_process = _start_process(build_backend_command(python_executable, backend_host, backend_port), cwd=project_root, env=runtime_env)
        wait_for_http_ready(f"{backend_url}/health", timeout_seconds=startup_timeout)
        frontend_process = _start_process(
            build_frontend_command(python_executable, project_root),
            cwd=project_root,
            env=build_frontend_env(base_env=runtime_env, frontend_host=frontend_host, frontend_port=frontend_port, backend_url=backend_url, project_root=project_root),
        )
        wait_for_http_ready(frontend_url, timeout_seconds=startup_timeout)
        webbrowser.open(frontend_url)
        print(f"Frontend ready at {frontend_url}")
        print("Press Ctrl+C to stop services.")
        while True:
            if backend_process.poll() is not None:
                raise RuntimeError(f"Backend exited early with code {backend_process.poll()}")
            if frontend_process.poll() is not None:
                raise RuntimeError(f"Frontend exited early with code {frontend_process.poll()}")
            time.sleep(1.0)
    except KeyboardInterrupt:
        return 0
    finally:
        terminate_process(frontend_process)
        terminate_process(backend_process)


def main() -> int:
    try:
        return run_launcher()
    except Exception as exc:
        print(f"Launcher failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
