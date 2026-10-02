"""Locali e trasporti da OpenStreetMap (Overpass API), contati dentro ogni centro urbano.

Uso (dopo `cityfit.ucdb build`):
    python -m cityfit.osm download   # una richiesta per città; si può interrompere e riprendere
    python -m cityfit.osm load       # trasforma i conteggi e li carica in observations

Dati © OpenStreetMap contributors, licenza ODbL: i valori derivati restano marcati con
source_id = openstreetmap, così la loro tabella si può pubblicare con la stessa licenza.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from cityfit.ucdb import CONFIG, ROOT, ValidationError, sha256, sync_sources

RAW_DIR = ROOT / "data" / "raw" / "osm"
MANIFEST = "manifest.json"
DEFAULT_DB = ROOT / "data" / "cityfit.duckdb"
SOURCE_ID = "openstreetmap"
USER_AGENT = "CityFit/0.1 (progetto di data science; conteggi aggregati per citta)"


def load_config() -> dict:
    return yaml.safe_load((CONFIG / "osm.yaml").read_text(encoding="utf-8"))


def radius_km(area_km2: float, cfg: dict) -> float:
    """Raggio del cerchio con la stessa superficie del centro urbano."""
    return max(math.sqrt(area_km2 / math.pi), cfg["min_radius_km"])


def build_query(lat: float, lon: float, r_km: float, cfg: dict) -> str:
    around = f"(around:{r_km * 1000:.0f},{lat:.5f},{lon:.5f})"
    parts = [f"[out:json][timeout:{cfg['timeout_seconds']}];"]
    for cat in cfg["categories"].values():
        parts.append(f"{cat['filter']}{around};out count;")
    return "\n".join(parts)


def parse_counts(response: dict, cfg: dict) -> dict[str, int]:
    """Overpass risponde con un elemento `count` per ogni `out count`, nello stesso ordine."""
    counts = [e for e in response.get("elements", []) if e.get("type") == "count"]
    names = list(cfg["categories"])
    if len(counts) != len(names):
        raise ValidationError(f"Risposta Overpass incompleta: {len(counts)} conteggi invece di {len(names)}")
    return {n: int(c["tags"]["total"]) for n, c in zip(names, counts)}


def overpass_post(url: str, query: str, timeout: int) -> dict:
    import requests

    r = requests.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=timeout + 30)
    if r.status_code in (429, 504):  # server occupato: il chiamante aspetta e riprova
        raise ConnectionError(f"Overpass occupato ({r.status_code})")
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------- download
def _ask(post, query: str, cfg: dict, sleep, attempts: int, check) -> dict:
    """Prova `attempts` volte, alternando i server, con attese crescenti; poi rilancia l'ultimo errore."""
    last_error = None
    for attempt in range(attempts):
        url = cfg["servers"][attempt % len(cfg["servers"])]
        try:
            response = post(url, query, cfg["timeout_seconds"])
            check(response)  # verifica subito che la risposta sia completa
            return response
        except Exception as e:  # noqa: BLE001 - rete, server occupato, risposta incompleta
            last_error = e
            sleep(10 * 2 ** attempt)
    raise last_error


def fetch_counts(post, c, r_km: float, cfg: dict, sleep) -> tuple[dict, list[str]]:
    """Una domanda con tutte le categorie; se fallisce, una domanda più piccola per categoria.

    Nelle città molto grandi la domanda unica può superare il tempo massimo del server."""
    query = build_query(c.lat, c.lon, r_km, cfg)
    try:
        return _ask(post, query, cfg, sleep, 4, lambda resp: parse_counts(resp, cfg)), [query]
    except Exception:  # noqa: BLE001
        pass
    elements, queries, base = [], [], None
    for name, cat in cfg["categories"].items():
        one = {**cfg, "categories": {name: cat}}
        q = build_query(c.lat, c.lon, r_km, one)
        resp = _ask(post, q, cfg, sleep, 3, lambda resp, one=one: parse_counts(resp, one))
        elements.append(next(e for e in resp["elements"] if e.get("type") == "count"))
        base = base or resp.get("osm3s")
        queries.append(q)
    return {"osm3s": base or {}, "elements": elements, "split_by_category": True}, queries


