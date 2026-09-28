"""Temperatura e pioggia mese per mese da ERA5-Land monthly (normale 1991-2020).

Uso (dopo `cityfit.ucdb build`):
    python -m cityfit.era5 download    # scarica da Copernicus, un file per riquadro; si può interrompere e riprendere
    python -m cityfit.era5 load        # calcola le medie mensili per città e le carica in observations

Il download richiede la chiave Copernicus in ~/.cdsapirc (mai nel repo).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from cityfit.ucdb import CONFIG, ROOT, ValidationError, sha256, sync_sources

DEFAULT_DB = ROOT / "data" / "cityfit.duckdb"
RAW_DIR = ROOT / "data" / "raw" / "era5_land"
MANIFEST = "manifest.json"
EARTH_RADIUS_KM = 6371.0


def load_config() -> dict:
    return yaml.safe_load((CONFIG / "era5.yaml").read_text(encoding="utf-8"))


def variable_id(var: str, month: int) -> str:
    return f"climate.{var}_m{month:02d}"


# ---------------------------------------------------------------- riquadri
def tiles_for(cities: pd.DataFrame, cfg: dict) -> dict[str, dict]:
    """Raggruppa le città in riquadri: una richiesta a Copernicus per riquadro."""
    size, margin = cfg["tile_degrees"], cfg["margin_degrees"]
    tiles: dict[str, dict] = {}
    for c in cities.itertuples():
        lat0 = math.floor(c.lat / size) * size
        lon0 = math.floor(c.lon / size) * size
        key = f"{'n' if lat0 >= 0 else 's'}{abs(lat0):02d}_{'e' if lon0 >= 0 else 'w'}{abs(lon0):03d}"
        tile = tiles.setdefault(key, {
            # ordine richiesto da Copernicus: Nord, Ovest, Sud, Est
            "area": [min(lat0 + size + margin, 90), max(lon0 - margin, -180),
                     max(lat0 - margin, -90), min(lon0 + size + margin, 180)],
            "city_ids": [],
        })
        tile["city_ids"].append(c.city_id)
    return tiles


def cds_request(cfg: dict, area: list[float]) -> dict:
    first, last = cfg["years"]
    return {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": [v["cds_name"] for v in cfg["variables"].values()],
        "year": [str(y) for y in range(first, last + 1)],
        "month": [f"{m:02d}" for m in range(1, 13)],
        "time": ["00:00"],
        "area": area,
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


# ---------------------------------------------------------------- download
def read_manifest(raw_dir: Path) -> dict:
    path = raw_dir / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"tiles": {}}


def write_manifest(raw_dir: Path, manifest: dict) -> None:
    (raw_dir / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")


def download(cities: pd.DataFrame, cfg: dict, raw_dir: Path, client=None) -> dict:
    """Scarica i riquadri che mancano. Se si interrompe, al riavvio riparte da dove era arrivato."""
    tiles = tiles_for(cities, cfg)
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(raw_dir)
    manifest.update(dataset=cfg["dataset"], years=cfg["years"])
    todo = [k for k in sorted(tiles) if k not in manifest["tiles"]
            or not (raw_dir / manifest["tiles"][k]["file"]).exists()]
    print(f"{len(tiles)} riquadri per {len(cities)} città: {len(tiles) - len(todo)} già scaricati, "
          f"{len(todo)} da scaricare")
    if todo and client is None:
        import cdsapi
        client = cdsapi.Client()

    for i, key in enumerate(todo, 1):
        area = tiles[key]["area"]
        print(f"[{i}/{len(todo)}] riquadro {key} ({len(tiles[key]['city_ids'])} città)")
        target = raw_dir / f"{key}.nc"
        partial = raw_dir / f"{key}.nc.part"
        client.retrieve(cfg["dataset"], cds_request(cfg, area), str(partial))
        partial.replace(target)  # solo i file completi hanno il nome definitivo
        manifest["tiles"][key] = {
            "file": target.name, "sha256": sha256(target), "area": area,
            "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        write_manifest(raw_dir, manifest)  # salvato dopo ogni riquadro
    return manifest


# ---------------------------------------------------------------- lettura
def open_tile(path: Path):
    """Apre un file ERA5-Land. Copernicus a volte manda uno zip con più .nc dentro: li unisce."""
    import xarray as xr

    if zipfile.is_zipfile(path):
        extract_dir = path.with_suffix(".unzipped")
        with zipfile.ZipFile(path) as z:
            z.extractall(extract_dir)
        ds = xr.merge([xr.open_dataset(p).load() for p in sorted(extract_dir.glob("*.nc"))],
                      compat="override")
    else:
        ds = xr.open_dataset(path).load()
    return normalize(ds)


def normalize(ds):
    """Il nuovo Copernicus chiama il tempo `valid_time` e aggiunge coordinate inutili (`number`, `expver`)."""
    if "valid_time" in ds.dims:
        ds = ds.rename({"valid_time": "time"})
    for extra in ("number", "expver"):
        if extra in ds.coords and extra not in ds.dims:
            ds = ds.drop_vars(extra)
    return ds


def _distance_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def nearest_land_cell(ds, nc_name: str, lat: float, lon: float, max_km: float):
    """Cella con dati più vicina alla città. ERA5-Land è vuoto sul mare: sulla costa si sposta a terra.

    Restituisce (lat, lon, distanza_km, era_la_cella_più_vicina) oppure None."""
    field = ds[nc_name]
    has_data = field.notnull().any("time").values  # (lat, lon)
    lats, lons = np.meshgrid(ds["latitude"].values, ds["longitude"].values, indexing="ij")
    dist = _distance_km(lat, lon, lats, lons)
    nearest_any = np.unravel_index(np.argmin(dist), dist.shape)
    dist_land = np.where(has_data, dist, np.inf)
    idx = np.unravel_index(np.argmin(dist_land), dist.shape)
    if not np.isfinite(dist_land[idx]) or dist_land[idx] > max_km:
        return None
    return float(lats[idx]), float(lons[idx]), float(dist_land[idx]), idx == nearest_any


def to_units(var: str, series: pd.Series) -> pd.Series:
    """ERA5-Land monthly: temperatura in kelvin; pioggia in metri AL GIORNO (media del mese)."""
    if var == "temp_mean":
        return series - 273.15
    if var == "precip":
        return series * 1000 * series.index.days_in_month  # m/giorno -> mm nel mese
    raise ValueError(var)


def monthly_normals(series: pd.Series, years: list[int], percentiles: list[int]) -> pd.DataFrame | None:
    """Da 30 anni x 12 mesi a 12 righe: media, percentile basso e alto tra gli anni."""
    first, last = years
    s = series[(series.index.year >= first) & (series.index.year <= last)].dropna()
    per_month = s.groupby(s.index.month)
    counts = per_month.size()
    if len(counts) < 12 or (counts < last - first + 1).any():
        return None  # anni mancanti: meglio niente che una media su un periodo diverso
    lo, hi = percentiles
    out = pd.DataFrame({
        "value": per_month.mean(),
        "value_low": per_month.quantile(lo / 100),
        "value_high": per_month.quantile(hi / 100),
    })
    out.index.name = "month"
    return out


# ---------------------------------------------------------------- trasformazione
def build_observations(cities: pd.DataFrame, datasets: dict, cfg: dict, snapshot_id: str) -> pd.DataFrame:
    """`datasets`: riquadro -> dataset xarray già aperto. Restituisce il formato lungo di observations."""
    tiles = tiles_for(cities, cfg)
    by_city = {cid: key for key, t in tiles.items() for cid in t["city_ids"]}
    period = f"{cfg['years'][0]}-{cfg['years'][1]}"
    report = {"città": len(cities), "senza cella di terra": [], "cella spostata (costa)": 0,
              "anni incompleti": [], "intervallo allargato per contenere la media": 0}
    rows, problems = [], []

    for c in cities.itertuples():
        key = by_city[c.city_id]
        if key not in datasets:
            raise ValidationError(f"Riquadro {key} non scaricato: lancia `python -m cityfit.era5 download`")
        ds = normalize(datasets[key])
        first_var = next(iter(cfg["variables"].values()))["nc_name"]
        cell = nearest_land_cell(ds, first_var, c.lat, c.lon, cfg["max_land_distance_km"])
        if cell is None:
            report["senza cella di terra"].append(c.city_id)
            continue
        cell_lat, cell_lon, _, was_nearest = cell
        report["cella spostata (costa)"] += int(not was_nearest)

        for var, v in cfg["variables"].items():
            raw = ds[v["nc_name"]].sel(latitude=cell_lat, longitude=cell_lon).to_series()
            normals = monthly_normals(to_units(var, raw), cfg["years"], cfg["interval_percentiles"])
            if normals is None:
                report["anni incompleti"].append(f"{c.city_id}:{var}")
                continue
            low, high = v["range"]
            bad = normals[~normals["value"].between(low, high)]
            for month, r in bad.iterrows():
                problems.append(f"{c.city_id} {var} mese {month}: {r.value:.1f} fuori da [{low}, {high}]")
            # Con distribuzioni molto asimmetriche (pioggia nei mesi secchi) la media può uscire
            # dai percentili: allarghiamo l'intervallo per contenerla, e lo contiamo.
            widened = (normals["value"] < normals["value_low"]) | (normals["value"] > normals["value_high"])
            report["intervallo allargato per contenere la media"] += int(widened.sum())
            normals["value_low"] = normals[["value_low", "value"]].min(axis=1)
            normals["value_high"] = normals[["value_high", "value"]].max(axis=1)
            for month, r in normals.iterrows():
                rows.append({"city_id": c.city_id, "variable_id": variable_id(var, month),
                             "value": r.value, "value_low": r.value_low, "value_high": r.value_high})

    if problems:
        raise ValidationError("Controllo di plausibilità fallito:\n  " + "\n  ".join(problems[:20]))
    out = pd.DataFrame(rows)
    out["reference_period"] = period
    out["method"] = "modelled"  # rianalisi = modello + osservazioni: per questo serve l'intervallo
    out["snapshot_id"] = snapshot_id
    out.attrs["report"] = report
    return out


def compare_with_ucdb(con, obs: pd.DataFrame) -> dict:
    """Controllo incrociato con il clima UCDB (fonte e periodo diversi, ma devono essere vicini).

    Se la pioggia annua fosse 30 volte diversa, avremmo sbagliato le unità: meglio fermarsi."""
    ucdb = con.execute("""SELECT city_id, variable_id, value FROM observations
                          WHERE variable_id IN ('climate.temp_mean_annual', 'climate.precip_annual')""").df()
    if ucdb.empty:
        return {"confronto con UCDB": "saltato (clima UCDB non caricato)"}
    ucdb = ucdb.pivot(index="city_id", columns="variable_id", values="value")
    temp = obs[obs.variable_id.str.startswith("climate.temp_mean_m")].groupby("city_id")["value"].mean()
    rain = obs[obs.variable_id.str.startswith("climate.precip_m")].groupby("city_id")["value"].sum()
    both = pd.DataFrame({"temp_era5": temp, "rain_era5": rain}).join(ucdb, how="inner")
    temp_diff = both["temp_era5"] - both["climate.temp_mean_annual"]
    rain_ratio = both["rain_era5"] / both["climate.precip_annual"]
    if abs(temp_diff.median()) > 3 or not 0.5 < rain_ratio.median() < 2:
        raise ValidationError(
            f"ERA5 e UCDB troppo diversi (differenza mediana temperatura {temp_diff.median():.1f} °C, "
            f"rapporto mediano pioggia {rain_ratio.median():.2f}): unità sbagliate?")
    worst = rain_ratio.sub(1).abs().sort_values(ascending=False).head(5)
    return {
        "temperatura ERA5 - UCDB (mediana)": f"{temp_diff.median():+.2f} °C",
        "pioggia ERA5 / UCDB (mediana)": f"{rain_ratio.median():.2f}",
        "pioggia: città più diverse": ", ".join(f"{c} x{rain_ratio[c]:.2f}" for c in worst.index),
    }


# ---------------------------------------------------------------- database
def load(db_path: Path, raw_dir: Path, cfg: dict) -> pd.DataFrame:
    import duckdb

    manifest = read_manifest(raw_dir)
    if not manifest["tiles"]:
        raise ValidationError(f"Nessun file in {raw_dir}: lancia prima `python -m cityfit.era5 download`")
    for key, t in manifest["tiles"].items():
        path = raw_dir / t["file"]
        if not path.exists() or sha256(path) != t["sha256"]:
            raise ValidationError(f"{path.name} manca o è cambiato dopo il download: riscaricalo")

    retrieved = max(t["retrieved_at"] for t in manifest["tiles"].values())[:10]
    snapshot_id = f"{cfg['source_id']}@{retrieved}"
    manifest_path = raw_dir / MANIFEST

    con = duckdb.connect(str(db_path))
    try:
        cities = con.execute("SELECT city_id, lat, lon FROM cities").df()
        datasets = {key: open_tile(raw_dir / t["file"]) for key, t in manifest["tiles"].items()}
        obs = build_observations(cities, datasets, cfg, snapshot_id)
        obs.attrs["report"].update(compare_with_ucdb(con, obs))

        var_ids = [variable_id(v, m) for v in cfg["variables"] for m in range(1, 13)]
        con.execute("BEGIN")
        sync_sources(con)  # la fonte può essere stata aggiunta al registro dopo il build
        con.execute("DELETE FROM observations WHERE variable_id IN (SELECT UNNEST(?))", [var_ids])
        # Gli snapshot di download precedenti restano come storico; questo si aggiorna se esiste già.
        con.execute("""INSERT INTO source_snapshots VALUES (?,?,?,?,?,?)
                       ON CONFLICT (snapshot_id) DO UPDATE SET retrieved_at = excluded.retrieved_at,
                           file_name = excluded.file_name, sha256 = excluded.sha256,
                           version = excluded.version""",
                    [snapshot_id, cfg["source_id"], datetime.fromisoformat(retrieved),
                     f"era5_land/{MANIFEST}", sha256(manifest_path), f"{cfg['dataset']} {cfg['years']}"])
        month_names = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
                       "agosto", "settembre", "ottobre", "novembre", "dicembre"]
        for var, v in cfg["variables"].items():
            for m in range(1, 13):
                con.execute("""INSERT INTO variables VALUES (?,?,?,?,?,?)
                               ON CONFLICT (variable_id) DO UPDATE SET label = excluded.label,
                                   unit = excluded.unit, description = excluded.description""",
                            [variable_id(var, m), "climate", f"{v['label']}: {month_names[m - 1]}",
                             v["unit"], v.get("higher_is_better"), v["description"].strip()])
        con.register("new_obs", obs)
        con.execute("INSERT INTO observations BY NAME SELECT * FROM new_obs")
        con.execute("COMMIT")
    finally:
        con.close()
    return obs


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cityfit.era5")
    p.add_argument("cmd", choices=["download", "load"])
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    p.add_argument("--raw", type=Path, default=RAW_DIR)
    args = p.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    cfg = load_config()

    import duckdb

    if not args.db.exists():
        print("ERRORE: database assente, lancia prima `python -m cityfit.ucdb build`", file=sys.stderr)
        return 1
    try:
        if args.cmd == "download":
            with duckdb.connect(str(args.db), read_only=True) as con:
                cities = con.execute("SELECT city_id, lat, lon FROM cities").df()
            download(cities, cfg, args.raw)
            print("Download completato. Ora: python -m cityfit.era5 load")
            return 0
        obs = load(args.db, args.raw, cfg)
    except ValidationError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1
    print(f"{len(obs):,} valori mensili caricati (snapshot {obs['snapshot_id'].iloc[0]})")
    for k, v in obs.attrs["report"].items():
        if isinstance(v, list):
            v = f"{len(v)}" + (f" ({', '.join(v[:10])}{' ...' if len(v) > 10 else ''})" if v else "")
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
