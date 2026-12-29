"""Introduce errores a proposito y anota que control debe detectar cada uno.

Los registros erroneos se anaden a los correctos y no cuentan en los saldos. Asi cada
error activa solo su control y no descuadra el mes de rebote.
"""

import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from functools import partial
from itertools import groupby

from etl.generador.datos import (
    DIVISAS,
    PRIMER_ASIENTO_ERRONEO,
    Movimiento,
    crear_asiento,
    id_cuenta_interna,
)
from etl.generador.ficheros import (
    APUNTES,
    CLIENTES,
    CUENTAS,
    SALDOS,
    TIPOS_CAMBIO,
    ErrorEsperado,
    FicherosPeriodo,
    Fila,
)
from etl.generador.modelo import DEBE, HABER, Apunte, Cuenta, DatosPeriodo

# C07 y C08 bloquean el mes entero, por eso cada uno tiene el suyo.
MESES_NECESARIOS = 3
IMPORTE = Decimal("50.00")
UN_CENTIMO = Decimal("0.01")


@dataclass(frozen=True)
class Alteracion:
    """Un valor incorrecto en un registro que, por lo demas, es valido."""

    control: str
    motivo: str
    campo: str
    valor: str

    def aplicar(self, fila: Fila) -> Fila:
        return fila.con_error(self.control, self.motivo, **{self.campo: self.valor})


ALTERACIONES_CLIENTE = (
    Alteracion("C01", "País sin informar", "pais", ""),
    Alteracion("C02", "Mes inexistente en la fecha", "fecha_alta", "2025-13-01"),
)
ALTERACIONES_CUENTA = (Alteracion("C04", "El cliente no existe", "id_cliente", "CLI99999"),)
ALTERACIONES_APUNTE = (
    Alteracion("C01", "Fecha sin informar", "fecha", ""),
    Alteracion("C01", "Importe sin informar", "importe", ""),
    Alteracion("C02", "Fecha en formato dd/mm/aaaa", "fecha", "15/01/2026"),
    Alteracion("C02", "Día inexistente en la fecha", "fecha", "2026-02-30"),
    Alteracion("C02", "Importe con formato español", "importe", "1.234,56"),
    Alteracion("C02", "Importe igual a cero", "importe", "0.00"),
    Alteracion("C02", "Importe negativo", "importe", "-50.00"),
    Alteracion("C04", "La cuenta no existe", "id_cuenta", "CTA999999"),
)


def introducir_errores(periodos: Sequence[DatosPeriodo], semilla: int) -> list[FicherosPeriodo]:
    if len(periodos) < MESES_NECESARIOS:
        raise ValueError(f"El modo con errores necesita al menos {MESES_NECESARIOS} meses.")

    azar = random.Random(semilla)
    primero, segundo, tercero, *resto = periodos
    return [
        _con_registros_rechazables(azar, primero),
        _con_un_saldo_descuadrado(azar, segundo),
        _sin_un_tipo_de_cambio(azar, tercero),
        *(FicherosPeriodo.desde(datos) for datos in resto),
    ]


def _con_registros_rechazables(azar: random.Random, datos: DatosPeriodo) -> FicherosPeriodo:
    """Controles C01 a C06 y C09: se rechaza el registro y el mes se puede publicar."""
    ficheros = FicherosPeriodo.desde(datos)
    cliente = Fila.desde(datos.clientes[0])
    cuenta = Fila.desde(_cuentas_operables(datos)[0])

    clientes_erroneos = [
        alteracion.aplicar(Fila({**cliente.valores, "id_cliente": f"CLI{numero}"}))
        for numero, alteracion in enumerate(ALTERACIONES_CLIENTE, start=90_001)
    ]
    cuentas_erroneas = [
        alteracion.aplicar(Fila({**cuenta.valores, "id_cuenta": f"CTA{numero}"}))
        for numero, alteracion in enumerate(ALTERACIONES_CUENTA, start=900_001)
    ]
    filas = {
        **ficheros.filas,
        CLIENTES: _intercalar(azar, ficheros.filas[CLIENTES], clientes_erroneos),
        CUENTAS: _intercalar(azar, ficheros.filas[CUENTAS], cuentas_erroneas),
        APUNTES: _apuntes_con_asientos_erroneos(azar, datos),
    }
    return FicherosPeriodo(datos.periodo, filas)


def _con_un_saldo_descuadrado(azar: random.Random, datos: DatosPeriodo) -> FicherosPeriodo:
    """Control C07. Un solo centimo: si se usara float, podria no detectarse."""
    ficheros = FicherosPeriodo.desde(datos)
    afectada = azar.choice(_cuentas_operables(datos)).id_cuenta
    saldos = [
        Fila.desde(saldo).con_error(
            "C07",
            "El saldo final tiene un céntimo de más",
            saldo_final=str(saldo.saldo_final + UN_CENTIMO),
        )
        if saldo.id_cuenta == afectada
        else Fila.desde(saldo)
        for saldo in datos.saldos
    ]
    return FicherosPeriodo(datos.periodo, {**ficheros.filas, SALDOS: saldos})


