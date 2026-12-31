Review the staged change in this repository. It was written by another model, and if you approve it, it merges with no
human looking at it. The automated checks already passed.

<request>
{{request}}
</request>

See the change with `git diff --cached {{base}}`. Read `AGENTS.md`, `docs/design.md` and the surrounding code.

Already raised in earlier rounds, and meant to be fixed now:

<earlier>
{{earlier}}
</earlier>

Check those first. Then look over the whole change and list every problem you find, not only the first: each round
costs a full rebuild.

Reject it only for problems this change causes that someone could plausibly run into:

- It doesn't do what was asked, or does something that wasn't asked.
- A real bug: wrong results, lost data, crashes, or saved files from older versions that no longer load.
- Tests or checks were weakened, removed or bypassed, or new behaviour has no test.
- Something private leaves the device, or a secret is in the code.
- It breaks a rule in `AGENTS.md`, or `docs/design.md` no longer matches the app.

Always reject for lost data, a privacy leak, or anything the request asked for that's missing. Put rarer edge cases, and
problems that were there before this change, in "notes": the owner sees them, but they don't block it. Leave out style and
taste. You can't edit files.

End with exactly one line in this form, as valid JSON on a single line:

VERDICT: {"approve": true, "summary": "What changed, in one to three plain sentences for the app's owner.", "findings": [], "notes": []}

The summary describes the finished change to someone who hasn't seen any review rounds, so don't mention them.
If you reject, set "approve" to false. Each finding or note is one plain string with the file, what goes wrong and when.
