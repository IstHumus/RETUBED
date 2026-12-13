# RETUBED: troubleshooting

**Where things are** (in the folder you unpacked):

- `RETUBED.exe`: starts the setup the first time, the game after that.
- `recompdata\logs`: what the setup and each start wrote. `recompdata\game\logs`: the game's own logs. Attach the
  newest of each to a bug report.
- Your saves: `%USERPROFILE%\AppData\LocalLow\RETUBED\RETUBED`. Back this folder up before trying a new version.

## Windows will not run RETUBED.exe

- "Windows protected your PC": the program is not signed. Choose **More info**, then **Run anyway**.
- Nothing happens at all: unpack the zip first (right-click, **Extract All**). It does not work from inside the zip.
- Errors about very long paths: move the folder somewhere short, for example directly onto drive C.

## The setup cannot find the headset

- Put the headset on: the "Allow USB debugging?" question only shows inside it. Check "Always allow from this
  computer".
- No question appears: developer mode is off. Turn it on in the Meta Horizon phone app (Devices, your headset,
  Headset settings, Developer mode), then unplug the cable and plug it back in.
- Try another USB port or cable. Some cables only charge.

## Copying from the headset is slow

The setup says how the headset is connected ("USB connection: ..."). The game files are about 2.9 GB: a few minutes
over USB 2.0, under a minute over USB 3. If it says USB 2.0, use a USB 3 cable (many charging cables are USB 2 only)
in a USB 3 port of the PC (often blue, or marked SS).
- Close other programs that talk to the headset (SideQuest, Meta Quest Developer Hub) and try again.

## The setup says the game is the wrong version

Your headset has a different version of the game than 20261210B (build v200596). The message names the version you
have. Only that build can be converted: a game update on your headset means waiting for a matching RETUBED release,
and an older game means updating it.

The message has a small link, **I DON'T CARE, DO IT ANYWAY!**, which tries to build from your version all the same.
RETUBED's repairs are made for one exact build, so this may stop partway or give a game that misbehaves. There is no
support for it.

## The build stops or fails

- Press **Try again** (or start `RETUBED.exe` again and press **Continue**): it carries on where it stopped.
- **Details** in the window shows what was happening; **Open the log** opens the full log of the build.
- "The filename or extension is too long": the RETUBED folder's path is too long for Windows. Close RETUBED, move
  the whole folder to a short place such as `C:\RETUBED`, and start `RETUBED.exe` there. Zip programs often put the
  folder inside a second folder of the same name: move the inner one.
- "Not enough disk space": free about 15 GB on the drive the RETUBED folder is on.
- "The build ran out of memory": close other programs (browsers, games) and start it again. With little free memory
  the build still finishes, only slower.
- Anything else: send your logs with your report. In the RETUBED window, **Options**, **Zip my logs...** puts the logs
  of your last 5 play sessions and of the latest setup into one zip file (under 20 MB) wherever you choose.

## The game does not start

- Nothing happens in the headset: start your PC VR app (Quest Link / Air Link, Virtual Desktop, or SteamVR) first and
  put the headset on.
- `RETUBED.exe --desktop` starts without VR (you can only look around). Use it to check that the game itself runs.
- `RETUBED.exe --check` checks the game folder without starting the game.

## No sound

The sound needs your copy of the game files, which the setup keeps in `recompdata`. If you moved or deleted parts of
that folder, open **Options** in the RETUBED window and choose **Set up the game again**.

## Stutter

- **First start:** short hitches during the first minutes while the graphics driver compiles the game's shaders. The
  driver keeps them, so later starts are smoother.
- **A frame-rate cap in the graphics driver** (for example "Max Frame Rate" in the NVIDIA Control Panel) below your
  headset's refresh rate limits the game too. Turn it off for RETUBED.
- **Wireless streaming over Wi-Fi:** connect the PC to the router with an Ethernet cable, as the streaming apps
  recommend.
- A short hitch about every two seconds is a known issue under investigation.

## Hands at a wrong angle

For controllers that SteamVR reports as Touch although they are not (PICO 4 Ultra, Steam Frame), add an offset after
`--`: `RETUBED.exe -- -pcvr-controller-offset the headset vendor=-15,0,0,0,0,0`.

## Valve Index and Steam Frame: grabbing and fingers

Finger poses are used whenever your PC VR app gives the game finger data for the hand (Valve Index, Steam Frame).
The grabbing rule below is for the Valve Index.

Grabbing works like the "Grab" mode of SteamVR's own binding editor: a light squeeze picks something up, and you
keep it for as long as your hand stays closed on the handle, without squeezing. Lifting a finger does not drop it.
Open your hand to let go; when you throw, the item leaves as soon as you stop squeezing. None of this was tested
on a real Index controller, so if it does not feel right, these options (added after `--`) change it:

