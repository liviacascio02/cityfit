"""Costruisce la tabella `cities` dal GHS Urban Centre Database (UCDB R2024A).

Uso:
    python -m cityfit.ucdb inspect data/raw/<file>.xlsx
    python -m cityfit.ucdb build   data/raw/<file>.xlsx --gpkg data/raw/<file>.gpkg
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"
SOURCE_ID = "ghsl_ucdb_r2024a"

OUTPUT_COLUMNS = [
    "city_id", "ucdb_id", "name", "name_ascii", "aliases", "country_name", "country_iso3",
    "lat", "lon", "population", "pop_year", "area_km2", "is_capital", "plausibility",
    "coord_method", "tier",
]


class ValidationError(Exception):
    pass


# ---------------------------------------------------------------- lettura
def read_table(path: Path, sheet: str | None = None) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, low_memory=False)
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(path, sheet_name=sheet or 0)
    raise ValueError(f"Formato non supportato: {suffix}")


CENTROID_LAYER = "UC_centroids"


def read_coordinates(gpkg: Path, id_col: str, lat_col: str, lon_col: str) -> pd.DataFrame:
    """Coordinate dal GeoPackage, in ordine di preferenza:
    1. colonne lat/lon del centroide pesato per popolazione;
    2. i punti del layer UC_centroids forniti dal JRC;
    3. il centroide geometrico dei poligoni (ultima risorsa)."""
    import geopandas as gpd
    import pyogrio

    layers = [name for name, _ in pyogrio.list_layers(gpkg)]
    layer = CENTROID_LAYER if CENTROID_LAYER in layers else layers[0]
    gdf = gpd.read_file(gpkg, layer=layer)
    print(f"  layer coordinate: {layer} | colonne: {[c for c in gdf.columns if c != 'geometry']}")

    if id_col not in gdf.columns:
        raise ValidationError(f"Colonna id '{id_col}' assente nel layer {layer}")

    if lat_col in gdf.columns and lon_col in gdf.columns:
        lat = pd.to_numeric(gdf[lat_col], errors="coerce")
        lon = pd.to_numeric(gdf[lon_col], errors="coerce")
        print(f"  valori grezzi: lat {lat.min():.2f}..{lat.max():.2f}, lon {lon.min():.2f}..{lon.max():.2f}")
        if lat.abs().median() > 90 or lon.abs().median() > 180:
            # Colonne in unità proiettate (metri), non in gradi: le convertiamo.
            print(f"  colonne in coordinate proiettate ({gdf.crs}), converto in WGS84")
            pts = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs=gdf.crs).to_crs(4326)
            lat, lon = pd.Series(pts.y.values), pd.Series(pts.x.values)
        out = pd.DataFrame({"lat": lat.values, "lon": lon.values})
        out["coord_method"] = "pop_weighted"

        # Righe con valori non validi (segnaposto, vuoti): ripiego sulla geometria del punto.
        bad = ~(out["lat"].between(-90, 90) & out["lon"].between(-180, 180))
        if bad.any():
            print(f"  {int(bad.sum())} righe con coordinate non valide: uso la geometria del punto")
            pts = gdf.geometry[bad.values].to_crs(4326)
            out.loc[bad, "lat"] = pts.y.values
            out.loc[bad, "lon"] = pts.x.values
            out.loc[bad, "coord_method"] = "ucdb_centroid"
    elif layer == CENTROID_LAYER:
        pts = gdf.geometry.to_crs(4326)
        out = pd.DataFrame({"lat": pts.y.values, "lon": pts.x.values})
        out["coord_method"] = "ucdb_centroid"
    else:
        pts = gdf.geometry.centroid.to_crs(4326)
        out = pd.DataFrame({"lat": pts.y.values, "lon": pts.x.values})
        out["coord_method"] = "geometric"
    out["ucdb_id"] = pd.to_numeric(gdf[id_col], errors="coerce").values
    return out.dropna(subset=["ucdb_id"]).astype({"ucdb_id": "int64"}).set_index("ucdb_id")


def inspect(path: Path) -> str:
    """Elenca fogli e colonne per capire dove stanno i dati."""
    if path.suffix.lower() == ".csv":
        sheets = {"(csv)": pd.read_csv(path, nrows=3)}
    else:
        sheets = pd.read_excel(path, sheet_name=None, nrows=3)
    out = []
    for name, df in sheets.items():
        out.append(f"== {name}: {len(df.columns)} colonne")
        out.append("   " + ", ".join(map(str, df.columns[:20])) + (" ..." if len(df.columns) > 20 else ""))
    return "\n".join(out)


# ---------------------------------------------------------------- pulizia testi
def fix_mojibake(text):
    """Ripara testo UTF-8 letto come Latin-1 (es. 'MÃ³stoles' -> 'Móstoles')."""
    if not isinstance(text, str) or not re.search(r"[ÃÂÅÄ]", text):
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        try:
            return text.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text


# Lettere che NFKD non scompone (senza questa tabella "Łódź" diventerebbe "odz") e
# traslitterazione di cirillico e greco (senza, "Москва" diventerebbe una stringa vuota).
_LATIN = {"ß": "ss", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ł": "l",
          "Ł": "L", "đ": "d", "Đ": "D", "þ": "th", "Þ": "Th", "ð": "d", "Ð": "D", "ı": "i", "ħ": "h",
          "Ħ": "H"}
_CYRILLIC = dict(zip("абвгдезийклмнопрстуфхцыэ", "abvgdeziyklmnoprstufkhcye"))
_CYRILLIC.update({"ё": "e", "ж": "zh", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ь": "",
                  "ю": "yu", "я": "ya", "є": "ye", "і": "i", "ї": "yi", "ґ": "g", "ў": "u",
                  "ђ": "dj", "ј": "j", "љ": "lj", "њ": "nj", "ћ": "c", "џ": "dz", "ѓ": "gj",
                  "ќ": "kj", "ѕ": "dz", "х": "kh", "ц": "ts"})
_GREEK = dict(zip("αβγδεζηικλμνξοπρστυφχω", "abgdeziiklmnxoprsstyfho"))
_GREEK.update({"θ": "th", "ψ": "ps", "χ": "ch"})
_TRANSLIT = {**_LATIN}
for _table in (_CYRILLIC, _GREEK):
    for _k, _v in _table.items():
        _TRANSLIT[_k] = _v
        _TRANSLIT[_k.upper()] = _v.capitalize()


def to_ascii(text: str) -> str:
    # Lettera per lettera: prima così com'è (й, ї hanno una voce propria), poi senza accenti
    # (così anche le lettere greche accentate come ή trovano la loro voce).
    base = "".join(
        _TRANSLIT[ch] if ch in _TRANSLIT
        else "".join(_TRANSLIT.get(c, c) for c in unicodedata.normalize("NFD", ch))
        for ch in unicodedata.normalize("NFC", text)
    )
    return unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode().strip()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", to_ascii(text).lower()).strip("-") or "city"


# ---------------------------------------------------------------- trasformazione
def build_cities(df: pd.DataFrame, cfg: dict, countries: dict, coords: pd.DataFrame) -> pd.DataFrame:
    cols = cfg["columns"]
    for required in ("ucdb_id", "name", "population", "country_name"):
        if not cols.get(required):
            raise ValidationError(f"Colonna '{required}' non mappata in ucdb_columns.yaml")

    out = pd.DataFrame(index=df.index)
    out["ucdb_id"] = pd.to_numeric(df[cols["ucdb_id"]], errors="coerce")
    out["population"] = pd.to_numeric(df[cols["population"]], errors="coerce")
    out["country_name"] = df[cols["country_name"]].astype("string").str.strip()
    out["area_km2"] = pd.to_numeric(df[cols["area_km2"]], errors="coerce") if cols.get("area_km2") else None
    out["is_capital"] = df[cols["is_capital"]].eq(1) if cols.get("is_capital") else None
    out["plausibility"] = df[cols["plausibility"]] if cols.get("plausibility") else None

    out["name"] = df[cols["name"]].map(fix_mojibake).astype("string").str.strip()
    if cols.get("aliases"):
        sep = cfg.get("name_list_separator") or ";"
        out["aliases"] = df[cols["aliases"]].map(fix_mojibake).map(
            lambda s, sep=sep: _aliases(s, sep))
    else:
        out["aliases"] = None

    # Paesi: ogni nome deve avere un codice ISO, altrimenti ci fermiamo.
    missing = sorted(set(out["country_name"].dropna()) - set(countries))
    if missing:
        raise ValidationError(f"Paesi senza codice ISO3 in countries.yaml: {missing}")
    out["country_iso3"] = out["country_name"].map(countries)

    # Coordinate dal GeoPackage, unite per id.
    out = out.join(coords, on="ucdb_id")

    report = {"total_rows": len(out)}
    report["no_coordinates"] = int(out["lat"].isna().sum())
    out = out.dropna(subset=["ucdb_id", "name", "population", "lat", "lon"])
    report["dropped_missing"] = report["total_rows"] - len(out)

    excluded = cfg.get("exclude_plausibility") or []
    if excluded:
        mask = out["plausibility"].isin(excluded)
        report["dropped_low_plausibility"] = int(mask.sum())
        out = out[~mask]

    below = out["population"] < cfg.get("min_population", 0)
    report["below_min_population"] = int(below.sum())
    out = out[~below].copy()

    out["ucdb_id"] = out["ucdb_id"].astype("int64")
    out["population"] = out["population"].round().astype("int64")
    out["pop_year"] = int(cfg.get("population_year", 2025))
    out["name_ascii"] = out["name"].map(to_ascii)
    out["tier"] = "C"

    out = out.sort_values("population", ascending=False)
    out["city_id"] = _unique_slugs(out)
    validate(out)

    result = out[OUTPUT_COLUMNS].reset_index(drop=True)
    result.attrs["report"] = report
    return result


def _aliases(names, sep: str):
    if not isinstance(names, str):
        return None
    parts = [p.strip() for p in names.split(sep) if p.strip()]
    return "|".join(parts[1:]) or None  # il primo coincide col nome principale


def _unique_slugs(df: pd.DataFrame) -> list[str]:
    """nome-paese; in caso di omonimi nello stesso paese aggiunge l'id UCDB."""
    base = [f"{slugify(n)}-{str(c).lower()}" for n, c in zip(df["name"], df["country_iso3"])]
    counts = pd.Series(base).value_counts()
    return [b if counts[b] == 1 else f"{b}-{uid}" for b, uid in zip(base, df["ucdb_id"])]


