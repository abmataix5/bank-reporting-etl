"""Aplica los nueve controles a los CSV de una carpeta, sin usar el generador.

Es deliberadamente independiente: si compartiera codigo con el generador, un mismo
error en los dos pasaria desapercibido.
"""

import csv
import re
from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

OPCIONALES = {"cuentas.csv": {"id_cliente"}}
FECHAS = {
    "clientes.csv": "fecha_alta",
    "cuentas.csv": "fecha_apertura",
    "apuntes.csv": "fecha",
    "tipos_cambio.csv": "fecha",
}
FORMATO_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
FORMATO_IMPORTE = re.compile(r"\d+\.\d{2}")


class Hallazgo(NamedTuple):
    periodo: str
    fichero: str
    linea: int | None
    control: str
    clave: str


def comprobar_carpeta(carpeta: Path) -> list[Hallazgo]:
    hallazgos = []
    for carpeta_periodo in sorted(ruta for ruta in carpeta.iterdir() if ruta.is_dir()):
        hallazgos += _ComprobadorPeriodo(carpeta_periodo).comprobar()
    return hallazgos


class _ComprobadorPeriodo:
    def __init__(self, carpeta: Path):
        self.periodo = carpeta.name
        self.hallazgos: list[Hallazgo] = []
        self.clientes = self._leer(carpeta / "clientes.csv")
        self.cuentas = self._leer(carpeta / "cuentas.csv")
        self.apuntes = self._leer(carpeta / "apuntes.csv")
        self.saldos = self._leer(carpeta / "saldos.csv")
        self.tipos_cambio = self._leer(carpeta / "tipos_cambio.csv")

    def comprobar(self) -> list[Hallazgo]:
        clientes = self._filtrar_formato("clientes.csv", self.clientes)
        cuentas = self._cuentas_validas(clientes)
        apuntes = self._asientos_validos(self._apuntes_validos(cuentas))
        self._comprobar_saldos(apuntes)
        self._comprobar_tipos_cambio(apuntes)
        return self.hallazgos

    @staticmethod
    def _leer(ruta: Path) -> list[tuple[int, dict[str, str]]]:
        with ruta.open(encoding="utf-8", newline="") as fichero:
            # La linea 1 es la cabecera.
            return list(enumerate(csv.DictReader(fichero), start=2))

    def _anotar(self, fichero: str, linea: int | None, control: str, clave: str) -> None:
        self.hallazgos.append(Hallazgo(self.periodo, fichero, linea, control, clave))

    def _filtrar_formato(self, fichero, filas):
        validas = []
        for linea, fila in filas:
            clave = next(iter(fila.values()))
            if self._falta_un_campo(fichero, fila):
                self._anotar(fichero, linea, "C01", clave)
            elif not self._formato_valido(fichero, fila):
                self._anotar(fichero, linea, "C02", clave)
            else:
                validas.append((linea, fila))
        return validas

    @staticmethod
    def _falta_un_campo(fichero, fila) -> bool:
        opcionales = OPCIONALES.get(fichero, set()) if fila.get("tipo") == "interna" else set()
        return any(not valor for campo, valor in fila.items() if campo not in opcionales)

    @staticmethod
    def _formato_valido(fichero, fila) -> bool:
        if not _es_fecha(fila[FECHAS[fichero]]):
            return False
        if fichero != "apuntes.csv":
            return True
        return bool(FORMATO_IMPORTE.fullmatch(fila["importe"])) and Decimal(fila["importe"]) > 0

    def _cuentas_validas(self, clientes):
        ids_clientes = {fila["id_cliente"] for _, fila in clientes}
        validas = {}
        for linea, fila in self._filtrar_formato("cuentas.csv", self.cuentas):
            if fila["tipo"] == "cliente" and fila["id_cliente"] not in ids_clientes:
                self._anotar("cuentas.csv", linea, "C04", fila["id_cuenta"])
            else:
                validas[fila["id_cuenta"]] = fila
        return validas

    def _apuntes_validos(self, cuentas):
        vistos = set()
        validos = []
        for linea, fila in self._filtrar_formato("apuntes.csv", self.apuntes):
            control = None
            if fila["id_apunte"] in vistos:
                control = "C03"
            elif fila["id_cuenta"] not in cuentas:
                control = "C04"
            elif fila["divisa"] != cuentas[fila["id_cuenta"]]["divisa"]:
                control = "C05"
            elif not fila["fecha"].startswith(self.periodo):
                control = "C09"
            vistos.add(fila["id_apunte"])

            if control:
                self._anotar("apuntes.csv", linea, control, fila["id_apunte"])
            else:
                validos.append((linea, fila))
        return validos

    def _asientos_validos(self, apuntes):
        """Un asiento con algun apunte rechazado cae entero y ya no se cuadra."""
        lineas_validas = {linea for linea, _ in apuntes}
        asientos = defaultdict(list)
        for linea, fila in self.apuntes:
            asientos[fila["id_asiento"]].append((linea, fila))

        validos = []
        for filas in asientos.values():
            if any(linea not in lineas_validas for linea, _ in filas):
                continue
            if sum(_efecto(fila) for _, fila in filas) != 0:
                for linea, fila in filas:
                    self._anotar("apuntes.csv", linea, "C06", fila["id_apunte"])
                continue
            validos += [fila for _, fila in filas]
        return validos

    def _comprobar_saldos(self, apuntes) -> None:
        movimientos = defaultdict(Decimal)
        for fila in apuntes:
            movimientos[fila["id_cuenta"]] += _efecto(fila)

        for linea, fila in self.saldos:
            esperado = Decimal(fila["saldo_inicial"]) + movimientos[fila["id_cuenta"]]
            if esperado != Decimal(fila["saldo_final"]):
                self._anotar("saldos.csv", linea, "C07", fila["id_cuenta"])

    def _comprobar_tipos_cambio(self, apuntes) -> None:
        disponibles = {(fila["fecha"], fila["divisa"]) for _, fila in self.tipos_cambio}
        necesarios = {(fila["fecha"], fila["divisa"]) for fila in apuntes}
        # Los saldos se convierten con el tipo del ultimo dia del mes.
        ano, mes = map(int, self.periodo.split("-"))
        cierre = f"{self.periodo}-{monthrange(ano, mes)[1]}"
        necesarios |= {(cierre, fila["divisa"]) for _, fila in self.cuentas if fila["divisa"]}
        for fecha, divisa in sorted(necesarios - disponibles):
            self._anotar("tipos_cambio.csv", None, "C08", f"{fecha} {divisa}")


def _es_fecha(texto: str) -> bool:
    if not FORMATO_FECHA.fullmatch(texto):
        return False
    try:
        date.fromisoformat(texto)
    except ValueError:
        return False
    return True


def _efecto(apunte: dict[str, str]) -> Decimal:
    importe = Decimal(apunte["importe"])
    return importe if apunte["tipo"] == "H" else -importe
