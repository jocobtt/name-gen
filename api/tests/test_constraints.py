import pytest

from constraints import Constraints, count_syllables
from phonetics import check_clash


def _c(**kw):
    base = dict(sex="F", known_count=lambda n, s: 1000, min_known_count=50)
    base.update(kw)
    return Constraints(**base)


def test_starting_letter_is_hard():
    c = _c(starting_letter="L")
    assert c.is_valid("Luna")
    assert "doesn't start with L" in c.violations("Emma")


@pytest.mark.parametrize("length,name,ok", [
    ("short", "Mia", True), ("short", "Isabella", False),
    ("medium", "Olivia", False), ("medium", "Emma", True),
    ("long", "Isabella", True), ("long", "Ann", False),
])
def test_length_is_hard(length, name, ok):
    assert _c(length=length).is_valid(name) is ok


def test_exclude_is_case_insensitive():
    assert not _c(exclude={"emma"}).is_valid("EMMA")


def test_sibling_same_name_and_first_letter():
    c = _c(siblings=["Ava"])
    assert not c.is_valid("Ava")
    assert any("first letter" in v for v in c.violations("Amelia"))
    assert c.is_valid("Luna")


def test_phonetic_clash_with_sibling_and_last_name():
    c = _c(siblings=["Hannah"], last_name="Mason", clash_fn=check_clash)
    assert any("sounds too much like" in v for v in c.violations("Anna"))  # rhyming/contained
    assert c.is_valid("Cora")
    assert not c.is_valid("Mason")


def test_phonetic_check_skipped_when_asked():
    c = _c(siblings=["Hannah"], clash_fn=check_clash)
    assert c.is_valid("Anna", skip_phonetic=True)       # different letter; clash not checked
    assert not c.is_valid("Anna")                        # full check catches the clash
    c2 = _c(siblings=["Hannah"], last_name="Ma", clash_fn=lambda a, b: {"clashes": True})
    assert c2.is_valid("Cora", skip_phonetic=True)
    assert not c2.is_valid("Cora")


def test_unknown_names_rejected_unless_novel():
    c = _c(known_count=lambda n, s: 0)
    assert "not an established name in the dataset" in c.violations("Zzyxa")
    assert c.is_valid("Zzyxa", allow_novel=True)


def test_garbage_is_not_a_name():
    c = _c()
    for bad in ["", "A", "Emma123", "Emma Rose", "--", "x" * 30]:
        assert c.violations(bad) == ["not a plausible name"], bad


def test_short_and_punchy_style():
    c = _c(styles=["short_and_punchy"])
    assert c.is_valid("Mae") and not c.is_valid("Penelope")


def test_from_request_maps_fields():
    class R:
        gender = "boy"; length = "short"; starting_letter = "j"; styles = ["classic"]
        last_name = "Smith"; siblings = ["Ben", " "]; names_to_avoid = ["Jack"]
    c = Constraints.from_request(R(), rejected={"Jim"})
    assert c.sex == "M" and c.starting_letter == "J" and c.siblings == ["Ben"]
    assert c.exclude == {"jack", "jim"}


def test_syllables():
    assert count_syllables("Mia") == 2 and count_syllables("Jack") == 1
