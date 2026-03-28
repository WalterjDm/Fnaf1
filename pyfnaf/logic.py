from __future__ import annotations

from dataclasses import dataclass

import random

from .animatronics import Animatronics
from .state import GameState


def reset_advanced_ai_run(state: GameState) -> None:

    state.ai.reset_run(
        initial_power_remaining=state.office.power_remaining,
        camera_location=state.flags.camera_location,
    )


def _ema(prev: float, value: float, *, alpha: float) -> float:
    return (1.0 - alpha) * prev + alpha * value


def _beta_thompson_score(alpha: float, beta: float) -> float:

    try:
        return random.betavariate(alpha, beta)
    except Exception:

        return random.random()


def _ml_bucket(state: GameState) -> str:



    total_ticks = float(max(1, int(getattr(state.ml, "total_ticks", 0))))
    cam_ratio_p = float(getattr(state.ml, "total_camera_ticks", 0)) / total_ticks
    door_ratio_p = (
        float(getattr(state.ml, "left_door_closed_ticks", 0)) + float(getattr(state.ml, "right_door_closed_ticks", 0))
    ) / (2.0 * total_ticks)

    cam_heavy = (state.ml.ema_monitor_up > 0.60) or (cam_ratio_p > 0.60)
    door_heavy = (((state.ml.ema_left_door_closed + state.ml.ema_right_door_closed) * 0.5) > 0.55) or (door_ratio_p > 0.55)
    return str((1 if cam_heavy else 0) + (2 if door_heavy else 0))


def _ml_action_bias(state: GameState, anims: Animatronics, action: str) -> float:

    base = _ml_base_action(action)
    is_retreat = isinstance(action, str) and action.endswith("_retreat")
    total_ticks = float(max(1, int(getattr(state.ml, "total_ticks", 0))))
    total_cam = float(max(1, int(getattr(state.ml, "total_camera_ticks", 0))))
    cam_ticks = getattr(state.ml, "camera_ticks", {}) or {}

    pirate_share = 0.0
    if isinstance(cam_ticks, dict):
        pirate_share = float(cam_ticks.get("Pirate Cove", 0)) / total_cam


    left_att = float(getattr(state.ml, "left_door_toggles", 0) + getattr(state.ml, "left_light_toggles", 0))
    right_att = float(getattr(state.ml, "right_door_toggles", 0) + getattr(state.ml, "right_light_toggles", 0))
    att_total = max(1.0, left_att + right_att)
    left_share = left_att / att_total
    right_share = right_att / att_total


    door_ratio = (
        float(getattr(state.ml, "left_door_closed_ticks", 0)) + float(getattr(state.ml, "right_door_closed_ticks", 0))
    ) / (2.0 * total_ticks)

    bias = 1.0




    left_open = bool(state.office.door1open)
    right_open = bool(state.office.door2open)
    monitor_up = bool(state.office.monitor_up)




    if is_retreat:
        rbias = 1.0
        if base == "bonnie":
            if (not left_open) and anims.bonnie.in_room >= 8:
                rbias *= 1.25
            else:
                rbias *= 0.70
        elif base == "chica":
            if (not right_open) and anims.chica.in_room >= 8:
                rbias *= 1.25
            else:
                rbias *= 0.70
        elif base == "freddy":
            if (not right_open) and anims.freddy.in_room >= 4:
                rbias *= 1.25
            else:
                rbias *= 0.70


        if rbias < 0.55:
            return 0.55
        if rbias > 1.35:
            return 1.35
        return float(rbias)


    if not left_open:
        if base == "bonnie":
            bias *= 0.80
        elif base in {"chica", "freddy", "foxy"}:
            bias *= 1.06

    if not right_open:
        if base in {"chica", "freddy"}:
            bias *= 0.80
        elif base in {"bonnie", "foxy"}:
            bias *= 1.06


    if base == "bonnie" and anims.bonnie.in_room >= 8:
        if left_open and monitor_up:

            bias *= 1.28
        elif not left_open:

            bias *= 0.58

    if base.startswith("chica") and anims.chica.in_room >= 8:
        if right_open:

            bias *= 1.18
        else:

            bias *= 0.62

    if base == "freddy" and anims.freddy.in_room >= 4:
        if right_open:

            bias *= 1.25
        else:

            bias *= 0.60

    if base == "foxy":

        if monitor_up:
            bias *= 0.92
        else:
            bias *= 1.06



    if base == "foxy":
        if pirate_share > 0.35:
            bias *= 0.78
        if state.office.monitor_up and state.flags.camera_location == "Pirate Cove":
            bias *= 0.60

        if isinstance(state.ml.event_log, list) and state.ml.event_log:
            for ev in reversed(state.ml.event_log[-25:]):
                if isinstance(ev, dict) and ev.get("type") == "camera":
                    if ev.get("to") == "Pirate Cove":
                        bias *= 0.75
                    break


    if base == "bonnie" and left_share > 0.60:
        bias *= 0.82


    if base == "chica" and right_share < 0.45:
        bias *= 1.15
    elif base == "chica" and right_share > 0.65:
        bias *= 0.85


    if base == "freddy":
        if door_ratio > 0.55:
            bias *= 1.12
        if right_share > 0.60:
            bias *= 0.92


    if bias < 0.55:
        return 0.55
    if bias > 1.35:
        return 1.35
    return float(bias)


def _ml_base_action(action: str) -> str:

    if not isinstance(action, str):
        return ""
    if action.startswith("bonnie"):
        return "bonnie"
    if action.startswith("chica"):
        return "chica"
    if action.startswith("freddy"):
        return "freddy"
    if action.startswith("foxy"):
        return "foxy"
    return action


def _ml_ensure_priors(state: GameState) -> None:


    actions = (
        "bonnie",
        "bonnie_rush",
        "bonnie_retreat",
        "chica",
        "chica_drain",
        "chica_retreat",
        "freddy",
        "freddy_retreat",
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
            "chica": int(anims.chica.in_room),
            "freddy": int(anims.freddy.in_room),
            "foxy": int(anims.foxy.stage),
        },
    }


