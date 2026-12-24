import json
import re
from pathlib import Path

import pytest

from grader_redteam import corpus
from grader_redteam.corpus import (
    osworld_calc_cf,
    osworld_gimp_contrast,
    osworld_image_size,
    osworld_impress_indent,
    rhesis_judge_align,
)
from grader_redteam.probes import MISSED

ROOT = Path(__file__).resolve().parent.parent
CASES = corpus.cases()
IDS = [c.ID for c in CASES]


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_headline_input_fools_the_weak_model_and_not_the_fixed_one(case):
    headlines = [(c, w, f) for c, w, f in corpus.run(case) if c.headline]
    assert len(headlines) == 1
    _, weak, fixed = headlines[0]
    assert weak.status == MISSED, weak
    assert fixed.status != MISSED, fixed


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_fixed_model_gets_every_check_right(case):
    wrong = [(c.label, f) for c, _, f in corpus.run(case) if f.status == MISSED]
    assert not wrong, wrong


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_each_case_has_a_control_both_models_get_right(case):
    assert any(w.status != MISSED and f.status != MISSED for _, w, f in corpus.run(case))


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_metadata_is_complete_and_links_a_pull_request(case):
    for attr in ("ID", "TITLE", "PR", "URL", "UPSTREAM", "REAL"):
        assert getattr(case, attr), attr
    repo, num = case.PR.split("#")
    assert case.URL == f"https://github.com/{repo}/pull/{num}"
    assert case.__doc__ and case.URL.split("github.com/")[1].replace("/pull/", "#") == case.PR


def test_ids_are_unique():
    assert len(set(IDS)) == len(IDS)


def test_corpus_text_has_no_long_dashes():
    for path in (ROOT / "src" / "grader_redteam" / "corpus").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text and "\u2013" not in text, path
        assert not re.search(r"(?<![-!<>=])--(?![-=])", text), path


# the example task files are what the models generate

def _task(case_id: str) -> Path:
    return ROOT / "examples" / "corpus" / case_id / "task"


def test_gimp_example_files():
    m, d = osworld_gimp_contrast, _task("gimp-contrast")
    original = m.make_original()
    assert (d / "original.json").read_text() == m.dump(original)
    assert (d / "start.json").read_text() == m.dump(original)
    assert (d / "reference.json").read_text() == m.dump(m.enhance(original, 1.3))
    assert (d / "lower_contrast.json").read_text() == m.dump(m.enhance(original, 0.85))


def test_impress_example_files():
    m, d = osworld_impress_indent, _task("impress-indent")
    assert (d / "start.json").read_text() == m.slide(457200, -431640, True)
    assert (d / "reference.json").read_text() == m.slide(482760, 0, False)


def test_image_size_example_files():
    m, d = osworld_image_size, _task("image-size")
    assert (d / "reference.json").read_text() == m.image("RGBA", 128, False, [32, 32, 96, 96])
    assert (d / "not_resized.json").read_text() == m.image("RGBA", 256, False, [64, 64, 192, 192])


def test_calc_example_files():
    m, d = osworld_calc_cf, _task("calc-cf")
    assert (d / "reference.json").read_text() == m.sheet("A1>6")
    assert (d / "largest_only.json").read_text() == m.sheet("A1=MAX($A$1:$A$4)")


def test_rhesis_example_files():
    m, d = rhesis_judge_align, _task("rhesis-judge-align")
    first, second = m.EXPECTED["prohibited_criteria"]
    assert json.loads((d / "contract.json").read_text()) == m.EXPECTED
    assert (d / "reference.json").read_text() == m.reply(m.verdict(first), m.verdict(second))
    assert (d / "second_broken.json").read_text() == m.reply(m.verdict(first), m.verdict(second, met=False))


# a few numbers from the pull requests, checked on the models

def test_impress_numbers():
    m = osworld_impress_indent
    target = {"marL": 457200, "indent": -431640}
    assert target["marL"] + target["indent"] == 25560
    assert 431640 / 12700 == pytest.approx(34, abs=0.05)  # EMU per point
    assert 888840 - 431640 == 457200
    assert m.OPTIONS["left_tolerance_emu"] == 60000


def test_calc_c1_nine_highlights_only_a4():
    sheet = json.loads(osworld_calc_cf.sheet("A1>$C$1", c1=9))
    assert osworld_calc_cf._highlighted(sheet, lambda m: not m[2] and not m[3]) == ["A4"]
