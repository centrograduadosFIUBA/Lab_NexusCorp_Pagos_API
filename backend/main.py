"""API FastAPI — Portal de Aprobación de Pagos NexusCorp."""
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.database import get_connection, init_db

app = FastAPI(
    title="NexusCorp — Portal de Aprobación de Pagos",
    version="1.0.0",
    description="API interna para auditoría y aprobación de comprobantes de proveedores.",
)

FRONTEND_INDEX = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


@app.on_event("startup")
def on_startup() -> None:
    init_db()


class PagoCreate(BaseModel):
    proveedor: str = Field(..., min_length=2)
    numero_factura: str = Field(..., min_length=3)
    fecha_emision: str = Field(..., min_length=8)
    oc_numero: Optional[str] = None
    subtotal: float = Field(..., gt=0)
    iva: float = Field(..., ge=0)
    total: float = Field(..., gt=0)


class ObservacionInput(BaseModel):
    motivo: str = Field(..., min_length=5)


@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(FRONTEND_INDEX)


@app.get("/api/resumen")
def obtener_resumen():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            COUNT(*) AS total_comprobantes,
            COALESCE(SUM(CASE WHEN estado = 'aprobado' THEN total ELSE 0 END), 0) AS monto_aprobado,
            COALESCE(SUM(CASE WHEN estado IN ('pendiente', 'observado') THEN total ELSE 0 END), 0) AS monto_en_riesgo,
            SUM(CASE WHEN estado = 'aprobado' THEN 1 ELSE 0 END) AS cant_aprobados,
            SUM(CASE WHEN estado = 'pendiente' THEN 1 ELSE 0 END) AS cant_pendientes,
            SUM(CASE WHEN estado = 'observado' THEN 1 ELSE 0 END) AS cant_observados
        FROM pagos
        """
    )
    row = dict(cur.fetchone())
    conn.close()
    return row


@app.get("/api/pagos")
def listar_pagos(estado: Optional[str] = Query(default=None)):
    conn = get_connection()
    cur = conn.cursor()
    if estado:
        cur.execute("SELECT * FROM pagos WHERE estado = ? ORDER BY id ASC", (estado,))
    else:
        cur.execute("SELECT * FROM pagos ORDER BY id ASC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"items": rows, "total": len(rows)}


@app.post("/api/pagos", status_code=201)
def crear_pago(payload: PagoCreate):
    conn = get_connection()
    cur = conn.cursor()

    # Validación parcial de duplicados (BUG sembrado: no normaliza espacios ni mayúsculas/minúsculas)
    cur.execute(
        "SELECT id FROM pagos WHERE proveedor = ? AND numero_factura = ?",
        (payload.proveedor, payload.numero_factura),
    )
    if cur.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="Comprobante duplicado para este proveedor.")

    # Nota: falta validación aritmética INV-03 (subtotal + iva == total)

    cur.execute(
        """
        INSERT INTO pagos (proveedor, numero_factura, fecha_emision, oc_numero, subtotal, iva, total, estado)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'pendiente')
        """,
        (
            payload.proveedor,
            payload.numero_factura,
            payload.fecha_emision,
            payload.oc_numero,
            payload.subtotal,
            payload.iva,
            payload.total,
        ),
    )
    nuevo_id = cur.lastrowid
    conn.commit()
    cur.execute("SELECT * FROM pagos WHERE id = ?", (nuevo_id,))
    creado = dict(cur.fetchone())
    conn.close()
    return creado


@app.post("/api/pagos/{pago_id}/aprobar")
def aprobar_pago(pago_id: int):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM pagos WHERE id = ?", (pago_id,))
    pago = cur.fetchone()
    if not pago:
        conn.close()
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.")

    # INV-04: Verificar que el proveedor esté habilitado en el padrón oficial
    cur.execute("SELECT habilitado FROM proveedores WHERE nombre = ?", (pago["proveedor"],))
    prov = cur.fetchone()
    if not prov or prov["habilitado"] != 1:
        conn.close()
        raise HTTPException(
            status_code=403,
            detail=f"Proveedor '{pago['proveedor']}' no está habilitado en el padrón oficial (INV-04).",
        )

    # Nota: faltan validaciones de INV-01 (OC obligatoria si total > 5000),
    # INV-02 (duplicado normalizado contra aprobados) e INV-03 (coherencia aritmética).

    cur.execute(
        "UPDATE pagos SET estado = 'aprobado', observacion = '' WHERE id = ?",
        (pago_id,),
    )
    conn.commit()
    cur.execute("SELECT * FROM pagos WHERE id = ?", (pago_id,))
    actualizado = dict(cur.fetchone())
    conn.close()
    return {"mensaje": "Pago aprobado correctamente.", "pago": actualizado}


@app.post("/api/pagos/{pago_id}/observar")
def observar_pago(pago_id: int, body: ObservacionInput):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id FROM pagos WHERE id = ?", (pago_id,))
    if not cur.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.")

    cur.execute(
        "UPDATE pagos SET estado = 'observado', observacion = ? WHERE id = ?",
        (body.motivo.strip(), pago_id),
    )
    conn.commit()
    cur.execute("SELECT * FROM pagos WHERE id = ?", (pago_id,))
    actualizado = dict(cur.fetchone())
    conn.close()
    return {"mensaje": "Pago marcado como observado.", "pago": actualizado}
