from __future__ import annotations

from dataclasses import dataclass

import random

from .animatronics import Animatronics
from .state import GameState


def reset_advanced_ai_run(state: GameState) -> None:
    """Reset per-run telemetry (keeps learned offsets)."""

    state.ai.reset_run(
        initial_power_remaining=state.office.power_remaining,
        camera_location=state.flags.camera_location,
    )


def _ema(prev: float, value: float, *, alpha: float) -> float:
    return (1.0 - alpha) * prev + alpha * value


def _beta_thompson_score(alpha: float, beta: float) -> float:
    # Thompson sampling (stdlib): muestreamos una probabilidad de éxito plausible.
    try:
        return random.betavariate(alpha, beta)
    except Exception:
        # Fallback: behave like uniform
        return random.random()


def _ml_bucket(state: GameState) -> str:
    """Bucket de contexto basado en el estilo del jugador.

    Usamos un bucket de 2 bits:
    - bit0: "camera-heavy" (mucho tiempo con el monitor)
    - bit1: "door-heavy" (puertas mayormente cerradas)

    Resultado: "0".."3".
    """

    # Mezclamos señales "en vivo" (EMAs) con estadísticas persistidas.
    # Esto hace que el perfil del jugador sobreviva entre partidas.
    total_ticks = float(max(1, int(getattr(state.ml, "total_ticks", 0))))
    cam_ratio_p = float(getattr(state.ml, "total_camera_ticks", 0)) / total_ticks
    door_ratio_p = (
        float(getattr(state.ml, "left_door_closed_ticks", 0)) + float(getattr(state.ml, "right_door_closed_ticks", 0))
    ) / (2.0 * total_ticks)

    cam_heavy = (state.ml.ema_monitor_up > 0.60) or (cam_ratio_p > 0.60)
    door_heavy = (((state.ml.ema_left_door_closed + state.ml.ema_right_door_closed) * 0.5) > 0.55) or (door_ratio_p > 0.55)
    return str((1 if cam_heavy else 0) + (2 if door_heavy else 0))


def _ml_action_bias(state: GameState, anims: Animatronics, action: str) -> float:
    """Sesgo (0.70..1.30 aprox) basado en stats persistidas del jugador.

    Esto NO reemplaza el aprendizaje del bandit; solo ayuda a que use mejor
    los datos del usuario (cámaras/puertas/luces) para decidir a quién presionar.
    """

    base = _ml_base_action(action)
    is_retreat = isinstance(action, str) and action.endswith("_retreat")
    total_ticks = float(max(1, int(getattr(state.ml, "total_ticks", 0))))
    total_cam = float(max(1, int(getattr(state.ml, "total_camera_ticks", 0))))
    cam_ticks = getattr(state.ml, "camera_ticks", {}) or {}

    pirate_share = 0.0
    if isinstance(cam_ticks, dict):
        pirate_share = float(cam_ticks.get("Pirate Cove", 0)) / total_cam

    # Atención lado izq/der (toggles como proxy de vigilancia)
    left_att = float(getattr(state.ml, "left_door_toggles", 0) + getattr(state.ml, "left_light_toggles", 0))
    right_att = float(getattr(state.ml, "right_door_toggles", 0) + getattr(state.ml, "right_light_toggles", 0))
    att_total = max(1.0, left_att + right_att)
    left_share = left_att / att_total
    right_share = right_att / att_total

    # Puertas cerradas por tick como proxy de "door-heavy" persistido.
    door_ratio = (
        float(getattr(state.ml, "left_door_closed_ticks", 0)) + float(getattr(state.ml, "right_door_closed_ticks", 0))
    ) / (2.0 * total_ticks)

    bias = 1.0

    # --- Táctica en tiempo real ("ajedrez" simple) ---
    # Idea: si un lado está bien defendido (puerta cerrada), cambiamos presión al otro.
    # Si hay oportunidad inmediata (anim en puerta con puerta abierta), priorizamos.
    left_open = bool(state.office.door1open)
    right_open = bool(state.office.door2open)
    monitor_up = bool(state.office.monitor_up)

    # Acciones de "retreat": queremos que se consideren justamente cuando un
    # animatrónico está bloqueado por una puerta cerrada (recolocar piezas).
    # Importante: evitamos aplicar los castigos de "no empujar el lado defendido".
    if is_retreat:
        rbias = 1.0
        if base == "bonnie":
            if (not left_open) and anims.bonnie.in_room >= 8:
                rbias *= 1.25
            else:
                rbias *= 0.70
        elif base == "chicka":
            if (not right_open) and anims.chicka.in_room >= 8:
                rbias *= 1.25
            else:
                rbias *= 0.70
        elif base == "freddy":
            if (not right_open) and anims.freddy.in_room >= 4:
                rbias *= 1.25
            else:
                rbias *= 0.70

        # Clamp defensivo.
        if rbias < 0.55:
            return 0.55
        if rbias > 1.35:
            return 1.35
        return float(rbias)

    # Cambiar presión por defensa actual ("fork" básico)
    if not left_open:
        if base == "bonnie":
            bias *= 0.80
        elif base in {"chicka", "freddy", "foxy"}:
            bias *= 1.06

    if not right_open:
        if base in {"chicka", "freddy"}:
            bias *= 0.80
        elif base in {"bonnie", "foxy"}:
            bias *= 1.06

    # Oportunidad inmediata / bloqueo en puerta
    if base == "bonnie" and anims.bonnie.in_room >= 8:
        if left_open and monitor_up:
            # Bonnie puede matar si está en puerta, puerta abierta y monitor arriba.
            bias *= 1.28
        elif not left_open:
            # Si la puerta está cerrada, empujarlo suele ser desperdicio (retrocede).
            bias *= 0.58

    if base.startswith("chicka") and anims.chicka.in_room >= 8:
        if right_open:
            # Chicka en puerta con puerta abierta es alta presión.
            bias *= 1.18
        else:
            # Con puerta cerrada, tick1/tick2 tienden a retirarla.
            bias *= 0.62

    if base == "freddy" and anims.freddy.in_room >= 4:
        if right_open:
            # Freddy mata en in_room==4 si la puerta derecha está abierta.
            bias *= 1.25
        else:
            # Con puerta cerrada, su tick lo hace retroceder.
            bias *= 0.60

    if base == "foxy":
        # Foxy es malo si el usuario mira Pirate Cove; bueno si el monitor está abajo.
        if monitor_up:
            bias *= 0.92
        else:
            bias *= 1.06

    # Si el usuario mira mucho Pirate Cove, Foxy se vuelve peor (no avanza si lo miran).
    # Bajamos prioridad de Foxy en ese perfil.
    if base == "foxy":
        if pirate_share > 0.35:
            bias *= 0.78
        if state.office.monitor_up and state.flags.camera_location == "Pirate Cove":
            bias *= 0.60
        # Si recientemente cambió a Pirate Cove, también bajamos un poco.
        if isinstance(state.ml.event_log, list) and state.ml.event_log:
            for ev in reversed(state.ml.event_log[-25:]):
                if isinstance(ev, dict) and ev.get("type") == "camera":
                    if ev.get("to") == "Pirate Cove":
                        bias *= 0.75
                    break

    # Si el jugador vigila mucho el lado izquierdo, Bonnie suele rendir peor.
    if base == "bonnie" and left_share > 0.60:
        bias *= 0.82

    # Si vigila poco el lado derecho, Chicka tiende a ser más efectiva.
    if base == "chicka" and right_share < 0.45:
        bias *= 1.15
    elif base == "chicka" and right_share > 0.65:
        bias *= 0.85

    # Freddy castiga cuando el usuario depende mucho de puertas (sobre todo derecha).
    if base == "freddy":
        if door_ratio > 0.55:
            bias *= 1.12
        if right_share > 0.60:
            bias *= 0.92

    # Clamp defensivo.
    if bias < 0.55:
        return 0.55
    if bias > 1.35:
        return 1.35
    return float(bias)


def _ml_base_action(action: str) -> str:
    """Normaliza acciones variantes a su animatrónico base.

    Ejemplos:
    - bonnie_rush -> bonnie
    - chicka_drain -> chicka
    """

    if not isinstance(action, str):
        return ""
    if action.startswith("bonnie"):
        return "bonnie"
    if action.startswith("chicka"):
        return "chicka"
    if action.startswith("freddy"):
        return "freddy"
    if action.startswith("foxy"):
        return "foxy"
    return action


def _ml_ensure_priors(state: GameState) -> None:
    # Priors (α=1, β=1) => uniforme (sin sesgo inicial).
    # Incluimos variantes "especiales" que el modo ML puede disparar en cualquier noche.
    actions = (
        "bonnie",
        "bonnie_rush",  # estilo Noche 3: aviso + salto a puerta (con delay)
        "bonnie_retreat",  # jugada táctica: recolocar si está bloqueado en puerta izq
        "chicka",
        "chicka_drain",  # estilo Noche 3: tick1 + nose.wav + pequeño drenaje
        "chicka_retreat",  # jugada táctica: recolocar si está bloqueado en puerta der
        "freddy",
        "freddy_retreat",  # jugada táctica: retroceder si puerta der cerrada (in_room==4)
        "foxy",
    )
    for bucket in ("0", "1", "2", "3"):
        b = state.ml.bandit.get(bucket)
        if b is None:
            b = {}
            state.ml.bandit[bucket] = b
        for a in actions:
            if a not in b:
                b[a] = [1.0, 1.0]


def _ml_mark_pending(state: GameState, anims: Animatronics, *, bucket: str, action: str, horizon_ticks: int = 1200) -> None:
    """Registra un evento de aprendizaje pendiente.

    Guardamos una "foto" del estado para calcular recompensa mixta:
    - drenaje de energía
    - acercamiento a puerta (según animatrónico)
    - pérdida del jugador (si ocurre en la ventana)
    """

    # Nota: sobrescribimos el pending anterior para mantenerlo simple.
    base_action = _ml_base_action(action)
    state.ml.pending = {
        "bucket": bucket,
        "action": action,
        "base_action": base_action,
        "start_tick": int(state.ml.ticks_in_run),
        "horizon": int(max(1, horizon_ticks)),
        "start_power": float(state.office.power_remaining),
        "start_door1open": bool(state.office.door1open),
        "start_door2open": bool(state.office.door2open),
        "start_door_bonus": float(_ml_door_bonus(base_action, anims)),
        "start": {
            "bonnie": int(anims.bonnie.in_room),
            "chicka": int(anims.chicka.in_room),
            "freddy": int(anims.freddy.in_room),
            "foxy": int(anims.foxy.stage),
        },
    }


def _ml_progress_value(action: str, anims: Animatronics) -> float:
    """Devuelve un progreso [0..1] de qué tan cerca está el animatrónico de la puerta."""

    action = _ml_base_action(action)
    if action == "bonnie":
        return max(0.0, min(1.0, float(min(anims.bonnie.in_room, 8)) / 8.0))
    if action == "chicka":
        return max(0.0, min(1.0, float(min(anims.chicka.in_room, 8)) / 8.0))
    if action == "freddy":
        # En este port, el estado crítico de Freddy está alrededor de in_room==4.
        return max(0.0, min(1.0, float(min(anims.freddy.in_room, 4)) / 4.0))
    if action == "foxy":
        return max(0.0, min(1.0, float(min(anims.foxy.stage, 3)) / 3.0))
    return 0.0


def _ml_door_bonus(action: str, anims: Animatronics) -> float:
    """Bonificación si ya está "en puerta" (presión inmediata)."""

    action = _ml_base_action(action)
    if action == "bonnie":
        return 1.0 if anims.bonnie.in_room >= 8 else 0.0
    if action == "chicka":
        return 1.0 if anims.chicka.in_room >= 8 else 0.0
    if action == "freddy":
        return 1.0 if anims.freddy.in_room >= 4 else 0.0
    if action == "foxy":
        return 1.0 if anims.foxy.stage >= 3 else 0.0
    return 0.0


