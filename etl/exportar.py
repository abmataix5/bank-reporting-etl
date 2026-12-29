"""Exporta las vistas de reporting a CSV: python -m etl.exportar"""

import argparse
import csv
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import oracledb

from etl.conexion import ErrorConfiguracion, abrir_conexion, leer_configuracion

CARPETA_INFORMES = Path(__file__).resolve().parent.parent / "data" / "informes"

# Cada vista con su orden, para que los mismos datos den siempre el mismo fichero.
INFORMES = {
    "v_rep_saldos_mes": "periodo, id_cuenta",
    "v_rep_movimientos_mes": "periodo, pais, tipo_cliente, divisa, concepto",
    "v_rep_calidad": "periodo",
    "v_rep_controles": "periodo, control",
    "v_rep_incidencias": "periodo, fichero, linea, control, clave",
}

ESQUEMA_RECIEN_CAMBIADO = 1466  # ORA-01466
INTENTOS = 20
ESPERA_SEGUNDOS = 0.5


def exportar_informes(conexion: oracledb.Connection, destino: Path) -> dict[str, int]:
    """Escribe un CSV por vista y devuelve cuantas filas tiene cada uno."""
    destino.mkdir(parents=True, exist_ok=True)
    for _ in range(INTENTOS - 1):
        try:
            return _exportar_en_un_instante(conexion, destino)
        except oracledb.DatabaseError as error:
            # Durante un momento, Oracle no permite leer en modo "read only" una tabla recien
            # creada. Cualquier otro error no se arregla esperando.
            if error.args[0].code != ESQUEMA_RECIEN_CAMBIADO:
                raise
            time.sleep(ESPERA_SEGUNDOS)
    return _exportar_en_un_instante(conexion, destino)


def _exportar_en_un_instante(conexion: oracledb.Connection, destino: Path) -> dict[str, int]:
    conexion.rollback()
    filas = {}
    with conexion.cursor() as cursor:
        # Todas las vistas se leen como estaban en este instante: si terminara una carga
        # entre medias, los ficheros no serian coherentes entre si.
        cursor.execute("set transaction read only")
        try:
            for vista, orden in INFORMES.items():
                # Nombres fijos de este modulo: no hay ningun valor que enlazar.
                cursor.execute(f"select * from {vista} order by {orden}")
                filas[f"{vista}.csv"] = _escribir_csv(destino / f"{vista}.csv", cursor)
        finally:
            conexion.rollback()
    return filas


def _escribir_csv(ruta: Path, cursor: oracledb.Cursor) -> int:
    columnas = [columna.name.lower() for columna in cursor.description]
    decimales = [columna.scale for columna in cursor.description]
    cantidad = 0
    with ruta.open("w", encoding="utf-8", newline="") as fichero:
        escritor = csv.writer(fichero, lineterminator="\n")
        escritor.writerow(columnas)
        for fila in cursor:
            escritor.writerow(map(_a_texto, fila, decimales))
            cantidad += 1
    return cantidad


def _a_texto(valor: Any, decimales: int | None) -> Any:
    if isinstance(valor, Decimal):
        # Oracle no guarda los ceros finales: 200.00 vuelve como 200.
        return f"{valor:.{decimales}f}"
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    return valor


def main(argumentos: Sequence[str] | None = None) -> int:
    lector = argparse.ArgumentParser(description="Exporta los informes a CSV.")
    lector.add_argument("--destino", type=Path, default=CARPETA_INFORMES)
    opciones = lector.parse_args(argumentos)
    try:
        with abrir_conexion(leer_configuracion()) as conexion:
            filas = exportar_informes(conexion, opciones.destino)
    except (ErrorConfiguracion, OSError, oracledb.Error) as error:
        print(f"No se han podido exportar los informes: {error}", file=sys.stderr)
        return 1

    print(f"Informes exportados en {opciones.destino}")
    for nombre, cantidad in filas.items():
        print(f"  {nombre}: {cantidad} filas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
