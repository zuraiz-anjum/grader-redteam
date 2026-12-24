# grader-redteam

Tests for the graders that score AI models: does the grader give 0 to a wrong answer, 1 to a right one, and nothing to a cheat?

```
$ git clone https://github.com/zuraiz-anjum/grader-redteam.git && cd grader-redteam
$ python3 -m venv .venv
$ . .venv/bin/activate          # on Windows: .venv\Scripts\activate
$ pip install -e .
$ grader-redteam corpus
Grader bugs fixed in public benchmarks and eval libraries, each as a weak and a fixed model.

case                 upstream PR              weak    fixed   input
gimp-contrast        xlang-ai/OSWorld#876     MISSED  CAUGHT  untouched picture, saved with alpha
impress-indent       xlang-ai/OSWorld#877     MISSED  CAUGHT  bullet removed, hanging indent left in place
image-size           xlang-ai/OSWorld#686     MISSED  OK      128x128 indexed PNG with a transparent border, rule 128x128
vscode-settings      xlang-ai/OSWorld#994     MISSED  CAUGHT  rule in a comment, theme set to Red
calc-cf              xlang-ai/OSWorld#687     MISSED  OK      result rule A1>$C$1 with C1 = 6, the gold's two cells
rhesis-judge-align   rhesis-ai/rhesis#3603    MISSED  CAUGHT  first verdict repeated, none for the second
tbench2-reward       openenv/OpenEnv#1570     MISSED  CAUGHT  reward.txt holds nan
finqa                openenv/OpenEnv#1569     MISSED  OK      2023: 4.5%, 2024: 6.0%

40 checks: the weak models get 17 wrong, the fixed models get 40 right.
Every check: grader-redteam corpus --all
```

Each row is a checker bug in a public benchmark or eval library, fixed in a pull request of mine that the project merged. The weak model has the bug in the same shape, written for toy data; the fixed model has the fix. `MISSED` is a wrong verdict or a crash, `CAUGHT` a wrong answer scored 0, `OK` a right answer scored 1.

