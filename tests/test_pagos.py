"""Suite del Portal de Pagos NexusCorp: invariantes INV-01 a INV-05 de spec.md.

Cada test usa su propia base SQLite en tmp_path; pagos_nexuscorp.db no se toca.
"""
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from backend.database import init_db  # noqa: E402
from backend.main import app  # noqa: E402

PROVEEDOR = "CloudInfra Latam SA"
FACTURA = "TEST-0001-A"
ESTADOS_VALIDOS = {"pendiente", "aprobado", "observado", "rechazado"}


@pytest.fixture(scope="session")
def db_plantilla(tmp_path_factory):
    """Base sembrada una sola vez; cada test trabaja sobre su propia copia."""
    ruta = tmp_path_factory.mktemp("plantilla") / "semilla.db"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("NEXUSCORP_DB_PATH", str(ruta))
        init_db()
    return ruta


@pytest.fixture
def db_path(tmp_path, monkeypatch, db_plantilla):
    ruta = tmp_path / "pagos_test.db"
    shutil.copyfile(db_plantilla, ruta)
    monkeypatch.setenv("NEXUSCORP_DB_PATH", str(ruta))

    # La base es descartable: sin fsync por commit la suite corre bastante más rápido.
    conectar = sqlite3.connect

    def conectar_sin_fsync(*args, **kwargs):
        conn = conectar(*args, **kwargs)
        conn.execute("PRAGMA synchronous = OFF")
        return conn

    monkeypatch.setattr(sqlite3, "connect", conectar_sin_fsync)
    return ruta


@pytest.fixture
def client(db_path):
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def consultar(db_path, sql, params=()):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(f) for f in conn.execute(sql, params).fetchall()]


def insertar(db_path, **campos):
    """Inserta directo en la BD temporal, para probar la aprobación sin pasar por la carga."""
    fila = {
        "proveedor": PROVEEDOR,
        "numero_factura": FACTURA,
        "fecha_emision": "2026-12-10",
        "oc_numero": "OC-TEST-1",
        "subtotal": 1000.0,
        "iva": 210.0,
        "total": 1210.0,
        "estado": "pendiente",
        **campos,
    }
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cur = conn.execute(
            f"INSERT INTO pagos ({', '.join(fila)}) VALUES ({', '.join('?' * len(fila))})",
            tuple(fila.values()),
        )
        return cur.lastrowid


def estado_de(db_path, pago_id):
    return consultar(db_path, "SELECT estado FROM pagos WHERE id = ?", (pago_id,))[0]["estado"]


def cargar(client, **campos):
    return client.post(
        "/api/pagos",
        json={
            "proveedor": PROVEEDOR,
            "numero_factura": FACTURA,
            "fecha_emision": "2026-12-10",
            "oc_numero": "OC-TEST-1",
            "subtotal": 1000.0,
            "iva": 210.0,
            "total": 1210.0,
            **campos,
        },
    )


def aprobar(client, pago_id):
    return client.post(f"/api/pagos/{pago_id}/aprobar")


# --- Aislamiento y endpoints base ---


def test_usa_base_temporal(client, db_path):
    from backend.database import get_db_path

    assert get_db_path() == str(db_path)
    assert db_path.exists()


