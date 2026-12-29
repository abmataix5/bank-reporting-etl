"""Crea tablas, vistas y paquetes a partir de los scripts numerados de db/."""

from pathlib import Path

import oracledb

CARPETA_SQL = Path(__file__).resolve().parent.parent / "db"


def crear_esquema(conexion: oracledb.Connection) -> list[str]:
    """Ejecuta los scripts en orden. Se puede repetir: conserva las tablas y sus datos."""
    guiones = sorted(CARPETA_SQL.glob("*.sql"))
    with conexion.cursor() as cursor:
        for guion in guiones:
            for sentencia in leer_sentencias(guion):
                cursor.execute(sentencia)
        _comprobar_compilacion(cursor)
    conexion.commit()
    return [guion.name for guion in guiones]


def _comprobar_compilacion(cursor: oracledb.Cursor) -> None:
    """Oracle crea los paquetes con errores sin quejarse: solo fallarian al usarlos."""
    cursor.execute(
        """select name || ', linea ' || line || ': ' || text
             from user_errors where attribute = 'ERROR' order by name, sequence"""
    )
    errores = [error for (error,) in cursor]
    if errores:
        raise ValueError("Hay codigo PL/SQL que no compila. " + " ".join(errores))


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