def validate(df: pd.DataFrame) -> None:
    problems = []
    if df["ucdb_id"].duplicated().any():
        problems.append("ucdb_id duplicati")
    if df["city_id"].duplicated().any():
        problems.append("city_id duplicati")
    if not df["lat"].between(-90, 90).all() or not df["lon"].between(-180, 180).all():
        problems.append("coordinate fuori range (proiezione non convertita?)")
    if (df["population"] <= 0).any():
        problems.append("popolazione non positiva")
    if problems:
        raise ValidationError("; ".join(problems))


# ---------------------------------------------------------------- caricamento
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_sources(con, sources: list[dict] | None = None) -> None:
    """Copia il registro config/sources.yaml nella tabella sources (aggiunge o aggiorna le voci).

    Lo chiamano il build e ogni loader: così una fonte aggiunta al registro dopo il build
    è comunque nel database quando serve."""
    if sources is None:
        sources = yaml.safe_load((CONFIG / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    for s in sources:
        con.execute(
            """INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT (source_id) DO UPDATE SET name = excluded.name,
                   publisher = excluded.publisher, url = excluded.url, license = excluded.license,
                   commercial_use = excluded.commercial_use, attribution = excluded.attribution,
                   update_frequency = excluded.update_frequency, status = excluded.status,
                   notes = excluded.notes""",
            [s["source_id"], s["name"], s.get("publisher"), s.get("url"), s["license"],
             str(s["commercial_use"]).lower(), s.get("attribution"),
             str(s.get("update_frequency")), s.get("status"), s.get("notes")],
        )


REGION_GLOB = "GHS_UCDB_*.xlsx"


def find_regions(raw_dir: Path) -> list[tuple[Path, Path]]:
    """Le coppie .xlsx + .gpkg dell'UCDB in data/raw, una per regione (Europa, Oceania...)."""
    pairs = []
    for xlsx in sorted(raw_dir.glob(REGION_GLOB)):
        gpkg = xlsx.with_suffix(".gpkg")
        if not gpkg.exists():
            raise ValidationError(f"Manca {gpkg.name} accanto a {xlsx.name}: servono entrambi i file")
        pairs.append((xlsx, gpkg))
    if not pairs:
        raise ValidationError(f"Nessun file {REGION_GLOB} in {raw_dir}")
    return pairs


def coords_for_region(coords: pd.DataFrame, df: pd.DataFrame, id_col: str) -> pd.DataFrame:
    """Il layer UC_centroids di OGNI .gpkg regionale contiene i centroidi di tutto il mondo:
    teniamo solo i centri urbani elencati nell'Excel della stessa regione."""
    ids = set(pd.to_numeric(df[id_col], errors="coerce").dropna().astype("int64"))
    return coords[coords.index.isin(ids)]


def region_name(path: Path) -> str:
    """GHS_UCDB_REGION_NORTHERN_AMERICA_R2024A.xlsx -> NORTHERN_AMERICA."""
    name = re.sub(r"^GHS_UCDB_(REGION_)?", "", path.stem)
    return re.sub(r"_R20\d\d[A-Z]?$", "", name) or path.stem


def snapshot_for(path: Path, when: datetime) -> str:
    return f"{SOURCE_ID}:{region_name(path)}@{when:%Y-%m-%d}"


def load_into_duckdb(cities: pd.DataFrame, raw_path: Path | list[Path], db_path: Path,
                     region_of: dict[int, Path] | None = None) -> str:
    """Ricrea il database. Con più regioni, `region_of` dice da quale file viene ogni città:
    ogni file ha il suo snapshot (con il suo sha256)."""
    import duckdb

    sources = yaml.safe_load((CONFIG / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    ucdb = next(s for s in sources if s["source_id"] == SOURCE_ID)
    raw_paths = raw_path if isinstance(raw_path, list) else [raw_path]

    # Il database è un prodotto derivato: si ricostruisce sempre da zero dai file in data/raw.
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    con.execute((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
    sync_sources(con, sources)

    now = datetime.now(timezone.utc)
    snapshots = {}
    for path in raw_paths:
        snapshots[path] = snapshot_for(path, now)
        con.execute(
            "INSERT INTO source_snapshots VALUES (?,?,?,?,?,?)",
            [snapshots[path], SOURCE_ID, now.replace(tzinfo=None), path.name,
             sha256(path), ucdb.get("version")],
        )
    if region_of is None:
        cities = cities.assign(snapshot_id=snapshots[raw_paths[0]])
    else:
        cities = cities.assign(snapshot_id=cities["ucdb_id"].map(lambda i: snapshots[region_of[i]]))
    con.register("new_cities", cities)
    con.execute("INSERT INTO cities BY NAME SELECT * FROM new_cities")
    con.close()
    return ", ".join(snapshots.values())


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cityfit.ucdb")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("inspect")
    pi.add_argument("path", type=Path)
    pb = sub.add_parser("build")
    pb.add_argument("path", type=Path, nargs="?",
                    help="un solo .xlsx; senza: tutte le regioni GHS_UCDB_*.xlsx in data/raw")
    pb.add_argument("--gpkg", type=Path, help="GeoPackage della stessa regione (con `path`)")
    pb.add_argument("--db", type=Path, default=ROOT / "data" / "cityfit.duckdb")
    args = p.parse_args(argv)

    if args.cmd == "inspect":
        print(inspect(args.path))
        return 0

    cfg = yaml.safe_load((CONFIG / "ucdb_columns.yaml").read_text(encoding="utf-8"))
    countries = yaml.safe_load((CONFIG / "countries.yaml").read_text(encoding="utf-8"))
    if args.path:
        pairs = [(args.path, args.gpkg or args.path.with_suffix(".gpkg"))]
    else:
        try:
            pairs = find_regions(ROOT / "data" / "raw")
        except ValidationError as e:
            print(f"ERRORE: {e}", file=sys.stderr)
            return 1

    frames, coord_frames, region_of = [], [], {}
    for xlsx, gpkg in pairs:
        print(f"Regione {region_name(xlsx)}: leggo {xlsx.name}")
        df = read_table(xlsx, cfg.get("sheet"))
        frames.append(df)
        all_coords = read_coordinates(gpkg, cfg["columns"]["ucdb_id"],
                                      cfg["coordinates"]["lat"], cfg["coordinates"]["lon"])
        region_coords = coords_for_region(all_coords, df, cfg["columns"]["ucdb_id"])
        print(f"  {len(region_coords):,} centroidi di questa regione (su {len(all_coords):,} nel file)")
        coord_frames.append(region_coords)
        for uid in pd.to_numeric(df[cfg["columns"]["ucdb_id"]], errors="coerce").dropna():
            region_of[int(uid)] = xlsx
    coords = pd.concat(coord_frames)
    if coords.index.duplicated().any():
        print("ERRORE: lo stesso centro urbano compare in due regioni", file=sys.stderr)
        return 1
    try:
        cities = build_cities(pd.concat(frames, ignore_index=True), cfg, countries, coords)
    except ValidationError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1

    cities.to_csv(ROOT / "data" / "processed" / "cities.csv", index=False, encoding="utf-8")
    snap = load_into_duckdb(cities, [x for x, _ in pairs], args.db, region_of)
    print(f"{len(cities):,} città caricate (snapshot {snap})")
    per_region = cities["ucdb_id"].map(lambda i: region_name(region_of[i])).value_counts()
    print(f"  per regione: {per_region.to_dict()}")
    for k, v in cities.attrs["report"].items():
        print(f"  {k}: {v}")
    print(f"  metodo coordinate: {cities['coord_method'].value_counts().to_dict()}")
    print(cities.head(15)[["city_id", "name", "country_iso3", "population", "lat", "lon"]]
          .to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
