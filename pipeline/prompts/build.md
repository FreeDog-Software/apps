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
- Don't weaken or delete tests, or edit `scripts/verify`, to make checks pass.
- Don't edit anything under `.github/workflows`. Don't commit or push. Leave your changes in the working tree.
