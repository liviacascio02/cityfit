import copy

import duckdb
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from cityfit.era5 import (build_observations, download, load, load_config, monthly_normals,
                          tiles_for, to_units)
from cityfit.ucdb import ValidationError, load_into_duckdb

CFG = load_config()
TILE = "n45_e005"  # riquadro 45-50°N, 5-10°E


def fake_tile(sea_below_lat=None, years=(1991, 2020), tp=0.002) -> xr.Dataset:
    """Imita un file ERA5-Land: latitudini decrescenti, tempo in `valid_time`, K e m/giorno."""
    time = pd.date_range(f"{years[0]}-01-01", f"{years[1]}-12-01", freq="MS")
    lat = np.round(np.arange(46.0, 44.95, -0.1), 1)
    lon = np.round(np.arange(9.0, 10.05, 0.1), 1)
    month = time.month.values[:, None, None]
    t2m = 273.15 + 12 + 10 * np.sin((month - 4) / 12 * 2 * np.pi) + np.zeros((len(time), len(lat), len(lon)))
    rain = np.full(t2m.shape, tp)
    if sea_below_lat is not None:
        sea = lat < sea_below_lat
        t2m[:, sea, :] = np.nan
        rain[:, sea, :] = np.nan
    return xr.Dataset(
        {"t2m": (("valid_time", "latitude", "longitude"), t2m),
         "tp": (("valid_time", "latitude", "longitude"), rain)},
        coords={"valid_time": time, "latitude": lat, "longitude": lon, "number": 0},
    )


def cities(*points) -> pd.DataFrame:
    return pd.DataFrame(points, columns=["city_id", "lat", "lon"])


def test_tiles_group_cities_and_area_order():
    t = tiles_for(cities(("milan-ita", 45.46, 9.19), ("turin-ita", 45.07, 7.68),
                         ("rome-ita", 41.9, 12.5)), CFG)
    assert set(t) == {"n45_e005", "n40_e010"}
    assert t["n45_e005"]["city_ids"] == ["milan-ita", "turin-ita"]
    north, west, south, east = t["n45_e005"]["area"]
    assert north > south and east > west and north == pytest.approx(50.3)


def test_units_kelvin_and_daily_precip():
    idx = pd.to_datetime(["2020-01-01", "2020-02-01", "2021-02-01"])
    assert to_units("temp_mean", pd.Series([273.15, 283.15, 293.15], idx)).tolist() == pytest.approx([0, 10, 20])
    # 2 mm al giorno: gennaio 31 giorni, febbraio 2020 bisestile 29, febbraio 2021 28
    assert to_units("precip", pd.Series([0.002] * 3, idx)).tolist() == pytest.approx([62, 58, 56])


def test_monthly_normals_mean_and_percentiles():
    idx = pd.date_range("1991-01-01", "2020-12-01", freq="MS")
    s = pd.Series(np.where(idx.month == 8, np.arange(len(idx)) % 30, 5.0), index=idx, dtype=float)
    n = monthly_normals(s, [1991, 2020], [10, 90])
    assert len(n) == 12 and n.loc[1, "value"] == 5
    assert n.loc[8, "value_low"] < n.loc[8, "value"] < n.loc[8, "value_high"]


def test_incomplete_years_give_no_normal():
    idx = pd.date_range("1995-01-01", "2020-12-01", freq="MS")  # mancano 1991-1994
    assert monthly_normals(pd.Series(1.0, idx), [1991, 2020], [10, 90]) is None


def test_build_observations_values_and_provenance():
    obs = build_observations(cities(("milan-ita", 45.46, 9.19)), {TILE: fake_tile()}, CFG, "era5@x")
    assert len(obs) == 24  # 12 mesi x 2 variabili
    o = obs.set_index("variable_id")
    assert o.loc["climate.precip_m01", "value"] == pytest.approx(62)
    assert o.loc["climate.temp_mean_m07", "value"] > o.loc["climate.temp_mean_m01", "value"]
    assert set(obs["method"]) == {"modelled"} and set(obs["reference_period"]) == {"1991-2020"}
    assert (obs["value_low"] <= obs["value"]).all() and (obs["value"] <= obs["value_high"]).all()


def test_coastal_city_moves_to_nearest_land_cell():
    ds = fake_tile(sea_below_lat=45.35)  # sotto 45.35°N è mare
    obs = build_observations(cities(("genoa-ita", 45.30, 9.5)), {TILE: ds}, CFG, "era5@x")
    assert len(obs) == 24
    assert obs.attrs["report"]["cella spostata (costa)"] == 1


def test_city_far_from_land_is_counted_not_invented():
    ds = fake_tile(sea_below_lat=45.95)  # quasi tutto mare
    obs = build_observations(cities(("milan-ita", 45.46, 9.19), ("island-xxx", 45.05, 9.5)),
                             {TILE: ds}, CFG, "era5@x")
    assert obs.attrs["report"]["senza cella di terra"] == ["milan-ita", "island-xxx"]
    assert obs.empty


def test_out_of_range_stops_pipeline():
    ds = fake_tile(tp=0.2)  # 200 mm al giorno: 6 metri al mese
    with pytest.raises(ValidationError, match="precip"):
        build_observations(cities(("milan-ita", 45.46, 9.19)), {TILE: ds}, CFG, "era5@x")


