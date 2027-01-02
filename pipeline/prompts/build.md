Build what this request asks for, in this repository.

<request>
{{request}}
</request>

{{earlier_work}}
Read `AGENTS.md` first, then `docs/design.md`, then the code you're about to change.

- Do the whole request and nothing else. Where it leaves a choice open, pick what fits the design doc best.
- If `brand/icon.json` is present, keep its task symbol, field color and native accent unless asked to change them.
  Follow the FreeDog design rules in `AGENTS.md` when replacing the starter screen.
- Put rules and logic where they can be tested without the interface. Add tests for new behaviour.
- If behaviour changes, update `docs/design.md` to match.
- Run `scripts/verify` and fix what it reports. If the change is visible, look at the screenshots in `build/screenshots`.
- If there's a `UITests/ReadmeScreens.swift`, keep it and the README showing the app's main features, as `AGENTS.md` says.
  Run `scripts/readme-screens` after the checks, and look at the pictures it puts in `docs`.
- Don't weaken or delete tests, or edit `scripts/verify`, to make checks pass.
- Don't edit anything under `.github/workflows`. Don't commit or push. Leave your changes in the working tree.

Then read your own change once, as a strict reviewer would: what happens when something fails, when it's done twice, or
when the input is odd? If one case goes wrong, look for the others like it, and fix what they have in common.

There are two cases where you change nothing, and end with one line that says why:

- `ALREADY DONE: ...` if the app already does all of this.
- `QUESTION: ...` if you can't go on without a decision only the owner can make. This stops everything until they answer,
  so only use it when guessing wrong would do harm. Otherwise pick the sensible option and carry on.
