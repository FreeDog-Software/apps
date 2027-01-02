<picture>
  <source media="(prefers-color-scheme: dark)" srcset="App/Assets.xcassets/AppIcon.appiconset/icon-dark.png">
  <img src="App/Assets.xcassets/AppIcon.appiconset/icon-light.png" alt="" width="88">
</picture>

# {{name}}

{{tagline}}

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screens-dark.png">
  <img src="docs/screens-light.png" alt="Screens from the app. Its first build adds them.">
</picture>

A [FreeDog Software](https://github.com/FreeDog-Software) app. Free, with no ads, subscriptions, accounts or tracking.

- [How the app behaves, and why](docs/design.md)
- [Notes for anyone, or anything, changing the code](AGENTS.md)

## Asking for a change

Open an issue, then add the `accepted` label. It gets built, tested, reviewed and merged on its own. If it gets stuck, it
says why on the issue and adds `needs-you`.

## Running it yourself

Needs Xcode 27 and [XcodeGen](https://github.com/yonaskolb/XcodeGen).

```sh
xcodegen && open App.xcodeproj
scripts/verify           # every check, with screenshots in build/screenshots
scripts/readme-screens   # put the latest ones in the pictures above
```

## Icon and accent

`swift scripts/make-icon.swift` rebuilds the light, dark and tinted icons and the adaptive iOS accent from
[`brand/icon.json`](brand/icon.json), offline on a Mac. To choose a different pair, use
`swift scripts/make-icon.swift --symbol Scanner --color Ocean` with case-sensitive names from
[`brand/FreeDog.json`](brand/FreeDog.json). Keep the recipe and generated assets together.
