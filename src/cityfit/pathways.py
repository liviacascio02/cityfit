"""Accesso legale per percorsi: dove può vivere e lavorare un profilo, e con quale visto.

Uso:
    python -m cityfit.pathways check --profile config/profiles/esempio.yaml

Regole in config/pathways.yaml, curate a mano. "Chiuso per default": un Paese è raggiungibile solo
se esiste un percorso scritto di cui il profilo ha i requisiti (o un visto già posseduto).
Paese senza percorsi = "non lo sappiamo ancora", non "vietato".
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import yaml

from cityfit.ucdb import CONFIG, ROOT, ValidationError

DEFAULT_DB = ROOT / "data" / "cityfit.duckdb"

REQUIREMENTS = {"age_min", "age_max", "age_max_by_citizenship", "not_previously", "max_times", "resident_in_citizenship", "degree", "job_offer", "sponsor_salary", "admission", "funds",
                "no_dependants"}
DEGREES = ["none", "bachelor", "master", "phd"]
CERTAINTY = {"certain": 1.0, "likely": 0.9}  # lottery: selection_probability del percorso
WORK = {"full", "limited", "on_campus", "none"}
PROFILE_KEYS = {"citizenships", "birth_date", "degree", "dependants", "funds_eur", "job_offers", "previous_visas", "residence_country",
                "admissions", "held"}

# Ordine con cui si sceglie il percorso "migliore" per un Paese.
STATUS_RANK = {"active": 0, "eligible": 1, "not_eligible": 2}
SCOPES = {"country", "place"}  # place = vale solo nella città della scuola o del datore di lavoro
STATUS_LABEL = {"citizen": "nel tuo Paese", "active": "visto già posseduto", "eligible": "requisiti soddisfatti",
                "other_city": "percorso valido solo in un'altra città",
                "not_eligible": "requisiti mancanti", "unknown": "non lo sappiamo ancora"}


# ---------------------------------------------------------------- configurazione
def known_countries() -> set[str]:
    return set(yaml.safe_load((CONFIG / "countries.yaml").read_text(encoding="utf-8")).values())


def load_config(path: Path | None = None) -> dict:
    cfg = yaml.safe_load((path or CONFIG / "pathways.yaml").read_text(encoding="utf-8"))
    check_config(cfg)
    return cfg


def expand(codes: list[str], groups: dict) -> set[str]:
    out = set()
    for c in codes:
        out |= set(groups[c]) if c in groups else {c}
    return out


def check_config(cfg: dict, countries: set[str] | None = None) -> None:
    """Ferma tutto se un percorso è scritto male: meglio nessun percorso che uno sbagliato."""
    countries = countries or known_countries()
    groups, fx, errors = cfg.get("groups", {}), cfg["fx_to_eur"], []
    for g, members in groups.items():
        errors += [f"gruppo {g}: Paese sconosciuto {m}" for m in members if m not in countries]
    for pid, p in cfg["pathways"].items():
        for key in ("label", "citizenships", "destinations", "allows", "certainty", "official_url"):
            if key not in p:
                errors.append(f"{pid}: manca `{key}`")
        for c in p.get("destinations", []):
            if c not in groups and c not in countries:
                errors.append(f"{pid}: destinazione sconosciuta {c}")
        for c in p.get("citizenships", []):
            if c != "any" and c not in groups and c not in countries:
                errors.append(f"{pid}: cittadinanza sconosciuta {c}")
        req = p.get("requirements") or {}
        errors += [f"{pid}: requisito sconosciuto `{k}`" for k in req if k not in REQUIREMENTS]
        for k in ("funds", "sponsor_salary"):
            if k in req and req[k]["currency"] not in fx:
                errors.append(f"{pid}: valuta {req[k]['currency']} assente da fx_to_eur")
        if "cost" in p and p["cost"]["currency"] not in fx:
            errors.append(f"{pid}: valuta del costo {p['cost']['currency']} assente da fx_to_eur")
        if "degree" in req and req["degree"] not in DEGREES:
            errors.append(f"{pid}: titolo di studio sconosciuto {req['degree']}")
        if req.get("age_min", 0) > req.get("age_max", 200):
            errors.append(f"{pid}: age_min maggiore di age_max")
        by_cit = req.get("age_max_by_citizenship") or {}
        errors += [f"{pid}: age_max_by_citizenship, Paese sconosciuto {c}" for c in by_cit if c not in countries]
        allowed = expand(p.get("citizenships", []), groups)
        errors += [f"{pid}: age_max_by_citizenship per {c}, che non è tra le cittadinanze ammesse"
                   for c in by_cit if "any" not in p.get("citizenships", []) and c not in allowed]
        errors += [f"{pid}: not_previously cita un percorso inesistente {x}"
                   for x in req.get("not_previously", []) if x not in cfg["pathways"]]
        if "max_times" in req:
            mt = req["max_times"]
            if not isinstance(mt.get("limit"), int) or mt["limit"] < 1:
                errors.append(f"{pid}: max_times.limit deve essere un intero >= 1")
            errors += [f"{pid}: max_times cita un percorso inesistente {x}"
                       for x in mt.get("pathways", []) if x not in cfg["pathways"]]
        if p.get("allows", {}).get("work") not in WORK:
            errors.append(f"{pid}: allows.work deve essere uno di {sorted(WORK)}")
        if p.get("scope", "country") not in SCOPES:
            errors.append(f"{pid}: scope deve essere country o place")
        if p.get("certainty") == "lottery":
            prob = p.get("selection_probability")
            if not isinstance(prob, (int, float)) or not 0 < prob < 1:
                errors.append(f"{pid}: una lotteria richiede selection_probability tra 0 e 1")
        elif p.get("certainty") not in CERTAINTY:
            errors.append(f"{pid}: certainty deve essere certain, likely o lottery")
    if errors:
        raise ValidationError("config/pathways.yaml non valido:\n  " + "\n  ".join(errors))


def load_profile(path: Path) -> dict:
    profile = yaml.safe_load(path.read_text(encoding="utf-8"))
    unknown = set(profile) - PROFILE_KEYS
    if unknown:
        raise ValidationError(f"profilo: campi sconosciuti {sorted(unknown)} (ammessi: {sorted(PROFILE_KEYS)})")
    if not profile.get("citizenships"):
        raise ValidationError("profilo: serve almeno una cittadinanza")
    check_places(profile)
    return profile


def check_places(profile: dict) -> None:
    """Scuole e offerte di lavoro valgono in una città precisa: senza città non sappiamo dove."""
    errors = []
    for key in ("admissions", "job_offers"):
        for e in profile.get(key) or []:
            if not isinstance(e, dict) or not e.get("country") or not e.get("city"):
                errors.append(f"{key}: ogni voce vuole country e city, es. {{country: USA, city: New York City}} (trovato {e!r})")
    if errors:
        raise ValidationError("profilo:\n  " + "\n  ".join(errors))


# ---------------------------------------------------------------- valutazione
def age_on(birth: date, day: date) -> int:
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def _birthday(birth: date, years: int) -> date:
    try:
        return birth.replace(year=birth.year + years)
    except ValueError:  # nato il 29 febbraio
        return date(birth.year + years, 3, 1)


def to_eur(money: dict, fx: dict) -> float:
    return money["amount"] * fx[money["currency"]]


def age_limit(req: dict, profile: dict) -> int | None:
    """Età massima per questo profilo: quella della sua cittadinanza più favorevole, se il limite cambia per Paese."""
    by_cit = req.get("age_max_by_citizenship") or {}
    limits = [by_cit[c] for c in profile["citizenships"] if c in by_cit]
    return max(limits) if limits else req.get("age_max")


def missing_requirements(req: dict, profile: dict, country: str, fx: dict, today: date) -> list[str]:
    """Requisiti che il profilo non soddisfa, spiegati in italiano. Lista vuota = idoneo."""
    missing = []
    birth = profile.get("birth_date")
    age_max = age_limit(req, profile)
    if "age_min" in req or age_max is not None:
        if birth is None:
            missing.append("serve la data di nascita")
        else:
            age = age_on(birth, today)
            if age < req.get("age_min", 0):
                missing.append(f"età minima {req['age_min']} (hai {age} anni)")
            if age_max is not None and age > age_max:
                missing.append(f"età massima {age_max} (hai {age} anni)")
    done_before = set(req.get("not_previously", [])) & set(profile.get("previous_visas", []))
    if done_before:
        missing.append(f"si può avere una volta sola: l'hai già avuto ({', '.join(sorted(done_before))})")
    if "max_times" in req:
        mt = req["max_times"]
        used = sum(1 for v in profile.get("previous_visas", []) if v in mt["pathways"])
        if used >= mt["limit"]:
            missing.append(f"si può partecipare al massimo {mt['limit']} volte: l'hai già fatto {used}")
    if req.get("resident_in_citizenship"):
        home = profile.get("residence_country")
        if home is None:
            missing.append("serve sapere in che Paese hai la residenza (residence_country nel profilo)")
        elif home not in profile["citizenships"]:
            missing.append(f"serve la residenza nel Paese del passaporto (la tua è in {home})")
    if "degree" in req and DEGREES.index(profile.get("degree", "none")) < DEGREES.index(req["degree"]):
        missing.append(f"serve almeno il titolo '{req['degree']}'")
    offers = [o for o in profile.get("job_offers", []) if o["country"] == country]
    if req.get("job_offer") and not offers:
        missing.append("serve un'offerta di lavoro nel Paese")
    if "sponsor_salary" in req and offers:
        salaries = [to_eur(o["salary"], fx) for o in offers if "salary" in o]
        if not salaries or max(salaries) < to_eur(req["sponsor_salary"], fx):
            s = req["sponsor_salary"]
            missing.append(f"stipendio dell'offerta almeno {s['amount']:,} {s['currency']}")
    if req.get("admission") and not [a for a in profile.get("admissions", []) if a["country"] == country]:
        missing.append("serve l'ammissione a una scuola o università del Paese")
    if "funds" in req and profile.get("funds_eur", 0) < to_eur(req["funds"], fx):
        f = req["funds"]
        missing.append(f"fondi di almeno {f['amount']:,} {f['currency']} (circa {to_eur(f, fx):,.0f} EUR)")
    if req.get("no_dependants") and profile.get("dependants"):
        missing.append("non ammessi figli a carico al seguito")
    return missing


def evaluate(profile: dict, cfg: dict, today: date | None = None) -> list[dict]:
    """Una riga per ogni (percorso, Paese di destinazione) che riguarda le cittadinanze del profilo."""
    today = today or date.today()
    groups, fx = cfg.get("groups", {}), cfg["fx_to_eur"]
    citizenships = set(profile["citizenships"])
    check_places(profile)
    held = {h["pathway"]: h for h in profile.get("held", [])}
    unknown_held = set(held) - set(cfg["pathways"])
    if unknown_held:
        raise ValidationError(f"profilo: visti posseduti non presenti in pathways.yaml: {sorted(unknown_held)}")
    no_city = [pid for pid, h in held.items() if cfg["pathways"][pid].get("scope") == "place" and not h.get("city")]
    if no_city:
        raise ValidationError(f"profilo: per i visti legati a una città serve `city` (es. la città della scuola): {no_city}")

    rows = []
    for pid, p in cfg["pathways"].items():
        allowed = p["citizenships"]
        if "any" not in allowed and not citizenships & expand(allowed, groups):
            continue
        req = p.get("requirements") or {}
        for country in sorted(expand(p["destinations"], groups)):
            if country in citizenships:
                continue  # nel proprio Paese non serve un percorso
            row = {"pathway": pid, "label": p["label"], "country": country, "missing": [],
                   "certainty": p["certainty"], "work": p["allows"]["work"],
                   "work_limits": p.get("work_limits"), "duration": p.get("duration"),
                   "probability": p.get("selection_probability", CERTAINTY.get(p["certainty"])),
                   "verified": p.get("verified_on") is not None, "closes_on": None, "expires": None,
                   "places": None, "to_verify": p.get("to_verify") or [], "cost": p.get("cost"), "notes": p.get("notes")}
            h = held.get(pid)
            if p.get("scope") == "place":
                row["places"] = places_for(req, profile, country)
            if h and (h.get("expires") is None or h["expires"] >= today):
                row.update(status="active", probability=1.0, expires=h.get("expires"))
                if row["places"] is not None:
                    row["places"] = [h["city"]]
            else:
                row["missing"] = missing_requirements(req, profile, country, fx, today)
                if h:
                    row["missing"].insert(0, f"il tuo visto è scaduto il {h['expires']}")
                row["status"] = "eligible" if not row["missing"] else "not_eligible"
                if age_limit(req, profile) is not None and profile.get("birth_date"):
                    row["closes_on"] = _birthday(profile["birth_date"], age_limit(req, profile) + 1)
            rows.append(row)
    return rows


def places_for(req: dict, profile: dict, country: str) -> list[str]:
    """Città dove vale un percorso legato al luogo: quelle della scuola o delle offerte di lavoro."""
    out = []
    if req.get("admission"):
        out += [a["city"] for a in profile.get("admissions", []) if a["country"] == country]
    if req.get("job_offer"):
        out += [o["city"] for o in profile.get("job_offers", []) if o["country"] == country]
    return out


def best_by_country(rows: list[dict]) -> dict[str, dict]:
    """Per ogni Paese il percorso migliore: visto attivo, poi requisiti soddisfatti (il più sicuro)."""
    best = {}
    for r in rows:
        key = (STATUS_RANK[r["status"]], -r["probability"])
        if r["country"] not in best or key < best[r["country"]][0]:
            best[r["country"]] = (key, r)
    return {c: r for c, (_, r) in best.items()}


def resolve_places(cities, rows: list[dict]) -> None:
    """Trasforma le città scritte nel profilo (id o nome) in city_id; si ferma se una non esiste."""
    errors = []
    for r in rows:
        if not r["places"]:
            continue
        here = cities[cities["country_iso3"] == r["country"]]
        ids = []
        for place in r["places"]:
            key = str(place).strip().lower()
            match = here[(here["city_id"] == key) | (here["name"].str.lower() == key)
                         | (here["name_ascii"].str.lower() == key)]
            if match.empty:
                errors.append(f"{r['label']}: città '{place}' non trovata in {r['country']}")
            ids += list(match["city_id"])
        r["place_ids"] = set(ids)
    if errors:
        raise ValidationError("profilo:\n  " + "\n  ".join(errors)
                              + "\n  (usa il nome come nel database, es. 'New York City', o il city_id)")


def city_access(con, rows: list[dict], citizenships: list[str]):
    """Tabella città -> stato di accesso e percorso migliore.

    Un percorso legato al luogo (F-1, offerta di lavoro) vale solo nelle sue città: nelle altre città
    dello stesso Paese l'esito è 'other_city'. Paese senza percorsi = 'unknown'."""
    import pandas as pd

    cities = con.execute("SELECT city_id, name, name_ascii, country_iso3 FROM cities").df()
    resolve_places(cities, rows)
    by_country: dict[str, list[dict]] = {}
    for r in rows:
        by_country.setdefault(r["country"], []).append(r)

    status, pathway = [], []
    for c in cities.itertuples():
        options = by_country.get(c.country_iso3, [])
        # un percorso con requisiti mancanti vale ovunque come "prossimo passo" (es. un'offerta in questa città)
        valid_here = [r for r in options if r["places"] is None or r["status"] == "not_eligible"
                      or c.city_id in r.get("place_ids", set())]
        best = best_by_country(valid_here).get(c.country_iso3)
        if c.country_iso3 in citizenships:
            status.append("citizen"), pathway.append(None)
        elif best:
            status.append(best["status"]), pathway.append(best["pathway"])
        elif options:
            status.append("other_city"), pathway.append(options[0]["pathway"])
        else:
            status.append("unknown"), pathway.append(None)
    return pd.DataFrame({"city_id": cities["city_id"], "name": cities["name"],
                         "country_iso3": cities["country_iso3"], "status": status, "pathway": pathway})