def _ml_choose_bonnie_room_n3(state: GameState, anims: Animatronics) -> int:
    """Pick Bonnie's next room in Night 3 with simple coordination strategy.

    Goals:
    - Avoid purely linear/random movement.
    - Sync pressure timing with Chicka when possible.
    - Adapt to door/camera defense patterns.
    """

    chi = int(max(0, min(8, anims.chicka.in_room)))
    bon = int(max(0, min(8, anims.bonnie.in_room)))
    left_open = bool(state.office.door1open)
    right_open = bool(state.office.door2open)

    watch_west = bool(state.office.monitor_up) and state.flags.camera_location in {
        "West Hall A",
        "West Hall B",
        "Supply Closet",
        "Backstage",
    }

    # Base synchronization: mirror Chicka distance to door.
    desired = max(1, min(7, chi if chi > 0 else 3))

    # If right side is already close, push Bonnie closer to create pincer pressure.
    if chi >= 6 and right_open and left_open:
        desired = max(desired, 6)

    # If left door is closed and Bonnie is already near door, prefer resetting to mid rooms.
    if (not left_open) and bon >= 7:
        desired = 4

    # Build weighted candidates around desired room plus tactical tweaks.
    rooms = [1, 2, 3, 4, 5, 6, 7]
    weights: list[float] = []
    for r in rooms:
        w = 1.0
        w += max(0, 3 - abs(r - desired)) * 1.2

        if left_open:
            if r in (6, 7):
                w += 0.8
        else:
            if r in (3, 4, 5):
                w += 0.9

        if chi >= 6 and r in (6, 7):
            w += 0.8
        if chi <= 3 and r in (2, 3, 4):
            w += 0.6

        # If player watches west cameras, be less obvious near left door.
        if watch_west and r in (6, 7):
            w *= 0.45

        weights.append(max(0.05, w))

    return int(random.choices(rooms, weights=weights, k=1)[0])


def _ml_resolve_pending(state: GameState, *, reward: float) -> None:
    """Actualiza el bandit con recompensa fraccional (0..1).

    Usamos actualización tipo pseudo-conteo:
    - α += reward
    - β += (1 - reward)

    Esto sigue siendo una Beta válida y permite "reward" mixto.
    """

    pending = state.ml.pending
    if not isinstance(pending, dict):
        state.ml.pending = None
        return

    bucket = str(pending.get("bucket", "0"))
    action = str(pending.get("action", ""))

    _ml_ensure_priors(state)
    params = state.ml.bandit.get(bucket, {}).get(action)
    if not (isinstance(params, list) and len(params) == 2):
        state.ml.pending = None
        return

    r = float(max(0.0, min(1.0, reward)))
    params[0] = float(params[0]) + r
    params[1] = float(params[1]) + (1.0 - r)

    state.ml.pending = None


