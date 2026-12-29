"""Crea las tablas del proyecto: python -m etl.crear_tablas"""

import sys

import oracledb

from etl.conexion import ErrorConfiguracion, abrir_conexion, leer_configuracion
from etl.esquema import crear_tablas


def main() -> int:
    try:
        with abrir_conexion(leer_configuracion()) as conexion:
            guiones = crear_tablas(conexion)
    except (ErrorConfiguracion, ValueError, oracledb.Error) as error:
        print(f"No se han podido crear las tablas: {error}", file=sys.stderr)
        return 1

    print(f"Tablas listas. Scripts ejecutados: {', '.join(guiones)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
