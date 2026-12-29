# Diccionario de datos

Qué guarda cada tabla y qué significa cada columna. Un test comprueba que este documento coincide con la base de datos.

- [Staging](#staging): lo que llega en los ficheros, sin tocar.
- [Control](#control): qué se ha cargado, qué se ha rechazado y por qué.
- [Modelo](#modelo): datos validados.
- [Reporting](#reporting): vistas para los informes.

Dos columnas se repiten en casi todas las tablas y permiten volver desde cualquier cifra hasta su origen:

- `id_carga`: la ejecución que trajo el dato.
- `linea`: su línea en el fichero CSV. La 1 es la cabecera, así que los datos empiezan en la 2.

## Staging

Copia literal de cada CSV. Todas las columnas son texto, para que entren también los registros con errores y se pueda explicar qué falla en ellos. Tienen las mismas columnas que su fichero, más `id_carga` y `linea`.

| Fichero | Tabla | Vista con los registros no rechazados |
|---|---|---|
| `clientes.csv` | `stg_clientes` | `v_stg_clientes_validos` |
| `cuentas.csv` | `stg_cuentas` | `v_stg_cuentas_validas` |
| `apuntes.csv` | `stg_apuntes` | `v_stg_apuntes_validos` |
| `saldos.csv` | `stg_saldos` | `v_stg_saldos_validos` |
| `tipos_cambio.csv` | `stg_tipos_cambio` | `v_stg_tipos_cambio_validos` |

### Formato de los ficheros

UTF-8, separados por comas y con cabecera.

| Dato | Formato | Ejemplo |
|---|---|---|
| Fecha | `AAAA-MM-DD` | `2026-01-31` |
| Periodo | `AAAA-MM` | `2026-01` |
| Importe | Punto decimal y dos decimales, mayor que cero | `1234.56` |
| Saldo | Punto decimal y dos decimales, puede ser negativo | `-50.00` |
| Tipo de cambio | Punto decimal y seis decimales, mayor que cero | `0.904479` |
| Divisa | Tres letras mayúsculas | `EUR` |
| País | Dos letras mayúsculas | `ES` |

## Control

### `etl_cargas`

Una fila por ejecución, termine bien o mal.

| Columna | Tipo | Descripción |
|---|---|---|
| `id_carga` | number(10) | Identificador de la ejecución |
| `periodo` | varchar2(7) | Mes cargado, `AAAA-MM` |
| `inicio` | timestamp | Cuándo empezó |
| `fin` | timestamp | Cuándo terminó. Vacío mientras está en curso |
| `estado` | varchar2(10) | `EN_CURSO`, `COMPLETADA` o `FALLIDA` |
| `filas_leidas` | number(10) | Filas de los cinco ficheros |
| `filas_cargadas` | number(10) | Filas aceptadas en el modelo |
| `filas_rechazadas` | number(10) | Filas rechazadas. Leídas = cargadas + rechazadas |
| `publicada` | varchar2(1) | `S` si el mes cuadra y se muestra en los informes; `N` si está bloqueado |
| `mensaje_error` | varchar2(1000) | Motivo del fallo. Solo en las cargas `FALLIDA` |

### `etl_catalogo_controles`

Qué comprueba cada control.

| Columna | Tipo | Descripción |
|---|---|---|
| `control` | varchar2(3) | Código, de `C01` a `C09` |
| `descripcion` | varchar2(100) | Qué comprueba |
| `efecto` | varchar2(7) | `RECHAZA` el registro o `BLOQUEA` la publicación del mes |

### `etl_controles`

Resultado de cada control en cada carga, también cuando no encuentra nada.

| Columna | Tipo | Descripción |
|---|---|---|
| `id_carga` | number(10) | Carga |
| `control` | varchar2(3) | Control |
| `resultado` | varchar2(8) | `CORRECTO` o `FALLIDO` |
| `incidencias` | number(10) | Cuántos registros lo incumplen, sin contar los de arrastre |

### `etl_rechazos`

Registros que no han pasado al modelo. Cada línea aparece una sola vez, por el primer control que incumple.

| Columna | Tipo | Descripción |
|---|---|---|
| `id_carga` | number(10) | Carga |
| `fichero` | varchar2(30) | Fichero de origen |
| `linea` | number(10) | Línea del fichero |
| `control` | varchar2(3) | Control que lo rechaza |
| `tipo` | varchar2(8) | `DIRECTO` si tiene el error; `ARRASTRE` si es correcto, pero cae con su asiento |
| `motivo` | varchar2(200) | Explicación, con el valor recibido |

### `etl_incidencias`

Motivos por los que un mes cargado no se puede publicar.

| Columna | Tipo | Descripción |
|---|---|---|
| `id_carga` | number(10) | Carga |
| `control` | varchar2(3) | `C07` o `C08` |
| `clave` | varchar2(30) | Lo que no cuadra: una cuenta (C07) o una fecha y divisa (C08) |
| `fichero` | varchar2(30) | Fichero en el que hay que mirar |
| `linea` | number(10) | Línea del fichero. Vacía si el problema es que falta el registro |
| `detalle` | varchar2(200) | Explicación, con las cifras |

## Modelo

### `clientes`

| Columna | Tipo | Descripción |
|---|---|---|
| `id_cliente` | varchar2(20) | Identificador |
| `tipo` | varchar2(10) | `particular` o `empresa` |
| `pais` | varchar2(2) | País |
| `fecha_alta` | date | Alta en el banco |
| `id_carga` | number(10) | Carga que dejó estos datos |
| `linea` | number(10) | Línea en `clientes.csv` |

### `cuentas`

| Columna | Tipo | Descripción |
|---|---|---|
| `id_cuenta` | varchar2(20) | Identificador |
| `tipo` | varchar2(10) | `cliente`, o `interna` si es del banco y hace de contrapartida |
| `id_cliente` | varchar2(20) | Titular. Vacío en las cuentas internas |
| `divisa` | varchar2(3) | Divisa |
| `fecha_apertura` | date | Apertura |
| `estado` | varchar2(10) | `activa` o `cerrada` |
| `id_carga` | number(10) | Carga que dejó estos datos |
| `linea` | number(10) | Línea en `cuentas.csv` |

### `asientos`

Operaciones contables. Cada una agrupa dos o más apuntes que suman cero.

| Columna | Tipo | Descripción |
|---|---|---|
| `id_asiento` | varchar2(20) | Identificador |
| `periodo` | varchar2(7) | Mes, `AAAA-MM` |
| `divisa` | varchar2(3) | Divisa de todos sus apuntes |
| `id_carga` | number(10) | Carga |

### `apuntes`

| Columna | Tipo | Descripción |
|---|---|---|
| `id_apunte` | varchar2(25) | Identificador |
| `id_asiento` | varchar2(20) | Asiento al que pertenece |
| `id_cuenta` | varchar2(20) | Cuenta que se mueve |
| `fecha` | date | Fecha del movimiento |
| `tipo` | varchar2(1) | `D` (debe) reduce el saldo; `H` (haber) lo aumenta |
| `importe` | number(18, 2) | Siempre positivo, en la divisa del asiento |
| `concepto` | varchar2(100) | Descripción |
| `id_carga` | number(10) | Carga |
| `linea` | number(10) | Línea en `apuntes.csv` |

### `saldos_mensuales`

| Columna | Tipo | Descripción |
|---|---|---|
| `id_cuenta` | varchar2(20) | Cuenta |
| `periodo` | varchar2(7) | Mes, `AAAA-MM` |
| `saldo_inicial` | number(18, 2) | Saldo al empezar el mes |
| `saldo_final` | number(18, 2) | Saldo al terminar el mes |
| `id_carga` | number(10) | Carga |
| `linea` | number(10) | Línea en `saldos.csv` |

### `tipos_cambio`

| Columna | Tipo | Descripción |
|---|---|---|
| `fecha` | date | Día |
| `divisa` | varchar2(3) | Divisa, incluido el euro, que vale 1 |
| `tipo_a_eur` | number(12, 6) | Euros que vale una unidad de la divisa |
| `id_carga` | number(10) | Carga |
| `linea` | number(10) | Línea en `tipos_cambio.csv` |

## Reporting

Las dos primeras vistas de negocio, saldos y movimientos, solo muestran meses publicados y cuentas de clientes. Las de calidad muestran todos los meses.

### `v_cargas_vigentes`

La carga que vale en cada mes: la última completada. Es la base de las demás vistas.

| Columna | Tipo | Descripción |
|---|---|---|
| `id_carga` | number(10) | Carga vigente |
| `periodo` | varchar2(7) | Mes |
| `fin` | timestamp | Cuándo terminó |
| `filas_leidas` | number(10) | Filas de los ficheros |
| `filas_cargadas` | number(10) | Filas aceptadas |
| `filas_rechazadas` | number(10) | Filas rechazadas |
| `publicada` | varchar2(1) | `S` o `N` |

### `v_rep_saldos_mes`

Una fila por cuenta de cliente y mes.

| Columna | Tipo | Descripción |
|---|---|---|
| `periodo` | varchar2(7) | Mes |
| `fecha_cierre` | date | Último día del mes |
| `id_cuenta` | varchar2(20) | Cuenta |
| `id_cliente` | varchar2(20) | Titular |
| `tipo_cliente` | varchar2(10) | `particular` o `empresa` |
| `pais` | varchar2(2) | País del cliente |
| `divisa` | varchar2(3) | Divisa de la cuenta |
| `saldo_inicial` | number(18, 2) | En la divisa de la cuenta |
| `saldo_final` | number(18, 2) | En la divisa de la cuenta |
| `tipo_a_eur` | number(12, 6) | Tipo de cambio de la fecha de cierre |
| `saldo_final_eur` | number(18, 2) | Saldo final en euros |

### `v_rep_movimientos_mes`

Entradas y salidas agrupadas.

| Columna | Tipo | Descripción |
|---|---|---|
| `periodo` | varchar2(7) | Mes |
| `pais` | varchar2(2) | País del cliente |
| `tipo_cliente` | varchar2(10) | `particular` o `empresa` |
| `divisa` | varchar2(3) | Divisa |
| `concepto` | varchar2(100) | Concepto del apunte |
| `numero_apuntes` | number(10) | Cuántos apuntes agrupa |
| `entradas` | number(18, 2) | Suma del haber, en la divisa |
| `salidas` | number(18, 2) | Suma del debe, en la divisa |
| `entradas_eur` | number(18, 2) | Entradas en euros, al tipo del día de cada apunte |
| `salidas_eur` | number(18, 2) | Salidas en euros, al tipo del día de cada apunte |

### `v_rep_calidad`

Una fila por mes.

| Columna | Tipo | Descripción |
|---|---|---|
| `periodo` | varchar2(7) | Mes |
| `id_carga` | number(10) | Carga vigente |
| `publicada` | varchar2(1) | `S` o `N` |
| `filas_leidas` | number(10) | Filas de los ficheros |
| `filas_cargadas` | number(10) | Filas aceptadas |
| `filas_rechazadas` | number(10) | Filas rechazadas |
| `porcentaje_rechazo` | number(5, 2) | Rechazadas sobre leídas, en porcentaje |

### `v_rep_controles`

Una fila por mes y control.

| Columna | Tipo | Descripción |
|---|---|---|
| `periodo` | varchar2(7) | Mes |
| `control` | varchar2(3) | Código del control |
| `descripcion` | varchar2(100) | Qué comprueba |
| `efecto` | varchar2(7) | `RECHAZA` o `BLOQUEA` |
| `resultado` | varchar2(8) | `CORRECTO` o `FALLIDO` |
| `incidencias` | number(10) | Cuántos registros lo incumplen |

### `v_rep_incidencias`

El detalle: cada registro rechazado y cada motivo de bloqueo.

| Columna | Tipo | Descripción |
|---|---|---|
| `periodo` | varchar2(7) | Mes |
| `control` | varchar2(3) | Código del control |
| `descripcion` | varchar2(100) | Qué comprueba |
| `tipo` | varchar2(32) | `DIRECTO`, `ARRASTRE` o `BLOQUEO` |
| `fichero` | varchar2(30) | Fichero de origen |
| `linea` | number(10) | Línea del fichero |
| `clave` | varchar2(30) | Solo en los bloqueos: cuenta, o fecha y divisa |
| `detalle` | varchar2(200) | Explicación |
