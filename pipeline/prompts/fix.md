You're finishing work on this request. Your earlier changes are in the working tree (`git diff HEAD`).

<request>
{{request}}
</request>

They aren't ready yet:

<problem>
{{problem}}
</problem>

Read `AGENTS.md`, find the cause of each problem and fix it. If a reviewer's point is wrong, leave the code as it is and
add a short code comment only if the reason isn't obvious.

Run `scripts/verify` before you finish. Don't weaken or delete tests, or edit `scripts/verify`, to make checks pass.
Don't edit anything under `.github/workflows`. Don't commit or push.