def _ml_progress_value(action: str, anims: Animatronics) -> float:

    action = _ml_base_action(action)
    if action == "bonnie":
        return max(0.0, min(1.0, float(min(anims.bonnie.in_room, 8)) / 8.0))
    if action == "chica":
        return max(0.0, min(1.0, float(min(anims.chica.in_room, 8)) / 8.0))
    if action == "freddy":

        return max(0.0, min(1.0, float(min(anims.freddy.in_room, 4)) / 4.0))
    if action == "foxy":
        return max(0.0, min(1.0, float(min(anims.foxy.stage, 3)) / 3.0))
    return 0.0


def _ml_door_bonus(action: str, anims: Animatronics) -> float:

    action = _ml_base_action(action)
    if action == "bonnie":
        return 1.0 if anims.bonnie.in_room >= 8 else 0.0
    if action == "chica":
        return 1.0 if anims.chica.in_room >= 8 else 0.0
    if action == "freddy":
        return 1.0 if anims.freddy.in_room >= 4 else 0.0
    if action == "foxy":
        return 1.0 if anims.foxy.stage >= 3 else 0.0
    return 0.0


def _ml_choose_bonnie_room_n3(state: GameState, anims: Animatronics) -> int:

    chi = int(max(0, min(8, anims.chica.in_room)))
    bon = int(max(0, min(8, anims.bonnie.in_room)))
    left_open = bool(state.office.door1open)
    right_open = bool(state.office.door2open)

    watch_west = bool(state.office.monitor_up) and state.flags.camera_location in {
        "West Hall A",
        "West Hall B",
        "Supply Closet",
        "Backstage",
    }


    desired = max(1, min(7, chi if chi > 0 else 3))


    if chi >= 6 and right_open and left_open:
        desired = max(desired, 6)


    if (not left_open) and bon >= 7:
        desired = 4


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


        if watch_west and r in (6, 7):
            w *= 0.45

        weights.append(max(0.05, w))

    return int(random.choices(rooms, weights=weights, k=1)[0])


