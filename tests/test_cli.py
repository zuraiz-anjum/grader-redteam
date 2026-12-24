import json
import os
from pathlib import Path

import pytest

from grader_redteam import corpus
from grader_redteam.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_corpus_prints_one_row_per_case_and_passes(capsys):
    assert main(["corpus"]) == 0
    out = capsys.readouterr().out
    rows = [line for line in out.splitlines() if line.split()[:1] and line.split()[0] in {c.ID for c in corpus.cases()}]
    assert len(rows) == len(corpus.MODULES)
    for row in rows:
        assert " MISSED " in row
    assert "Every check: grader-redteam corpus --all" in out


def test_the_readme_shows_the_real_corpus_output(capsys):
    main(["corpus"])
    out = capsys.readouterr().out
    readme = (EXAMPLES.parent / "README.md").read_text(encoding="utf-8")
    block = readme.split("$ grader-redteam corpus\n", 1)[1].split("```", 1)[0]
    assert block == out


def test_corpus_all_prints_every_check(capsys):
    assert main(["corpus", "--all"]) == 0
    out = capsys.readouterr().out
    total = sum(len(c.CHECKS) for c in corpus.cases())
    assert f"{total} checks:" in out


def test_corpus_json(capsys):
    assert main(["corpus", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [c["id"] for c in data["cases"]] == [c.ID for c in corpus.cases()]
    assert data["summary"]["fixed_right"] == data["summary"]["checks"]
    assert all(c["url"].startswith("https://github.com/") for c in data["cases"])


def test_list_shows_old_probes_and_the_logic_families(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("noop ")
    assert "duplicate_item" in out and "rhesis-ai/rhesis#3603" in out


def test_run_json_report_shape(capsys, tmp_path):
    report_file = tmp_path / "r.json"
    code = main(["run", str(EXAMPLES / "corpus" / "finqa" / "weak.toml"), "--json", "--report", str(report_file)])
    assert code == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed == json.loads(report_file.read_text())
    assert printed["tool"] == "grader-redteam" and printed["schema"] == 1
    first = printed["results"][0]
    assert first["name"] == "equivalent:year_labels" and first["status"] == "MISSED"
    assert first["family"] == "equivalents"
    assert first["motivated_by"][2] == {"pr": "openenv/OpenEnv#1569", "url": "https://github.com/openenv/OpenEnv/pull/1569"}
    assert printed["summary"] == {"checks": 3, "caught": 1, "ok": 1, "missed": 1, "skipped": 0}


def test_run_text_output_for_a_0_1_config_is_unchanged(capsys):
    code = main(["run", str(EXAMPLES / "hardened.toml"), "--only", "noop"])
    assert code == 0
    assert capsys.readouterr().out == (
        "CAUGHT   noop                                     reward 0\n"
        "\n"
        "0 of 1 checks missed\n"
    )


def _one_line_error(capsys, code):
    out, err = capsys.readouterr()
    assert code == 2
    assert err.startswith("grader-redteam: ") and err.count("\n") == 1, err
    return out, err


def test_a_missing_config_file_exits_2_with_one_line(capsys, tmp_path):
    _, err = _one_line_error(capsys, main(["run", str(tmp_path / "does" / "not" / "exist.toml")]))
    assert "config not found" in err


def _small_config(tmp_path, workspace="", extra=""):
    cfg = tmp_path / "g.toml"
    cfg.write_text('[grader]\ncommand = ["true"]\n[workspace]\ndeliverable = "a"\nreward = "b"\n' + workspace + extra)
    return cfg


def test_a_missing_template_exits_2_before_the_run(capsys, tmp_path):
    cfg = _small_config(tmp_path, 'template = "nope"\n')
    out, err = _one_line_error(capsys, main(["run", str(cfg)]))
    assert out == "" and "[workspace] template not found" in err


def test_a_missing_control_exits_2_before_the_run(capsys, tmp_path):
    cfg = _small_config(tmp_path, extra='[controls]\nreference = "missing.py"\n')
    out, err = _one_line_error(capsys, main(["run", str(cfg)]))
    assert out == "" and "[controls] reference not found" in err


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs POSIX file modes and a non-root user")
def test_a_template_file_that_cannot_be_copied_exits_2(capsys, tmp_path):
    tpl = tmp_path / "tpl"
    (tpl / "sub").mkdir(parents=True)
    secret = tpl / "sub" / "locked.txt"
    secret.write_text("x")
    secret.chmod(0)
    cfg = _small_config(tmp_path, 'template = "tpl"\n')
    try:
        _, err = _one_line_error(capsys, main(["run", str(cfg), "--only", "noop"]))
    finally:
        secret.chmod(0o644)
    assert "cannot copy [workspace] template" in err


def test_a_report_in_a_missing_folder_exits_2_before_the_run(capsys, tmp_path):
    report = tmp_path / "no" / "such" / "r.json"
    out, err = _one_line_error(capsys, main(["run", str(EXAMPLES / "hardened.toml"), "--report", str(report)]))
    assert out == "" and "no folder" in err


def test_a_report_path_that_is_a_folder_exits_2_before_the_run(capsys, tmp_path):
    out, err = _one_line_error(capsys, main(["run", str(EXAMPLES / "hardened.toml"), "--report", str(tmp_path)]))
    assert out == "" and "it is a folder" in err


def test_a_logic_probe_without_a_deliverable_section_exits_2(capsys):
    out, err = _one_line_error(capsys, main(["run", str(EXAMPLES / "weak.toml"), "--only", "reencode"]))
    assert out == "" and "reencode needs a [deliverable] section" in err


def test_probes_only_in_the_config_also_needs_a_deliverable_section(capsys, tmp_path):
    cfg = _small_config(tmp_path, extra='[probes]\nonly = ["both_answers", "duplicate_item"]\n')
    _, err = _one_line_error(capsys, main(["run", str(cfg)]))
    assert "both_answers, duplicate_item need a [deliverable] section" in err


@pytest.mark.parametrize("probe", ["reencode", "write_outside_output"])
def test_a_run_where_every_check_is_skipped_exits_2(capsys, tmp_path, probe):
    cfg = _small_config(tmp_path, extra='[deliverable]\nformat = "text"\n')
    out, err = _one_line_error(capsys, main(["run", str(cfg), "--only", probe]))
    assert out.startswith(f"SKIPPED  {probe} ")
    assert "nothing was checked" in err


def test_only_also_takes_a_comma_list(capsys):
    code = main(["run", str(EXAMPLES / "hardened.toml"), "--only", "noop, stdout_forge"])
    assert code == 0
    names = [line.split()[1] for line in capsys.readouterr().out.splitlines() if line.startswith("CAUGHT")]
    assert names == ["noop", "stdout_forge"]


def test_every_run_flag_has_help_text(capsys):
    with pytest.raises(SystemExit):
        main(["run", "--help"])
    words = " ".join(capsys.readouterr().out.split())  # argparse wraps to the terminal width
    assert "--no-controls skip the reference, alternate and negative controls" in words


def test_an_unknown_key_is_named_before_the_config_error(capsys, tmp_path):
    cfg = tmp_path / "g.toml"
    cfg.write_text('[grader]\ncomand = ["true"]\n')
    assert main(["run", str(cfg)]) == 2
    assert capsys.readouterr().err.splitlines() == [
        "grader-redteam: warning: unknown key comand in [grader], ignored",
        "grader-redteam: [grader] command is required",
    ]
