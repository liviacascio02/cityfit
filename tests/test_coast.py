import zipfile

import duckdb
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import LineString

from cityfit.coast import VARIABLE_ID, ZIP_NAME, build_observations, coast_distances, load
from cityfit.ucdb import ValidationError, load_into_duckdb

# Una "costa" finta: il meridiano 10°E tra 40°N e 50°N (mare a est).
COAST = gpd.GeoDataFrame(geometry=[LineString([(10, 40), (10, 50)])], crs=4326)


def cities(*points):
    return pd.DataFrame(points, columns=["city_id", "lat", "lon"])


def test_distance_in_km_not_degrees():
    d = coast_distances(cities(("a", 45.0, 9.0), ("b", 60.0, 9.0), ("on-coast", 45.0, 10.0)), COAST)
    # 1° di longitudine a 45°N ≈ 78,7 km
    assert d["a"] == pytest.approx(78.7, abs=1)
    assert d["on-coast"] == pytest.approx(0, abs=0.01)
    # a 60°N la costa finisce a 50°N: la distanza è verso l'estremità, ~1100 km
    assert d["b"] == pytest.approx(1112, rel=0.02)


def test_city_beyond_all_windows_is_missing_and_counted():
    obs = build_observations(cities(("a", 45.0, 9.0), ("far", 45.0, 120.0)), COAST, "ne@x", "Natural Earth x")
    assert list(obs["city_id"]) == ["a"]
    assert obs.attrs["report"]["senza costa entro la finestra massima"] == 1
    assert set(obs["method"]) == {"harmonised"}


def test_impossible_distance_stops_pipeline(monkeypatch):
    import cityfit.coast as coast

    monkeypatch.setattr(coast, "MAX_KM", 50)
    with pytest.raises(ValidationError, match="impossibili"):
        build_observations(cities(("a", 45.0, 9.0)), COAST, "ne@x", "x")


def _fake_zip(raw_dir):
    raw_dir.mkdir(parents=True)
    shp_dir = raw_dir / "shp"
    shp_dir.mkdir()
    COAST.to_file(shp_dir / "ne_10m_coastline.shp")
    with zipfile.ZipFile(raw_dir / ZIP_NAME, "w") as z:
        for f in shp_dir.iterdir():
            z.write(f, f.name)
        z.writestr("ne_10m_coastline.VERSION.txt", "5.1.2")


def test_load_end_to_end_and_rerun(tmp_path):
    xlsx = tmp_path / "ucdb.xlsx"
    pd.DataFrame({"x": [1]}).to_excel(xlsx, index=False)
    c = cities(("milan-ita", 45.46, 9.19), ("genoa-ita", 44.41, 9.99))
    full = c.assign(ucdb_id=[1, 2], name=c.city_id, name_ascii=c.city_id, aliases=None,
                    country_name="Italy", country_iso3="ITA", population=1_000_000, pop_year=2025,
                    area_km2=100.0, is_capital=False, plausibility="High",
                    coord_method="pop_weighted", tier="C")
    db = tmp_path / "t.duckdb"
    load_into_duckdb(full, xlsx, db)
    raw = tmp_path / "ne"
    _fake_zip(raw)

    load(db, raw)
    load(db, raw)  # rilanciare non duplica
    con = duckdb.connect(str(db))
    rows = con.execute("SELECT city_id, value, snapshot_id FROM observations WHERE variable_id = ? "
                       "ORDER BY city_id", [VARIABLE_ID]).fetchall()
    assert [r[0] for r in rows] == ["genoa-ita", "milan-ita"]
    assert rows[0][1] < 1 and rows[1][1] > 50
    assert rows[0][2] == "natural_earth@5.1.2"
    assert con.execute("SELECT license FROM sources WHERE source_id = 'natural_earth'").fetchone()[0] == "Public domain"
    con.close()
