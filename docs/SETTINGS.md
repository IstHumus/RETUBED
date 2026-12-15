# RETUBED settings

RETUBED adds three pages to the ConfiguR menu in VendOS. They are the last three buttons in the list on the left. Every setting that touches the picture in the headset starts at the Quest game's own value.

Back to the [front page](../README.md).

## RETUBED Desktop

The desktop window.

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/configur-recomp.webp" alt="The RETUBED Desktop page of ConfiguR with its default values" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| Mirror Eye | Right Eye | Which eye the desktop window shows. Not used while the spectator camera is on. |
| Window Mode | Borderless Windowed | Full Screen, Borderless Windowed, or Windowed. |
| Resolution | Display dependent | The size of the desktop window or screen mode. |
| Refresh Rate | Display dependent | The refresh rate of the screen mode. |
| VSync | On | Ties the desktop window to the monitor's refresh rate and prevents screen tearing. |

## RETUBED Spectator

A separate camera for recording and streaming. It is off by default as it can reduce performance on lower end hardware. The picture shows it turned on, with everything else at its default. **None of the post-processing effects are visible in-headset, only to the spectator camera.**

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/configur-recomp-spectator.webp" alt="The RETUBED Spectator page of ConfiguR with the camera on and default values" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| Spectator Camera | Off | Turns the spectator camera on. |
| Smoothness | 30 | How much the camera smooths out head movement. |
| FOV | 75 | The camera's field of view. |
| Eye | Right Eye | Where the camera sits: left eye, centered, or right eye. |
| Lens | Barrel | A straight (rectilinear) lens or a barrel lens, like an action camera. |
| Barrel Strength | 5 | How strong the barrel lens is. |
| Frame Cap | 60 FPS | The most frames per second the camera draws. Lower will improve in-headset performance. |
| Spectator Preview | Off | A live preview panel of the camera (not visible to the spectator cam). |
| Motion Blur | Off | Off, Low, or High. |
| Bloom | Off | Subtle glow around bright lights. |
| Chromatic Aberration | Off | Color fringes toward the edges of the picture. |
| Film Grain | Off | A light film noise over the picture. |
| Depth of Field | Off | Blurs what is out of focus. |
| Camera Shake | Off | Adds shake to the camera on nearby gunfire or explosion events. |
| Screen Effects | On | The game's own overlays in the spectator picture, such as the yellow mustard when you get shot. |

## RETUBED Graphics

Picture quality in the headset. Every default is marked "Quest" on the page, and **Reset to Quest Defaults** puts them all back.

<!-- gameplay: clips for the web page (left out of the copy inside the zip) -->
<p align="center">
  <img src="media/configur-recomp-graphics.webp" alt="The RETUBED Graphics page of ConfiguR with its default values" width="800">
</p>
<!-- /gameplay -->

| Setting | Default | What it does |
|---|---|---|
| LOD Distance | Quest (1x) | How far away objects keep their detailed models, up to 8x. |
| Render Scale | Quest (1.0x) | Multiplier for the render resolution. |
| Anti-Aliasing | Quest (2x MSAA) | Off, 2x, 4x, or 8x MSAA. |
| Anisotropic Filtering | Quest (Per Texture) | Fixes blurry textures at sharp angles. |
| Texture Quality | Full Res | Half, Quarter, or Eighth Res uses smaller textures and less graphics memory. |
| Foveated Rendering | Off | Lowers the resolution toward the edges of the view. |
| Foveation Follows Eyes | On | With an eye-tracking headset, the sharp area follows where you look. |

## RETUBED PSVR2 (Experimental)

A fourth page. It appears only when a PlayStation VR2 headset with the PSVR2 Toolkit driver is set up. See [PSVR2 extras](CONTROLLERS.md#playstation-vr2-extras-experimental).
