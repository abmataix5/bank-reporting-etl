from datetime import date

import oracledb
import pytest

from etl import esquema
from etl.esquema import crear_esquema, leer_sentencias

TABLAS = {
    "ETL_CARGAS", "ETL_RECHAZOS", "ETL_CONTROLES", "ETL_INCIDENCIAS", "ETL_CATALOGO_CONTROLES",
    "STG_CLIENTES", "STG_CUENTAS", "STG_APUNTES", "STG_SALDOS", "STG_TIPOS_CAMBIO",
    "CLIENTES", "CUENTAS", "ASIENTOS", "APUNTES", "SALDOS_MENSUALES", "TIPOS_CAMBIO",
}  # fmt: skip

CLAVE_DUPLICADA = "ORA-00001"
CAMPO_OBLIGATORIO = "ORA-01400"
VALOR_NO_PERMITIDO = "ORA-02290"
REFERENCIA_INEXISTENTE = "ORA-02291"

INSERTAR_CUENTA = """
    insert into cuentas
        (id_cuenta, tipo, id_cliente, divisa, fecha_apertura, estado, id_carga, linea)
    values (:id_cuenta, :tipo, :id_cliente, 'EUR', :fecha, 'activa', :id_carga, 3)
"""
INSERTAR_APUNTE = """
    insert into apuntes
        (id_apunte, id_asiento, id_cuenta, fecha, tipo, importe, concepto, id_carga, linea)
    values (:id_apunte, 'AS1', :id_cuenta, :fecha, :tipo, :importe, 'Recibo', :id_carga, 2)
"""
APUNTE = {"id_apunte": "AP1", "id_cuenta": "CTA1", "tipo": "D", "importe": 50}


@pytest.fixture
def modelo(bd):
    """Lo minimo para poder insertar un apunte: carga, cliente, cuenta y asiento."""
    with bd.cursor() as cursor:
        id_carga = cursor.var(int)
        cursor.execute(
            "insert into etl_cargas (periodo) values ('2026-01') returning id_carga into :id_carga",
            id_carga=id_carga,
        )
        comunes = {"fecha": date(2026, 1, 1), "id_carga": id_carga.getvalue()[0]}
        cursor.execute(
            """insert into clientes (id_cliente, tipo, pais, fecha_alta, id_carga, linea)
               values ('CLI1', 'particular', 'ES', :fecha, :id_carga, 2)""",
            comunes,
        )
        cursor.execute(
            INSERTAR_CUENTA,
            {"id_cuenta": "CTA1", "tipo": "cliente", "id_cliente": "CLI1", **comunes},
        )
        cursor.execute(
            """insert into asientos (id_asiento, periodo, divisa, id_carga)
               values ('AS1', '2026-01', 'EUR', :id_carga)""",
            id_carga=comunes["id_carga"],
        )
        yield cursor, comunes


def test_se_crean_todas_las_tablas(bd):
    with bd.cursor() as cursor:
        cursor.execute("select table_name from user_tables")
        assert {tabla for (tabla,) in cursor} == TABLAS


def test_crear_el_esquema_otra_vez_no_borra_los_datos(bd):
    with bd.cursor() as cursor:
        cursor.execute("insert into etl_cargas (periodo) values ('2026-01')")
        bd.commit()

        crear_esquema(bd)

        cursor.execute("select count(*) from etl_cargas")
        assert cursor.fetchone() == (1,)


def test_toda_tabla_tiene_clave_primaria_y_descripcion(bd):
    with bd.cursor() as cursor:
        cursor.execute("select table_name from user_constraints where constraint_type = 'P'")
        assert {tabla for (tabla,) in cursor} == TABLAS
        cursor.execute("select table_name from user_tab_comments where comments is not null")
        assert {tabla for (tabla,) in cursor} >= TABLAS


def test_el_modelo_acepta_un_apunte_valido(modelo):
    cursor, comunes = modelo
    cursor.execute(INSERTAR_APUNTE, {**APUNTE, **comunes})
    assert cursor.rowcount == 1


@pytest.mark.parametrize(
    ("cambio", "error"),
    [
        ({"importe": 0}, VALOR_NO_PERMITIDO),
        ({"importe": -1}, VALOR_NO_PERMITIDO),
        ({"tipo": "X"}, VALOR_NO_PERMITIDO),
        ({"fecha": None}, CAMPO_OBLIGATORIO),
        ({"id_cuenta": "NO_EXISTE"}, REFERENCIA_INEXISTENTE),
    ],
)
def test_el_modelo_rechaza_apuntes_no_validos(modelo, cambio, error):
    cursor, comunes = modelo
    with pytest.raises(oracledb.IntegrityError, match=error):
        cursor.execute(INSERTAR_APUNTE, {**APUNTE, **comunes, **cambio})


def test_el_modelo_rechaza_un_apunte_repetido(modelo):
    cursor, comunes = modelo
    cursor.execute(INSERTAR_APUNTE, {**APUNTE, **comunes})
    with pytest.raises(oracledb.IntegrityError, match=CLAVE_DUPLICADA):
        cursor.execute(INSERTAR_APUNTE, {**APUNTE, **comunes})


@pytest.mark.parametrize(("tipo", "id_cliente"), [("interna", "CLI1"), ("cliente", None)])
def test_solo_las_cuentas_internas_van_sin_cliente(modelo, tipo, id_cliente):
    cursor, comunes = modelo
    with pytest.raises(oracledb.IntegrityError, match=VALOR_NO_PERMITIDO):
        cursor.execute(
            INSERTAR_CUENTA,
            {"id_cuenta": "CTA2", "tipo": tipo, "id_cliente": id_cliente, **comunes},
        )


def test_las_sentencias_se_separan_por_una_linea_con_barra(tmp_path):
    guion = tmp_path / "01_ejemplo.sql"
    guion.write_text(
        "-- cabecera\ncreate table a (x number) -- 1/2\n/\n\nbegin\n  null;\nend;\n/\n",
        encoding="utf-8",
    )

    assert leer_sentencias(guion) == [
        "-- cabecera\ncreate table a (x number) -- 1/2",
        "begin\n  null;\nend;",
    ]


def test_una_sentencia_sin_barra_final_es_un_error(tmp_path):
    guion = tmp_path / "01_ejemplo.sql"
    guion.write_text("create table a (x number)\n", encoding="utf-8")

    with pytest.raises(ValueError, match="01_ejemplo.sql"):
        leer_sentencias(guion)


def test_un_paquete_que_no_compila_es_un_error(bd, tmp_path, monkeypatch):
    """Oracle lo crearia igualmente y el fallo no se veria hasta la primera carga."""
    guion = tmp_path / "01_roto.sql"
    guion.write_text(
        "create or replace procedure p_roto is\nbegin\n  no_existe;\nend;\n/\n", encoding="utf-8"
    )
    monkeypatch.setattr(esquema, "CARPETA_SQL", tmp_path)
    try:
        with pytest.raises(ValueError, match="P_ROTO, linea 3"):
            crear_esquema(bd)
    finally:
        with bd.cursor() as cursor:
            cursor.execute("drop procedure p_roto")
