# PROMPTS DEL LABORATORIO EN VIVO — CLASE 05
**Repositorio de trabajo:** `Clase 05/04_Lab_NexusCorp_Pagos_API/`

---

## Paso 0 — Preparación en Terminal (antes de abrir Claude Code)
```powershell
cd "Clase 05\04_Lab_NexusCorp_Pagos_API"
git init
git add .
git commit -m "chore: estado inicial portal de pagos NexusCorp"
```
*(En otra terminal, levantar el servidor para ver el portal en `http://127.0.0.1:8000`)*:
```powershell
uvicorn backend.main:app --reload
```

---

## Prompt 1 — Inicialización y Constitución del Proyecto (`CLAUDE.md`)
Dentro de `claude`, ejecutar primero:
```text
/init
```
Luego refinar el `CLAUDE.md` generado con este prompt:
```text
Revisá @spec.md y mejorá el archivo CLAUDE.md para que sea conciso (menos de 60 líneas), en español, e incluya:
1. Comandos exactos para levantar el servidor FastAPI y correr pytest.
2. Resumen obligatorio de las 5 reglas invariantes (INV-01 a INV-05).
3. Restricción explícita de nunca leer .env ni eliminar registros de pagos_nexuscorp.db.
```

---

## Prompt 2 — Auditoría de Código en Plan Mode (`Shift+Tab`)
> **Importante:** Presionar `Shift+Tab` hasta activar **Plan Mode** antes de enviar este prompt.

```text
Actuá como Auditor de Ingeniería Backend.
Compará @backend/main.py y @backend/database.py contra todas las reglas invariantes definidas en @spec.md (INV-01 a INV-05).

Devolvé una tabla con:
- Regla (INV-XX)
- Estado actual (CUMPLE / FALLA PARCIAL / NO IMPLEMENTADA)
- Línea o función exacta donde está el desvío
- Plan mínimo y seguro para corregirlo sin romper los endpoints existentes.

No edites ningún archivo todavía.
```

---

## Prompt 3 — Corrección Supervisada de los 3 Bugs Sembrados
Salir de Plan Mode (o aprobar el plan) y ejecutar:
```text
Aprobado el plan. Corregí en @backend/main.py los 3 desvíos detectados:
1. INV-01: bloquear aprobación si total > 5000 sin oc_numero (HTTP 400).
2. INV-02: validar duplicados normalizando proveedor y numero_factura (strip + lower) tanto en POST /api/pagos como en POST /api/pagos/{id}/aprobar (HTTP 409).
3. INV-03: validar abs((subtotal + iva) - total) <= 0.01 tanto al crear como al aprobar (HTTP 400).

Mantené todos los mensajes de error en español claro indicando qué regla INV se violó.
Al finalizar, indicame cómo probar cada caso en el portal http://127.0.0.1:8000.
```

---

## Prompt 4 — Demo de Checkpoints y `/rewind` (`Esc Esc`)
*(Para demostrar en vivo cómo deshacer un cambio indeseado en 1 segundo)*:
```text
Modificá @frontend/index.html para cambiar el fondo a amarillo brillante (#ffff00), poner el título en tamaño 60px y eliminar las 4 tarjetas KPI superiores.
```
> **Acción en vivo:** Recargar `http://127.0.0.1:8000`, mostrar el "desastre visual", volver a la terminal, presionar **`Esc` dos veces** (o escribir `/rewind`), elegir restaurar **código y conversación** al checkpoint anterior y recargar el navegador para comprobar que todo volvió a la normalidad al instante.

---

## Prompt 5 — Cierre FinOps y Commit Limpio (Puente a Clase 6)
```text
/cost
```
Luego:
```text
Revisá git status y git diff. Proponeme un mensaje de commit convencional en español para sellar los cambios de la Clase 05 (CLAUDE.md + corrección de INV-01, INV-02 e INV-03) sin incluir archivos .db ni .env.
```
