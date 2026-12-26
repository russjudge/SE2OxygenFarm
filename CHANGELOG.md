# Change log

What changed with each commit, newest first. Changes that are not in a commit yet are under "Not committed yet".

## Not committed yet

- This change log is now sorted by commit.

## 2026-12-26 - Updated to require sunlight to function (`a228092`)

- The farm needs sunlight. At night, or when the whole tube is in the shade, it makes no oxygen. Sun on part of the tube
  is enough for the full 40%.
- Shade is judged as for the game's solar panels: planets, terrain, ships and blocks. The angle of the sun, the weather
  and lamps make no difference.
- Without sun the lamps go out, the bubbles stop and the terminal's screen says NO SUNLIGHT. The Control page says so too.
- The screen says SUN OK while the farm works.
- The time to fill the tanks on the Control page is now given as time in sunlight.
- The log says when a farm gains or loses the sun, and why.

## 2026-12-26 - Add project files (`782f984`)

First version of the plugin in the repository. It includes the changes made after the first test in the game.

The plugin:

- The Oxygen Farm block (Production > Gases), 1x1x3 large blocks, with its own models (including damaged ones), textures,
  icon and recipe. Other blocks attach to the bottom cube only, not to the tube.
- Makes 40% of the oxygen one player breathes while it has 20 kW, and fills the oxygen tanks on its conveyors.
- Swaying kelp, rising bubbles and lamps inside the tube; dark and almost still without power.
- What the farm makes and how full the tanks are, on the terminal's Control page.
- `tuning.json`: share of a player's oxygen, speed-up for testing, animation speed. Changes apply while the game runs.
- `launch.cmd` to start the game with the plugin, and scripts to build, deploy and package it.
- The Blender files and the scripts that make the models, textures, icon and block definitions, in `Art\`.
- README.

Changed after the first test in the game:

- A terminal with a screen and keyboard on the front of the base. It is the only part of the block the player can use;
  before, that was nearly the whole base. Only the terminal lights up when looked at. The screen says OFFLINE without
  power.
- The conveyor port connects as before but can no longer be used by hand.
