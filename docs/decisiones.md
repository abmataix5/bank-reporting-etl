# Decisiones técnicas

Por qué el proyecto es como es, qué se descartó y qué limitaciones tiene.

## Datos

### Staging guarda todo como texto

Si las columnas tuvieran su tipo, Oracle rechazaría un `30 de febrero` al insertarlo, y con él la carga entera, sin poder explicar qué línea falló. Como texto entra todo, y los controles deciden después.

### Importes exactos de principio a fin

`Decimal` en Python y `NUMBER(18, 2)` en Oracle, nunca `float`. Un `float` guarda aproximaciones: comparando el debe y el haber de los 11.400 asientos correctos que genera el proyecto, dos aparecen descuadrados sin estarlo. Aceptar una tolerancia taparía descuadres reales.

### Cada dato recuerda de dónde viene

Las tablas del modelo guardan la carga y la línea del fichero. Ocupa algo más, pero permite responder a la pregunta del proyecto: de dónde sale cada cifra.

### La divisa está en el asiento, no en cada apunte

Así un asiento no puede mezclar divisas, ni siquiera por un error en el código.

## Carga

### Una sola transacción

Staging, validación, modelo y cuadre se confirman juntos. Si algo falla, el mes queda como estaba. El registro del inicio se confirma aparte, para que quede constancia incluso si el proceso se corta.

### Repetir un mes lo sustituye

Los movimientos, saldos y tipos de cambio del mes se borran y se vuelven a insertar. Los clientes y las cuentas se actualizan, salvo que ya tengan datos de un mes posterior: repetir enero en julio no debe devolver a un cliente su país antiguo.

### Las reglas de negocio están en PL/SQL

Los datos ya están en Oracle: validarlos allí, en bloque, evita sacarlos y devolverlos. Python lee ficheros, coordina y decide cuándo confirmar. El coste es tener dos lenguajes, y se compensa porque los tests recorren los dos.

## Controles

### Se rechaza el asiento completo

Sin uno de sus apuntes, un asiento ya no cuadra. Se distingue el apunte con el error (`DIRECTO`) de los que caen con él (`ARRASTRE`), para no culpar a registros correctos.

### Rechazar no es lo mismo que bloquear

Un registro erróneo se aparta y el resto del mes sirve. Un saldo que no cuadra pone en duda el mes entero, así que no se publica, aunque la diferencia sea de un céntimo: mientras no se sepa de dónde sale, tampoco se sabe si es lo único que falla.

### La base de datos repite parte de los controles

Las claves y restricciones del modelo impedirían guardar un dato incorrecto aunque un control tuviera un fallo. También garantizan que las filas leídas sean las cargadas más las rechazadas: si no, la carga no puede completarse.

## Informes

### Dos tipos de cambio

Los movimientos se convierten con el tipo de su día y los saldos, con el del cierre de mes. Por eso, en euros, el saldo inicial más los movimientos no da exactamente el saldo final: la diferencia se debe a la variación del cambio.

### Se redondea antes de sumar

El total coincide siempre con la suma de las líneas que se ven. A cambio, puede diferir en céntimos de convertir el total de una vez.

## Tests

### Los datos traen su propia hoja de respuestas

El generador anota cada error que introduce, y los tests exigen que se detecten esos y ninguno más. Además, un comprobador independiente aplica los controles en Python sobre los mismos ficheros: dos implementaciones distintas tienen que coincidir.

### Los tests usan Oracle de verdad

Sustituirlo por otra base de datos o por simulaciones dejaría sin probar el PL/SQL, las restricciones y las transacciones. Usan su propio usuario, así que no pueden borrar los datos de la aplicación.

## Limitaciones conocidas

- **Continuidad entre meses:** ningún control comprueba que el saldo final de un mes sea el inicial del siguiente.
- **Cargas simultáneas:** el proceso está pensado para una carga cada vez. No se ha probado con dos a la vez.
- **Cambios de esquema:** los scripts crean las tablas, pero no migran las que ya existen. Con datos reales haría falta una herramienta de migraciones.
- **Crecimiento:** staging conserva todas las cargas. Habría que definir cuánto tiempo se guardan y borrar las antiguas.
- **Volumen:** está probado con unas 5.000 filas al mes. Con cien veces más, convendría particionar `apuntes` por mes y revisar la carga de staging.
- **Seguridad:** las contraseñas están en un fichero `.env` y un solo usuario crea, carga y consulta. En producción harían falta un gestor de secretos y usuarios separados para cada función.
- **Realismo:** los datos y los controles son didácticos y no reproducen ninguna normativa.
