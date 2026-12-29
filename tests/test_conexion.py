import pytest

from etl.conexion import ErrorConfiguracion, abrir_conexion, leer_configuracion

ENTORNO_COMPLETO = {
    "APP_USER": "BANCA",
    "APP_USER_PASSWORD": "secreta",
    "ORACLE_HOST": "localhost",
    "ORACLE_PORT": "1521",
    "ORACLE_SERVICE": "FREEPDB1",
}


def test_lee_la_configuracion_completa():
    configuracion = leer_configuracion(ENTORNO_COMPLETO)

    assert configuracion.usuario == "BANCA"
    assert configuracion.puerto == 1521
    assert configuracion.servicio == "FREEPDB1"


@pytest.mark.parametrize("variable", ENTORNO_COMPLETO)
def test_si_falta_una_variable_el_error_dice_cual(variable):
    entorno = {**ENTORNO_COMPLETO, variable: ""}

    with pytest.raises(ErrorConfiguracion, match=rf"\b{variable}\b"):
        leer_configuracion(entorno)


def test_un_puerto_no_numerico_da_un_error_claro():
    entorno = {**ENTORNO_COMPLETO, "ORACLE_PORT": "abc"}

    with pytest.raises(ErrorConfiguracion, match="ORACLE_PORT"):
        leer_configuracion(entorno)


def test_la_contrasena_no_aparece_al_mostrar_la_configuracion():
    assert "secreta" not in repr(leer_configuracion(ENTORNO_COMPLETO))


# Necesita Oracle arrancado. Si no lo esta, falla a proposito: no se salta.
def test_conecta_a_oracle_con_el_usuario_de_la_aplicacion():
    configuracion = leer_configuracion()

    with abrir_conexion(configuracion) as conexion, conexion.cursor() as cursor:
        cursor.execute("select user, :numero from dual", numero=42)
        usuario, numero = cursor.fetchone()

    assert usuario == configuracion.usuario.upper()
    assert numero == 42
