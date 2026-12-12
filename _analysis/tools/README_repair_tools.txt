Small helpers written for the compile repairs (2026-12-05). No SDK on this machine: build with Unity's Roslyn.

fields/  - list a type's instance fields (order, types, explicit offsets) from a managed DLL, via
           System.Reflection.Metadata. Used for the PortRaw mirrors (port/REPAIRS.md #049).
ilx/     - decompile chosen types from Rewind's rebuilt assemblies (_analysis/rewind_out/assemblies) with ILSpy's engine
           (ICSharpCode.Decompiler.dll from _analysis/rewind/current), local-function/async/iterator transforms OFF, so
           members Rewind's C# writer dropped come back (REPAIRS #053). usage: ilx <dll> <refdir> "Ns.Outer+Nested" ...
literals/ - litslot.py <addr>... reads IL2CPP string-literal slots from libil2cpp.so; litval.py <hex>... decodes them
           against global-metadata.dat v39 (REPAIRS #050).

Build (PowerShell), e.g. ilx:
  $fw = "<dotnet>\shared\Microsoft.NETCore.App\<10.0.x>"     # fields: 8.0.x is fine
  refs: every System*.dll in $fw (not *Native*), netstandard.dll, mscorlib.dll, and for ilx ICSharpCode.Decompiler.dll
  dotnet "<UNITY_EDITOR_DATA>\DotNetSdkRoslyn\csc.dll" -target:exe -out:ilx.dll <refs> Program.cs
  (the Cecil tools and compile_gate/corlib_patch: `python _analysis/tools/make_rsp.py` writes their .rsp files for
  this machine; UNITY_EDITOR_DATA: see port/localpaths.py)
  copy ICSharpCode.Decompiler.dll next to ilx.dll and write ilx.runtimeconfig.json:
  {"runtimeOptions":{"tfm":"net10.0","framework":{"name":"Microsoft.NETCore.App","version":"10.0.0"}}}

literals/lit.py <addr>...  - one step: slot address (as in `__load8(174104056L)`) -> string literal text (REPAIRS #064).
handedits/capture.py <base_src> <edited_src> <out.txt> - records by-hand edits of port/src as exact-text OLD/NEW blocks
           (context grown until OLD is unique at a line start); port/patches/_handedits.py replays them (REPAIRS #069).
           The base must be the tree as the patches before the hand-edit patch leave it: copy a snapshot and run those
           patches on it with PORT_SRC=<copy> (port/patches/_lib.py honors PORT_SRC).
