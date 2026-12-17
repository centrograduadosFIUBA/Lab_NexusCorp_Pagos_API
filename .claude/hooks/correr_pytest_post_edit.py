#!/usr/bin/env python3
"""Hook determinista PostToolUse para Claude Code.
Cuando Claude edita un archivo dentro de backend/, ejecuta automáticamente pytest -q
(si existe la carpeta tests/) para detectar regresiones en el acto.
"""
import json
import os
import subprocess
import sys


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        return 0

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    tool_input = data.get("tool_input") or {}
    file_path = str(tool_input.get("file_path") or tool_input.get("path") or "").replace("\\", "/")

    # Solo disparar si se modificó un archivo Python dentro de backend/
    if not (file_path.endswith(".py") and ("backend/" in file_path or file_path.startswith("backend/"))):
        return 0

    if not os.path.isdir("tests"):
        return 0

    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        sys.stderr.write(
            "[HOOK POSTTOOLUSE] pytest FALLÓ tras editar backend/. Corregí antes de continuar:\n"
            + res.stdout
            + res.stderr
        )
        return 2

    print("[HOOK POSTTOOLUSE] pytest OK — todas las invariantes siguen verdes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
