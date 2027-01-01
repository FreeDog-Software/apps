You're finishing work on this request. The changes so far are already here: `git diff origin/{{main}}`.

<request>
{{request}}
</request>

{{takeover}}
This needs fixing now:

<problem>
{{problem}}
</problem>

Earlier rounds found these, and they were meant to be fixed:

<history>
{{history}}
</history>

Read `AGENTS.md`. For each problem, find the cause before changing anything. If it's the same kind of mistake as an earlier
one, fixing one example at a time isn't working. Fix what they have in common, even if that means doing part of this another
way, and test the whole family of cases instead of only the ones listed.

Fix the serious ones and the small ones, and keep it to that: every extra change is something new to get wrong.

Run `scripts/verify` before you finish. If a check only fails some of the time, make it reliable. Don't weaken or delete
tests, or edit `scripts/verify`, to make checks pass. Don't edit anything under `.github/workflows`. Don't commit or push.

End by saying what you did about each problem, in a line each. The reviewer reads that. If you think a point is wrong, leave
the code as it is and say why.
