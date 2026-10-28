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
    base = {"citizenships": ["ITA"], "residence_country": "ITA", "birth_date": date(2001, 3, 15), "degree": "bachelor",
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
    # Italia: 18-35 per il 417 (pagina ufficiale, 28/10/2026) -> domanda entro il giorno prima dei 36
    assert young["status"] == "eligible" and young["closes_on"] == date(2037, 3, 15)
    old = by_country(profile(birth_date=date(1990, 1, 1)))["AUS"]
    assert old["status"] == "not_eligible"
    assert any("età massima" in m for m in old["missing"])


def test_age_limit_depends_on_citizenship():
    born_1993 = date(1993, 1, 1)  # 33 anni il 06/10/2026
    assert by_country(profile(birth_date=born_1993))["AUS"]["status"] == "eligible"          # ITA: 35
    dutch = by_country(profile(citizenships=["NLD"], birth_date=born_1993))["AUS"]          # NLD: 30
    assert dutch["status"] == "not_eligible" and "età massima 30" in dutch["missing"][0]
    # doppia cittadinanza: vale il limite più favorevole
    assert by_country(profile(citizenships=["NLD", "ITA"], birth_date=born_1993))["AUS"]["status"] == "eligible"


def test_no_dependent_children_on_working_holiday():
    family = by_country(profile(dependants=True))["AUS"]
    assert family["status"] == "not_eligible" and "figli" in family["missing"][0]
    # in Nuova Zelanda invece la famiglia può venire con un visto proprio
    assert by_country(profile(dependants=True))["NZL"]["status"] == "eligible"


def test_working_holiday_only_once():
    again = by_country(profile(previous_visas=["au_working_holiday_417"]))["AUS"]
    assert again["status"] == "not_eligible" and "una volta sola" in again["missing"][0]
    assert by_country(profile(previous_visas=["au_working_holiday_417"]))["NZL"]["status"] == "eligible"
    assert by_country(profile(previous_visas=["nz_working_holiday"]))["NZL"]["status"] == "not_eligible"


def test_canada_needs_residence_and_allows_two_participations():
    assert by_country(profile())["CAN"]["status"] == "eligible"
    abroad = by_country(profile(residence_country="USA"))["CAN"]
    assert abroad["status"] == "not_eligible" and "residenza" in abroad["missing"][0]
    assert by_country(profile(previous_visas=["ca_iec_working_holiday"]))["CAN"]["status"] == "eligible"
    twice = by_country(profile(previous_visas=["ca_iec_working_holiday"] * 2))["CAN"]
    assert twice["status"] == "not_eligible" and "massimo 2 volte" in twice["missing"][0]


def test_funds_converted_from_profile_eur():
    poor = by_country(profile(funds_eur=1000))["AUS"]
    assert any("fondi" in m and "AUD" in m for m in poor["missing"])


def test_held_visa_is_active_until_it_expires():
    held = [{"pathway": "us_f1_student", "city": "New York City", "expires": date(2028, 5, 31)}]
    usa = by_country(profile(held=held))["USA"]
    assert usa["status"] == "active" and usa["work"] == "on_campus"
    expired = by_country(profile(held=held), today=date(2029, 1, 1))["USA"]
    assert expired["status"] == "not_eligible"
    assert "scaduto" in expired["missing"][0]


def test_lottery_carries_probability_and_offer_unlocks_h1b():
    rows = evaluate(profile(job_offers=[{"country": "USA", "city": "Chicago"}]), CFG, TODAY)
    h1b = next(r for r in rows if r["pathway"] == "us_h1b")
    assert h1b["status"] == "eligible" and 0 < h1b["probability"] < 1


def test_sponsor_salary_threshold():
    low = [{"country": "GBR", "city": "London", "salary": {"amount": 30000, "currency": "GBP"}}]
    high = [{"country": "GBR", "city": "London", "salary": {"amount": 50000, "currency": "GBP"}}]
    assert by_country(profile(job_offers=low))["GBR"]["status"] == "not_eligible"
    assert by_country(profile(job_offers=high))["GBR"]["status"] == "eligible"


def test_bad_config_stops():
    bad = copy.deepcopy(CFG)
    bad["pathways"]["us_h1b"]["selection_probability"] = 1.5
    bad["pathways"]["nz_working_holiday"]["requirements"]["shoe_size"] = 40
    bad["pathways"]["uk_skilled_worker"]["destinations"] = ["XXX"]
    bad["pathways"]["au_working_holiday_417"]["requirements"]["age_max_by_citizenship"]["USA"] = 30
    with pytest.raises(ValidationError) as e:
        check_config(bad)
    msg = str(e.value)
    assert "selection_probability" in msg and "shoe_size" in msg and "XXX" in msg
    assert "USA, che non è tra le cittadinanze ammesse" in msg


def test_unknown_profile_field_and_unknown_held_visa_stop(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text("citizenships: [ITA]\nnationality: ITA\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="nationality"):
        load_profile(f)
    with pytest.raises(ValidationError, match="non presenti"):
        evaluate(profile(held=[{"pathway": "visto_inventato"}]), CFG, TODAY)


def fake_db():
    con = duckdb.connect()
    con.register("cities", pd.DataFrame({
        "city_id": ["rome-ita", "paris-fra", "tokyo-jpn", "new-york-city-usa", "chicago-usa"],
        "name": ["Roma", "Paris", "Tokyo", "New York City", "Chicago"],
        "name_ascii": ["Roma", "Paris", "Tokyo", "New York City", "Chicago"],
        "country_iso3": ["ITA", "FRA", "JPN", "USA", "USA"]}))
    return con


F1_NYC = [{"pathway": "us_f1_student", "city": "New York City", "expires": date(2028, 5, 31)}]


def test_city_access_marks_unknown_countries():
    access = city_access(fake_db(), evaluate(profile(), CFG, TODAY), ["ITA"])
    assert dict(zip(access["city_id"], access["status"])) == {
        "rome-ita": "citizen", "paris-fra": "eligible", "tokyo-jpn": "unknown",
        "new-york-city-usa": "not_eligible", "chicago-usa": "not_eligible"}


def test_place_bound_visa_only_valid_in_its_city():
    access = city_access(fake_db(), evaluate(profile(held=F1_NYC), CFG, TODAY), ["ITA"])
    status = dict(zip(access["city_id"], access["status"]))
    assert status["new-york-city-usa"] == "active"
    assert status["chicago-usa"] == "not_eligible"  # resta l'H-1B, a cui manca l'offerta di lavoro
    # senza altri percorsi per gli USA, Chicago è "valido solo in un'altra città"
    only_f1 = {**CFG, "pathways": {k: v for k, v in CFG["pathways"].items() if k != "us_h1b"}}
    access = city_access(fake_db(), evaluate(profile(held=F1_NYC), only_f1, TODAY), ["ITA"])
    assert dict(zip(access["city_id"], access["status"]))["chicago-usa"] == "other_city"


def test_job_offer_city_unlocks_only_that_city():
    rows = evaluate(profile(held=F1_NYC, job_offers=[{"country": "USA", "city": "chicago-usa"}]), CFG, TODAY)
    access = city_access(fake_db(), rows, ["ITA"])
    got = dict(zip(access["city_id"], zip(access["status"], access["pathway"])))
    assert got["chicago-usa"] == ("eligible", "us_h1b")
    assert got["new-york-city-usa"] == ("active", "us_f1_student")


def test_place_missing_or_unknown_stops():
    with pytest.raises(ValidationError, match="city"):
        evaluate(profile(held=[{"pathway": "us_f1_student"}]), CFG, TODAY)
    with pytest.raises(ValidationError, match="country e city"):
        evaluate(profile(admissions=["USA"]), CFG, TODAY)
    rows = evaluate(profile(held=[{**F1_NYC[0], "city": "Gotham"}]), CFG, TODAY)
    with pytest.raises(ValidationError, match="Gotham"):
        city_access(fake_db(), rows, ["ITA"])
