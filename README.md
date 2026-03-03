# FNAF-style game (Python / pygame-ce)

This workspace contains a Python implementation of a FNAF-style game.

## Run

1) Create and activate a venv (Windows PowerShell)

`python -m venv .venv`

`./.venv/Scripts/Activate.ps1`

2) Install deps

`pip install -r requirements.txt`

3) Launch

`python run_fnaf.py`

## Controls

- Mouse: interact with menu and office buttons
- `ESC`: quit
- `F1` (hold): fast-forward the night clock (test helper)
- `F2`: hard reset (clears saved progress)
- `F3`: unlock all nights (menu only)
- `Backspace`: back from Custom Night screen

## Save data

Progress (unlocked nights) is stored in `progress.json` at the repo root.
