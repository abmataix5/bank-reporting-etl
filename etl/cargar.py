"""Carga los ficheros de un mes: python -m etl.cargar data/correctos/2026-01"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import oracledb

from etl.carga import ResultadoCarga, cargar_periodo
from etl.conexion import ErrorConfiguracion, abrir_conexion, leer_configuracion

# Distinto del 1 de los fallos: un planificador puede avisar de que hay algo que revisar.
SALIDA_NO_PUBLICADA = 3


def main(argumentos: Sequence[str] | None = None) -> int:
    lector = argparse.ArgumentParser(description="Carga los ficheros de un mes en Oracle.")
    lector.add_argument("carpeta", type=Path, help="carpeta del mes, por ejemplo 2026-01")
    opciones = lector.parse_args(argumentos)
    try:
        with abrir_conexion(leer_configuracion()) as conexion:
            resultado = cargar_periodo(conexion, opciones.carpeta)
    except (ErrorConfiguracion, ValueError, OSError, oracledb.Error) as error:
        print(f"La carga ha fallado: {error}", file=sys.stderr)
        return 1

    return informar(resultado)


def informar(resultado: ResultadoCarga) -> int:
    print(f"Carga {resultado.id_carga} de {resultado.periodo} completada")
    for fichero, filas in resultado.filas_por_fichero.items():
        print(f"  {fichero}: {filas} filas")
    print(f"Al modelo: {resultado.filas_cargadas}. Rechazadas: {resultado.filas_rechazadas}")
    if not resultado.publicada:
        print(
            "Mes NO publicado: no cuadra. El detalle esta en la vista v_rep_incidencias.",
            file=sys.stderr,
        )
        return SALIDA_NO_PUBLICADA
    print("Mes publicado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
