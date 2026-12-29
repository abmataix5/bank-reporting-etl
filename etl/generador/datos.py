"""Crea meses de datos correctos: todo asiento cuadra y todo saldo se explica."""

import random
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from etl.generador.modelo import (
    DEBE,
    HABER,
    Apunte,
    Cliente,
    Cuenta,
    DatosPeriodo,
    Saldo,
    TipoCambio,
)

APERTURA_DEL_BANCO = date(2015, 1, 1)
# A partir de este numero, los asientos quedan reservados para los erroneos.
PRIMER_ASIENTO_ERRONEO = 90_000

PAISES = {"ES": 70, "PT": 10, "FR": 8, "DE": 6, "IT": 6}
DIVISAS = {"EUR": 85, "USD": 10, "GBP": 5}
# Valores inventados, solo del orden de magnitud habitual.
COTIZACION_DE_PARTIDA = {
    "EUR": Decimal("1.000000"),
    "USD": Decimal("0.900000"),
    "GBP": Decimal("1.150000"),
}
COMISION_TRANSFERENCIA = Decimal("1.50")


@dataclass(frozen=True)
class Parametros:
    semilla: int = 42
    primer_mes: date = date(2026, 1, 1)
    meses: int = 6
    clientes: int = 200
    asientos_por_mes: int = 1_900

    def __post_init__(self) -> None:
        if self.primer_mes.day != 1:
            raise ValueError("primer_mes debe ser el dia 1 de un mes.")
        if self.primer_mes <= APERTURA_DEL_BANCO:
            raise ValueError(f"primer_mes debe ser posterior a {APERTURA_DEL_BANCO}.")
        if self.meses < 1:
            raise ValueError("meses debe ser al menos 1.")
        if self.clientes < len(DIVISAS):
            raise ValueError(f"clientes debe ser al menos {len(DIVISAS)}, uno por divisa.")
        if not 1 <= self.asientos_por_mes < PRIMER_ASIENTO_ERRONEO:
            raise ValueError(
                f"asientos_por_mes debe estar entre 1 y {PRIMER_ASIENTO_ERRONEO - 1}."
            )


@dataclass(frozen=True)
class Operacion:
    concepto: str
    minimo: int
    maximo: int


INGRESOS = {
    "particular": Operacion("Nómina", 900, 3_500),
    "empresa": Operacion("Cobro de facturas", 500, 12_000),
}
CARGOS = {
    "particular": (
        Operacion("Compra con tarjeta", 5, 250),
        Operacion("Recibo domiciliado", 20, 300),
        Operacion("Alquiler", 500, 1_200),
    ),
    "empresa": (
        Operacion("Pago a proveedores", 200, 6_000),
        Operacion("Recibo domiciliado", 50, 900),
    ),
}
TRANSFERENCIA = Operacion("Transferencia", 10, 1_500)


@dataclass(frozen=True)
class Movimiento:
    """Una linea de un asiento antes de tener identificador y fecha."""

    id_cuenta: str
    tipo: str
    importe: Decimal
    concepto: str


def generar_periodos(parametros: Parametros) -> list[DatosPeriodo]:
    # Un generador propio, y no el global de random, para que nada externo altere la serie.
    azar = random.Random(parametros.semilla)
    clientes = _crear_clientes(azar, parametros)
    cuentas = _crear_cuentas(azar, clientes, parametros)
    saldos = _crear_saldos_de_partida(azar, cuentas)
    cotizaciones = COTIZACION_DE_PARTIDA

    periodos = []
    for primer_dia in _primeros_dias(parametros):
        periodo = f"{primer_dia:%Y-%m}"
        dias = _dias_del_mes(primer_dia)
        apuntes = _crear_apuntes(azar, dias, clientes, cuentas, saldos, parametros.asientos_por_mes)
        saldos_finales = _aplicar(apuntes, saldos)
        tipos_cambio, cotizaciones = _crear_tipos_cambio(azar, dias, cotizaciones)
        periodos.append(
            DatosPeriodo(
                periodo=periodo,
                clientes=clientes,
                cuentas=cuentas,
                apuntes=apuntes,
                saldos=tuple(
                    Saldo(id_cuenta, periodo, inicial, saldos_finales[id_cuenta])
                    for id_cuenta, inicial in saldos.items()
                ),
                tipos_cambio=tipos_cambio,
            )
        )
        saldos = saldos_finales
    return periodos


def id_cuenta_interna(divisa: str) -> str:
    return f"INT-{divisa}"


