"""Conexion para los tests, siempre con el usuario de pruebas."""

import os
from dataclasses import replace

import pytest

from etl.conexion import abrir_conexion, leer_configuracion
from etl.esquema import crear_tablas


@pytest.fixture(scope="session")
def conexion():
    aplicacion = leer_configuracion()
    pruebas = replace(
        aplicacion,
        usuario=os.environ["TEST_USER"],
        contrasena=os.environ["TEST_USER_PASSWORD"],
    )
    # Estos tests borran tablas: con el usuario de la aplicacion destruirian sus datos.
    assert pruebas.usuario.upper() != aplicacion.usuario.upper()

    with abrir_conexion(pruebas) as conexion:
        yield conexion


@pytest.fixture
def bd(conexion):
    """Tablas recien creadas y vacias. Se rehacen en cada test: no hay restos entre ellos."""
    conexion.rollback()
    with conexion.cursor() as cursor:
        cursor.execute("select table_name from user_tables")
        for (tabla,) in cursor.fetchall():
            cursor.execute(f'drop table "{tabla}" cascade constraints purge')
    crear_tablas(conexion)
    return conexion
