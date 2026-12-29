"""Copia los CSV en las tablas de staging, tal cual llegan."""

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

import oracledb

# Enviar las filas por lotes evita un viaje a la base de datos por cada una.
FILAS_POR_LOTE = 1_000


class ErrorFichero(ValueError):
    """El fichero no tiene la estructura acordada y no se puede interpretar."""


@dataclass(frozen=True)
class Destino:
    tabla: str
    columnas: tuple[str, ...]

    @property
    def insercion(self) -> str:
        # Se componen nombres fijos de este modulo; los valores van siempre enlazados.
        columnas = ("id_carga", "linea", *self.columnas)
        variables = ", ".join(f":{columna}" for columna in columnas)
        return f"insert into {self.tabla} ({', '.join(columnas)}) values ({variables})"


DESTINOS = {
    "clientes.csv": Destino("stg_clientes", ("id_cliente", "tipo", "pais", "fecha_alta")),
    "cuentas.csv": Destino(
        "stg_cuentas", ("id_cuenta", "tipo", "id_cliente", "divisa", "fecha_apertura", "estado")
    ),
    "apuntes.csv": Destino(
        "stg_apuntes",
        (
            "id_apunte",
            "id_asiento",
            "id_cuenta",
            "fecha",
            "tipo",
            "importe",
            "divisa",
            "concepto",
        ),
    ),
    "saldos.csv": Destino("stg_saldos", ("id_cuenta", "periodo", "saldo_inicial", "saldo_final")),
    "tipos_cambio.csv": Destino("stg_tipos_cambio", ("fecha", "divisa", "tipo_a_eur")),
}


def cargar_staging(
    conexion: oracledb.Connection, id_carga: int, carpeta: Path
) -> dict[str, int]:
    """Devuelve las filas cargadas de cada fichero. No confirma: decide quien la llama."""
    return {
        nombre: _cargar_fichero(conexion, id_carga, carpeta / nombre, destino)
        for nombre, destino in DESTINOS.items()
    }


def _cargar_fichero(
    conexion: oracledb.Connection, id_carga: int, ruta: Path, destino: Destino
) -> int:
    cargadas = 0
    with conexion.cursor() as cursor:
        filas = _leer_filas(ruta, destino.columnas)
        for lote in batched(filas, FILAS_POR_LOTE):
            cursor.executemany(destino.insercion, [(id_carga, *fila) for fila in lote])
            cargadas += cursor.rowcount
    return cargadas


def _leer_filas(ruta: Path, columnas: tuple[str, ...]) -> Iterator[tuple[int | str, ...]]:
    """Entrega cada fila con su numero de linea, sin leer el fichero entero en memoria."""
    try:
        with ruta.open(encoding="utf-8", newline="") as fichero:
            lector = csv.reader(fichero)
            cabecera = tuple(next(lector, ()))
            if cabecera != columnas:
                raise ErrorFichero(
                    f"{ruta.name}: la cabecera debe ser {','.join(columnas)} "
                    f"y es {','.join(cabecera) or 'vacia'}."
                )
            for valores in lector:
                if len(valores) != len(columnas):
                    raise ErrorFichero(
                        f"{ruta.name}, linea {lector.line_num}: tiene {len(valores)} campos "
                        f"y se esperaban {len(columnas)}."
                    )
                yield lector.line_num, *valores
    except UnicodeDecodeError as error:
        raise ErrorFichero(f"{ruta.name}: no esta codificado en UTF-8.") from error
    except csv.Error as error:
        raise ErrorFichero(f"{ruta.name}: no es un CSV valido ({error}).") from error
