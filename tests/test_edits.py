import json

import pytest

from grader_redteam.edits import EditError, apply, check_ops


def test_set_and_delete_by_dotted_path(tmp_path):
    doc = b'{"paragraphs": [{"marL": 1}, {"marL": 2, "bullet": true}]}'
    out = apply(doc, [{"set": "paragraphs.1.marL", "value": 9}, {"delete": "paragraphs.1.bullet"}], tmp_path)
    assert json.loads(out) == {"paragraphs": [{"marL": 1}, {"marL": 9}]}


def test_list_path_allows_a_key_with_a_dot(tmp_path):
    out = apply(b'{"a.b": 1}', [{"set": ["a.b"], "value": 2}], tmp_path)
    assert json.loads(out) == {"a.b": 2}


def test_a_dict_key_made_of_digits_stays_a_key(tmp_path):
    doc = b'{"years": {"2023": {"v": 1}}, "rows": [1, 2]}'
    out = apply(doc, [{"set": "years.2023.v", "value": 2}, {"set": "rows.1", "value": 9}], tmp_path)
    assert json.loads(out) == {"years": {"2023": {"v": 2}}, "rows": [1, 9]}
    out = apply(doc, [{"delete": "years.2023"}], tmp_path)
    assert json.loads(out) == {"years": {}, "rows": [1, 2]}


def test_a_word_is_not_a_list_index(tmp_path):
    with pytest.raises(EditError):
        apply(b'{"rows": [1]}', [{"set": "rows.x", "value": 1}], tmp_path)


def test_replace_text_and_pattern(tmp_path):
    assert apply(b"4.5%, 6.0%", [{"replace": "4.5%", "with": "2023: 4.5%"}], tmp_path) == b"2023: 4.5%, 6.0%"
    assert apply(b"a1 a2", [{"replace": r"a(\d)", "with": r"b\1", "regex": True}], tmp_path) == b"b1 b2"


def test_replace_that_finds_nothing_is_an_error(tmp_path):
    with pytest.raises(EditError):
        apply(b"abc", [{"replace": "x", "with": "y"}], tmp_path)


def test_append_and_prepend(tmp_path):
    assert apply(b"b", [{"append": "c"}, {"prepend": "a"}], tmp_path) == b"abc"


def test_script_runs_in_its_own_process(tmp_path):
    script = tmp_path / "upper.py"
    script.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "Path(sys.argv[2]).write_bytes(Path(sys.argv[1]).read_bytes().upper())\n"
    )
    assert apply(b"abc", [{"script": "upper.py"}], tmp_path) == b"ABC"


def test_failing_script_is_an_error(tmp_path):
    (tmp_path / "bad.py").write_text("raise SystemExit('no')\n")
    with pytest.raises(EditError):
        apply(b"abc", [{"script": "bad.py"}], tmp_path)


def test_trailing_comma_builtin(tmp_path):
    out = apply(b'{"workbench.colorTheme": "Visual Studio Dark"}\n', [{"builtin": "trailing_comma"}], tmp_path)
    assert out == b'{\n    "workbench.colorTheme": "Visual Studio Dark",\n}\n'


def test_comment_line_builtin(tmp_path):
    out = apply(b'{"a": 1}', [{"builtin": "comment_line"}], tmp_path)
    assert out == b'{\n    // edited by hand\n    "a": 1\n}\n'


def test_set_on_text_that_is_not_json_is_an_error(tmp_path):
    with pytest.raises(EditError):
        apply(b"not json", [{"set": "a", "value": 1}], tmp_path)


@pytest.mark.parametrize("ops", [[], [{}], [{"set": "a"}], [{"replace": "a"}], [{"builtin": "nope"}],
                                 [{"set": "a", "value": 1, "delete": "b"}]])
def test_bad_ops_are_rejected_when_the_config_loads(ops):
    with pytest.raises(ValueError):
        check_ops(ops, "equivalent x")