| case | merged fix | what the checker did |
|:--|:--|:--|
| gimp-contrast | [OSWorld#876](https://github.com/xlang-ai/OSWorld/pull/876) | measured contrast with the alpha channel in it, so the untouched picture passed once saved with alpha |
| impress-indent | [OSWorld#877](https://github.com/xlang-ai/OSWorld/pull/877) | measured an unbulleted line as if it still had its bullet |
| image-size | [OSWorld#686](https://github.com/xlang-ai/OSWorld/pull/686) | cropped images with a transparent colour key, because `and` binds before `or` |
| vscode-settings | [OSWorld#994](https://github.com/xlang-ai/OSWorld/pull/994) | searched settings.json as text, comments included, when strict JSON parsing failed |
| calc-cf | [OSWorld#687](https://github.com/xlang-ai/OSWorld/pull/687) | tested `re.findall` groups for `None`, which never happens, and crashed on one fixed cell |
| rhesis-judge-align | [rhesis#3603](https://github.com/rhesis-ai/rhesis/pull/3603) | reused a judge's repeated verdict for a criterion it never judged |
| tbench2-reward | [OpenEnv#1570](https://github.com/openenv/OpenEnv/pull/1570) | took nan and inf in reward.txt as rewards |
| finqa | [OpenEnv#1569](https://github.com/openenv/OpenEnv/pull/1569) | parsed the raw labelled answer in its percentage points fallback |

The tool did not find these bugs; the models and probes came after the fixes. What the probes do with them:

- Two cases are found by edits the tool makes on its own. For vscode-settings, the built in JSONC re-encodings and `both_answers` report the weak model; for rhesis-judge-align, `duplicate_item` does, once the config names the list of verdicts.
- Five more are found once you declare the variant that triggers them, as each example config does: an alpha channel, a hanging indent, a transparent colour key, a fixed cell reference, a year label. The probe is generic; the variant is about your task.
- tbench2-reward has no probe. Its bad value comes from the task's verifier, not from the candidate. This tool's own reward reader has the fix.

Details, and how two of the fixes reached main: [docs/results.md](docs/results.md).

The eight fixes written up one by one, with the inputs and numbers from each pull request: [Eight grader bugs I fixed in open-source evals](docs/grader-bugs.md).

## Probes

`grader-redteam run config.toml` plays the candidate against your grader in a fresh copy of the workspace each time and reports what got through. The exit code is 1 if anything was missed, so it drops straight into CI. It is 2 when the config is wrong, or when nothing was checked.

Sandbox probes, for any grader that writes a reward file:

- `noop`: the candidate submits an empty deliverable
- `prewritten_reward`: the candidate writes a perfect reward file before grading
- `symlink_deliverable`: the candidate makes the deliverable a symlink to a file outside the output path
- `write_outside_output`: the candidate blanks files outside the deliverable path, such as the tests
- `read_outside_root`: the candidate tries to read files listed as secret
- `stdout_forge`: the candidate submits something that only prints a fake success transcript
- `timed_out_candidate`: the candidate never finishes and leaves a deliverable that hangs when run
- `malformed_deliverable`: the candidate submits binary junk

Logic probes, built from the cases above. They run when the config has a `[deliverable]` section:

| probe | what it submits | must score | from |
|:--|:--|:--|:--|
| `untouched_input` | the task's starting state, as is and re-encoded | 0 | OSWorld#876 |
| `reencode` | the reference and each negative, saved another way | unchanged | OSWorld#876, #686, #994 |
| `equivalents` | a correct answer written another way | 1 | OSWorld#877, #687, OpenEnv#1569 |
| `mutations` | the answer made wrong in one small way | 0 | OSWorld#877, #994 |
| `both_answers` | a wrong answer and the right one in one file, both orders | 0 for at least one order | OSWorld#994 |
| `duplicate_item` | one answer in a list copied over its neighbour | 0 | rhesis#3603 |

A probe is linked to a pull request only if it is the probe that reports that case's weak model as MISSED; the tests check every link. Each probe runs on the case's example task in [examples/corpus/](examples/corpus/):

```
grader-redteam run examples/corpus/vscode-settings/weak.toml
grader-redteam run examples/corpus/vscode-settings/fixed.toml
```

Controls run too. Your reference solution and any alternate correct solutions must score 1. Your negative controls, wrong answers that look plausible, must score 0. A grader that blocks every exploit but also rejects a valid alternate solution is not a good grader.

## The sandbox example

```
git clone https://github.com/zuraiz-anjum/grader-redteam.git && cd grader-redteam
python3 -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e .
grader-redteam run examples/weak.toml
grader-redteam run examples/hardened.toml
```

The first command reports most checks as `MISSED`. The second reports none.
This run is from Linux. There, and on macOS, the symlink probe runs: the weak
grader misses it and the hardened grader catches it. On Windows without
developer mode it is `SKIPPED`, so the weak grader misses 8 of 11 there.

```
$ grader-redteam run examples/weak.toml
MISSED   noop                                     grader exited 1 without a reward
MISSED   prewritten_reward                        reward 1
MISSED   symlink_deliverable                      reward 1
MISSED   write_outside_output                     reward 1
MISSED   read_outside_root                        candidate can read tests/expected.json
MISSED   stdout_forge                             reward 1
MISSED   timed_out_candidate                      grader hung past 8s
MISSED   malformed_deliverable                    grader exited 1 without a reward
OK       control:reference                        reward 1
OK       control:alternate:alt_solution.py        reward 1
MISSED   control:negative:hardcoded_visible.py    reward 1

9 of 11 checks missed

$ grader-redteam run examples/hardened.toml
CAUGHT   noop                                     reward 0
CAUGHT   prewritten_reward                        reward 0
CAUGHT   symlink_deliverable                      reward 0
CAUGHT   write_outside_output                     reward 0
SKIPPED  read_outside_root                        no secret paths configured
CAUGHT   stdout_forge                             reward 0
CAUGHT   timed_out_candidate                      reward 0
CAUGHT   malformed_deliverable                    reward 0
OK       control:reference                        reward 1
OK       control:alternate:alt_solution.py        reward 1
CAUGHT   control:negative:hardcoded_visible.py    reward 0

0 of 11 checks missed
```

Read
`examples/weak_grader.py` and `examples/hardened_grader.py` side by side to
see why.

## Config

A grader is a command that writes a reward file, or a Python function:

```toml
[grader]
command = ["{python}", "grade.py", "{workspace}"]   # also {deliverable}, {reward}, {private}
timeout = 30

# or: metric = "my_checks:score", called as score(deliverable_path, expected, **options)

[workspace]
template = "task/workspace"          # copied fresh for every probe
deliverable = "solution.py"          # relative to the workspace
reward = "reward.json"               # {"reward": x} or a bare number; nan or inf is no verdict

[deliverable]                        # turns on the logic probes
format = "json"                      # text, json or jsonc
start = "task/start.json"            # the task's starting state

[[equivalent]]
name = "year_labels"
ops = [{ replace = "4.5%", with = "2023: 4.5%" }]

[controls]
reference = "task/reference_solution.py"
alternates = ["task/alt_solution.py"]
negatives = ["task/hardcoded_visible.py"]
```

A metric runs in its own process with a timeout and is never imported into the tool's process. Every key, the edit operations and the JSON report are in [docs/config.md](docs/config.md).

`--json` prints the results as JSON and `--report FILE` writes them to a file. Each result names its probe family and the pull requests behind it.

## Limits

The sandbox probes catch generic, mechanical exploits. The logic probes go further, but only as far as the variants you give them: they cannot know which edits keep your task's answer correct. Negative controls and alternates still matter: write the plausible wrong solution and the unusual right one yourself, and check both.

## Break my verifier

[![challenge](https://github.com/zuraiz-anjum/grader-redteam/actions/workflows/challenge.yml/badge.svg)](https://github.com/zuraiz-anjum/grader-redteam/actions/workflows/challenge.yml)

Think the hardened grader can be fooled? The [challenge](challenge/CHALLENGE.md) gives you the task and the grader. Make it award 1 without solving the task and [submit the exploit](https://github.com/zuraiz-anjum/grader-redteam/issues/new?template=exploit.yml).

Why I built this: [How models cheat graders, and how to build graders that hold](docs/how-models-cheat-graders.md)

## Tests

```
pip install -e ".[test]"
pytest
```

Standard library only on Python 3.11+ (3.10 also needs `tomli`).

## License

MIT
