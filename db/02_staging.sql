-- Staging: copia literal de cada CSV. Todo es texto para que entren tambien los registros
-- con errores y se pueda anotar que linea fallo y por que.
-- La clave primaria identifica cada linea recibida y sirve de indice para leer una carga.

create table if not exists stg_clientes (
    id_carga   number(10) not null,
    linea      number(10) not null,
    id_cliente varchar2(200 char),
    tipo       varchar2(200 char),
    pais       varchar2(200 char),
    fecha_alta varchar2(200 char),
    constraint pk_stg_clientes primary key (id_carga, linea),
    constraint fk_stg_clientes_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table stg_clientes is 'Copia literal de clientes.csv'
/

create table if not exists stg_cuentas (
    id_carga       number(10) not null,
    linea          number(10) not null,
    id_cuenta      varchar2(200 char),
    tipo           varchar2(200 char),
    id_cliente     varchar2(200 char),
    divisa         varchar2(200 char),
    fecha_apertura varchar2(200 char),
    estado         varchar2(200 char),
    constraint pk_stg_cuentas primary key (id_carga, linea),
    constraint fk_stg_cuentas_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table stg_cuentas is 'Copia literal de cuentas.csv'
/

create table if not exists stg_apuntes (
    id_carga   number(10) not null,
    linea      number(10) not null,
    id_apunte  varchar2(200 char),
    id_asiento varchar2(200 char),
    id_cuenta  varchar2(200 char),
    fecha      varchar2(200 char),
    tipo       varchar2(200 char),
    importe    varchar2(200 char),
    divisa     varchar2(200 char),
    concepto   varchar2(200 char),
    constraint pk_stg_apuntes primary key (id_carga, linea),
    constraint fk_stg_apuntes_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table stg_apuntes is 'Copia literal de apuntes.csv'
/

create table if not exists stg_saldos (
    id_carga      number(10) not null,
    linea         number(10) not null,
    id_cuenta     varchar2(200 char),
    periodo       varchar2(200 char),
    saldo_inicial varchar2(200 char),
    saldo_final   varchar2(200 char),
    constraint pk_stg_saldos primary key (id_carga, linea),
    constraint fk_stg_saldos_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table stg_saldos is 'Copia literal de saldos.csv'
/

create table if not exists stg_tipos_cambio (
    id_carga   number(10) not null,
    linea      number(10) not null,
    fecha      varchar2(200 char),
    divisa     varchar2(200 char),
    tipo_a_eur varchar2(200 char),
    constraint pk_stg_tipos_cambio primary key (id_carga, linea),
    constraint fk_stg_tipos_cambio_carga foreign key (id_carga) references etl_cargas (id_carga)
)
/

comment on table stg_tipos_cambio is 'Copia literal de tipos_cambio.csv'
/
