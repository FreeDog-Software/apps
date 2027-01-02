<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/FreeDog-Software/.github/main/profile/FreeDog-Software-dark.png">
  <img src="https://raw.githubusercontent.com/FreeDog-Software/.github/main/profile/FreeDog-Software.png" width="340" alt="FreeDog Software">
</picture>

# iOS app starter and build tools

[FreeDog](https://github.com/FreeDog-Software) makes small apps for iPhone and iPad. Each does one useful thing well,
with no ads, subscriptions or server. The main action is clear from the start, with more control in Settings.

The white Bichon looks up at the one thing each app does. The [starter](template) keeps the same crop, gives each app
its own symbol and field color, and brings that color into iOS as an adaptive accent.
See the [brand guide](https://github.com/FreeDog-Software/.github) and [interface guidelines](template/AGENTS.md#freedog-design).

## How it works

1. An issue describes a feature or a bug.
2. The owner adds the `accepted` label. Nothing runs before that.
3. Copilot builds it on a Mac and runs the app's checks.
4. A second model from a different company reviews the change, and problems go back to be fixed. A few rounds of this is
   normal.
5. The screenshots in the app's README are updated, and it merges and closes the issue.
6. The owner decides when to release.

Each app builds one issue at a time. A few apps can build at once on one Mac, taking turns in the simulator.

## What happens without the owner

Ordinary trouble is the factory's job, not the owner's:

- **Only serious problems hold up a merge:** something asked for is missing, or people would lose things, get stuck or see
  something wrong. Small ones get one round of fixing. What's left goes on the app's `polish` issue, which waits until
  the owner feels like accepting it.
- **Going in circles:** the builder sees what every round found, so it can fix a cause instead of one example at a time.
  Every four rounds the two models swap jobs, which brings fresh eyes.
- **The app changed in the meantime:** the builder fits the two together.
- **Breakdowns:** work is saved after every step. Each step has a time limit, and is tried again a few times. If that
  doesn't help, the job ends, and a watchdog on the Mac runs it again after longer and longer waits, for most of a day. It
  also catches builds that died with the Mac or got stuck in GitHub's queue.

One comment on the issue shows how it's going. It's edited as things happen instead of sending an email each time.

The issue gets `needs-you`, with a mention and a Mac notification, only when:

- there's a decision only the owner can make,
- something serious is left after 12 rounds with both models,
- the factory kept breaking down for most of a day, or
- the Copilot token needs renewing.

Accepting it again carries on from the saved work.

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

The private `factory` repo does this from an issue. By hand, copy the contents of `template/` into a new repo and fill
in the placeholders in `project.yml` and `README.md`. `{{name}}` is the full name, such as FreeDog PDF Scanner, and
`{{label}}` is the Home Screen label, such as PDF Scanner. In `docs/design.md`, record the app's job, one symbol for
that job and a field color that distinguishes it from its siblings. Use the exact names in
[`brand/FreeDog.json`](template/brand/FreeDog.json) (32 symbols, 12 colors).

From the new project root on a Mac, choose the app's pair instead of shipping the starter's Check / Clover example:

```sh
swift scripts/make-icon.swift --symbol Scanner --color Ocean
swift scripts/make-icon.swift   # regenerate from brand/icon.json
```

Commit the recipe, all three icon appearances and `AccentColor` with the app. Push the repo, then run
`pipeline/setup-repo.sh owner/app` from this checkout.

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
- That token and the job's own are hidden from the agent's shell, and `git` and `gh` are signed out there. macOS also
  keeps the owner's saved `gh` login out of an app runner's reach. The agent still runs as the owner's user, so treat this
  as protection against accidents, not a wall.
- The pipeline can't change workflow files.
