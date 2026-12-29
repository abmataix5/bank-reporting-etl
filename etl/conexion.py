"""Configuracion y conexion a Oracle."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import oracledb
from dotenv import load_dotenv

# Por defecto, oracledb devuelve los NUMBER con decimales como float.
oracledb.defaults.fetch_decimals = True

RUTA_ENV = Path(__file__).resolve().parent.parent / ".env"

VARIABLES = (
    "APP_USER",
    "APP_USER_PASSWORD",
    "ORACLE_HOST",
    "ORACLE_PORT",
    "ORACLE_SERVICE",
)


class ErrorConfiguracion(Exception):
    """Falta una variable de entorno o su valor no es valido."""


@dataclass(frozen=True)
class Configuracion:
    usuario: str
    # repr=False evita que la contrasena acabe en un log o en una traza.
    contrasena: str = field(repr=False)
    host: str
    puerto: int
    servicio: str


def leer_configuracion(entorno: Mapping[str, str] | None = None) -> Configuracion:
    if entorno is None:
        load_dotenv(RUTA_ENV)
        entorno = os.environ

    faltan = [variable for variable in VARIABLES if not entorno.get(variable)]
    if faltan:
        raise ErrorConfiguracion(
            f"Faltan variables en .env: {', '.join(faltan)}. Usa .env.example como guia."
        )

    return Configuracion(
        usuario=entorno["APP_USER"],
        contrasena=entorno["APP_USER_PASSWORD"],
        host=entorno["ORACLE_HOST"],
        puerto=_leer_puerto(entorno["ORACLE_PORT"]),
        servicio=entorno["ORACLE_SERVICE"],
    )


def _leer_puerto(texto: str) -> int:
    try:
        return int(texto)
    except ValueError as error:
        raise ErrorConfiguracion(
            f"ORACLE_PORT debe ser un numero y vale '{texto}'."
        ) from error


def abrir_conexion(configuracion: Configuracion) -> oracledb.Connection:
    return oracledb.connect(
        user=configuracion.usuario,
        password=configuracion.contrasena,
        host=configuracion.host,
        port=configuracion.puerto,
        service_name=configuracion.servicio,
    )
