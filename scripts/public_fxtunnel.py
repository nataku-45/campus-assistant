"""Keep the reserved fxTunnel URL online while this Windows user is logged in."""

import argparse
import json
import logging
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


def healthy(port):
    try:
        with OPENER.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as res:
            result = json.load(res)
        return result.get("status") == result.get("database") == "ok"
    except (OSError, ValueError, AttributeError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--domain", default="vneuchebkamp")
    parser.add_argument("--client", type=Path, default=ROOT.parent / "tools" / "fxtunnel-v3.16.1.exe")
    opts = parser.parse_args()
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(filename=logs / "public-fxtunnel.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    with (logs / "public-fxtunnel.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return 0
        if not opts.client.is_file() or not (ROOT / "frontend" / "dist" / "index.html").is_file():
            logging.error("Client or compiled frontend not found")
            return 1
        return supervise(opts, logs)


def supervise(opts, logs):
    python = Path(sys.executable).with_name("python.exe")
    backend = tunnel = None
    env = dict(os.environ, NO_PROXY="localhost,127.0.0.1", COOKIE_SECURE="true")
    logging.info("Supervisor started: pid=%s, domain=%s", os.getpid(), opts.domain)
    with (logs / "public-fxtunnel-backend.log").open("ab", buffering=0) as backend_log, \
         (logs / "public-fxtunnel-client.log").open("ab", buffering=0) as tunnel_log:
        def launch(args, cwd, output):
            return subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW)

        try:
            while True:
                if not healthy(opts.port) and (backend is None or backend.poll() is not None):
                    backend = launch([str(python), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                                      "--port", str(opts.port), "--proxy-headers",
                                      "--forwarded-allow-ips=127.0.0.1", "--no-access-log"],
                                     ROOT / "backend", backend_log)
                    logging.info("Started backend: pid=%s", backend.pid)
                    for _ in range(20):
                        if healthy(opts.port) or backend.poll() is not None:
                            break
                        time.sleep(1)
                if healthy(opts.port) and (tunnel is None or tunnel.poll() is not None):
                    if tunnel is not None:
                        logging.warning("Tunnel exited: code=%s", tunnel.returncode)
                    tunnel = launch([str(opts.client), "--no-inspect", "http", str(opts.port),
                                     "--domain", opts.domain], ROOT, tunnel_log)
                    logging.info("Started tunnel: pid=%s", tunnel.pid)
                time.sleep(10)
        except KeyboardInterrupt:
            return 0
        except Exception:
            logging.exception("Supervisor failed")
            return 1
        finally:
            for proc in (tunnel, backend):
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    sys.exit(main())
