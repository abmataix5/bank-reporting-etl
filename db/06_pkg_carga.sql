create or replace package pkg_carga as
    -- Pasa al modelo los registros validos de una carga y devuelve cuantos son.
    -- Sustituye los datos del periodo: repetir una carga no duplica nada.
    -- No confirma la transaccion: lo decide quien lo llama.
    function cargar_modelo (p_id_carga in etl_cargas.id_carga%type) return pls_integer;
end pkg_carga;
/

create or replace package body pkg_carga as

    procedure borrar_periodo (p_periodo in etl_cargas.periodo%type) is
        v_primer_dia constant date := to_date(p_periodo || '-01', 'YYYY-MM-DD');
    begin
        -- Primero los apuntes, que dependen de los asientos.
        delete from apuntes
         where id_asiento in (select id_asiento from asientos where periodo = p_periodo);
        delete from asientos where periodo = p_periodo;
        delete from saldos_mensuales where periodo = p_periodo;
        delete from tipos_cambio
         where fecha >= v_primer_dia and fecha < add_months(v_primer_dia, 1);
    end borrar_periodo;

    -- Clientes y cuentas son comunes a todos los meses: se actualizan, no se sustituyen.
    -- Solo si el mes que se carga no es anterior al que dejo los datos actuales: repetir
    -- enero en julio no debe devolver a un cliente sus datos de enero.
    function cargar_clientes (
        p_id_carga in etl_cargas.id_carga%type,
        p_periodo  in etl_cargas.periodo%type
    ) return pls_integer is
        v_validos pls_integer;
    begin
        merge into clientes c
        using (
            select id_cliente, tipo, pais, linea,
                   to_date(fecha_alta, 'FXYYYY-MM-DD') as fecha_alta
              from v_stg_clientes_validos
             where id_carga = p_id_carga
        ) s
        on (c.id_cliente = s.id_cliente)
        when matched then update
            set c.tipo = s.tipo,
                c.pais = s.pais,
                c.fecha_alta = s.fecha_alta,
                c.id_carga = p_id_carga,
                c.linea = s.linea
          where p_periodo >= (select e.periodo from etl_cargas e where e.id_carga = c.id_carga)
        when not matched then
            insert (id_cliente, tipo, pais, fecha_alta, id_carga, linea)
            values (s.id_cliente, s.tipo, s.pais, s.fecha_alta, p_id_carga, s.linea);

        -- sql%rowcount no contaria los validos que se han dejado como estaban.
        select count(*) into v_validos from v_stg_clientes_validos where id_carga = p_id_carga;
        return v_validos;
    end cargar_clientes;

    function cargar_cuentas (
        p_id_carga in etl_cargas.id_carga%type,
        p_periodo  in etl_cargas.periodo%type
    ) return pls_integer is
        v_validas pls_integer;
    begin
        merge into cuentas c
        using (
            select id_cuenta, tipo, id_cliente, divisa, estado, linea,
                   to_date(fecha_apertura, 'FXYYYY-MM-DD') as fecha_apertura
              from v_stg_cuentas_validas
             where id_carga = p_id_carga
        ) s
        on (c.id_cuenta = s.id_cuenta)
        when matched then update
            set c.tipo = s.tipo,
                c.id_cliente = s.id_cliente,
                c.divisa = s.divisa,
                c.fecha_apertura = s.fecha_apertura,
                c.estado = s.estado,
                c.id_carga = p_id_carga,
                c.linea = s.linea
          where p_periodo >= (select e.periodo from etl_cargas e where e.id_carga = c.id_carga)
        when not matched then
            insert (id_cuenta, tipo, id_cliente, divisa, fecha_apertura, estado, id_carga, linea)
            values (s.id_cuenta, s.tipo, s.id_cliente, s.divisa, s.fecha_apertura, s.estado,
                    p_id_carga, s.linea);

        select count(*) into v_validas from v_stg_cuentas_validas where id_carga = p_id_carga;
        return v_validas;
    end cargar_cuentas;

    function cargar_apuntes (
        p_id_carga in etl_cargas.id_carga%type,
        p_periodo  in etl_cargas.periodo%type
    ) return pls_integer is
    begin
        -- El asiento no viene en un fichero propio: se deduce de sus apuntes, que tras la
        -- validacion comparten divisa.
        insert into asientos (id_asiento, periodo, divisa, id_carga)
        select id_asiento, p_periodo, min(divisa), p_id_carga
          from v_stg_apuntes_validos
         where id_carga = p_id_carga
         group by id_asiento;

        insert into apuntes
            (id_apunte, id_asiento, id_cuenta, fecha, tipo, importe, concepto, id_carga, linea)
        select id_apunte, id_asiento, id_cuenta, to_date(fecha, 'FXYYYY-MM-DD'), tipo,
               to_number(importe, '9999999999999990.00'), concepto, p_id_carga, linea
          from v_stg_apuntes_validos
         where id_carga = p_id_carga;
        return sql%rowcount;
    end cargar_apuntes;

    function cargar_saldos (p_id_carga in etl_cargas.id_carga%type) return pls_integer is
    begin
        insert into saldos_mensuales
            (id_cuenta, periodo, saldo_inicial, saldo_final, id_carga, linea)
        select id_cuenta, periodo, to_number(saldo_inicial, '9999999999999990.00'),
               to_number(saldo_final, '9999999999999990.00'), p_id_carga, linea
          from v_stg_saldos_validos
         where id_carga = p_id_carga;
        return sql%rowcount;
    end cargar_saldos;

    function cargar_tipos_cambio (p_id_carga in etl_cargas.id_carga%type) return pls_integer is
    begin
        insert into tipos_cambio (fecha, divisa, tipo_a_eur, id_carga, linea)
        select to_date(fecha, 'FXYYYY-MM-DD'), divisa, to_number(tipo_a_eur, '999990.000000'),
               p_id_carga, linea
          from v_stg_tipos_cambio_validos
         where id_carga = p_id_carga;
        return sql%rowcount;
    end cargar_tipos_cambio;

    function cargar_modelo (p_id_carga in etl_cargas.id_carga%type) return pls_integer is
        v_periodo  etl_cargas.periodo%type;
        v_cargadas pls_integer;
    begin
        select periodo into v_periodo from etl_cargas where id_carga = p_id_carga;

        borrar_periodo(v_periodo);
        -- El orden sigue las claves foraneas: cliente, cuenta y despues lo que depende de ella.
        v_cargadas := cargar_clientes(p_id_carga, v_periodo);
        v_cargadas := v_cargadas + cargar_cuentas(p_id_carga, v_periodo);
        v_cargadas := v_cargadas + cargar_apuntes(p_id_carga, v_periodo);
        v_cargadas := v_cargadas + cargar_saldos(p_id_carga);
        v_cargadas := v_cargadas + cargar_tipos_cambio(p_id_carga);
        return v_cargadas;
    end cargar_modelo;

end pkg_carga;
/
