-- Control: que se ha cargado, que se ha rechazado y que ha dado cada control.
-- Cada sentencia termina en una linea con "/", como en SQL*Plus.

create table if not exists etl_catalogo_controles (
    control     varchar2(3 char)   not null,
    descripcion varchar2(100 char) not null,
    efecto      varchar2(7 char)   not null,
    constraint pk_etl_catalogo_controles primary key (control),
    constraint ck_etl_catalogo_controles_efecto check (efecto in ('RECHAZA', 'BLOQUEA'))
)
/

comment on table etl_catalogo_controles is
    'Que comprueba cada control y si rechaza el registro o bloquea la publicacion del mes'
/

merge into etl_catalogo_controles c
using (
    values
        ('C01', 'Campos obligatorios informados', 'RECHAZA'),
        ('C02', 'Fechas, importes y valores admitidos', 'RECHAZA'),
        ('C03', 'Registros no repetidos', 'RECHAZA'),
        ('C04', 'La cuenta y el cliente existen', 'RECHAZA'),
        ('C05', 'La divisa es la de la cuenta', 'RECHAZA'),
        ('C06', 'Debe igual a haber en cada asiento', 'RECHAZA'),
        ('C07', 'Saldo inicial más movimientos igual a saldo final', 'BLOQUEA'),
        ('C08', 'Existe el tipo de cambio de cada fecha y divisa', 'BLOQUEA'),
        ('C09', 'La fecha pertenece al mes que se carga', 'RECHAZA')
) n (control, descripcion, efecto)
on (c.control = n.control)
when matched then update set c.descripcion = n.descripcion, c.efecto = n.efecto
when not matched then
    insert (control, descripcion, efecto) values (n.control, n.descripcion, n.efecto)
/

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
    -- N: el mes esta cargado, pero no cuadra y las vistas de reporting no lo muestran.
    publicada        varchar2(1 char),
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
    constraint ck_etl_cargas_publicada
        check ((estado = 'COMPLETADA' and publicada is not null and publicada in ('S', 'N'))
            or (estado <> 'COMPLETADA' and publicada is null)),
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
    constraint fk_etl_rechazos_control
        foreign key (control) references etl_catalogo_controles (control),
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
    constraint fk_etl_controles_control
        foreign key (control) references etl_catalogo_controles (control),
    constraint ck_etl_controles_resultado
        check ((resultado = 'CORRECTO' and incidencias = 0)
            or (resultado = 'FALLIDO' and incidencias > 0))
)
/

comment on table etl_controles is 'Resultado de cada control en cada carga'
/

create table if not exists etl_incidencias (
    id_carga number(10)         not null,
    control  varchar2(3 char)   not null,
    -- Lo que no cuadra: una cuenta (C07) o una fecha y divisa (C08).
    clave    varchar2(30 char)  not null,
    fichero  varchar2(30 char)  not null,
    -- Vacia si el problema es que falta el registro.
    linea    number(10),
    detalle  varchar2(200 char) not null,
    constraint pk_etl_incidencias primary key (id_carga, control, clave),
    constraint fk_etl_incidencias_carga foreign key (id_carga) references etl_cargas (id_carga),
    constraint fk_etl_incidencias_control
        foreign key (control) references etl_catalogo_controles (control)
)
/

comment on table etl_incidencias is 'Motivos por los que un mes cargado no se puede publicar'
/
