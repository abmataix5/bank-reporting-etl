"""Registros que intercambian los ficheros. Cada campo es una columna del CSV."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

DEBE = "D"
HABER = "H"


@dataclass(frozen=True)
class Cliente:
    id_cliente: str
    tipo: str
    pais: str
    fecha_alta: date


@dataclass(frozen=True)
class Cuenta:
    id_cuenta: str
    tipo: str
    # Vacio en las cuentas internas: son del banco, no de un cliente.
    id_cliente: str
    divisa: str
    fecha_apertura: date
    estado: str


@dataclass(frozen=True)
class Apunte:
    id_apunte: str
    id_asiento: str
    id_cuenta: str
    fecha: date
    tipo: str
    importe: Decimal
    divisa: str
    concepto: str

    @property
    def efecto(self) -> Decimal:
        """Lo que suma o resta al saldo: el haber lo aumenta y el debe lo reduce."""
        return self.importe if self.tipo == HABER else -self.importe


@dataclass(frozen=True)
class Saldo:
    id_cuenta: str
    periodo: str
    saldo_inicial: Decimal
    saldo_final: Decimal


@dataclass(frozen=True)
class TipoCambio:
    fecha: date
    divisa: str
    tipo_a_eur: Decimal


@dataclass(frozen=True)
class DatosPeriodo:
    periodo: str
    clientes: tuple[Cliente, ...]
    cuentas: tuple[Cuenta, ...]
    apuntes: tuple[Apunte, ...]
    saldos: tuple[Saldo, ...]
    tipos_cambio: tuple[TipoCambio, ...]
