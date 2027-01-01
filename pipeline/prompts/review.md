Review the change in this repository. It was written by another model, and if you find nothing serious, it merges with no
human looking at it. The automated checks already passed.

<request>
{{request}}
</request>

See the whole change with `git diff --cached {{base}}`. Read `AGENTS.md`, `docs/design.md` and the surrounding code.

{{focus}}

## Sort what you find

**serious** holds up the merge. Someone using the app the way people do would run into it, and it would matter:

- What was asked for is missing or doesn't work.
- They lose something they made, the app crashes or gets stuck, or it does the wrong thing.
- Something private leaves the device, or a secret is in the code.
- Files saved by an older version no longer load.
- Tests or checks were weakened, removed or bypassed.

You have to be able to say how they'd get there, step by step, in normal use. If it takes a file the app would never write,
or an Apple framework failing for no known reason, it's minor, however bad the result.

**minor** is everything else that's real: a missing test, a detail that doesn't match the design doc, something slightly
less sharp, clear or accessible than it should be, or a problem that takes unusual circumstances and does little harm.

**older** is for problems that were there before this change.

If you're not sure whether something is serious, ask whether you'd hold back a finished app for it. If not, it's minor.
Leave out style and taste, and things nobody can check here, such as how the real camera behaves.

These are already on the list for later, so don't mention them again:

<known>
{{known}}
</known>

You can't edit files. End with exactly one line in this form, as valid JSON on a single line:

VERDICT: {"summary": "What changed, in one to three plain sentences for the app's owner.", "serious": [], "minor": [], "older": []}

The summary describes the finished change to someone who hasn't seen any review rounds, so don't mention them. Each problem
is one plain string with the file, what goes wrong and when. For a serious one, include the steps that lead to it.
