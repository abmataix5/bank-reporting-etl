#!/bin/bash
# La imagen ejecuta esta carpeta una sola vez, al crear la base de datos.
# Los tests borran tablas: con su propio usuario no pueden tocar los datos de la aplicacion.
set -euo pipefail

# Utilidad de la propia imagen: da los mismos permisos que al usuario de la aplicacion.
createAppUser "${TEST_USER}" "${TEST_USER_PASSWORD}"
