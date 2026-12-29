-- Modelo contable: solo datos ya validados, con sus tipos y restricciones.
-- Las restricciones repiten parte de los controles a proposito: si un control tuviera un
-- fallo, la base de datos impediria igualmente guardar el dato incorrecto.
-- id_carga y linea permiten volver desde cualquier cifra hasta el fichero original.

create table if not exists clientes (
    id_cliente varchar2(20 char) not null,
    tipo       varchar2(10 char) not null,
    pais       varchar2(2 char)  not null,
    fecha_alta date              not null,
    id_carga   number(10)        not null,
    linea      number(10)        not null,
    constraint pk_clientes primary key (id_cliente),
    constraint fk_clientes_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint ck_clientes_tipo check (tipo in ('particular', 'empresa'))
)
/

comment on table clientes is 'Clientes del banco'
/

create table if not exists cuentas (
    id_cuenta      varchar2(20 char) not null,
    tipo           varchar2(10 char) not null,
    id_cliente     varchar2(20 char),
    divisa         varchar2(3 char)  not null,
    fecha_apertura date              not null,
    estado         varchar2(10 char) not null,
    id_carga       number(10)        not null,
    linea          number(10)        not null,
    constraint pk_cuentas primary key (id_cuenta),
    constraint fk_cuentas_cliente foreign key (id_cliente) references clientes (id_cliente),
    constraint fk_cuentas_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint ck_cuentas_tipo
        check ((tipo = 'cliente' and id_cliente is not null)
            or (tipo = 'interna' and id_cliente is null)),
    constraint ck_cuentas_estado check (estado in ('activa', 'cerrada'))
)
/

comment on table cuentas is 'Cuentas de clientes y cuentas internas del banco'
/

create table if not exists asientos (
    id_asiento varchar2(20 char) not null,
    periodo    varchar2(7 char)  not null,
    -- La divisa esta aqui y no en los apuntes: asi un asiento no puede mezclar divisas.
    divisa     varchar2(3 char)  not null,
    id_carga   number(10)        not null,
    constraint pk_asientos primary key (id_asiento),
    constraint fk_asientos_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table asientos is 'Operaciones contables. Cada una agrupa dos o mas apuntes'
/

create table if not exists apuntes (
    id_apunte  varchar2(25 char)  not null,
    id_asiento varchar2(20 char)  not null,
    id_cuenta  varchar2(20 char)  not null,
    fecha      date               not null,
    tipo       varchar2(1 char)   not null,
    importe    number(18, 2)      not null,
    concepto   varchar2(100 char) not null,
    id_carga   number(10)         not null,
    linea      number(10)         not null,
    constraint pk_apuntes primary key (id_apunte),
    constraint fk_apuntes_asiento foreign key (id_asiento) references asientos (id_asiento),
    constraint fk_apuntes_cuenta foreign key (id_cuenta) references cuentas (id_cuenta),
    constraint fk_apuntes_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint ck_apuntes_tipo check (tipo in ('D', 'H')),
    constraint ck_apuntes_importe check (importe > 0)
)
/

comment on table apuntes is 'Lineas de cada asiento: debe (D) o haber (H) de una cuenta'
/

create table if not exists saldos_mensuales (
    id_cuenta     varchar2(20 char) not null,
    periodo       varchar2(7 char)  not null,
    saldo_inicial number(18, 2)     not null,
    saldo_final   number(18, 2)     not null,
    id_carga      number(10)        not null,
    linea         number(10)        not null,
    constraint pk_saldos_mensuales primary key (id_cuenta, periodo),
    constraint fk_saldos_mensuales_cuenta foreign key (id_cuenta) references cuentas (id_cuenta),
    constraint fk_saldos_mensuales_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table saldos_mensuales is 'Saldo inicial y final de cada cuenta en cada mes'
/

create table if not exists tipos_cambio (
    fecha      date             not null,
    divisa     varchar2(3 char) not null,
    tipo_a_eur number(12, 6)    not null,
    id_carga   number(10)       not null,
    linea      number(10)       not null,
    constraint pk_tipos_cambio primary key (fecha, divisa),
    constraint fk_tipos_cambio_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint ck_tipos_cambio_valor check (tipo_a_eur > 0)
)
/

comment on table tipos_cambio is 'Euros que vale una unidad de cada divisa, por dia'
/

-- Oracle crea indices para las claves primarias, pero no para las foraneas.
-- Las que apuntan a etl_cargas no lo llevan: las cargas no se borran, y para leer un mes
-- entero compensa recorrer la tabla. Con mucho mas volumen se particionaria por mes.

create index if not exists ix_cuentas_cliente on cuentas (id_cliente)
/

create index if not exists ix_apuntes_asiento on apuntes (id_asiento)
/

create index if not exists ix_apuntes_cuenta_fecha on apuntes (id_cuenta, fecha)
/
