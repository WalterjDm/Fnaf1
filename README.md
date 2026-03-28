# FNAF-style game (Python / pygame-ce)

This workspace contains a Python implementation of a FNAF-style game.

## Run

1) Create and activate a venv (Windows PowerShell)

`python -m venv .venv`

`./.venv/Scripts/Activate.ps1`

2) Install deps

`pip install -r requirements.txt`

Note: this project uses `pygame-ce` (see `requirements.txt`), which provides the `pygame` import.

3) Launch

`python run_fnaf.py`

## Controls

- Mouse: interact with menu and office buttons
- `Q`: toggle left light
- `E`: toggle right light
- `A`: toggle left door
- `D`: toggle right door
- `Space`: toggle cameras up/down
- `ESC`: quit
- `F1` (hold): fast-forward the night clock (test helper)
- `F2`: hard reset (resets unlocked nights/menu progress, but keeps learned AI)
- `F3`: unlock all normal nights (1-4)
- `F5`: toggle Advanced AI (menu only)
- `F6`: toggle ML AI (menu only)

## Save data

Progress (unlocked nights/menu flags) is stored in `progress.json` at the repo root.

Learned AI data (Advanced AI offsets and ML bandit parameters) is also stored in `progress.json` and is intentionally preserved across runs.
