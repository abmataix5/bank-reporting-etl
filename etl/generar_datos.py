"""Genera los CSV ficticios: python -m etl.generar_datos --help"""

import argparse
import sys
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from etl.generador.datos import Parametros, generar_periodos
from etl.generador.errores import introducir_errores
from etl.generador.ficheros import FicherosPeriodo, escribir

CARPETA_DATOS = Path(__file__).resolve().parent.parent / "data"


def main(argumentos: Sequence[str] | None = None) -> int:
    opciones = _leer_opciones(argumentos)
    nombre = "con_errores" if opciones.con_errores else "correctos"
    destino = opciones.destino or CARPETA_DATOS / nombre
    try:
        periodos = _generar(opciones)
        escribir(destino, periodos, con_errores=opciones.con_errores)
    except (ValueError, OSError) as error:
        print(f"No se han podido generar los datos: {error}", file=sys.stderr)
        return 1

    _mostrar_resumen(destino, periodos)
    return 0


def _leer_opciones(argumentos: Sequence[str] | None) -> argparse.Namespace:
    # Los valores por defecto viven en Parametros, para no repetirlos.
    defecto = Parametros()
    lector = argparse.ArgumentParser(description="Genera los ficheros ficticios de cada mes.")
    lector.add_argument("--con-errores", action="store_true", help="introduce errores a proposito")
    lector.add_argument("--semilla", type=int, default=defecto.semilla)
    lector.add_argument(
        "--desde", type=_mes, default=defecto.primer_mes, metavar="AAAA-MM", help="primer mes"
    )
    lector.add_argument("--meses", type=int, default=defecto.meses)
    lector.add_argument("--clientes", type=int, default=defecto.clientes)
    lector.add_argument("--asientos", type=int, default=defecto.asientos_por_mes, help="por mes")
    lector.add_argument("--destino", type=Path, help="por defecto, una carpeta dentro de data/")
    return lector.parse_args(argumentos)


def _mes(texto: str) -> date:
    try:
        return datetime.strptime(texto, "%Y-%m").date()
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"'{texto}' no tiene el formato AAAA-MM") from error


def _generar(opciones: argparse.Namespace) -> list[FicherosPeriodo]:
    datos = generar_periodos(
        Parametros(
            semilla=opciones.semilla,
            primer_mes=opciones.desde,
            meses=opciones.meses,
            clientes=opciones.clientes,
            asientos_por_mes=opciones.asientos,
        )
    )
    if opciones.con_errores:
        return introducir_errores(datos, opciones.semilla)
    return [FicherosPeriodo.desde(periodo) for periodo in datos]


def _mostrar_resumen(destino: Path, periodos: Sequence[FicherosPeriodo]) -> None:
    print(f"Datos generados en {destino}")
    for periodo in periodos:
        filas = sum(len(filas) for filas in periodo.filas.values())
        controles = sorted({error.control for error in periodo.errores_esperados()})
        print(f"  {periodo.periodo}: {filas} filas, errores: {', '.join(controles) or 'ninguno'}")


if __name__ == "__main__":
    sys.exit(main())
