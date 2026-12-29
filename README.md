# bank-reporting-etl

Mini sistema de reporting bancario: ficheros CSV, ETL en Python, Oracle con PL/SQL y Power BI.
Todos los datos son ficticios.

El proyecto responde a una pregunta: **¿de dónde sale esta cifra y por qué puedo fiarme de ella?**

Estado: en construcción. Ya funcionan la carga, la validación, el cuadre y las vistas de reporting. Falta el informe en Power BI.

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
| Primero | C01 a C06 y C09 | Se rechazan registros |
| Segundo | C07: un saldo no cuadra por un céntimo | Bloquea la publicación |
| Tercero | C08: falta un tipo de cambio | Bloquea la publicación |
| Resto | Ninguno | |

En [data/muestra](data/muestra) hay una versión pequeña para verlos sin instalar nada. Si cambias el generador, actualízala:

```bash
python -m etl.generar_datos --con-errores --meses 4 --clientes 8 --asientos 15 --destino data/muestra
```

## Carga en Oracle

```bash
python -m etl.crear_esquema                      # se puede repetir: no borra datos
python -m etl.cargar data/con_errores/2026-01    # la carpeta indica el mes
```

```mermaid
flowchart LR
    A[CSV] -->|Python| B[Staging]
    B -->|pkg_validacion| C[Rechazos]
    B -->|pkg_carga| D[Modelo]
    D -->|pkg_cuadre| E{¿Cuadra?}
    E -->|Sí| F[Vistas de reporting]
    E -->|No| G[Mes bloqueado]
```

1. **Staging.** Los ficheros se copian tal cual, como texto, incluidos los registros con errores.
2. **Validación.** `pkg_validacion` aplica los controles y anota cada rechazo con su fichero, línea, control y motivo.
3. **Modelo.** `pkg_carga` pasa los registros válidos y sustituye los datos de ese mes.

4. **Cuadre.** `pkg_cuadre` comprueba los saldos y los tipos de cambio. Si algo falla, el mes queda cargado pero no se publica: las vistas de negocio no lo muestran.

Todo ocurre en una sola transacción: el mes entra completo o no cambia nada. Repetir una carga no duplica datos.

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

Si se rechaza un apunte, se rechaza su asiento entero. El apunte con el error queda como `DIRECTO` y los demás del asiento como `ARRASTRE`:

```sql
select fichero, linea, control, tipo, motivo from etl_rechazos where id_carga = 1 order by fichero, linea;
```

Cada ejecución queda en `etl_cargas`, donde las filas leídas son siempre las cargadas más las rechazadas:

| Estado | Significado |
|---|---|
| `EN_CURSO` | Ha empezado. Si no avanza, el proceso se cortó y no guardó ninguna fila |
| `COMPLETADA` | El mes está en el modelo |
| `FALLIDA` | No ha cambiado nada. El motivo está en `mensaje_error` |

El comando termina con 0 si el mes se publica, con 1 si la carga falla y con 3 si se carga pero no cuadra. Así un planificador puede distinguir los tres casos.

Los scripts de [db](db) están numerados y se ejecutan en orden: tablas, vistas y paquetes.

## Informes

```bash
python -m etl.exportar    # un CSV por vista, en data/informes
```

| Vista | Contenido | Meses |
|---|---|---|
| `v_rep_saldos_mes` | Saldo de cada cuenta de cliente, en su divisa y en euros | Publicados |
| `v_rep_movimientos_mes` | Entradas y salidas por país, tipo de cliente, divisa y concepto | Publicados |
| `v_rep_calidad` | Filas leídas, cargadas y rechazadas | Todos |
| `v_rep_controles` | Resultado de cada control | Todos |
| `v_rep_incidencias` | Cada registro rechazado y cada motivo de bloqueo | Todos |

Los movimientos se convierten a euros con el tipo de su día y los saldos, con el del último día del mes. Cada importe se redondea antes de sumar, así que los totales coinciden con la suma del detalle.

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
