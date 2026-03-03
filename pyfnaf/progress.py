from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .state import GameState


_SAVE_FILE = "progress.json"


def progress_path(repo_root: Path) -> Path:
    return repo_root / _SAVE_FILE


def apply_progress_to_state(state: GameState, data: dict) -> None:
    menu = state.menu

    # Defaults are already set in MenuState; only override if present.
    menu.contu = bool(data.get("contu", menu.contu))
    menu.costom = bool(data.get("costom", menu.costom))

    menu.noche1_unlocked = bool(data.get("noche1_unlocked", menu.noche1_unlocked))
    menu.noche2_unlocked = bool(data.get("noche2_unlocked", menu.noche2_unlocked))
    menu.noche3_unlocked = bool(data.get("noche3_unlocked", menu.noche3_unlocked))
    menu.noche4_unlocked = bool(data.get("noche4_unlocked", menu.noche4_unlocked))

    # Ensure menu gating makes sense if any night beyond 1 is unlocked.
    if menu.noche2_unlocked or menu.noche3_unlocked or menu.noche4_unlocked:
        menu.contu = True


def load_progress(repo_root: Path) -> dict | None:
    path = progress_path(repo_root)
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

    if not isinstance(data, dict):
        return None

    return data


def save_progress(repo_root: Path, state: GameState) -> None:
    path = progress_path(repo_root)

    data = {
        "version": 1,
        "contu": bool(state.menu.contu),
        "costom": bool(state.menu.costom),
        "noche1_unlocked": bool(state.menu.noche1_unlocked),
        "noche2_unlocked": bool(state.menu.noche2_unlocked),
        "noche3_unlocked": bool(state.menu.noche3_unlocked),
        "noche4_unlocked": bool(state.menu.noche4_unlocked),
    }

    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def clear_progress(repo_root: Path) -> None:
    path = progress_path(repo_root)
    try:
        path.unlink(missing_ok=True)
    except Exception:
        # If it fails (locked/permissions), ignore; game still resets in-memory.
        pass
