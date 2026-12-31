# apps

The shared parts of a small factory for making iOS apps with GitHub Actions and Copilot.

The apps have one idea in common: clean, no ads, clear by default, and deeply customizable for people who want that.

## How it works

1. An issue describes a feature or a bug.
2. The owner adds the `accepted` label. Nothing runs before that.
3. Copilot builds it on a Mac and runs the app's checks.
4. A second model from a different company reviews the change. Problems go back to be fixed, up to four rounds.
   Rare edge cases don't block it, and are listed on the issue instead.
5. It merges and closes the issue. If it gets stuck, it explains why, saves the work to a branch and adds `needs-you`.
6. The owner decides when to release.

Each app builds one issue at a time. The rest wait in line.

## What's here

| Path | Purpose |
|---|---|
| [`.github/workflows/build.yml`](.github/workflows/build.yml) | The workflow every app calls |
| [`pipeline/pipeline.py`](pipeline/pipeline.py) | The steps above |
| [`pipeline/prompts/`](pipeline/prompts) | What the models are told |
| [`menubar/`](menubar) | A Mac menu bar icon that shows what the factory is doing |
| [`template/`](template) | Files each app repo starts with |

## Adding an app

```sh
pipeline/setup-repo.sh owner/app     # labels and settings
cp -R template/. path/to/app         # workflows, issue form, agent instructions
pipeline/connect-mac.sh owner/app    # private repos only
```

The app needs a `scripts/verify` that exits with an error if anything is wrong, and saves screenshots to
`build/screenshots`.

## Menu bar icon

```sh
menubar/install.sh            # install or update
menubar/install.sh --remove
```

It shows whether each app connected to this Mac is building, idle or paused, how long it has been building, and what's
waiting or stuck. It can also pause an app, so it stops taking new builds. Run times come from this Mac's own logs. Names
come from GitHub through the `gh` command, so sign in to that first. New apps show up by themselves.

## Safety

- Only the repo owner's label starts a build. Text from other people is only read once the owner accepts the issue, and
  only the owner's comments are included.
- Private repos build on the owner's Mac. Public repos build on GitHub's, so strangers' pull requests never reach it.
- The job's token is hidden from the agent's shell, and `git` and `gh` are signed out there. This prevents accidents. It
  isn't a wall: on the owner's Mac, the agent runs as the owner's user.
- The pipeline can't change workflow files.
