"""Pasa los datos a filas de texto y las escribe como CSV."""

import csv
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from decimal import Decimal
from pathlib import Path
from typing import Any

from etl.generador.modelo import Apunte, Cliente, Cuenta, DatosPeriodo, Saldo, TipoCambio

CLIENTES = "clientes.csv"
CUENTAS = "cuentas.csv"
APUNTES = "apuntes.csv"
SALDOS = "saldos.csv"
TIPOS_CAMBIO = "tipos_cambio.csv"
ERRORES_ESPERADOS = "errores_esperados.json"

REGISTROS = {
    CLIENTES: Cliente,
    CUENTAS: Cuenta,
    APUNTES: Apunte,
    SALDOS: Saldo,
    TIPOS_CAMBIO: TipoCambio,
}
# La linea 1 de cada CSV es la cabecera.
PRIMERA_LINEA_DE_DATOS = 2


@dataclass(frozen=True)
class ErrorEsperado:
    periodo: str
    fichero: str
    # Sin linea cuando el error es que falta un registro.
    linea: int | None
    control: str
    clave: str
    motivo: str


@dataclass(frozen=True)
class Fila:
    """Una linea de un CSV y, si se ha estropeado a proposito, que control la detecta."""

    valores: dict[str, str]
    control: str | None = None
    motivo: str = ""

    @classmethod
    def desde(cls, registro: Any) -> "Fila":
        return cls({c.name: _a_texto(getattr(registro, c.name)) for c in fields(registro)})

    def con_error(self, control: str, motivo: str, **cambios: str) -> "Fila":
        return Fila({**self.valores, **cambios}, control, motivo)

    @property
    def clave(self) -> str:
        """El identificador del registro, que siempre es la primera columna."""
        return next(iter(self.valores.values()))


@dataclass(frozen=True)
class FicherosPeriodo:
    periodo: str
    filas: dict[str, list[Fila]]
    ausencias: tuple[ErrorEsperado, ...] = ()

    @classmethod
    def desde(cls, datos: DatosPeriodo) -> "FicherosPeriodo":
        registros = {
            CLIENTES: datos.clientes,
            CUENTAS: datos.cuentas,
            APUNTES: datos.apuntes,
            SALDOS: datos.saldos,
            TIPOS_CAMBIO: datos.tipos_cambio,
        }
        return cls(
            datos.periodo,
            {nombre: [Fila.desde(r) for r in lista] for nombre, lista in registros.items()},
        )

    def errores_esperados(self) -> list[ErrorEsperado]:
        # La linea se calcula aqui, cuando ya no se van a insertar mas filas.
        en_filas = [
            ErrorEsperado(self.periodo, nombre, linea, fila.control, fila.clave, fila.motivo)
            for nombre, filas in self.filas.items()
            for linea, fila in enumerate(filas, start=PRIMERA_LINEA_DE_DATOS)
            if fila.control
        ]
        return [*en_filas, *self.ausencias]


def escribir(destino: Path, periodos: Sequence[FicherosPeriodo], *, con_errores: bool) -> None:
    rutas = {destino / p.periodo / nombre: p.filas[nombre] for p in periodos for nombre in p.filas}
    ruta_errores = destino / ERRORES_ESPERADOS
    _impedir_mezcla(destino, {*rutas, *([ruta_errores] if con_errores else [])})

    for ruta, filas in rutas.items():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        _escribir_csv(ruta, filas)
    if con_errores:
        errores = [asdict(error) for p in periodos for error in p.errores_esperados()]
        texto = json.dumps(errores, ensure_ascii=False, indent=2) + "\n"
        ruta_errores.write_text(texto, encoding="utf-8", newline="\n")


def _impedir_mezcla(destino: Path, rutas_nuevas: set[Path]) -> None:
    """Los restos de una generacion anterior parecerian parte de la nueva."""
    existentes = {ruta for patron in ("*.csv", "*.json") for ruta in destino.rglob(patron)}
    sobrantes = sorted(str(ruta.relative_to(destino)) for ruta in existentes - rutas_nuevas)
    if sobrantes:
        raise ValueError(
            f"{destino} contiene {len(sobrantes)} ficheros de otra generacion, "
            f"como {sobrantes[0]}. Borralos o elige otro destino."
        )


def _escribir_csv(ruta: Path, filas: Sequence[Fila]) -> None:
    columnas = [campo.name for campo in fields(REGISTROS[ruta.name])]
    # Codificacion y salto de linea fijos: el fichero es identico en cualquier sistema.
    with ruta.open("w", encoding="utf-8", newline="") as fichero:
        escritor = csv.DictWriter(fichero, columnas, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(fila.valores for fila in filas)


def _a_texto(valor: Any) -> str:
    # str() podria escribir un Decimal en notacion cientifica.
    return format(valor, "f") if isinstance(valor, Decimal) else str(valor)
