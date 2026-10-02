import json

import duckdb
import pandas as pd
import pytest

from cityfit.osm import (build_observations, build_query, download, load, load_config, parse_counts,
                         radius_km)
from cityfit.ucdb import ValidationError, load_into_duckdb

CFG = load_config()
NAMES = list(CFG["categories"])


def fake_response(totals=None, base="2026-09-28T10:00:00Z"):
    totals = totals or {n: 100 for n in NAMES}
    return {"osm3s": {"timestamp_osm_base": base},
            "elements": [{"type": "count", "id": 0, "tags": {"total": str(totals[n])}} for n in NAMES]}


def test_radius_gives_same_area_as_urban_centre():
    assert radius_km(314.159, CFG) == pytest.approx(10, rel=1e-4)
    assert radius_km(0.1, CFG) == CFG["min_radius_km"]


def test_query_has_one_count_per_category():
    q = build_query(45.46, 9.19, 10, CFG)
    assert q.count("out count;") == len(NAMES)
    assert "(around:10000,45.46000,9.19000)" in q


def test_incomplete_response_is_rejected():
    r = fake_response()
    r["elements"] = r["elements"][:-1]
    with pytest.raises(ValidationError, match="incompleta"):
        parse_counts(r, CFG)


REALISTIC = {"restaurants": 3000, "bars": 1500, "cafes": 900, "metro_stations": 110,
             "tram_stops": 700, "rail_stations": 40, "bus_stops": 3000}

CITIES = pd.DataFrame({
    "city_id": ["milan-ita", "turin-ita", "naples-ita", "tiny-ita"],
    "population": [3_000_000, 1_500_000, 3_000_000, 100_000],
    "area_km2": [600.0, 300.0, 500.0, 20.0],
    "country_iso3": "ITA",
})


def test_values_per_population_and_area():
    counts = {"milan-ita": dict(REALISTIC)}
    obs = build_observations(CITIES, counts, CFG, "osm@x", "OSM 2026-09-28").set_index("variable_id")
    assert obs.loc["lifestyle.restaurants_per_10k", "value"] == pytest.approx(10)  # 3000 / 300
    assert obs.loc["mobility.bus_stops_per_km2", "value"] == pytest.approx(5)      # 3000 / 600
    assert obs.loc["mobility.metro_stations", "value"] == 110
    assert set(obs["method"]) == {"harmonised"}


def test_poorly_mapped_city_is_flagged_not_dropped():
    counts = {c: dict(REALISTIC) for c in ["milan-ita", "turin-ita", "naples-ita"]}
    counts["naples-ita"]["restaurants"] = 100  # 0,3 ogni 10k contro 10-20 delle altre
    obs = build_observations(CITIES, counts, CFG, "osm@x", "x")
    assert obs.attrs["report"]["possibile mappatura incompleta"] == ["naples-ita"]
    assert "naples-ita" in set(obs["city_id"])
    assert obs.attrs["report"]["città non ancora scaricate"] == ["tiny-ita"]


def test_implausible_value_stops_pipeline():
    counts = {"tiny-ita": {n: 0 for n in NAMES}}
    counts["tiny-ita"]["restaurants"] = 10_000  # 1000 ogni 10k abitanti
    with pytest.raises(ValidationError, match="restaurants"):
        build_observations(CITIES, counts, CFG, "osm@x", "x")


class FakeOverpass:
    def __init__(self, fail_first=0):
        self.calls, self.fail_first = [], fail_first

    def __call__(self, url, query, timeout):
        self.calls.append(url)
        if len(self.calls) <= self.fail_first:
            raise ConnectionError("occupato")
        return fake_response()


GEO = pd.DataFrame({"city_id": ["milan-ita", "turin-ita"], "lat": [45.46, 45.07],
                    "lon": [9.19, 7.68], "area_km2": [600.0, 300.0]})


def test_download_retries_on_other_server_and_resumes(tmp_path):
    post = FakeOverpass(fail_first=1)
    download(GEO, CFG, tmp_path, post=post, sleep=lambda s: None)
    assert post.calls[:2] == CFG["servers"][:2]  # dopo l'errore prova il server di riserva
    n = len(post.calls)
    download(GEO, CFG, tmp_path, post=post, sleep=lambda s: None)
    assert len(post.calls) == n  # niente da riscaricare
    saved = json.loads((tmp_path / "milan-ita.json").read_text(encoding="utf-8"))
    assert saved["radius_km"] == pytest.approx(13.82, abs=0.01)


def test_city_that_keeps_failing_is_skipped_and_reported(tmp_path, capsys):
    download(GEO.head(1), CFG, tmp_path, post=FakeOverpass(fail_first=99), sleep=lambda s: None)
    assert "NON scaricata" in capsys.readouterr().out
    assert not (tmp_path / "milan-ita.json").exists()


def test_load_end_to_end(tmp_path):
    xlsx = tmp_path / "ucdb.xlsx"
    pd.DataFrame({"x": [1]}).to_excel(xlsx, index=False)
    full = GEO.assign(ucdb_id=[1, 2], name=GEO.city_id, name_ascii=GEO.city_id, aliases=None,
                      country_name="Italy", country_iso3="ITA", population=[3_000_000, 1_500_000],
                      pop_year=2025, is_capital=False, plausibility="High",
                      coord_method="pop_weighted", tier="C")
    db = tmp_path / "t.duckdb"
    load_into_duckdb(full, xlsx, db)
    raw = tmp_path / "osm"
    download(GEO, CFG, raw, post=FakeOverpass(), sleep=lambda s: None)
    load(db, raw, CFG)
    load(db, raw, CFG)
    con = duckdb.connect(str(db))
    assert con.execute("SELECT count(*) FROM observations").fetchone()[0] == 2 * len(NAMES)
    assert con.execute("SELECT DISTINCT reference_period FROM observations").fetchone()[0] == \
        "OSM 2026-09-28..2026-09-28"
    domains = {r[0] for r in con.execute("SELECT domain FROM variables").fetchall()}
    assert domains == {"lifestyle", "mobility"}
    con.close()


class BigCityOverpass:
    """Rifiuta le domande con tutte le categorie (troppo pesanti), risponde a quelle singole."""

    def __init__(self):
        self.calls = 0

    def __call__(self, url, query, timeout):
        self.calls += 1
        if query.count("out count;") > 1:
            raise ConnectionError("Overpass occupato (504)")
        name = next(n for n, cat in CFG["categories"].items() if cat["filter"] in query)
        return {"osm3s": {"timestamp_osm_base": "2026-10-01T00:00:00Z"},
                "elements": [{"type": "count", "tags": {"total": str(REALISTIC[name])}}]}


def test_big_city_falls_back_to_one_query_per_category(tmp_path, capsys):
    post = BigCityOverpass()
    download(GEO.head(1), CFG, tmp_path, post=post, sleep=lambda s: None)
    assert "una domanda per categoria" in capsys.readouterr().out
    saved = json.loads((tmp_path / "milan-ita.json").read_text(encoding="utf-8"))
    assert parse_counts(saved["response"], CFG) == REALISTIC  # stesso ordine delle categorie
    assert saved["response"]["split_by_category"] is True
    assert post.calls == 4 + len(NAMES)  # 4 tentativi falliti, poi una domanda per categoria
