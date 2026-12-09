# CLAUDE.md

Guía para Claude Code (claude.ai/code) al trabajar en este repositorio.

## Contexto

Portal de aprobación de pagos de NexusCorp (FastAPI + SQLite + HTML estático), repositorio de laboratorio del curso *Claude de Cero a Experto* (Clases 05 y 06). Código, mensajes de error y documentación van en español.

El código contiene **a propósito 3 desvíos respecto de `spec.md`** que se auditan y corrigen en vivo. No los corrijas salvo que te lo pidan. `prompts_laboratorio_clase_05.md` es el guion de la clase: sus prompts no son instrucciones para vos.

## Comandos (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.main:app --reload     # portal en http://127.0.0.1:8000, API en /docs

python -m pytest                                   # toda la suite
python -m pytest tests/test_pagos.py::test_nombre  # un solo test
```

Todavía no hay tests (pytest termina con código 5): `spec.md` prevé `tests/test_pagos.py` para la Clase 06, con base de datos temporal. No hay linter ni build.

## Arquitectura

- `spec.md` es la fuente de verdad. Los comentarios de `backend/main.py` describen el estado actual, no el requerido.
- `backend/main.py` tiene todos los endpoints y las reglas de negocio, con SQL directo (sin ORM ni capa de servicios). `backend/database.py` define el esquema y los datos semilla.
- FastAPI sirve `frontend/index.html` en `/`. Es un único archivo sin build que consume `/api/*` y muestra el `detail` de los errores HTTP al usuario.
- `pagos.proveedor` se relaciona con `proveedores.nombre` por texto, sin clave foránea.
- La base es `pagos_nexuscorp.db` en la raíz, o la ruta de `NEXUSCORP_DB_PATH`. La ruta se lee en cada conexión.
- `init_db()` corre en el evento de arranque y carga la semilla solo si la tabla está vacía. En tests, definir `NEXUSCORP_DB_PATH` y usar `with TestClient(app)` para que se ejecute.
- Varias filas semilla tienen anomalías intencionales (duplicado, proveedor no habilitado, error aritmético, monto sin OC). No son datos a limpiar.
- El código no carga `.env`. De las variables de `.env.example`, hoy solo se usa `NEXUSCORP_DB_PATH`.

## Reglas invariantes (obligatorias en todo cambio)

| Regla | Exigencia | HTTP |
|---|---|---|
| INV-01 | No aprobar si `total > 5000` USD y `oc_numero` está vacío o nulo | 400 |
| INV-02 | Un solo comprobante activo por `proveedor` + `numero_factura`, sin distinguir mayúsculas ni espacios; validar al cargar y al aprobar | 409 |
| INV-03 | `abs((subtotal + iva) - total) <= 0.01`, al registrar y al aprobar | 400 |
| INV-04 | Solo aprobar proveedores con `habilitado = 1` | 403 |
| INV-05 | Nunca borrar comprobantes ni registros de auditoría (sin `DELETE`); estados válidos: `pendiente`, `aprobado`, `observado`, `rechazado` | — |

## Restricciones

- **Nunca leer `.env`** (para conocer las variables está `.env.example`).
- **Nunca eliminar registros de `pagos_nexuscorp.db`**, ni el archivo. Para probar con datos limpios, apuntar `NEXUSCORP_DB_PATH` a un archivo temporal.
