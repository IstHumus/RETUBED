# Contributing

Thank you for helping. Two rules come before everything else:

1. **Never add game files or recovered game source to this repository**, not even a few lines in an issue, a test, or a
   commit message: no code from the decompiler's output, no extracted assets, no logs that quote them, no keys. You work
   on your own recovered tree locally; only your repair script comes here. The scanner (`recomp/export/scan_public.py`)
   runs on every change and fails on recovered source, binaries, keys, personal data, and local paths.
2. **Restore what the machine code does.** The goal is the Quest game's behavior, bugs included. A repair that changes
   behavior on purpose is a separate, labeled decision (`PORT`), and anything the player can see must either match
   the Quest build or be an opt-in setting on the "Recomp" pages.

## How the code is made

The converter recovers the game's C# from the player's APK with the decompiler, then runs `sanitize.py` and every
repair in `port/patches/` in number order. Your local tree (`port/src` after `apply_all.py`, or a converter work folder)
is the result. It is generated: never edit it by hand without writing a repair.

## Writing a repair (`port/patches/NNN_Name.py`)

Read two or three recent repairs first. A repair is a small Python script that edits the tree through
`port/patches/_lib.py` (`read`, `write`, `replace_method`, `remove_type`, `relift`, `SRC`). It must:

- **Say what the code does and give the evidence** in its docstring: the function address, the instructions or
  constants that decide it. Mark runtime-relevant repairs `RUNTIME`, port changes `PORT`.
- **Fail loudly** (`raise SystemExit`) when the text it expects is not there exactly once, and be safe to run twice.
- **Tag every changed line** `// REPAIRED (port/REPAIRS.md #NNN)`.
- **Exit quietly** when its assembly is not in the tree.
- **Be as small as the repair**: change the lines that are wrong; do not paste whole methods when a few lines do.
- **Do not quote the recovered code you look for**: locate it with an anchor (`_lib.anchor('A1:...')` and
  `_lib.resolve(s, anchor)`: the text is named by hashes of its lines, and resolved from the player's own tree). See
  `port/patches/ANCHORS.md` for the format, the conversion tool, and how to print the anchored text from your local tree.
- **Carry no game data.** Text tables, resource bytes, settings values, or asset names the repair needs are read from
  the player's own files at convert time (see the derive helpers under `recomp/`), not pasted into the repair.
- Add one row to `port/REPAIRS.md`: number, what was wrong, the fix, whether it matters at run time.

Never guess. A body you write must be read from the machine code, or from a public reference source that you have
shown matches the game build (as was done for Odin Serializer, Markdig, and LoopScrollRect). If you cannot establish what
the code does, leave the gap and say so.

## Checking a repair

- Run it on a scratch copy of your tree: `PORT_SRC=<scratch tree> python port/patches/NNN_Name.py`.
- Compile: the compile gate (`_analysis/compile_gate/ugate.py`, or the converter's compile stage) must report 0 errors
  for the assemblies you touched.
- Behavior: write a **probe** where you can, a small C# test in `port/unity_test_kit/Assets/PortTest/Game/` that the
  player runs with a `-porttest-*` flag and that logs a clear pass / fail line. Its oracle must be independent of the
  code under test (for example values read from the Quest build, or a reference implementation), not the repaired
  method itself.
- Say what you could not verify. "Not verified" is a fine answer; a confident guess is not.

## Tools that help

`_analysis/tools/` has the helpers the repairs cite: `dtfind.py` / `dtdis.py` (find and disassemble a function),
`callers.py`, `litxref.py` (who loads a string literal), `relocs.py`, `gap_inventory.py` (what is still unrecovered),
`lostassign.py` (a common silent defect). Each has a usage docstring. `port/AGENT_BRIEF.md` has the method in more detail,
including the IL2CPP facts you will meet and the silent defects to look for in every method you touch.

## Pull requests

Contributions are accepted under the project's MIT license (`LICENSE`). Code taken from a third-party project must
come with its license and be listed in `NOTICE.md`; code under a license that does not allow redistribution
(for example the SDK's license agreement) cannot be added.

- One repair (or one closely related group) per pull request, with the evidence in the docstring and the REPAIRS row.
- Do not attach logs that contain game text or your user name or paths; the scanner rejects them anyway.
- Use a neutral identity in commits if you prefer; the project does not need your real name.
