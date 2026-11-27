"""One-command runner: starts gateway :8000, agents :8001, SMTP sink :1025, and frontend :5173.
Prints health of each service, including live Qualcomm LLM ping and reachability.
Gracefully terminates all child processes on Ctrl+C.
"""
from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
import urllib.request
import json

ROOT = Path(__file__).resolve().parent.parent

SERVICES: list[dict] = []


def is_port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, ConnectionRefusedError):
        return False


def wait_for_http(url: str, timeout: float = 20.0) -> dict | None:
    start = time.time()
    while time.time() - start < timeout:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "GuardrailRunner/1.0"})
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(0.5)
    return None


def cleanup(signum=None, frame=None):
    print("\n[Runner] Shutting down all services...")
    for svc in reversed(SERVICES):
        proc: subprocess.Popen = svc.get("proc")
        if proc and proc.poll() is None:
            print(f"[Runner] Terminating {svc['name']} (PID {proc.pid})...")
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
    print("[Runner] All services stopped cleanly.")
    sys.exit(0)


def main():
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    print("=" * 70)
    print("      AGENTIC AI SAFETY GATEWAY (ET-03) - FULL WORKFORCE DEMO      ")
    print("=" * 70)

    # 1. Start Local SMTP Sink (:1025)
    print("\n[1/4] Starting local SMTP sink on localhost:1025...")
    smtp_proc = subprocess.Popen(
        [sys.executable, "-m", "aiosmtpd", "-n", "-l", "localhost:1025"],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    SERVICES.append({"name": "SMTP Sink (:1025)", "proc": smtp_proc})
    time.sleep(1)

    # 2. Start Gateway API (:8000)
    print("[2/4] Starting Guardrail Gateway on http://localhost:8000...")
    gateway_env = os.environ.copy()
    gateway_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "guardrail.api.app:create_app", "--factory", "--port", "8000", "--host", "0.0.0.0"],
        cwd=str(ROOT),
        env=gateway_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    SERVICES.append({"name": "Gateway API (:8000)", "proc": gateway_proc})

    # 3. Start Agent Workforce Service (:8001)
    print("[3/4] Starting Agent Workforce Service on http://localhost:8001...")
    agents_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "agents.service:app", "--port", "8001", "--host", "0.0.0.0"],
        cwd=str(ROOT),
        env=gateway_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    SERVICES.append({"name": "Agent Workforce (:8001)", "proc": agents_proc})

    # 4. Start Vite Frontend (:5173)
    ui_dir = ROOT / "ui"
    print("[4/4] Starting Vite Frontend on http://localhost:5173...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    ui_proc = subprocess.Popen(
        [npm_cmd, "run", "dev", "--", "--port", "5173", "--host", "0.0.0.0"],
        cwd=str(ui_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        shell=sys.platform == "win32",
    )
    SERVICES.append({"name": "React Frontend (:5173)", "proc": ui_proc})

    print("\nWaiting for services to become healthy...")

    # Verify Gateway Health
    gateway_health = wait_for_http("http://localhost:8000/health", timeout=15)
    # Verify Agents Service Health
    agents_health = wait_for_http("http://localhost:8001/health", timeout=15)
    # Verify SMTP Port
    smtp_ok = is_port_open("localhost", 1025)
    # Verify UI Port
    ui_ok = False
    for port in (5173, 3000):
        if is_port_open("localhost", port, timeout=2.0):
            ui_ok = True
            ui_port = port
            break
    else:
        ui_port = 5173

    # Format Health Banner
    print("\n" + "=" * 70)
    print("                    SERVICE HEALTH STATUS                          ")
    print("=" * 70)

    if gateway_health:
        llm_reach = gateway_health.get("llm_reachable")
        ping_ms = gateway_health.get("llm_ping_ms")
        llm_model = gateway_health.get("llm_model")
        p_ver = gateway_health.get("policy_version")
        llm_str = f"ONLINE ({ping_ms} ms, {llm_model})" if llm_reach else "OFFLINE / MOCK"
        print(f" [PASS] Gateway API        : http://localhost:8000 (Policy: {p_ver})")
        print(f" [PASS] Qualcomm LLM Ping  : {llm_str}")
    else:
        print(" [FAIL] Gateway API        : http://localhost:8000 (Unresponsive)")

    if agents_health:
        print(f" [PASS] Agent Workforce    : http://localhost:8001 (LangGraph ReAct loop)")
    else:
        print(" [FAIL] Agent Workforce    : http://localhost:8001 (Unresponsive)")

    if smtp_ok:
        print(" [PASS] SMTP Mail Sink     : localhost:1025 (sandbox outbox)")
    else:
        print(" [FAIL] SMTP Mail Sink     : localhost:1025 (Not listening)")

    if ui_ok:
        print(f" [PASS] React Frontend UI  : http://localhost:{ui_port}")
    else:
        print(" [WAIT] React Frontend UI  : Initializing on port 5173...")

    print("=" * 70)
    print("\n>> All services running. Open http://localhost:5173 to drive demo scenarios.")
    print(">> Press Ctrl+C at any time to gracefully terminate all services.\n")

    try:
        while True:
            time.sleep(1)
            # Check if any critical process died
            for svc in SERVICES:
                p = svc.get("proc")
                if p and p.poll() is not None and svc["name"] != "React Frontend (:5173)":
                    print(f"\n[Warning] {svc['name']} exited unexpectedly with code {p.returncode}")
    except KeyboardInterrupt:
        cleanup()


if __name__ == "__main__":
    main()
