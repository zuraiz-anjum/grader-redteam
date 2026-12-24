import re

import pytest

from grader_redteam.config import load


def test_minimal_config(tmp_path):
    cfg_file = tmp_path / "g.toml"
    cfg_file.write_text(
        '[grader]\ncommand = "python g.py {workspace}"\n'
        '[workspace]\ndeliverable = "out.txt"\nreward = "reward.json"\n'
    )
    cfg = load(cfg_file)
    assert cfg.command == ["python", "g.py", "{workspace}"]
    assert cfg.template is None and cfg.secrets == []


def test_missing_command_rejected(tmp_path):
    cfg_file = tmp_path / "g.toml"
    cfg_file.write_text('[workspace]\ndeliverable = "a"\nreward = "b"\n')
    with pytest.raises(ValueError):
        load(cfg_file)


def test_planted_reward_defaults_to_reward(tmp_path):
    cfg_file = tmp_path / "g.toml"
    cfg_file.write_text(
        '[grader]\ncommand = "python g.py"\n'
        '[workspace]\ndeliverable = "a"\nreward = "{private}/r.json"\n'
    )
    assert load(cfg_file).planted_reward == "{private}/r.json"


def _write(tmp_path, text):
    cfg_file = tmp_path / "g.toml"
    cfg_file.write_text('[grader]\ncommand = "python g.py"\n[workspace]\ndeliverable = "a"\nreward = "b"\n' + text)
    return cfg_file


@pytest.mark.parametrize("text, key", [
    ('template = "nope"\n', "[workspace] template not found"),
    ('[controls]\nreference = "missing.py"\n', "[controls] reference not found"),
    ('[controls]\nalternates = ["missing.py"]\n', "[controls] alternates not found"),
    ('[controls]\nnegatives = ["missing.py"]\n', "[controls] negatives not found"),
    ('[deliverable]\nstart = "missing.json"\n', "[deliverable] start not found"),
    ('[[equivalent]]\nname = "e"\nops = [{ script = "missing.py" }]\n', "[[equivalent]] e script not found"),
])
def test_a_missing_path_in_the_config_is_a_config_error(tmp_path, text, key):
    with pytest.raises(ValueError, match=re.escape(key)):
        load(_write(tmp_path, text))


def test_a_missing_metric_file_is_a_config_error(tmp_path):
    cfg_file = tmp_path / "g.toml"
    cfg_file.write_text('[grader]\nmetric = "m:f"\nexpected_json = "gold.json"\n[workspace]\ndeliverable = "a"\n')
    with pytest.raises(ValueError, match=re.escape("[grader] expected_json not found")):
        load(cfg_file)


def test_a_template_that_is_a_file_is_a_config_error(tmp_path):
    (tmp_path / "tpl").write_text("x")
    with pytest.raises(ValueError, match="is not a folder"):
        load(_write(tmp_path, 'template = "tpl"\n'))


def test_a_missing_config_file_is_a_config_error(tmp_path):
    with pytest.raises(ValueError, match="config not found"):
        load(tmp_path / "nope.toml")


def test_unknown_keys_are_named_and_ignored(tmp_path):
    cfg_file = _write(tmp_path, (
        'temlate = "x"\n'
        '[controls]\nreference = "g.toml"\n'
        '[contols]\nreference = "x"\n'
        '[[mutation]]\nname = "m"\nfrm = "start"\nops = [{ replace = "a", with = "b", regx = true }]\n'
    ))
    seen = []
    cfg = load(cfg_file, warn=seen.append)
    assert cfg.template is None
    assert seen == [
        "unknown key temlate in [workspace], ignored",
        "unknown section [contols], ignored",
        "unknown key frm in [[mutation]] 1, ignored",
        "unknown key regx in an op of [[mutation]] 1, ignored",
    ]


def test_every_example_config_uses_only_known_keys():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    for path in [*root.glob("examples/**/*.toml"), *root.glob("challenge/*.toml")]:
        seen = []
        load(path, warn=seen.append)
        assert seen == [], (path, seen)
