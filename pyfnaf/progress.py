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

    # Advanced AI model (optional, backward compatible)
    model = data.get("advanced_ai_model")
    has_model = False
    if isinstance(model, dict):
        common = model.get("common")
        foxy = model.get("foxy")
        if isinstance(common, (int, float)):
            v = float(common)
            state.ai.learned_offset_common = max(-3.0, min(3.0, v))
            has_model = has_model or (abs(state.ai.learned_offset_common) > 1e-6)
        if isinstance(foxy, (int, float)):
            v = float(foxy)
            state.ai.learned_offset_foxy = max(-3.0, min(3.0, v))
            has_model = has_model or (abs(state.ai.learned_offset_foxy) > 1e-6)

    # Advanced AI enabled (optional). If a learned model exists but the flag isn't present,
    # auto-enable so the saved learning applies across all nights (backward compatible).
    enabled = data.get("advanced_ai_enabled")
    if isinstance(enabled, bool):
        state.flags.advanced_ai = enabled
    elif has_model:
        state.flags.advanced_ai = True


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
        "version": 3,
        "contu": bool(state.menu.contu),
        "costom": bool(state.menu.costom),
        "noche1_unlocked": bool(state.menu.noche1_unlocked),
        "noche2_unlocked": bool(state.menu.noche2_unlocked),
        "noche3_unlocked": bool(state.menu.noche3_unlocked),
        "noche4_unlocked": bool(state.menu.noche4_unlocked),
        "advanced_ai_enabled": bool(state.flags.advanced_ai),
        "advanced_ai_model": {
            "common": float(state.ai.learned_offset_common),
            "foxy": float(state.ai.learned_offset_foxy),
        },
    }

    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def clear_progress(repo_root: Path) -> None:
    path = progress_path(repo_root)
    try:
        path.unlink(missing_ok=True)
    except Exception:
        # If it fails (locked/permissions), ignore; game still resets in-memory.
        pass