def crear_asiento(
    fecha: date, numero: int, divisa: str, movimientos: Iterable[Movimiento]
) -> list[Apunte]:
    id_asiento = f"AS-{fecha:%Y%m}-{numero:05}"
    return [
        Apunte(
            id_apunte=f"AP-{fecha:%Y%m}-{numero:05}-{orden}",
            id_asiento=id_asiento,
            id_cuenta=movimiento.id_cuenta,
            fecha=fecha,
            tipo=movimiento.tipo,
            importe=movimiento.importe,
            divisa=divisa,
            concepto=movimiento.concepto,
        )
        for orden, movimiento in enumerate(movimientos, start=1)
    ]


def _crear_clientes(azar: random.Random, parametros: Parametros) -> tuple[Cliente, ...]:
    vispera = parametros.primer_mes - timedelta(days=1)
    return tuple(
        Cliente(
            id_cliente=f"CLI{numero:05}",
            tipo=azar.choices(("particular", "empresa"), weights=(80, 20))[0],
            pais=_elegir_por_peso(azar, PAISES),
            fecha_alta=_fecha_entre(azar, APERTURA_DEL_BANCO, vispera),
        )
        for numero in range(1, parametros.clientes + 1)
    )


def _crear_cuentas(
    azar: random.Random, clientes: Iterable[Cliente], parametros: Parametros
) -> tuple[Cuenta, ...]:
    cuentas = [
        Cuenta(id_cuenta_interna(divisa), "interna", "", divisa, APERTURA_DEL_BANCO, "activa")
        for divisa in DIVISAS
    ]
    # Los primeros clientes se reparten las divisas para que ninguna quede sin cuentas.
    divisas_aseguradas = iter(DIVISAS)
    vispera = parametros.primer_mes - timedelta(days=1)

    for cliente in clientes:
        divisa = next(divisas_aseguradas, None) or _elegir_por_peso(azar, DIVISAS)
        divisas_y_estados = [(divisa, "activa")]
        if azar.random() < 0.5:
            # Solo se cierran segundas cuentas: todo cliente conserva una activa.
            estado = "cerrada" if azar.random() < 0.2 else "activa"
            divisas_y_estados.append((_elegir_por_peso(azar, DIVISAS), estado))

        for divisa, estado in divisas_y_estados:
            cuentas.append(
                Cuenta(
                    id_cuenta=f"CTA{len(cuentas) - len(DIVISAS) + 1:06}",
                    tipo="cliente",
                    id_cliente=cliente.id_cliente,
                    divisa=divisa,
                    fecha_apertura=_fecha_entre(azar, cliente.fecha_alta, vispera),
                    estado=estado,
                )
            )
    return tuple(cuentas)


def _crear_saldos_de_partida(
    azar: random.Random, cuentas: Iterable[Cuenta]
) -> dict[str, Decimal]:
    """La cuenta interna de cada divisa parte con lo contrario de lo que suman sus clientes."""
    saldos = {}
    for cuenta in cuentas:
        if cuenta.tipo == "interna":
            saldos[cuenta.id_cuenta] = Decimal("0.00")
            continue
        activa = cuenta.estado == "activa"
        saldo = _importe_entre(azar, 200, 20_000) if activa else Decimal("0.00")
        saldos[cuenta.id_cuenta] = saldo
        saldos[id_cuenta_interna(cuenta.divisa)] -= saldo
    return saldos


def _crear_apuntes(
    azar: random.Random,
    dias: list[date],
    clientes: Iterable[Cliente],
    cuentas: Iterable[Cuenta],
    saldos: Mapping[str, Decimal],
    cantidad: int,
) -> tuple[Apunte, ...]:
    tipos_de_cliente = {cliente.id_cliente: cliente.tipo for cliente in clientes}
    operables = [c for c in cuentas if c.tipo == "cliente" and c.estado == "activa"]
    cuentas_por_divisa = defaultdict(list)
    for cuenta in operables:
        cuentas_por_divisa[cuenta.divisa].append(cuenta)

    disponible = dict(saldos)
    apuntes = []
    # En orden de fecha, para que el saldo disponible sea el real en cada momento.
    fechas = sorted(azar.choices(dias, k=cantidad))
    for numero, fecha in enumerate(fechas, start=1):
        cuenta = azar.choice(operables)
        movimientos = _crear_movimientos(
            azar,
            cuenta,
            tipos_de_cliente[cuenta.id_cliente],
            [otra for otra in cuentas_por_divisa[cuenta.divisa] if otra != cuenta],
            disponible[cuenta.id_cuenta],
        )
        asiento = crear_asiento(fecha, numero, cuenta.divisa, movimientos)
        disponible = _aplicar(asiento, disponible)
        apuntes += asiento
    return tuple(apuntes)


