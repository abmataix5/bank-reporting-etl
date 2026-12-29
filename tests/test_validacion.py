"""Cada control, uno a uno, sobre un mes minimo que sin el cambio seria correcto."""

import pytest

from etl.carga import cargar_periodo
from tests.consultas import consultar, leer_rechazos
from tests.mes_minimo import Mes, febrero

APUNTES, CLIENTES, CUENTAS = "apuntes.csv", "clientes.csv", "cuentas.csv"
SALDOS, TIPOS_CAMBIO = "saldos.csv", "tipos_cambio.csv"


def rechazos(bd, tmp_path, mes: Mes) -> tuple[list, list]:
    cargar_periodo(bd, mes.escribir(tmp_path))
    return leer_rechazos(bd, "DIRECTO"), leer_rechazos(bd, "ARRASTRE")


def test_un_mes_correcto_no_tiene_rechazos(bd, tmp_path):
    assert rechazos(bd, tmp_path, Mes()) == ([], [])


# --- C01: campos obligatorios ---


@pytest.mark.parametrize(
    "campo",
    ["id_apunte", "id_cuenta", "fecha", "tipo", "importe", "divisa", "concepto"],
)
def test_c01_todos_los_campos_del_apunte_son_obligatorios(bd, tmp_path, campo):
    mes = Mes().cambiar(APUNTES, 2, **{campo: ""})
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C01")], [(APUNTES, 3, "C01")])


def test_c01_sin_asiento_el_otro_apunte_queda_descuadrado(bd, tmp_path):
    """Sin id_asiento no se sabe a quien arrastrar, pero C06 detecta al que queda suelto."""
    mes = Mes().cambiar(APUNTES, 2, id_asiento="")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C01"), (APUNTES, 3, "C06")], [])


@pytest.mark.parametrize(
    ("fichero", "campo"), [(SALDOS, "saldo_final"), (TIPOS_CAMBIO, "tipo_a_eur")]
)
def test_c01_en_el_resto_de_ficheros(bd, tmp_path, fichero, campo):
    mes = Mes().cambiar(fichero, 2, **{campo: ""})
    assert rechazos(bd, tmp_path, mes) == ([(fichero, 2, "C01")], [])


def test_c01_enumera_todos_los_campos_que_faltan(bd, tmp_path):
    rechazos(bd, tmp_path, Mes().cambiar(TIPOS_CAMBIO, 2, divisa="", tipo_a_eur=""))
    assert consultar(bd, "select motivo from etl_rechazos") == [
        ("Campos sin informar: divisa, tipo_a_eur",)
    ]


# --- C02: formatos y valores admitidos ---


@pytest.mark.parametrize(
    "fecha",
    ["10/01/2026", "2026-1-10", "20260110", "2026-01-32", "2026-01-10 10:00", "ayer"],
)
def test_c02_fecha_no_valida(bd, tmp_path, fecha):
    mes = Mes().cambiar(APUNTES, 2, fecha=fecha)
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C02")], [(APUNTES, 3, "C02")])


@pytest.mark.parametrize(
    "importe",
    [
        "0.00", "-50.00", "+50.00", "50", "50.0", "50,00", "1.234,56", "1e3", " 50.00",
        "1" * 17 + ".00",
    ],  # fmt: skip
)
def test_c02_importe_no_valido(bd, tmp_path, importe):
    mes = Mes().cambiar(APUNTES, 2, importe=importe)
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C02")], [(APUNTES, 3, "C02")])


@pytest.mark.parametrize(
    ("fichero", "cambio"),
    [
        (SALDOS, {"saldo_inicial": "cien"}),
        (TIPOS_CAMBIO, {"tipo_a_eur": "0.000000"}),
        (TIPOS_CAMBIO, {"tipo_a_eur": "1,05"}),
        (TIPOS_CAMBIO, {"fecha": "2026-01-32"}),
    ],
)
def test_c02_en_saldos_y_tipos_de_cambio(bd, tmp_path, fichero, cambio):
    mes = Mes().cambiar(fichero, 2, **cambio)
    assert rechazos(bd, tmp_path, mes) == ([(fichero, 2, "C02")], [])


@pytest.mark.parametrize(
    ("fichero", "cambio"),
    [
        (CLIENTES, {"tipo": "vip"}),
        (CLIENTES, {"pais": "España"}),
        (CLIENTES, {"fecha_alta": "2025-02-29"}),
        (CUENTAS, {"tipo": "otra"}),
        (CUENTAS, {"estado": "bloqueada"}),
        (CUENTAS, {"divisa": "euros"}),
    ],
)
def test_c02_valores_fuera_de_la_lista(bd, tmp_path, fichero, cambio):
    """Un registro nuevo y sin dependientes, para ver solo su propio rechazo."""
    nuevo = {"id_cliente": "CLI9"} if fichero == CLIENTES else {"id_cuenta": "CTA9"}
    linea_original = 2 if fichero == CLIENTES else 4
    mes = Mes().repetir(fichero, linea_original, **nuevo, **cambio)
    linea_nueva = len(mes.filas[fichero]) + 1
    assert rechazos(bd, tmp_path, mes) == ([(fichero, linea_nueva, "C02")], [])