def test_skewed_rain_interval_widened_and_counted():
    ds = fake_tile(tp=0.0)
    ds["tp"].loc[{"valid_time": "2005-07-01"}] = 0.02  # un solo luglio piovoso, gli altri secchi
    obs = build_observations(cities(("seville-esp", 45.46, 9.19)), {TILE: ds}, CFG, "era5@x")
    july = obs.set_index("variable_id").loc["climate.precip_m07"]
    assert july["value_low"] <= july["value"] <= july["value_high"]
    assert obs.attrs["report"]["intervallo allargato per contenere la media"] >= 1


class FakeClient:
    def __init__(self):
        self.requests = []

    def retrieve(self, dataset, request, target):
        self.requests.append(request)
        fake_tile().to_netcdf(target)


def _database(tmp_path, points):
    xlsx = tmp_path / "ucdb.xlsx"
    pd.DataFrame({"x": [1]}).to_excel(xlsx, index=False)
    c = cities(*points)
    full = c.assign(ucdb_id=range(1, len(c) + 1), name=c.city_id, name_ascii=c.city_id, aliases=None,
                    country_name="Italy", country_iso3="ITA", population=1_000_000, pop_year=2025,
                    area_km2=100.0, is_capital=False, plausibility="High",
                    coord_method="pop_weighted", tier="C")
    db = tmp_path / "test.duckdb"
    load_into_duckdb(full, xlsx, db)
    return db, c


def test_download_resumes_and_load_end_to_end(tmp_path):
    db, c = _database(tmp_path, [("milan-ita", 45.46, 9.19), ("bergamo-ita", 45.69, 9.67)])
    raw = tmp_path / "era5"
    client = FakeClient()
    download(c, CFG, raw, client)
    download(c, CFG, raw, client)  # seconda volta: niente da scaricare
    assert len(client.requests) == 1
    assert client.requests[0]["area"][0] > client.requests[0]["area"][2]

    load(db, raw, CFG)
    load(db, raw, CFG)  # rilanciare non duplica
    con = duckdb.connect(str(db))
    assert con.execute("SELECT count(*) FROM observations").fetchone()[0] == 48
    assert con.execute("SELECT count(*) FROM variables WHERE variable_id LIKE 'climate.precip_m%'").fetchone()[0] == 12
    assert con.execute("SELECT count(*) FROM source_snapshots WHERE source_id = 'era5_land_monthly'").fetchone()[0] == 1
    con.close()


def test_load_refuses_modified_file(tmp_path):
    db, c = _database(tmp_path, [("milan-ita", 45.46, 9.19)])
    raw = tmp_path / "era5"
    download(c, CFG, raw, FakeClient())
    fake_tile(tp=0.003).to_netcdf(raw / f"{TILE}.nc")  # file cambiato dopo il download
    with pytest.raises(ValidationError, match="cambiato"):
        load(db, raw, CFG)


def test_config_period_is_a_climate_normal():
    first, last = CFG["years"]
    assert last - first + 1 == 30
    cfg = copy.deepcopy(CFG)
    assert set(cfg["variables"]) == {"temp_mean", "precip"}


def _with_ucdb_climate(db, temp, rain):
    con = duckdb.connect(str(db))
    snap = con.execute("SELECT snapshot_id FROM source_snapshots").fetchone()[0]
    for var_id, value in (("climate.temp_mean_annual", temp), ("climate.precip_annual", rain)):
        con.execute("INSERT INTO variables VALUES (?, 'climate', ?, 'x', NULL, NULL)", [var_id, var_id])
        con.execute("INSERT INTO observations (city_id, variable_id, value, reference_period, method, snapshot_id) "
                    "VALUES ('milan-ita', ?, ?, '2010', 'harmonised', ?)", [var_id, value, snap])
    con.close()


def test_cross_check_with_ucdb_passes_when_close(tmp_path):
    db, c = _database(tmp_path, [("milan-ita", 45.46, 9.19)])
    _with_ucdb_climate(db, temp=12.5, rain=700)  # ERA5 finto: 12 °C e ~730 mm
    raw = tmp_path / "era5"
    download(c, CFG, raw, FakeClient())
    obs = load(db, raw, CFG)
    assert obs.attrs["report"]["pioggia ERA5 / UCDB (mediana)"].startswith("1.0")


def test_cross_check_with_ucdb_catches_unit_errors(tmp_path):
    db, c = _database(tmp_path, [("milan-ita", 45.46, 9.19)])
    _with_ucdb_climate(db, temp=12.5, rain=24)  # come se la pioggia fosse ancora in mm al giorno
    raw = tmp_path / "era5"
    download(c, CFG, raw, FakeClient())
    with pytest.raises(ValidationError, match="unità"):
        load(db, raw, CFG)


def test_load_works_on_database_built_before_source_was_registered(tmp_path):
    db, c = _database(tmp_path, [("milan-ita", 45.46, 9.19)])
    con = duckdb.connect(str(db))
    con.execute("DELETE FROM sources WHERE source_id = 'era5_land_monthly'")  # come un build vecchio
    con.close()
    raw = tmp_path / "era5"
    download(c, CFG, raw, FakeClient())
    load(db, raw, CFG)
    con = duckdb.connect(str(db))
    assert con.execute("SELECT license FROM sources WHERE source_id = 'era5_land_monthly'").fetchone()[0] == "CC BY 4.0"
    con.close()
