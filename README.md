# NexusCorp — Portal de Aprobación de Pagos (API + UI)

Repositorio base del **Laboratorio Práctico de Clase 05** y del **Proyecto Integrador de Clase 06** del curso *Claude de Cero a Experto* (Centro de Graduados de Ingeniería - UBA).

## Instalación rápida (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

Luego abrí en tu navegador: **http://127.0.0.1:8000**

## Estructura
* `spec.md` — Especificación funcional y las 5 Reglas Invariantes (`INV-01` a `INV-05`).
* `backend/database.py` — Esquema SQLite y precarga de datos del cierre Diciembre 2026.
* `backend/main.py` — API FastAPI + servidor de la interfaz web.
* `frontend/index.html` — Portal visual de aprobación de pagos.

> **Nota para el laboratorio:** Este repositorio contiene a propósito **3 desvíos respecto a `spec.md`** para auditar, planificar y corregir en vivo usando **Claude Code**.
