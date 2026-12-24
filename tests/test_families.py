"""Each logic probe against the corpus models.

A family is linked to a pull request (FAMILY_PRS) only if, on that case's
example task, it reports the weak model as MISSED. These tests check that
in both directions, and that nothing at all is MISSED on the fixed model.
"""

from pathlib import Path

import pytest

from grader_redteam import corpus
from grader_redteam.config import load
from grader_redteam.families import FAMILIES, FAMILY_PRS
from grader_redteam.probes import MISSED, SKIPPED, run_all

EXAMPLES = Path(__file__).resolve().parent.parent / "examples" / "corpus"
CASES = {c.ID: c for c in corpus.cases()}
WITH_TASK = sorted(p.name for p in EXAMPLES.iterdir() if p.is_dir())


def _missed_families(results):
    return {r.family for r in results if r.status == MISSED and r.family != "control"}


def _run(case_id, impl, every_family):
    cfg = load(EXAMPLES / case_id / f"{impl}.toml")
    if every_family:
        # every logic probe, not just the ones the example lists, so a probe
        # that misses the weak model without being linked to it shows up
        cfg.only = list(FAMILIES)
    return run_all(cfg)


@pytest.fixture(scope="module")
def outcomes():
    return {c: {i: _run(c, i, every_family=False) for i in ("weak", "fixed")} for c in WITH_TASK}


@pytest.fixture(scope="module")
def every_family():
    return {c: {i: _run(c, i, every_family=True) for i in ("weak", "fixed")} for c in WITH_TASK}


def test_every_example_task_is_a_corpus_case():
    assert set(WITH_TASK) <= set(CASES)


def test_only_the_reward_reader_case_has_no_task():
    assert set(CASES) - set(WITH_TASK) == {"tbench2-reward"}
    assert CASES["tbench2-reward"].PROBES == []


@pytest.mark.parametrize("case_id", WITH_TASK)
def test_the_linked_probes_are_exactly_the_ones_that_miss_the_weak_model(every_family, case_id):
    assert _missed_families(every_family[case_id]["weak"]) == set(CASES[case_id].PROBES)


@pytest.mark.parametrize("case_id", WITH_TASK)
def test_the_example_config_runs_every_linked_probe(outcomes, case_id):
    assert _missed_families(outcomes[case_id]["weak"]) == set(CASES[case_id].PROBES)


@pytest.mark.parametrize("case_id", WITH_TASK)
def test_nothing_is_missed_on_the_fixed_model(every_family, case_id):
    missed = [r for r in every_family[case_id]["fixed"] if r.status == MISSED]
    assert not missed, missed


@pytest.mark.parametrize("case_id", WITH_TASK)
def test_no_probe_is_skipped_in_the_examples(outcomes, case_id):
    for impl in ("weak", "fixed"):
        skipped = [r for r in outcomes[case_id][impl] if r.status == SKIPPED]
        assert not skipped, skipped


@pytest.mark.parametrize("case_id", WITH_TASK)
def test_controls_hold_on_both_models(outcomes, case_id):
    for impl in ("weak", "fixed"):
        controls = [r for r in outcomes[case_id][impl] if r.family == "control"]
        assert controls and all(r.status != MISSED for r in controls), controls


def test_family_links_match_the_cases():
    for family, prs in FAMILY_PRS.items():
        linked = {c.PR for c in CASES.values() if family in c.PROBES}
        assert set(prs) == linked, family
    assert set(FAMILY_PRS) == set(FAMILIES)


def test_logic_probes_report_their_pull_requests(outcomes):
    results = outcomes["vscode-settings"]["weak"]
    both = next(r for r in results if r.family == "both_answers")
    assert both.motivated_by == ["xlang-ai/OSWorld#994"]


# the families on configs that leave out what they need

def test_an_unknown_probe_name_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="unknown probe"):
        run_all(_bare(tmp_path), only=["reencod"])


def test_a_missing_answer_list_is_skipped_not_missed(tmp_path):
    (tmp_path / "ref.json").write_text('{"verdicts": [1, 2]}')
    cfg = _bare(tmp_path, '[controls]\nreference = "ref.json"\n')
    cfg.answer_lists = ["verdict"]
    (res,) = run_all(cfg, only=["duplicate_item"])
    assert res.status == SKIPPED and "no list at verdict" in res.detail


def _bare(tmp_path, extra=""):
    (tmp_path / "ref.txt").write_text("42\n")
    cfg = tmp_path / "c.toml"
    cfg.write_text(
        '[grader]\nmetric = "grader_redteam.corpus.openenv_finqa:weak"\ninput = "text"\n'
        '[workspace]\ndeliverable = "a.txt"\n[deliverable]\nformat = "text"\n' + extra
    )
    return load(cfg)


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_a_family_without_its_inputs_is_skipped(tmp_path, family):
    results = run_all(_bare(tmp_path), only=[family])
    assert results and all(r.status == SKIPPED for r in results), results


def test_families_do_not_run_without_a_deliverable_section(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[grader]\nmetric = "m:f"\n[workspace]\ndeliverable = "a.txt"\n')
    assert not load(cfg).has_deliverable


def test_an_edit_that_does_not_apply_is_skipped_with_the_reason(tmp_path):
    cfg = _bare(tmp_path, '[[equivalent]]\nname = "x"\nops = [{ set = "a", value = 1 }]\n'
                          '[controls]\nreference = "ref.txt"\n')
    (res,) = run_all(cfg, only=["equivalents"])
    assert res.status == SKIPPED and "edit does not apply" in res.detail
