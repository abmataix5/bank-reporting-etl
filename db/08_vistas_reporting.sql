-- Vistas para los informes. Las de negocio solo muestran meses publicados y cuentas de
-- clientes; las de calidad muestran todos los meses, tambien los bloqueados.

-- La carga que vale en cada mes: la ultima que termino bien. Un intento fallido posterior
-- no cambia nada, porque tampoco cambio los datos.
create or replace view v_cargas_vigentes as
select c.id_carga, c.periodo, c.fin, c.filas_leidas, c.filas_cargadas, c.filas_rechazadas,
       c.publicada
  from etl_cargas c
 where c.id_carga = (
        select max(u.id_carga) from etl_cargas u
         where u.periodo = c.periodo and u.estado = 'COMPLETADA')
/

-- Una fila por cuenta y mes. Los saldos se convierten con el tipo del ultimo dia del mes.
create or replace view v_rep_saldos_mes as
select s.periodo,
       t.fecha as fecha_cierre,
       cu.id_cuenta,
       cl.id_cliente,
       cl.tipo as tipo_cliente,
       cl.pais,
       cu.divisa,
       s.saldo_inicial,
       s.saldo_final,
       t.tipo_a_eur,
       cast(round(s.saldo_final * t.tipo_a_eur, 2) as number(18, 2)) as saldo_final_eur
  from saldos_mensuales s
  join v_cargas_vigentes v on v.id_carga = s.id_carga and v.publicada = 'S'
  join cuentas cu on cu.id_cuenta = s.id_cuenta
  join clientes cl on cl.id_cliente = cu.id_cliente
  join tipos_cambio t
    on t.fecha = last_day(to_date(s.periodo, 'YYYY-MM')) and t.divisa = cu.divisa
 where cu.tipo = 'cliente'
/

-- Entradas (haber) y salidas (debe). Cada apunte se convierte con el tipo de su dia y se
-- redondea antes de sumar: asi el total es siempre la suma de lo que se ve en el detalle.
create or replace view v_rep_movimientos_mes as
select periodo, pais, tipo_cliente, divisa, concepto,
       cast(count(*) as number(10)) as numero_apuntes,
       cast(sum(case tipo when 'H' then importe else 0 end) as number(18, 2)) as entradas,
       cast(sum(case tipo when 'D' then importe else 0 end) as number(18, 2)) as salidas,
       cast(sum(case tipo when 'H' then importe_eur else 0 end) as number(18, 2)) as entradas_eur,
       cast(sum(case tipo when 'D' then importe_eur else 0 end) as number(18, 2)) as salidas_eur
  from (
        select v.periodo, cl.pais, cl.tipo as tipo_cliente, cu.divisa, a.concepto, a.tipo,
               a.importe, round(a.importe * t.tipo_a_eur, 2) as importe_eur
          from apuntes a
          join v_cargas_vigentes v on v.id_carga = a.id_carga and v.publicada = 'S'
          join cuentas cu on cu.id_cuenta = a.id_cuenta
          join clientes cl on cl.id_cliente = cu.id_cliente
          join tipos_cambio t on t.fecha = a.fecha and t.divisa = cu.divisa
         where cu.tipo = 'cliente'
       )
 group by periodo, pais, tipo_cliente, divisa, concepto
/

-- Una fila por mes: cuanto se ha leido, cargado y rechazado, y si se ha publicado.
create or replace view v_rep_calidad as
select periodo, id_carga, publicada, filas_leidas, filas_cargadas, filas_rechazadas,
       cast(round(100 * filas_rechazadas / nullif(filas_leidas, 0), 2) as number(5, 2))
           as porcentaje_rechazo
  from v_cargas_vigentes
/

-- Una fila por mes y control, tambien los que no han encontrado nada.
create or replace view v_rep_controles as
select v.periodo, r.control, c.descripcion, c.efecto, r.resultado, r.incidencias
  from etl_controles r
  join v_cargas_vigentes v on v.id_carga = r.id_carga
  join etl_catalogo_controles c on c.control = r.control
/

-- El detalle: cada registro rechazado y cada motivo de bloqueo.
create or replace view v_rep_incidencias as
select v.periodo, r.control, c.descripcion, r.tipo, r.fichero, r.linea,
       cast(null as varchar2(30 char)) as clave, r.motivo as detalle
  from etl_rechazos r
  join v_cargas_vigentes v on v.id_carga = r.id_carga
  join etl_catalogo_controles c on c.control = r.control
union all
select v.periodo, i.control, c.descripcion, 'BLOQUEO', i.fichero, i.linea, i.clave, i.detalle
  from etl_incidencias i
  join v_cargas_vigentes v on v.id_carga = i.id_carga
  join etl_catalogo_controles c on c.control = i.control
/