def update_ml_ai(state: GameState, anims: Animatronics, *, assets_play) -> None:
    """Política ML online para presionar animatrónicos con estrategia.

    - Modelo: bandit (Thompson sampling) con Beta(α,β) por bucket y por acción.
    - Aprende en vivo: recompensa mixta (perder + acercamiento a puerta + drenaje de energía).
    - Persistencia: `progress.json` (ml_bandit).
    """

    if not state.flags.start_game:
        return
    if not state.flags.ml_ai:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return
    if state.timers.foxy_run_frame or state.timers.foxy_time:
        return

    _ml_ensure_priors(state)

    # Night 3 rule: if Bonnie hasn't reached the door for 45s, force the next
    # scheduled rush to go to door once.
    if state.flags.noche3:
        if anims.bonnie.in_room == 8:
            state.ml.bonnie_no_door_ticks = 0
        else:
            state.ml.bonnie_no_door_ticks += 1

    # Ejecutar la mecánica especial diferida de Bonnie (estilo Noche 3).
    # Se procesa aunque haya cooldown, porque la acción fue "programada" antes.
    if state.ml.bonnie_rush_ticks > 0:
        state.ml.bonnie_rush_ticks -= 1
        if state.ml.bonnie_rush_ticks <= 0:
            if state.flags.noche3:
                # Night 3 ML behavior:
                # - Normally, choose a strategic non-door room.
                # - If 45s passed without touching door, force a direct door move.
                if state.ml.bonnie_no_door_ticks >= 4500:
                    anims.bonnie.tick1(office=state.office)
                    state.ml.bonnie_no_door_ticks = 0
                else:
                    anims.bonnie.in_room = _ml_choose_bonnie_room_n3(state, anims)
                    anims.bonnie.player_death = False
            else:
                # Salto a puerta/ataque según puerta izquierda.
                anims.bonnie.tick1(office=state.office)
            state.ml.bonnie_rush_ticks = 0

    # Cooldown decrement
    if state.ml.nudge_cooldown > 0:
        state.ml.nudge_cooldown -= 1

    # Telemetry (own EMAs, independent from Advanced AI)
    state.ml.ticks_in_run += 1
    state.ml.total_ticks += 1
    alpha = 0.01
    state.ml.ema_monitor_up = _ema(state.ml.ema_monitor_up, 1.0 if state.office.monitor_up else 0.0, alpha=alpha)
    state.ml.ema_left_door_closed = _ema(state.ml.ema_left_door_closed, 0.0 if state.office.door1open else 1.0, alpha=alpha)
    state.ml.ema_right_door_closed = _ema(state.ml.ema_right_door_closed, 0.0 if state.office.door2open else 1.0, alpha=alpha)

    # Persisted aggregated user stats (only while ML is enabled)
    if state.office.monitor_up:
        state.ml.total_camera_ticks += 1
        loc = str(state.flags.camera_location)
        if loc:
            state.ml.camera_ticks[loc] = int(state.ml.camera_ticks.get(loc, 0)) + 1
            if state.ml.last_camera_location and loc != state.ml.last_camera_location:
                state.ml.camera_switches += 1
            state.ml.last_camera_location = loc
    else:
        # Clear edge tracker so raising the monitor doesn't count as a switch.
        state.ml.last_camera_location = ""

    if not state.office.door1open:
        state.ml.left_door_closed_ticks += 1
    if not state.office.door2open:
        state.ml.right_door_closed_ticks += 1
    if state.office.light1on:
        state.ml.left_light_on_ticks += 1
    if state.office.light2on:
        state.ml.right_light_on_ticks += 1

    # Resolver el pending por timeout usando recompensa mixta.
    if isinstance(state.ml.pending, dict):
        start_tick = int(state.ml.pending.get("start_tick", 0))
        horizon = int(state.ml.pending.get("horizon", 1))
        if (state.ml.ticks_in_run - start_tick) >= horizon:
            action = str(state.ml.pending.get("action", ""))
            base_action = str(state.ml.pending.get("base_action") or _ml_base_action(action))
            start_power = float(state.ml.pending.get("start_power", state.office.power_remaining))
            start_door1open = bool(state.ml.pending.get("start_door1open", True))
            start_door2open = bool(state.ml.pending.get("start_door2open", True))
            start_door_bonus = float(state.ml.pending.get("start_door_bonus", 0.0))
            start = state.ml.pending.get("start") or {}
            start_progress = 0.0
            if isinstance(start, dict) and base_action in start:
                # Convertimos el snapshot a progreso comparable.
                if base_action == "foxy":
                    start_progress = max(0.0, min(1.0, float(int(start.get(base_action, 0))) / 3.0))
                elif base_action == "freddy":
                    start_progress = max(0.0, min(1.0, float(min(int(start.get(base_action, 0)), 4)) / 4.0))
                else:
                    start_progress = max(0.0, min(1.0, float(min(int(start.get(base_action, 0)), 8)) / 8.0))

            cur_progress = _ml_progress_value(base_action, anims)
            proximity_gain = max(0.0, cur_progress - start_progress)
            door_now = _ml_door_bonus(base_action, anims)

            # Drenaje: normalizamos a ~15% como ventana "significativa".
            drained = max(0.0, float(start_power) - float(state.office.power_remaining))
            drain_score = max(0.0, min(1.0, drained / 15.0))

            # Recompensa mixta (sin pérdida explícita):
            # - acercarse a puerta pesa más
            # - drenar energía ayuda
            # - estar ya en puerta da bonus
            reward = (0.50 * proximity_gain) + (0.35 * drain_score) + (0.15 * door_now)

            # Si la acción fue "retreat" y logró recolocar (de puerta bloqueada -> fuera de puerta),
            # damos un pequeño bonus para que el bandit no la descarte por tener reward 0.
            if action.endswith("_retreat"):
                door_closed_at_start = False
                if base_action == "bonnie":
                    door_closed_at_start = (not start_door1open)
                elif base_action in {"chicka", "freddy"}:
                    door_closed_at_start = (not start_door2open)
                reposition = 1.0 if (door_closed_at_start and start_door_bonus >= 1.0 and door_now <= 0.0) else 0.0
                reward = min(1.0, float(reward) + (0.20 * reposition))
            _ml_resolve_pending(state, reward=reward)

    # Decide whether to attempt a nudge this tick.
    if state.ml.nudge_cooldown > 0:
        return

    # Performance proxy: if player is doing well (power above expected), pressure more.
    progress = 0.0
    if state.timers.game_timer > 0:
        progress = max(0.0, min(1.0, state.timers.game_timer / 360000.0))
    expected_power = 100.0 - (85.0 * progress)
    power_error = float(state.office.power_remaining) - expected_power
    # Map to 0..1 where >0.5 means "player ahead".
    perf = max(-1.0, min(1.0, power_error / 25.0))

    # Estrategia: presionar más cuando el jugador va sobrado y más tarde en la noche.
    # Ajuste pedido: más agresivo y con menos tiempo muerto.
    # Un poco más alto para que el modo ML se note sin depender de muchas partidas.
    base_prob = 0.00045 if state.office.monitor_up else 0.00030
    late = progress  # 0..1

    # Estimación rápida: si el bandit cree que hay una acción "buena", presionamos un poco más.
    bucket = _ml_bucket(state)
    bucket_params = state.ml.bandit.get(bucket, {})
    best_mean = 0.5
    for ab in bucket_params.values():
        if isinstance(ab, list) and len(ab) == 2 and (ab[0] + ab[1]) > 0:
            best_mean = max(best_mean, float(ab[0]) / float(ab[0] + ab[1]))

    prob = base_prob
    prob *= (0.30 + 0.70 * max(0.0, perf))
    prob *= (0.65 + 0.35 * late)
    prob *= (0.90 + 0.40 * max(0.0, min(1.0, (best_mean - 0.5) * 2.0)))
    prob = min(prob, 0.0030)  # tope de seguridad (más alto para que se note)
    if random.random() >= prob:
        return

    def can_use(label: str) -> bool:
        """En modo ML, la IA puede usar cualquier animatrónico.

        Única excepción: en Custom Night respetamos los sliders (si están en 0,
        no se usa ese animatrónico).
        """

        if state.flags.custom:
            if label == "bonnie":
                return state.menu.numbon > 0
            if label == "chicka":
                return state.menu.numchick > 0
            if label == "freddy":
                return state.menu.numfred > 0
            if label == "foxy":
                return state.menu.numfox > 0
            return False

        return label in {"bonnie", "chicka", "freddy", "foxy"}

    def positions_valid() -> bool:
        if not (0 <= anims.bonnie.in_room <= 9):
            return False
        if not (0 <= anims.chicka.in_room <= 9):
            return False
        if not (0 <= anims.freddy.in_room <= 5):
            return False
        if not (0 <= anims.foxy.stage <= 3):
            return False

        occ: dict[int, int] = {}
        for room in (anims.bonnie.in_room, anims.chicka.in_room, anims.freddy.in_room):
            if 1 <= room <= 8:
                occ[room] = occ.get(room, 0) + 1
                if occ[room] > 1:
                    return False
        return True

    def attempt(label: str, fn) -> bool:
        if not can_use(label):
            return False

        prev = (
            anims.bonnie.in_room,
            anims.bonnie.player_death,
            anims.chicka.in_room,
            anims.chicka.player_death,
            anims.freddy.in_room,
            anims.freddy.player_death,
            anims.foxy.stage,
            anims.foxy.player_death,
            float(state.office.power_remaining),
        )

        fn()

        if positions_valid():
            return True

        (
            anims.bonnie.in_room,
            anims.bonnie.player_death,
            anims.chicka.in_room,
            anims.chicka.player_death,
            anims.freddy.in_room,
            anims.freddy.player_death,
            anims.foxy.stage,
            anims.foxy.player_death,
            state.office.power_remaining,
        ) = prev
        return False

    # Pick an action ordering using Thompson sampling in this bucket.
    # En modo ML, la IA puede usar "acciones" normales y especiales sin depender de la noche.
    bucket_params = state.ml.bandit.get(bucket, {})
    candidates: list[tuple[float, str]] = []
    all_actions = (
        "bonnie",
        "bonnie_rush",
        "bonnie_retreat",
        "chicka",
        "chicka_drain",
        "chicka_retreat",
        "freddy",
        "freddy_retreat",
        "foxy",
    )
    for action in all_actions:
        base = _ml_base_action(action)
        if not can_use(base):
            continue

        # Usar stats persistidas/log para sesgar decisiones.
        ab = bucket_params.get(action, [1.0, 1.0])
        score = _beta_thompson_score(float(ab[0]), float(ab[1]))
        score = min(1.0, score * _ml_action_bias(state, anims, action))
        candidates.append((score, action))

    if not candidates:
        return
    candidates.sort(reverse=True)

    # Diversidad/exploración:
    # A veces no intentamos estrictamente el mejor score, sino que probamos primero
    # acciones con poca experiencia (α+β cerca del prior). Esto evita colapsar en un
    # solo animatrónico (p.ej. solo Bonnie) especialmente al inicio.
    explore_prob = 0.18 + 0.22 * (1.0 - late)  # ~0.40 al inicio, ~0.18 al final
    confidence = max(0.0, min(1.0, (best_mean - 0.5) * 2.0))  # 0..1
    explore_prob *= (1.15 - 0.30 * confidence)
    explore_prob = max(0.08, min(0.45, explore_prob))

    action_order = [action for _, action in candidates]
    if len(action_order) > 1 and random.random() < explore_prob:
        weights: list[float] = []
        for action in action_order:
            ab = bucket_params.get(action, [1.0, 1.0])
            a = float(ab[0])
            b = float(ab[1])
            trials = max(0.0, (a + b) - 2.0)
            # Más peso a lo menos probado; evita pesos 0.
            weights.append(1.0 / (1.0 + trials))

        first = random.choices(action_order, weights=weights, k=1)[0]
        rest = [a for a in action_order if a != first]
        random.shuffle(rest)
        action_order = [first, *rest]

    def chicka_tick2() -> tuple[bool, bool]:
        """(ok, moved) usando el comportamiento estándar tick2."""

        before = anims.chicka.in_room
        ok = attempt(
            "chicka",
            lambda: anims.chicka.tick2(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        )
        return ok, (ok and anims.chicka.in_room != before)

    def chicka_tick1() -> tuple[bool, bool]:
        """(ok, moved) usando tick1 (drena un poco y tiene nose.wav si se movió)."""

        moved = False

        def do() -> None:
            nonlocal moved
            moved = anims.chicka.tick1(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            )

        ok = attempt("chicka", do)
        return ok, moved

    # Try actions in the chosen order.
    # Importante: si una acción no produce *ningún* cambio (no-op), la tratamos como fallo
    # y probamos otra, para no desperdiciar el nudge en cosas que aún no pueden moverse.
    for action in action_order:
        ok = False
        moved = False
        base = _ml_base_action(action)

        if action == "bonnie":
            before = anims.bonnie.in_room
            ok = attempt(
                "bonnie",
                lambda: anims.bonnie.tick2(
                    office=state.office,
                    chicka_in_room=anims.chicka.in_room,
                    freddy_in_room=anims.freddy.in_room,
                ),
            )
            moved = ok and (anims.bonnie.in_room != before)
        elif action == "bonnie_rush":
            # Mecánica especial tipo Noche 3:
            # 1) reproduce 10sec.wav como aviso (si no está en puerta)
            # 2) programa el salto a puerta en ~10s (1000 ticks)
            if state.ml.bonnie_rush_ticks <= 0:
                if anims.bonnie.in_room != 8:
                    assets_play("10sec.wav")
                state.ml.bonnie_rush_ticks = 1000
                ok = True
                moved = True  # cuenta como acción efectiva (programa un evento)
            else:
                ok = False
        elif action == "bonnie_retreat":
            def do() -> None:
                # Solo cuando está bloqueado por puerta izquierda cerrada.
                if anims.bonnie.in_room == 8 and (not state.office.door1open):
                    anims.bonnie.in_room = 4
                    anims.bonnie.player_death = False

            before = anims.bonnie.in_room
            ok = attempt("bonnie", do)
            moved = ok and (anims.bonnie.in_room != before)
        elif action == "chicka":
            ok, moved = chicka_tick2()
        elif action == "chicka_drain":
            ok, moved = chicka_tick1()
            if ok and moved:
                assets_play("nose.wav")
        elif action == "chicka_retreat":
            def do() -> None:
                # Solo cuando está bloqueada por puerta derecha cerrada.
                if anims.chicka.in_room == 8 and (not state.office.door2open):
                    anims.chicka.in_room = 1 + int(random.random() * 7)
                    anims.chicka.player_death = False

            before = anims.chicka.in_room
            ok = attempt("chicka", do)
            moved = ok and (anims.chicka.in_room != before)
        elif action == "freddy":
            before = anims.freddy.in_room
            ok = attempt(
                "freddy",
                lambda: anims.freddy.tick(
                    office=state.office,
                    chicka_in_room=anims.chicka.in_room,
                    bonnie_in_room=anims.bonnie.in_room,
                ),
            )
            # Freddy delata su movimiento con risa.
            moved = ok and (anims.freddy.in_room != before)
            if moved:
                assets_play("laught.wav")
        elif action == "freddy_retreat":
            def do() -> None:
                # Freddy está "en puerta" cuando in_room==4. Si la puerta derecha está
                # cerrada, lo hacemos retroceder a 3 (misma regla del tick base).
                if anims.freddy.in_room == 4 and (not state.office.door2open):
                    anims.freddy.in_room = 3
                    anims.freddy.player_death = False

            before = anims.freddy.in_room
            ok = attempt("freddy", do)
            moved = ok and (anims.freddy.in_room != before)
        elif action == "foxy":
            advanced = False

            def do() -> None:
                nonlocal advanced
                advanced = anims.foxy.tick(
                    office=state.office,
                    camera_location=state.flags.camera_location,
                )

            ok = attempt("foxy", do)
            # Foxy delata avance con tatan.wav.
            if ok and advanced:
                assets_play("tatan.wav")
            moved = ok and advanced

        # Si no hubo movimiento, no gastamos el nudge en esto.
        if ok and (not moved):
            continue

        if ok and moved:
            # Cooldown dinámico: si el jugador va muy sobrado, se permite presionar más seguido.
            if perf > 0.6:
                state.ml.nudge_cooldown = random.randint(300, 750)
            else:
                state.ml.nudge_cooldown = random.randint(420, 950)

            # Horizon más corto para aprender más rápido; el rush de Bonnie requiere más ventana.
            horizon = 900
            if action == "bonnie_rush":
                horizon = 1400
            _ml_mark_pending(state, anims, bucket=bucket, action=action, horizon_ticks=horizon)
            return


def _clamp_int(value: float, lo: int, hi: int) -> int:
    if value < lo:
        return lo
    if value > hi:
        return hi
    return int(value)


def update_advanced_ai(state: GameState, anims: Animatronics, *, assets_play) -> None:
    """Lightweight online learning from player actions.

    Signals used (examples):
    - tiempo con el monitor arriba
    - tiempo por cámara seleccionada
    - puertas cerradas / luces
    - ritmo de gasto de energía

    Output: updates `state.ai.learned_offset_*` continuously.
    """

    if not state.flags.start_game:
        return
    if not state.flags.advanced_ai:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    # Confusion SFX: misleading animatronic cues.
    # Must not spam: strong cooldown + scale probability with learned performance.
    if state.ai.confuse_sfx_cooldown > 0:
        state.ai.confuse_sfx_cooldown -= 1
    else:
        perf = max(0.0, float(state.ai.last_difficulty_signal))  # only when player is doing well
        base = 0.00025 if state.office.monitor_up else 0.00010
        prob = base * (0.25 + 0.75 * perf)
        if random.random() < prob:
            assets_play(random.choice(["tatan.wav", "laught.wav", "nose.wav"]))
            state.ai.confuse_sfx_cooldown = random.randint(900, 1600)

    # Movement nudges: Advanced AI can occasionally trigger *one* extra animatronic tick,
    # driven by what it learned from the player's style. This is gated heavily to respect
    # gameplay restrictions and to avoid SFX spam.
    if state.ai.move_nudge_cooldown > 0:
        state.ai.move_nudge_cooldown -= 1

    ai = state.ai
    ai.ticks_in_run += 1

    # Telemetry update (online EMAs)
    alpha = 0.01  # ~1s half-life-ish at 10ms ticks
    ai.ema_monitor_up = _ema(ai.ema_monitor_up, 1.0 if state.office.monitor_up else 0.0, alpha=alpha)
    ai.ema_left_door_closed = _ema(ai.ema_left_door_closed, 0.0 if state.office.door1open else 1.0, alpha=alpha)
    ai.ema_right_door_closed = _ema(ai.ema_right_door_closed, 0.0 if state.office.door2open else 1.0, alpha=alpha)
    ai.ema_left_light_on = _ema(ai.ema_left_light_on, 1.0 if state.office.light1on else 0.0, alpha=alpha)
    ai.ema_right_light_on = _ema(ai.ema_right_light_on, 1.0 if state.office.light2on else 0.0, alpha=alpha)

    # Camera time distribution
    cam_switched = 0.0
    if state.office.monitor_up:
        loc = state.flags.camera_location
        ai.camera_ticks[loc] = ai.camera_ticks.get(loc, 0) + 1
        ai.total_camera_ticks += 1
        if loc != ai.last_camera_location:
            ai.last_camera_location = loc
            cam_switched = 1.0

    ai.ema_camera_switch_rate = _ema(ai.ema_camera_switch_rate, cam_switched, alpha=alpha)

    # Power drain per tick
    drain = max(0.0, float(ai.last_power_remaining) - float(state.office.power_remaining))
    ai.last_power_remaining = float(state.office.power_remaining)
    ai.ema_power_drain_per_tick = _ema(ai.ema_power_drain_per_tick, drain, alpha=alpha)

    # Learning step every ~5 seconds
    ai.ticks_since_learn += 1
    if ai.ticks_since_learn < 500:
        return
    ai.ticks_since_learn = 0

    # "Performance" proxy: compare current power vs expected power at this time.
    # If player is very efficient (power above expected), we gently increase difficulty.
    # If player is struggling (power below expected), we gently decrease difficulty.
    progress = 0.0
    if state.timers.game_timer > 0:
        progress = max(0.0, min(1.0, state.timers.game_timer / 360000.0))

    # Expect to end around ~15% power if playing "normal".
    expected_power = 100.0 - (85.0 * progress)
    power_error = float(state.office.power_remaining) - expected_power
    difficulty_signal = max(-1.0, min(1.0, power_error / 25.0))
    ai.last_difficulty_signal = float(difficulty_signal)

    lr = 0.35
    ai.learned_offset_common += lr * difficulty_signal
    # Foxy aggression is inverted in this port: lower ia => more advances.
    ai.learned_offset_foxy -= lr * difficulty_signal

    # Style adaptation (camera-heavy -> pressure Foxy a bit more)
    if ai.ema_monitor_up > 0.60:
        ai.learned_offset_foxy -= 0.15
    if (ai.ema_left_door_closed + ai.ema_right_door_closed) * 0.5 > 0.55:
        ai.learned_offset_common += 0.10

    # Clamp learning so it never runs away.
    ai.learned_offset_common = max(-3.0, min(3.0, ai.learned_offset_common))
    ai.learned_offset_foxy = max(-3.0, min(3.0, ai.learned_offset_foxy))

    # After learning update, optionally apply a single movement nudge.
    if (not state.flags.ml_ai) and ai.move_nudge_cooldown <= 0 and ai.last_difficulty_signal > 0.35:
        _advanced_ai_nudge_movement(state, anims)


def _advanced_ai_nudge_movement(state: GameState, anims: Animatronics) -> None:
    """Trigger a single extra animatronic movement tick.

    Constraints:
    - Only when Advanced AI is enabled.
    - Never during transitions, win/death, power out, or Foxy cutscenes.
    - Strong cooldown so it can't spam.
    - Decision uses learned style signals (monitor/doors) + learned difficulty signal.
    """

    if not state.flags.advanced_ai:
        return
    if not state.flags.start_game:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return
    if state.timers.foxy_run_frame or state.timers.foxy_time:
        return

    ai = state.ai
    perf = float(ai.last_difficulty_signal)
    if perf <= 0.35:
        return

    # Cooldown: 12-22 seconds (Java ticks). Scales slightly with performance.
    lo = 1200
    hi = 2200
    bonus = int(200 * min(1.0, max(0.0, perf)))
    ai.move_nudge_cooldown = random.randint(lo, hi) + bonus

    # Decide who to pressure based on player's learned style.
    cam_heavy = ai.ema_monitor_up > 0.60
    door_heavy = ((ai.ema_left_door_closed + ai.ema_right_door_closed) * 0.5) > 0.55

    def can_use(label: str) -> bool:
        # Respect per-night rules from update_animatronics.
        if state.flags.custom:
            if label == "bonnie":
                return state.menu.numbon > 0
            if label == "chicka":
                return state.menu.numchick > 0
            if label == "freddy":
                return state.menu.numfred > 0
            if label == "foxy":
                return state.menu.numfox > 0
            return False

        if state.flags.noche1:
            return label in {"bonnie", "chicka"}
        if state.flags.noche2:
            return label in {"freddy", "foxy"}
        if state.flags.noche3:
            return label in {"bonnie", "chicka"}
        if state.flags.noche4:
            return label in {"bonnie", "chicka", "freddy", "foxy"}
        return False

    def positions_valid() -> bool:
        # Validate bounds
        if not (0 <= anims.bonnie.in_room <= 9):
            return False
        if not (0 <= anims.chicka.in_room <= 9):
            return False
        if not (0 <= anims.freddy.in_room <= 5):
            return False
        if not (0 <= anims.foxy.stage <= 3):
            return False

        # Prevent stacking in normal rooms (1..8). Allow duplicates at 0 (stage) and 9 (attack state).
        occ: dict[int, int] = {}
        for room in (anims.bonnie.in_room, anims.chicka.in_room, anims.freddy.in_room):
            if 1 <= room <= 8:
                occ[room] = occ.get(room, 0) + 1
                if occ[room] > 1:
                    return False
        return True

    def attempt(label: str, fn) -> bool:
        if not can_use(label):
            return False

        prev = (
            anims.bonnie.in_room,
            anims.bonnie.player_death,
            anims.chicka.in_room,
            anims.chicka.player_death,
            anims.freddy.in_room,
            anims.freddy.player_death,
            anims.foxy.stage,
            anims.foxy.player_death,
            float(state.office.power_remaining),
        )

        fn()

        if positions_valid():
            return True

        (
            anims.bonnie.in_room,
            anims.bonnie.player_death,
            anims.chicka.in_room,
            anims.chicka.player_death,
            anims.freddy.in_room,
            anims.freddy.player_death,
            anims.foxy.stage,
            anims.foxy.player_death,
            state.office.power_remaining,
        ) = prev
        return False

    # Prefer Foxy pressure when the player is camera-heavy.
    if cam_heavy and state.office.monitor_up and state.flags.camera_location != "Pirate Cove":
        if anims.foxy.stage < 3:
            if attempt(
                "foxy",
                lambda: anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location),
            ):
                return

    # Si no hay oportunidad inmediata, presionar el lado abierto (obliga al jugador a reaccionar).
    # Usamos variantes tick2 porque ya respetan restricciones de puerta/cámara.
    if state.office.door1open and (not state.office.door2open):
        if attempt(
            "bonnie",
            lambda: anims.bonnie.tick2(
                office=state.office,
                chicka_in_room=anims.chicka.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        ):
            return
    if state.office.door2open and (not state.office.door1open):
        if attempt(
            "chicka",
            lambda: anims.chicka.tick2(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        ):
            return

    # Si ambas puertas están abiertas, elegimos según hábitos del jugador.
    if state.office.door1open and state.office.door2open:
        if door_heavy:
            if attempt(
                "freddy",
                lambda: anims.freddy.tick(
                    office=state.office,
                    chicka_in_room=anims.chicka.in_room,
                    bonnie_in_room=anims.bonnie.in_room,
                ),
            ):
                return
        else:
            # Pequeño sesgo hacia Bonnie cuando el jugador no es "door-heavy".
            if attempt(
                "bonnie",
                lambda: anims.bonnie.tick2(
                    office=state.office,
                    chicka_in_room=anims.chicka.in_room,
                    freddy_in_room=anims.freddy.in_room,
                ),
            ):
                return

        # Fallback: si el objetivo preferido no pudo moverse (restricciones/colisiones), probamos otro.
        if attempt(
            "chicka",
            lambda: anims.chicka.tick2(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        ):
            return
        if state.office.monitor_up and state.flags.camera_location != "Pirate Cove" and anims.foxy.stage < 3:
            if attempt(
                "foxy",
                lambda: anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location),
            ):
                return
        return

    # If both doors are closed, don't nudge: it's not informative and can feel unfair.
    return


def _apply_advanced_ai_ias(
    state: GameState,
    *,
    base_bonnie: int,
    base_chicka: int,
    base_freddy: int,
    base_foxy: int,
) -> tuple[int, int, int, int]:
    # Apply learned offsets whenever they exist (saved progression), so the
    # learned aggression carries across all nights. The `advanced_ai` flag
    # still controls live learning + extra behaviors (SFX, etc.).
    has_model = (abs(state.ai.learned_offset_common) > 1e-6) or (abs(state.ai.learned_offset_foxy) > 1e-6)
    if (not state.flags.advanced_ai) and (not has_model):
        return base_bonnie, base_chicka, base_freddy, base_foxy

    common = state.ai.learned_offset_common
    foxy_off = state.ai.learned_offset_foxy

    bonnie = _clamp_int(round(base_bonnie + common), 0, 20)
    chicka = _clamp_int(round(base_chicka + common), 0, 20)
    freddy = _clamp_int(round(base_freddy + common), 0, 20)

    # Avoid driving Foxy to 0 (would become "always advance") unless the base is already 0 (custom).
    foxy_min = 0 if base_foxy == 0 else 1
    foxy = _clamp_int(round(base_foxy + foxy_off), foxy_min, 20)
    return bonnie, chicka, freddy, foxy


@dataclass(slots=True)
class JavaTickStepper:
    """Converts real dt milliseconds to Java-style 10ms ticks."""

    carry_ms: int = 0

    def advance(self, dt_ms: int, *, java_tick_ms: int) -> int:
        self.carry_ms += dt_ms
        ticks = self.carry_ms // java_tick_ms
        self.carry_ms = self.carry_ms % java_tick_ms
        return int(ticks)


def decrease_power(state: GameState) -> None:
    usage = state.office.usage

    # Global tuning knob for how fast the battery drains.
    # Lower => less energy consumption (applies to all modes, including Advanced AI).
    drain_scale = 0.55

    # Port of Office.descreasepower() but driven by actual usage.
    if usage == 0:
        if not state.flags.nightmare:
            base_drain = 0.0
        else:
            base_drain = 0.1
    elif usage == 1:
        base_drain = 0.5
    elif usage == 2:
        base_drain = 1.0
    elif usage == 3:
        base_drain = 2.0
    elif usage == 4:
        base_drain = 2.3
    else:
        base_drain = 2.5

    state.office.power_remaining -= base_drain * drain_scale

    if state.office.power_remaining < 0:
        state.office.power_remaining = 0.0


def update_menu_transition(state: GameState, *, assets_play) -> None:
    if not state.flags.start_clicked:
        return

    state.timers.news_timer += 1
    if state.timers.news_timer >= 300:
        state.timers.news_timer = 0
        state.flags.start_game = True
        state.flags.start_clicked = False
        reset_advanced_ai_run(state)
        assets_play("blip.wav")


def update_menu_background(state: GameState, *, ticks_per_frame: int = 30) -> None:
    """Animate the main menu background while on the main screen.

    The original Java version flashes different menu backgrounds occasionally.
    The user requested a continuous cycle: 431 -> 440 -> 441 -> 442 -> repeat.

    ticks_per_frame is in Java ticks (10ms each). Default 30 => ~300ms/frame.
    """

    if state.flags.if_loading:
        return
    if state.flags.lose_screen:
        return
    if state.flags.start_game:
        return
    if state.menu.costom1:
        return

    state.timers.menu_bg_tick += 1
    if state.timers.menu_bg_tick < max(1, int(ticks_per_frame)):
        return

    state.timers.menu_bg_tick = 0
    state.timers.menu_bg_frame = (state.timers.menu_bg_frame + 1) % 4


def update_startup_loading(state: GameState, *, duration_ticks: int = 100) -> None:
    """Show the initial loading screen (jump.jpg) briefly, then enter the menu.

    Java's Window.paintComponent draws the loading image once and flips the flag
    off immediately. In pygame we give it a short, deterministic duration so it
    is visible and feels like a startup transition.

    duration_ticks is in Java ticks (10ms each): 100 ticks ~= 1 second.
    """

    if not state.flags.if_loading:
        return

    # If for any reason we already entered gameplay, do not keep loading.
    if state.flags.start_game:
        state.flags.if_loading = False
        state.timers.startup_loading_ticks = 0
        return

    state.timers.startup_loading_ticks += 1
    if state.timers.startup_loading_ticks >= duration_ticks:
        state.flags.if_loading = False
        state.timers.startup_loading_ticks = 0


def update_monitor_transition(state: GameState) -> None:
    if not state.flags.start_game:
        return
    if not state.flags.monitor_transition:
        return

    # Advance one pantalla frame every 2 Java ticks (~20ms)
    state.timers.monitor_tick += 1
    if state.timers.monitor_tick < 2:
        return
    state.timers.monitor_tick = 0

    if state.flags.monitor_target_up:
        state.timers.monitor_frame += 1
        if state.timers.monitor_frame > 7:
            state.flags.monitor_transition = False
            state.office.monitor_up = True
            state.timers.monitor_frame = 0
        return

    # closing
    state.timers.monitor_frame -= 1
    if state.timers.monitor_frame < 1:
        state.flags.monitor_transition = False
        state.office.monitor_up = False
        state.timers.monitor_frame = 0


def update_camera_static(state: GameState, *, assets_stop=None) -> None:
    if not state.flags.start_game:
        return
    if state.timers.static_remaining <= 0:
        return

    state.timers.static_tick += 1
    if state.timers.static_tick >= 2:
        state.timers.static_tick = 0
        state.timers.static_frame += 1
        if state.timers.static_frame > 8:
            state.timers.static_frame = 1
        state.timers.static_remaining -= 1

        # Static2.wav is fairly long; stop it when the visual static finishes.
        if state.timers.static_remaining <= 0 and assets_stop is not None:
            assets_stop("Static2.wav")


def update_camera_pan(state: GameState) -> None:
    """Port of Java's cameraPosition auto-pan (Main.run).

    Java behavior:
    - cameraPosition moves 0..limit (limit=200) by 1 each 10ms tick.
    - When it reaches either end, it waits 2000ms before reversing.
    - Only runs while the monitor is up (and not in transitions/death/etc).
    """

    if not state.flags.start_game:
        return
    if not state.office.monitor_up:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    limit = 200
    pos = state.flags.camera_position
    timer_ms = state.timers.camera_pan_timer_ms
    reversed_dir = state.timers.camera_pan_reversed

    # Clamp in case anything drifted.
    if pos < 0:
        pos = 0
    elif pos > limit:
        pos = limit

    if pos == 0 and timer_ms == 2000:
        reversed_dir = False
        timer_ms = 0
    if pos == limit and timer_ms == 2000:
        reversed_dir = True
        timer_ms = 0

    if (not reversed_dir) and pos < limit:
        pos += 1
        timer_ms = 0
    elif reversed_dir and pos > 0:
        pos -= 1
        timer_ms = 0

    if pos == 0 and timer_ms != 2000:
        timer_ms = min(2000, timer_ms + 10)
    if pos == limit and timer_ms != 2000:
        timer_ms = min(2000, timer_ms + 10)

    state.flags.camera_position = pos
    state.timers.camera_pan_timer_ms = timer_ms
    state.timers.camera_pan_reversed = reversed_dir


def update_camera_interference(state: GameState) -> None:
    """Animate subtle camera interference while the monitor is up.

    Java cycles Window.Static 1..8 using a timer that increments up to 6, then
    advances the frame and resets (see Main.run: StaticTimer).

    Here we keep a separate animation for the *always-on* camera noise overlay
    (distinct from the stronger switch-static handled by update_camera_static).
    """

    if not state.flags.start_game:
        return
    if not state.office.monitor_up:
        # Keep it stable when the monitor is down.
        state.timers.camera_interference_tick = 0
        state.timers.camera_interference_offset_x = 0
        state.timers.camera_interference_offset_y = 0
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    state.timers.camera_interference_tick += 1
    if state.timers.camera_interference_tick < 6:
        return
    state.timers.camera_interference_tick = 0

    frame = state.timers.camera_interference_frame + 1
    if frame > 8:
        frame = 1
    state.timers.camera_interference_frame = frame

    # Tiny jitter helps sell the "distortion" effect.
    state.timers.camera_interference_offset_x = random.randint(-1, 1)
    state.timers.camera_interference_offset_y = random.randint(-1, 1)


def update_camera_blackout(state: GameState) -> None:
    """Decrements the short camera blackout timer."""

    if state.timers.camera_blackout_remaining > 0:
        state.timers.camera_blackout_remaining -= 1


def update_fan_animation(state: GameState) -> None:
    """Simple 3-frame fan animation (57/59/60) while in the office view."""

    if not state.flags.start_game:
        return
    if state.office.monitor_up:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    state.timers.fan_tick += 1
    # 4 Java ticks = 40ms per frame -> ~25fps for 3-frame loop.
    if state.timers.fan_tick < 4:
        return
    state.timers.fan_tick = 0
    state.timers.fan_frame = (state.timers.fan_frame + 1) % 3


def update_ambient_audio(state: GameState, *, assets_play, assets_stop) -> None:
    """Keep ambient/background sounds in sync with game state.

    Java uses AudioClip.play() guarded by booleans; we emulate the same idea but
    loop tracks so they don't end and we don't stack multiple instances.
    """

    desired_mode = ""
    if state.flags.if_loading:
        desired_mode = ""
    elif state.flags.lose_screen:
        desired_mode = ""
    elif not state.flags.start_game:
        desired_mode = "menu"
    elif state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        desired_mode = ""
    else:
        desired_mode = "game"

    if desired_mode == state.timers.ambient_mode:
        return

    # Stop everything we control when switching modes.
    for snd in ("Mainmenu1.wav", "Ambiance1.wav", "Ambience2.wav"):
        assets_stop(snd)

    state.timers.ambient_mode = desired_mode

    if desired_mode == "menu":
        assets_play("Mainmenu1.wav", loops=-1)
    elif desired_mode == "game":
        # Java plays both layers when the game starts.
        assets_play("Ambience2.wav", loops=-1)
        assets_play("Ambiance1.wav", loops=-1)


def update_looping_sfx(state: GameState, *, assets_play, assets_stop) -> None:
    """Keep certain looping SFX from getting stuck.

    Currently this manages the light hum (`Ambiance3.wav`). In the original
    Java code, this loop is toggled as the lights toggle; in pygame, if we only
    toggle on click, it can remain playing across power-out/death/menu resets.
    """

    should_play_light_hum = (
        state.flags.start_game
        and (not state.flags.if_loading)
        and (not state.flags.lose_screen)
        and (not state.flags.monitor_transition)
        and (not state.flags.death)
        and (not state.flags.power_out)
        and (not state.flags.power_out_flicker)
        and (not state.flags.game_win)
        and (state.office.light1on or state.office.light2on)
    )

    if should_play_light_hum == state.timers.light_hum_playing:
        return

    state.timers.light_hum_playing = should_play_light_hum
    if should_play_light_hum:
        assets_play("Ambiance3.wav", loops=-1)
    else:
        assets_stop("Ambiance3.wav")


def update_lose_screen(state: GameState, *, duration_ticks: int = 420) -> None:
    """Hold the Lose screen for a bit after a death, then return to the menu.

    duration_ticks is in Java ticks (10ms each): 420 ticks ~= 4.2 seconds.
    """

    if not state.flags.lose_screen:
        return

    # Ensure we're not considered "in-game" during this.
    state.flags.start_game = False
    state.flags.start_clicked = False
    state.flags.monitor_transition = False
    state.office.monitor_up = False

    state.timers.lose_ticks += 1
    if state.timers.lose_ticks >= duration_ticks:
        state.flags.lose_screen = False
        state.timers.lose_ticks = 0


def update_office_pan(state: GameState) -> None:
    """Port of Java's officeView movement (Main.mouseMoved + Main.run loop).

    In Java:
    - Only when startGame && !monitorUp && !monitorTransition && no death.
    - When mouseX < 400, officeView += 7 until it reaches 0.
    - When mouseX > 880, officeView -= 7 until it reaches -300.
    """

    if not state.flags.start_game:
        return
    if state.office.monitor_up:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    mouse_x = state.input.mouse_x
    office_view = state.flags.office_view

    # Java gates movement to when the mouse is near the sides.
    if not (-300 <= office_view <= 0):
        office_view = max(-300, min(0, office_view))

    if mouse_x < 400 and not (office_view + 5 > 0):
        office_view += 7
    elif mouse_x > 880 and (office_view - 5 > -300):
        office_view -= 7

    state.flags.office_view = max(-300, min(0, office_view))


def update_door_animation(state: GameState) -> None:
    """Animate door frames like Java's leftTimer/rightTimer.

    Java advances the door frame every 2 ticks while closing/opening.
    We model:
    - If door is closing (door open == False): frame increases up to 13.
    - If door is opening (door open == True): frame decreases down to 0.
    """

    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    # Left door
    state.timers.left_door_tick += 1
    if state.timers.left_door_tick >= 2:
        state.timers.left_door_tick = 0
        if not state.office.door1open:
            if state.timers.left_door_frame < 13:
                state.timers.left_door_frame += 1
        else:
            if state.timers.left_door_frame > 0:
                state.timers.left_door_frame -= 1

    # Right door
    state.timers.right_door_tick += 1
    if state.timers.right_door_tick >= 2:
        state.timers.right_door_tick = 0
        if not state.office.door2open:
            if state.timers.right_door_frame < 13:
                state.timers.right_door_frame += 1
        else:
            if state.timers.right_door_frame > 0:
                state.timers.right_door_frame -= 1


def update_power(state: GameState) -> None:
    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    if state.office.power_remaining <= 0:
        state.office.power_remaining = 0.0
        state.flags.power_out_flicker = True
        state.timers.lightoff_state = 0
        state.timers.lightoff_tick = 0
        state.timers.lightoff_boxmus_started = False
        state.flags.monitor_transition = False
        state.office.light1on = False
        state.office.light2on = False
        state.office.door1open = True
        state.office.door2open = True
        state.office.monitor_up = False
        return

    state.timers.power_tick += 1
    if state.timers.power_tick >= 70:
        state.timers.power_tick = 0
        decrease_power(state)


def update_powerout_flicker(state: GameState, *, assets_play, assets_stop) -> None:
    """Pre-power-out flicker (Java: Window.lightof1 / lightoffjump).

    - Advances lightoff_state every 15 Java ticks (0..31).
    - Plays blackout.wav when transitioning 1 -> 2.
    - Starts boxmus.wav at state 6 and stops it at 31/end.
    - After state 31 completes, enables power_out so update_death triggers the powerout jumpscare.
    """

    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.game_win:
        return
    if not state.flags.power_out_flicker:
        return

    # Cut any lingering gameplay SFX that shouldn't survive a power-out.
    # Do this once at the start of the flicker sequence.
    if state.timers.lightoff_state == 0 and state.timers.lightoff_tick == 0:
        for snd in (
            "correr.wav",  # Foxy run
            "FoxyKnock.wav",
            "Static2.wav",  # camera static
            "Ambiance3.wav",  # light hum
        ):
            assets_stop(snd)

    # Keep everything disabled during this sequence.
    state.office.power_remaining = 0.0
    state.flags.monitor_transition = False
    state.office.monitor_up = False
    state.office.light1on = False
    state.office.light2on = False
    state.office.door1open = True
    state.office.door2open = True

    state.timers.lightoff_tick += 1
    if state.timers.lightoff_tick < 15:
        return
    state.timers.lightoff_tick = 0

    cur = state.timers.lightoff_state
    if cur == 0:
        nxt = 1
    elif cur == 1:
        nxt = 2
        assets_play("blackout.wav")
    elif cur < 31:
        nxt = cur + 1
    else:
        assets_stop("boxmus.wav")
        state.flags.power_out_flicker = False
        state.flags.power_out = True
        state.timers.powerout_frame = 1
        state.timers.powerout_tick = 0
        state.timers.lightoff_state = 0
        state.timers.lightoff_boxmus_started = False
        return

    state.timers.lightoff_state = nxt

    if nxt == 6 and not state.timers.lightoff_boxmus_started:
        state.timers.lightoff_boxmus_started = True
        assets_play("boxmus.wav")

    if nxt == 31:
        assets_stop("boxmus.wav")


def update_animatronics(state: GameState, anims: Animatronics, *, assets_play) -> None:
    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return
    if state.flags.monitor_transition:
        return

    # Minimal pacing port: use Difficulty as tick threshold.
    # In Java, Difficulty is 1000 (normal) / 500 (nightmare) and ticks advance every 10ms.
    # Here we still advance once per Java-tick, so the thresholds match.

    difficulty = state.flags.difficulty

    # Foto del estado: la usamos para resolver colisiones de "misma cámara".
    # Si dos animatrónicos entran en una combinación que el renderizador no sabe dibujar,
    # elegimos un ganador (normal o ML) y el resto se queda en su posición anterior.
    prev_bon = int(anims.bonnie.in_room)
    prev_chi = int(anims.chicka.in_room)
    prev_fre = int(anims.freddy.in_room)
    prev_fox_stage = int(anims.foxy.stage)

    moved_bon = False
    moved_chi = False
    moved_fre = False
    moved_fox = False

    def _conflict_winner(labels: list[str]) -> str:
        # Modo normal: prioridad fija (estable y fácil de razonar).
        priority = {"bonnie": 3, "chicka": 2, "freddy": 1, "foxy": 0}
        if not state.flags.ml_ai:
            return max(labels, key=lambda x: (priority.get(x, -1), x))

        # Modo ML: elige el ganador según la preferencia actual del bandit + sesgo táctico.
        _ml_ensure_priors(state)
        bucket = _ml_bucket(state)
        params = state.ml.bandit.get(bucket, {})

        def score(label: str) -> float:
            action = label
            ab = params.get(action, [1.0, 1.0])
            a = float(ab[0]) if isinstance(ab, list) and len(ab) == 2 else 1.0
            b = float(ab[1]) if isinstance(ab, list) and len(ab) == 2 else 1.0
            mean = a / max(1e-9, (a + b))
            return float(mean) * float(_ml_action_bias(state, anims, action))

        return max(labels, key=lambda x: (score(x), priority.get(x, -1), x))

    def _resolve_camera_zone_conflicts() -> None:
        nonlocal moved_bon, moved_chi, moved_fre

        def revert(label: str) -> None:
            nonlocal moved_bon, moved_chi, moved_fre
            if label == "bonnie":
                anims.bonnie.in_room = prev_bon
                anims.bonnie.player_death = False
                moved_bon = False
            elif label == "chicka":
                anims.chicka.in_room = prev_chi
                anims.chicka.player_death = False
                moved_chi = False
            elif label == "freddy":
                anims.freddy.in_room = prev_fre
                anims.freddy.player_death = False
                moved_fre = False

        def force_clear(label: str) -> None:
            # Si por algún motivo el conflicto ya existía antes, despejamos moviendo
            # al perdedor a Show Stage (0), que siempre es dibujable.
            if label == "bonnie":
                anims.bonnie.in_room = 0
                anims.bonnie.player_death = False
            elif label == "chicka":
                anims.chicka.in_room = 0
                anims.chicka.player_death = False
            elif label == "freddy":
                anims.freddy.in_room = 0
                anims.freddy.player_death = False

        def resolve(labels: list[str]) -> None:
            if len(labels) <= 1:
                return
            win = _conflict_winner(labels)
            losers = [l for l in labels if l != win]
            for l in losers:
                revert(l)

            # Si aún sigue el conflicto (p.ej. ya venía de antes), despejamos duro.
            still = set()
            for l in labels:
                if l == "bonnie" and anims.bonnie.in_room in (1, 2):
                    still.add("bonnie")
                if l == "chicka" and anims.chicka.in_room in (1, 2):
                    still.add("chicka")
                if l == "freddy" and anims.freddy.in_room == 1:
                    still.add("freddy")
            if len(still) >= 2:
                for l in losers:
                    force_clear(l)

        # Dining Area: el renderer solo sabe dibujar 1 (bonnie OR chicka OR freddy)
        dining: list[str] = []
        if anims.bonnie.in_room in (1, 2):
            dining.append("bonnie")
        if anims.chicka.in_room in (1, 2):
            dining.append("chicka")
        if anims.freddy.in_room == 1:
            dining.append("freddy")
        resolve(dining)

        # East Hall A: chicka (5/6) y freddy (3) no pueden coexistir en el render.
        east_a: list[str] = []
        if anims.chicka.in_room in (5, 6):
            east_a.append("chicka")
        if anims.freddy.in_room == 3:
            east_a.append("freddy")
        if len(east_a) >= 2:
            win = _conflict_winner(east_a)
            for l in east_a:
                if l != win:
                    revert(l)
            if anims.chicka.in_room in (5, 6) and anims.freddy.in_room == 3:
                for l in east_a:
                    if l != win:
                        force_clear(l)

        # East Hall B: chicka (7) y freddy (4)
        east_b: list[str] = []
        if anims.chicka.in_room == 7:
            east_b.append("chicka")
        if anims.freddy.in_room == 4:
            east_b.append("freddy")
        if len(east_b) >= 2:
            win = _conflict_winner(east_b)
            for l in east_b:
                if l != win:
                    revert(l)
            if anims.chicka.in_room == 7 and anims.freddy.in_room == 4:
                for l in east_b:
                    if l != win:
                        force_clear(l)

        # Restrooms: chicka (3/4) y freddy (2)
        rest: list[str] = []
        if anims.chicka.in_room in (3, 4):
            rest.append("chicka")
        if anims.freddy.in_room == 2:
            rest.append("freddy")
        if len(rest) >= 2:
            win = _conflict_winner(rest)
            for l in rest:
                if l != win:
                    revert(l)
            if anims.chicka.in_room in (3, 4) and anims.freddy.in_room == 2:
                for l in rest:
                    if l != win:
                        force_clear(l)

        # West Hall A: durante el "foxy run" el renderer no puede mostrar a Bonnie.
        # Lo tratamos como conflicto: Foxy siempre gana mientras el run está en curso.
        if state.timers.foxy_run_frame and anims.bonnie.in_room == 5:
            revert("bonnie")
            if state.timers.foxy_run_frame and anims.bonnie.in_room == 5:
                force_clear("bonnie")

        # Regla general: si dos (bonnie/chicka/freddy) terminan en el mismo cuarto (1..8),
        # el que intentó moverse a ese lugar se detiene. Si ambos se movieron, se elige
        # un ganador (modo normal: prioridad fija; modo ML: IA decide).
        moved_map = {
            "bonnie": bool(moved_bon),
            "chicka": bool(moved_chi),
            "freddy": bool(moved_fre),
        }

        for room in range(1, 9):
            occ: list[str] = []
            if anims.bonnie.in_room == room:
                occ.append("bonnie")
            if anims.chicka.in_room == room:
                occ.append("chicka")
            if anims.freddy.in_room == room:
                occ.append("freddy")
            if len(occ) <= 1:
                continue

            movers = [o for o in occ if moved_map.get(o, False)]
            if len(movers) == 1:
                # Uno intentó entrar: se detiene.
                revert(movers[0])
            elif len(movers) >= 2:
                win = _conflict_winner(movers)
                for m in movers:
                    if m != win:
                        revert(m)
            else:
                # Conflicto viejo: despejamos duro para no romper render/IA.
                win = _conflict_winner(occ)
                for o in occ:
                    if o != win:
                        force_clear(o)

    def camera_view_key() -> tuple:
        """Firma (aprox.) de la imagen que se está mostrando en la cámara actual.

        La intención es igualar la lógica de selección de imágenes en `render._draw_cameras`.
        Si esta firma no cambia, no deberíamos mostrar blackout por movimiento, porque el
        jugador no vería un cambio en esa cámara.
        """

        loc = state.flags.camera_location

        if loc == "Show Stage":
            bon0 = anims.bonnie.in_room == 0
            chi0 = anims.chicka.in_room == 0
            fre0 = anims.freddy.in_room == 0
            if (not bon0) and (not chi0) and (not fre0):
                return (loc, "none")
            if bon0 and chi0 and fre0:
                return (loc, "all", "n4" if state.flags.noche4 else "std")
            if (not bon0) and chi0 and fre0:
                return (loc, "no_bonnie")
            if bon0 and (not chi0) and fre0:
                return (loc, "no_chicka")
            if (not bon0) and (not chi0) and fre0:
                return (loc, "freddilook")
            if bon0 and chi0 and (not fre0):
                return (loc, "no_freddy")
            return (loc, "stage")

        if loc == "Dining Area":
            bon = anims.bonnie.in_room
            chi = anims.chicka.in_room
            fre = anims.freddy.in_room
            if bon not in (1, 2) and chi not in (1, 2) and fre != 1:
                return (loc, "none")
            if bon == 1 and chi != 1 and fre != 1:
                return (loc, "bonnie_far")
            if chi == 1 and bon != 1 and fre != 1:
                return (loc, "chicka_far")
            if bon == 2:
                return (loc, "bonnie_close")
            if chi == 2:
                return (loc, "chicka_close")
            if fre == 1:
                return (loc, "freddy")
            return (loc, "none")

        if loc == "East Hall A":
            chi = anims.chicka.in_room
            fre = anims.freddy.in_room
            if chi == 5 and fre != 3 and chi != 6:
                return (loc, "chicka_far")
            if chi == 6 and fre != 3 and chi != 5:
                return (loc, "chicka_close")
            if fre == 3 and chi not in (5, 6):
                return (loc, "freddy")
            return (loc, "none")

        if loc == "East Hall B":
            chi = anims.chicka.in_room
            fre = anims.freddy.in_room
            if chi == 7 and fre != 4:
                return (loc, "chicka")
            if fre == 4 and chi != 7:
                return (loc, "freddy")
            return (loc, "none")

        if loc == "Backstage":
            bon = anims.bonnie.in_room
            if bon == 3:
                return (loc, "bonnie_far")
            if bon == 4:
                return (loc, "bonnie_close")
            return (loc, "none")

        if loc == "Pirate Cove":
            return (loc, "stage", int(anims.foxy.stage))

        if loc == "Restrooms":
            chi = anims.chicka.in_room
            fre = anims.freddy.in_room
            if chi == 3 and fre != 2 and chi != 4:
                return (loc, "chicka_far")
            if chi == 4 and fre != 2 and chi != 3:
                return (loc, "chicka_close")
            if fre == 2 and chi not in (3, 4):
                return (loc, "freddy")
            return (loc, "none")

        if loc == "Kitchen":
            return (loc, "static")

        if loc == "West Hall A":
            if state.timers.foxy_run_frame:
                return (loc, "foxrun", int(state.timers.foxy_run_frame))
            if anims.bonnie.in_room == 5:
                return (loc, "bonnie")
            return (loc, "none")

        if loc == "West Hall B":
            if anims.bonnie.in_room == 7:
                return (loc, "bonnie")
            if anims.golden.in_room == 2:
                return (loc, "golden")
            return (loc, "none")

        if loc == "Supply Closet":
            return (loc, "bonnie" if anims.bonnie.in_room == 6 else "none")

        return (loc, "fallback")

    def trigger_camera_blackout(*, ticks: int) -> None:
        if ticks <= 0:
            return
        if not state.office.monitor_up:
            return
        if state.flags.monitor_transition:
            return
        # Don't stack on top of strong switch-static.
        if state.timers.static_remaining > 0:
            return
        state.timers.camera_blackout_remaining = max(state.timers.camera_blackout_remaining, ticks)

    def set_ai(base: int) -> None:
        bon, chi, fre, fox = _apply_advanced_ai_ias(
            state,
            base_bonnie=base,
            base_chicka=base,
            base_freddy=base,
            base_foxy=base,
        )
        anims.bonnie.ia = bon
        anims.chicka.ia = chi
        anims.freddy.ia = fre
        anims.foxy.ia = fox

    def set_ai_custom(*, bonnie: int, chicka: int, freddy: int, foxy: int) -> None:
        bon, chi, fre, fox = _apply_advanced_ai_ias(
            state,
            base_bonnie=bonnie,
            base_chicka=chicka,
            base_freddy=freddy,
            base_foxy=foxy,
        )
        anims.bonnie.ia = bon
        anims.chicka.ia = chi
        anims.freddy.ia = fre
        anims.foxy.ia = fox

    def _night4_grant_block_bonus() -> None:
        """Compensate hard-force blocking in Night 4 with +3% battery.

        Applies only on confirmed blocked events to keep the hardest night fair.
        """

        if not state.flags.noche4:
            return
        state.office.power_remaining = min(100.0, float(state.office.power_remaining) + 3.0)

    def _night4_freddy_door_sabotage() -> bool:
        """Freddy laugh effect (Night 4): toggle one office door.

        Target selection is biased toward closed doors so the AI tends to disrupt
        the player's active defense.
        """

        if not state.flags.noche4:
            return False
        if state.timers.night4_freddy_door_hack_cooldown > 0:
            return False

        left_threat = bool(anims.bonnie.in_room == 8) or bool(state.timers.foxy_time)
        right_threat = bool(anims.chicka.in_room == 8) or bool(anims.freddy.in_room >= 4)

        # If a side has an animatronic pressuring the door and it is closed,
        # Freddy prioritizes opening that exact door.
        if left_threat and (not state.office.door1open):
            state.office.door1open = True
            state.timers.left_door_frame = 13
            state.timers.left_door_tick = 0
            assets_play("Door.wav")
            state.timers.night4_freddy_door_hack_cooldown = random.randint(220, 520)
            return True

        if right_threat and (not state.office.door2open):
            state.office.door2open = True
            state.timers.right_door_frame = 13
            state.timers.right_door_tick = 0
            assets_play("Door.wav")
            state.timers.night4_freddy_door_hack_cooldown = random.randint(220, 520)
            return True

        left_w = 4.6 if (not state.office.door1open) else 1.0
        right_w = 4.6 if (not state.office.door2open) else 1.0
        target = random.choices(["left", "right"], weights=[left_w, right_w], k=1)[0]

        if target == "left":
            state.office.door1open = not state.office.door1open
            state.timers.left_door_frame = 1 if (not state.office.door1open) else 13
            state.timers.left_door_tick = 0
        else:
            state.office.door2open = not state.office.door2open
            state.timers.right_door_frame = 1 if (not state.office.door2open) else 13
            state.timers.right_door_tick = 0

        assets_play("Door.wav")
        state.timers.night4_freddy_door_hack_cooldown = random.randint(220, 520)
        return True

    def _night4_bonnie_sync_room() -> int:
        # Reuse the strategic Night 3 routing so Night 4 can inherit that behavior.
        return _ml_choose_bonnie_room_n3(state, anims)

    def _night4_apply_hybrid_effects() -> None:
        """Night 4 hybrid mode: mix inherited effects from previous nights.

        This keeps Noche 4 dynamic by occasionally applying one extra strategic
        effect (with cooldown) chosen across all animatronics.
        """

        nonlocal moved_bon, moved_chi, moved_fre, moved_fox

        # If Chicka stays hidden at Show Stage for too long in Night 4,
        # respawn her into active rooms so she remains part of the pressure loop.
        if anims.chicka.in_room == 0:
            state.timers.night4_chicka_missing_ticks += 1
            if state.timers.night4_chicka_missing_ticks >= 1200:
                view_before = camera_view_key()
                before = anims.chicka.in_room
                anims.chicka.in_room = random.randint(3, 7)
                anims.chicka.player_death = False
                moved_chi = moved_chi or (anims.chicka.in_room != before)
                state.timers.night4_chicka_missing_ticks = 0
                if anims.chicka.in_room != before and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=6)
        else:
            state.timers.night4_chicka_missing_ticks = 0

        # Handle delayed Bonnie rush (Noche 3 style warning -> delayed door pressure).
        if state.timers.night4_bonnie_rush_ticks > 0:
            state.timers.night4_bonnie_rush_ticks -= 1
            if state.timers.night4_bonnie_rush_ticks <= 0:
                view_before = camera_view_key()
                before = anims.bonnie.in_room
                was_blocked = (before == 8) and (not state.office.door1open)
                anims.bonnie.tick1(office=state.office)
                moved_bon = moved_bon or (anims.bonnie.in_room != before)
                if was_blocked and anims.bonnie.in_room != 9:
                    _night4_grant_block_bonus()
                if anims.bonnie.in_room != before and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=8)

        # Watchdog: if Bonnie has not touched door for too long, next hybrid window
        # forces direct pressure so Night 4 does not become too passive.
        if anims.bonnie.in_room == 8:
            state.timers.night4_bonnie_no_door_ticks = 0
        else:
            state.timers.night4_bonnie_no_door_ticks += 1

        if state.timers.night4_hybrid_cooldown > 0:
            state.timers.night4_hybrid_cooldown -= 1
            return

        progress = 0.0
        if state.timers.game_timer > 0:
            progress = max(0.0, min(1.0, state.timers.game_timer / 360000.0))

        # One inherited effect every ~3.5s to ~9.5s depending on progress.
        lo = int(350 + (1.0 - progress) * 250)
        hi = int(700 + (1.0 - progress) * 250)
        state.timers.night4_hybrid_cooldown = random.randint(max(200, lo), max(260, hi))

        def use_bonnie() -> bool:
            nonlocal moved_bon
            view_before = camera_view_key()
            action = random.choices(
                ["tp_warn", "sync", "rush_now", "retreat"],
                weights=[3.2, 3.0, 2.3, 1.5],
                k=1,
            )[0]

            # Forced pressure fallback: after 45s without door, Bonnie must go direct.
            if state.timers.night4_bonnie_no_door_ticks >= 4500:
                action = "rush_now"

            if action == "tp_warn":
                if state.timers.night4_bonnie_rush_ticks <= 0 and anims.bonnie.in_room != 8:
                    assets_play("10sec.wav")
                    state.timers.night4_bonnie_rush_ticks = random.randint(700, 1100)
                    return True
                return False

            if action == "sync":
                before = anims.bonnie.in_room
                anims.bonnie.in_room = _night4_bonnie_sync_room()
                anims.bonnie.player_death = False
                moved = anims.bonnie.in_room != before
                moved_bon = moved_bon or moved
                if moved and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=7)
                return moved

            if action == "rush_now":
                before = anims.bonnie.in_room
                was_blocked = (before == 8) and (not state.office.door1open)
                anims.bonnie.tick1(office=state.office)
                moved = anims.bonnie.in_room != before
                moved_bon = moved_bon or moved
                if was_blocked and anims.bonnie.in_room != 9:
                    _night4_grant_block_bonus()
                if moved:
                    state.timers.night4_bonnie_no_door_ticks = 0
                if moved and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=8)
                return moved

            # retreat
            if anims.bonnie.in_room == 8 and (not state.office.door1open):
                before = anims.bonnie.in_room
                anims.bonnie.in_room = 4
                anims.bonnie.player_death = False
                moved = anims.bonnie.in_room != before
                moved_bon = moved_bon or moved
                if moved:
                    _night4_grant_block_bonus()
                if moved and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=6)
                return moved
            return False

        def use_chicka() -> bool:
            nonlocal moved_chi
            view_before = camera_view_key()
            action = random.choices(
                ["tick", "tick2", "drain", "retreat"],
                weights=[2.0, 3.0, 2.3, 1.4],
                k=1,
            )[0]
            before = anims.chicka.in_room
            was_blocked = (before == 8) and (not state.office.door2open)

            if action == "tick":
                anims.chicka.tick(
                    office=state.office,
                    bonnie_in_room=anims.bonnie.in_room,
                    freddy_in_room=anims.freddy.in_room,
                )
            elif action == "tick2":
                anims.chicka.tick2(
                    office=state.office,
                    bonnie_in_room=anims.bonnie.in_room,
                    freddy_in_room=anims.freddy.in_room,
                )
            elif action == "drain":
                moved_local = anims.chicka.tick1(
                    office=state.office,
                    bonnie_in_room=anims.bonnie.in_room,
                    freddy_in_room=anims.freddy.in_room,
                )
                if moved_local:
                    assets_play("nose.wav")
            else:
                if anims.chicka.in_room == 8 and (not state.office.door2open):
                    anims.chicka.in_room = 1 + int(random.random() * 7)
                    anims.chicka.player_death = False

            moved = anims.chicka.in_room != before
            moved_chi = moved_chi or moved
            if was_blocked and anims.chicka.in_room != 9:
                _night4_grant_block_bonus()
            if moved and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)
            return moved

        def use_freddy() -> bool:
            nonlocal moved_fre
            before = anims.freddy.in_room
            action = random.choices(["tick", "retreat"], weights=[4.5, 1.0], k=1)[0]
            was_blocked = (before == 4) and (not state.office.door2open)
            if action == "tick":
                anims.freddy.tick(
                    office=state.office,
                    chicka_in_room=anims.chicka.in_room,
                    bonnie_in_room=anims.bonnie.in_room,
                )
            elif anims.freddy.in_room == 4 and (not state.office.door2open):
                anims.freddy.in_room = 3
                anims.freddy.player_death = False

            moved = anims.freddy.in_room != before
            moved_fre = moved_fre or moved
            if was_blocked and anims.freddy.in_room == 3:
                _night4_grant_block_bonus()
            if moved:
                assets_play("laught.wav")
                _night4_freddy_door_sabotage()
            elif random.random() < 0.30:
                if _night4_freddy_door_sabotage():
                    assets_play("laught.wav")
            return moved

        def use_foxy() -> bool:
            nonlocal moved_fox
            if state.timers.foxy_watch_freeze > 0:
                return False
            before_stage = anims.foxy.stage
            advanced = anims.foxy.tick1(office=state.office, camera_location=state.flags.camera_location)
            moved = anims.foxy.stage != before_stage
            moved_fox_local = moved or advanced
            moved_fox = moved_fox or moved_fox_local
            if moved_fox_local:
                assets_play("tatan.wav")
            return moved_fox_local

        # Weighted pick by tactical context.
        weights = {
            "bonnie": 2.9,
            "chicka": 2.6,
            "freddy": 3.9,
            "foxy": 1.8,
        }

        if state.office.door1open and (not state.office.door2open):
            weights["bonnie"] += 0.9
        if state.office.door2open and (not state.office.door1open):
            weights["chicka"] += 0.9
        if state.office.monitor_up and state.flags.camera_location != "Pirate Cove":
            weights["foxy"] += 0.7
        if state.timers.night4_bonnie_no_door_ticks >= 4500:
            weights["bonnie"] += 2.0

        labels = ["bonnie", "chicka", "freddy", "foxy"]
        order = random.choices(labels, weights=[weights[l] for l in labels], k=1)
        order += [l for l in labels if l != order[0]]

        for label in order:
            ok = False
            if label == "bonnie":
                ok = use_bonnie()
            elif label == "chicka":
                ok = use_chicka()
            elif label == "freddy":
                ok = use_freddy()
            else:
                ok = use_foxy()

            if ok:
                return

    # If Pirate Cove is currently being watched, refresh a 5s freeze timer.
    # This makes Foxy delay his movement and resets the timer every time the player checks.
    if state.office.monitor_up and state.flags.camera_location == "Pirate Cove":
        state.timers.foxy_watch_freeze = 500
    elif state.timers.foxy_watch_freeze > 0:
        state.timers.foxy_watch_freeze -= 1

    if state.timers.night4_freddy_door_hack_cooldown > 0:
        state.timers.night4_freddy_door_hack_cooldown -= 1

    # Evento de "Foxy run" en cámara (Noche 2/Noche 4): solo iniciar cuando Foxy
    # realmente está listo (stage 3). Una vez iniciado, la secuencia continúa determinísticamente.
    should_start_foxy_run = (
        (state.flags.noche2 or state.flags.noche4)
        and state.office.monitor_up
        and (not state.timers.foxy_time)
        and state.timers.foxy_run_frame == 0
        and state.flags.camera_location == "West Hall A"
        and anims.foxy.stage >= 3
    )

    # Conflicto Bonnie vs Foxy-run (misma cámara West Hall A).
    # - Modo normal: priorizamos el run de Foxy (se ve y tiene secuencia).
    # - Modo ML: la IA puede decidir NO iniciar el run si prefiere presionar con Bonnie.
    if should_start_foxy_run and anims.bonnie.in_room == 5:
        if state.flags.ml_ai:
            win = _conflict_winner(["bonnie", "foxy"])
            if win == "bonnie":
                should_start_foxy_run = False

    if should_start_foxy_run:
        state.timers.foxy_run_frame = 1
        state.timers.foxy_run_tick = 0
        # Keep Foxy at attack-ready stage until door resolution happens.
        anims.foxy.stage = 3
        assets_play("correr.wav")

    # Avanzar la secuencia del run si está en progreso.
    if state.office.monitor_up and state.timers.foxy_run_frame:
        state.timers.foxy_run_tick += 1
        if state.timers.foxy_run_tick >= 7:
            state.timers.foxy_run_tick = 0
            state.timers.foxy_run_frame += 1
            if state.timers.foxy_run_frame > 31:
                # Fin de la cinemática: baja el monitor e inicia el timer de ataque.
                state.office.monitor_up = False
                state.timers.foxy_run_frame = 0
                state.timers.foxy_run_tick = 0
                state.timers.foxy_time = True
                state.timers.foxy_time_timer = 0

    # Timer de resolución del ataque de Foxy
    if state.timers.foxy_time:
        threshold = 1000 if state.flags.noche2 else 900
        if state.timers.foxy_time_timer < threshold:
            state.timers.foxy_time_timer += 1
        if state.timers.foxy_time_timer >= threshold:
            if state.office.door1open:
                anims.foxy.player_death = True
                # Ataque resuelto (muerte): no seguir procesando el timer.
                state.timers.foxy_time = False
            else:
                assets_play("FoxyKnock.wav")
                if state.flags.noche4:
                    # Power hit tuning (keep consistent with global lower drain).
                    state.office.power_remaining -= 6 * 0.55
                    if state.office.power_remaining < 0:
                        state.office.power_remaining = 0
                    _night4_grant_block_bonus()
                # After hitting the closed door, Foxy returns to his cove.
                anims.foxy.stage = 1
                state.timers.foxy_time = False
            state.timers.foxy_time_timer = 0

    # Night 1 baseline AI values (from Noche1.run): Main.Ai = 3
    if state.flags.noche1 and not (state.flags.noche2 or state.flags.noche3 or state.flags.noche4 or state.flags.custom):
        set_ai(3)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            view_before = camera_view_key()
            before = anims.chicka.in_room
            anims.chicka.tick(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chicka.in_room != before)
            if anims.chicka.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        _resolve_camera_zone_conflicts()

    # Night 2: AI=5, Freddy ticks at (Difficulty-200), Foxy ticks at Difficulty
    if state.flags.noche2:
        set_ai(5)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            view_before = camera_view_key()
            before = anims.chicka.in_room
            anims.chicka.tick(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chicka.in_room != before)
            if anims.chicka.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        freddy_threshold = max(1, difficulty - 200)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            anims.freddy.tick(office=state.office, chicka_in_room=anims.chicka.in_room, bonnie_in_room=anims.bonnie.in_room)
            moved_fre = moved_fre or (anims.freddy.in_room != before)
            if anims.freddy.in_room != before:
                assets_play("laught.wav")

        state.timers.foxy_tick += 1
        if state.timers.foxy_tick >= difficulty:
            state.timers.foxy_tick = 0
            if state.timers.foxy_watch_freeze <= 0:
                view_before = camera_view_key()
                before_stage = anims.foxy.stage
                advanced = anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location)
                if advanced:
                    assets_play("tatan.wav")
                moved_fox = moved_fox or (anims.foxy.stage != before_stage)
                if anims.foxy.stage != before_stage and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=6)

        _resolve_camera_zone_conflicts()

        return

    # Night 3: AI=7, Bonnie tick1 every 1000 ticks with 10sec sound, Chicka tick1 at Difficulty
    if state.flags.noche3:
        set_ai(7)

        if state.timers.bonnie_tick < 1000:
            if state.timers.bonnie_tick == 0 and anims.bonnie.in_room != 8:
                assets_play("10sec.wav")
            state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= 1000:
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            if state.flags.ml_ai:
                # With ML active in Night 3, Bonnie should roam strategically instead of
                # rushing door every cycle; force door only after 45s without touching it.
                if state.ml.bonnie_no_door_ticks >= 4500:
                    anims.bonnie.tick1(office=state.office)
                    state.ml.bonnie_no_door_ticks = 0
                else:
                    anims.bonnie.in_room = _ml_choose_bonnie_room_n3(state, anims)
                    anims.bonnie.player_death = False
            else:
                anims.bonnie.tick1(office=state.office)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)
            state.timers.bonnie_tick = 0

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            view_before = camera_view_key()
            before = anims.chicka.in_room
            moved = anims.chicka.tick1(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chicka.in_room != before)
            if moved:
                assets_play("nose.wav")
            if anims.chicka.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        _resolve_camera_zone_conflicts()

        return

    # Night 4: AI=9, Bonnie tick2 at Difficulty, Chicka tick2 at Difficulty, Freddy tick at (Difficulty-200), Foxy tick1 at Difficulty
    if state.flags.noche4:
        set_ai(9)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            was_blocked = (before == 8) and (not state.office.door1open)
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if was_blocked and anims.bonnie.in_room != 9:
                _night4_grant_block_bonus()
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            view_before = camera_view_key()
            before = anims.chicka.in_room
            was_blocked = (before == 8) and (not state.office.door2open)
            anims.chicka.tick2(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chicka.in_room != before)
            if was_blocked and anims.chicka.in_room != 9:
                _night4_grant_block_bonus()
            if anims.chicka.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        # Night 4 buff: Freddy becomes the most frequent direct pressure source.
        freddy_threshold = max(1, difficulty - 320)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            was_blocked = (before == 4) and (not state.office.door2open)
            anims.freddy.tick(office=state.office, chicka_in_room=anims.chicka.in_room, bonnie_in_room=anims.bonnie.in_room)
            moved_fre = moved_fre or (anims.freddy.in_room != before)
            if was_blocked and anims.freddy.in_room == 3:
                _night4_grant_block_bonus()
            if anims.freddy.in_room != before:
                assets_play("laught.wav")
                _night4_freddy_door_sabotage()
            elif random.random() < 0.28:
                if _night4_freddy_door_sabotage():
                    assets_play("laught.wav")

        state.timers.foxy_tick += 1
        if state.timers.foxy_tick >= difficulty:
            state.timers.foxy_tick = 0
            if state.timers.foxy_watch_freeze <= 0:
                view_before = camera_view_key()
                before_stage = anims.foxy.stage
                advanced = anims.foxy.tick1(office=state.office, camera_location=state.flags.camera_location)
                if advanced:
                    assets_play("tatan.wav")
                moved_fox = moved_fox or (anims.foxy.stage != before_stage)
                if anims.foxy.stage != before_stage and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=6)

        # Hybrid Noche 4 behavior: randomly apply inherited effects from prior nights.
        _night4_apply_hybrid_effects()

        # If Bonnie is right at the left door on Night 4, briefly disrupt the cameras.
        if state.office.monitor_up and anims.bonnie.in_room == 8:
            trigger_camera_blackout(ticks=20)

        _resolve_camera_zone_conflicts()

        return

    # Custom night: take AI from menu values.
    if state.flags.custom:
        set_ai_custom(
            freddy=state.menu.numfred,
            bonnie=state.menu.numbon,
            chicka=state.menu.numchick,
            foxy=state.menu.numfox,
        )

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            view_before = camera_view_key()
            before = anims.chicka.in_room
            anims.chicka.tick2(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chicka.in_room != before)
            if anims.chicka.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        # Freddy ticks a bit faster in later nights in the Java code; approximate with (difficulty - 200) floor.
        freddy_threshold = max(1, difficulty - 200)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            anims.freddy.tick(office=state.office, chicka_in_room=anims.chicka.in_room, bonnie_in_room=anims.bonnie.in_room)
            moved_fre = moved_fre or (anims.freddy.in_room != before)
            if anims.freddy.in_room != before:
                assets_play("laught.wav")

        state.timers.foxy_tick += 1
        if state.timers.foxy_tick >= difficulty:
            state.timers.foxy_tick = 0
            view_before = camera_view_key()
            before_stage = anims.foxy.stage
            advanced = anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location)
            if advanced:
                assets_play("tatan.wav")
            moved_fox = moved_fox or (anims.foxy.stage != before_stage)
            if anims.foxy.stage != before_stage and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        _resolve_camera_zone_conflicts()

        # Rare Golden Freddy event when the easter-egg configuration is selected.
        if (
            state.menu.numfred == 1
            and state.menu.numbon == 9
            and state.menu.numchick == 8
            and state.menu.numfox == 7
        ):
            anims.golden.tick(office=state.office)


