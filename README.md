# apps

The shared parts of the small factory that makes [FreeDog's](https://github.com/FreeDog-Software) iOS apps, with GitHub
Actions and Copilot.

The apps have a few ideas in common: do one useful thing well, be free with no ads or subscriptions, need no server, and
be clear by default but deeply customizable for people who want that.

## How it works

1. An issue describes a feature or a bug.
2. The owner adds the `accepted` label. Nothing runs before that.
3. Copilot builds it on a Mac and runs the app's checks.
4. A second model from a different company reviews the change. Problems go back to be fixed, up to four rounds.
   Rare edge cases don't block it, and are listed on the issue instead.
5. It merges and closes the issue.
6. The owner decides when to release.

Each app builds one issue at a time. A few apps can build at once on one Mac, taking turns in the simulator.

## When something goes wrong

- **Every step has a time limit,** so a hung build can't sit there forever.
- **Breakdowns are retried,** up to three times: Copilot stopping with an error, GitHub not answering, a step running out
  of time. Each try carries on from the last one's work.
- **A watchdog on the Mac** checks every five minutes for builds that can't speak for themselves. It reruns ones that
  died, requeues ones stuck in GitHub's queue, and restarts the runner if that has died.
- **If that doesn't help, it tells the owner.** The issue gets the `needs-you` label and a comment that mentions them, so
  it reaches their email and phone. The menu bar app shows a Mac notification too.

A change the reviewer still won't accept after four rounds isn't a breakdown, so it goes straight to the owner. Accepting
an issue again always carries on from the saved work.

## What's here

| Path | Purpose |
|---|---|
| [`.github/workflows/build.yml`](.github/workflows/build.yml) | The workflow every app calls |
| [`pipeline/pipeline.py`](pipeline/pipeline.py) | The steps above |
| [`pipeline/prompts/`](pipeline/prompts) | What the models are told |
| [`pipeline/watchdog.py`](pipeline/watchdog.py) | Catches builds that died or never started |
| [`menubar/`](menubar) | A Mac menu bar icon that shows what the factory is doing |
| [`template/`](template) | The starter app each app repo begins as |

## Setting up a Mac

```sh
gh auth login --scopes admin:org     # as an owner of the organization
pipeline/connect-mac.sh              # up to three builds at once
menubar/install.sh                   # the menu bar icon
```

The Mac then builds for every private app in the organization. `pipeline/disconnect-mac.sh` undoes it. Public apps build
on GitHub's Macs instead, without any change.

## Adding an app

The private `factory` repo does this from an issue. By hand: copy `template/` into a new repo, fill in the placeholders in
`project.yml` and `README.md`, write `docs/design.md`, push it, then run `pipeline/setup-repo.sh owner/app`.

## Menu bar icon

```sh
menubar/install.sh            # install or update
menubar/install.sh --remove
```

It shows what needs the owner, what's building, waiting and finished lately, and how long the Mac has spent building. It
sends a notification when something needs the owner. Pausing it lets the current builds finish, then stops taking new
ones. Run times come from this Mac's own logs. The rest comes from GitHub through the `gh` command.

## Safety

- Only the owner's label starts a build. Text from other people is only read once the owner accepts the issue, and
  only the owner's comments are included.
- Private repos build on the owner's Mac. Public repos build on GitHub's, so strangers' pull requests never reach it.
- Copilot runs on the owner's seat, with a token that can only make Copilot requests.
- That token and the job's own are hidden from the agent's shell, and `git` and `gh` are signed out there. macOS also keeps the owner's
  saved `gh` login out of an app runner's reach. The agent still runs as the owner's user, so treat this as protection
  against accidents, not a wall.
- The pipeline can't change workflow files.
