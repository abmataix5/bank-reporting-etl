-- Registros de staging que ningun control ha rechazado (todavia).
-- Cada control lee de aqui: asi un registro se rechaza una sola vez, por lo primero que
-- incumple, y al terminar la validacion queda exactamente lo que debe pasar al modelo.

create or replace view v_stg_clientes_validos as
select s.*
  from stg_clientes s
 where not exists (
        select 1 from etl_rechazos r
         where r.id_carga = s.id_carga and r.fichero = 'clientes.csv' and r.linea = s.linea)
/

create or replace view v_stg_cuentas_validas as
select s.*
  from stg_cuentas s
 where not exists (
        select 1 from etl_rechazos r
         where r.id_carga = s.id_carga and r.fichero = 'cuentas.csv' and r.linea = s.linea)
/

create or replace view v_stg_apuntes_validos as
select s.*
  from stg_apuntes s
 where not exists (
        select 1 from etl_rechazos r
         where r.id_carga = s.id_carga and r.fichero = 'apuntes.csv' and r.linea = s.linea)
/

create or replace view v_stg_saldos_validos as
select s.*
  from stg_saldos s
 where not exists (
        select 1 from etl_rechazos r
         where r.id_carga = s.id_carga and r.fichero = 'saldos.csv' and r.linea = s.linea)
/

create or replace view v_stg_tipos_cambio_validos as
select s.*
  from stg_tipos_cambio s
 where not exists (
        select 1 from etl_rechazos r
         where r.id_carga = s.id_carga and r.fichero = 'tipos_cambio.csv' and r.linea = s.linea)
/