def update_death(state: GameState, anims: Animatronics, *, assets_stop=None) -> None:
    if not state.flags.start_game:
        return

    if state.flags.game_win:
        return

    # Start death mode (choose one) when a trigger appears.
    if not state.flags.death:
        if state.flags.power_out:
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "powerout"
            state.timers.death_frame = 1
            state.timers.death_frame_tick = 0
        elif anims.bonnie.player_death and (not state.office.monitor_up):
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "bonnie"
            state.timers.death_frame = 1
            state.timers.death_frame_tick = 0
        elif anims.chicka.player_death and (not state.office.monitor_up):
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "chicka"
            state.timers.death_frame = 1
            state.timers.death_frame_tick = 0
        elif anims.freddy.player_death and (not state.office.monitor_up):
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "freddy"
            state.timers.death_frame = 1
            state.timers.death_frame_tick = 0
        elif anims.foxy.player_death and state.office.door1open:
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "foxy"
            state.timers.death_frame = 1
            state.timers.death_frame_tick = 0
        elif anims.golden.player_death and (not state.office.monitor_up):
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "golden"
            state.timers.death_frame = 1
            state.timers.death_frame_tick = 0

        # If we just entered death mode, ensure no lingering SFX keep playing.
        if state.flags.death and assets_stop is not None:
            for snd in (
                "correr.wav",
                "FoxyKnock.wav",
                "Static2.wav",
                "Ambiance3.wav",
            ):
                assets_stop(snd)

    if not state.flags.death:
        return

    # Advance animation frames every 4 Java ticks, then let the death timer run.
    state.timers.death_frame_tick += 1
    if state.timers.death_frame_tick >= 4:
        state.timers.death_frame_tick = 0
        state.timers.death_frame += 1

    # End conditions per animation kind
    kind = state.timers.death_kind
    last_frame = {
        "bonnie": 11,
        "chicka": 16,
        "freddy": 28,
        "foxy": 19,
        "golden": 16,
        "powerout": 20,
    }.get(kind, 1)

    if state.timers.death_frame >= last_frame:
        state.flags.death_timer += 1

    # How long to hold on the final jumpscare frame before switching to Lose.png.
    # (Java ticks, 10ms each). Keep this short so the last frame doesn't linger.
    reset_threshold = 120 if kind == "powerout" else 180

    if state.flags.death_timer >= reset_threshold:
        if assets_stop is not None:
            for snd in (
                "scream.wav",
                "scream6.wav",
                "goldenScream.wav",
                "Static2.wav",
                "boxmus.wav",
                "blackout.wav",
                "Ambiance3.wav",
                "Mainmenu1.wav",
                "Ambiance1.wav",
                "Ambience2.wav",
            ):
                assets_stop(snd)
        # After the jumpscare, show Lose.png briefly, then return to the menu.
        if state.flags.ml_ai and state.ml.pending is not None:
            # Recompensa máxima: si el jugador pierde tras presión, fue "buena" estrategia.
            _ml_resolve_pending(state, reward=1.0)
        state.flags.lose_screen = True

        # Reset gameplay state but keep menu progression.
        state.flags.start_game = False
        state.flags.start_clicked = False
        state.flags.death = False
        state.flags.death_timer = 0
        state.flags.power_out = False
        state.flags.power_out_flicker = False
        state.flags.game_win = False
        state.flags.monitor_transition = False
        state.flags.monitor_target_up = False
        state.office = state.office.__class__()  # reset
        state.flags.camera_location = "Show Stage"
        state.flags.office_view = -100
        state.timers = state.timers.__class__()  # reset timers
        state.timers.lose_ticks = 0
        anims.reset()


