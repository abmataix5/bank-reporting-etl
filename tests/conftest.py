"""Conexion para los tests, siempre con el usuario de pruebas."""

import os
from dataclasses import replace

import pytest

from etl.conexion import abrir_conexion, leer_configuracion
from etl.esquema import crear_esquema

# Primero las tablas que dependen de otras. El catalogo de controles no se borra: lo
# rellena el propio esquema.
ORDEN_DE_BORRADO = (
    "apuntes", "asientos", "saldos_mensuales", "tipos_cambio", "cuentas", "clientes",
    "stg_clientes", "stg_cuentas", "stg_apuntes", "stg_saldos", "stg_tipos_cambio",
    "etl_rechazos", "etl_incidencias", "etl_controles", "etl_cargas",
)  # fmt: skip


@pytest.fixture(scope="session")
def conexion():
    """El esquema se crea de cero una vez por ejecucion: siempre se prueba el codigo actual."""
    aplicacion = leer_configuracion()
    pruebas = replace(
        aplicacion,
        usuario=os.environ["TEST_USER"],
        contrasena=os.environ["TEST_USER_PASSWORD"],
    )
    # Estos tests borran tablas: con el usuario de la aplicacion destruirian sus datos.
    assert pruebas.usuario.upper() != aplicacion.usuario.upper()

    with abrir_conexion(pruebas) as conexion:
        with conexion.cursor() as cursor:
            cursor.execute("select table_name from user_tables")
            for (tabla,) in cursor.fetchall():
                cursor.execute(f'drop table "{tabla}" cascade constraints purge')
        crear_esquema(conexion)
        yield conexion


@pytest.fixture
def bd(conexion):
    """Tablas vacias en cada test, para que no haya restos entre ellos."""
    conexion.rollback()
    with conexion.cursor() as cursor:
        for tabla in ORDEN_DE_BORRADO:
            cursor.execute(f"delete from {tabla}")
    conexion.commit()
    return conexion
