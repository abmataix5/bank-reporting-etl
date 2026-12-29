"""Carga de un periodo: una sola transaccion y un registro de como ha terminado."""

import re
from dataclasses import dataclass
from pathlib import Path

import oracledb

from etl.staging import cargar_staging

FORMATO_PERIODO = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
LONGITUD_MENSAJE = 1_000


@dataclass(frozen=True)
class ResultadoCarga:
    id_carga: int
    periodo: str
    filas_por_fichero: dict[str, int]

    @property
    def filas_leidas(self) -> int:
        return sum(self.filas_por_fichero.values())


def cargar_periodo(conexion: oracledb.Connection, carpeta: Path) -> ResultadoCarga:
    periodo = _leer_periodo(carpeta)
    id_carga = _abrir_carga(conexion, periodo)
    try:
        resultado = ResultadoCarga(id_carga, periodo, cargar_staging(conexion, id_carga, carpeta))
        _completar_carga(conexion, resultado)
    except Exception as error:
        conexion.rollback()
        _marcar_fallida(conexion, id_carga, error)
        raise
    return resultado


def _leer_periodo(carpeta: Path) -> str:
    # resolve() para admitir rutas como "." cuando ya se esta dentro de la carpeta.
    periodo = carpeta.resolve().name
    if not FORMATO_PERIODO.fullmatch(periodo):
        raise ValueError(f"La carpeta debe llamarse como el periodo, AAAA-MM, y es '{periodo}'.")
    return periodo


def _abrir_carga(conexion: oracledb.Connection, periodo: str) -> int:
    with conexion.cursor() as cursor:
        id_carga = cursor.var(int)
        cursor.execute(
            "insert into etl_cargas (periodo) values (:periodo) returning id_carga into :id_carga",
            periodo=periodo,
            id_carga=id_carga,
        )
    # Se confirma ya: aunque el proceso se corte, queda constancia de que empezo.
    conexion.commit()
    return id_carga.getvalue()[0]


def _completar_carga(conexion: oracledb.Connection, resultado: ResultadoCarga) -> None:
    with conexion.cursor() as cursor:
        cursor.execute(
            """update etl_cargas
                  set estado = 'COMPLETADA', fin = systimestamp, filas_leidas = :filas_leidas
                where id_carga = :id_carga""",
            filas_leidas=resultado.filas_leidas,
            id_carga=resultado.id_carga,
        )
    # Datos y estado se confirman juntos: no puede haber una carga completada sin sus filas.
    conexion.commit()


def _marcar_fallida(conexion: oracledb.Connection, id_carga: int, error: Exception) -> None:
    mensaje = str(error) or type(error).__name__
    with conexion.cursor() as cursor:
        cursor.execute(
            """update etl_cargas
                  set estado = 'FALLIDA', fin = systimestamp, mensaje_error = :mensaje
                where id_carga = :id_carga""",
            mensaje=mensaje[:LONGITUD_MENSAJE],
            id_carga=id_carga,
        )
    conexion.commit()