def test_c02_una_cuenta_interna_no_lleva_cliente(bd, tmp_path):
    mes = Mes().repetir(CUENTAS, 2, id_cuenta="INT-9", id_cliente="CLI1")
    assert rechazos(bd, tmp_path, mes) == ([(CUENTAS, 6, "C02")], [])


# --- C03: registros repetidos ---


@pytest.mark.parametrize("fichero", [CLIENTES, CUENTAS, SALDOS, TIPOS_CAMBIO])
def test_c03_se_queda_el_primero_y_rechaza_el_repetido(bd, tmp_path, fichero):
    mes = Mes().repetir(fichero, 2)
    linea_repetida = len(mes.filas[fichero]) + 1
    assert rechazos(bd, tmp_path, mes) == ([(fichero, linea_repetida, "C03")], [])


def test_c03_un_apunte_repetido_en_otro_asiento_no_afecta_al_original(bd, tmp_path):
    mes = Mes().repetir(APUNTES, 2, id_asiento="AS9")
    mes.repetir(APUNTES, 3, id_asiento="AS9", id_apunte="AP9")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 6, "C03")], [(APUNTES, 7, "C03")])


def test_c03_detecta_apuntes_ya_cargados_en_otro_mes(bd, tmp_path):
    cargar_periodo(bd, Mes().escribir(tmp_path))
    mes = febrero().cambiar(APUNTES, 2, id_apunte="AP1")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C03")], [(APUNTES, 3, "C03")])


# --- C04: cuentas y clientes que existen ---


def test_c04_la_cuenta_del_apunte_no_existe(bd, tmp_path):
    mes = Mes().cambiar(APUNTES, 2, id_cuenta="CTA9")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C04")], [(APUNTES, 3, "C04")])


def test_c04_si_cae_el_cliente_caen_su_cuenta_y_lo_que_depende_de_ella(bd, tmp_path):
    mes = Mes().cambiar(CLIENTES, 2, pais="")
    assert rechazos(bd, tmp_path, mes) == (
        [(APUNTES, 2, "C04"), (CLIENTES, 2, "C01"), (CUENTAS, 4, "C04"), (SALDOS, 4, "C04")],
        [(APUNTES, 3, "C04")],
    )


# --- C05, C06 y C09 ---


def test_c05_la_divisa_no_es_la_de_la_cuenta(bd, tmp_path):
    mes = Mes().cambiar(APUNTES, 2, divisa="USD").cambiar(APUNTES, 3, divisa="USD")
    mes.cambiar(APUNTES, 3, id_cuenta="INT-USD")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C05")], [(APUNTES, 3, "C05")])


def test_c06_un_centimo_de_diferencia_rechaza_el_asiento(bd, tmp_path):
    mes = Mes().cambiar(APUNTES, 2, importe="50.01")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C06"), (APUNTES, 3, "C06")], [])


def test_c06_cincuenta_euros_no_cuadran_con_cincuenta_dolares(bd, tmp_path):
    """Cada apunte es valido por separado: solo falla al mirar el asiento."""
    mes = Mes().cambiar(APUNTES, 3, divisa="USD", id_cuenta="INT-USD")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C06"), (APUNTES, 3, "C06")], [])


@pytest.mark.parametrize("fecha", ["2025-12-31", "2026-02-01", "2025-01-10"])
def test_c09_apunte_de_otro_mes(bd, tmp_path, fecha):
    mes = Mes().cambiar(APUNTES, 2, fecha=fecha)
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C09")], [(APUNTES, 3, "C09")])


@pytest.mark.parametrize(
    ("fichero", "cambio"),
    [(SALDOS, {"periodo": "2026-02"}), (TIPOS_CAMBIO, {"fecha": "2026-02-01"})],
)
def test_c09_en_saldos_y_tipos_de_cambio(bd, tmp_path, fichero, cambio):
    mes = Mes().cambiar(fichero, 2, **cambio)
    assert rechazos(bd, tmp_path, mes) == ([(fichero, 2, "C09")], [])


# --- Registro ---


def test_cada_linea_se_rechaza_una_sola_vez_por_el_primer_control_que_incumple(bd, tmp_path):
    mes = Mes().cambiar(APUNTES, 2, importe="", fecha="ayer", id_cuenta="CTA9")
    assert rechazos(bd, tmp_path, mes) == ([(APUNTES, 2, "C01")], [(APUNTES, 3, "C01")])


def test_queda_el_resultado_de_cada_control(bd, tmp_path):
    rechazos(bd, tmp_path, Mes().cambiar(APUNTES, 2, importe="50.01"))
    resultados = consultar(
        bd, "select control, resultado, incidencias from etl_controles order by control"
    )
    # Sin el asiento rechazado, los saldos de sus dos cuentas tampoco se explican (C07).
    fallidos = {"C06": 2, "C07": 2}
    assert resultados == [
        (control, "FALLIDO" if control in fallidos else "CORRECTO", fallidos.get(control, 0))
        for control in ("C01", "C02", "C03", "C04", "C05", "C06", "C07", "C08", "C09")
    ]
