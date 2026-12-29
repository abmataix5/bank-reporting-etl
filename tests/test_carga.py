"""La carga en staging: entra todo, tal cual, o no entra nada."""

import csv
import shutil
from pathlib import Path

import pytest

from etl import staging
from etl.carga import cargar_periodo
from etl.cargar import main

MUESTRA = Path(__file__).resolve().parent.parent / "data" / "muestra"
# Enero es el mes con registros erroneos: staging debe aceptarlos todos.
ENERO = MUESTRA / "2026-01"
TABLAS = {
    "clientes.csv": "stg_clientes",
    "cuentas.csv": "stg_cuentas",
    "apuntes.csv": "stg_apuntes",
    "saldos.csv": "stg_saldos",
    "tipos_cambio.csv": "stg_tipos_cambio",
}


@pytest.fixture
def enero(tmp_path):
    """Una copia que cada test puede estropear."""
    return Path(shutil.copytree(ENERO, tmp_path / "2026-01"))


def leer_csv(ruta: Path) -> tuple[list[str], list[list[str]]]:
    with ruta.open(encoding="utf-8", newline="") as fichero:
        cabecera, *filas = csv.reader(fichero)
    return cabecera, filas


def consultar(conexion, consulta, **variables):
    with conexion.cursor() as cursor:
        cursor.execute(consulta, variables)
        return cursor.fetchall()


def ultima_carga(conexion):
    return consultar(
        conexion,
        """select estado, filas_leidas, mensaje_error, fin
             from etl_cargas order by id_carga desc fetch first row only""",
    )[0]


def filas_en_staging(conexion) -> int:
    return sum(consultar(conexion, f"select count(*) from {t}")[0][0] for t in TABLAS.values())


@pytest.mark.parametrize(("fichero", "tabla"), TABLAS.items())
def test_staging_es_una_copia_exacta_del_csv(bd, fichero, tabla):
    resultado = cargar_periodo(bd, ENERO)

    cabecera, filas = leer_csv(ENERO / fichero)
    # Oracle guarda el texto vacio como null.
    esperado = [
        (linea, *(valor or None for valor in fila)) for linea, fila in enumerate(filas, start=2)
    ]
    assert esperado == consultar(
        bd,
        f"""select linea, {', '.join(cabecera)}
              from {tabla} where id_carga = :id_carga order by linea""",
        id_carga=resultado.id_carga,
    )
    assert resultado.filas_por_fichero[fichero] == len(filas)


def test_la_carga_queda_registrada(bd):
    resultado = cargar_periodo(bd, ENERO)

    estado, filas_leidas, mensaje_error, fin = ultima_carga(bd)
    assert (estado, mensaje_error) == ("COMPLETADA", None)
    assert filas_leidas == sum(resultado.filas_por_fichero.values()) == filas_en_staging(bd)
    assert fin is not None


def test_los_lotes_no_pierden_filas(bd, monkeypatch):
    monkeypatch.setattr(staging, "FILAS_POR_LOTE", 7)

    resultado = cargar_periodo(bd, ENERO)

    en_los_ficheros = sum(len(leer_csv(ENERO / fichero)[1]) for fichero in TABLAS)
    assert resultado.filas_leidas == filas_en_staging(bd) == en_los_ficheros


def test_cada_carga_se_distingue_de_la_anterior(bd):
    primera = cargar_periodo(bd, ENERO)
    segunda = cargar_periodo(bd, ENERO)

    assert primera.id_carga != segunda.id_carga
    recuentos = consultar(bd, "select count(*) from stg_apuntes group by id_carga")
    assert len(recuentos) == 2
    assert len(set(recuentos)) == 1


def quitar_fichero(carpeta):
    (carpeta / "tipos_cambio.csv").unlink()


def cambiar_cabecera(carpeta):
    ruta = carpeta / "tipos_cambio.csv"
    ruta.write_text(ruta.read_text(encoding="utf-8").replace("divisa", "moneda"), encoding="utf-8")


def cortar_ultima_linea(carpeta):
    ruta = carpeta / "tipos_cambio.csv"
    ruta.write_text("fecha,divisa,tipo_a_eur\n2026-01-01,EUR\n", encoding="utf-8")


def cambiar_codificacion(carpeta):
    texto = "fecha,divisa,tipo_a_eur\nñ,EUR,1\n"
    (carpeta / "tipos_cambio.csv").write_text(texto, encoding="latin-1")


def meter_un_campo_enorme(carpeta):
    enorme = "x" * 200_000
    (carpeta / "tipos_cambio.csv").write_text(
        f"fecha,divisa,tipo_a_eur\n{enorme},EUR,1\n", encoding="utf-8"
    )


def vaciar_fichero(carpeta):
    (carpeta / "tipos_cambio.csv").write_text("", encoding="utf-8")


@pytest.mark.parametrize(
    ("estropear", "pista"),
    [
        (quitar_fichero, "tipos_cambio.csv"),
        (cambiar_cabecera, "cabecera"),
        (cortar_ultima_linea, "linea 2"),
        (cambiar_codificacion, "UTF-8"),
        (vaciar_fichero, "cabecera"),
        (meter_un_campo_enorme, "no es un CSV valido"),
    ],
)
def test_si_falla_el_ultimo_fichero_no_queda_nada_de_los_anteriores(bd, enero, estropear, pista):
    estropear(enero)

    with pytest.raises((ValueError, OSError)):
        cargar_periodo(bd, enero)

    estado, filas_leidas, mensaje_error, fin = ultima_carga(bd)
    assert (estado, filas_leidas) == ("FALLIDA", None)
    assert pista in mensaje_error
    assert "tipos_cambio.csv" in mensaje_error
    assert fin is not None
    assert filas_en_staging(bd) == 0


def test_un_fallo_no_afecta_a_las_cargas_anteriores(bd, enero):
    cargar_periodo(bd, ENERO)
    antes = filas_en_staging(bd)
    quitar_fichero(enero)

    with pytest.raises(OSError):
        cargar_periodo(bd, enero)

    assert filas_en_staging(bd) == antes


def test_la_carpeta_debe_llamarse_como_un_periodo(bd, tmp_path):
    with pytest.raises(ValueError, match="AAAA-MM"):
        cargar_periodo(bd, tmp_path)

    assert consultar(bd, "select count(*) from etl_cargas") == [(0,)]


def test_el_comando_avisa_si_la_carpeta_no_es_valida(tmp_path, capsys):
    assert main([str(tmp_path)]) == 1
    assert "AAAA-MM" in capsys.readouterr().err
