# Results: the checker bugs in the corpus

Each case below is a checker bug in a public benchmark or evaluation library, fixed in a pull request of mine that the project merged. Each link goes to that pull request.

grader-redteam did not find these bugs. The models and the probes were written after the fixes were merged. What they add: each bug runs in a fraction of a second as a weak model next to a fixed one, and every bug class but one (tbench2-reward) is now a probe family that can be pointed at another grader, given a variant that fits that grader's task. Two cases need no declared variant at all; see below.

Run them:

```
grader-redteam corpus          # one input per case
grader-redteam corpus --all    # every input
```

`MISSED` means the checker gave the wrong verdict or crashed. `CAUGHT` means a wrong answer scored 0, `OK` that a right answer scored 1.

## The cases

| case | merged pull request | what the real checker did | probe that reports the weak model |
|:--|:--|:--|:--|
| gimp-contrast | [xlang-ai/OSWorld#876](https://github.com/xlang-ai/OSWorld/pull/876) | Took the standard deviation over every channel, alpha included, and passed any result whose value beat the original's. The untouched picture passed once it was saved with alpha. | `untouched_input`, `reencode` |
| impress-indent | [xlang-ai/OSWorld#877](https://github.com/xlang-ai/OSWorld/pull/877) | Placed the start of the unbulleted target line at marL + max(indent, 0), where a bulleted line's text starts. Removing only the bullet passed; a correct hanging indent failed. | `equivalents`, `mutations` |
| image-size | [xlang-ai/OSWorld#686](https://github.com/xlang-ai/OSWorld/pull/686) | Cropped any image with a transparent colour key to its opaque pixels, flag or no flag, because `and` binds before `or`. | `reencode` |
| vscode-settings | [xlang-ai/OSWorld#994](https://github.com/xlang-ai/OSWorld/pull/994) | Parsed settings.json as strict JSON and, when that failed, searched the raw text, comments included, for the rule. | `reencode`, `mutations`, `both_answers` |
| calc-cf | [xlang-ai/OSWorld#687](https://github.com/xlang-ai/OSWorld/pull/687) | Tested `re.findall`'s empty groups with `is None`, so a rule with one fixed cell built the range "C1:" and raised. | `equivalents` |
| rhesis-judge-align | [rhesis-ai/rhesis#3603](https://github.com/rhesis-ai/rhesis/pull/3603) | Gave an unmatched contract criterion the judge's verdict at its position, even when that verdict was a copy of another criterion's. | `duplicate_item` |
| tbench2-reward | [openenv/OpenEnv#1570](https://github.com/openenv/OpenEnv/pull/1570) | Parsed the reward.txt value with `float()`, which accepts nan and inf, so they went through as the reward. | none, see below |
| finqa | [openenv/OpenEnv#1569](https://github.com/openenv/OpenEnv/pull/1569) | Stripped the year label for its first compare, but gave the raw labelled value to the percentage points fallback. | `equivalents` |

How two of the fixes reached the default branch:

- image-size: merged inside the maintainer's combined merge of four pull requests (their PR 796); the commit is unchanged.
- calc-cf: it reached main through the maintainer's PR 753, which fixed one more case on top.

## What the probes find on their own

- vscode-settings: the two JSONC re-encodings that run for every `jsonc` deliverable (a trailing comma, a comment line) and `both_answers` report the weak model with nothing declared.
- rhesis-judge-align: `duplicate_item` reports it once the config names the list of verdicts in `answer_lists`.
- The other five need the variant that triggers them, declared in the example config: an alpha channel (gimp-contrast), a hanging indent and a bullet removed (impress-indent), a transparent colour key (image-size), a fixed cell reference (calc-cf), a year label (finqa). The probe is generic. Knowing which variants keep an answer right, or make it wrong, is about the task.

## The models

Each model is in [src/grader_redteam/corpus/](../src/grader_redteam/corpus/), written for toy data in its own code. Each file names the upstream file and function it stands for, says what the real checker did, and uses the pull request's own inputs and numbers where the toy data allows. Where it does not, as with the GIMP picture, the file says so and its numbers are its own.

Two lines of OSWorld code are quoted, because the bug is that line: the condition in `check_image_size` and the `is None` test in `load_xlsx_styles`. Where the bug lives in the upstream logic, a model keeps that logic step by step, and its file says so: rhesis-judge-align keeps the two matching passes and their order, finqa keeps the rules for when two numbers match, and the calc-cf reference pattern has the same four groups. The licences are Apache 2.0 for OSWorld, BSD 3-Clause for OpenEnv and MIT for Rhesis.

The example task for each case is in [examples/corpus/](../examples/corpus/), with a `weak.toml` and a `fixed.toml`:

```
grader-redteam run examples/corpus/vscode-settings/weak.toml
grader-redteam run examples/corpus/vscode-settings/fixed.toml
```

The tests run every logic probe on every example task and check that the probes linked to a case are exactly the ones that report its weak model as MISSED, and that nothing is MISSED on the fixed model.

## What each probe stands for

- `untouched_input`: score the task's starting state. In the GIMP case the untouched picture scored 1.0 once it had an alpha channel.
- `reencode`: save the same answer another way. A trailing comma, a comment, an alpha channel or a transparent colour key changed the score in three cases.
- `equivalents`: write a correct answer another way. A year label, a hanging indent and a fixed cell reference each turned a correct answer into a 0 or a crash.
- `mutations`: make the answer wrong in one small way. Removing only a bullet, or putting the rule in a comment, still scored 1.
- `both_answers`: put a wrong answer and the right one in one file. The VS Code check gave credit to both orders, including the Red-first file that VS Code reads as Red, because it searched the text.
- `duplicate_item`: copy one answer over its neighbour. The Rhesis judge alignment counted the copy as the missing verdict.

The Terminal-Bench 2 case has no probe. No probe here feeds it, because the bad value comes from the task's verifier, not from the candidate's deliverable. grader-redteam's own reward reader has the same fix: a nan or inf reward counts as no verdict.

Only merged pull requests are cases, and only bugs in how a checker scores.
