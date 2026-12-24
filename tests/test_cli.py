import json
from pathlib import Path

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
