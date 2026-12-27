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

## What it reads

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
