-- Control: que se ha cargado, que se ha rechazado y que ha dado cada control.
-- Cada sentencia termina en una linea con "/", como en SQL*Plus.

create table if not exists etl_cargas (
    id_carga         number(10)          generated always as identity,
    periodo          varchar2(7 char)    not null,
    inicio           timestamp           default systimestamp not null,
    fin              timestamp,
    estado           varchar2(10 char)   default 'EN_CURSO' not null,
    -- Vacias hasta que se conocen: un cero diria que no habia filas.
    filas_leidas     number(10),
    filas_cargadas   number(10),
    filas_rechazadas number(10),
    mensaje_error    varchar2(1000 char),
    constraint pk_etl_cargas primary key (id_carga),
    constraint ck_etl_cargas_periodo
        check (regexp_like(periodo, '^\d{4}-(0[1-9]|1[0-2])$')),
    constraint ck_etl_cargas_estado
        check (estado in ('EN_CURSO', 'COMPLETADA', 'FALLIDA')),
    constraint ck_etl_cargas_fin
        check ((estado = 'EN_CURSO' and fin is null) or (estado <> 'EN_CURSO' and fin is not null)),
    -- Toda fila leida tiene que acabar cargada o rechazada: si se perdiera alguna, la carga
    -- no podria darse por completada.
    constraint ck_etl_cargas_filas
        check (estado <> 'COMPLETADA'
            or (filas_leidas is not null and filas_cargadas is not null
                and filas_rechazadas is not null
                and filas_leidas = filas_cargadas + filas_rechazadas)),
    constraint ck_etl_cargas_error
        check ((estado = 'FALLIDA' and mensaje_error is not null)
            or (estado <> 'FALLIDA' and mensaje_error is null))
)
/

comment on table etl_cargas is 'Una fila por ejecucion de la carga, termine bien o mal'
/

create table if not exists etl_rechazos (
    id_carga number(10)         not null,
    fichero  varchar2(30 char)  not null,
    linea    number(10)         not null,
    control  varchar2(3 char)   not null,
    -- DIRECTO: el registro incumple el control. ARRASTRE: es correcto, pero cae con su asiento.
    tipo     varchar2(8 char)   not null,
    motivo   varchar2(200 char) not null,
    -- Un registro se rechaza una sola vez, por el primer control que incumple.
    constraint pk_etl_rechazos primary key (id_carga, fichero, linea),
    constraint fk_etl_rechazos_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint ck_etl_rechazos_tipo check (tipo in ('DIRECTO', 'ARRASTRE'))
)
/

comment on table etl_rechazos is 'Registros rechazados, con la linea del fichero y el control'
/

create table if not exists etl_controles (
    id_carga    number(10)        not null,
    control     varchar2(3 char)  not null,
    resultado   varchar2(8 char)  not null,
    incidencias number(10)        not null,
    constraint pk_etl_controles primary key (id_carga, control),
    constraint fk_etl_controles_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint ck_etl_controles_resultado
        check ((resultado = 'CORRECTO' and incidencias = 0)
            or (resultado = 'FALLIDO' and incidencias > 0))
)
/

comment on table etl_controles is 'Resultado de cada control en cada carga'
/
