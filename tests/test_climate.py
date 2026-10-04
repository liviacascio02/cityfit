import copy

import duckdb
import pandas as pd
import pytest

from cityfit.climate import build_observations, check_config, load, report
from cityfit.ucdb import ValidationError, load_into_duckdb

CFG = {
    "sheet": "CLIMATE",
    "id_column": "ID",
    "method": "harmonised",
    "variables": {
        "climate.temp_mean_annual": {
            "column": "T", "label": "Temp", "unit": "°C", "scale": 1,
            "reference_period": "1981-2010", "range": [-30, 35], "missing_values": [],
        },
        "climate.temp_seasonality": {
            "column": "B04", "label": "Stag", "unit": "°C", "scale": 0.01,
            "reference_period": "1981-2010", "range": [0, 25], "missing_values": [],
        },
        "climate.pv_potential": {
            "column": "PV", "label": "PV", "unit": "kWh/kWp/day", "scale": 1,
            "reference_period": "1994-2018", "range": [1, 8], "missing_values": [0],
        },
        "climate.koppen_code": {
            "column": "KG", "label": "Köppen", "unit": "code", "scale": 1, "integer": True,
            "reference_period": "1980-2016", "range": [1, 30], "missing_values": [0],
        },
    },
}
CITY_IDS = pd.Series(["milan-ita", "madrid-esp", "oslo-nor"], index=[1, 2, 3], name="city_id")


def sheet() -> pd.DataFrame:
    return pd.DataFrame({
        "ID": [1, 2, 3, 99],               # 99 non è tra le città (es. sotto i 100.000 abitanti)
        "T": [13.1, 15.0, 6.2, 20.0],
        "B04": [690, 620, 710, 500],
        "PV": [3.6, 4.6, 0, 5.0],          # 0 = mancante
        "KG": [15, 8, 26, 3],
    })


def test_long_format_scale_and_provenance():
    obs = build_observations(sheet(), CFG, CITY_IDS, "snap@1").set_index(["city_id", "variable_id"])
    assert obs.loc[("milan-ita", "climate.temp_seasonality"), "value"] == pytest.approx(6.9)
    assert obs.loc[("madrid-esp", "climate.pv_potential"), "reference_period"] == "1994-2018"
    assert set(obs["snapshot_id"]) == {"snap@1"} and set(obs["method"]) == {"harmonised"}


def test_missing_values_dropped_and_counted():
    obs = build_observations(sheet(), CFG, CITY_IDS, "snap@1")
    r = obs.attrs["report"]
    assert r["rows_not_in_cities"] == 1
    assert r["climate.pv_potential: mancanti"] == 1
    assert not ((obs["city_id"] == "oslo-nor") & (obs["variable_id"] == "climate.pv_potential")).any()
    assert len(obs) == 3 * 4 - 1


def test_out_of_range_stops_pipeline():
    df = sheet()
    df.loc[0, "T"] = 131  # temperatura x10 dimenticata
    with pytest.raises(ValidationError, match="temp_mean_annual.*milan-ita=131"):
        build_observations(df, CFG, CITY_IDS, "snap@1")


def test_non_integer_category_stops_pipeline():
    df = sheet().astype({"KG": float})
    df.loc[1, "KG"] = 8.5
    with pytest.raises(ValidationError, match="koppen_code"):
        build_observations(df, CFG, CITY_IDS, "snap@1")


def test_missing_column_stops_pipeline():
    with pytest.raises(ValidationError, match="B04"):
        build_observations(sheet().drop(columns="B04"), CFG, CITY_IDS, "snap@1")


def test_unverified_config_stops_pipeline():
    cfg = copy.deepcopy(CFG)
    cfg["sheet"] = None
    cfg["variables"]["climate.pv_potential"]["column"] = None
    with pytest.raises(ValidationError, match="sheet.*climate.pv_potential.column"):
        check_config(cfg)
    check_config(CFG)  # completo: nessun errore


def test_real_config_is_well_formed():
    import yaml

    from cityfit.ucdb import CONFIG

    cfg = yaml.safe_load((CONFIG / "climate_columns.yaml").read_text(encoding="utf-8"))
    assert len(cfg["variables"]) == 7
    for v in cfg["variables"].values():
        low, high = v["range"]
        assert low < high and v["label"] and v["unit"]


