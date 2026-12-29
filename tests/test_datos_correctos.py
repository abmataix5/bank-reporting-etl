"""Reglas contables que deben cumplir los datos antes de escribirlos."""

from collections import defaultdict
from dataclasses import replace
from datetime import date
from decimal import Decimal
from itertools import pairwise

import pytest

from etl.generador.datos import Parametros, generar_periodos

PARAMETROS = Parametros(semilla=7, meses=3, clientes=30, asientos_por_mes=200)


@pytest.fixture(scope="module")
def periodos():
    return generar_periodos(PARAMETROS)


def agrupar_por_asiento(periodo):
    asientos = defaultdict(list)
    for apunte in periodo.apuntes:
        asientos[apunte.id_asiento].append(apunte)
    return asientos.values()


def test_cada_asiento_cuadra_en_una_sola_divisa(periodos):
    for periodo in periodos:
        for apuntes in agrupar_por_asiento(periodo):
            assert len(apuntes) >= 2
            assert len({apunte.divisa for apunte in apuntes}) == 1
            assert sum(apunte.efecto for apunte in apuntes) == 0


def test_hay_asientos_de_mas_de_dos_apuntes(periodos):
    assert any(len(apuntes) > 2 for apuntes in agrupar_por_asiento(periodos[0]))


def test_los_importes_son_decimal_positivos_con_dos_decimales(periodos):
    for apunte in periodos[0].apuntes:
        assert isinstance(apunte.importe, Decimal)
        assert apunte.importe > 0
        assert apunte.importe.as_tuple().exponent == -2


def test_el_saldo_final_de_un_mes_es_el_inicial_del_siguiente(periodos):
    for anterior, siguiente in pairwise(periodos):
        finales = {saldo.id_cuenta: saldo.saldo_final for saldo in anterior.saldos}
        iniciales = {saldo.id_cuenta: saldo.saldo_inicial for saldo in siguiente.saldos}
        assert finales == iniciales


def test_los_saldos_de_cada_divisa_suman_cero(periodos):
    """Partida doble: lo que tienen los clientes lo compensan las cuentas internas."""
    for periodo in periodos:
        divisas = {cuenta.id_cuenta: cuenta.divisa for cuenta in periodo.cuentas}
        totales = defaultdict(Decimal)
        for saldo in periodo.saldos:
            totales[divisas[saldo.id_cuenta]] += saldo.saldo_final
        assert set(totales.values()) == {Decimal(0)}


def test_ninguna_cuenta_de_cliente_queda_en_descubierto():
    # Pocas cuentas y mucho movimiento, para que los saldos se agoten de verdad.
    periodos = generar_periodos(Parametros(meses=3, clientes=5, asientos_por_mes=1_000))
    de_clientes = {c.id_cuenta for c in periodos[0].cuentas if c.tipo == "cliente"}
    disponible = {saldo.id_cuenta: saldo.saldo_inicial for saldo in periodos[0].saldos}

    for periodo in periodos:
        for apunte in periodo.apuntes:
            disponible[apunte.id_cuenta] += apunte.efecto
            if apunte.id_cuenta in de_clientes:
                assert disponible[apunte.id_cuenta] >= 0


def test_las_cuentas_cerradas_no_tienen_saldo_ni_movimientos(periodos):
    cerradas = {c.id_cuenta for c in periodos[0].cuentas if c.estado == "cerrada"}

    assert cerradas
    for periodo in periodos:
        assert not cerradas & {apunte.id_cuenta for apunte in periodo.apuntes}
        assert all(s.saldo_final == 0 for s in periodo.saldos if s.id_cuenta in cerradas)


def test_las_fechas_son_coherentes(periodos):
    altas = {cliente.id_cliente: cliente.fecha_alta for cliente in periodos[0].clientes}
    for cuenta in periodos[0].cuentas:
        assert cuenta.fecha_apertura < PARAMETROS.primer_mes
        if cuenta.tipo == "cliente":
            assert cuenta.fecha_apertura >= altas[cuenta.id_cliente]
    for periodo in periodos:
        assert all(f"{apunte.fecha:%Y-%m}" == periodo.periodo for apunte in periodo.apuntes)


def test_la_semilla_determina_los_datos(periodos):
    assert generar_periodos(PARAMETROS) == periodos
    assert generar_periodos(replace(PARAMETROS, semilla=8)) != periodos


def test_los_meses_cruzan_el_cambio_de_ano():
    parametros = Parametros(primer_mes=date(2025, 11, 1), meses=3, clientes=5, asientos_por_mes=5)

    assert [p.periodo for p in generar_periodos(parametros)] == ["2025-11", "2025-12", "2026-01"]


@pytest.mark.parametrize(
    "cambio",
    [
        {"meses": 0},
        {"clientes": 1},
        {"asientos_por_mes": 0},
        {"asientos_por_mes": 90_000},
        {"primer_mes": date(2026, 1, 15)},
    ],
)
def test_rechaza_parametros_no_validos(cambio):
    with pytest.raises(ValueError, match=next(iter(cambio))):
        Parametros(**cambio)
