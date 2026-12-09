# ESPECIFICACIÓN FUNCIONAL — PORTAL DE APROBACIÓN DE PAGOS NEXUSCORP
**Versión:** 1.0 (Base para Clases 05 y 06 — Claude Code)  
**Continuidad:** Implementación en código del prototipo diseñado en Clase 04 sobre el cierre mensual de NexusCorp.

## 1. Propósito
Centralizar la revisión, auditoría y aprobación de comprobantes de proveedores de **NexusCorp** antes de emitir el lote de pagos de Tesorería.

## 2. Arquitectura del Sistema
* **Backend:** Python 3.10+ con FastAPI (`backend/main.py`) y SQLite (`backend/database.py`).
* **Frontend:** Portal web estático (`frontend/index.html`) servido directamente por FastAPI en `/`.
* **Base de datos:** `pagos_nexuscorp.db` (se inicializa automáticamente con los datos del cierre Diciembre 2026).

## 3. Reglas Invariantes de Negocio (OBLIGATORIAS)
Toda implementación, corrección o nueva feature debe respetar estas 5 invariantes:

* **INV-01 (Tope sin Orden de Compra):** Ningún comprobante cuyo `total > 5000` USD puede ser **aprobado** si el campo `oc_numero` está vacío o es nulo. Debe rechazarse con HTTP `400`.
* **INV-02 (Prevención de Duplicados):** No puede existir más de un comprobante activo con el mismo `proveedor` y el mismo `numero_factura` (comparando sin distinguir mayúsculas/minúsculas ni espacios en blanco). Si se detecta duplicado al cargar o aprobar, debe rechazarse con HTTP `409`.
* **INV-03 (Coherencia Aritmética):** Al registrar o aprobar un comprobante, debe cumplirse `abs((subtotal + iva) - total) <= 0.01`. Si hay desvío aritmético, debe rechazarse con HTTP `400`.
* **INV-04 (Padrón Oficial de Proveedores):** Solo pueden aprobarse comprobantes cuyo proveedor esté marcado como `habilitado = 1` en la tabla `proveedores`. Caso contrario, HTTP `403`.
* **INV-05 (Política de Cero Destrucción):** Nunca se eliminan comprobantes ni registros de auditoría (`DELETE` prohibido en API). Los comprobantes solo transicionan entre estados: `pendiente`, `aprobado`, `observado`, `rechazado`.

## 4. Endpoints Actuales (Clase 05)
* `GET /` — Sirve el Portal de Aprobación de Pagos (`frontend/index.html`).
* `GET /api/resumen` — Devuelve KPIs consolidados (total aprobado, monto en riesgo, conteos por estado).
* `GET /api/pagos` — Lista comprobantes (soporta filtro opcional `?estado=pendiente|aprobado|observado`).
* `POST /api/pagos` — Registra un nuevo comprobante.
* `POST /api/pagos/{pago_id}/aprobar` — Aprueba un comprobante aplicando las reglas invariantes.
* `POST /api/pagos/{pago_id}/observar` — Marca un comprobante como `observado` con un motivo obligatorio.

## 5. Evolución Planificada (Clase 06 — Proyecto Integrador)
* Nuevo endpoint `POST /api/pagos/lote-aprobado` para generar el lote consolidado de Tesorería con log auditable.
* Suite de pruebas automatizadas `tests/test_pagos.py` con `pytest` aislado (BD temporal) cubriendo `INV-01` a `INV-05`.
* Verificación visual end-to-end mediante Playwright MCP.
