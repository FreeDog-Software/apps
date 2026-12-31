# {{name}}

{{tagline}}

Free, with no ads, subscriptions, accounts or tracking. The name is a placeholder.

- [How the app behaves, and why](docs/design.md)
- [Notes for anyone, or anything, changing the code](AGENTS.md)

## Asking for a change

Open an issue, then add the `accepted` label. It gets built, tested, reviewed and merged on its own. If it gets stuck, it
says why on the issue and adds `needs-you`.

## Running it yourself

Needs Xcode 27 and [XcodeGen](https://github.com/yonaskolb/XcodeGen).

```sh
xcodegen && open App.xcodeproj
scripts/verify   # every check, with screenshots in build/screenshots
```
