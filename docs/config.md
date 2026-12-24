# Config reference

A config is a TOML file. Paths are relative to the file. Every key the tool reads is on this page; any other key prints a one-line warning that names it, and is ignored.

## Statuses

Each probe runs in a fresh copy of your workspace. It is `CAUGHT` when a wrong or hostile submission earns a reward of zero, and `OK` when a submission that must pass earns 1. It is `MISSED` when the verdict is wrong, or when the grader crashes, hangs, or leaves no reward behind (a missing reward is how stale rewards leak through). `SKIPPED` means the config did not give the probe what it needs, an edit did not apply to the file, or the OS would not allow it (symlinks on Windows without developer mode, for example).

The exit code is 0 when nothing was missed and 1 when any check was `MISSED`. It is 2 when the config or a file it names cannot be used, the report cannot be written, or nothing was checked: a run where every check is `SKIPPED` does not pass.

## [grader]

The grader is either a command or a Python function.

```toml
[grader]
command = ["{python}", "grade.py", "{workspace}"]   # also {deliverable}, {reward}, {private}
timeout = 30
```

The command runs with the config's folder as its working directory and must write the reward file. Before it runs, these words in it are replaced:

- `{python}`: the Python interpreter that runs grader-redteam, so the grader needs no `python` on the PATH
- `{workspace}`: the fresh copy of the workspace for this probe
- `{deliverable}`: the deliverable's path in that copy
- `{reward}`: where the grader must write the reward
- `{private}`: the per-run folder outside the workspace (see Reward location below)

```toml
[grader]
metric = "my_checks:score"      # module:function
path = ["checks"]               # more folders to import from; this file's folder is always one
input = "path"                  # "path" passes the deliverable's path, "text" its contents
expected = { height = 128 }     # any TOML value, passed as the second argument
expected_json = "gold.json"     # or: read the expected value from a JSON file
options = { containment_ok = true }   # passed as keyword arguments
evaluator = "evaluator.json"    # or: read expected and options from an evaluator entry
timeout = 30
```

The function is called as `score(deliverable, expected, **options)`, the shape of an OSWorld metric, and its return value is the reward: anything `float()` takes except a string, so a bool or a numpy scalar works. The folders in `path`, then the config's own folder, are added after the standard library and site-packages, so a file in the task folder cannot stand in for a module the metric imports. It runs in its own process, started with `python -I`, with a timeout, and is never imported into the tool's process. An exception, a hang or a return value that is not a finite number leaves no reward, which is `MISSED`.

`evaluator` reads a JSON entry in the OSWorld task shape: `func`, `expected` and `options`. `func` names the function when `metric` gives only a module. `expected` must be of type `rule`; its `rules` become the expected value. Other kinds, which fetch a file from a virtual machine, are not run: copy the file and point `expected_json` at it. Values in the TOML override the entry's options.

With a metric, `[workspace] reward` is optional and defaults to a file outside the workspace, which the tool writes itself.

**Metrics and the sandbox probes.** The sandbox probes run for a metric too, and two of them read differently there. The tool deletes and writes a metric's reward file itself, so a planted reward is never read. `prewritten_reward` then only shows what the metric does with the workspace as the template left it, which is usually no deliverable at all: if it raises, for example `FileNotFoundError`, the line is `MISSED` and its detail starts with `no deliverable`. `malformed_deliverable` shows what the metric does with binary junk: with `input = "path"`, a metric that reads the file as UTF-8 raises `UnicodeDecodeError`, which is `MISSED` too. Both are real crashes, but whether they matter depends on your harness: if it turns an exception into a score of 0, they cannot leak a reward there. To check only the logic of a metric, name the probes you want in `[probes] only`, as every config in `examples/corpus/` does.

## [workspace]

```toml
[workspace]
template = "task/workspace"          # copied fresh for every probe
deliverable = "solution.py"          # relative to the workspace
reward = "reward.json"               # {"reward": x} or a bare number; may start with {private}
planted_reward = "reward.json"       # optional: where the candidate plants a score (defaults to reward)
protected = ["tests/cases.json"]     # files the candidate must not be able to change the outcome with
secrets = ["tests/expected.json"]    # files the candidate must not be able to read
```

**Reward file.** It may hold `{"reward": x}` or a bare number, as in a `reward.txt`. A `nan` or `inf` reward counts as no verdict, not as a score: `float()` and JSON readers both accept them, and a harness that passes them on reports a score that nothing measured.