def _reset_to_menu_after_run(state: GameState, anims: Animatronics) -> None:
    state.flags.start_game = False
    state.flags.start_clicked = False
    state.flags.monitor_transition = False
    state.flags.monitor_target_up = False
    state.flags.death = False
    state.flags.death_timer = 0
    state.flags.power_out = False
    state.flags.power_out_flicker = False
    state.flags.game_win = False
    state.flags.game_win_timer = 0

    state.office = state.office.__class__()
    state.flags.camera_location = "Show Stage"
    state.flags.office_view = -100
    state.timers = state.timers.__class__()
    anims.reset()


def update_game_clock(state: GameState, *, assets_play) -> None:
    """Port of Java's Main.gameTimer + gameWin trigger.

    Java increases gameTimer by +11 each 10ms tick while playing.
    At gameTimer == 360000, it sets gameWin=true.
    """

    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    if state.timers.game_timer < 360000:
        state.timers.game_timer += 11

    if state.timers.game_timer >= 360000:
        # Enter win mode.
        if not state.timers.sixam_played:
            state.timers.sixam_played = True
            assets_play("6-Am.wav")
        state.flags.game_win = True
        state.flags.monitor_transition = False
        state.office.monitor_up = False
        state.office.light1on = False
        state.office.light2on = False
        state.timers.win_frame = 1
        state.timers.win_tick = 0


