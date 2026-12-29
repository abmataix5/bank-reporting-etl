"""Las vistas de reporting y su exportacion."""

import csv
from collections import defaultdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from etl.carga import cargar_periodo
from etl.esquema import crear_esquema
from etl.exportar import INFORMES, exportar_informes
from etl.generar_datos import main as generar_datos
from tests.consultas import consultar
from tests.mes_minimo import Mes, febrero

SALDOS, TIPOS_CAMBIO, APUNTES = "saldos.csv", "tipos_cambio.csv", "apuntes.csv"
CENTIMO = Decimal("0.01")


def cargar(bd, tmp_path, mes: Mes):
    return cargar_periodo(bd, mes.escribir(tmp_path))


# --- Ejemplo calculado a mano sobre el mes minimo ---


def test_saldos_del_ejemplo_a_mano(bd, tmp_path):
    """1.434,56 dolares al cierre, a 0,90 euros por dolar, son 1.291,104: 1.291,10 euros."""
    cargar(bd, tmp_path, Mes())
    assert consultar(
        bd,
        """select periodo, fecha_cierre, id_cuenta, tipo_cliente, pais, divisa,
                  saldo_inicial, saldo_final, saldo_final_eur
             from v_rep_saldos_mes order by id_cuenta""",
    ) == [
        ("2026-01", datetime(2026, 1, 31), "CTA1", "particular", "ES", "EUR",
         Decimal("100.00"), Decimal("50.00"), Decimal("50.00")),
        ("2026-01", datetime(2026, 1, 31), "CTA2", "empresa", "PT", "USD",
         Decimal("200.00"), Decimal("1434.56"), Decimal("1291.10")),
    ]  # fmt: skip


def test_movimientos_del_ejemplo_a_mano(bd, tmp_path):
    """1.234,56 dolares a 0,90 son 1.111,104: 1.111,10 euros. La contrapartida no aparece."""
    cargar(bd, tmp_path, Mes())
    assert consultar(
        bd,
        """select periodo, pais, tipo_cliente, divisa, concepto, numero_apuntes,
                  entradas, salidas, entradas_eur, salidas_eur
             from v_rep_movimientos_mes order by pais""",
    ) == [
        ("2026-01", "ES", "particular", "EUR", "Recibo", 1, 0, 50, 0, 50),
        ("2026-01", "PT", "empresa", "USD", "Cobro", 1,
         Decimal("1234.56"), 0, Decimal("1111.10"), 0),
    ]  # fmt: skip


def test_los_saldos_usan_el_tipo_del_cierre_y_no_el_del_movimiento(bd, tmp_path):
    mes = Mes().cambiar(APUNTES, 4, fecha="2026-01-10").cambiar(APUNTES, 5, fecha="2026-01-10")
    mes.repetir(TIPOS_CAMBIO, 2, divisa="USD", tipo_a_eur="0.500000")
    cargar(bd, tmp_path, mes)

    movimientos = "select entradas_eur from v_rep_movimientos_mes where divisa = 'USD'"
    assert consultar(bd, movimientos) == [(Decimal("617.28"),)]
    saldos = "select saldo_final_eur from v_rep_saldos_mes where divisa = 'USD'"
    assert consultar(bd, saldos) == [(Decimal("1291.10"),)]


# --- Que se publica y que no ---


@pytest.mark.parametrize("vista", ["v_rep_saldos_mes", "v_rep_movimientos_mes"])
def test_un_mes_que_no_cuadra_no_aparece_hasta_que_se_corrige(bd, tmp_path, vista):
    periodos = f"select distinct periodo from {vista} order by 1"
    cargar(bd, tmp_path, febrero())
    cargar(bd, tmp_path, Mes().cambiar(SALDOS, 4, saldo_final="50.01"))
    assert consultar(bd, periodos) == [("2026-02",)]

    cargar(bd, tmp_path, Mes())
    assert consultar(bd, periodos) == [("2026-01",), ("2026-02",)]


def test_una_carga_fallida_no_retira_el_mes_publicado(bd, tmp_path):
    carpeta = Mes().escribir(tmp_path)
    cargar_periodo(bd, carpeta)
    (carpeta / SALDOS).unlink()
    with pytest.raises(OSError):
        cargar_periodo(bd, carpeta)

    assert consultar(bd, "select count(*) from v_rep_saldos_mes") == [(2,)]
    assert consultar(bd, "select periodo, publicada from v_rep_calidad") == [("2026-01", "S")]


# --- Calidad ---


def test_la_calidad_se_informa_tambien_de_los_meses_bloqueados(bd, tmp_path):
    cargar(bd, tmp_path, Mes().cambiar(APUNTES, 2, importe="50.01"))
    assert consultar(
        bd,
        """select periodo, publicada, filas_leidas, filas_cargadas, filas_rechazadas,
                  porcentaje_rechazo from v_rep_calidad""",
    ) == [("2026-01", "N", 17, 15, 2, Decimal("11.76"))]


def test_la_calidad_solo_cuenta_la_ultima_carga_de_cada_mes(bd, tmp_path):
    cargar(bd, tmp_path, Mes().cambiar(APUNTES, 2, importe="50.01"))
    cargar(bd, tmp_path, Mes())
    assert consultar(bd, "select filas_rechazadas from v_rep_calidad") == [(0,)]
    assert consultar(bd, "select count(*) from v_rep_incidencias") == [(0,)]