def _database(tmp_path):
    xlsx = tmp_path / "ucdb.xlsx"
    sheet().to_excel(xlsx, sheet_name="CLIMATE", index=False)
    cities = pd.DataFrame({
        "city_id": CITY_IDS.values, "ucdb_id": CITY_IDS.index, "name": ["Milan", "Madrid", "Oslo"],
        "name_ascii": ["Milan", "Madrid", "Oslo"], "aliases": None,
        "country_name": ["Italy", "Spain", "Norway"], "country_iso3": ["ITA", "ESP", "NOR"],
        "lat": [45.5, 40.4, 59.9], "lon": [9.2, -3.7, 10.7], "population": [3_000_000, 6_000_000, 900_000],
        "pop_year": 2025, "area_km2": 100.0, "is_capital": [False, True, True], "plausibility": "High",
        "coord_method": "pop_weighted", "tier": "C",
    })
    db = tmp_path / "test.duckdb"
    load_into_duckdb(cities, xlsx, db)
    return xlsx, db


def test_load_end_to_end_and_rerun(tmp_path):
    xlsx, db = _database(tmp_path)
    load(xlsx, db, CFG)
    load(xlsx, db, CFG)  # rilanciare non duplica nulla
    con = duckdb.connect(str(db))
    assert con.execute("SELECT count(*) FROM observations").fetchone()[0] == 11
    assert con.execute("SELECT count(*) FROM variables WHERE domain = 'climate'").fetchone()[0] == 4
    con.close()
    assert "climate.temp_mean_annual" in report(db)


def test_load_refuses_file_different_from_build(tmp_path):
    xlsx, db = _database(tmp_path)
    other = tmp_path / "altro.xlsx"
    sheet().assign(T=14.0).to_excel(other, sheet_name="CLIMATE", index=False)
    with pytest.raises(ValidationError, match="non corrisponde"):
        load(other, db, CFG)


def test_disabled_variable_is_skipped():
    cfg = copy.deepcopy(CFG)
    cfg["variables"]["climate.heat_stress_days"] = {
        "enabled": False, "column": None, "label": "Caldo", "unit": "days/year",
        "reference_period": None, "range": [0, 366],
    }
    check_config(cfg)  # la colonna mancante non conta: la variabile è disattivata
    obs = build_observations(sheet(), cfg, CITY_IDS, "snap@1")
    assert "climate.heat_stress_days" not in set(obs["variable_id"])
    assert obs.attrs["report"]["variabili disattivate"] == ["climate.heat_stress_days"]


def test_inspect_handles_numeric_headers(tmp_path):
    from cityfit.climate import inspect

    xlsx = tmp_path / "f.xlsx"
    with pd.ExcelWriter(xlsx) as w:
        pd.DataFrame({1970: [1], "Note": ["x"]}).to_excel(w, sheet_name="Index", index=False)
        pd.DataFrame({"ID": [1], "CL_B01_CUR_2010": [20.1]}).to_excel(w, sheet_name="CLIMATE", index=False)
    out = inspect(xlsx, None, all_columns=True)
    assert "1970" in out and "Note" in out and "CL_B01_CUR_2010" in out


def test_inspect_out_writes_utf8_file(tmp_path):
    from cityfit.climate import main

    xlsx = tmp_path / "f.xlsx"
    pd.DataFrame({"CL_B01_CUR_2010": ["M\x81nchen"]}).to_excel(xlsx, sheet_name="CLIMATE", index=False)
    out = tmp_path / "colonne.txt"
    assert main(["inspect", str(xlsx), "--all", "--out", str(out)]) == 0
    assert "M\x81nchen" in out.read_text(encoding="utf-8")


def test_variables_from_several_sheets_are_merged_by_id(tmp_path):
    from cityfit.climate import read_sheets

    xlsx = tmp_path / "multi.xlsx"
    with pd.ExcelWriter(xlsx) as w:
        pd.DataFrame({"ID": [1, 2, 3], "GRN": [30.0, 40.0, 50.0]}).to_excel(w, sheet_name="GREEN", index=False)
        pd.DataFrame({"ID": [3, 1, 2], "PM": [9.0, 20.0, 12.0]}).to_excel(w, sheet_name="EMIS", index=False)
    cfg = {"sheet": "GREEN", "id_column": "ID", "method": "harmonised", "domain": "environment",
           "variables": {
               "environment.green": {"column": "GRN", "label": "g", "unit": "%", "reference_period": "2020",
                                     "range": [0, 100]},
               "environment.pm25": {"sheet": "EMIS", "column": "PM", "label": "p", "unit": "µg/m³",
                                    "reference_period": "2020", "range": [0, 150]},
           }}
    df = read_sheets(xlsx, cfg).set_index("ID")
    assert df.loc[1, "PM"] == 20.0 and df.loc[3, "GRN"] == 50.0
    obs = build_observations(df.reset_index(), cfg, CITY_IDS, "snap@1").set_index(["city_id", "variable_id"])
    assert obs.loc[("milan-ita", "environment.pm25"), "value"] == 20.0


