# Guía operativa

Qué hacer cada mes y cómo actuar si algo falla. Todos los comandos se ejecutan desde la carpeta del proyecto, con el entorno virtual activado.

## La carga de cada mes

```bash
docker compose up -d --wait
python -m etl.cargar data/con_errores/2026-01
echo $?
python -m etl.exportar
```

El número que muestra `echo $?` dice qué hacer:

| Código | Significa | Qué hacer |
|---|---|---|
| 0 | Mes publicado | Revisar los [registros rechazados](#hay-registros-rechazados), si los hay |
| 1 | La carga ha fallado y no ha cambiado nada | Ir a [La carga ha fallado](#la-carga-ha-fallado) |
| 3 | Mes cargado, pero no cuadra y no se publica | Ir a [El mes no se ha publicado](#el-mes-no-se-ha-publicado) |

## Tres reglas

1. **No se corrigen datos a mano en la base de datos.** Se pide un fichero corregido y se vuelve a cargar. Si no, la cifra del informe dejaría de coincidir con su fichero.
2. **Repetir una carga es seguro.** Sustituye los datos de ese mes y no toca los demás.
3. **Un mes bloqueado no se publica a la fuerza.** No existe esa opción a propósito.

## Consultar la base de datos

Abre una sesión de SQL*Plus con el usuario de la aplicación. Se sale con `exit`:

```bash
docker compose exec -e NLS_LANG=.AL32UTF8 oracle bash -c 'sqlplus -s "$APP_USER/$APP_USER_PASSWORD@//localhost/FREEPDB1"'
```

Para que los resultados se lean mejor, escribe primero:

```sql
set markup csv on
```

Las últimas cargas:

```sql
select id_carga, periodo, estado, publicada, filas_leidas, filas_rechazadas, mensaje_error
  from etl_cargas
 order by id_carga desc
 fetch first 10 rows only;
```

## La carga ha fallado

El motivo aparece en pantalla y en `mensaje_error`. Los datos anteriores de ese mes siguen intactos.

| Mensaje | Causa | Solución |
|---|---|---|
| `No such file or directory` | Falta un fichero o la ruta está mal | Comprobar que la carpeta tiene los cinco CSV |
| `La carpeta debe llamarse como el periodo` | La carpeta no se llama `AAAA-MM` | Corregir la ruta |
| `la cabecera debe ser...` | Han cambiado las columnas | Avisar a quien genera el fichero |
| `tiene N campos y se esperaban M` | Línea cortada o con una coma de más | Pedir el fichero de nuevo |
| `no esta codificado en UTF-8` | Se ha guardado con otra codificación, a menudo al abrirlo con Excel | Pedir el original, sin abrirlo |
| `Faltan variables en .env` | Configuración incompleta | Compararla con `.env.example` |
| `DPY-6005` | Oracle no está arrancado | `docker compose up -d --wait` |
| `ORA-01017` | La contraseña de `.env` no es la de la base de datos | Ver [Cambiar las contraseñas](#cambiar-las-contraseñas) |
| `ORA-00001` y `PK_ASIENTOS` | Un asiento usa un identificador de otro mes | Pedir el fichero corregido |

Una vez resuelto, basta con repetir la carga.

### La carga se ha quedado en `EN_CURSO`

El proceso se cortó: se cerró la terminal, se apagó el equipo o cayó la conexión. Oracle deshizo lo que estaba a medias, así que no quedó ninguna fila.

Comprueba que no sigue ejecutándose y repite la carga. La fila antigua se queda en `EN_CURSO` como constancia de la interrupción y no afecta a nada.

## El mes no se ha publicado

Los datos están cargados para poder investigarlos, pero los informes de negocio no los muestran. Si el mes ya estaba publicado, deja de mostrarse hasta que se corrija.

El motivo, con las cifras:

```sql
select control, clave, fichero, linea, detalle
  from v_rep_incidencias
 where periodo = '2026-02' and tipo = 'BLOQUEO';
```

**C07: un saldo no cuadra.** Primero hay que mirar si el mes tiene asientos rechazados de esa cuenta: es la causa más habitual, porque el saldo del fichero sí los incluye. Si no los hay, estos son los movimientos que se han sumado:

```sql
select fecha, tipo, importe, concepto, linea
  from apuntes
 where id_cuenta = 'CTA000250'
   and fecha >= date '2026-02-01' and fecha < date '2026-03-01'
 order by fecha, linea;
```

La columna `linea` lleva a cada movimiento en `apuntes.csv`, para compararlo con el origen.

**C08: falta un tipo de cambio.** `clave` indica la fecha y la divisa. Puede que no venga en el fichero o que se haya rechazado por su formato.

En los dos casos, se pide el fichero corregido y se repite la carga del mes.

## Hay registros rechazados

No impiden publicar el mes, pero hay que devolverlos a su origen con el motivo:

```sql
select fichero, linea, control, tipo, detalle
  from v_rep_incidencias
 where periodo = '2026-01' and tipo <> 'BLOQUEO'
 order by fichero, linea;
```

Conviene empezar por los `DIRECTO`, que son los que tienen el error. Los `ARRASTRE` son correctos y entrarán solos cuando se corrija el otro apunte de su asiento.

## Tareas menos frecuentes

### Actualizar el esquema

```bash
python -m etl.crear_esquema
```

Actualiza vistas y paquetes y crea las tablas que falten. **No modifica las tablas que ya existen**: si cambia una columna, hay que escribir el `alter table` o, en desarrollo, borrar la base de datos y volver a cargar.

### Cambiar las contraseñas

Las de `.env` solo se aplican al crear la base de datos. En desarrollo, lo más sencillo es crearla de nuevo. **Este comando borra todos los datos**:

```bash
docker compose down -v
docker compose up -d --wait
python -m etl.crear_esquema
```

Después hay que volver a cargar todos los meses.
