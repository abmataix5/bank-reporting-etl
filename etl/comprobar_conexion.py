"""Comprueba que se puede entrar en Oracle: python -m etl.comprobar_conexion"""

import sys

import oracledb

from etl.conexion import ErrorConfiguracion, abrir_conexion, leer_configuracion


def main() -> int:
    try:
        with abrir_conexion(leer_configuracion()) as conexion:
            print(f"Conexion correcta. Usuario: {conexion.username}. Oracle {conexion.version}")
    except (ErrorConfiguracion, oracledb.Error) as error:
        print(f"No se ha podido conectar: {error}", file=sys.stderr)
        # Codigo distinto de cero para que otros programas detecten el fallo.
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
