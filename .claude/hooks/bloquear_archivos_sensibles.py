#!/usr/bin/env python3
"""Hook determinista PreToolUse para Claude Code (Windows / macOS / Linux).
Bloquea con exit code 2 cualquier intento de:
  1. Leer o editar archivos sensibles (.env, .db, claves privadas).
  2. Ejecutar comandos destructivos (rm -rf, git push --force, git reset --hard, DROP TABLE).
"""
import json
import sys


ARCHIVOS_BLOQUEADOS = (".env", ".db", "id_rsa", ".pem")
COMANDOS_BLOQUEADOS = (
    "rm -rf",
    "del /f",
    "remove-item -recurse -force",
    "git push --force",
    "git push -f",
    "git reset --hard",
    "drop table",
)


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        return 0

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    tool_name = str(data.get("tool_name", ""))
    tool_input = data.get("tool_input") or {}

    # 1. Proteger archivos sensibles en Read / Edit / Write
    file_path = str(tool_input.get("file_path") or tool_input.get("path") or "").lower()
    if file_path and not file_path.endswith(".env.example"):
        for patron in ARCHIVOS_BLOQUEADOS:
            if file_path.endswith(patron) or f"/{patron}" in file_path or f"\\{patron}" in file_path:
                sys.stderr.write(
                    f"[HOOK PRETOOLUSE BLOQUEADO] Acceso denegado al archivo sensible '{file_path}'. "
                    "Regla determinista de NexusCorp: nunca leer/editar secretos ni sobrescribir la BD real.\n"
                )
                return 2

    # 2. Proteger comandos destructivos en Bash
    if tool_name.lower() == "bash":
        cmd = str(tool_input.get("command", "")).lower()
        for peligro in COMANDOS_BLOQUEADOS:
            if peligro in cmd:
                sys.stderr.write(
                    f"[HOOK PRETOOLUSE BLOQUEADO] Comando destructivo detectado ('{peligro}'). "
                    "Operación prohibida por política de seguridad NexusCorp.\n"
                )
                return 2
        if ".env" in cmd and ".env.example" not in cmd:
            sys.stderr.write(
                "[HOOK PRETOOLUSE BLOQUEADO] No está permitido inspeccionar '.env' desde Bash.\n"
            )
            return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
