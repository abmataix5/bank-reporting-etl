"""Del fichero al modelo: que llega, que pasa al repetir y que pasa si algo falla."""

import json
from decimal import Decimal
from pathlib import Path

import oracledb
import pytest

from etl.carga import cargar_periodo
from etl.generar_datos import main as generar_datos
from tests.consultas import consultar, leer_modelo, leer_rechazos, ultima_carga
from tests.mes_minimo import Mes, febrero

MUESTRA = Path(__file__).resolve().parent.parent / "data" / "muestra"
APUNTES, CLIENTES, CUENTAS = "apuntes.csv", "clientes.csv", "cuentas.csv"


def errores_de_enero(carpeta: Path) -> list[tuple]:
    errores = json.loads((carpeta / "errores_esperados.json").read_text(encoding="utf-8"))
    return sorted(
        (error["fichero"], error["linea"], error["control"])
        for error in errores
        if error["periodo"] == "2026-01"
    )


def generar(destino: Path, semilla: int, *opciones: str) -> Path:
    tamano = ["--meses", "3", "--clientes", "30", "--asientos", "200"]
    argumentos = ["--semilla", str(semilla), "--destino", str(destino), *tamano, *opciones]
    assert generar_datos(argumentos) == 0
    return destino


def test_se_rechazan_exactamente_los_errores_de_la_muestra(bd):
    cargar_periodo(bd, MUESTRA / "2026-01")
    assert leer_rechazos(bd, "DIRECTO") == errores_de_enero(MUESTRA)


@pytest.mark.parametrize("semilla", [1, 2, 3])
def test_los_errores_no_dejan_rastro_en_el_modelo(bd, tmp_path, semilla):
    """El modelo queda igual con los datos correctos que con los mismos datos mas errores."""
    con_errores = generar(tmp_path / "con_errores", semilla, "--con-errores")
    cargar_periodo(bd, con_errores / "2026-01")
    assert leer_rechazos(bd, "DIRECTO") == errores_de_enero(con_errores)
    con_rechazos = leer_modelo(bd)

    correctos = generar(tmp_path / "correctos", semilla)
    cargar_periodo(bd, correctos / "2026-01")
    assert leer_rechazos(bd, "DIRECTO") == []
    assert leer_modelo(bd) == con_rechazos


def test_los_importes_llegan_exactos(bd, tmp_path):
    cargar_periodo(bd, Mes().escribir(tmp_path))
    importes = consultar(bd, "select importe from apuntes order by id_apunte")
    assert importes == [(Decimal("50.00"),)] * 2 + [(Decimal("1234.56"),)] * 2
    assert all(isinstance(importe, Decimal) for (importe,) in importes)


def test_filas_leidas_son_cargadas_mas_rechazadas(bd):
    resultado = cargar_periodo(bd, MUESTRA / "2026-01")

    carga = ultima_carga(bd)
    en_el_modelo = sum(
        len(filas) for tabla, filas in leer_modelo(bd).items() if tabla != "asientos"
    )
    assert carga["filas_cargadas"] == resultado.filas_cargadas == en_el_modelo
    assert carga["filas_rechazadas"] == resultado.filas_rechazadas > 0
    assert carga["filas_leidas"] == carga["filas_cargadas"] + carga["filas_rechazadas"]


def test_cada_apunte_lleva_a_su_linea_del_fichero(bd, tmp_path):
    cargar_periodo(bd, Mes().escribir(tmp_path))
    procedencia = """
        select a.linea, s.importe, a.importe
          from apuntes a join stg_apuntes s on s.id_carga = a.id_carga and s.linea = a.linea
         where a.id_apunte = 'AP3'
    """
    assert consultar(bd, procedencia) == [(4, "1234.56", Decimal("1234.56"))]


def test_repetir_una_carga_no_cambia_el_modelo(bd, tmp_path):
    carpeta = Mes().escribir(tmp_path)
    cargar_periodo(bd, carpeta)
    una_vez = leer_modelo(bd)

    cargar_periodo(bd, carpeta)

    assert leer_modelo(bd) == una_vez


