"""Carica le variabili climatiche del GHS-UCDB nella tabella `observations`.

Uso:
    python -m cityfit.climate inspect data/raw/<file>.xlsx     # trova foglio e colonne del clima
    python -m cityfit.climate load    data/raw/<file>.xlsx     # dopo `cityfit.ucdb build`
    python -m cityfit.climate report                            # riassunto di cosa c'è nel database
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import yaml

from cityfit.ucdb import CONFIG, ROOT, SOURCE_ID, ValidationError, find_regions, read_table, sha256

DEFAULT_DB = ROOT / "data" / "cityfit.duckdb"
CLIMATE_HINTS = re.compile(r"CLIM|TEMP|PREC|RAIN|B0\d|B1\d|KOP|KOEP|PV|UTCI|HEAT", re.I)


# ---------------------------------------------------------------- configurazione
def active_variables(cfg: dict) -> dict:
    """Le variabili con `enabled: false` restano documentate nel config ma non si caricano."""
    return {k: v for k, v in cfg["variables"].items() if v.get("enabled", True)}


def check_config(cfg: dict) -> None:
    """Si ferma se nel file di configurazione è rimasto qualcosa da verificare."""
    todo = [k for k in ("sheet", "id_column", "method") if not cfg.get(k)]
    for var_id, v in active_variables(cfg).items():
        todo += [f"{var_id}.{k}" for k in ("column", "reference_period", "range") if not v.get(k)]
        if "sheet" in v and not v["sheet"]:
            todo.append(f"{var_id}.sheet")
    if todo:
        raise ValidationError(
            f"{cfg.get('_file', 'la configurazione')} non è completa, mancano: " + ", ".join(todo)
            + "\nLancia `python -m cityfit.climate inspect <file.xlsx>` per trovare i nomi giusti."
        )


# ---------------------------------------------------------------- trasformazione
def build_observations(df: pd.DataFrame, cfg: dict, city_ids: pd.Series,
                       snapshot_id: str) -> pd.DataFrame:
    """Dal foglio clima (una riga per città, una colonna per variabile) al formato lungo.

    `city_ids` è la tabella cities già caricata: indice = ucdb_id, valori = city_id.
    Valori mancanti vengono scartati e contati; valori fuori range fermano tutto."""
    id_col = cfg["id_column"]
    variables = active_variables(cfg)
    wanted = [id_col] + [v["column"] for v in variables.values()]
    absent = [c for c in wanted if c not in df.columns]
    if absent:
        raise ValidationError(f"Colonne assenti nel foglio '{cfg['sheet']}': {absent}")

    ids = pd.to_numeric(df[id_col], errors="coerce")
    known = ids.isin(city_ids.index)
    report = {"rows_in_sheet": len(df), "rows_not_in_cities": int((~known).sum()),
              "variabili disattivate": sorted(set(cfg["variables"]) - set(variables)) or "nessuna"}
    df, ids = df[known], ids[known].astype("int64")

    frames, problems = [], []
    for var_id, v in variables.items():
        raw = pd.to_numeric(df[v["column"]], errors="coerce")
        missing = raw.isna() | raw.isin(v.get("missing_values") or [])
        report[f"{var_id}: mancanti"] = int(missing.sum())

        value = raw[~missing] * v.get("scale", 1)
        low, high = v["range"]
        bad = ~value.between(low, high)
        if v.get("integer"):
            bad |= value != value.round()
        if bad.any():
            examples = ", ".join(f"{city_ids[i]}={x:g}"
                                 for i, x in zip(ids[~missing][bad].head(5), value[bad].head(5)))
            problems.append(f"{var_id}: {int(bad.sum())} valori fuori da [{low}, {high}] ({examples})")
            continue

        frames.append(pd.DataFrame({
            "city_id": city_ids.loc[ids[~missing]].values,
            "variable_id": var_id,
            "value": value.values,
            "reference_period": str(v["reference_period"]),
            "method": cfg["method"],
            "snapshot_id": snapshot_id,
        }))

    if problems:
        raise ValidationError("Controllo di plausibilità fallito:\n  " + "\n  ".join(problems))

    out = pd.concat(frames, ignore_index=True)
    if out.duplicated(["city_id", "variable_id"]).any():
        raise ValidationError("Più valori per la stessa città e variabile: id duplicati nel foglio?")
    out.attrs["report"] = report
    return out


# ---------------------------------------------------------------- database
def ucdb_snapshot(con, raw_path: Path) -> str:
    """Il file del clima deve essere lo stesso usato per il build delle città."""
    row = con.execute(
        "SELECT snapshot_id FROM source_snapshots WHERE source_id = ? AND sha256 = ?",
        [SOURCE_ID, sha256(raw_path)],
    ).fetchone()
    if row is None:
        raise ValidationError(
            f"{raw_path.name} non corrisponde al file usato da `cityfit.ucdb build`. "
            "Rilancia prima il build con questo file."
        )
    return row[0]


def read_sheets(raw_path: Path, cfg: dict) -> pd.DataFrame:
    """Legge il foglio di default e quelli indicati dalle singole variabili (`sheet:`), uniti per id."""
    id_col = cfg["id_column"]
    sheets = [cfg["sheet"]] + sorted({v["sheet"] for v in active_variables(cfg).values()
                                      if v.get("sheet") and v["sheet"] != cfg["sheet"]})
    df = read_table(raw_path, sheets[0])
    for name in sheets[1:]:
        other = read_table(raw_path, name)
        if other[id_col].duplicated().any():
            raise ValidationError(f"Id duplicati nel foglio {name}")
        df = df.merge(other.drop(columns=[c for c in other.columns if c in df.columns and c != id_col]),
                      on=id_col, how="left")
    return df


def load(raw_path: Path, db_path: Path, cfg: dict) -> pd.DataFrame:
    import duckdb

    check_config(cfg)
    if not db_path.exists():
        raise ValidationError(f"{db_path} non esiste: lancia prima `python -m cityfit.ucdb build`.")
    df = read_sheets(raw_path, cfg)

    con = duckdb.connect(str(db_path))
    try:
        snapshot_id = ucdb_snapshot(con, raw_path)
        city_ids = con.execute("SELECT ucdb_id, city_id FROM cities").df().set_index("ucdb_id")["city_id"]
        obs = build_observations(df, cfg, city_ids, snapshot_id)

        con.execute("BEGIN")
        var_ids = list(cfg["variables"])
        # Si può rilanciare quante volte si vuole: prima cancella i valori climatici già caricati.
        # Solo i valori di questa regione: caricare l'Oceania non cancella l'Europa.
        con.execute("DELETE FROM observations WHERE variable_id IN (SELECT UNNEST(?)) AND snapshot_id = ?",
                    [var_ids, snapshot_id])
        for var_id, v in active_variables(cfg).items():
            con.execute("""INSERT INTO variables VALUES (?,?,?,?,?,?)
                           ON CONFLICT (variable_id) DO UPDATE SET label = excluded.label,
                               unit = excluded.unit, higher_is_better = excluded.higher_is_better,
                               description = excluded.description""",
                        [var_id, cfg.get("domain", "climate"), v["label"], v["unit"], v.get("higher_is_better"),
                         v.get("description")])
        con.register("new_obs", obs)
        con.execute("INSERT INTO observations BY NAME SELECT * FROM new_obs")
        con.execute("COMMIT")
    finally:
        con.close()
    return obs


def report(db_path: Path) -> str:
    import duckdb

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        n_cities = con.execute("SELECT count(*) FROM cities").fetchone()[0]
        stats = con.execute("""
            SELECT v.variable_id, v.unit, count(o.value) AS citta,
                   min(o.value) AS min, median(o.value) AS mediana, max(o.value) AS max,
                   count(DISTINCT o.value) AS valori_diversi
            FROM variables v LEFT JOIN observations o USING (variable_id)
            WHERE v.domain = 'climate' GROUP BY ALL ORDER BY v.variable_id
        """).df()
        extremes = con.execute("""
            SELECT variable_id,
                   string_agg(city_id || '=' || round(value, 1), ', ' ORDER BY value DESC)
                       FILTER (WHERE rk_desc <= 3) AS piu_alti,
                   string_agg(city_id || '=' || round(value, 1), ', ' ORDER BY value)
                       FILTER (WHERE rk_asc <= 3) AS piu_bassi
            FROM (SELECT *, row_number() OVER (PARTITION BY variable_id ORDER BY value DESC) rk_desc,
                            row_number() OVER (PARTITION BY variable_id ORDER BY value) rk_asc
                  FROM observations WHERE variable_id LIKE 'climate.%')
            GROUP BY variable_id ORDER BY variable_id
        """).df()
    finally:
        con.close()
    lines = [f"Città nel database: {n_cities}", "", stats.to_string(index=False), ""]
    for r in extremes.itertuples():
        lines += [f"{r.variable_id}", f"  più alti:  {r.piu_alti}", f"  più bassi: {r.piu_bassi}"]
    return "\n".join(lines)


def inspect(path: Path, sheet: str | None, all_columns: bool = False, rows: int | None = None) -> str:
    """Mostra i fogli con colonne che sembrano climatiche.

    Con `sheet` mostra tutte le colonne di quel foglio (con `rows`, le prime righe come tabella);
    con `all_columns` tutte le colonne di tutti i fogli."""
    if sheet and rows:
        df = pd.read_excel(path, sheet_name=sheet, nrows=rows)
        with pd.option_context("display.max_colwidth", 120, "display.width", 250):
            return df.to_string(index=False)
    sheets = pd.read_excel(path, sheet_name=sheet if sheet else None, nrows=5)
    if sheet:
        sheets = {sheet: sheets}
    out = []
    for name, df in sheets.items():
        show_all = bool(sheet) or all_columns
        # Alcuni fogli hanno intestazioni numeriche (es. 1970): le cerchiamo col loro tipo originale.
        cols = [c for c in df.columns if show_all or CLIMATE_HINTS.search(str(c))]
        if not cols:
            continue
        out.append(f"== foglio {name}")
        for c in cols:
            sample = ", ".join(map(str, df[c].head(3).tolist()))
            out.append(f"   {str(c):<30} es. {sample}")
    return "\n".join(out) or "Nessuna colonna climatica trovata: riprova con --sheet <nome foglio>."


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cityfit.climate")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("inspect")
    pi.add_argument("path", type=Path)
    pi.add_argument("--sheet", help="mostra tutte le colonne di questo foglio")
    pi.add_argument("--all", action="store_true", help="mostra tutte le colonne di tutti i fogli")
    pi.add_argument("--rows", type=int, help="con --sheet: stampa le prime N righe come tabella")
    pl = sub.add_parser("load")
    pl.add_argument("path", type=Path, nargs="?",
                    help="un .xlsx UCDB usato per il build; senza: tutte le regioni in data/raw")
    pl.add_argument("--db", type=Path, default=DEFAULT_DB)
    pl.add_argument("--config", default="climate_columns.yaml",
                    help="file in config/ con fogli e colonne (es. environment_columns.yaml)")
    pr = sub.add_parser("report")
    pr.add_argument("--db", type=Path, default=DEFAULT_DB)
    for sp in (pi, pr):
        sp.add_argument("--out", type=Path, help="salva il risultato in questo file (UTF-8)")
    args = p.parse_args(argv)

    # Su Windows la console non sa scrivere tutti i caratteri (es. nomi con accenti rovinati):
    # meglio un carattere sostituito che un programma che si blocca.
    sys.stdout.reconfigure(errors="replace")

    if args.cmd in ("inspect", "report"):
        text = (inspect(args.path, args.sheet, args.all, args.rows) if args.cmd == "inspect"
                else report(args.db))
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8")
            print(f"Salvato in {args.out}")
        else:
            print(text)
        return 0

    cfg = yaml.safe_load((CONFIG / args.config).read_text(encoding="utf-8"))
    cfg["_file"] = f"config/{args.config}"
    try:
        paths = [args.path] if args.path else [x for x, _ in find_regions(ROOT / "data" / "raw")]
        for path in paths:
            obs = load(path, args.db, cfg)
            print(f"{len(obs):,} valori caricati da {path.name} (snapshot {obs['snapshot_id'].iloc[0]})")
            for k, v in obs.attrs["report"].items():
                print(f"  {k}: {v}")
    except ValidationError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
