# bank-reporting-etl

[![tests](https://github.com/abmataix5/bank-reporting-etl/actions/workflows/tests.yml/badge.svg)](https://github.com/abmataix5/bank-reporting-etl/actions/workflows/tests.yml)

Mini sistema de reporting bancario con Python, Oracle y PL/SQL. Cada mes carga ficheros de clientes, cuentas, movimientos, saldos y tipos de cambio, comprueba que son correctos y que cuadran, y publica los informes.

El proyecto responde a una pregunta: **¿de dónde sale esta cifra y por qué puedo fiarme de ella?**

- **Trazable.** Cada dato guarda la carga y la línea del fichero de la que viene.
- **Todo o nada.** Un mes entra completo o no cambia nada, y repetir la carga no duplica datos.
- **Nada se descarta en silencio.** Cada registro rechazado queda anotado con su motivo.
- **Si no cuadra, no se publica.** Basta un céntimo de diferencia para bloquear el mes.

Todos los datos son ficticios. Los controles son didácticos y no reproducen ninguna normativa real.

**Estado:** la carga, los controles y las vistas de reporting están terminados. Falta el informe en Power BI.

## Cómo funciona

```mermaid
flowchart LR
    A[Ficheros CSV] -->|Python| B[Staging]
    B -->|pkg_validacion| C[Rechazos con su motivo]
    B -->|pkg_carga| D[Modelo contable]
    D -->|pkg_cuadre| E{¿Cuadra?}
    E -->|Sí| F[Vistas de reporting]
    E -->|No| G[Mes bloqueado]
    F --> H[CSV para Power BI]
```

1. **Staging.** Python copia los ficheros tal cual, como texto, incluidos los registros con errores.
2. **Validación.** Los registros incorrectos se apartan, con su fichero, línea, control y motivo.
3. **Modelo.** Los registros válidos sustituyen a los que hubiera de ese mes.
4. **Cuadre.** Si los saldos no se explican o falta un tipo de cambio, el mes queda cargado pero no se publica.

| Control | Comprueba | Si falla |
|---|---|---|
| C01 | Campos obligatorios informados | Rechaza el registro |
| C02 | Fechas, importes y valores admitidos | Rechaza el registro |
| C03 | Registros no repetidos, tampoco de otro mes | Rechaza el repetido |
| C04 | La cuenta y el cliente existen | Rechaza el registro |
| C05 | La divisa es la de la cuenta | Rechaza el registro |
| C06 | Debe igual a haber en cada asiento | Rechaza el asiento |
| C07 | Toda cuenta tiene saldo, y saldo inicial más movimientos es igual a saldo final | Bloquea el mes |
| C08 | Existe el tipo de cambio de cada movimiento y del cierre de mes | Bloquea el mes |
| C09 | La fecha pertenece al mes que se carga | Rechaza el registro |

Si se rechaza un apunte, se rechaza su asiento entero: sin él, el debe y el haber ya no coincidirían.

## Pruébalo

Necesitas Git, Docker con Docker Compose y Python 3.12. Los comandos son para macOS o Linux.

1. Descarga el proyecto y crea tu configuración. Cambia las tres contraseñas de `.env` antes de seguir:

   ```bash
   git clone https://github.com/abmataix5/bank-reporting-etl.git
   cd bank-reporting-etl
   cp .env.example .env
   ```

2. Arranca Oracle. El comando termina cuando la base de datos está lista; la primera vez tarda más porque descarga la imagen:

   ```bash
   docker compose up -d --wait
   ```

3. Instala las dependencias y comprueba la conexión:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python -m etl.comprobar_conexion
   ```

4. Genera seis meses de datos con errores a propósito y cárgalos:

   ```bash
   python -m etl.generar_datos --con-errores
   python -m etl.crear_esquema
   for mes in data/con_errores/2026-*; do python -m etl.cargar "$mes"; done
   ```

5. Exporta los informes a `data/informes`:

   ```bash
   python -m etl.exportar
   ```

### Qué deberías ver

`data/informes/v_rep_calidad.csv` resume los seis meses:

| Mes | Leídas | Cargadas | Rechazadas | Publicado |
|---|---|---|---|---|
| 2026-01 | 5139 | 5112 | 27 | Sí |
| 2026-02 | 5159 | 5159 | 0 | **No** |
| 2026-03 | 5130 | 5130 | 0 | **No** |
| 2026-04 | 5112 | 5112 | 0 | Sí |
| 2026-05 | 5148 | 5148 | 0 | Sí |
| 2026-06 | 5119 | 5119 | 0 | Sí |

Y `v_rep_incidencias.csv` explica por qué. Por ejemplo, febrero está bloqueado por un céntimo en una sola cuenta:

> C07 · `saldos.csv`, línea 254 · `CTA000250` · Saldo inicial 3963.28 más movimientos 5687.56 son 9650.84, y el fichero dice 9650.85

Para verlo sin instalar nada, [data/muestra](data/muestra) contiene una versión pequeña de los ficheros, con la lista de los errores introducidos en [errores_esperados.json](data/muestra/errores_esperados.json).

## Tests

```bash
python -m pytest
```

Se ejecutan contra Oracle, con un usuario propio que no toca los datos de la aplicación. GitHub Actions los lanza en cada cambio, siguiendo estas mismas instrucciones.

- **Hoja de respuestas.** El generador anota cada error que introduce, y los tests exigen que se detecten esos y ninguno más.
- **Doble comprobación.** Los totales de los informes se comparan con un cálculo independiente hecho en Python a partir de los ficheros.

## Documentación

| Documento | Responde a |
|---|---|
| [Decisiones técnicas](docs/decisiones.md) | ¿Por qué se hizo así y qué limitaciones tiene? |
| [Guía operativa](docs/guia_operativa.md) | Ha fallado una carga, ¿qué hago? |
| [Diccionario de datos](docs/diccionario.md) | ¿Qué significa cada tabla y cada columna? |

## Estructura

| Carpeta | Contenido |
|---|---|
| [etl](etl) | Python: generador de datos, carga y exportación |
| [db](db) | Oracle: tablas, vistas y paquetes PL/SQL, en scripts numerados |
| [tests](tests) | Tests y comprobador independiente |
| [data/muestra](data/muestra) | Ficheros de ejemplo |
| [docs](docs) | Documentación |

Si cambias el generador, actualiza la muestra:

```bash
python -m etl.generar_datos --con-errores --meses 4 --clientes 8 --asientos 15 --destino data/muestra
```

## Parar o borrar la base de datos

```bash
docker compose down      # para Oracle y conserva los datos
docker compose down -v   # borra también los datos
```
