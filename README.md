# apps

The shared parts of a small factory for making iOS apps with GitHub Actions and Copilot.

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

Each app builds one issue at a time. Several apps can build at once, taking turns in the simulator.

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

## Adding an app

1. Copy `template/` into a new repo, and fill in the placeholders in `project.yml` and `README.md`: `{{name}}`,
   `{{tagline}}` and `{{bundle}}`. Write `docs/design.md`.
2. Push it, then run:

```sh
pipeline/setup-repo.sh owner/app                 # labels and settings
pipeline/connect-mac.sh owner/app                # private repos only
gh repo edit owner/app --add-topic ios-factory   # so the watchdog finds it
```

To make an app public or retire it, run `pipeline/disconnect-mac.sh owner/app` first. A public app builds on GitHub's Macs
instead, without any other change.

## Menu bar icon

```sh
menubar/install.sh            # install or update
menubar/install.sh --remove
```

It shows what each app connected to this Mac is doing, what's waiting or stuck, and how long the Mac has spent building.
It sends a notification when something needs the owner, and can pause an app so it stops taking new builds. Run times come
from this Mac's own logs. Names come from GitHub through the `gh` command, so sign in to that first. New apps show up by
themselves.

## Safety

- Only the repo owner's label starts a build. Text from other people is only read once the owner accepts the issue, and
  only the owner's comments are included.
- Private repos build on the owner's Mac. Public repos build on GitHub's, so strangers' pull requests never reach it.
- The job's token is hidden from the agent's shell, and `git` and `gh` are signed out there. macOS also keeps the owner's
  saved `gh` login out of an app runner's reach. The agent still runs as the owner's user, so treat this as protection
  against accidents, not a wall.
- The pipeline can't change workflow files.
