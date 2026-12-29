"""Crea las tablas a partir de los scripts numerados de db/."""

from pathlib import Path

import oracledb

CARPETA_SQL = Path(__file__).resolve().parent.parent / "db"


def crear_tablas(conexion: oracledb.Connection) -> list[str]:
    """Ejecuta los scripts en orden. Se puede repetir: lo que ya existe no se toca."""
    guiones = sorted(CARPETA_SQL.glob("*.sql"))
    with conexion.cursor() as cursor:
        for guion in guiones:
            for sentencia in leer_sentencias(guion):
                cursor.execute(sentencia)
    return [guion.name for guion in guiones]


def leer_sentencias(guion: Path) -> list[str]:
    """Separa por lineas con solo "/": el ";" no sirve, porque tambien aparece dentro de PL/SQL."""
    sentencias = []
    pendientes: list[str] = []
    for linea in guion.read_text(encoding="utf-8").splitlines():
        if linea.strip() == "/":
            sentencias.append("\n".join(pendientes).strip())
            pendientes = []
        else:
            pendientes.append(linea)

    if any(linea.strip() for linea in pendientes):
        raise ValueError(f"{guion.name}: la ultima sentencia no termina en una linea con '/'.")
    return sentencias
