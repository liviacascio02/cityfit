import copy
from datetime import date

import duckdb
import pandas as pd
import pytest

from cityfit.pathways import (best_by_country, check_config, city_access, evaluate, load_config,
                              load_profile)
from cityfit.ucdb import ValidationError

CFG = load_config()
TODAY = date(2026, 10, 6)


def profile(**kw):
    base = {"citizenships": ["ITA"], "birth_date": date(2001, 3, 15), "degree": "bachelor",
            "dependants": False, "funds_eur": 6000, "job_offers": [], "admissions": [], "held": []}
    return {**base, **kw}


def by_country(p, today=TODAY):
    return best_by_country(evaluate(p, CFG, today))


def test_real_config_is_valid_and_example_profile_loads():
    from cityfit.ucdb import CONFIG

    assert load_profile(CONFIG / "profiles" / "esempio.yaml")["citizenships"] == ["ITA"]


def test_italian_gets_free_movement_but_not_in_own_country():
    best = by_country(profile())
    assert best["FRA"]["pathway"] == "eu_free_movement" and best["FRA"]["status"] == "eligible"
    assert best["CHE"]["status"] == "eligible"
    assert "ITA" not in best


def test_closed_by_default_for_uncurated_pairs():
    # nessun percorso scritto per un cittadino statunitense verso l'UE: Paese assente, non "vietato"
    best = by_country(profile(citizenships=["USA"]))
    assert "FRA" not in best and "AUS" not in best
    assert best["GBR"]["status"] == "not_eligible"  # Skilled Worker vale per tutti, ma serve l'offerta


def test_age_window_closes():
    young = by_country(profile())["AUS"]
    assert young["status"] == "eligible" and young["closes_on"] == date(2032, 3, 15)
    old = by_country(profile(birth_date=date(1990, 1, 1)))["AUS"]
    assert old["status"] == "not_eligible"
    assert any("età massima" in m for m in old["missing"])


def test_funds_converted_from_profile_eur():
    poor = by_country(profile(funds_eur=1000))["AUS"]
    assert any("fondi" in m and "AUD" in m for m in poor["missing"])


def test_held_visa_is_active_until_it_expires():
    held = [{"pathway": "us_f1_student", "expires": date(2028, 5, 31)}]
    usa = by_country(profile(held=held))["USA"]
    assert usa["status"] == "active" and usa["work"] == "on_campus"
    expired = by_country(profile(held=held), today=date(2029, 1, 1))["USA"]
    assert expired["status"] == "not_eligible"
    assert "scaduto" in expired["missing"][0]


def test_lottery_carries_probability_and_offer_unlocks_h1b():
    rows = evaluate(profile(job_offers=[{"country": "USA"}]), CFG, TODAY)
    h1b = next(r for r in rows if r["pathway"] == "us_h1b")
    assert h1b["status"] == "eligible" and 0 < h1b["probability"] < 1


def test_sponsor_salary_threshold():
    low = [{"country": "GBR", "salary": {"amount": 30000, "currency": "GBP"}}]
    high = [{"country": "GBR", "salary": {"amount": 50000, "currency": "GBP"}}]
    assert by_country(profile(job_offers=low))["GBR"]["status"] == "not_eligible"
    assert by_country(profile(job_offers=high))["GBR"]["status"] == "eligible"


def test_bad_config_stops():
    bad = copy.deepcopy(CFG)
    bad["pathways"]["us_h1b"]["selection_probability"] = 1.5
    bad["pathways"]["nz_working_holiday"]["requirements"]["shoe_size"] = 40
    bad["pathways"]["uk_skilled_worker"]["destinations"] = ["XXX"]
    with pytest.raises(ValidationError) as e:
        check_config(bad)
    msg = str(e.value)
    assert "selection_probability" in msg and "shoe_size" in msg and "XXX" in msg


def test_unknown_profile_field_and_unknown_held_visa_stop(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text("citizenships: [ITA]\nnationality: ITA\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="nationality"):
        load_profile(f)
    with pytest.raises(ValidationError, match="non presenti"):
        evaluate(profile(held=[{"pathway": "visto_inventato"}]), CFG, TODAY)


def test_city_access_marks_unknown_countries():
    con = duckdb.connect()
    con.register("cities", pd.DataFrame({"city_id": ["rome-ita", "paris-fra", "tokyo-jpn"],
                                         "name": ["Roma", "Paris", "Tokyo"],
                                         "country_iso3": ["ITA", "FRA", "JPN"]}))
    access = city_access(con, by_country(profile()), ["ITA"])
    assert list(access["status"]) == ["citizen", "eligible", "unknown"]
