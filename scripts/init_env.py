"""Generate local secrets once. Preserve existing environments and database passwords."""

import os
import secrets
from pathlib import Path


def main():
    path = Path(".env")
    if path.exists():
        print("Keeping existing .env")
        return
    with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as output:
        for line in Path(".env.example").read_text().splitlines():
            if line.endswith("="):
                line += secrets.token_urlsafe(36)
            print(line, file=output)


if __name__ == "__main__":
    main()