# ---------------------------------------------------------------- stampa
def describe(rows: list[dict]) -> list[str]:
    lines = []
    best = best_by_country(rows)
    order = sorted(best.values(), key=lambda r: (STATUS_RANK[r["status"]], r["country"]))
    for status in ("active", "eligible", "not_eligible"):
        group = [r for r in order if r["status"] == status]
        if not group:
            continue
        lines.append(f"\n{STATUS_LABEL[status].upper()} ({len(group)} Paesi)")
        # Paesi con lo stesso percorso e lo stesso esito su una riga sola (es. tutta l'UE)
        by_path: dict[tuple, list[str]] = {}
        for r in group:
            by_path.setdefault((r["pathway"], tuple(r["missing"])), []).append(r["country"])
        for (pid, missing), countries in by_path.items():
            r = next(x for x in group if x["pathway"] == pid)
            where = ", ".join(countries) if len(countries) <= 6 else f"{len(countries)} Paesi"
            extra = []
            if r["certainty"] == "lottery":
                extra.append(f"estrazione, ~{r['probability']:.0%} di probabilità")
            if r["work"] != "full" and r["work_limits"]:
                extra.append(r["work_limits"])
            if r["places"] is not None:
                extra.append("vale solo a " + ", ".join(r["places"]) if r["places"]
                             else "vale solo nella città della scuola o del lavoro")
            if r["notes"] and status != "active":
                extra.append(r["notes"])
            if r["cost"] and status != "active":
                extra.append(f"costo della domanda {r['cost']['amount']:,} {r['cost']['currency']}")
            if r["expires"]:
                extra.append(f"scade il {r['expires']}")
            if r["closes_on"] and status == "eligible":
                extra.append(f"finestra d'età aperta fino al {r['closes_on']:%d/%m/%Y}")
            if not r["verified"]:
                extra.append("DA VERIFICARE sul sito ufficiale")
            elif r["to_verify"]:
                extra.append("ancora da verificare: " + ", ".join(r["to_verify"]))
            lines.append(f"  {where}: {r['label']}" + (f" — {'; '.join(extra)}" if extra else ""))
            for m in missing:
                lines.append(f"      manca: {m}")
            # gli altri percorsi verso gli stessi Paesi: il "prossimo passo" possibile
            for other in rows:
                if other["country"] == countries[0] and other["pathway"] != pid and len(countries) == 1:
                    lines.append(f"      altro percorso: {other['label']} ({STATUS_LABEL[other['status']]}"
                                 + (f": {'; '.join(other['missing'])}" if other["missing"] else "") + ")")
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cityfit.pathways")
    p.add_argument("cmd", choices=["check"])
    p.add_argument("--profile", type=Path, default=CONFIG / "profiles" / "esempio.yaml")
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = p.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    try:
        cfg = load_config()
        profile = load_profile(args.profile)
        today = date.today()
        rows = evaluate(profile, cfg, today)
    except ValidationError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1
    print(f"Profilo {args.profile.name}: cittadinanza {', '.join(profile['citizenships'])}")
    print("\n".join(describe(rows)))
    unverified = sorted({r["pathway"] for r in rows if not r["verified"]})
    if unverified:
        print(f"\n{len(unverified)} percorsi ancora da verificare: {', '.join(unverified)}")

    if args.db.exists():
        import duckdb

        with duckdb.connect(str(args.db), read_only=True) as con:
            try:
                access = city_access(con, rows, profile["citizenships"])
            except ValidationError as e:
                print(f"ERRORE: {e}", file=sys.stderr)
                return 1
        counts = access["status"].value_counts()
        print(f"\nCittà nel database: {len(access)}")
        for s in ("citizen", "active", "eligible", "not_eligible", "other_city", "unknown"):
            print(f"  {STATUS_LABEL[s]}: {int(counts.get(s, 0))}")
        unknown = access[access["status"] == "unknown"]["country_iso3"].value_counts()
        if len(unknown):
            print("  Paesi senza percorsi scritti: " + ", ".join(f"{c} ({n})" for c, n in unknown.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