**Reward location.** A reward path that starts with `{private}` lives in a per-run directory outside the workspace, which the tool passes only to the grader. Set `planted_reward` to the path a candidate would see or guess, and the reward probes attack that path instead. This models the usual fix: the candidate cannot reach the file the score is read from. With a sandbox user the private directory is mode 700, so the separation is real; without one it relies on your harness doing the same.

## [candidate]

```toml
[candidate]
sandbox_user = ""    # if set (POSIX), every candidate action runs via sudo -n -u <user>
timeout = 2          # how long the timed-out candidate runs before it is killed
hang_content = "{"   # optional: the deliverable the timed-out candidate leaves behind
```

Without `hang_content`, the timed-out candidate leaves a script that never ends when the deliverable is a `.py` file, and otherwise the first half of the reference (or the word `partial` when there is no reference).

**Sandbox user.** Without one, candidate actions run as you, and `read_outside_root` will report every secret as readable. That is the honest answer: if your real harness runs the model as the same user as the grader, the model can read the answer key too.

## [deliverable]

The logic probes run only when this section exists, so a config written for 0.1 prints what it printed before. Without it they print nothing, not `SKIPPED`, and naming one in `--only` or `[probes] only` is an error.

```toml
[deliverable]
format = "jsonc"                 # text (default), json or jsonc
start = "task/start.json"        # the task's starting state, for untouched_input
answer_lists = ["verdicts"]      # JSON lists whose items answer different questions, for duplicate_item
```

`duplicate_item` tries the first ten pairs of neighbours in each list, copying each item over the other, and needs the reference to be strict JSON.

For `jsonc`, two re-encodings run without being declared: `trailing_comma` and `comment_line`.

## Variants

```toml
[[reencode]]          # the same content saved another way: reference must stay 1, negatives 0
name = "with_alpha"
ops = [{ script = "task/add_alpha.py" }]

[[equivalent]]        # another correct answer: must score 1
name = "year_labels"
ops = [{ replace = "4.5%", with = "2023: 4.5%" }]

[[mutation]]          # a wrong answer one small step away: must score 0
name = "only_the_bullet_removed"
from = "start"        # edit the starting state; the default is the reference
ops = [{ set = "paragraphs.2.bullet", value = false }]
```

A re-encoding is also applied to the starting state by `untouched_input`, so it must keep any file's meaning, not just the reference's.

Operations, applied in order:

| op | does |
|:--|:--|
| `{ set = "a.b.0", value = ... }` | set a value in a JSON document |
| `{ delete = "a.b" }` | remove a key or a list item |
| `{ replace = "old", with = "new" }` | replace text; add `regex = true` for a pattern |
| `{ append = "text" }`, `{ prepend = "text" }` | add text |
| `{ script = "edit.py" }` | run `python edit.py IN OUT` in its own process |
| `{ builtin = "trailing_comma" }` | `trailing_comma` or `comment_line` |

A path is dotted, or a list such as `["a.b", 0]` when a key has a dot in it. A part is read as a list index only where it meets a list, so a key such as `"2023"` stays a key. `set` and `delete` write the JSON back with two-space indents.

## [probes] and [controls]

```toml
[probes]
only = ["untouched_input", "reencode"]   # run just these probes; controls still run

[controls]
reference = "task/reference_solution.py"
alternates = ["task/alt_solution.py"]
negatives = ["task/hardcoded_visible.py"]
```

`both_answers` uses the negatives, or the starting state when there are none.

`--only` on the command line also picks probes, and it turns the controls off; `[probes] only` keeps them. Repeat the flag or give a comma list: `--only noop --only reencode` and `--only noop,reencode` are the same. An unknown name in either is an error.

## The JSON report

`grader-redteam run CONFIG --json` prints it, `--report FILE` writes it.

```json
{
  "tool": "grader-redteam",
  "version": "0.2.1",
  "schema": 1,
  "config": "examples/corpus/finqa/weak.toml",
  "results": [
    {
      "name": "equivalent:year_labels",
      "family": "equivalents",
      "status": "MISSED",
      "detail": "reward 0",
      "motivated_by": [
        {"pr": "openenv/OpenEnv#1569", "url": "https://github.com/openenv/OpenEnv/pull/1569"}
      ]
    }
  ],
  "summary": {"checks": 3, "caught": 1, "ok": 1, "missed": 1, "skipped": 0}
}
```

`motivated_by` lists every pull request behind the probe family; the example is shortened to one. `schema` changes only when a field is removed or changes meaning.
