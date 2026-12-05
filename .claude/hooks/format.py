"""PostToolUse hook: format the file Claude just edited.

Reads the hook payload from stdin. Formats Python with ruff and web files with
prettier, when those tools are installed. Never blocks: always exits 0.
"""

import json
import os
import shutil
import subprocess
import sys

WEB_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".json", ".css"}


def run(args: list[str]) -> None:
    try:
        subprocess.run(args, capture_output=True, timeout=25, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def find_prettier(start: str) -> str | None:
    name = "prettier.cmd" if os.name == "nt" else "prettier"
    folder = os.path.dirname(os.path.abspath(start))
    while True:
        candidate = os.path.join(folder, "node_modules", ".bin", name)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    path = (payload.get("tool_input") or {}).get("file_path")
    if not path or not os.path.isfile(path):
        return
    extension = os.path.splitext(path)[1].lower()
    if extension == ".py":
        ruff = shutil.which("ruff")
        if ruff:
            run([ruff, "check", "--fix", "--quiet", path])
            run([ruff, "format", "--quiet", path])
    elif extension in WEB_EXTENSIONS:
        prettier = find_prettier(path)
        if prettier:
            run([prettier, "--write", "--log-level", "silent", path])


if __name__ == "__main__":
    main()
    sys.exit(0)