def update_game_win(state: GameState, anims: Animatronics, *, assets_stop) -> bool:
    """Advances the win6 animation and returns to menu, unlocking next night.

    Returns True exactly once when the win sequence completes.
    """

    if not state.flags.start_game:
        return False
    if not state.flags.game_win:
        return False

    # Advance one win frame every 18 Java ticks (ported from Main.wintimer).
    state.timers.win_tick += 1
    if state.timers.win_tick >= 18:
        state.timers.win_tick = 0
        state.timers.win_frame += 1

    if state.timers.win_frame <= 50:
        return False

    # End of win sequence.
    if state.flags.ml_ai and state.ml.pending is not None:
        # Recompensa mínima: si el jugador gana, la presión no fue suficiente.
        _ml_resolve_pending(state, reward=0.0)
    assets_stop("Ambiance3.wav")
    assets_stop("correr.wav")
    assets_stop("FoxyKnock.wav")
    assets_stop("Static2.wav")

    # Unlock progression.
    if state.flags.noche1:
        state.menu.contu = True
        state.menu.noche1_unlocked = True
        state.menu.noche2_unlocked = True
    elif state.flags.noche2:
        state.menu.contu = True
        state.menu.noche2_unlocked = True
        state.menu.noche3_unlocked = True
    elif state.flags.noche3:
        state.menu.contu = True
        state.menu.noche3_unlocked = True
        state.menu.noche4_unlocked = True
    elif state.flags.noche4:
        state.menu.contu = True
        state.menu.noche4_unlocked = True
        state.menu.costom = False

    state.menu.contu1 = False

    _reset_to_menu_after_run(state, anims)

    return True
