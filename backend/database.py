"""Capa de acceso a datos SQLite para el Portal de Pagos NexusCorp."""
import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "pagos_nexuscorp.db"


def get_db_path() -> str:
    return os.environ.get("NEXUSCORP_DB_PATH", str(DEFAULT_DB_PATH))


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Crea tablas e inserta los datos del cierre Diciembre 2026 si la BD está vacía."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS proveedores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL,
            cuit TEXT NOT NULL,
            habilitado INTEGER NOT NULL DEFAULT 1
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS pagos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            proveedor TEXT NOT NULL,
            numero_factura TEXT NOT NULL,
            fecha_emision TEXT NOT NULL,
            oc_numero TEXT,
            subtotal REAL NOT NULL,
            iva REAL NOT NULL,
            total REAL NOT NULL,
            estado TEXT NOT NULL DEFAULT 'pendiente',
            observacion TEXT DEFAULT ''
        )
        """
    )

    # Precarga de proveedores (continuidad exacta con Clase 04)
    cur.execute("SELECT COUNT(*) FROM proveedores")
    if cur.fetchone()[0] == 0:
        proveedores_seed = [
            ("CloudInfra Latam SA", "30-71122334-9", 1),
            ("Norte Telecomunicaciones", "30-70998877-2", 1),
            ("Seguridad Integral BA", "30-71445566-1", 1),
            ("Oficina Verde SRL", "30-71556677-4", 1),
            ("Estudio Jurídico Sur", "30-70887766-5", 1),
            ("TechCloud Servicios", "30-71667788-3", 1),
            ("Logística Austral SA", "30-71223344-8", 1),
            ("Consultora Andina", "30-71334455-0", 1),
            ("DataSecure Latam", "30-71778899-6", 1),
            ("Suministros Fantasma SRL", "30-00000000-0", 0),
        ]
        cur.executemany(
            "INSERT INTO proveedores (nombre, cuit, habilitado) VALUES (?, ?, ?)",
            proveedores_seed,
        )

    # Precarga de comprobantes del cierre Diciembre 2026
    cur.execute("SELECT COUNT(*) FROM pagos")
    if cur.fetchone()[0] == 0:
        pagos_seed = [
            # 6 comprobantes válidos ya aprobados (Total = USD 24.480)
            ("CloudInfra Latam SA", "0001-00001201", "2026-11-28", "OC-2026-410", 5000.0, 1050.0, 6050.0, "aprobado", ""),
            ("Norte Telecomunicaciones", "0002-00003110", "2026-11-29", "OC-2026-412", 4000.0, 840.0, 4840.0, "aprobado", ""),
            ("Seguridad Integral BA", "0001-00000845", "2026-11-30", None, 3200.0, 672.0, 3872.0, "aprobado", ""),
            ("Oficina Verde SRL", "0004-00002290", "2026-12-01", None, 1800.0, 378.0, 2178.0, "aprobado", ""),
            ("Estudio Jurídico Sur", "0001-00000512", "2026-12-01", None, 3500.0, 735.0, 4235.0, "aprobado", ""),
            ("TechCloud Servicios", "0003-00004821", "2026-11-27", "OC-2026-405", 2731.40, 573.60, 3305.0, "aprobado", ""),
            # Casos pendientes con anomalías sembradas para auditoría en Clase 05
            ("TechCloud Servicios", " 0003-00004821 ", "2026-11-27", "OC-2026-405", 5619.83, 1180.17, 6800.0, "pendiente", "Posible duplicado de factura 0003-00004821"),
            ("Suministros Fantasma SRL", "0009-00000014", "2026-12-01", None, 3471.07, 728.93, 4200.0, "pendiente", "Proveedor fuera de padrón"),
            ("Logística Austral SA", "0005-00001902", "2026-11-30", None, 3000.0, 630.0, 4130.0, "pendiente", "Revisar cálculo: subtotal + IVA = 3630 vs 4130"),
            ("Consultora Andina", "0002-00007741", "2026-12-01", None, 6800.0, 1428.0, 8228.0, "pendiente", "Supera USD 5.000 sin Orden de Compra"),
            ("DataSecure Latam", "0001-00006019", "2026-12-22", None, 3388.43, 711.57, 4100.0, "observado", "Fecha de emisión futura fuera de período"),
        ]
        cur.executemany(
            """
            INSERT INTO pagos
            (proveedor, numero_factura, fecha_emision, oc_numero, subtotal, iva, total, estado, observacion)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            pagos_seed,
        )

    conn.commit()
    conn.close()