| Option | Default | What it does |
|---|---|---|
| `-pcvr-index-grab-force 0.15` | 0.15 | how hard to squeeze to grab (0 to 1); raise it if you grab things by accident |
| `-pcvr-index-release 0.35` | 0.35 | how far the hand must open to let go; raise it if items stick to your hand, lower it if they drop |
| `-pcvr-index-release-force 0.05` | 0.05 | squeeze below this counts as "not squeezing" |
| `-pcvr-index-throw-speed 1` | 1 | hand speed (m/s) above which letting go of the squeeze throws; 0 turns that off |
| `-pcvr-index-grip force` or `value` | `hybrid` | `force`: hold only while squeezing; `value`: hold whenever the hand is closed |

The fingers of your empty hand follow your own fingers one by one. There is no setting for it. To turn it off, set
`"fingerTracking": 0` in `recomp_settings.json` (2 keeps it to Index controllers only).

## PlayStation VR2: adaptive triggers and headset vibration (experimental)

Sony's PC software supports neither. The game can use them through the third-party **PSVR2 Toolkit** driver, which
you install yourself over Sony's SteamVR driver (see that project's own installation page; you can undo it by
putting Sony's file back). Nothing of it comes with RETUBED.

- When the game finds the toolkit and its driver is running, a tab **Recomp PSVR2 (Experimental)** appears in the
  settings with *Adaptive Triggers*, *Trigger Strength*, *Headset Vibration*, and *Vibration Strength*. Without the
  toolkit the tab does not exist.
- **Adaptive triggers**: the trigger of the firearm in your hand has a wall that gives way where that firearm
  fires, goes slack until you let it travel back to that firearm's reset point (a small tick), is rigid with the
  safety on, loose when nothing is cocked, heavy and long on a double-action pull, and buzzes at the rate of fire of
  an automatic. The trigger has only ten positions, so on a firearm that fires at the very end of the pull the wall
  gives way slightly before the shot.
- **Headset vibration** needs a headset modified as the toolkit describes (that project warns it can damage the
  headset; it is your decision). The motor has no strength control, so *Vibration Strength* makes the pulses longer.
  A pulse comes with each of your shots and a longer one when you are hurt.
- None of this was tested on a real PSVR2. A Sony app update can break the toolkit until it is updated; the game
  then simply shows no tab. `RETUBED.exe -- -pcvr-no-psvr2` keeps the game from looking for the toolkit at all.

**If it does not work, send the log.** Every time the game runs with a headset it writes `psvr2_log.txt` beside
your saves (`AppData\LocalLow\RETUBED\RETUBED` in your Windows user folder; the run before is kept as
`psvr2_log_prev.txt`). It says where the toolkit was looked for and what was found, the result of every connection
attempt and of every command sent to the driver, and which firearm the game saw in each hand. It holds no user name.
To try every effect in turn, start the game with `RETUBED.exe -- -pcvr-psvr2-test`: once the driver is connected
each trigger effect plays for two seconds on the left controller, then on the right, then the headset motor runs at
10, 15, 20, and 25 Hz. Pull both triggers slowly through their travel while it runs, then send the log with a note of
which steps you felt.

## Foveated rendering

*Recomp Graphics > Foveated Rendering* (Off, Low, Medium, High; Off is the default) makes the graphics card work less
hard on the edge of the picture: the middle is drawn as usual, and further out one shaded value is used for 2x2 and
then 4x4 pixels. It helps when the graphics card is the limit (high render scale, a high-resolution headset). It is
new and marked experimental.

- **It needs a graphics card with variable rate shading**: NVIDIA GTX 16 / RTX 20 or newer, AMD RX 6000 or newer,
  Intel Arc. On other cards the setting does nothing; the log (`Player.log`) says "foveation: not supported".
- **Without eye tracking** the sharp region stays in the middle of each lens. If you notice blur when you look
  towards the edge with your eyes, choose a lower level.
- **With eye tracking** (*Foveation Follows Eyes*, on by default) the sharp region follows your eyes. The headset has
  to pass its eye tracking to the PC:
  - Steam Link (Quest Pro, Steam Frame, and others): turn on eye tracking in the headset, and "Share eye tracking
    data to other apps on this PC" in Steam Link's settings.
  - Virtual Desktop: turn on "Forward face/eye tracking to PC" in the streamer's options, and calibrate eye
    tracking in the headset.
  - Varjo, Pimax Crystal, Bigscreen Beyond 2e, and Vive Pro Eye pass it through their own software.
  - Quest Link / Air Link: only with Meta's developer features switched on, and reports on it are mixed.
  The log says "foveation: eye tracker '...' found" when it arrives. If it does not, the fixed mode is used.
- **This mode could only be tested with a made-up gaze**, not with a real eye tracker. If the sharp spot moves down
  when you look up, set `"foveationFlipVertical": true` in `recomp_settings.json` (next to your saves) and tell us.
- Shimmer on thin bright lines far from where you look is how the technique looks; a lower level reduces it.

## Known issues

- Only build v200596 of the game is supported.
- Some rarely used code of the game could not be recovered; the game skips it and lists it in the log.
- The PC version renders with Vulkan only (the game's shaders are the Quest's Vulkan programs).
