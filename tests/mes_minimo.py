"""El mes mas pequeno que cumple todos los controles, escrito a mano.

Cada test cambia un valor y comprueba que pasa, asi se ve de un vistazo que lo provoca.
"""

import csv
import io
from pathlib import Path

ENERO = {
    "clientes.csv": """\
id_cliente,tipo,pais,fecha_alta
CLI1,particular,ES,2020-01-01
CLI2,empresa,PT,2021-05-20
""",
    "cuentas.csv": """\
id_cuenta,tipo,id_cliente,divisa,fecha_apertura,estado
INT-EUR,interna,,EUR,2015-01-01,activa
INT-USD,interna,,USD,2015-01-01,activa
CTA1,cliente,CLI1,EUR,2020-01-02,activa
CTA2,cliente,CLI2,USD,2021-05-21,activa
""",
    "apuntes.csv": """\
id_apunte,id_asiento,id_cuenta,fecha,tipo,importe,divisa,concepto
AP1,AS1,CTA1,2026-01-10,D,50.00,EUR,Recibo
AP2,AS1,INT-EUR,2026-01-10,H,50.00,EUR,Recibo
AP3,AS2,INT-USD,2026-01-31,D,1234.56,USD,Cobro
AP4,AS2,CTA2,2026-01-31,H,1234.56,USD,Cobro
""",
    "saldos.csv": """\
id_cuenta,periodo,saldo_inicial,saldo_final
INT-EUR,2026-01,-100.00,-50.00
INT-USD,2026-01,-200.00,-1434.56
CTA1,2026-01,100.00,50.00
CTA2,2026-01,200.00,1434.56
""",
    "tipos_cambio.csv": """\
fecha,divisa,tipo_a_eur
2026-01-10,EUR,1.000000
2026-01-31,USD,0.900000
2026-01-31,EUR,1.000000
""",
}


class Mes:
    """Ficheros de un mes en memoria. Las lineas se numeran como en el CSV: la 2 es la primera."""

    def __init__(self, contenido: dict[str, str] = ENERO, periodo: str = "2026-01"):
        self.periodo = periodo
        self.filas = {
            nombre: list(csv.DictReader(io.StringIO(texto))) for nombre, texto in contenido.items()
        }

    def cambiar(self, fichero: str, linea: int, **valores: str) -> "Mes":
        self.filas[fichero][linea - 2].update(valores)
        return self

    def repetir(self, fichero: str, linea: int, **valores: str) -> "Mes":
        """Anade al final una copia de una linea, con los cambios indicados."""
        self.filas[fichero].append({**self.filas[fichero][linea - 2], **valores})
        return self

    def quitar(self, fichero: str, linea: int) -> "Mes":
        del self.filas[fichero][linea - 2]
        return self

    def escribir(self, carpeta: Path) -> Path:
        destino = carpeta / self.periodo
        destino.mkdir(parents=True, exist_ok=True)
        for nombre, filas in self.filas.items():
            with (destino / nombre).open("w", encoding="utf-8", newline="") as fichero:
                escritor = csv.DictWriter(fichero, list(filas[0]))
                escritor.writeheader()
                escritor.writerows(filas)
        return destino


def febrero() -> Mes:
    """Enero con las fechas y los identificadores de febrero."""
    contenido = {
        nombre: texto.replace("2026-01-31", "2026-02-28").replace("2026-01", "2026-02")
        for nombre, texto in ENERO.items()
    }
    mes = Mes(contenido, "2026-02")
    for apunte in mes.filas["apuntes.csv"]:
        apunte["id_apunte"] += "-FEB"
        apunte["id_asiento"] += "-FEB"
    return mes
