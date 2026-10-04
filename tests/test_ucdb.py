import pandas as pd
import pytest

from cityfit.ucdb import ValidationError, build_cities, fix_mojibake, slugify

CFG = {
    "columns": {
        "ucdb_id": "ID", "name": "MAIN", "aliases": "LIST", "country_name": "COUNTRY",
        "population": "POP", "area_km2": "AREA", "is_capital": "CAP", "plausibility": "PLS",
    },
    "name_list_separator": ";",
    "population_year": 2025,
    "min_population": 300_000,
    "exclude_plausibility": ["Low"],
}
COUNTRIES = {"Italy": "ITA", "Spain": "ESP", "Costa Rica": "CRI"}


def fixture() -> pd.DataFrame:
    return pd.DataFrame({
        "ID": [1, 2, 3, 4, 5, 6, 7],
        "MAIN": ["Milan", "Madrid", "San Jose", "San Jose", "Small Town", "Ghost", "Dubious"],
        "LIST": ["Milan; Monza", "Madrid; MÃ³stoles; LeganÃ©s", "San Jose", "San Jose",
                 "Small Town", "Ghost", "Dubious"],
        "COUNTRY": ["Italy", "Spain", "Costa Rica", "Costa Rica", "Italy", "Italy", "Spain"],
        "POP": [3_100_000, 5_700_000, 1_400_000, 400_000, 20_000, 900_000, 800_000],
        "AREA": [500, 900, 200, 50, 10, 100, 80],
        "CAP": [0, 1, 1, 0, 0, 0, 0],
        "PLS": ["High", "High", "High", "High", "High", "High", "Low"],
    })


def coords(missing=(6,)) -> pd.DataFrame:
    ids = [i for i in range(1, 8) if i not in missing]
    return pd.DataFrame({"ucdb_id": ids, "lat": [45.0] * len(ids), "lon": [9.0] * len(ids),
                         "coord_method": "pop_weighted"}).set_index("ucdb_id")


def test_filters_and_report():
    out = build_cities(fixture(), CFG, COUNTRIES, coords())
    assert set(out["ucdb_id"]) == {1, 2, 3, 4}
    r = out.attrs["report"]
    assert r["no_coordinates"] == 1 and r["dropped_low_plausibility"] == 1
    assert r["below_min_population"] == 1


def test_mojibake_fixed_in_aliases():
    out = build_cities(fixture(), CFG, COUNTRIES, coords()).set_index("ucdb_id")
    assert out.loc[2, "aliases"] == "Móstoles|Leganés"
    assert out.loc[1, "aliases"] == "Monza"
    assert pd.isna(out.loc[3, "aliases"])


def test_country_codes_and_capital():
    out = build_cities(fixture(), CFG, COUNTRIES, coords()).set_index("ucdb_id")
    assert out.loc[1, "country_iso3"] == "ITA"
    assert bool(out.loc[2, "is_capital"]) and not bool(out.loc[1, "is_capital"])


def test_missing_country_code_stops_build():
    with pytest.raises(ValidationError, match="Costa Rica"):
        build_cities(fixture(), CFG, {"Italy": "ITA", "Spain": "ESP"}, coords())


def test_slugs_unique_with_homonyms():
    out = build_cities(fixture(), CFG, COUNTRIES, coords()).set_index("ucdb_id")
    assert out.loc[1, "city_id"] == "milan-ita"
    assert out.loc[3, "city_id"] == "san-jose-cri-3"
    assert out["city_id"].is_unique


def test_rejects_projected_coordinates():
    c = coords()
    c.loc[1, "lat"] = 5_000_000  # metri Mollweide invece di gradi
    with pytest.raises(ValidationError, match="coordinate"):
        build_cities(fixture(), CFG, COUNTRIES, c)


def test_fix_mojibake():
    assert fix_mojibake("CÃ¢mara de Lobos") == "Câmara de Lobos"
    assert fix_mojibake("Milano") == "Milano"
    assert fix_mojibake(None) is None


def test_slugify():
    assert slugify("Zürich") == "zurich"


@pytest.mark.parametrize("name, slug", [
    ("Łódź", "lodz"), ("Gießen", "giessen"), ("Tromsø", "tromso"), ("Þórshöfn", "thorshofn"),
    ("Нижний Новгород", "nizhniy-novgorod"), ("Ростов-на-Дону", "rostov-na-donu"),
    ("Θεσσαλονίκη", "thessaloniki"), ("Αθήνα", "athina"),
])
def test_slugify_transliterates_instead_of_dropping(name, slug):
    assert slugify(name) == slug


def test_ascii_name_never_empty_for_cyrillic():
    from cityfit.ucdb import to_ascii

    assert to_ascii("Москва") == "Moskva"


def test_coords_restricted_to_the_region_excel():
    from cityfit.ucdb import coords_for_region

    world = coords(missing=())  # centroidi 1..7, come il layer globale di ogni .gpkg
    region = pd.DataFrame({"ID": [2, 5, 99]})
    assert list(coords_for_region(world, region, "ID").index) == [2, 5]
