# Changelog

## Unreleased

Fixed

- A config file that is missing or cannot be read, or one that names such a file or folder (the template, a control, the start file, an edit script, an evaluator or `expected_json` file, a metric `path` folder), is now a one-line error with exit code 2, found before the run starts. It used to be a Python traceback with exit code 1, the same code as a missed check.
- `--report` into a folder that does not exist, or that cannot be written, is the same kind of error and is found before the run. The results are printed before the report is written, so a failed write no longer hides them.
- A run that checks nothing no longer passes. Naming a logic probe in `--only` or `[probes] only` when the config has no `[deliverable]` section is an error, and a run where every check is `SKIPPED` exits with code 2.
- `pyproject.toml` gives the licence as the SPDX string `MIT` and needs setuptools 77 or newer, so `pip install` no longer prints a deprecation warning.

Changed

- With a metric grader, the `prewritten_reward` and `malformed_deliverable` lines say what the metric really did: that there was no deliverable and a planted reward is never read with a metric, or that it crashed on binary input. They are still `MISSED`. [docs/config.md](docs/config.md) explains them and when to use `[probes] only`.
- `--only` also takes a comma list, as in `--only noop,reencode`.
- An unknown key in the config prints a one-line warning that names it.
- `--no-controls` has help text, and docs/config.md says what `{python}` and the other command words stand for, and documents `[candidate] hang_content`.
- The hardened grader prints a usage line instead of a traceback when the reward path is missing, and CHALLENGE.md says `python3`.
- The README has a venv step before `pip install -e .`, and its sandbox example shows the Linux run.

## 0.2.0

Added

- `grader-redteam corpus`: small runnable models of checker bugs fixed in merged pull requests to OSWorld, OpenEnv and Rhesis. Each has a weak checker with the defect, the fixed checker, and the inputs from the pull request where the toy data allows. See [docs/results.md](docs/results.md).
- Logic probes, which run when a config has a `[deliverable]` section: `untouched_input`, `reencode`, `equivalents`, `mutations`, `both_answers` and `duplicate_item`. Each one names the pull requests that motivated it in `grader-redteam list` and in the JSON report.
- An edit library for the variants these probes write (`set`, `delete`, `replace`, `append`, `prepend`, `script`, and the built in `trailing_comma` and `comment_line` for JSONC).
- A metric adapter: `[grader] metric = "module:function"` scores the deliverable with a Python function, called as `function(deliverable, expected, **options)` in its own process with a timeout. `evaluator = "file.json"` reads the expected rule and options from an evaluator entry in the OSWorld task shape.
- `[probes] only` in the config, to run just the probes that fit a grader.
- `--report FILE` on `run` writes the JSON report to a file.
- An example task for each corpus case under `examples/corpus/`, with `weak.toml` and `fixed.toml`.

Changed

- The reward reader takes a bare number, as in a `reward.txt`, and treats a `nan` or `inf` reward as no verdict (MISSED, with "reward is not a finite number") instead of as a score.
- `--json` now prints an object with `tool`, `version`, `schema`, `config`, `results` and `summary`. In 0.1 it printed a bare list of results. Each result also has `family` and `motivated_by`.
- `--only` also takes a logic probe family, and an unknown probe name is now an error instead of a run that checks nothing.

Unchanged

- The eight sandbox probes, the controls and the text output. A 0.1 config without a `[deliverable]` section prints what it printed before, unless its grader writes a reward that is not JSON, or one that is nan or inf (see Changed).

## 0.1.0

- First release: eight exploit probes, controls, a weak and a hardened example grader, and the break-my-verifier challenge.