def _crear_movimientos(
    azar: random.Random,
    cuenta: Cuenta,
    tipo_cliente: str,
    beneficiarias: list[Cuenta],
    disponible: Decimal,
) -> list[Movimiento]:
    # Pesos ajustados para que los saldos ni se disparen ni se agoten con los meses.
    clase = azar.choices(("ingreso", "cargo", "transferencia"), weights=(10, 68, 22))[0]

    salida = []
    if clase == "transferencia" and beneficiarias:
        importe = _importe_de(azar, TRANSFERENCIA)
        salida = _transferencia(cuenta, azar.choice(beneficiarias), importe)
    elif clase == "cargo":
        operacion = azar.choice(CARGOS[tipo_cliente])
        salida = _cargo(cuenta, _importe_de(azar, operacion), operacion.concepto)

    # El primer movimiento de una salida es lo que paga el cliente, comision incluida.
    if salida and salida[0].importe <= disponible:
        return salida
    # Si no hay saldo se registra un ingreso: el banco ficticio no permite descubiertos.
    operacion = INGRESOS[tipo_cliente]
    return _ingreso(cuenta, _importe_de(azar, operacion), operacion.concepto)


def _ingreso(cuenta: Cuenta, importe: Decimal, concepto: str) -> list[Movimiento]:
    return [
        Movimiento(id_cuenta_interna(cuenta.divisa), DEBE, importe, concepto),
        Movimiento(cuenta.id_cuenta, HABER, importe, concepto),
    ]


def _cargo(cuenta: Cuenta, importe: Decimal, concepto: str) -> list[Movimiento]:
    return [
        Movimiento(cuenta.id_cuenta, DEBE, importe, concepto),
        Movimiento(id_cuenta_interna(cuenta.divisa), HABER, importe, concepto),
    ]


def _transferencia(origen: Cuenta, destino: Cuenta, importe: Decimal) -> list[Movimiento]:
    """El ordenante paga importe y comision; el banco se queda la comision."""
    concepto = TRANSFERENCIA.concepto
    return [
        Movimiento(origen.id_cuenta, DEBE, importe + COMISION_TRANSFERENCIA, concepto),
        Movimiento(destino.id_cuenta, HABER, importe, concepto),
        Movimiento(
            id_cuenta_interna(origen.divisa),
            HABER,
            COMISION_TRANSFERENCIA,
            "Comisión de transferencia",
        ),
    ]


def _aplicar(apuntes: Iterable[Apunte], saldos: Mapping[str, Decimal]) -> dict[str, Decimal]:
    resultado = dict(saldos)
    for apunte in apuntes:
        resultado[apunte.id_cuenta] += apunte.efecto
    return resultado


def _crear_tipos_cambio(
    azar: random.Random, dias: list[date], cotizaciones: Mapping[str, Decimal]
) -> tuple[tuple[TipoCambio, ...], dict[str, Decimal]]:
    """Un tipo por divisa y dia natural, incluido el euro, para no tratarlo como excepcion."""
    actuales = dict(cotizaciones)
    tipos = []
    for dia in dias:
        for divisa in DIVISAS:
            if divisa != "EUR":
                # Variacion diaria maxima del 0,5 %.
                variacion = Decimal(azar.randint(-5_000, 5_000)).scaleb(-6)
                actuales[divisa] = (actuales[divisa] * (1 + variacion)).quantize(
                    Decimal("0.000001")
                )
            tipos.append(TipoCambio(dia, divisa, actuales[divisa]))
    return tuple(tipos), actuales


def _primeros_dias(parametros: Parametros) -> list[date]:
    inicio = parametros.primer_mes.year * 12 + parametros.primer_mes.month - 1
    return [date(mes // 12, mes % 12 + 1, 1) for mes in range(inicio, inicio + parametros.meses)]


def _dias_del_mes(primer_dia: date) -> list[date]:
    dias = (primer_dia + timedelta(days=desplazamiento) for desplazamiento in range(31))
    return [dia for dia in dias if dia.month == primer_dia.month]


def _fecha_entre(azar: random.Random, desde: date, hasta: date) -> date:
    return desde + timedelta(days=azar.randint(0, (hasta - desde).days))


def _elegir_por_peso(azar: random.Random, pesos: Mapping[str, int]) -> str:
    return azar.choices(list(pesos), weights=list(pesos.values()))[0]


def _importe_de(azar: random.Random, operacion: Operacion) -> Decimal:
    return _importe_entre(azar, operacion.minimo, operacion.maximo)


def _importe_entre(azar: random.Random, minimo: int, maximo: int) -> Decimal:
    # Se sortean centimos enteros para no pasar nunca por float.
    return Decimal(azar.randint(minimo * 100, maximo * 100)).scaleb(-2)