def test_variable_sheet_left_null_stops_pipeline():
    cfg = copy.deepcopy(CFG)
    cfg["variables"]["climate.pv_potential"]["sheet"] = None
    with pytest.raises(ValidationError, match="pv_potential.sheet"):
        check_config(cfg)


def test_environment_config_is_well_formed_and_complete():
    import yaml

    from cityfit.ucdb import CONFIG

    cfg = yaml.safe_load((CONFIG / "environment_columns.yaml").read_text(encoding="utf-8"))
    assert cfg["domain"] == "environment"
    assert all(v["unit"] and v["range"][0] < v["range"][1] for v in cfg["variables"].values())
    check_config(cfg)  # fogli e colonne verificati sul file vero: nessun campo mancante
    assert cfg["variables"]["environment.green_share_builtup"]["scale"] == 100  # frazione nel file


def test_two_regions_keep_each_others_observations(tmp_path):
    from cityfit.ucdb import region_name

    europe, oceania = tmp_path / "GHS_UCDB_REGION_EUROPE_R2024A.xlsx", tmp_path / "GHS_UCDB_REGION_OCEANIA_R2024A.xlsx"
    with pd.ExcelWriter(europe) as w:
        sheet().iloc[[0, 1]].to_excel(w, sheet_name="CLIMATE", index=False)        # Milano, Madrid
    with pd.ExcelWriter(oceania) as w:
        sheet().iloc[[2]].to_excel(w, sheet_name="CLIMATE", index=False)           # "Oslo" fa da città dell'Oceania
    assert region_name(oceania) == "OCEANIA"
    cities = pd.DataFrame({
        "city_id": CITY_IDS.values, "ucdb_id": CITY_IDS.index, "name": ["Milan", "Madrid", "Oslo"],
        "name_ascii": ["Milan", "Madrid", "Oslo"], "aliases": None,
        "country_name": ["Italy", "Spain", "Norway"], "country_iso3": ["ITA", "ESP", "NOR"],
        "lat": [45.5, 40.4, 59.9], "lon": [9.2, -3.7, 10.7], "population": [3_000_000, 6_000_000, 900_000],
        "pop_year": 2025, "area_km2": 100.0, "is_capital": [False, True, True], "plausibility": "High",
        "coord_method": "pop_weighted", "tier": "C",
    })
    db = tmp_path / "t.duckdb"
    load_into_duckdb(cities, [europe, oceania], db, region_of={1: europe, 2: europe, 3: oceania})

    load(europe, db, CFG)
    load(oceania, db, CFG)
    load(europe, db, CFG)  # ricaricare l'Europa non tocca l'Oceania
    con = duckdb.connect(str(db))
    per_city = dict(con.execute("SELECT city_id, count(*) FROM observations GROUP BY 1").fetchall())
    snaps = {r[0] for r in con.execute("SELECT DISTINCT snapshot_id FROM cities").fetchall()}
    con.close()
    assert per_city == {"milan-ita": 4, "madrid-esp": 4, "oslo-nor": 3}  # a Oslo manca il PV (0)
    assert len(snaps) == 2 and any(":OCEANIA@" in s for s in snaps)


def test_find_regions_requires_both_files(tmp_path):
    from cityfit.ucdb import find_regions

    (tmp_path / "GHS_UCDB_REGION_OCEANIA_R2024A.xlsx").write_bytes(b"x")
    with pytest.raises(ValidationError, match="gpkg"):
        find_regions(tmp_path)
    (tmp_path / "GHS_UCDB_REGION_OCEANIA_R2024A.gpkg").write_bytes(b"x")
    assert [x.name for x, _ in find_regions(tmp_path)] == ["GHS_UCDB_REGION_OCEANIA_R2024A.xlsx"]
