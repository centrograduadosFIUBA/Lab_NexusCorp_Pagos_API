"""API FastAPI — Portal de Aprobación de Pagos NexusCorp.
Curso Claude EXPERTO"""
import math
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator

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

    @model_validator(mode="before")
    @classmethod
    def rechazar_montos_no_finitos(cls, datos):
        # Antes que gt/ge: el 422 de FastAPI repetiría NaN o Infinity y no sería serializable.
        if isinstance(datos, dict):
            for campo in ("subtotal", "iva", "total"):
                try:
                    valor = float(datos.get(campo))
                except OverflowError:
                    _rechazar_no_finito()
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(valor):
                    _rechazar_no_finito()
        return datos


class ObservacionInput(BaseModel):
    motivo: str = Field(..., min_length=5)


def _normalizar(texto: str) -> str:
    return "".join(texto.split()).lower()


def _rechazar_no_finito() -> None:
    raise HTTPException(
        status_code=400,
        detail="INV-03: subtotal, IVA y total deben ser números finitos.",
    )


def _validar_aritmetica(subtotal: float, iva: float, total: float) -> None:
    """INV-03. El redondeo evita que el error de coma flotante rechace un desvío de 0.01."""
    if not all(math.isfinite(monto) for monto in (subtotal, iva, total)):
        _rechazar_no_finito()
    desvio = round(abs((subtotal + iva) - total), 6)
    if desvio > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"INV-03: subtotal + IVA ({subtotal + iva:.2f}) no coincide con el total ({total:.2f}).",
        )


def _buscar_duplicado(cur, proveedor, numero_factura, estados, excluir_id=None) -> Optional[int]:
    """INV-02. Devuelve el id de otro comprobante con igual proveedor y factura normalizados."""
    clave = (_normalizar(proveedor), _normalizar(numero_factura))
    cur.execute("SELECT id, proveedor, numero_factura, estado FROM pagos ORDER BY id ASC")
    for fila in cur.fetchall():
        if fila["id"] == excluir_id or fila["estado"] not in estados:
            continue
        if (_normalizar(fila["proveedor"]), _normalizar(fila["numero_factura"])) == clave:
            return fila["id"]
    return None


@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(FRONTEND_INDEX)


@app.get("/health")
def health():
    return {"status": "ok", "service": "nexuscorp-pagos-api"}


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
    _validar_aritmetica(payload.subtotal, payload.iva, payload.total)

    conn = get_connection()
    cur = conn.cursor()
    # Bloquea otras escrituras entre el control de duplicados y el INSERT
    cur.execute("BEGIN IMMEDIATE")

    duplicado = _buscar_duplicado(
        cur, payload.proveedor, payload.numero_factura, ("pendiente", "aprobado", "observado")
    )
    if duplicado:
        conn.close()
        raise HTTPException(
            status_code=409,
            detail=f"INV-02: comprobante duplicado para este proveedor (ya registrado como #{duplicado}).",
        )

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


@app.post("/api/pagos/lote-aprobado")
def generar_lote_aprobado():
    """Lote consolidado de Tesorería. Solo lectura: no modifica ni borra datos (INV-05)."""
    conn = get_connection()
    try:
        filas = conn.execute(
            "SELECT * FROM pagos WHERE estado = ? ORDER BY id ASC", ("aprobado",)
        ).fetchall()
    finally:
        conn.close()
    comprobantes = [dict(f) for f in filas]
    return {
        "cantidad": len(comprobantes),
        "monto_total_usd": round(math.fsum(c["total"] for c in comprobantes), 2),
        "comprobantes": comprobantes,
    }


@app.post("/api/pagos/{pago_id}/aprobar")
def aprobar_pago(pago_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE")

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

    # INV-03: coherencia aritmética
    try:
        _validar_aritmetica(pago["subtotal"], pago["iva"], pago["total"])
    except HTTPException:
        conn.close()  # libera el bloqueo tomado con BEGIN IMMEDIATE
        raise

    # INV-01: Orden de Compra obligatoria si el total supera USD 5.000
    if pago["total"] > 5000 and not (pago["oc_numero"] or "").strip():
        conn.close()
        raise HTTPException(
            status_code=400,
            detail="INV-01: un comprobante de más de USD 5.000 requiere Orden de Compra.",
        )

    # INV-02: no puede haber otro comprobante aprobado con el mismo proveedor y factura
    duplicado = _buscar_duplicado(
        cur, pago["proveedor"], pago["numero_factura"], ("aprobado",), excluir_id=pago_id
    )
    if duplicado:
        conn.close()
        raise HTTPException(
            status_code=409,
            detail=f"INV-02: comprobante duplicado, la factura ya fue aprobada en #{duplicado}.",
        )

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
