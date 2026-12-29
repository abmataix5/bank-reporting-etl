create or replace package pkg_validacion as
    -- Aplica a una carga los controles que rechazan registros y anota el resultado.
    -- No confirma la transaccion: lo decide quien lo llama.
    procedure validar (p_id_carga in etl_cargas.id_carga%type);
end pkg_validacion;
/

create or replace package body pkg_validacion as

    c_clientes     constant etl_rechazos.fichero%type := 'clientes.csv';
    c_cuentas      constant etl_rechazos.fichero%type := 'cuentas.csv';
    c_apuntes      constant etl_rechazos.fichero%type := 'apuntes.csv';
    c_saldos       constant etl_rechazos.fichero%type := 'saldos.csv';
    c_tipos_cambio constant etl_rechazos.fichero%type := 'tipos_cambio.csv';

    -- El contrato de los ficheros: punto decimal y numero fijo de decimales.
    c_importe      constant varchar2(30) := '^\d{1,16}\.\d{2}$';
    c_saldo        constant varchar2(30) := '^-?\d{1,16}\.\d{2}$';
    c_tipo_cambio  constant varchar2(30) := '^\d{1,6}\.\d{6}$';
    c_cero         constant varchar2(30) := '^0+\.0+$';
    c_divisa       constant varchar2(30) := '^[A-Z]{3}$';
    c_pais         constant varchar2(30) := '^[A-Z]{2}$';

    procedure c01_campos_obligatorios (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, fichero, linea, 'C01', 'DIRECTO',
               'Campos sin informar: ' || rtrim(faltan, ', ')
          from (
                select c_clientes as fichero, linea,
                       nvl2(id_cliente, null, 'id_cliente, ')
                       || nvl2(tipo, null, 'tipo, ')
                       || nvl2(pais, null, 'pais, ')
                       || nvl2(fecha_alta, null, 'fecha_alta, ') as faltan
                  from stg_clientes
                 where id_carga = p_id_carga
                union all
                select c_cuentas, linea,
                       nvl2(id_cuenta, null, 'id_cuenta, ')
                       || nvl2(tipo, null, 'tipo, ')
                       -- Las cuentas internas son del banco: es normal que no tengan cliente.
                       || case when id_cliente is null and tipo <> 'interna' then 'id_cliente, ' end
                       || nvl2(divisa, null, 'divisa, ')
                       || nvl2(fecha_apertura, null, 'fecha_apertura, ')
                       || nvl2(estado, null, 'estado, ')
                  from stg_cuentas
                 where id_carga = p_id_carga
                union all
                select c_apuntes, linea,
                       nvl2(id_apunte, null, 'id_apunte, ')
                       || nvl2(id_asiento, null, 'id_asiento, ')
                       || nvl2(id_cuenta, null, 'id_cuenta, ')
                       || nvl2(fecha, null, 'fecha, ')
                       || nvl2(tipo, null, 'tipo, ')
                       || nvl2(importe, null, 'importe, ')
                       || nvl2(divisa, null, 'divisa, ')
                       || nvl2(concepto, null, 'concepto, ')
                  from stg_apuntes
                 where id_carga = p_id_carga
                union all
                select c_saldos, linea,
                       nvl2(id_cuenta, null, 'id_cuenta, ')
                       || nvl2(periodo, null, 'periodo, ')
                       || nvl2(saldo_inicial, null, 'saldo_inicial, ')
                       || nvl2(saldo_final, null, 'saldo_final, ')
                  from stg_saldos
                 where id_carga = p_id_carga
                union all
                select c_tipos_cambio, linea,
                       nvl2(fecha, null, 'fecha, ')
                       || nvl2(divisa, null, 'divisa, ')
                       || nvl2(tipo_a_eur, null, 'tipo_a_eur, ')
                  from stg_tipos_cambio
                 where id_carga = p_id_carga
               )
         where faltan is not null;
    end c01_campos_obligatorios;

    -- FX exige el formato exacto: sin el, Oracle aceptaria tambien 2026-1-5.
    procedure c02_formatos_y_valores (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, fichero, linea, 'C02', 'DIRECTO', motivo
          from (
                select c_clientes as fichero, linea,
                       case
                           when validate_conversion(fecha_alta as date, 'FXYYYY-MM-DD') = 0
                               then 'Fecha de alta no válida: ' || substr(fecha_alta, 1, 50)
                           when tipo not in ('particular', 'empresa')
                               then 'Tipo de cliente no admitido: ' || substr(tipo, 1, 50)
                           when not regexp_like(pais, c_pais)
                               then 'País no válido: ' || substr(pais, 1, 50)
                       end as motivo
                  from v_stg_clientes_validos
                 where id_carga = p_id_carga
                union all
                select c_cuentas, linea,
                       case
                           when validate_conversion(fecha_apertura as date, 'FXYYYY-MM-DD') = 0
                               then 'Fecha de apertura no válida: '
                                    || substr(fecha_apertura, 1, 50)
                           when tipo not in ('cliente', 'interna')
                               then 'Tipo de cuenta no admitido: ' || substr(tipo, 1, 50)
                           when tipo = 'interna' and id_cliente is not null
                               then 'Una cuenta interna no puede tener cliente'
                           when estado not in ('activa', 'cerrada')
                               then 'Estado de cuenta no admitido: ' || substr(estado, 1, 50)
                           when not regexp_like(divisa, c_divisa)
                               then 'Divisa no válida: ' || substr(divisa, 1, 50)
                       end
                  from v_stg_cuentas_validas
                 where id_carga = p_id_carga
                union all
                select c_apuntes, linea,
                       case
                           when validate_conversion(fecha as date, 'FXYYYY-MM-DD') = 0
                               then 'Fecha no válida: ' || substr(fecha, 1, 50)
                           when not regexp_like(importe, c_importe)
                               then 'Importe con formato no válido: ' || substr(importe, 1, 50)
                           when regexp_like(importe, c_cero)
                               then 'El importe debe ser mayor que cero'
                           when tipo not in ('D', 'H')
                               then 'Tipo de apunte no admitido: ' || substr(tipo, 1, 50)
                       end
                  from v_stg_apuntes_validos
                 where id_carga = p_id_carga
                union all
                select c_saldos, linea,
                       case
                           when not regexp_like(saldo_inicial, c_saldo)
                               then 'Saldo inicial no válido: ' || substr(saldo_inicial, 1, 50)
                           when not regexp_like(saldo_final, c_saldo)
                               then 'Saldo final no válido: ' || substr(saldo_final, 1, 50)
                       end
                  from v_stg_saldos_validos
                 where id_carga = p_id_carga
                union all
                select c_tipos_cambio, linea,
                       case
                           when validate_conversion(fecha as date, 'FXYYYY-MM-DD') = 0
                               then 'Fecha no válida: ' || substr(fecha, 1, 50)
                           when not regexp_like(tipo_a_eur, c_tipo_cambio)
                               then 'Tipo de cambio no válido: ' || substr(tipo_a_eur, 1, 50)
                           when regexp_like(tipo_a_eur, c_cero)
                               then 'El tipo de cambio debe ser mayor que cero'
                           when not regexp_like(divisa, c_divisa)
                               then 'Divisa no válida: ' || substr(divisa, 1, 50)
                       end
                  from v_stg_tipos_cambio_validos
                 where id_carga = p_id_carga
               )
         where motivo is not null;
    end c02_formatos_y_valores;

    procedure c03_repetidos (
        p_id_carga in etl_cargas.id_carga%type,
        p_periodo  in etl_cargas.periodo%type
    ) is
    begin
        -- El primero se acepta y los siguientes se rechazan.
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, fichero, linea, 'C03', 'DIRECTO', 'Repetido en el fichero: ' || clave
          from (
                select fichero, linea, clave,
                       row_number() over (partition by fichero, clave order by linea) as orden
                  from (
                        select c_clientes as fichero, linea, id_cliente as clave
                          from v_stg_clientes_validos where id_carga = p_id_carga
                        union all
                        select c_cuentas, linea, id_cuenta
                          from v_stg_cuentas_validas where id_carga = p_id_carga
                        union all
                        select c_apuntes, linea, id_apunte
                          from v_stg_apuntes_validos where id_carga = p_id_carga
                        union all
                        select c_saldos, linea, id_cuenta
                          from v_stg_saldos_validos where id_carga = p_id_carga
                        union all
                        select c_tipos_cambio, linea, fecha || ' ' || divisa
                          from v_stg_tipos_cambio_validos where id_carga = p_id_carga
                       )
               )
         where orden > 1;

        -- Los apuntes del propio periodo no cuentan: esta carga los va a sustituir.
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, c_apuntes, v.linea, 'C03', 'DIRECTO',
               'Ya cargado en ' || s.periodo || ': ' || v.id_apunte
          from v_stg_apuntes_validos v
          join apuntes a on a.id_apunte = v.id_apunte
          join asientos s on s.id_asiento = a.id_asiento
         where v.id_carga = p_id_carga
           and s.periodo <> p_periodo;
    end c03_repetidos;

    procedure c04_referencias (p_id_carga in etl_cargas.id_carga%type) is
        c_motivo_cuenta constant etl_rechazos.motivo%type :=
            'La cuenta no existe o se ha rechazado: ';
    begin
        -- Primero las cuentas: si se rechaza una, arrastra a sus apuntes y a su saldo.
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, c_cuentas, v.linea, 'C04', 'DIRECTO',
               'El cliente no existe o se ha rechazado: ' || substr(v.id_cliente, 1, 50)
          from v_stg_cuentas_validas v
         where v.id_carga = p_id_carga
           and v.tipo = 'cliente'
           and not exists (
                select 1 from v_stg_clientes_validos c
                 where c.id_carga = v.id_carga and c.id_cliente = v.id_cliente);

        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, fichero, linea, 'C04', 'DIRECTO',
               c_motivo_cuenta || substr(id_cuenta, 1, 50)
          from (
                select c_apuntes as fichero, linea, id_cuenta
                  from v_stg_apuntes_validos where id_carga = p_id_carga
                union all
                select c_saldos, linea, id_cuenta
                  from v_stg_saldos_validos where id_carga = p_id_carga
               ) v
         where not exists (
                select 1 from v_stg_cuentas_validas c
                 where c.id_carga = p_id_carga and c.id_cuenta = v.id_cuenta);
    end c04_referencias;

    procedure c05_divisa_de_la_cuenta (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, c_apuntes, v.linea, 'C05', 'DIRECTO',
               'Apunte en ' || substr(v.divisa, 1, 50) || ' y cuenta en ' || c.divisa
          from v_stg_apuntes_validos v
          join v_stg_cuentas_validas c on c.id_carga = v.id_carga and c.id_cuenta = v.id_cuenta
         where v.id_carga = p_id_carga
           and v.divisa <> c.divisa;
    end c05_divisa_de_la_cuenta;

    procedure c09_fecha_del_periodo (
        p_id_carga in etl_cargas.id_carga%type,
        p_periodo  in etl_cargas.periodo%type
    ) is
    begin
        -- El formato ya esta comprobado, asi que basta comparar AAAA-MM como texto.
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, fichero, linea, 'C09', 'DIRECTO',
               'No pertenece a ' || p_periodo || ': ' || substr(fecha, 1, 50)
          from (
                select c_apuntes as fichero, linea, fecha, substr(fecha, 1, 7) as periodo
                  from v_stg_apuntes_validos where id_carga = p_id_carga
                union all
                select c_saldos, linea, periodo, periodo
                  from v_stg_saldos_validos where id_carga = p_id_carga
                union all
                select c_tipos_cambio, linea, fecha, substr(fecha, 1, 7)
                  from v_stg_tipos_cambio_validos where id_carga = p_id_carga
               )
         where periodo <> p_periodo;
    end c09_fecha_del_periodo;

    -- Un asiento al que le falta un apunte ya no cuadra: se rechaza entero.
    procedure arrastrar_asientos (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, c_apuntes, v.linea, r.control, 'ARRASTRE',
               'Su asiento tiene rechazado el apunte de la línea ' || r.linea
          from v_stg_apuntes_validos v
          join (
                select s.id_asiento,
                       min(r.linea) as linea,
                       min(r.control) keep (dense_rank first order by r.linea) as control
                  from etl_rechazos r
                  join stg_apuntes s on s.id_carga = r.id_carga and s.linea = r.linea
                 where r.id_carga = p_id_carga
                   and r.fichero = c_apuntes
                 group by s.id_asiento
               ) r on r.id_asiento = v.id_asiento
         where v.id_carga = p_id_carga;
    end arrastrar_asientos;

    procedure c06_asientos_cuadrados (p_id_carga in etl_cargas.id_carga%type) is
    begin
        insert into etl_rechazos (id_carga, fichero, linea, control, tipo, motivo)
        select p_id_carga, c_apuntes, v.linea, 'C06', 'DIRECTO',
               case
                   when a.divisas > 1 then 'El asiento mezcla divisas'
                   else 'Debe ' || to_char(a.debe, 'FM9999999999999990.00')
                        || ' y haber ' || to_char(a.haber, 'FM9999999999999990.00')
               end
          from v_stg_apuntes_validos v
          join (
                select id_asiento,
                       count(distinct divisa) as divisas,
                       sum(case tipo when 'D' then importe else 0 end) as debe,
                       sum(case tipo when 'H' then importe else 0 end) as haber
                  from (
                        -- En la mascara, el punto es siempre decimal, sea cual sea el idioma
                        -- de la sesion. Y si el optimizador convirtiera antes de filtrar, un
                        -- importe ya rechazado daria null en vez de un error.
                        select id_asiento, tipo, divisa,
                               to_number(importe default null on conversion error,
                                         '9999999999999990.00') as importe
                          from v_stg_apuntes_validos
                         where id_carga = p_id_carga
                       )
                 group by id_asiento
               ) a on a.id_asiento = v.id_asiento
         where v.id_carga = p_id_carga
           and (a.divisas > 1 or a.debe <> a.haber);
    end c06_asientos_cuadrados;

    procedure anotar_resultados (p_id_carga in etl_cargas.id_carga%type) is
    begin
        -- Se anotan tambien los controles sin incidencias: demuestra que se han ejecutado.
        insert into etl_controles (id_carga, control, resultado, incidencias)
        select p_id_carga, c.column_value,
               case when count(r.linea) = 0 then 'CORRECTO' else 'FALLIDO' end,
               count(r.linea)
          from table(sys.odcivarchar2list('C01', 'C02', 'C03', 'C04', 'C05', 'C06', 'C09')) c
          left join etl_rechazos r
            on r.id_carga = p_id_carga and r.control = c.column_value and r.tipo = 'DIRECTO'
         group by c.column_value;
    end anotar_resultados;

    procedure validar (p_id_carga in etl_cargas.id_carga%type) is
        v_periodo etl_cargas.periodo%type;
    begin
        select periodo into v_periodo from etl_cargas where id_carga = p_id_carga;

        c01_campos_obligatorios(p_id_carga);
        c02_formatos_y_valores(p_id_carga);
        c03_repetidos(p_id_carga, v_periodo);
        c04_referencias(p_id_carga);
        c05_divisa_de_la_cuenta(p_id_carga);
        c09_fecha_del_periodo(p_id_carga, v_periodo);
        -- C06 va al final: solo tiene sentido cuadrar asientos que siguen completos.
        arrastrar_asientos(p_id_carga);
        c06_asientos_cuadrados(p_id_carga);

        anotar_resultados(p_id_carga);
    end validar;

end pkg_validacion;
/
