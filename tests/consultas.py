"""Consultas que comparten los tests de base de datos."""

from typing import Any

import oracledb

TABLAS_MODELO = {
    "clientes": "id_cliente, tipo, pais, fecha_alta",
    "cuentas": "id_cuenta, tipo, id_cliente, divisa, fecha_apertura, estado",
    "asientos": "id_asiento, periodo, divisa",
    "apuntes": "id_apunte, id_asiento, id_cuenta, fecha, tipo, importe, concepto",
    "saldos_mensuales": "id_cuenta, periodo, saldo_inicial, saldo_final",
    "tipos_cambio": "fecha, divisa, tipo_a_eur",
}


def consultar(conexion: oracledb.Connection, consulta: str, **variables: Any) -> list[tuple]:
    with conexion.cursor() as cursor:
        cursor.execute(consulta, variables)
        return cursor.fetchall()


def leer_modelo(conexion: oracledb.Connection) -> dict[str, list[tuple]]:
    """Todo el modelo menos la procedencia, que cambia en cada carga."""
    return {
        tabla: consultar(conexion, f"select {columnas} from {tabla} order by 1, 2")
        for tabla, columnas in TABLAS_MODELO.items()
    }


def leer_rechazos(conexion: oracledb.Connection, tipo: str) -> list[tuple]:
    return consultar(
        conexion,
        """select fichero, linea, control from etl_rechazos
            where id_carga = (select max(id_carga) from etl_cargas) and tipo = :tipo
            order by fichero, linea""",
        tipo=tipo,
    )


def ultima_carga(conexion: oracledb.Connection) -> dict[str, Any]:
    columnas = (
        "estado", "filas_leidas", "filas_cargadas", "filas_rechazadas", "mensaje_error", "fin"
    )  # fmt: skip
    consulta = f"select {', '.join(columnas)} from etl_cargas order by id_carga desc"
    return dict(zip(columnas, consultar(conexion, consulta)[0], strict=True))