def _sin_un_tipo_de_cambio(azar: random.Random, datos: DatosPeriodo) -> FicherosPeriodo:
    """Control C08. Falta un tipo que algun apunte del mes necesita."""
    ficheros = FicherosPeriodo.desde(datos)
    # Ordenados porque el orden de un set no es estable entre ejecuciones.
    necesarios = sorted({(a.fecha, a.divisa) for a in datos.apuntes if a.divisa != "EUR"})
    if not necesarios:
        raise ValueError(
            f"No hay apuntes en otra divisa en {datos.periodo}: aumenta los asientos por mes."
        )
    fecha, divisa = azar.choice(necesarios)

    tipos_cambio = [
        Fila.desde(tipo)
        for tipo in datos.tipos_cambio
        if (tipo.fecha, tipo.divisa) != (fecha, divisa)
    ]
    ausencia = ErrorEsperado(
        periodo=datos.periodo,
        fichero=TIPOS_CAMBIO,
        linea=None,
        control="C08",
        clave=f"{fecha} {divisa}",
        motivo="Falta un tipo de cambio que necesitan los apuntes",
    )
    filas = {**ficheros.filas, TIPOS_CAMBIO: tipos_cambio}
    return FicherosPeriodo(datos.periodo, filas, (ausencia,))


def _apuntes_con_asientos_erroneos(azar: random.Random, datos: DatosPeriodo) -> list[Fila]:
    """Coloca cada asiento erroneo detras de uno correcto elegido al azar, con su misma fecha."""
    creadores = [
        *(partial(_con_un_campo_alterado, alteracion) for alteracion in ALTERACIONES_APUNTE),
        _con_un_apunte_repetido,
        _en_otra_divisa,
        _descuadrado_en_un_centimo,
        _con_fecha_de_otro_mes,
    ]
    correctos = [list(apuntes) for _, apuntes in groupby(datos.apuntes, lambda a: a.id_asiento)]
    operables = _cuentas_operables(datos)

    erroneos = defaultdict(list)
    for numero, crear in enumerate(creadores, start=PRIMER_ASIENTO_ERRONEO + 1):
        posicion = azar.randrange(len(correctos))
        anterior = correctos[posicion][0]
        erroneos[posicion] += crear(numero, azar.choice(operables), anterior)

    filas = []
    for posicion, asiento in enumerate(correctos):
        filas += [Fila.desde(apunte) for apunte in asiento]
        filas += erroneos[posicion]
    return filas


def _con_un_campo_alterado(
    alteracion: Alteracion, numero: int, cuenta: Cuenta, anterior: Apunte
) -> list[Fila]:
    del_cliente, del_banco = _crear_cargo(numero, cuenta, anterior)
    return [alteracion.aplicar(del_cliente), del_banco]


def _con_un_apunte_repetido(numero: int, cuenta: Cuenta, anterior: Apunte) -> list[Fila]:
    del_cliente, del_banco = _crear_cargo(numero, cuenta, anterior)
    repetido = del_cliente.con_error(
        "C03", "Identificador de apunte repetido", id_apunte=anterior.id_apunte
    )
    return [repetido, del_banco]


def _en_otra_divisa(numero: int, cuenta: Cuenta, anterior: Apunte) -> list[Fila]:
    otra = next(divisa for divisa in DIVISAS if divisa != cuenta.divisa)
    del_cliente, del_banco = _crear_cargo(numero, cuenta, anterior, divisa=otra)
    return [del_cliente.con_error("C05", "La divisa no es la de la cuenta"), del_banco]


def _descuadrado_en_un_centimo(numero: int, cuenta: Cuenta, anterior: Apunte) -> list[Fila]:
    # Se marcan los dos apuntes: el error es del asiento, no de uno de ellos.
    asiento = _crear_cargo(numero, cuenta, anterior, haber=IMPORTE + UN_CENTIMO)
    return [fila.con_error("C06", "El debe y el haber difieren en un céntimo") for fila in asiento]


def _con_fecha_de_otro_mes(numero: int, cuenta: Cuenta, anterior: Apunte) -> list[Fila]:
    vispera = anterior.fecha.replace(day=1) - timedelta(days=1)
    return [
        fila.con_error("C09", "La fecha es del mes anterior", fecha=str(vispera))
        for fila in _crear_cargo(numero, cuenta, anterior)
    ]


def _crear_cargo(
    numero: int,
    cuenta: Cuenta,
    anterior: Apunte,
    *,
    divisa: str | None = None,
    haber: Decimal = IMPORTE,
) -> list[Fila]:
    """Un cargo correcto, salvo que se fuerce otra divisa u otro haber."""
    divisa = divisa or cuenta.divisa
    concepto = "Recibo domiciliado"
    movimientos = [
        Movimiento(cuenta.id_cuenta, DEBE, IMPORTE, concepto),
        Movimiento(id_cuenta_interna(divisa), HABER, haber, concepto),
    ]
    return [Fila.desde(a) for a in crear_asiento(anterior.fecha, numero, divisa, movimientos)]


def _cuentas_operables(datos: DatosPeriodo) -> list[Cuenta]:
    return [c for c in datos.cuentas if c.tipo == "cliente" and c.estado == "activa"]


def _intercalar(azar: random.Random, filas: list[Fila], nuevas: list[Fila]) -> list[Fila]:
    resultado = list(filas)
    for fila in nuevas:
        resultado.insert(azar.randint(0, len(resultado)), fila)
    return resultado
