"""Launch one local worker and one API. Stop both when either process exits."""

import subprocess
import sys
import time


def main():
    children = []
    try:
        for args in (
            ["backend.app.workers.ingest"],
            [
                "uvicorn",
                "backend.app.main:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--no-access-log",
            ],
        ):
            children.append(subprocess.Popen([sys.executable, "-m", *args]))
        while all(child.poll() is None for child in children):
            time.sleep(0.3)
        for child in children:
            if child.returncode:
                raise SystemExit(child.returncode)
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
            child.wait()


if __name__ == "__main__":
    main()
