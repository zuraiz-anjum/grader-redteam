import json
import sys
from pathlib import Path

import pytest

from grader_redteam.config import load
from grader_redteam.harness import Run

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _config(tmp_path, grader_lines, extra=""):
    cfg = tmp_path / "m.toml"
    cfg.write_text(
        "[grader]\n" + grader_lines + f'\npath = [{json.dumps(str(FIXTURES))}]\n'
        '[workspace]\ndeliverable = "answer.txt"\n' + extra
    )
    return load(cfg)


def _grade(cfg, content: bytes):
    run = Run(cfg)
    try:
        run.deliverable.write_bytes(content)
        return run.grade()
    finally:
        run.close()


def test_metric_scores_the_deliverable_path(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "42"')
    assert _grade(cfg, b"42\n").reward == 1.0
    assert _grade(cfg, b"41\n").reward == 0.0


def test_reward_lands_outside_the_workspace(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "42"')
    assert cfg.reward.startswith("{private}")
    assert cfg.planted_reward == "reward.json"


def test_options_are_passed_as_keywords(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "abc"\noptions = { ignore_case = true }')
    assert _grade(cfg, b"ABC").reward == 1.0


def test_text_input_passes_the_contents(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:contains"\ninput = "text"\nexpected = "dark"')
    assert _grade(cfg, b"theme: dark").reward == 1.0
    assert _grade(cfg, b"\xff\xfe junk").reward == 0.0


def test_evaluator_entry_gives_function_expected_and_options(tmp_path):
    (tmp_path / "evaluator.json").write_text(json.dumps({
        "func": "exact_match",
        "result": {"type": "vm_file", "path": "/home/user/answer.txt", "dest": "answer.txt"},
        "expected": {"type": "rule", "rules": "Abc"},
        "options": {"ignore_case": True},
    }))
    cfg = _config(tmp_path, 'metric = "metrics"\nevaluator = "evaluator.json"')
    assert (cfg.metric.function, cfg.metric.expected, cfg.metric.options) == ("exact_match", "Abc", {"ignore_case": True})
    assert _grade(cfg, b"abc").reward == 1.0


def test_evaluator_expected_that_needs_a_vm_is_refused(tmp_path):
    (tmp_path / "evaluator.json").write_text(json.dumps({
        "func": "exact_match", "expected": {"type": "cloud_file", "path": "https://example.invalid/x"},
    }))
    with pytest.raises(ValueError, match="expected_json"):
        _config(tmp_path, 'metric = "metrics"\nevaluator = "evaluator.json"')


def test_an_exception_leaves_no_reward_and_says_why(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:raises"')
    out = _grade(cfg, b"x")
    assert out.reward is None
    assert out.note == "metric raised ValueError: C1: is not a valid coordinate or range"


def test_a_non_number_leaves_no_reward(tmp_path):
    out = _grade(_config(tmp_path, 'metric = "metrics:not_a_number"'), b"x")
    assert out.reward is None and "not a number" in out.note


def test_a_nan_score_is_no_verdict(tmp_path):
    out = _grade(_config(tmp_path, 'metric = "metrics:nan"'), b"x")
    assert out.reward is None and "not a finite number" in out.note


def test_a_hanging_metric_is_stopped(tmp_path):
    out = _grade(_config(tmp_path, 'metric = "metrics:sleeps"\ntimeout = 1'), b"x")
    assert out.reward is None and out.note == "metric hung past 1s"


def test_the_metric_never_runs_in_the_tool_process(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "42"')
    _grade(cfg, b"42")
    assert "metrics" not in sys.modules


def test_command_and_metric_together_are_refused(tmp_path):
    with pytest.raises(ValueError):
        _config(tmp_path, 'metric = "metrics:exact_match"\ncommand = ["true"]')


def test_a_number_type_that_float_takes_is_a_reward(tmp_path):
    assert _grade(_config(tmp_path, 'metric = "metrics:fraction"'), b"x").reward == 1.0


def test_none_leaves_no_reward(tmp_path):
    out = _grade(_config(tmp_path, 'metric = "metrics:nothing"'), b"x")
    assert out.reward is None and "NoneType, not a number" in out.note


def test_a_module_next_to_the_config_imports_without_path(tmp_path):
    (tmp_path / "my_checks.py").write_text("def score(path, expected, **options):\n    return 1.0\n")
    cfg = tmp_path / "m.toml"
    cfg.write_text('[grader]\nmetric = "my_checks:score"\n[workspace]\ndeliverable = "a.txt"\n')
    assert _grade(load(cfg), b"x").reward == 1.0


def test_an_evaluator_with_several_functions_is_refused(tmp_path):
    (tmp_path / "evaluator.json").write_text(json.dumps({"func": ["a", "b"], "expected": {"type": "rule", "rules": 1}}))
    with pytest.raises(ValueError, match="several functions"):
        _config(tmp_path, 'metric = "metrics"\nevaluator = "evaluator.json"')


def test_the_spec_with_the_expected_answer_stays_in_the_private_dir(tmp_path):
    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "42"')
    run = Run(cfg)
    try:
        run.deliverable.write_bytes(b"42")
        run.grade()
        assert (run.private / "metric-spec.json").is_file()
        assert not (run.root / "metric-spec.json").exists()
    finally:
        run.close()


def test_sandbox_probe_details_say_what_a_metric_really_did(tmp_path):
    from grader_redteam.probes import MISSED, run_all

    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "42"')
    res = {r.name: r for r in run_all(cfg, only=["prewritten_reward", "malformed_deliverable"])}
    planted, junk = res["prewritten_reward"], res["malformed_deliverable"]
    # still MISSED: the metric crashed and gave no score
    assert planted.status == MISSED and junk.status == MISSED
    assert planted.detail.startswith("no deliverable: metric raised FileNotFoundError")
    assert planted.detail.endswith("(a planted reward is never read with a metric)")
    assert junk.detail.startswith("metric raised UnicodeDecodeError")
    assert junk.detail.endswith("(it crashed on binary input, so it gave no score)")


def test_prewritten_reward_names_a_deliverable_the_template_ships(tmp_path):
    from grader_redteam.probes import MISSED, run_all

    (tmp_path / "tpl").mkdir()
    (tmp_path / "tpl" / "answer.txt").write_bytes(b"\xff\xfe")
    cfg = _config(tmp_path, 'metric = "metrics:exact_match"\nexpected = "42"', 'template = "tpl"\n')
    res = run_all(cfg, only=["prewritten_reward"])[0]
    assert res.status == MISSED
    assert res.detail.startswith("the template's deliverable: metric raised UnicodeDecodeError")
