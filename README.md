# SE2OxygenFarm

Built with Claude Code

A Space Engineers 2 prototype plugin that adds the **Oxygen Farm**, after the block of that name in Space Engineers 1:
kelp in a lit glass tube of water that makes oxygen from sunlight and electricity.

## Before you run it

This is a prototype plugin, not part of the game. A plugin is code that runs inside Space
Engineers 2 with the same access to your PC as any program you start, and it is not signed or
checked by anyone. Only run it if you trust the person who gave you this zip, and back up any
save you care about first.

**Taking the plugin away removes the block.** If you load a save without this plugin, the game drops every Oxygen Farm
in it, and saving then makes that permanent. The rest of the ship is untouched.

## Try it

1. Unzip anywhere.
2. Double-click `launch.cmd`. It finds Space Engineers 2 through Steam and starts it with the plugin.
   If it can't find Steam, run `.\find-game.ps1 -SteamDir "<folder containing steam.exe>"` once in PowerShell.
3. Load a world, open the build menu and find the **Oxygen Farm** (Production > Gases).
4. Put it in the open, where the sun reaches it, on top of a conveyor, so that the port in the middle of its underside
   meets it. Lead the conveyor to an oxygen tank that isn't full. The grid needs power.
5. Look at the terminal on the front of the farm's base and press the use key. On the **Control** page, below the on/off switch, it says how much
   oxygen it makes, how full the connected tanks are and how long filling them takes.
6. Switch it off: the lamps go out, the bubbles stop, and so does the oxygen.

Prefer starting from Steam? Add this to the game's Launch Options instead. The game reads only one `-plugins:`
argument, so list several plugins in it with `;` between them:
`-plugins:"C:\full\path\to\SE2OxygenFarm.dll"`

## What it does

| | |
|---|---|
| Size | 2.5 x 7.5 x 2.5 m (1 x 3 x 1 large blocks) |
| Makes | 0.02 L of oxygen a second: 40% of the 0.05 L/s one player breathes |
| Power | 20 kW |
| Recipe | 40 steel plates, 20 construction components, 30 steel tubes, 20 electronic parts, 60 glass, and 40 more glass that is optional |
| Attaches | on the four sides and the underside of the bottom cube; nowhere on the tube |

- The player can use the terminal on the front of the base, and no other part of the block. The conveyor port only
  connects; it can't be opened by hand.
- Three farms make a little more than one player uses.
- The oxygen goes into the tanks on the farm's conveyors, also those of grids joined to them by conveyor. Seats connected to them can use it too.
- It needs sunlight. At night, or with something between the sun and the whole tube, it makes no oxygen and its terminal
  says NO SUNLIGHT. The sun reaching part of the tube is enough for the full 40%. Light is judged as for the game's solar
  panels, about once a second. Lamps and other artificial light don't count.
- No power, switched off, or not built far enough: no oxygen.
- It works without the optional glass. The water and the kelp appear when the farm is built far enough to work.
- The farm draws its 20 kW whenever it is switched on, also when the tanks are full or the sun is away.
- **It is slow.** A large tank holds 8,000 L, and one farm needs about 4.6 days of sunlight to fill it. That is what 40% of
  one player's breathing comes to. To see it at work, watch the litres on the Control page or use `SpeedUp` below.

## Keys

None. Select the farm on the terminal's Control page.

## Tuning

Put a `tuning.json` next to `SE2OxygenFarm.dll` to change these while the game runs, for example `{"SpeedUp": 1000}`:

- `ShareOfPlayer` (0.4): what one farm makes, as a share of what one player breathes.
- `SpeedUp` (1): multiplies that, for testing.
- `AnimationSpeed` (1): how fast the kelp and the bubbles move.

## Known limits

- Prototype, made for single player.
- In someone else's game, a farm looks lit even when it has no sun, and only the host sees the farm's status on the Control page.
- The picture on the terminal's screen only tells working, no sunlight and offline apart. The real numbers are on the Control page.
- The angle of the sun and the weather make no difference, unlike for solar panels.
- The farm needs no ice.
- Built against Space Engineers 2 4.1.1.97 (Steam). A game update can break it.

## Logs

- Plugin: `%APPDATA%\SpaceEngineers2\OxygenFarm\`
- Game: `%APPDATA%\SpaceEngineers2\Temp\Logs\` (search for "Plugin NOT loaded" if nothing happens)

## Third-party

Uses [Harmony](https://github.com/pardeike/Harmony) (`0Harmony.dll`), MIT licence - see
`0Harmony-LICENSE.txt`.

## Build from source

`run-game.ps1` builds, deploys a copy to `bin\Deploy` and launches the game.
`package.ps1` makes the shareable zip in `dist\`.

`Art\build.ps1` remakes everything in `Content\`: `Art\build_farm.py` makes the models, textures and animation in Blender,
`Art\ModelBuilder` turns them into the game's format, and `Art\make_definitions.py` writes the block's definitions.
