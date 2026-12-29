"""La documentacion tiene que coincidir con lo que hay: si no, engana a quien la lee."""

import re
from pathlib import Path

import pytest

from tests.consultas import consultar

RAIZ = Path(__file__).resolve().parent.parent
DICCIONARIO = RAIZ / "docs" / "diccionario.md"
DOCUMENTOS = [RAIZ / "README.md", *sorted((RAIZ / "docs").glob("*.md"))]

COLUMNAS = """
    select lower(table_name), lower(column_name),
           case
               when data_type = 'VARCHAR2' then 'varchar2(' || char_length || ')'
               when data_type = 'NUMBER' and data_scale > 0
                   then 'number(' || data_precision || ', ' || data_scale || ')'
               when data_type = 'NUMBER' then 'number(' || data_precision || ')'
               when data_type like 'TIMESTAMP%' then 'timestamp'
               else lower(data_type)
           end
      from user_tab_columns
     where table_name not like '%STG\\_%' escape '\\'
     order by table_name, column_id
"""


def leer_diccionario() -> dict[str, list[tuple[str, str]]]:
    """Cada apartado '### `tabla`' con las columnas y tipos de su tabla de Markdown."""
    tablas = {}
    for apartado in DICCIONARIO.read_text(encoding="utf-8").split("\n### ")[1:]:
        nombre = re.match(r"`(\w+)`", apartado)
        if nombre:
            tablas[nombre[1]] = re.findall(r"^\| `(\w+)` \| ([^|]+?) \|", apartado, re.MULTILINE)
    return tablas


def test_el_diccionario_describe_todas_las_columnas_con_su_tipo(bd):
    en_la_base_de_datos = {}
    for tabla, columna, tipo in consultar(bd, COLUMNAS):
        en_la_base_de_datos.setdefault(tabla, []).append((columna, tipo))

    assert leer_diccionario() == en_la_base_de_datos


def test_el_diccionario_nombra_todas_las_tablas_de_staging(bd):
    texto = DICCIONARIO.read_text(encoding="utf-8")
    objetos = consultar(
        bd,
        r"select distinct lower(table_name) from user_tab_columns"
        r" where table_name like '%STG\_%' escape '\'",
    )
    assert objetos
    assert [nombre for (nombre,) in objetos if f"`{nombre}`" not in texto] == []


@pytest.mark.parametrize("documento", DOCUMENTOS, ids=lambda ruta: ruta.name)
def test_los_enlaces_a_ficheros_del_proyecto_existen(documento):
    enlaces = re.findall(r"\]\((?!https?://|#)([^)#]+)", documento.read_text(encoding="utf-8"))
    assert [enlace for enlace in enlaces if not (documento.parent / enlace).exists()] == []
