---
name: auditar-pago
description: Audita cambios en backend/main.py o comprobantes de NexusCorp contra las 5 reglas invariantes de spec.md (INV-01 a INV-05) y genera un dictamen estructurado.
---

# Skill: Auditoría de Reglas Invariantes NexusCorp

Cuando el usuario invoque `/auditar-pago` o pida verificar el cumplimiento de políticas de tesorería en este repositorio:

1. **Leer siempre la ley vigente:** Consultá `@spec.md` y `@backend/main.py` antes de emitir cualquier dictamen.
2. **Verificar las 5 invariantes obligatorias:**
   * **INV-01:** Total > USD 5.000 exige `oc_numero` no vacío (HTTP `400`).
   * **INV-02:** Bloqueo de duplicados por `proveedor` + `numero_factura` normalizado (`strip` + `lower`) con HTTP `409`.
   * **INV-03:** Coherencia aritmética `abs((subtotal + iva) - total) <= 0.01` (HTTP `400`).
   * **INV-04:** Proveedor habilitado (`habilitado = 1`) en tabla `proveedores` (HTTP `403`).
   * **INV-05:** Cero destrucción — prohibido exponer endpoints `DELETE`.
3. **Formato de salida obligatorio (en español):**
   * Tabla Markdown con columnas: `Regla | Estado (OK / FALLA) | Evidencia (archivo:línea) | Riesgo`.
   * Si existe `tests/test_pagos.py`, ejecutar `pytest -q` y reportar el resultado.
   * Nunca modificar archivos sin aprobación explícita del usuario.