def _ml_resolve_pending(state: GameState, *, reward: float) -> None:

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



    if state.flags.noche3:
        if anims.bonnie.in_room == 8:
            state.ml.bonnie_no_door_ticks = 0
        else:
            state.ml.bonnie_no_door_ticks += 1



    if state.ml.bonnie_rush_ticks > 0:
        state.ml.bonnie_rush_ticks -= 1
        if state.ml.bonnie_rush_ticks <= 0:
            if state.flags.noche3:



                if state.ml.bonnie_no_door_ticks >= 4500:
                    anims.bonnie.tick1(office=state.office)
                    state.ml.bonnie_no_door_ticks = 0
                else:
                    anims.bonnie.in_room = _ml_choose_bonnie_room_n3(state, anims)
                    anims.bonnie.player_death = False
            else:

                anims.bonnie.tick1(office=state.office)
            state.ml.bonnie_rush_ticks = 0


    if state.ml.nudge_cooldown > 0:
        state.ml.nudge_cooldown -= 1


    state.ml.ticks_in_run += 1
    state.ml.total_ticks += 1
    alpha = 0.01
    state.ml.ema_monitor_up = _ema(state.ml.ema_monitor_up, 1.0 if state.office.monitor_up else 0.0, alpha=alpha)
    state.ml.ema_left_door_closed = _ema(state.ml.ema_left_door_closed, 0.0 if state.office.door1open else 1.0, alpha=alpha)
    state.ml.ema_right_door_closed = _ema(state.ml.ema_right_door_closed, 0.0 if state.office.door2open else 1.0, alpha=alpha)


    if state.office.monitor_up:
        state.ml.total_camera_ticks += 1
        loc = str(state.flags.camera_location)
        if loc:
            state.ml.camera_ticks[loc] = int(state.ml.camera_ticks.get(loc, 0)) + 1
            if state.ml.last_camera_location and loc != state.ml.last_camera_location:
                state.ml.camera_switches += 1
            state.ml.last_camera_location = loc
    else:

        state.ml.last_camera_location = ""

    if not state.office.door1open:
        state.ml.left_door_closed_ticks += 1
    if not state.office.door2open:
        state.ml.right_door_closed_ticks += 1
    if state.office.light1on:
        state.ml.left_light_on_ticks += 1
    if state.office.light2on:
        state.ml.right_light_on_ticks += 1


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

                if base_action == "foxy":
                    start_progress = max(0.0, min(1.0, float(int(start.get(base_action, 0))) / 3.0))
                elif base_action == "freddy":
                    start_progress = max(0.0, min(1.0, float(min(int(start.get(base_action, 0)), 4)) / 4.0))
                else:
                    start_progress = max(0.0, min(1.0, float(min(int(start.get(base_action, 0)), 8)) / 8.0))

            cur_progress = _ml_progress_value(base_action, anims)
            proximity_gain = max(0.0, cur_progress - start_progress)
            door_now = _ml_door_bonus(base_action, anims)


            drained = max(0.0, float(start_power) - float(state.office.power_remaining))
            drain_score = max(0.0, min(1.0, drained / 15.0))





            reward = (0.50 * proximity_gain) + (0.35 * drain_score) + (0.15 * door_now)



            if action.endswith("_retreat"):
                door_closed_at_start = False
                if base_action == "bonnie":
                    door_closed_at_start = (not start_door1open)
                elif base_action in {"chica", "freddy"}:
                    door_closed_at_start = (not start_door2open)
                reposition = 1.0 if (door_closed_at_start and start_door_bonus >= 1.0 and door_now <= 0.0) else 0.0
                reward = min(1.0, float(reward) + (0.20 * reposition))
            _ml_resolve_pending(state, reward=reward)


    if state.ml.nudge_cooldown > 0:
        return


    progress = 0.0
    if state.timers.game_timer > 0:
        progress = max(0.0, min(1.0, state.timers.game_timer / 360000.0))
    expected_power = 100.0 - (85.0 * progress)
    power_error = float(state.office.power_remaining) - expected_power

    perf = max(-1.0, min(1.0, power_error / 25.0))




    base_prob = 0.00045 if state.office.monitor_up else 0.00030
    late = progress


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
    prob = min(prob, 0.0030)
    if random.random() >= prob:
        return

    def can_use(label: str) -> bool:
        return label in {"bonnie", "chica", "freddy", "foxy"}

    def positions_valid() -> bool:
        if not (0 <= anims.bonnie.in_room <= 9):
            return False
        if not (0 <= anims.chica.in_room <= 9):
            return False
        if not (0 <= anims.freddy.in_room <= 5):
            return False
        if not (0 <= anims.foxy.stage <= 3):
            return False

        occ: dict[int, int] = {}
        for room in (anims.bonnie.in_room, anims.chica.in_room, anims.freddy.in_room):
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
            anims.chica.in_room,
            anims.chica.player_death,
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
            anims.chica.in_room,
            anims.chica.player_death,
            anims.freddy.in_room,
            anims.freddy.player_death,
            anims.foxy.stage,
            anims.foxy.player_death,
            state.office.power_remaining,
        ) = prev
        return False



    bucket_params = state.ml.bandit.get(bucket, {})
    candidates: list[tuple[float, str]] = []
    all_actions = (
        "bonnie",
        "bonnie_rush",
        "bonnie_retreat",
        "chica",
        "chica_drain",
        "chica_retreat",
        "freddy",
        "freddy_retreat",
        "foxy",
    )
    for action in all_actions:
        base = _ml_base_action(action)
        if not can_use(base):
            continue


        ab = bucket_params.get(action, [1.0, 1.0])
        score = _beta_thompson_score(float(ab[0]), float(ab[1]))
        score = min(1.0, score * _ml_action_bias(state, anims, action))
        candidates.append((score, action))

    if not candidates:
        return
    candidates.sort(reverse=True)





    explore_prob = 0.18 + 0.22 * (1.0 - late)
    confidence = max(0.0, min(1.0, (best_mean - 0.5) * 2.0))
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

            weights.append(1.0 / (1.0 + trials))

        first = random.choices(action_order, weights=weights, k=1)[0]
        rest = [a for a in action_order if a != first]
        random.shuffle(rest)
        action_order = [first, *rest]

    def chica_tick2() -> tuple[bool, bool]:

        before = anims.chica.in_room
        ok = attempt(
            "chica",
            lambda: anims.chica.tick2(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        )
        return ok, (ok and anims.chica.in_room != before)

    def chica_tick1() -> tuple[bool, bool]:

        moved = False

        def do() -> None:
            nonlocal moved
            moved = anims.chica.tick1(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            )

        ok = attempt("chica", do)
        return ok, moved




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
                    chica_in_room=anims.chica.in_room,
                    freddy_in_room=anims.freddy.in_room,
                ),
            )
            moved = ok and (anims.bonnie.in_room != before)
        elif action == "bonnie_rush":



            if state.ml.bonnie_rush_ticks <= 0:
                if anims.bonnie.in_room != 8:
                    assets_play("10sec.wav")
                state.ml.bonnie_rush_ticks = 1000
                ok = True
                moved = True
            else:
                ok = False
        elif action == "bonnie_retreat":
            def do() -> None:

                if anims.bonnie.in_room == 8 and (not state.office.door1open):
                    anims.bonnie.in_room = 4
                    anims.bonnie.player_death = False

            before = anims.bonnie.in_room
            ok = attempt("bonnie", do)
            moved = ok and (anims.bonnie.in_room != before)
        elif action == "chica":
            ok, moved = chica_tick2()
        elif action == "chica_drain":
            ok, moved = chica_tick1()
            if ok and moved:
                assets_play("nose.wav")
        elif action == "chica_retreat":
            def do() -> None:

                if anims.chica.in_room == 8 and (not state.office.door2open):
                    anims.chica.in_room = 1 + int(random.random() * 7)
                    anims.chica.player_death = False

            before = anims.chica.in_room
            ok = attempt("chica", do)
            moved = ok and (anims.chica.in_room != before)
        elif action == "freddy":
            before = anims.freddy.in_room
            ok = attempt(
                "freddy",
                lambda: anims.freddy.tick(
                    office=state.office,
                    chica_in_room=anims.chica.in_room,
                    bonnie_in_room=anims.bonnie.in_room,
                ),
            )

            moved = ok and (anims.freddy.in_room != before)
            if moved:
                assets_play("laught.wav")
        elif action == "freddy_retreat":
            def do() -> None:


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

            if ok and advanced:
                assets_play("tatan.wav")
            moved = ok and advanced


        if ok and (not moved):
            continue

        if ok and moved:

            if perf > 0.6:
                state.ml.nudge_cooldown = random.randint(300, 750)
            else:
                state.ml.nudge_cooldown = random.randint(420, 950)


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

    if not state.flags.start_game:
        return
    if not state.flags.advanced_ai:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return



    if state.ai.confuse_sfx_cooldown > 0:
        state.ai.confuse_sfx_cooldown -= 1
    else:
        perf = max(0.0, float(state.ai.last_difficulty_signal))
        base = 0.00025 if state.office.monitor_up else 0.00010
        prob = base * (0.25 + 0.75 * perf)
        if random.random() < prob:
            assets_play(random.choice(["tatan.wav", "laught.wav", "nose.wav"]))
            state.ai.confuse_sfx_cooldown = random.randint(900, 1600)




    if state.ai.move_nudge_cooldown > 0:
        state.ai.move_nudge_cooldown -= 1

    ai = state.ai
    ai.ticks_in_run += 1


    alpha = 0.01
    ai.ema_monitor_up = _ema(ai.ema_monitor_up, 1.0 if state.office.monitor_up else 0.0, alpha=alpha)
    ai.ema_left_door_closed = _ema(ai.ema_left_door_closed, 0.0 if state.office.door1open else 1.0, alpha=alpha)
    ai.ema_right_door_closed = _ema(ai.ema_right_door_closed, 0.0 if state.office.door2open else 1.0, alpha=alpha)
    ai.ema_left_light_on = _ema(ai.ema_left_light_on, 1.0 if state.office.light1on else 0.0, alpha=alpha)
    ai.ema_right_light_on = _ema(ai.ema_right_light_on, 1.0 if state.office.light2on else 0.0, alpha=alpha)


    cam_switched = 0.0
    if state.office.monitor_up:
        loc = state.flags.camera_location
        ai.camera_ticks[loc] = ai.camera_ticks.get(loc, 0) + 1
        ai.total_camera_ticks += 1
        if loc != ai.last_camera_location:
            ai.last_camera_location = loc
            cam_switched = 1.0

    ai.ema_camera_switch_rate = _ema(ai.ema_camera_switch_rate, cam_switched, alpha=alpha)


    drain = max(0.0, float(ai.last_power_remaining) - float(state.office.power_remaining))
    ai.last_power_remaining = float(state.office.power_remaining)
    ai.ema_power_drain_per_tick = _ema(ai.ema_power_drain_per_tick, drain, alpha=alpha)


    ai.ticks_since_learn += 1
    if ai.ticks_since_learn < 500:
        return
    ai.ticks_since_learn = 0




    progress = 0.0
    if state.timers.game_timer > 0:
        progress = max(0.0, min(1.0, state.timers.game_timer / 360000.0))


    expected_power = 100.0 - (85.0 * progress)
    power_error = float(state.office.power_remaining) - expected_power
    difficulty_signal = max(-1.0, min(1.0, power_error / 25.0))
    ai.last_difficulty_signal = float(difficulty_signal)

    lr = 0.35
    ai.learned_offset_common += lr * difficulty_signal

    ai.learned_offset_foxy -= lr * difficulty_signal


    if ai.ema_monitor_up > 0.60:
        ai.learned_offset_foxy -= 0.15
    if (ai.ema_left_door_closed + ai.ema_right_door_closed) * 0.5 > 0.55:
        ai.learned_offset_common += 0.10


    ai.learned_offset_common = max(-3.0, min(3.0, ai.learned_offset_common))
    ai.learned_offset_foxy = max(-3.0, min(3.0, ai.learned_offset_foxy))


    if (not state.flags.ml_ai) and ai.move_nudge_cooldown <= 0 and ai.last_difficulty_signal > 0.35:
        _advanced_ai_nudge_movement(state, anims)


