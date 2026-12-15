# RETUBED: making mods

RETUBED runs two kinds of mods. [BepInEx](https://github.com/BepInEx/BepInEx) 5 plugins are code mods for PC.
Quest mods are `.h3mod` files made for the Quest version of the game, and ready-made `.hdog` content packs. Players
install and manage both on the Mods page. See [Mods](MODS.md).

Mods are unsupported. A mod's problems go to its author, not to RETUBED. Never share the game's files with a mod.
That includes its DLLs, its content files, and anything taken out of them. Every player has their own copy.

Paths below are relative to the RETUBED folder, the one with `RETUBED.exe` in it.

## Before you start

- RETUBED supports one game build per release, build v200596 today. A game update can change anything your mod
  relies on.
- Turn mods on once on the Mods page. This puts BepInEx 5.4.23.6 into `recompdata\mods\BepInEx`. You need its
  `core` folder to build a plugin.
- The game runs on Unity 6000.3 with Mono. [HarmonyX](https://github.com/BepInEx/HarmonyX) comes with BepInEx and
  patches the game's methods.

## BepInEx plugins

### What to reference

- **The game's assemblies.** `recompdata\game\RETUBED_Data\Managed\*.dll`. The game's own code is in
  `Footlong.dll`, `Footlong.*.dll`, `FootlongAI.dll`, and `Assembly-CSharp.dll`.
- **BepInEx and HarmonyX.** `BepInEx.dll` and `0Harmony.dll` in `recompdata\mods\BepInEx\core`.
- **Not an API.** The `PortTest.*` assemblies are RETUBED's own. They change between releases.

Reference these files where they are. Never copy them into your mod or your repository. Rebuild your plugin after
each RETUBED update.

### A minimal plugin

Save this as `HubHello.cs`. It writes a line to the log each time the Hub starts. It uses a Harmony postfix on
`Start` of `Footlong.HubMusicController`.

```csharp
using BepInEx;
using BepInEx.Logging;
using HarmonyLib;

[BepInPlugin("yourname.hubhello", "Hub Hello", "1.0.0")]
public class HubHello : BaseUnityPlugin
{
    internal static ManualLogSource Log;

    void Awake()
    {
        Log = Logger;
        new Harmony("yourname.hubhello").PatchAll(typeof(HubHello).Assembly);
        Logger.LogInfo("Hub Hello loaded.");
    }
}

[HarmonyPatch(typeof(Footlong.HubMusicController), "Start")]
static class HubMusicStartPatch
{
    static void Postfix(Footlong.HubMusicController __instance)
    {
        HubHello.Log.LogInfo("The Hub is loaded: " + __instance.gameObject.scene.name);
    }
}
```

RETUBED's self-test has a plugin that patches the same method. This example follows that tested pattern.

For more, see the [BepInEx plugin tutorial](https://docs.bepinex.dev/articles/dev_guide/plugin_tutorial/index.html),
the [HarmonyX wiki](https://github.com/BepInEx/HarmonyX/wiki), and the
[Harmony documentation](https://harmony.pardeike.net/articles/intro.html).

### Building it

Every release has a C# compiler in `app\tools\roslyn` and a .NET runtime in `app\dotnet`. You need no SDK.

Open PowerShell in the folder with `HubHello.cs`. Put your RETUBED folder in the first line, then paste the whole
script.

```powershell
$R = '<your RETUBED folder>'
$managed = "$R\recompdata\game\RETUBED_Data\Managed"
$core = "$R\recompdata\mods\BepInEx\core"
$refs = @(Get-ChildItem "$managed\*.dll") + @(Get-Item "$core\BepInEx.dll", "$core\0Harmony.dll") |
    ForEach-Object { '-r:"' + $_.FullName + '"' }
@('-nologo', '-nostdlib+', '-target:library', '-optimize+', '-langversion:9.0',
  '-nowarn:CS1701,CS1702', '-out:HubHello.dll') + $refs + 'HubHello.cs' | Set-Content HubHello.rsp
$env:DOTNET_ROOT = "$R\app\dotnet"; $env:DOTNET_MULTILEVEL_LOOKUP = '0'; $env:DOTNET_ROLL_FORWARD = 'Major'
& "$R\app\dotnet\dotnet.exe" "$R\app\tools\roslyn\tasks\net6.0\bincore\csc.dll" -noconfig '@HubHello.rsp'
```

It writes `HubHello.dll` beside `HubHello.cs`.

### Installing and testing it

1. Open the Mods page. Drop `HubHello.dll` on it, or press **Install...**.
2. Press **Play** and go to the Hub.
3. Look for `Hub Hello loaded.` and `The Hub is loaded` in `recompdata\mods\BepInEx\LogOutput.log`.

While you work, you can also copy the DLL into `recompdata\mods\BepInEx\plugins` with the game closed. The Mods page
lists it too.

### Logs and settings

- **BepInEx's log.** `recompdata\mods\BepInEx\LogOutput.log` holds the last start. Your plugin's `Logger` lines go
  here, and to BepInEx's console window while the game runs.
- **The game's own log.** `recompdata\logs\game\player_<date>_<time>.log`, one per start.
- **Plugin settings.** `Config.Bind` writes `recompdata\mods\BepInEx\config\<your GUID>.cfg`. Players change them with
  **Settings** on the Mods page. A string setting whose key ends in `Path` or `Folder` gets **Browse...**.
- **BepInEx's settings.** RETUBED writes `recompdata\mods\BepInEx\config\BepInEx.cfg` once, with the console window and
  the log file on. After that it changes only the console line, from the **Console window** box on the Mods page.
- **A freeze or a crash.** Hold Shift and press **Play (Debug)**. **Zip my logs...** includes `LogOutput.log`.

### Things to know

- The game code is C# recovered from the Quest build and compiled for Windows. Class, method, and field names are
  the game's own.
- Some methods were repaired to work on PC. They are listed in [port/REPAIRS.md](../port/REPAIRS.md). A repaired
  method can differ from the Quest build.
- Online features are off.

## Packaging a plugin

The Mods page installs a `.dll` or a `.zip`. It reads the plugin's attributes from the file. It never loads it.

- **Name, version, and ID.** These come from `[BepInPlugin(GUID, Name, Version)]`. Use a version like `1.2.3`.
  Installing a plugin with the GUID of an installed one replaces it, whatever the version.
- **Description.** It comes from `[assembly: AssemblyDescription]`, unless a manifest gives one.
- **Author.** It comes from `[assembly: AssemblyCompany]`, unless the zip's name gives one.
- **Dependencies.** Use `[BepInDependency]`, with a minimum version if you need one. The page shows a plugin that is
  missing, turned off, or too old.
- **Conflicts.** The page shows `[BepInIncompatibility]` as a conflict when both plugins are on.
- **`[BepInProcess]`.** Leave it out, or name `RETUBED.exe`. A plugin made only for other programs is marked "made
  for another game". BepInEx does not load it.
- **The first game.** A DLL that uses H3VR's code (the `FistVR` namespace) is marked "made for H3VR".
- **Order.** Plugins have no order on the Mods page. Only Quest mods do.

A zip can be laid out in either of these ways:

```text
HubHello-1.0.0.zip              HubHello-1.0.0.zip
  manifest.json                   manifest.json
  README.md                       plugins\HubHello.dll
  HubHello.dll                    config\yourname.hubhello.cfg
```

A `BepInEx\plugins`, `BepInEx\patchers`, and `BepInEx\config` layout works too. So does a zip with all its files in
one folder. The package goes into a folder of its own in `BepInEx\plugins`. Config files are added only when the player does not have them yet. Uninstalling keeps them.

A Thunderstore `manifest.json` is optional. It gives the display name, the description, and the package version.
Underscores in the name show as spaces.

```json
{
  "name": "Hub_Hello",
  "version_number": "1.0.0",
  "website_url": "",
  "description": "Writes a line to the log each time the Hub starts.",
  "dependencies": []
}
```

- When the zip holds one plugin, the plugin's own version wins over `version_number`.
- Manifest dependencies (`Author-Name-1.0.0`) are only compared by name with installed plugins. Declare real
  dependencies with `[BepInDependency]`.
- A zip named `Author-Name-1.0.0.zip` sets the author shown.

The Mods page refuses these zips.

- A zip with BepInEx itself in it, its `core` folder or its Doorstop files.
- A zip that adds a `BepInEx` folder other than `plugins`, `patchers`, or `config`.
- A zip with a file of the game, a link, or a name that would leave the mods folder.
- A password-protected zip.
- A zip with more than 5,000 files, a file over 512 MB, or more than 1 GB in all.

## Quest mods

### Making one

A `.h3mod` is a zip with a `mod.json` recipe. It clones items from the game's content, edits their fields, and adds
objects and item bundles. The Quest mod manager project documents the format, an example mod, and the PC tools to
make mods. See [H3VR2-Mod-Manager, Making mods](https://github.com/faulteatscabages/H3VR2-Mod-Manager#making-mods).

RETUBED reads format 2 and the features of the manager's app 1.3. A mod that needs a newer app (`min_app` above 4)
is refused. One `.h3mod` file works on both the Quest and RETUBED. You do not make a PC version.

### What happens on PC

When the player presses **Play** after a change, RETUBED compiles all Quest mods that are on, together, as the Quest
manager does.

- **Works as on the Quest.** Cloned and edited objects, new content names, options, and item bundles.
- **Converted.** Quest textures are re-encoded for PC. That includes raw texture data a mod writes over a game
  texture. Uncompressed texture data is used as it is.
- **Texture Quality.** A Quest mod's world textures follow that setting like the game's.
- **Limits.** A texture can be up to 8192 pixels on a side. The textures converted for one mod can add up to about
  268 million pixels, mip levels included. Texture arrays cannot be converted. All Quest mods together can be up to
  4 GB.
- **NTFS.** Quest mods need the game on an NTFS drive.

### Game versions

A mod does not say which game build it was made for. RETUBED checks its recipe against the player's game. When the
recipe names something this build does not have, the mod shows "wrong game version" and is left out. The other mods
still load.

### Content packs (.hdog)

Ready-made bundles inside a mod and `.hdog` content packs are converted for Windows. A pack's name must be lower
case, with letters, digits, and `_`, in parts separated by dots. Each part starts with a letter. It must not be a name of the game's own content,
such as `footlong.base`. Its parts must not have the same names as the game's.

### Options, order, and conflicts

- **Options.** They start off, as on the Quest, whatever the file's `default` says. Turning one on also turns on its
  mod. An option is applied after its mod's own recipe.
- **Order.** Mods are applied from the top of the list down. A new mod goes to the bottom.
- **The same field changed by two mods.** The lower one wins. List additions from both apply.
- **The same content name or bundle name added by two mods.** The upper mod keeps it. The lower mod is left out,
  with the reason.
- **A shared content name.** Mark its `container` entry `"shared": true`. The lower mod then uses the upper one's.
  Bundle names cannot be shared.
- **After Play.** The Mods page shows "overridden by" on the losing mod, and any warnings. A warning, such as a
  missing icon, also happens on the Quest. It never stops a mod.

### Testing

1. Install the `.h3mod` on the Mods page.
2. Press **Play**. A mod that cannot be set up is named with the reason. **Play anyway** starts the game with the
   rest.
3. Check your items in the game. Then check the Mods page for warnings and overrides.

## Not supported

- **Mods for the first game, H3VR.** Its plugins do not work in H3VR2. Its Sideloader mods are refused.
- **BepInEx 6 and IL2CPP plugins.**
- **Native Quest mods.** Quest mods are content only.
- **Changes to `recompdata\game`.** A rebuild deletes that folder.

## Reporting problems

Turn mods off and check that the problem still happens before you report it to RETUBED. If it only happens with a
mod, report it to the mod's author. Attach `LogOutput.log` and the game's log.
