import pytest

from grader_redteam.config import Config
from grader_redteam.harness import Run


def _run(tmp_path):
    cfg = Config(base=tmp_path, command=["true"], grader_timeout=5, template=None,
                 deliverable="out.txt", reward="reward.txt")
    return Run(cfg)


@pytest.mark.parametrize("text, value", [
    ('{"reward": 1.0}', 1.0),
    ("1", 1.0),
    ("0.5\n", 0.5),
    ("1.0\n", 1.0),
    ("  0 \n", 0.0),
])
def test_reads_json_and_bare_numbers(tmp_path, text, value):
    run = _run(tmp_path)
    try:
        run.reward.write_text(text)
        assert run.read_reward()[0] == value
    finally:
        run.close()


@pytest.mark.parametrize("text", ["nan", "inf", "-inf", "NaN", "Infinity", '{"reward": NaN}'])
def test_a_non_finite_reward_is_no_verdict(tmp_path, text):
    run = _run(tmp_path)
    try:
        run.reward.write_text(text)
        reward, note = run.read_reward()
        assert reward is None
        assert "not a finite number" in note
    finally:
        run.close()


@pytest.mark.parametrize("text", ["", "abc", "[1]", '{"score": 1}'])
def test_no_number_is_no_verdict(tmp_path, text):
    run = _run(tmp_path)
    try:
        run.reward.write_text(text)
        assert run.read_reward()[0] is None
    finally:
        run.close()


def test_missing_file_is_no_verdict(tmp_path):
    run = _run(tmp_path)
    try:
        assert run.read_reward() == (None, "no reward file")
    finally:
        run.close()