def read_manifest(raw_dir: Path) -> dict:
    path = raw_dir / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"cities": {}}


def download(cities: pd.DataFrame, cfg: dict, raw_dir: Path, post=overpass_post, sleep=time.sleep) -> dict:
    """Una richiesta per città; le risposte già salvate non si riscaricano."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(raw_dir)
    todo = [c for c in cities.itertuples() if c.city_id not in manifest["cities"]
            or not (raw_dir / manifest["cities"][c.city_id]["file"]).exists()]
    print(f"{len(cities)} città: {len(cities) - len(todo)} già scaricate, {len(todo)} da scaricare")

    for i, c in enumerate(todo, 1):
        if pd.isna(c.area_km2) or c.area_km2 <= 0:
            print(f"[{i}/{len(todo)}] {c.city_id}: saltata, superficie del centro urbano mancante")
            continue
        r = radius_km(c.area_km2, cfg)
        try:
            response, queries = fetch_counts(post, c, r, cfg, sleep)
        except Exception as e:  # noqa: BLE001
            print(f"[{i}/{len(todo)}] {c.city_id}: NON scaricata ({e}). Rilancia più tardi.")
            continue
        target = raw_dir / f"{c.city_id}.json"
        target.write_text(json.dumps({"query": "\n\n".join(queries), "radius_km": r, "response": response}),
                          encoding="utf-8")
        manifest["cities"][c.city_id] = {
            "file": target.name, "sha256": sha256(target), "radius_km": r,
            "osm_base": response.get("osm3s", {}).get("timestamp_osm_base"),
            "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        (raw_dir / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        print(f"[{i}/{len(todo)}] {c.city_id} ok" + (" (una domanda per categoria)" if len(queries) > 1 else ""))
        sleep(cfg["pause_seconds"])
    return manifest


# ---------------------------------------------------------------- trasformazione
def build_observations(cities: pd.DataFrame, counts: dict[str, dict], cfg: dict,
                       snapshot_id: str, reference_period: str) -> pd.DataFrame:
    """`counts`: city_id -> {categoria: conteggio}. `cities` ha population e area_km2."""
    cities = cities.set_index("city_id")
    missing = sorted(set(cities.index) - set(counts))
    rows, problems = [], []
    for city_id, cat_counts in counts.items():
        c = cities.loc[city_id]
        for name, cat in cfg["categories"].items():
            n = cat_counts[name]
            value = {"population_10k": n / (c.population / 10_000),
                     "area_km2": n / c.area_km2, "none": float(n)}[cat["per"]]
            low, high = cat["range"]
            if not low <= value <= high:
                problems.append(f"{city_id} {name}: {value:.1f} fuori da [{low}, {high}]")
            rows.append({"city_id": city_id, "variable_id": cat["variable_id"], "value": value})
    if problems:
        raise ValidationError("Controllo di plausibilità fallito:\n  " + "\n  ".join(problems[:20]))

    out = pd.DataFrame(rows)
    out["reference_period"] = reference_period
    out["method"] = "harmonised"
    out["snapshot_id"] = snapshot_id
    out.attrs["report"] = {
        "città con dati": len(counts),
        "città non ancora scaricate": missing,
        "possibile mappatura incompleta": flag_incomplete(out, cities, cfg),
    }
    return out


def flag_incomplete(obs: pd.DataFrame, cities: pd.DataFrame, cfg: dict) -> list[str]:
    """Città con ristoranti per abitante molto sotto la mediana del proprio Paese."""
    var = cfg["categories"]["restaurants"]["variable_id"]
    r = obs[obs.variable_id == var].set_index("city_id")["value"].to_frame()
    r["country"] = cities.loc[r.index, "country_iso3"].values
    median = r.groupby("country")["value"].transform("median")
    return sorted(r.index[r["value"] < cfg["incomplete_mapping_ratio"] * median])


# ---------------------------------------------------------------- database
def load(db_path: Path, raw_dir: Path, cfg: dict) -> pd.DataFrame:
    import duckdb

    manifest = read_manifest(raw_dir)
    if not manifest["cities"]:
        raise ValidationError(f"Nessun file in {raw_dir}: lancia prima `python -m cityfit.osm download`")
    counts = {}
    for city_id, m in manifest["cities"].items():
        path = raw_dir / m["file"]
        if not path.exists() or sha256(path) != m["sha256"]:
            raise ValidationError(f"{path.name} manca o è cambiato dopo il download: riscaricalo")
        counts[city_id] = parse_counts(json.loads(path.read_text(encoding="utf-8"))["response"], cfg)

    bases = sorted(m["osm_base"] for m in manifest["cities"].values() if m.get("osm_base"))
    period = f"OSM {bases[0][:10]}..{bases[-1][:10]}" if bases else "OSM data sconosciuta"
    retrieved = max(m["retrieved_at"] for m in manifest["cities"].values())[:10]
    snapshot_id = f"{SOURCE_ID}@{retrieved}"

    con = duckdb.connect(str(db_path))
    try:
        cities = con.execute("SELECT city_id, population, area_km2, country_iso3 FROM cities").df()
        known = {k: v for k, v in counts.items() if k in set(cities.city_id)}
        obs = build_observations(cities, known, cfg, snapshot_id, period)
        obs.attrs["report"]["file di città non più nel database"] = len(counts) - len(known)

        var_ids = [cat["variable_id"] for cat in cfg["categories"].values()]
        con.execute("BEGIN")
        sync_sources(con)
        con.execute("""INSERT INTO source_snapshots VALUES (?,?,?,?,?,?)
                       ON CONFLICT (snapshot_id) DO UPDATE SET retrieved_at = excluded.retrieved_at,
                           sha256 = excluded.sha256, version = excluded.version""",
                    [snapshot_id, SOURCE_ID, datetime.fromisoformat(retrieved), f"osm/{MANIFEST}",
                     sha256(raw_dir / MANIFEST), period])
        con.execute("DELETE FROM observations WHERE variable_id IN (SELECT UNNEST(?))", [var_ids])
        for cat in cfg["categories"].values():
            domain = cat["variable_id"].split(".")[0]
            con.execute("""INSERT INTO variables VALUES (?,?,?,?,?,?)
                           ON CONFLICT (variable_id) DO UPDATE SET label = excluded.label,
                               unit = excluded.unit, description = excluded.description""",
                        [cat["variable_id"], domain, cat["label"], cat["unit"], None,
                         f"Conteggio OpenStreetMap ({cat['filter']}) nel cerchio equivalente al centro "
                         "urbano. © OpenStreetMap contributors, ODbL."])
        con.register("new_obs", obs)
        con.execute("INSERT INTO observations BY NAME SELECT * FROM new_obs")
        con.execute("COMMIT")
    finally:
        con.close()
    return obs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cityfit.osm")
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
                cities = con.execute("SELECT city_id, lat, lon, area_km2 FROM cities").df()
            m = download(cities, cfg, args.raw)
            missing = len(cities) - len(m["cities"])
            print("Download completato. Ora: python -m cityfit.osm load" if not missing
                  else f"{missing} città non scaricate: rilancia lo stesso comando per riprovare")
            return 0
        obs = load(args.db, args.raw, cfg)
    except ValidationError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1
    print(f"{len(obs):,} valori OSM caricati (snapshot {obs['snapshot_id'].iloc[0]})")
    for k, v in obs.attrs["report"].items():
        if isinstance(v, list):
            v = f"{len(v)}" + (f" ({', '.join(v[:10])}{' ...' if len(v) > 10 else ''})" if v else "")
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
