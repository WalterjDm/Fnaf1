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
    # Custom Night is intentionally disabled.
    menu.costom = False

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

    # ML AI (online bandit) persistence (optional)
    ml_enabled = data.get("ml_ai_enabled")
    if isinstance(ml_enabled, bool):
        state.flags.ml_ai = ml_enabled

    ml_bandit = data.get("ml_bandit")
    if isinstance(ml_bandit, dict):
        # Shallow-validate structure: {bucket(str): {action(str): [alpha,beta]}}
        clean: dict[str, dict[str, list[float]]] = {}
        for bucket, actions in ml_bandit.items():
            if not isinstance(bucket, str):
                continue
            if not isinstance(actions, dict):
                continue
            out_actions: dict[str, list[float]] = {}
            for action, ab in actions.items():
                if not isinstance(action, str):
                    continue
                if (
                    isinstance(ab, list)
                    and len(ab) == 2
                    and isinstance(ab[0], (int, float))
                    and isinstance(ab[1], (int, float))
                ):
                    a = float(ab[0])
                    b = float(ab[1])
                    # Keep parameters sane; Beta requires >0
                    if a > 0.0 and b > 0.0:
                        out_actions[action] = [a, b]
            if out_actions:
                clean[bucket] = out_actions

        if clean:
            state.ml.bandit = clean

    # ML persisted player telemetry (optional)
    ml_user_stats = data.get("ml_user_stats")
    if isinstance(ml_user_stats, dict):
        cam = ml_user_stats.get("camera_ticks")
        if isinstance(cam, dict):
            clean_cam: dict[str, int] = {}
            for k, v in cam.items():
                if isinstance(k, str) and k and isinstance(v, int) and v >= 0:
                    clean_cam[k] = int(v)
            if clean_cam:
                state.ml.camera_ticks = clean_cam

        def _load_int(key: str) -> None:
            v = ml_user_stats.get(key)
            if isinstance(v, int) and v >= 0:
                setattr(state.ml, key, int(v))

        for key in (
            "total_ticks",
            "total_camera_ticks",
            "camera_switches",
            "left_door_closed_ticks",
            "right_door_closed_ticks",
            "left_light_on_ticks",
            "right_light_on_ticks",
            "left_door_toggles",
            "right_door_toggles",
            "left_light_toggles",
            "right_light_toggles",
            "event_seq",
            "run_id",
        ):
            _load_int(key)

    ml_event_log = data.get("ml_event_log")
    if isinstance(ml_event_log, list):
        clean_log: list[dict] = []
        for item in ml_event_log:
            if isinstance(item, dict):
                clean_log.append(item)
        if clean_log:
            # Keep last N events only
            max_events = 800
            state.ml.event_log = clean_log[-max_events:]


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
        # Custom Night is disabled; keep this false for compatibility with old saves.
        "costom": False,
        "noche1_unlocked": bool(state.menu.noche1_unlocked),
        "noche2_unlocked": bool(state.menu.noche2_unlocked),
        "noche3_unlocked": bool(state.menu.noche3_unlocked),
        "noche4_unlocked": bool(state.menu.noche4_unlocked),
        "advanced_ai_enabled": bool(state.flags.advanced_ai),
        "advanced_ai_model": {
            "common": float(state.ai.learned_offset_common),
            "foxy": float(state.ai.learned_offset_foxy),
        },

        # ML AI (online bandit)
        "ml_ai_enabled": bool(state.flags.ml_ai),
    }

    if state.flags.ml_ai or (state.ml.bandit and isinstance(state.ml.bandit, dict)):
        data["ml_bandit"] = state.ml.bandit

    # Persist aggregated stats + event log (bounded)
    if state.flags.ml_ai or state.ml.event_log or state.ml.camera_ticks:
        data["ml_user_stats"] = {
            "camera_ticks": state.ml.camera_ticks,
            "total_ticks": int(state.ml.total_ticks),
            "total_camera_ticks": int(state.ml.total_camera_ticks),
            "camera_switches": int(state.ml.camera_switches),
            "left_door_closed_ticks": int(state.ml.left_door_closed_ticks),
            "right_door_closed_ticks": int(state.ml.right_door_closed_ticks),
            "left_light_on_ticks": int(state.ml.left_light_on_ticks),
            "right_light_on_ticks": int(state.ml.right_light_on_ticks),
            "left_door_toggles": int(state.ml.left_door_toggles),
            "right_door_toggles": int(state.ml.right_door_toggles),
            "left_light_toggles": int(state.ml.left_light_toggles),
            "right_light_toggles": int(state.ml.right_light_toggles),
            "event_seq": int(state.ml.event_seq),
            "run_id": int(state.ml.run_id),
        }

        # Already capped in memory, but cap again for safety.
        data["ml_event_log"] = list(state.ml.event_log)[-800:]

    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def clear_progress(repo_root: Path) -> None:
    """Reinicia el progreso de noches, pero NO borra lo aprendido.

    Requisito del proyecto: el sistema de aprendizaje (Advanced AI y/o ML AI)
    debe persistir entre partidas. Por eso, este "hard reset" solo reinicia
    desbloqueos del menú, pero conserva los parámetros aprendidos.
    """

    path = progress_path(repo_root)

    existing = load_progress(repo_root) or {}

    # Conservar aprendizaje si existe.
    advanced_ai_enabled = existing.get("advanced_ai_enabled", False)
    advanced_ai_model = existing.get("advanced_ai_model", {"common": 0.0, "foxy": 0.0})
    ml_ai_enabled = existing.get("ml_ai_enabled", False)
    ml_bandit = existing.get("ml_bandit")
    ml_user_stats = existing.get("ml_user_stats")
    ml_event_log = existing.get("ml_event_log")

    data = {
        "version": 3,
        # Reset de progreso del juego
        "contu": False,
        "costom": False,
        "noche1_unlocked": True,
        "noche2_unlocked": False,
        "noche3_unlocked": False,
        "noche4_unlocked": False,
        # Mantener aprendizaje
        "advanced_ai_enabled": bool(advanced_ai_enabled),
        "advanced_ai_model": advanced_ai_model,
        "ml_ai_enabled": bool(ml_ai_enabled),
    }

    # Solo guardamos el modelo ML si existe.
    if isinstance(ml_bandit, dict) and ml_bandit:
        data["ml_bandit"] = ml_bandit

    if isinstance(ml_user_stats, dict) and ml_user_stats:
        data["ml_user_stats"] = ml_user_stats
    if isinstance(ml_event_log, list) and ml_event_log:
        data["ml_event_log"] = ml_event_log

    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        # Si falla (permisos/locked), ignorar; el juego igualmente reinicia en memoria.
        pass
