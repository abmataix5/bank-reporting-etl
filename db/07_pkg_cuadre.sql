create or replace package pkg_cuadre as
    -- Comprueba que un mes ya cargado en el modelo cuadra. Devuelve 'S' si se puede publicar.
    -- No confirma la transaccion: lo decide quien lo llama.
    function cuadrar (p_id_carga in etl_cargas.id_carga%type) return etl_cargas.publicada%type;
end pkg_cuadre;
/

create or replace package body pkg_cuadre as

    c_formato constant varchar2(30) := 'FM9999999999999990.00';

    procedure c07_saldos (p_id_carga in etl_cargas.id_carga%type) is
    begin
        -- Se parte de las cuentas y no de los saldos: una cuenta sin saldo tambien es un
        -- descuadre, y partiendo de los saldos no se veria.
        insert into etl_incidencias (id_carga, control, clave, fichero, linea, detalle)
        select p_id_carga, 'C07', id_cuenta, 'saldos.csv', linea,
               case
                   when linea is null then 'La cuenta no tiene saldo en el mes'
                   else 'Saldo inicial ' || to_char(saldo_inicial, c_formato)
                        || ' más movimientos ' || to_char(movimientos, c_formato)
                        || ' son ' || to_char(saldo_inicial + movimientos, c_formato)
                        || ', y el fichero dice ' || to_char(saldo_final, c_formato)
               end
          from (
                select c.id_cuenta, s.linea, s.saldo_inicial, s.saldo_final,
                       nvl(m.movimientos, 0) as movimientos
                  from v_stg_cuentas_validas c
                  left join saldos_mensuales s
                    on s.id_carga = c.id_carga and s.id_cuenta = c.id_cuenta
                  left join (
                        select id_cuenta,
                               sum(case tipo when 'H' then importe else -importe end) as movimientos
                          from apuntes
                         where id_carga = p_id_carga
                         group by id_cuenta
                       ) m on m.id_cuenta = c.id_cuenta
                 where c.id_carga = p_id_carga
               )
         where linea is null
            or saldo_inicial + movimientos <> saldo_final;
    end c07_saldos;

    procedure c08_tipos_cambio (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_incidencias (id_carga, control, clave, fichero, linea, detalle)
        select p_id_carga, 'C08', to_char(n.fecha, 'YYYY-MM-DD') || ' ' || n.divisa,
               'tipos_cambio.csv', null, 'Falta el tipo de cambio de esa fecha y divisa'
          from (
                -- Cada movimiento se convierte con el tipo de su dia...
                select a.fecha, s.divisa
                  from apuntes a
                  join asientos s on s.id_asiento = a.id_asiento
                 where a.id_carga = p_id_carga
                union
                -- ...y cada saldo, con el del ultimo dia del mes.
                select last_day(to_date(s.periodo, 'YYYY-MM')), c.divisa
                  from saldos_mensuales s
                  join cuentas c on c.id_cuenta = s.id_cuenta
                 where s.id_carga = p_id_carga
               ) n
         where not exists (
                select 1 from tipos_cambio t
                 where t.fecha = n.fecha and t.divisa = n.divisa);
    end c08_tipos_cambio;

    procedure anotar_resultados (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_controles (id_carga, control, resultado, incidencias)
        select p_id_carga, c.control,
               case when count(i.clave) = 0 then 'CORRECTO' else 'FALLIDO' end,
               count(i.clave)
          from etl_catalogo_controles c
          left join etl_incidencias i
            on i.id_carga = p_id_carga and i.control = c.control
         where c.efecto = 'BLOQUEA'
         group by c.control;
    end anotar_resultados;

    function cuadrar (p_id_carga in etl_cargas.id_carga%type) return etl_cargas.publicada%type is
        v_incidencias pls_integer;
    begin
        c07_saldos(p_id_carga);
        c08_tipos_cambio(p_id_carga);
        anotar_resultados(p_id_carga);

        select count(*) into v_incidencias from etl_incidencias where id_carga = p_id_carga;
        return case when v_incidencias = 0 then 'S' else 'N' end;
    end cuadrar;

end pkg_cuadre;
/
