"""Distanza dal mare per ogni città, dalla linea di costa di Natural Earth (pubblico dominio).

Uso (dopo `cityfit.ucdb build`):
    python -m cityfit.coast download   # scarica ne_10m_coastline.zip (3 MB)
    python -m cityfit.coast load       # calcola le distanze e le carica in observations

La distanza è misurata dal centroide della città (pesato per popolazione) alla costa più vicina.
Natural Earth 1:10m ha una precisione dell'ordine di 1 km; i laghi non contano come costa.
"""
from __future__ import annotations

import argparse
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from cityfit.ucdb import ROOT, ValidationError, sha256, sync_sources

URL = "https://naciscdn.org/naturalearth/10m/physical/ne_10m_coastline.zip"
RAW_DIR = ROOT / "data" / "raw" / "natural_earth"
ZIP_NAME = "ne_10m_coastline.zip"
DEFAULT_DB = ROOT / "data" / "cityfit.duckdb"
SOURCE_ID = "natural_earth"
VARIABLE_ID = "environment.coast_distance_km"
MAX_KM = 3000               # oltre, qualcosa è andato storto (la città più lontana dal mare è Ürümqi, ~2.500 km)
WINDOWS_DEG = (1, 3, 8, 20, 40)  # finestre crescenti attorno alla città (40°: Asia centrale)


def download(raw_dir: Path = RAW_DIR, url: str = URL) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / ZIP_NAME
    if target.exists():
        print(f"{target.name} già scaricato")
        return target
    partial = target.with_suffix(".part")
    urllib.request.urlretrieve(url, partial)
    partial.replace(target)
    print(f"Scaricato {target.name} ({target.stat().st_size / 1e6:.1f} MB)")
    return target


def read_coastline(zip_path: Path):
    import geopandas as gpd

    gdf = gpd.read_file(f"zip://{zip_path}")
    return gdf.to_crs(4326)


def version_of(zip_path: Path) -> str | None:
    with zipfile.ZipFile(zip_path) as z:
        name = next((n for n in z.namelist() if n.endswith("VERSION.txt")), None)
        return z.read(name).decode().strip() if name else None


def coast_distances(cities: pd.DataFrame, coastline) -> pd.Series:
    """Distanza in km dalla costa più vicina, calcolata in una proiezione centrata su ogni città.

    Si cercano i tratti di costa in finestre sempre più grandi attorno alla città: appena se ne
    trova uno, si allarga ancora una volta la finestra (il tratto più vicino in gradi non è sempre
    il più vicino in km) e si misura."""
    import shapely
    from pyproj import CRS, Transformer

    lines = coastline.geometry.values
    tree = shapely.STRtree(lines)
    out = {}
    for c in cities.itertuples():
        found = None
        for i, w in enumerate(WINDOWS_DEG):
            wlon = w / max(np.cos(np.radians(c.lat)), 0.2)
            box = shapely.box(c.lon - wlon, c.lat - w, c.lon + wlon, c.lat + w)
            idx = tree.query(box)
            if len(idx):
                wider = WINDOWS_DEG[min(i + 1, len(WINDOWS_DEG) - 1)]
                wlon = wider / max(np.cos(np.radians(c.lat)), 0.2)
                found = tree.query(shapely.box(c.lon - wlon, c.lat - wider, c.lon + wlon, c.lat + wider))
                break
        if found is None:
            out[c.city_id] = np.nan
            continue
        aeqd = CRS.from_proj4(f"+proj=aeqd +lat_0={c.lat} +lon_0={c.lon} +units=m")
        to_local = Transformer.from_crs(4326, aeqd, always_xy=True)
        parts = shapely.transform(lines[found], lambda xy: np.column_stack(to_local.transform(xy[:, 0], xy[:, 1])))
        out[c.city_id] = float(shapely.distance(shapely.Point(0, 0), shapely.union_all(parts))) / 1000
    return pd.Series(out, name="value")


def build_observations(cities: pd.DataFrame, coastline, snapshot_id: str, reference_period: str) -> pd.DataFrame:
    dist = coast_distances(cities, coastline)
    report = {"città": len(cities), "senza costa entro la finestra massima": dist.isna().sum()}
    bad = dist[(dist < 0) | (dist > MAX_KM)]
    if len(bad):
        raise ValidationError(f"Distanze dal mare impossibili: {bad.round(1).to_dict()}")
    dist = dist.dropna()
    out = pd.DataFrame({"city_id": dist.index, "variable_id": VARIABLE_ID, "value": dist.values,
                        "reference_period": reference_period, "method": "harmonised",
                        "snapshot_id": snapshot_id})
    report["mediana (km)"] = round(float(dist.median()), 1)
    report["entro 10 km dal mare"] = int((dist <= 10).sum())
    report["più lontane"] = ", ".join(f"{k} {v:.0f} km" for k, v in dist.nlargest(3).items())
    out.attrs["report"] = report
    return out


def load(db_path: Path, raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    import duckdb

    zip_path = raw_dir / ZIP_NAME
    if not zip_path.exists():
        raise ValidationError(f"{zip_path} non esiste: lancia prima `python -m cityfit.coast download`")
    version = version_of(zip_path) or "sconosciuta"
    file_hash = sha256(zip_path)
    snapshot_id = f"{SOURCE_ID}@{version}"

    con = duckdb.connect(str(db_path))
    try:
        cities = con.execute("SELECT city_id, lat, lon FROM cities").df()
        obs = build_observations(cities, read_coastline(zip_path), snapshot_id, f"Natural Earth {version}")
        con.execute("BEGIN")
        sync_sources(con)
        con.execute("""INSERT INTO source_snapshots VALUES (?,?,?,?,?,?)
                       ON CONFLICT (snapshot_id) DO UPDATE SET retrieved_at = excluded.retrieved_at,
                           file_name = excluded.file_name, sha256 = excluded.sha256""",
                    [snapshot_id, SOURCE_ID, datetime.now(timezone.utc).replace(tzinfo=None),
                     f"natural_earth/{ZIP_NAME}", file_hash, version])
        con.execute("DELETE FROM observations WHERE variable_id = ?", [VARIABLE_ID])
        con.execute("""INSERT INTO variables VALUES (?,?,?,?,?,?)
                       ON CONFLICT (variable_id) DO UPDATE SET label = excluded.label,
                           description = excluded.description""",
                    [VARIABLE_ID, "environment", "Distanza dal mare", "km", None,
                     "Distanza dal centroide della città (pesato per popolazione) alla linea di costa "
                     "marina più vicina. Natural Earth 1:10m, pubblico dominio. I laghi non contano."])
        con.register("new_obs", obs)
        con.execute("INSERT INTO observations BY NAME SELECT * FROM new_obs")
        con.execute("COMMIT")
    finally:
        con.close()
    return obs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cityfit.coast")
    p.add_argument("cmd", choices=["download", "load"])
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = p.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    if args.cmd == "download":
        download()
        return 0
    try:
        obs = load(args.db)
    except ValidationError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1
    print(f"{len(obs):,} distanze dal mare caricate (snapshot {obs['snapshot_id'].iloc[0]})")
    for k, v in obs.attrs["report"].items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
