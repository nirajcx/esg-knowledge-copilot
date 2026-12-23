"""Optional Chromium verification against a disposable local database."""

import json
import os
import subprocess
import sys
import time
from urllib.request import urlopen

import pytest

from backend.tests.test_postgres import platform as platform


def wait_ready(process, url):
    for _ in range(100):
        assert process.poll() is None, f"Test service exited before serving {url}"
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.15)
    raise TimeoutError(url)


@pytest.mark.skipif(
    os.getenv("ESG_TEST_WEB") != "1" or os.getenv("ESG_TEST_POSTGRES") != "1",
    reason="requires the Next.js production build, local PostgreSQL and Chrome",
)
def test_workspace(platform, tmp_path):
    from backend.tests.test_releases import _synthetic_adapter

    adapter = tmp_path / "synthetic.safetensors"
    adapter.write_bytes(_synthetic_adapter())
    _, _, _, passwords = platform
    processes = []
    try:
        for cmd in [
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:create_app",
                "--factory",
                "--no-access-log",
            ],
            [sys.executable, "-m", "backend.app.workers.ingest"],
            [
                "frontend/node_modules/.bin/next",
                "start",
                "frontend",
                "-H",
                "127.0.0.1",
                "-p",
                "3198",
            ],
        ]:
            processes.append(subprocess.Popen(cmd))
        wait_ready(processes[0], "http://127.0.0.1:8000/health/ready")
        wait_ready(processes[2], "http://127.0.0.1:3198/")
        assert all(p.poll() is None for p in processes)
        subprocess.run(
            ["node", "frontend/tests/workspace.mjs", str(adapter)],
            input=json.dumps(passwords),
            check=True,
            text=True,
            timeout=110,
        )
    finally:
        for process in reversed(processes):
            process.terminate()
            process.wait(timeout=15)
