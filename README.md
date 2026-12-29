# bank-reporting-etl

Mini sistema de reporting bancario: ficheros CSV, ETL en Python, Oracle con PL/SQL y Power BI.
Todos los datos son ficticios.

El proyecto responde a una pregunta: **¿de dónde sale esta cifra y por qué puedo fiarme de ella?**

Estado: en construcción. Ya funcionan el generador de datos ficticios y la carga de los ficheros en Oracle.

## Requisitos

- Docker con Docker Compose
- Python 3.12
- Git

## Puesta en marcha

Desde la carpeta del proyecto, en macOS o Linux:

1. Crea tu fichero de configuración y cambia las tres contraseñas:

   ```bash
   cp .env.example .env
   ```

2. Arranca Oracle. El comando termina cuando la base de datos está lista; la primera vez tarda más porque descarga la imagen:

   ```bash
   docker compose up -d --wait
   ```

3. Instala las dependencias en un entorno virtual:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. Comprueba la conexión:

   ```bash
   python -m etl.comprobar_conexion
   ```

## Datos ficticios

```bash
python -m etl.generar_datos                 # datos correctos, en data/correctos
python -m etl.generar_datos --con-errores   # con errores a propósito, en data/con_errores
```

Cada mes tiene su carpeta con cinco CSV: clientes, cuentas, apuntes, saldos y tipos de cambio. La misma semilla genera siempre los mismos ficheros.

El modo con errores escribe también `errores_esperados.json`, con el fichero, la línea y el control que debe detectar cada error:

| Mes | Errores | Efecto |
|---|---|---|
| Primero | C01 a C06 | Se rechazan registros |
| Segundo | C07: un saldo no cuadra por un céntimo | Bloquea la publicación |
| Tercero | C08: falta un tipo de cambio | Bloquea la publicación |
| Resto | Ninguno | |

En [data/muestra](data/muestra) hay una versión pequeña para verlos sin instalar nada. Si cambias el generador, actualízala:

```bash
python -m etl.generar_datos --con-errores --meses 4 --clientes 8 --asientos 15 --destino data/muestra
```

## Carga en Oracle

```bash
python -m etl.crear_tablas                      # se puede repetir: no borra datos
python -m etl.cargar data/correctos/2026-01     # la carpeta indica el mes
```

Los ficheros se copian tal cual en las tablas de staging, incluidos los registros con errores. La carga es una sola transacción: entran los cinco ficheros o ninguno. Cada ejecución queda registrada:

```sql
select id_carga, periodo, estado, filas_leidas, mensaje_error from etl_cargas order by id_carga;
```

| Estado | Significado |
|---|---|
| `EN_CURSO` | Ha empezado. Si no avanza, el proceso se cortó y no guardó ninguna fila |
| `COMPLETADA` | Todas las filas están en la base de datos |
| `FALLIDA` | No se guardó ninguna fila. El motivo está en `mensaje_error` |

Las tablas están en tres scripts numerados: [control](db/01_control.sql), [staging](db/02_staging.sql) y [modelo](db/03_modelo.sql).

## Tests

Necesitan Oracle arrancado. Usan su propio usuario, `BANCA_TEST`, así que no tocan los datos de la aplicación:

```bash
python -m pytest
```

## Parar la base de datos

```bash
docker compose down      # conserva los datos
docker compose down -v   # borra también los datos
```

Las contraseñas de `.env` se aplican al crear la base de datos. Si las cambias después, borra los datos con `down -v` y vuelve a arrancar.
