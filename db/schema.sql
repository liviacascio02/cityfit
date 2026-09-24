-- CityFit: schema DuckDB. Principio: nessun numero senza fonte, data e metodo.

CREATE TABLE IF NOT EXISTS sources (
    source_id        VARCHAR PRIMARY KEY,
    name             VARCHAR NOT NULL,
    publisher        VARCHAR,
    url              VARCHAR,
    license          VARCHAR NOT NULL,
    commercial_use   VARCHAR NOT NULL CHECK (commercial_use IN ('true','false','unknown')),
    attribution      VARCHAR,
    update_frequency VARCHAR,
    status           VARCHAR,
    notes            VARCHAR
);

-- Ogni download concreto di una fonte (per riprodurre qualsiasi numero nel tempo).
CREATE TABLE IF NOT EXISTS source_snapshots (
    snapshot_id   VARCHAR PRIMARY KEY,          -- es. ghsl_ucdb_r2024a@2026-09-24
    source_id     VARCHAR NOT NULL REFERENCES sources(source_id),
    retrieved_at  TIMESTAMP NOT NULL,
    file_name     VARCHAR,
    sha256        VARCHAR,
    version       VARCHAR
);

CREATE TABLE IF NOT EXISTS cities (
    city_id       VARCHAR PRIMARY KEY,          -- slug stabile, es. milano-ita
    ucdb_id       BIGINT UNIQUE,
    name          VARCHAR NOT NULL,
    name_ascii    VARCHAR NOT NULL,             -- per la ricerca
    aliases       VARCHAR,                      -- altri nomi, separati da '|'
    country_name  VARCHAR,
    country_iso3  VARCHAR,
    lat           DOUBLE NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lon           DOUBLE NOT NULL CHECK (lon BETWEEN -180 AND 180),
    population    BIGINT NOT NULL CHECK (population > 0),
    pop_year      INTEGER NOT NULL,
    area_km2      DOUBLE,
    is_capital    BOOLEAN,
    plausibility  VARCHAR,                      -- controllo qualità UCDB: High/Medium/Low
    coord_method  VARCHAR,                      -- 'pop_weighted' | 'geometric'
    tier          VARCHAR NOT NULL DEFAULT 'C' CHECK (tier IN ('A','B','C')),
    snapshot_id   VARCHAR REFERENCES source_snapshots(snapshot_id)
);

-- Dizionario delle variabili: cosa misuriamo e in che unità.
CREATE TABLE IF NOT EXISTS variables (
    variable_id       VARCHAR PRIMARY KEY,      -- es. climate.sunny_days_year
    domain            VARCHAR NOT NULL CHECK (domain IN
                       ('climate','environment','lifestyle','mobility','cost','housing','salary','tax','visa')),
    label             VARCHAR NOT NULL,
    unit              VARCHAR NOT NULL,
    higher_is_better  BOOLEAN,                  -- NULL = dipende dall'utente (es. temperatura)
    description       VARCHAR
);

-- Formato "lungo": una riga = un valore per città, variabile, periodo, snapshot.
CREATE TABLE IF NOT EXISTS observations (
    city_id           VARCHAR NOT NULL REFERENCES cities(city_id),
    variable_id       VARCHAR NOT NULL REFERENCES variables(variable_id),
    value             DOUBLE NOT NULL,
    value_low         DOUBLE,                   -- intervallo: obbligatorio per 'modelled'/'estimated'
    value_high        DOUBLE,
    reference_period  VARCHAR NOT NULL,         -- es. '1991-2020', '2025', '2026-Q2'
    method            VARCHAR NOT NULL CHECK (method IN ('official','harmonised','modelled','estimated')),
    snapshot_id       VARCHAR NOT NULL REFERENCES source_snapshots(snapshot_id),
    created_at        TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (city_id, variable_id, reference_period, snapshot_id),
    CHECK (method IN ('official','harmonised') OR (value_low IS NOT NULL AND value_high IS NOT NULL)),
    CHECK (value_low IS NULL OR value_low <= value),
    CHECK (value_high IS NULL OR value_high >= value)
);
