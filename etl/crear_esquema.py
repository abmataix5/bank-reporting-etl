"""Crea tablas, vistas y paquetes: python -m etl.crear_esquema"""

import sys

import oracledb

from etl.conexion import ErrorConfiguracion, abrir_conexion, leer_configuracion
from etl.esquema import crear_esquema


def main() -> int:
    try:
        with abrir_conexion(leer_configuracion()) as conexion:
            guiones = crear_esquema(conexion)
    except (ErrorConfiguracion, ValueError, oracledb.Error) as error:
        print(f"No se ha podido crear el esquema: {error}", file=sys.stderr)
        return 1

    print(f"Esquema listo. Scripts ejecutados: {', '.join(guiones)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