def test_get_raiz_sirve_el_portal(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    titulo = re.search(r"<title>(.*?)</title>", r.text, re.I | re.S)
    assert titulo and "NexusCorp" in titulo.group(1)


def test_get_health(client):
    r = client.get("/health")
    assert r.status_code == 200, "no hay ruta GET /health registrada en backend/main.py"
    assert r.json() == {"status": "ok", "service": "nexuscorp-pagos-api"}


# --- Lote de Tesorería ---


def lote(client):
    return client.post("/api/pagos/lote-aprobado")


def foto_bd(db_path):
    with closing(sqlite3.connect(db_path)) as conn:
        return list(conn.iterdump())


def test_lote_semilla(client):
    r = lote(client)
    assert r.status_code == 200
    datos = r.json()
    assert set(datos) == {"cantidad", "monto_total_usd", "comprobantes"}
    assert datos["cantidad"] == 6
    assert datos["monto_total_usd"] == 24480.0


def test_lote_solo_incluye_aprobados(client, db_path):
    incluido = insertar(db_path, numero_factura="LOTE-OK", estado="aprobado")
    excluidos = {
        insertar(db_path, numero_factura=f"LOTE-{e}", estado=e)
        for e in ("pendiente", "observado", "rechazado")
    }
    comprobantes = lote(client).json()["comprobantes"]
    ids = {c["id"] for c in comprobantes}
    assert incluido in ids
    assert not ids & excluidos
    assert comprobantes == consultar(
        db_path, "SELECT * FROM pagos WHERE estado = ? ORDER BY id ASC", ("aprobado",)
    )


def test_lote_suma_correcta(client, db_path):
    base = lote(client).json()
    insertar(db_path, numero_factura="LOTE-1", subtotal=0.1, iva=0.0, total=0.1, estado="aprobado")
    insertar(db_path, numero_factura="LOTE-2", subtotal=0.2, iva=0.0, total=0.2, estado="aprobado")
    insertar(db_path, numero_factura="LOTE-3", subtotal=999.0, iva=0.0, total=999.0)
    datos = lote(client).json()
    assert datos["cantidad"] == base["cantidad"] + 2
    assert datos["monto_total_usd"] == 24480.3


def test_lote_vacio(client, db_path):
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("UPDATE pagos SET estado = ?", ("pendiente",))
    r = lote(client)
    assert r.status_code == 200
    assert r.json() == {"cantidad": 0, "monto_total_usd": 0, "comprobantes": []}


def test_lote_no_modifica_la_base(client, db_path):
    antes = foto_bd(db_path)
    assert lote(client).status_code == 200
    assert foto_bd(db_path) == antes


def test_lote_es_idempotente(client, db_path):
    antes = foto_bd(db_path)
    respuestas = [lote(client) for _ in range(3)]
    assert [r.status_code for r in respuestas] == [200] * 3
    assert respuestas[0].json() == respuestas[1].json() == respuestas[2].json()
    assert foto_bd(db_path) == antes


# --- INV-01: tope sin Orden de Compra ---


@pytest.mark.parametrize("oc", [None, "", "   "], ids=["nulo", "vacio", "solo-espacios"])
@pytest.mark.parametrize("total", [5000.01, 8228.0], ids=["5000.01", "8228"])
def test_inv01_rechaza_sin_oc_sobre_el_tope(client, db_path, oc, total):
    pid = insertar(db_path, oc_numero=oc, subtotal=total, iva=0.0, total=total)
    r = aprobar(client, pid)
    assert r.status_code == 400
    assert "INV-01" in r.json()["detail"]
    assert estado_de(db_path, pid) == "pendiente"


@pytest.mark.parametrize(
    "oc,total",
    [(None, 4999.99), (None, 5000.0), ("", 5000.0), ("OC-1", 5000.01), ("OC-1", 8228.0)],
    ids=["4999.99-sin-oc", "5000-exacto-nulo", "5000-exacto-vacio", "5000.01-con-oc", "8228-con-oc"],
)
def test_inv01_bordes_permitidos(client, db_path, oc, total):
    pid = insertar(db_path, oc_numero=oc, subtotal=total, iva=0.0, total=total)
    assert aprobar(client, pid).status_code == 200
    assert estado_de(db_path, pid) == "aprobado"


def test_inv01_es_regla_de_aprobacion_no_de_carga(client):
    r = cargar(client, oc_numero=None, subtotal=6000.0, iva=0.0, total=6000.0)
    assert r.status_code == 201


# --- INV-02: duplicados ---

VARIANTES = [
    pytest.param(PROVEEDOR, FACTURA, id="identico"),
    pytest.param(PROVEEDOR, FACTURA.lower(), id="factura-minusculas"),
    pytest.param(PROVEEDOR.upper(), FACTURA, id="proveedor-mayusculas"),
    pytest.param(PROVEEDOR, f"  {FACTURA}  ", id="factura-espacios-extremos"),
    pytest.param(f"  {PROVEEDOR} ", FACTURA, id="proveedor-espacios-extremos"),
    pytest.param(PROVEEDOR, "TEST-0001 - A", id="factura-espacios-internos"),
    pytest.param("CloudInfra   Latam SA", FACTURA, id="proveedor-espacios-internos"),
]


@pytest.mark.parametrize("proveedor,factura", VARIANTES)
def test_inv02_rechaza_duplicado_al_cargar(client, db_path, proveedor, factura):
    assert cargar(client).status_code == 201
    antes = consultar(db_path, "SELECT * FROM pagos")
    r = cargar(client, proveedor=proveedor, numero_factura=factura)
    assert r.status_code == 409
    assert consultar(db_path, "SELECT * FROM pagos") == antes


@pytest.mark.parametrize("estado", ["pendiente", "aprobado", "observado"])
def test_inv02_todo_estado_activo_bloquea_la_carga(client, db_path, estado):
    insertar(db_path, estado=estado)
    assert cargar(client).status_code == 409


def test_inv02_rechazado_no_cuenta_como_activo(client, db_path):
    insertar(db_path, estado="rechazado")
    assert cargar(client).status_code == 201


def test_inv02_misma_factura_de_otro_proveedor_se_permite(client):
    assert cargar(client).status_code == 201
    assert cargar(client, proveedor="Norte Telecomunicaciones").status_code == 201


@pytest.mark.parametrize(
    "factura",
    [FACTURA, FACTURA.lower(), f"  {FACTURA}  ", "TEST-0001 - A"],
    ids=["identico", "minusculas", "espacios-extremos", "espacios-internos"],
)
def test_inv02_rechaza_duplicado_al_aprobar(client, db_path, factura):
    insertar(db_path, estado="aprobado")
    pid = insertar(db_path, numero_factura=factura)
    r = aprobar(client, pid)
    assert r.status_code == 409
    assert estado_de(db_path, pid) == "pendiente"


def test_inv02_duplicado_sembrado_no_se_aprueba(client, db_path):
    fila = consultar(
        db_path,
        "SELECT id FROM pagos WHERE numero_factura = ? AND estado = 'pendiente'",
        (" 0003-00004821 ",),
    )[0]
    assert aprobar(client, fila["id"]).status_code == 409


# --- INV-03: coherencia aritmética ---

DESVIADOS = [1211.0, 1209.0, 1210.02, 1209.98]
TOLERADOS = [1210.0, 1210.01, 1209.99, 1210.005]


@pytest.mark.parametrize("total", DESVIADOS)
def test_inv03_rechaza_desvio_al_registrar(client, db_path, total):
    antes = consultar(db_path, "SELECT * FROM pagos")
    r = cargar(client, total=total)
    assert r.status_code == 400
    assert "INV-03" in r.json()["detail"]
    assert consultar(db_path, "SELECT * FROM pagos") == antes


@pytest.mark.parametrize("total", TOLERADOS)
def test_inv03_tolera_hasta_un_centavo_al_registrar(client, total):
    assert cargar(client, total=total).status_code == 201


@pytest.mark.parametrize("total", DESVIADOS)
def test_inv03_rechaza_desvio_al_aprobar(client, db_path, total):
    pid = insertar(db_path, total=total)
    r = aprobar(client, pid)
    assert r.status_code == 400
    assert "INV-03" in r.json()["detail"]
    assert estado_de(db_path, pid) == "pendiente"


@pytest.mark.parametrize("total", TOLERADOS)
def test_inv03_tolera_hasta_un_centavo_al_aprobar(client, db_path, total):
    pid = insertar(db_path, total=total)
    assert aprobar(client, pid).status_code == 200


def test_inv03_rechaza_infinito_al_registrar(client, db_path):
    # inf - inf = nan, y abs(nan) <= 0.01 es falso: según spec.md debe rechazarse.
    antes = consultar(db_path, "SELECT * FROM pagos")
    cuerpo = (
        '{"proveedor": "CloudInfra Latam SA", "numero_factura": "TEST-INF",'
        ' "fecha_emision": "2026-12-10", "subtotal": Infinity, "iva": 0, "total": Infinity}'
    )
    r = client.post("/api/pagos", content=cuerpo, headers={"content-type": "application/json"})
    assert consultar(db_path, "SELECT * FROM pagos") == antes, "se persistió un comprobante infinito"
    assert r.status_code == 400


def test_inv03_rechaza_infinito_al_aprobar(client, db_path):
    pid = insertar(db_path, subtotal=float("inf"), iva=0.0, total=float("inf"))
    r = aprobar(client, pid)
    assert estado_de(db_path, pid) == "pendiente", "se aprobó un comprobante infinito"
    assert r.status_code == 400


@pytest.mark.parametrize("campo", ["subtotal", "iva", "total"])
@pytest.mark.parametrize("valor", ["NaN", "Infinity", "-Infinity", "1e400", '"nan"'])
def test_inv03_montos_no_finitos_dan_400_serializable(client, db_path, campo, valor):
    montos = {"subtotal": "1000", "iva": "210", "total": "1210", campo: valor}
    cuerpo = (
        '{"proveedor": "CloudInfra Latam SA", "numero_factura": "TEST-NF", "fecha_emision": "2026-12-10", '
        + ", ".join(f'"{k}": {v}' for k, v in montos.items())
        + "}"
    )
    antes = consultar(db_path, "SELECT * FROM pagos")
    r = client.post("/api/pagos", content=cuerpo, headers={"content-type": "application/json"})
    assert r.status_code == 400
    assert "INV-03" in r.json()["detail"]
    assert consultar(db_path, "SELECT * FROM pagos") == antes


# --- INV-04: padrón de proveedores ---


@pytest.mark.parametrize(
    "proveedor",
    ["Suministros Fantasma SRL", "Proveedor Inexistente SA"],
    ids=["habilitado-0", "fuera-de-padron"],
)
def test_inv04_rechaza_proveedor_no_habilitado(client, db_path, proveedor):
    pid = insertar(db_path, proveedor=proveedor)
    r = aprobar(client, pid)
    assert r.status_code == 403
    assert "INV-04" in r.json()["detail"]
    assert estado_de(db_path, pid) == "pendiente"


def test_inv04_aprueba_proveedor_habilitado(client, db_path):
    pid = insertar(db_path)
    assert aprobar(client, pid).status_code == 200


def test_inv04_revalida_el_padron_al_momento_de_aprobar(client, db_path):
    pid = insertar(db_path)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("UPDATE proveedores SET habilitado = 0 WHERE nombre = ?", (PROVEEDOR,))
    assert aprobar(client, pid).status_code == 403


# --- INV-05: cero destrucción y estados válidos ---


def test_inv05_no_hay_rutas_delete():
    rutas = [r.path for r in app.routes if "DELETE" in (getattr(r, "methods", None) or set())]
    assert rutas == []


@pytest.mark.parametrize("ruta", ["/api/pagos", "/api/pagos/1"])
def test_inv05_delete_http_no_borra(client, db_path, ruta):
    antes = consultar(db_path, "SELECT * FROM pagos")
    assert client.delete(ruta).status_code in (404, 405)
    assert consultar(db_path, "SELECT * FROM pagos") == antes


def test_inv05_backend_sin_sql_destructivo():
    patron = re.compile(r"\b(DELETE\s+FROM|DROP\s+TABLE|TRUNCATE)\b", re.I)
    for archivo in (RAIZ / "backend").rglob("*.py"):
        assert not patron.search(archivo.read_text(encoding="utf-8")), archivo


def test_inv05_los_comprobantes_persisten_tras_aprobar_observar_y_fallar(client, db_path):
    ids = {f["id"] for f in consultar(db_path, "SELECT id FROM pagos")}
    pid = cargar(client).json()["id"]
    ids.add(pid)
    assert aprobar(client, pid).status_code == 200
    r = client.post(f"/api/pagos/{pid}/observar", json={"motivo": "revisión posterior"})
    assert r.status_code == 200
    assert cargar(client).status_code == 409
    assert cargar(client, numero_factura="TEST-MAL", total=9999.0).status_code == 400
    assert {f["id"] for f in consultar(db_path, "SELECT id FROM pagos")} == ids


def test_inv05_la_observacion_queda_registrada_tras_reiniciar(db_path):
    with TestClient(app) as c:
        pid = cargar(c).json()["id"]
        r = c.post(f"/api/pagos/{pid}/observar", json={"motivo": "falta remito"})
        assert r.status_code == 200
    with TestClient(app):
        fila = consultar(db_path, "SELECT * FROM pagos WHERE id = ?", (pid,))[0]
    assert (fila["estado"], fila["observacion"]) == ("observado", "falta remito")


def test_inv05_semilla_solo_con_estados_validos(client, db_path):
    estados = {f["estado"] for f in consultar(db_path, "SELECT estado FROM pagos")}
    assert estados <= ESTADOS_VALIDOS


@pytest.mark.parametrize("inyectado", ["aprobado", "pagado", "eliminado"])
def test_inv05_la_carga_ignora_el_estado_del_cliente(client, db_path, inyectado):
    r = cargar(client, estado=inyectado)
    assert r.status_code == 201
    assert estado_de(db_path, r.json()["id"]) == "pendiente"


def test_inv05_transiciones_de_la_api(client, db_path):
    pid = insertar(db_path)
    assert estado_de(db_path, pid) == "pendiente"
    client.post(f"/api/pagos/{pid}/observar", json={"motivo": "falta remito"})
    assert estado_de(db_path, pid) == "observado"
    assert aprobar(client, pid).status_code == 200
    assert estado_de(db_path, pid) == "aprobado"


# --- Seguridad estática (no lee .env) ---


@pytest.mark.parametrize("patron", [".env", "*.db"])
def test_gitignore_excluye_secretos(patron):
    lineas = {
        linea.strip()
        for linea in (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    }
    assert patron in lineas
    assert f"!{patron}" not in lineas
