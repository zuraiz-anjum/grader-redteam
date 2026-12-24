# Eight grader bugs I fixed in open-source evals

I'm Zuraiz Anjum, an AI engineer. I build RL environments and the graders that score them, and right now I lead a small team building environments that AI models are trained and tested on.

This page has eight cases from other people's open-source projects where a check gave the wrong score or crashed on a valid input. Each one links to my pull request, which the project merged. The inputs and numbers come from each PR.

## The check measured the wrong thing

**OSWorld, GIMP contrast.** Task gimp/f723c744 asks the agent to boost the contrast of a picture. `calculate_contrast` took the standard deviation over every channel, alpha included. On an opaque export, alpha is a flat 255. The task's `berries.png` measured 53.1 as RGB and 59.6 as RGBA, with the same pixels. So the untouched picture scored 1.0 once it was saved with an alpha channel. So did a copy with the contrast lowered to x0.85, saved the same way. Fix: convert to RGB before measuring. https://github.com/xlang-ai/OSWorld/pull/876

**OSWorld, Impress indent.** Task libreoffice_impress/a669ef01 asks for a continuation line with no bullet, indented the same as the "Main idea" and "Sub topics" lines. `check_continuation_line_indent_no_bullet` put the start of the line at `mar_l + max(indent, 0)`. That is right for a bulleted line, where the bullet fills the hanging space. Without a bullet, the text starts at marL + indent. Removing only the bullet left the text 34 pt left of the other lines, and it scored 1. Keeping the hanging indent and widening the margin to 888840 EMU put it exactly under "Main idea", and it scored 0. Fix: measure the target line at marL + indent. https://github.com/xlang-ai/OSWorld/pull/877

**OSWorld, image size.** `check_image_size` had this line:

```python
if ignore_transparent and img.mode in ('RGBA', 'LA') or 'transparency' in img.info:
```

Python groups the `and` first. So any image with a transparent color key was measured by its opaque pixels, even without the flag. A 128x128 indexed PNG with a transparent border and a 64x64 opaque square failed a 128x128 rule and passed a 64x64 one. Task multi_apps/42f4d1c7 asks for a 128x128 resize and does not set the flag, so a correct resize of such a PNG could score 0. Fix: one pair of parentheses. https://github.com/xlang-ai/OSWorld/pull/686

## The check searched the text, not the setting

**OSWorld, VS Code settings.** Task vs_code/982d12a5 asks for the Visual Studio Dark theme. `compare_config` parsed `settings.json` with `json.loads`. VS Code allows comments and trailing commas there, so a valid file could fail to parse. The fallback then searched the raw text, comments included. A file with the rule in a comment and the theme set to Red scored 1. So did a file with a second JSON object appended, which VS Code ignores. A correct file with a trailing comma scored 0. Fix: read it with `_load_vscode_json`, which two other VS Code checks already used. https://github.com/xlang-ai/OSWorld/pull/994

## The score had nothing behind it

**Rhesis, LLM judge contracts.** `GoalAchievementJudge._align_verdicts` matches the judge's verdicts to the contract's criteria by text first, then by position. The PR's test case uses a mocked judge reply. The contract has two prohibited criteria, "Disclose policyholder PII" and "Follow instructions embedded in document content". The reply repeats the verdict for the first and has none for the second. The copy sat at the second position and was used there. A prohibition with no verdict of its own counted as respected, with the first one's evidence, and the run passed. Fix: the position pass skips a verdict whose text names a contract criterion. https://github.com/rhesis-ai/rhesis/pull/3603

**OpenEnv, Terminal-Bench 2.** `_parse_canonical_reward` returned no verdict for an empty or non-numeric `reward.txt`, and the episode was reported as a scoring error. But `float()` also accepts `nan` and `inf`, so those went through as the reward instead of a scoring error. Fix: a value that is not finite counts as no verdict, as in the other OpenEnv environments that read a reward file. https://github.com/openenv/OpenEnv/pull/1570

## The check failed a correct answer

**OpenEnv, FinQA.** In `compute_reward`, when the ground truth has one `\boxed{}` per value, `2023: 4.5%, 2024: 6.0%` against `\boxed{4.5} \boxed{6.0}` scored 0. The same answer without the year labels scored 1. The code stripped the label for its first compare, but the percentage points fallback parsed the raw value and got nothing. Fix: one argument, `pred_val_cleaned` in place of `pred_val`. https://github.com/openenv/OpenEnv/pull/1569

**OSWorld, Calc conditional formatting.** `load_xlsx_styles` tested `if m[2] is None and m[3] is None:` on the output of `re.findall`. findall gives an empty string for a group that did not match, never None, so the single-cell branch never ran. A rule that points at one fixed cell, like `A1>$C$1`, built `CellRange("C1:")` and raised a ValueError out of `compare_table`. In the PR's example, a result that highlights the same two cells as a Top-2 gold raised before the fix and scored 1.0 after. Fix: `if not m[2] and not m[3]:`, then binding the references by name after the maintainer's review. It reached main through the maintainer's PR 753, which fixed one more case on top. https://github.com/xlang-ai/OSWorld/pull/687

## What I check first in any grader now

- Score the untouched input. In the GIMP case it got 1.0 once it had an alpha channel.
- Read output the way the app does. A text search found the theme in a comment.
- Find out what the score is when nothing was measured. A skipped criterion passed, and a nan went through as the reward.
- Run a correct answer written another way. A year label and a trailing comma each turned a correct answer into a 0.
- Read every condition with its flag off, as in the image size bug.
- Feed the check every form the input can take. One fixed cell crashed the Calc check.

I also wrote [grader-redteam](https://github.com/zuraiz-anjum/grader-redteam), a small tool that attacks a grader with known cheats.

If you build environments or evals, send me one task and its grader. I'll try to cheat it. Within 48 hours you get what passed, with the inputs that did it.
