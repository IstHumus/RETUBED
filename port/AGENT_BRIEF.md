# Work-package brief (read this first)

You are doing one work package of the H3VR2 PCVR port. The lead integrates, builds, and runs the player. You produce
patches plus evidence. This file is the method every package shares; your prompt has the package itself.

## The project in five lines

- H3VR2 is a Quest game (Unity 6000.3.3f1, IL2CPP, ARM64, build v200584). We port it to PC by rebuilding its C#.
- The decompiler ("Rewind") gives C# with gaps. Gaps are calls to `__Rewind.Opaque / Effect / Reference`, which
  throw at run time, and silent defects that carry no marker at all.
- `port/src` is the recovered source. It is produced only by the pipeline: Rewind source, then
  `_analysis/compile_gate/sanitize.py`, then the patches `port/patches/NNN_*.py` in number order.
- The game's machine code (`libil2cpp.so`) is the ground truth. The goal is behavior identical to the Quest build.
- `port/REPAIRS.md` records every patch. `HANDOFF.md` and `FEASIBILITY.md` are background; do not edit them.

## Hard rules

1. **Do not edit shared files.** That means `port/src`, `port/patches`, `port/REPAIRS.md`, `port/unity_test_kit`,
   `_analysis/compile_gate`, `_analysis/tools`, `unity/`. Read them freely. If you need a change to one, say so in
   your report.
2. **Work only in your package folder**, `_analysis/work/<package>/`:
   - `tree/` your scratch source tree (a copy; see below);
   - `patches/` your patch files, numbered from the range in your prompt;
   - `kit/` any player test you write (a `.cs` file in the style of `port/unity_test_kit/Assets/PortTest/Game/`);
   - your report goes in your final message, not in a file.
3. **Do not run Unity or the player**, and do not start `apply_all.py`. Only the lead does. The compile gate is yours
   to use (below).
4. **Do not commit, push, install packages (`pip install` is blocked), or download anything** unless your prompt says
   so. Never print or write the audio-engine bank key (`PORTTEST_AUDIO_KEY`).
5. **Never guess.** A body you write must be read from the machine code, or from a reference source that you have
   shown matches the game build. If you cannot establish what the code does, leave the gap and report it.
6. **Do not delegate.** Do the work yourself; do not start further agents.

## Shell quirks on this machine

- Every Bash call ends with exit code 1 and a `/tmp` / `cwd` warning. Ignore the exit code; read the output.
- Bash heredocs collapse `\\` to `\`. Write any file that contains backslashes (regexes, C# string literals) with the
  Write or Edit tool, never with a heredoc.
- Python's text-mode `open(..., 'w')` converts line endings. Open with `newline=''` when rewriting an existing file.
- Use absolute paths for `PORT_SRC` (the repository root is what `git rev-parse --show-toplevel` prints).

## Your scratch tree

For game code, copy the assemblies you need from `port/src` into `_analysis/work/<package>/tree/` (copy all of
`port/src` if in doubt; it is 18 MB). For a third-party assembly recovered from scratch, decompile and replay it:

```
cd _analysis/rewind/current
./rewind.exe decompile "<repo>/v200584/com.rustltd.h3vr2.apk" -o "<repo>/_analysis/work/<package>/rewind" --csharp 9 --assembly <Name> [--assembly <Name2>]
cd <repo>
python _analysis/tools/subtree_pipeline.py _analysis/work/<package>/tree --only-src --src _analysis/work/<package>/rewind/src --keep-going
```

Never decompile the whole game (it needs more than 86 GB). `--keep-going` is expected to list studio patches that
do not apply to a third-party-only tree.

## Patches

A patch is a small Python file that edits the tree through `port/patches/_lib.py` (`read`, `write`,
`replace_method`, `remove_type`, `SRC`). Read two or three recent ones first: `port/patches/139_*.py`, `143_*.py`,
`130_*.py`, `136_*.py`. Requirements:

- A docstring that says what the code does and gives the evidence (function VA, the instructions or constants that
  decide it). Mark runtime-relevant patches `RUNTIME`.
- It fails loudly (`raise SystemExit`) if the text it expects is not there exactly once, and it is safe to run twice.
- It tags each changed line `// REPAIRED (port/REPAIRS.md #NNN)`.
- It exits quietly when its assembly is not in the tree.

