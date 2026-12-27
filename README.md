# Poke Herdr

A [Herdr](https://herdr.dev) plugin that turns every coding agent into a monster trainer walking a
procedurally generated route. What happens on the road is what the agent is really doing.

![Three trainers on their routes: one throwing an orb, one battling, one searching tall grass](docs/demo.gif)

| Agent does | Trainer does | If it works | If it fails |
|---|---|---|---|
| Edit / Write | throws a ball at a wild monster | caught | breaks free |
| Bash | battles a wild monster | defeated | gets away |
| Read / Grep / Glob | searches the tall grass | finds an item | nothing |
| Starts a sub-agent | calls another trainer | joins | can't come |
| Anything else | reads a signpost | shown the way | too faded |
| Waits for you | stops with a "!" | | |
| Idle / done | rests at camp | | |

Trainer, partner and route come from the agent's session ID, so they stay the same between runs.

## Install

    herdr plugin install mriver15/poke-herdr
    herdr plugin action invoke river.poke-herdr.open

Needs Herdr 0.9+, macOS or Linux, a truecolor terminal, and `python3` 3.9+ with `venv`. The install step
puts Pillow in the plugin's own virtual environment.

To open it with a key, add this to `~/.config/herdr/config.toml`:

    [[keys.command]]
    key = "prefix+alt+p"
    type = "plugin_action"
    command = "river.poke-herdr.open"
    description = "watch the adventure"

To watch below your work instead of in a tab:

    herdr plugin pane open --plugin river.poke-herdr --entrypoint adventure --placement split --direction down

Up/down scrolls, `q` quits. `theme.toml` has matching colours for Herdr itself, to merge into the same config.

## Use your own sprites

Put PNG files in a `sprites` folder inside the plugin's config folder, which this prints:

    herdr plugin config-dir river.poke-herdr

Anything you leave out keeps its built-in sprites, so you can replace only the monsters, for example.

| Path in `sprites/` | Image size | Frames, left to right |
|---|---|---|
| `species/<name>.png` | 192x32 | six of 32x32: front 1, front 2, back 1, back 2, side 1, side 2 |
| `trainers/<name>.png` | 144x32 | nine of 16x32: front, back, side, front step 1, front step 2, back step 1, back step 2, side step 1, side step 2 |
| `berries/<name>.png` | 16x32 | one |
| `ball.png` | 16x16 | one |
| `sign.png` | 16x16 | one |

- Side views face **left**. The plugin mirrors them when needed.
- Use a transparent background, and leave no frame empty. Back views aren't shown yet, but must be there.
- The file name becomes the name on screen: `moss-golem.png` is "MOSS GOLEM".
- Shiny monsters are recoloured automatically.

The easiest start is to export the built-in set and draw over it. From a clone, after the
[development](#development) setup:

    .venv/bin/python fakemon.py ~/poke-sets/mine

To keep several sets, give each its own folder and link the one you want:

    ln -sfn ~/poke-sets/mine "$(herdr plugin config-dir river.poke-herdr)/sprites"

Quit the pane with `q` and open it again to load changes. Files that can't be used are skipped, and the bottom
line of the pane says why. To go back to the built-in sprites, remove the link. If `sprites` is already a real
folder, move it away before linking.

Changing the set also changes which trainer and partner each agent gets. If you share a set, make sure you
have the right to share its art.


- `herdr agent list`, for agent names, status and terminal titles.
- Claude Code's local transcripts (`~/.claude/projects`), for tool calls and their results.

It only reads, and it makes no network requests. The pane does show commands, file names and what the agent
last said, so mind that when sharing your screen. Other agents get encounters from their status and title only,
and those always succeed.

## Development

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    herdr plugin link .
    .venv/bin/python test_poke_herdr.py

All sprites are original and drawn in code by `fakemon.py`; no game assets are included.

This is an unofficial fan project, not affiliated with or endorsed by Nintendo, Game Freak, Creatures or
The Pokemon Company. Code and sprites are under the MIT licence.
