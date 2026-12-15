# Building from this repository

Back to the [front page](../README.md).

## How it works

The converter recovers C# from your APK, applies the repairs in [port/patches](../port/patches), compiles the result for Windows, converts the game's asset bundles, and assembles them with a prebuilt player that contains no game code. More in [Architecture](ARCHITECTURE.md).

## Building

With Python 3 and a .NET runtime installed:

```
python recomp/bootstrap.py --cache tools
python recomp/convert.py <your APK> --data <footlong.base.hdog> --work work --out RETUBED ^
    --tools tools/tools.json --empty-player <the RETUBED player from a release>
RETUBED\RETUBED.cmd
```

Every stage checks its inputs by hash and can be re-run. A stage whose inputs did not change is skipped.

## What is where

| Folder | What it holds |
|---|---|
| `recomp/` | The converter, the release builder, the headset tool, and tests |
| `port/patches/` | The repairs to the recovered game code, listed in [port/REPAIRS.md](../port/REPAIRS.md) |
| `port/unity_test_kit/` | Our own PC-side code: OpenXR platform layer, RETUBED settings, and test probes |
| `_analysis/` | The compile gate and the reverse-engineering helpers the repairs cite |
| `docs/` | Guides, requirements, troubleshooting, architecture, contributing, and changelog |

## Contributing

See [Contributing](CONTRIBUTING.md). Changes are in the [Changelog](CHANGELOG.md).