Run yours against your scratch tree:

```
PYTHONPATH="<repo>/port/patches" PORT_SRC="<repo>/_analysis/work/<package>/tree" python _analysis/work/<package>/patches/NNN_name.py
```

## Compile gate

```
PORT_SRC="<repo>/_analysis/work/<package>/tree" python _analysis/compile_gate/ugate.py work_<package> [--only <Assembly>]
```

- Logs go to `_analysis/compile_gate/work_<package>/<Assembly>.log`. Always use your own tag.
- A tree that lacks an assembly compiles against Rewind's DLL for it, so a partial tree is fine.
- For a new third-party assembly add `UGATE_THIRD_PARTY=Asm1,Asm2` (dependency order) to the environment.
- Your package is not done until the assemblies you touched gate at 0 errors.

## Reading the machine code

All in `_analysis/tools/` (each has a usage docstring):

- `dtfind.py <regex>`: function addresses by `Class::Method`. Nested and generic types are not indexed; read their
  addresses from `_analysis/v200584/rewind_dump/dump.cs`, which also has every field offset.
- `dtdis.py <VA hex> [--start] [--max N]`: annotated ARM64 disassembly with decoded literals and call targets.
- `callers.py <VA>`: direct callers. `litxref.py "<text>"`: code that loads a string literal.
- `relocs.py`, `literals/lit.py`: pointer slots and literal slots.
- `gap_inventory.py <tree>` and `inv_errors.py`: placeholders and compile errors per method.
- `lostassign.py`: locals defaulted at the top and assigned on some paths only.
- `cecil/*.dll` (run with `dotnet`): `MemberRefs` (what the game's IL uses from an assembly), `ApiDiff`,
  `AsmAttrsCs` (assembly attributes as source), `CallClosure`.

IL2CPP facts you will need:

- `__undefined()` checks at `klass+0xE4` are class-init checks. They have no C# meaning; drop them.
- `bl 0x48a1130` at function start is metadata initialization; `0x48a10dc` is the GC write barrier. Both are noise.
- Fully shared generics: field i is at `fields + 32*i`; vtable slot = (offset - 312) / 16.
- IL2CPP inlines small methods and constructors, so a "missing call" is often inlined code.

## Silent defects (no marker; look for them in every method you touch)

- **Lost assignment:** a value computed on one path only, the variable left at its default on others.
- **Discarded value:** `_ = x.Property;` where the value was an operand.
- **Null receiver:** `X x = null; ... x.Method()`, or `__Rewind.Reference<T>(0)`.
- **Reinterpreted memory:** `*(T*)(&someLong)`, `(T?)(object)number`.
- **Struct copied field by field** through raw offsets, or a multi-dimensional array access left as arithmetic.
- **Lost `volatile`, lost base-constructor call, lost field initializer.**

## Third-party code

If the assembly is open source or has a public source of the same version, use it as a hypothesis, the way Odin was
done (REPAIRS #135): find the revision whose compiled API matches the game's metadata, then check each method
against the game's string literals and call structure before using it. The tools are `build_oss_odin.py`,
`sbs_survey.py`, `sbs_refstrings.py`, `make_bodies_bulk.py`. A source already on this machine may be used; ask in
your report before assuming a download is acceptable. Assembly-level attributes are not in Rewind's source; generate
them with `AsmAttrsCs` if the assembly's behavior depends on them.

## Your report (your final message; the harness does not let a subagent create `REPORT.md`)

1. **Outcome** in two or three sentences: what works now, what does not.
2. **Patches:** each file, what it changes, and the evidence for it.
3. **Gate result** for each assembly touched (errors, placeholders before and after).
4. **What the lead must do to integrate:** shared-file changes needed, ordering constraints, new references.
5. **How to test it in the player:** the scene, the kit flag, and the log lines that prove it. If you wrote a kit
   test, say what its oracle is and why the oracle is independent of the code under test.
6. **Not done, and unverified claims.** List every gap you left and every statement you could not check. An honest
   "not verified" is worth more than a confident guess.
