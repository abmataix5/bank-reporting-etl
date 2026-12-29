"""C07 y C08: si algo no cuadra, el mes se carga pero no se publica."""

import json

import pytest

from etl.carga import cargar_periodo
from etl.cargar import SALIDA_NO_PUBLICADA, informar
from etl.generar_datos import main as generar_datos
from tests.consultas import consultar
from tests.mes_minimo import Mes, febrero

APUNTES, CUENTAS = "apuntes.csv", "cuentas.csv"
SALDOS, TIPOS_CAMBIO = "saldos.csv", "tipos_cambio.csv"


def cargar(bd, tmp_path, mes: Mes):
    return cargar_periodo(bd, mes.escribir(tmp_path))


def leer_incidencias(bd) -> list[tuple]:
    return consultar(bd, "select control, clave, linea from etl_incidencias order by 1, 2")


def test_un_mes_que_cuadra_se_publica(bd, tmp_path):
    assert cargar(bd, tmp_path, Mes()).publicada
    assert leer_incidencias(bd) == []
    assert consultar(bd, "select publicada from etl_cargas") == [("S",)]


@pytest.mark.parametrize("campo", ["saldo_inicial", "saldo_final"])
def test_c07_un_centimo_bloquea_el_mes(bd, tmp_path, campo):
    valor = {"saldo_inicial": "100.01", "saldo_final": "50.01"}[campo]
    resultado = cargar(bd, tmp_path, Mes().cambiar(SALDOS, 4, **{campo: valor}))

    assert not resultado.publicada
    assert leer_incidencias(bd) == [("C07", "CTA1", 4)]
    assert consultar(bd, "select estado, publicada from etl_cargas") == [("COMPLETADA", "N")]


def test_c07_el_detalle_permite_entender_el_descuadre(bd, tmp_path):
    cargar(bd, tmp_path, Mes().cambiar(SALDOS, 4, saldo_final="50.01"))
    assert consultar(bd, "select detalle from etl_incidencias") == [
        ("Saldo inicial 100.00 más movimientos -50.00 son 50.00, y el fichero dice 50.01",)
    ]


def test_c07_una_cuenta_sin_saldo_bloquea_el_mes(bd, tmp_path):
    """Si no se comprobara, la cuenta desapareceria del informe sin avisar."""
    assert not cargar(bd, tmp_path, Mes().quitar(SALDOS, 4)).publicada
    assert leer_incidencias(bd) == [("C07", "CTA1", None)]


def test_c07_una_cuenta_sin_movimientos_debe_conservar_su_saldo(bd, tmp_path):
    mes = Mes().repetir(CUENTAS, 4, id_cuenta="CTA3")
    mes.repetir(SALDOS, 4, id_cuenta="CTA3", saldo_inicial="7.00", saldo_final="7.00")
    assert cargar(bd, tmp_path, mes).publicada

    mes.cambiar(SALDOS, 6, saldo_final="8.00")
    assert not cargar(bd, tmp_path, mes).publicada


def test_c07_un_asiento_rechazado_descuadra_los_saldos_que_lo_incluian(bd, tmp_path):
    assert not cargar(bd, tmp_path, Mes().cambiar(APUNTES, 2, fecha="ayer")).publicada
    assert leer_incidencias(bd) == [("C07", "CTA1", 4), ("C07", "INT-EUR", 2)]


@pytest.mark.parametrize(
    ("linea", "clave"),
    [
        pytest.param(2, "2026-01-10 EUR", id="dia de un apunte"),
        pytest.param(4, "2026-01-31 EUR", id="cierre de mes, para los saldos"),
    ],
)
def test_c08_falta_un_tipo_de_cambio_necesario(bd, tmp_path, linea, clave):
    assert not cargar(bd, tmp_path, Mes().quitar(TIPOS_CAMBIO, linea)).publicada
    assert leer_incidencias(bd) == [("C08", clave, None)]


def test_c08_un_tipo_de_cambio_rechazado_cuenta_como_ausente(bd, tmp_path):
    assert not cargar(bd, tmp_path, Mes().cambiar(TIPOS_CAMBIO, 2, tipo_a_eur="1,05")).publicada
    assert leer_incidencias(bd) == [("C08", "2026-01-10 EUR", None)]


def test_el_comando_distingue_un_mes_bloqueado_de_uno_publicado(bd, tmp_path, capsys):
    assert informar(cargar(bd, tmp_path, Mes())) == 0
    assert capsys.readouterr().err == ""

    bloqueado = cargar(bd, tmp_path, Mes().quitar(TIPOS_CAMBIO, 2))
    assert informar(bloqueado) == SALIDA_NO_PUBLICADA
    assert "NO publicado" in capsys.readouterr().err


def test_un_mes_bloqueado_no_afecta_a_los_demas(bd, tmp_path):
    cargar(bd, tmp_path, Mes().quitar(TIPOS_CAMBIO, 2))
    cargar(bd, tmp_path, febrero())
    assert consultar(bd, "select periodo, publicada from etl_cargas order by 1") == [
        ("2026-01", "N"),
        ("2026-02", "S"),
    ]


def test_se_detectan_exactamente_los_bloqueos_esperados(bd, tmp_path):
    generar_datos(["--con-errores", "--meses", "4", "--destino", str(tmp_path)])
    publicadas = [
        cargar_periodo(bd, tmp_path / mes).publicada
        for mes in ("2026-01", "2026-02", "2026-03", "2026-04")
    ]

    errores = json.loads((tmp_path / "errores_esperados.json").read_text(encoding="utf-8"))
    esperados = [
        (error["periodo"], error["control"], error["fichero"], error["linea"], error["clave"])
        for error in errores
        if error["control"] in ("C07", "C08")
    ]
    assert publicadas == [True, False, False, True]
    assert esperados == consultar(
        bd,
        """select c.periodo, i.control, i.fichero, i.linea, i.clave
             from etl_incidencias i join etl_cargas c on c.id_carga = i.id_carga
            order by c.periodo""",
    )
