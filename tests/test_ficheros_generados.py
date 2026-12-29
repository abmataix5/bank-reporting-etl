"""Comprueba los CSV tal como quedan en disco, que es lo que recibira la carga."""

import json
from pathlib import Path

import pytest

from etl.generar_datos import main
from tests.comprobador import Hallazgo, comprobar_carpeta

MUESTRA = Path(__file__).resolve().parent.parent / "data" / "muestra"
CONTROLES = {f"C{numero:02}" for numero in range(1, 10)}
TAMANO_PRUEBA = ["--meses", "4", "--clientes", "30", "--asientos", "200"]
# Los mismos argumentos que documenta el README para regenerar la muestra.
TAMANO_MUESTRA = ["--meses", "4", "--clientes", "8", "--asientos", "15"]


def generar(destino: Path, *argumentos: str) -> Path:
    assert main([*argumentos, "--destino", str(destino)]) == 0
    return destino


def contenido(carpeta: Path) -> dict[str, bytes]:
    return {
        str(ruta.relative_to(carpeta)): ruta.read_bytes()
        for ruta in carpeta.rglob("*")
        if ruta.suffix in {".csv", ".json"}
    }


def errores_esperados(carpeta: Path) -> list[Hallazgo]:
    errores = json.loads((carpeta / "errores_esperados.json").read_text(encoding="utf-8"))
    return [Hallazgo(**{campo: error[campo] for campo in Hallazgo._fields}) for error in errores]


@pytest.fixture(scope="module")
def correctos(tmp_path_factory):
    return generar(tmp_path_factory.mktemp("correctos"), *TAMANO_PRUEBA)


@pytest.fixture(scope="module")
def con_errores(tmp_path_factory):
    return generar(tmp_path_factory.mktemp("con_errores"), "--con-errores", *TAMANO_PRUEBA)


def test_los_datos_correctos_cumplen_todos_los_controles(correctos):
    assert comprobar_carpeta(correctos) == []


def test_se_detectan_exactamente_los_errores_esperados(con_errores):
    """Ni uno menos (error no detectado) ni uno mas (error provocado de rebote)."""
    assert sorted(comprobar_carpeta(con_errores), key=str) == sorted(
        errores_esperados(con_errores), key=str
    )


@pytest.mark.parametrize("semilla", range(1, 11))
def test_los_errores_no_dependen_de_una_semilla_afortunada(tmp_path, semilla):
    carpeta = generar(tmp_path, "--con-errores", "--semilla", str(semilla), *TAMANO_PRUEBA)

    esperados = errores_esperados(carpeta)
    assert {error.control for error in esperados} == CONTROLES
    assert sorted(comprobar_carpeta(carpeta), key=str) == sorted(esperados, key=str)


def test_los_controles_que_bloquean_estan_en_meses_separados(con_errores):
    meses = {}
    for error in errores_esperados(con_errores):
        meses.setdefault(error.periodo, set()).add(error.control)

    assert meses == {
        "2026-01": CONTROLES - {"C07", "C08"},
        "2026-02": {"C07"},
        "2026-03": {"C08"},
    }


def test_introducir_errores_no_altera_las_filas_correctas(correctos, con_errores):
    originales, con_anadidos = (
        (carpeta / "2026-01" / "apuntes.csv").read_text(encoding="utf-8").splitlines()
        for carpeta in (correctos, con_errores)
    )
    lineas_erroneas = set(con_anadidos) - set(originales)

    assert lineas_erroneas
    assert [linea for linea in con_anadidos if linea not in lineas_erroneas] == originales


def test_la_misma_semilla_genera_ficheros_identicos(tmp_path, con_errores):
    assert contenido(generar(tmp_path, "--con-errores", *TAMANO_PRUEBA)) == contenido(con_errores)


def test_la_muestra_de_git_esta_al_dia(tmp_path):
    assert contenido(generar(tmp_path, "--con-errores", *TAMANO_MUESTRA)) == contenido(MUESTRA)


def test_no_mezcla_datos_de_dos_generaciones(tmp_path, capsys):
    generar(tmp_path, "--meses", "2", "--clientes", "5", "--asientos", "5")
    antes = contenido(tmp_path)

    codigo = main(
        ["--meses", "1", "--clientes", "5", "--asientos", "5", "--destino", str(tmp_path)]
    )

    assert codigo == 1
    assert "2026-02" in capsys.readouterr().err
    assert contenido(tmp_path) == antes


def test_el_modo_con_errores_necesita_tres_meses(tmp_path, capsys):
    codigo = main(["--con-errores", "--meses", "2", "--destino", str(tmp_path)])

    assert codigo == 1
    assert "3 meses" in capsys.readouterr().err
    assert contenido(tmp_path) == {}