def _advanced_ai_nudge_movement(state: GameState, anims: Animatronics) -> None:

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


    lo = 1200
    hi = 2200
    bonus = int(200 * min(1.0, max(0.0, perf)))
    ai.move_nudge_cooldown = random.randint(lo, hi) + bonus


    cam_heavy = ai.ema_monitor_up > 0.60
    door_heavy = ((ai.ema_left_door_closed + ai.ema_right_door_closed) * 0.5) > 0.55

    def can_use(label: str) -> bool:
        if state.flags.noche1:
            return label in {"bonnie", "chica"}
        if state.flags.noche2:
            return label in {"freddy", "foxy"}
        if state.flags.noche3:
            return label in {"bonnie", "chica"}
        if state.flags.noche4:
            return label in {"bonnie", "chica", "freddy", "foxy"}
        return False

    def positions_valid() -> bool:

        if not (0 <= anims.bonnie.in_room <= 9):
            return False
        if not (0 <= anims.chica.in_room <= 9):
            return False
        if not (0 <= anims.freddy.in_room <= 5):
            return False
        if not (0 <= anims.foxy.stage <= 3):
            return False


        occ: dict[int, int] = {}
        for room in (anims.bonnie.in_room, anims.chica.in_room, anims.freddy.in_room):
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
            anims.chica.in_room,
            anims.chica.player_death,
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
            anims.chica.in_room,
            anims.chica.player_death,
            anims.freddy.in_room,
            anims.freddy.player_death,
            anims.foxy.stage,
            anims.foxy.player_death,
            state.office.power_remaining,
        ) = prev
        return False


    if cam_heavy and state.office.monitor_up and state.flags.camera_location != "Pirate Cove":
        if anims.foxy.stage < 3:
            if attempt(
                "foxy",
                lambda: anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location),
            ):
                return



    if state.office.door1open and (not state.office.door2open):
        if attempt(
            "bonnie",
            lambda: anims.bonnie.tick2(
                office=state.office,
                chica_in_room=anims.chica.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        ):
            return
    if state.office.door2open and (not state.office.door1open):
        if attempt(
            "chica",
            lambda: anims.chica.tick2(
                office=state.office,
                bonnie_in_room=anims.bonnie.in_room,
                freddy_in_room=anims.freddy.in_room,
            ),
        ):
            return


    if state.office.door1open and state.office.door2open:
        if door_heavy:
            if attempt(
                "freddy",
                lambda: anims.freddy.tick(
                    office=state.office,
                    chica_in_room=anims.chica.in_room,
                    bonnie_in_room=anims.bonnie.in_room,
                ),
            ):
                return
        else:

            if attempt(
                "bonnie",
                lambda: anims.bonnie.tick2(
                    office=state.office,
                    chica_in_room=anims.chica.in_room,
                    freddy_in_room=anims.freddy.in_room,
                ),
            ):
                return


        if attempt(
            "chica",
            lambda: anims.chica.tick2(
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


    return


def _apply_advanced_ai_ias(
    state: GameState,
    *,
    base_bonnie: int,
    base_chica: int,
    base_freddy: int,
    base_foxy: int,
) -> tuple[int, int, int, int]:



    has_model = (abs(state.ai.learned_offset_common) > 1e-6) or (abs(state.ai.learned_offset_foxy) > 1e-6)
    if (not state.flags.advanced_ai) and (not has_model):
        return base_bonnie, base_chica, base_freddy, base_foxy

    common = state.ai.learned_offset_common
    foxy_off = state.ai.learned_offset_foxy

    bonnie = _clamp_int(round(base_bonnie + common), 0, 20)
    chica = _clamp_int(round(base_chica + common), 0, 20)
    freddy = _clamp_int(round(base_freddy + common), 0, 20)


    foxy_min = 0 if base_foxy == 0 else 1
    foxy = _clamp_int(round(base_foxy + foxy_off), foxy_min, 20)
    return bonnie, chica, freddy, foxy


@dataclass(slots=True)
class JavaTickStepper:

    carry_ms: int = 0

    def advance(self, dt_ms: int, *, java_tick_ms: int) -> int:
        self.carry_ms += dt_ms
        ticks = self.carry_ms // java_tick_ms
        self.carry_ms = self.carry_ms % java_tick_ms
        return int(ticks)


def decrease_power(state: GameState) -> None:
    usage = state.office.usage



    drain_scale = 0.55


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

    if state.flags.if_loading:
        return
    if state.flags.lose_screen:
        return
    if state.flags.start_game:
        return

    state.timers.menu_bg_tick += 1
    if state.timers.menu_bg_tick < max(1, int(ticks_per_frame)):
        return

    state.timers.menu_bg_tick = 0
    state.timers.menu_bg_frame = (state.timers.menu_bg_frame + 1) % 4


def update_startup_loading(state: GameState, *, duration_ticks: int = 100) -> None:

    if not state.flags.if_loading:
        return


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


        if state.timers.static_remaining <= 0 and assets_stop is not None:
            assets_stop("Static2.wav")


def update_camera_pan(state: GameState) -> None:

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

    if not state.flags.start_game:
        return
    if not state.office.monitor_up:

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


    state.timers.camera_interference_offset_x = random.randint(-1, 1)
    state.timers.camera_interference_offset_y = random.randint(-1, 1)


def update_camera_blackout(state: GameState) -> None:

    if state.timers.camera_blackout_remaining > 0:
        state.timers.camera_blackout_remaining -= 1


def update_fan_animation(state: GameState) -> None:

    if not state.flags.start_game:
        return
    if state.office.monitor_up:
        return
    if state.flags.monitor_transition:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    state.timers.fan_tick += 1

    if state.timers.fan_tick < 4:
        return
    state.timers.fan_tick = 0
    state.timers.fan_frame = (state.timers.fan_frame + 1) % 3


def update_ambient_audio(state: GameState, *, assets_play, assets_stop) -> None:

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


    for snd in ("Mainmenu1.wav", "Ambiance1.wav", "Ambience2.wav"):
        assets_stop(snd)

    state.timers.ambient_mode = desired_mode

    if desired_mode == "menu":
        assets_play("Mainmenu1.wav", loops=-1)
    elif desired_mode == "game":

        assets_play("Ambience2.wav", loops=-1)
        assets_play("Ambiance1.wav", loops=-1)


def update_looping_sfx(state: GameState, *, assets_play, assets_stop) -> None:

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

    if not state.flags.lose_screen:
        return


    state.flags.start_game = False
    state.flags.start_clicked = False
    state.flags.monitor_transition = False
    state.office.monitor_up = False

    state.timers.lose_ticks += 1
    if state.timers.lose_ticks >= duration_ticks:
        state.flags.lose_screen = False
        state.timers.lose_ticks = 0


def update_office_pan(state: GameState) -> None:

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


    if not (-300 <= office_view <= 0):
        office_view = max(-300, min(0, office_view))

    if mouse_x < 400 and not (office_view + 5 > 0):
        office_view += 7
    elif mouse_x > 880 and (office_view - 5 > -300):
        office_view -= 7

    state.flags.office_view = max(-300, min(0, office_view))


def update_door_animation(state: GameState) -> None:

    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return


    state.timers.left_door_tick += 1
    if state.timers.left_door_tick >= 2:
        state.timers.left_door_tick = 0
        if not state.office.door1open:
            if state.timers.left_door_frame < 13:
                state.timers.left_door_frame += 1
        else:
            if state.timers.left_door_frame > 0:
                state.timers.left_door_frame -= 1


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

    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.game_win:
        return
    if not state.flags.power_out_flicker:
        return



    if state.timers.lightoff_state == 0 and state.timers.lightoff_tick == 0:
        for snd in (
            "correr.wav",
            "FoxyKnock.wav",
            "Static2.wav",
            "Ambiance3.wav",
        ):
            assets_stop(snd)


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





    difficulty = state.flags.difficulty




    prev_bon = int(anims.bonnie.in_room)
    prev_chi = int(anims.chica.in_room)
    prev_fre = int(anims.freddy.in_room)
    prev_fox_stage = int(anims.foxy.stage)

    moved_bon = False
    moved_chi = False
    moved_fre = False
    moved_fox = False

    def _conflict_winner(labels: list[str]) -> str:

        priority = {"bonnie": 3, "chica": 2, "freddy": 1, "foxy": 0}
        if not state.flags.ml_ai:
            return max(labels, key=lambda x: (priority.get(x, -1), x))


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
            elif label == "chica":
                anims.chica.in_room = prev_chi
                anims.chica.player_death = False
                moved_chi = False
            elif label == "freddy":
                anims.freddy.in_room = prev_fre
                anims.freddy.player_death = False
                moved_fre = False

        def force_clear(label: str) -> None:


            if label == "bonnie":
                anims.bonnie.in_room = 0
                anims.bonnie.player_death = False
            elif label == "chica":
                anims.chica.in_room = 0
                anims.chica.player_death = False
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


            still = set()
            for l in labels:
                if l == "bonnie" and anims.bonnie.in_room in (1, 2):
                    still.add("bonnie")
                if l == "chica" and anims.chica.in_room in (1, 2):
                    still.add("chica")
                if l == "freddy" and anims.freddy.in_room == 1:
                    still.add("freddy")
            if len(still) >= 2:
                for l in losers:
                    force_clear(l)


        dining: list[str] = []
        if anims.bonnie.in_room in (1, 2):
            dining.append("bonnie")
        if anims.chica.in_room in (1, 2):
            dining.append("chica")
        if anims.freddy.in_room == 1:
            dining.append("freddy")
        resolve(dining)


        east_a: list[str] = []
        if anims.chica.in_room in (5, 6):
            east_a.append("chica")
        if anims.freddy.in_room == 3:
            east_a.append("freddy")
        if len(east_a) >= 2:
            win = _conflict_winner(east_a)
            for l in east_a:
                if l != win:
                    revert(l)
            if anims.chica.in_room in (5, 6) and anims.freddy.in_room == 3:
                for l in east_a:
                    if l != win:
                        force_clear(l)


        east_b: list[str] = []
        if anims.chica.in_room == 7:
            east_b.append("chica")
        if anims.freddy.in_room == 4:
            east_b.append("freddy")
        if len(east_b) >= 2:
            win = _conflict_winner(east_b)
            for l in east_b:
                if l != win:
                    revert(l)
            if anims.chica.in_room == 7 and anims.freddy.in_room == 4:
                for l in east_b:
                    if l != win:
                        force_clear(l)


        rest: list[str] = []
        if anims.chica.in_room in (3, 4):
            rest.append("chica")
        if anims.freddy.in_room == 2:
            rest.append("freddy")
        if len(rest) >= 2:
            win = _conflict_winner(rest)
            for l in rest:
                if l != win:
                    revert(l)
            if anims.chica.in_room in (3, 4) and anims.freddy.in_room == 2:
                for l in rest:
                    if l != win:
                        force_clear(l)



        if state.timers.foxy_run_frame and anims.bonnie.in_room == 5:
            revert("bonnie")
            if state.timers.foxy_run_frame and anims.bonnie.in_room == 5:
                force_clear("bonnie")




        moved_map = {
            "bonnie": bool(moved_bon),
            "chica": bool(moved_chi),
            "freddy": bool(moved_fre),
        }

        for room in range(1, 9):
            occ: list[str] = []
            if anims.bonnie.in_room == room:
                occ.append("bonnie")
            if anims.chica.in_room == room:
                occ.append("chica")
            if anims.freddy.in_room == room:
                occ.append("freddy")
            if len(occ) <= 1:
                continue

            movers = [o for o in occ if moved_map.get(o, False)]
            if len(movers) == 1:

                revert(movers[0])
            elif len(movers) >= 2:
                win = _conflict_winner(movers)
                for m in movers:
                    if m != win:
                        revert(m)
            else:

                win = _conflict_winner(occ)
                for o in occ:
                    if o != win:
                        force_clear(o)

    def camera_view_key() -> tuple:

        loc = state.flags.camera_location

        if loc == "Show Stage":
            bon0 = anims.bonnie.in_room == 0
            chi0 = anims.chica.in_room == 0
            fre0 = anims.freddy.in_room == 0
            if (not bon0) and (not chi0) and (not fre0):
                return (loc, "none")
            if bon0 and chi0 and fre0:
                return (loc, "all", "n4" if state.flags.noche4 else "std")
            if (not bon0) and chi0 and fre0:
                return (loc, "no_bonnie")
            if bon0 and (not chi0) and fre0:
                return (loc, "no_chica")
            if (not bon0) and (not chi0) and fre0:
                return (loc, "freddilook")
            if bon0 and chi0 and (not fre0):
                return (loc, "no_freddy")
            return (loc, "stage")

        if loc == "Dining Area":
            bon = anims.bonnie.in_room
            chi = anims.chica.in_room
            fre = anims.freddy.in_room
            if bon not in (1, 2) and chi not in (1, 2) and fre != 1:
                return (loc, "none")
            if bon == 1 and chi != 1 and fre != 1:
                return (loc, "bonnie_far")
            if chi == 1 and bon != 1 and fre != 1:
                return (loc, "chica_far")
            if bon == 2:
                return (loc, "bonnie_close")
            if chi == 2:
                return (loc, "chica_close")
            if fre == 1:
                return (loc, "freddy")
            return (loc, "none")

        if loc == "East Hall A":
            chi = anims.chica.in_room
            fre = anims.freddy.in_room
            if chi == 5 and fre != 3 and chi != 6:
                return (loc, "chica_far")
            if chi == 6 and fre != 3 and chi != 5:
                return (loc, "chica_close")
            if fre == 3 and chi not in (5, 6):
                return (loc, "freddy")
            return (loc, "none")

        if loc == "East Hall B":
            chi = anims.chica.in_room
            fre = anims.freddy.in_room
            if chi == 7 and fre != 4:
                return (loc, "chica")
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
            chi = anims.chica.in_room
            fre = anims.freddy.in_room
            if chi == 3 and fre != 2 and chi != 4:
                return (loc, "chica_far")
            if chi == 4 and fre != 2 and chi != 3:
                return (loc, "chica_close")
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

        if state.timers.static_remaining > 0:
            return
        state.timers.camera_blackout_remaining = max(state.timers.camera_blackout_remaining, ticks)

    def set_ai(base: int) -> None:
        bon, chi, fre, fox = _apply_advanced_ai_ias(
            state,
            base_bonnie=base,
            base_chica=base,
            base_freddy=base,
            base_foxy=base,
        )
        anims.bonnie.ia = bon
        anims.chica.ia = chi
        anims.freddy.ia = fre
        anims.foxy.ia = fox

    def _night4_grant_block_bonus() -> None:

        if not state.flags.noche4:
            return
        state.office.power_remaining = min(100.0, float(state.office.power_remaining) + 3.5)

    def _night4_freddy_door_sabotage() -> bool:

        if not state.flags.noche4:
            return False
        if state.timers.night4_freddy_door_hack_cooldown > 0:
            return False

        left_threat = bool(anims.bonnie.in_room == 8) or bool(state.timers.foxy_time)
        right_threat = bool(anims.chica.in_room == 8) or bool(anims.freddy.in_room >= 4)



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

        return _ml_choose_bonnie_room_n3(state, anims)

    def _night4_apply_hybrid_effects() -> None:

        nonlocal moved_bon, moved_chi, moved_fre, moved_fox



        if anims.chica.in_room == 0:
            state.timers.night4_chica_missing_ticks += 1
            if state.timers.night4_chica_missing_ticks >= 1200:
                view_before = camera_view_key()
                before = anims.chica.in_room
                anims.chica.in_room = random.randint(3, 7)
                anims.chica.player_death = False
                moved_chi = moved_chi or (anims.chica.in_room != before)
                state.timers.night4_chica_missing_ticks = 0
                if anims.chica.in_room != before and camera_view_key() != view_before:
                    trigger_camera_blackout(ticks=6)
        else:
            state.timers.night4_chica_missing_ticks = 0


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

        def use_chica() -> bool:
            nonlocal moved_chi
            view_before = camera_view_key()
            action = random.choices(
                ["tick", "tick2", "drain", "retreat"],
                weights=[2.0, 3.0, 2.3, 1.4],
                k=1,
            )[0]
            before = anims.chica.in_room
            was_blocked = (before == 8) and (not state.office.door2open)

            if action == "tick":
                anims.chica.tick(
                    office=state.office,
                    bonnie_in_room=anims.bonnie.in_room,
                    freddy_in_room=anims.freddy.in_room,
                )
            elif action == "tick2":
                anims.chica.tick2(
                    office=state.office,
                    bonnie_in_room=anims.bonnie.in_room,
                    freddy_in_room=anims.freddy.in_room,
                )
            elif action == "drain":
                moved_local = anims.chica.tick1(
                    office=state.office,
                    bonnie_in_room=anims.bonnie.in_room,
                    freddy_in_room=anims.freddy.in_room,
                )
                if moved_local:
                    assets_play("nose.wav")
            else:
                if anims.chica.in_room == 8 and (not state.office.door2open):
                    anims.chica.in_room = 1 + int(random.random() * 7)
                    anims.chica.player_death = False

            moved = anims.chica.in_room != before
            moved_chi = moved_chi or moved
            if was_blocked and anims.chica.in_room != 9:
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
                    chica_in_room=anims.chica.in_room,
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


        weights = {
            "bonnie": 2.9,
            "chica": 2.6,
            "freddy": 3.9,
            "foxy": 1.8,
        }

        if state.office.door1open and (not state.office.door2open):
            weights["bonnie"] += 0.9
        if state.office.door2open and (not state.office.door1open):
            weights["chica"] += 0.9
        if state.office.monitor_up and state.flags.camera_location != "Pirate Cove":
            weights["foxy"] += 0.7
        if state.timers.night4_bonnie_no_door_ticks >= 4500:
            weights["bonnie"] += 2.0

        labels = ["bonnie", "chica", "freddy", "foxy"]
        order = random.choices(labels, weights=[weights[l] for l in labels], k=1)
        order += [l for l in labels if l != order[0]]

        for label in order:
            ok = False
            if label == "bonnie":
                ok = use_bonnie()
            elif label == "chica":
                ok = use_chica()
            elif label == "freddy":
                ok = use_freddy()
            else:
                ok = use_foxy()

            if ok:
                return



    if state.office.monitor_up and state.flags.camera_location == "Pirate Cove":
        state.timers.foxy_watch_freeze = 500
    elif state.timers.foxy_watch_freeze > 0:
        state.timers.foxy_watch_freeze -= 1

    if state.timers.night4_freddy_door_hack_cooldown > 0:
        state.timers.night4_freddy_door_hack_cooldown -= 1



    should_start_foxy_run = (
        (state.flags.noche2 or state.flags.noche4)
        and state.office.monitor_up
        and (not state.timers.foxy_time)
        and state.timers.foxy_run_frame == 0
        and state.flags.camera_location == "West Hall A"
        and anims.foxy.stage >= 3
    )




    if should_start_foxy_run and anims.bonnie.in_room == 5:
        if state.flags.ml_ai:
            win = _conflict_winner(["bonnie", "foxy"])
            if win == "bonnie":
                should_start_foxy_run = False

    if should_start_foxy_run:
        state.timers.foxy_run_frame = 1
        state.timers.foxy_run_tick = 0

        anims.foxy.stage = 3
        assets_play("correr.wav")


    if state.office.monitor_up and state.timers.foxy_run_frame:
        state.timers.foxy_run_tick += 1
        if state.timers.foxy_run_tick >= 7:
            state.timers.foxy_run_tick = 0
            state.timers.foxy_run_frame += 1
            if state.timers.foxy_run_frame > 31:

                state.office.monitor_up = False
                state.timers.foxy_run_frame = 0
                state.timers.foxy_run_tick = 0
                state.timers.foxy_time = True
                state.timers.foxy_time_timer = 0


    if state.timers.foxy_time:
        threshold = 1000 if state.flags.noche2 else 900
        if state.timers.foxy_time_timer < threshold:
            state.timers.foxy_time_timer += 1
        if state.timers.foxy_time_timer >= threshold:
            if state.office.door1open:
                anims.foxy.player_death = True

                state.timers.foxy_time = False
            else:
                assets_play("FoxyKnock.wav")
                if state.flags.noche4:

                    state.office.power_remaining -= 6 * 0.55
                    if state.office.power_remaining < 0:
                        state.office.power_remaining = 0
                    _night4_grant_block_bonus()

                anims.foxy.stage = 1
                state.timers.foxy_time = False
            state.timers.foxy_time_timer = 0

    state.timers.chica_minute_ticks += 1
    if anims.chica.in_room >= 8:
        state.timers.chica_reached_door_in_window = True
    if state.timers.chica_minute_ticks >= 6000:
        if (not state.timers.chica_reached_door_in_window) and anims.chica.in_room < 8:
            view_before = camera_view_key()
            anims.chica.in_room = 8
            anims.chica.player_death = False
            moved_chi = True
            if camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)
        state.timers.chica_minute_ticks = 0
        state.timers.chica_reached_door_in_window = anims.chica.in_room >= 8


    if state.flags.noche1 and not (state.flags.noche2 or state.flags.noche3 or state.flags.noche4):
        set_ai(3)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chica_in_room=anims.chica.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        state.timers.chica_tick += 1
        if state.timers.chica_tick >= difficulty:
            state.timers.chica_tick = 0
            view_before = camera_view_key()
            before = anims.chica.in_room
            anims.chica.tick(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chica.in_room != before)
            if anims.chica.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        _resolve_camera_zone_conflicts()


    if state.flags.noche2:
        set_ai(5)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chica_in_room=anims.chica.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        state.timers.chica_tick += 1
        if state.timers.chica_tick >= difficulty:
            state.timers.chica_tick = 0
            view_before = camera_view_key()
            before = anims.chica.in_room
            anims.chica.tick(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chica.in_room != before)
            if anims.chica.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        freddy_threshold = max(1, difficulty - 200)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            anims.freddy.tick(office=state.office, chica_in_room=anims.chica.in_room, bonnie_in_room=anims.bonnie.in_room)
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

        state.timers.chica_tick += 1
        if state.timers.chica_tick >= difficulty:
            state.timers.chica_tick = 0
            view_before = camera_view_key()
            before = anims.chica.in_room
            moved = anims.chica.tick1(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chica.in_room != before)
            if moved:
                assets_play("nose.wav")
            if anims.chica.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        _resolve_camera_zone_conflicts()

        return


    if state.flags.noche4:
        set_ai(9)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            view_before = camera_view_key()
            before = anims.bonnie.in_room
            was_blocked = (before == 8) and (not state.office.door1open)
            anims.bonnie.tick2(office=state.office, chica_in_room=anims.chica.in_room, freddy_in_room=anims.freddy.in_room)
            moved_bon = moved_bon or (anims.bonnie.in_room != before)
            if was_blocked and anims.bonnie.in_room != 9:
                _night4_grant_block_bonus()
            if anims.bonnie.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)

        chica_threshold = max(1, difficulty - 180)
        state.timers.chica_tick += 1
        if state.timers.chica_tick >= chica_threshold:
            state.timers.chica_tick = 0
            view_before = camera_view_key()
            before = anims.chica.in_room
            was_blocked = (before == 8) and (not state.office.door2open)
            anims.chica.tick2(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            moved_chi = moved_chi or (anims.chica.in_room != before)
            if was_blocked and anims.chica.in_room != 9:
                _night4_grant_block_bonus()
            if anims.chica.in_room != before and camera_view_key() != view_before:
                trigger_camera_blackout(ticks=6)


        freddy_threshold = max(1, difficulty - 320)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            was_blocked = (before == 4) and (not state.office.door2open)
            anims.freddy.tick(office=state.office, chica_in_room=anims.chica.in_room, bonnie_in_room=anims.bonnie.in_room)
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


        _night4_apply_hybrid_effects()


        if state.office.monitor_up and anims.bonnie.in_room == 8:
            trigger_camera_blackout(ticks=20)

        _resolve_camera_zone_conflicts()

        return


def update_death(state: GameState, anims: Animatronics, *, assets_stop=None) -> None:
    if not state.flags.start_game:
        return

    if state.flags.game_win:
        return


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
        elif anims.chica.player_death and (not state.office.monitor_up):
            state.flags.death = True
            state.flags.death_timer = 0
            state.timers.death_kind = "chica"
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


    state.timers.death_frame_tick += 1
    if state.timers.death_frame_tick >= 4:
        state.timers.death_frame_tick = 0
        state.timers.death_frame += 1


    kind = state.timers.death_kind
    last_frame = {
        "bonnie": 11,
        "chica": 16,
        "freddy": 28,
        "foxy": 19,
        "golden": 16,
        "powerout": 20,
    }.get(kind, 1)

    if state.timers.death_frame >= last_frame:
        state.flags.death_timer += 1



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

        if state.flags.ml_ai and state.ml.pending is not None:

            _ml_resolve_pending(state, reward=1.0)
        state.flags.lose_screen = True


        state.flags.start_game = False
        state.flags.start_clicked = False
        state.flags.death = False
        state.flags.death_timer = 0
        state.flags.power_out = False
        state.flags.power_out_flicker = False
        state.flags.game_win = False
        state.flags.monitor_transition = False
        state.flags.monitor_target_up = False
        state.office = state.office.__class__()
        state.flags.camera_location = "Show Stage"
        state.flags.office_view = -100
        state.timers = state.timers.__class__()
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

    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return

    if state.timers.game_timer < 360000:
        state.timers.game_timer += 11

    if state.timers.game_timer >= 360000:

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

    if not state.flags.start_game:
        return False
    if not state.flags.game_win:
        return False


    state.timers.win_tick += 1
    if state.timers.win_tick >= 18:
        state.timers.win_tick = 0
        state.timers.win_frame += 1

    if state.timers.win_frame <= 50:
        return False


    if state.flags.ml_ai and state.ml.pending is not None:

        _ml_resolve_pending(state, reward=0.0)
    assets_stop("Ambiance3.wav")
    assets_stop("correr.wav")
    assets_stop("FoxyKnock.wav")
    assets_stop("Static2.wav")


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

    state.menu.contu1 = False

    _reset_to_menu_after_run(state, anims)

    return True