def test_los_controles_se_muestran_con_su_descripcion(bd, tmp_path):
    cargar(bd, tmp_path, Mes().cambiar(SALDOS, 4, saldo_final="50.01"))
    assert consultar(
        bd,
        """select control, descripcion, efecto, incidencias
             from v_rep_controles where resultado = 'FALLIDO'""",
    ) == [("C07", "Saldo inicial más movimientos igual a saldo final", "BLOQUEA", 1)]
    assert consultar(bd, "select count(*) from v_rep_controles") == [(9,)]


def test_las_incidencias_reunen_rechazos_y_bloqueos(bd, tmp_path):
    cargar(bd, tmp_path, Mes().cambiar(APUNTES, 2, importe="50,00"))
    assert consultar(
        bd,
        """select control, tipo, fichero, linea, clave
             from v_rep_incidencias order by control, linea""",
    ) == [
        ("C02", "DIRECTO", APUNTES, 2, None),
        ("C02", "ARRASTRE", APUNTES, 3, None),
        ("C07", "BLOQUEO", SALDOS, 2, "INT-EUR"),
        ("C07", "BLOQUEO", SALDOS, 4, "CTA1"),
    ]


# --- Contra los ficheros originales ---


def leer(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8", newline="") as fichero:
        return list(csv.DictReader(fichero))


def en_euros(importe: str, tipo: Decimal) -> Decimal:
    return (Decimal(importe) * tipo).quantize(CENTIMO, ROUND_HALF_UP)


@pytest.mark.parametrize("semilla", [1, 2, 3])
def test_los_informes_suman_lo_mismo_que_los_ficheros(bd, tmp_path, semilla):
    """Los totales se recalculan aqui en Python, sin usar nada de la base de datos."""
    generar_datos(["--semilla", str(semilla), "--meses", "1", "--destino", str(tmp_path)])
    carpeta = tmp_path / "2026-01"
    cargar_periodo(bd, carpeta)

    divisas = {
        c["id_cuenta"]: c["divisa"]
        for c in leer(carpeta / "cuentas.csv")
        if c["tipo"] == "cliente"
    }
    tipos = {
        (t["fecha"], t["divisa"]): Decimal(t["tipo_a_eur"]) for t in leer(carpeta / TIPOS_CAMBIO)
    }
    totales = defaultdict(Decimal)
    for apunte in leer(carpeta / APUNTES):
        if apunte["id_cuenta"] in divisas:
            sentido = "entradas" if apunte["tipo"] == "H" else "salidas"
            tipo = tipos[apunte["fecha"], apunte["divisa"]]
            totales[sentido] += en_euros(apunte["importe"], tipo)
    for saldo in leer(carpeta / SALDOS):
        if saldo["id_cuenta"] in divisas:
            tipo = tipos["2026-01-31", divisas[saldo["id_cuenta"]]]
            totales["saldos"] += en_euros(saldo["saldo_final"], tipo)

    assert consultar(
        bd, "select sum(entradas_eur), sum(salidas_eur) from v_rep_movimientos_mes"
    ) == [(totales["entradas"], totales["salidas"])]
    assert consultar(bd, "select sum(saldo_final_eur) from v_rep_saldos_mes") == [
        (totales["saldos"],)
    ]


# --- Exportacion ---


def test_se_exporta_cada_vista_a_un_csv(bd, tmp_path):
    cargar(bd, tmp_path, Mes())
    filas = exportar_informes(bd, tmp_path / "informes")

    assert set(filas) == {f"{vista}.csv" for vista in INFORMES}
    for nombre, cantidad in filas.items():
        assert len(leer(tmp_path / "informes" / nombre)) == cantidad
    assert leer(tmp_path / "informes" / "v_rep_saldos_mes.csv")[1] == {
        "periodo": "2026-01",
        "fecha_cierre": "2026-01-31",
        "id_cuenta": "CTA2",
        "id_cliente": "CLI2",
        "tipo_cliente": "empresa",
        "pais": "PT",
        "divisa": "USD",
        "saldo_inicial": "200.00",
        "saldo_final": "1434.56",
        "tipo_a_eur": "0.900000",
        "saldo_final_eur": "1291.10",
    }


def test_exportar_dos_veces_da_ficheros_identicos(bd, tmp_path):
    cargar(bd, tmp_path, Mes())
    for carpeta in ("uno", "dos"):
        exportar_informes(bd, tmp_path / carpeta)
    for vista in INFORMES:
        uno, dos = (tmp_path / carpeta / f"{vista}.csv" for carpeta in ("uno", "dos"))
        assert uno.read_bytes() == dos.read_bytes()


def test_se_exportan_todas_las_vistas_de_reporting(bd):
    vistas = consultar(
        bd, r"select lower(view_name) from user_views where view_name like 'V\_REP\_%' escape '\'"
    )
    assert {vista for (vista,) in vistas} == set(INFORMES)


def test_se_puede_exportar_justo_despues_de_crear_el_esquema(bd, tmp_path):
    with bd.cursor() as cursor:
        # El error solo aparece con tablas nuevas, y las de los tests ya llevan un rato creadas.
        cursor.execute("drop table etl_incidencias purge")
    crear_esquema(bd)
    assert set(exportar_informes(bd, tmp_path)) == {f"{vista}.csv" for vista in INFORMES}