def leer_febrero(bd) -> list[list[tuple]]:
    """Con todas las columnas, tambien la procedencia: no debe cambiar nada."""
    return [
        consultar(bd, consulta)
        for consulta in (
            "select * from apuntes where fecha >= date '2026-02-01' order by id_apunte",
            "select * from asientos where periodo = '2026-02' order by id_asiento",
            "select * from saldos_mensuales where periodo = '2026-02' order by id_cuenta",
            "select * from tipos_cambio where fecha >= date '2026-02-01' order by fecha, divisa",
        )
    ]


def test_un_fichero_corregido_sustituye_a_su_mes_y_no_toca_los_demas(bd, tmp_path):
    cargar_periodo(bd, febrero().escribir(tmp_path))
    febrero_antes = leer_febrero(bd)
    assert all(febrero_antes)
    cargar_periodo(bd, Mes().escribir(tmp_path))

    corregido = Mes().cambiar(APUNTES, 2, importe="60.00").cambiar(APUNTES, 3, importe="60.00")
    del corregido.filas[APUNTES][2:]
    cargar_periodo(bd, corregido.escribir(tmp_path))

    enero = "select id_apunte, importe from apuntes where fecha < date '2026-02-01' order by 1"
    assert consultar(bd, enero) == [("AP1", Decimal(60)), ("AP2", Decimal(60))]
    assert leer_febrero(bd) == febrero_antes


def test_clientes_y_cuentas_conservan_los_datos_del_mes_mas_reciente(bd, tmp_path):
    cargar_periodo(bd, Mes().escribir(tmp_path))
    cambios = febrero().cambiar(CLIENTES, 2, pais="FR").cambiar(CUENTAS, 4, estado="cerrada")
    cargar_periodo(bd, cambios.escribir(tmp_path))
    actuales = "select pais, estado from clientes join cuentas using (id_cliente) where pais = 'FR'"
    assert consultar(bd, actuales) == [("FR", "cerrada")]

    # Volver a cargar enero no puede devolverles los datos antiguos.
    cargar_periodo(bd, Mes().escribir(tmp_path))
    assert consultar(bd, actuales) == [("FR", "cerrada")]


def test_si_falla_el_modelo_se_conserva_la_version_anterior(bd, tmp_path):
    cargar_periodo(bd, Mes().escribir(tmp_path))
    cargar_periodo(bd, febrero().escribir(tmp_path))
    antes = leer_modelo(bd)

    # Un asiento con el identificador de otro de enero: pasa los controles de linea,
    # pero la clave primaria del modelo lo impide cuando febrero ya se ha borrado.
    choque = febrero().cambiar(APUNTES, 2, id_asiento="AS1").cambiar(APUNTES, 3, id_asiento="AS1")
    with pytest.raises(oracledb.IntegrityError, match="ORA-00001"):
        cargar_periodo(bd, choque.escribir(tmp_path))

    assert leer_modelo(bd) == antes
    carga = ultima_carga(bd)
    assert carga["estado"] == "FALLIDA"
    assert "PK_ASIENTOS" in carga["mensaje_error"]
    assert consultar(bd, "select count(distinct id_carga) from stg_apuntes") == [(2,)]


def test_funciona_en_una_sesion_con_formatos_espanoles(bd, tmp_path):
    """En Espana la coma es el separador decimal y las fechas empiezan por el dia."""
    territorio = "select value from nls_session_parameters where parameter = 'NLS_TERRITORY'"
    ((original,),) = consultar(bd, territorio)
    with bd.cursor() as cursor:
        cursor.execute("alter session set nls_territory = 'SPAIN'")
        try:
            cargar_periodo(bd, Mes().escribir(tmp_path))
        finally:
            cursor.execute(f"alter session set nls_territory = '{original}'")

    assert leer_rechazos(bd, "DIRECTO") == []
    assert consultar(bd, "select sum(importe) from apuntes") == [(Decimal("2569.12"),)]
