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
    if ai.move_nudge_cooldown <= 0 and ai.last_difficulty_signal > 0.35:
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

    # Otherwise pressure the side that is open (forces the player to react).
    # Use tick2 variants because they respect door/camera restrictions already.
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

    # If both doors are open, pick one based on player habits.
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
            # Slight bias towards Bonnie when player isn't door-heavy.
            if attempt(
                "bonnie",
                lambda: anims.bonnie.tick2(
                    office=state.office,
                    chicka_in_room=anims.chicka.in_room,
                    freddy_in_room=anims.freddy.in_room,
                ),
            ):
                return

        # Fallback: if the preferred target couldn't move (restrictions/collisions), try another.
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

    # Foxy run-camera event (Noche2/Noche4): only start when Foxy is actually ready
    # (stage 3). Once started, the sequence continues deterministically.
    should_start_foxy_run = (
        (state.flags.noche2 or state.flags.noche4)
        and state.office.monitor_up
        and (not state.timers.foxy_time)
        and state.timers.foxy_run_frame == 0
        and state.flags.camera_location == "West Hall A"
        and anims.foxy.stage >= 3
    )
    if should_start_foxy_run:
        state.timers.foxy_run_frame = 1
        state.timers.foxy_run_tick = 0
        assets_play("correr.wav")

    # Advance run sequence if it's in progress.
    if state.office.monitor_up and state.timers.foxy_run_frame:
        state.timers.foxy_run_tick += 1
        if state.timers.foxy_run_tick >= 7:
            state.timers.foxy_run_tick = 0
            state.timers.foxy_run_frame += 1
            if state.timers.foxy_run_frame > 31:
                # End of cutscene: drop monitor and start the attack timer.
                state.office.monitor_up = False
                state.timers.foxy_run_frame = 0
                state.timers.foxy_run_tick = 0
                state.timers.foxy_time = True
                state.timers.foxy_time_timer = 0
                # Prevent the run from retriggering while Foxy is resolving.
                anims.foxy.stage = 0

    # Foxy attack resolution timer
    if state.timers.foxy_time:
        threshold = 1000 if state.flags.noche2 else 900
        if state.timers.foxy_time_timer < threshold:
            state.timers.foxy_time_timer += 1
        if state.timers.foxy_time_timer >= threshold:
            if state.office.door1open:
                anims.foxy.player_death = True
            else:
                assets_play("FoxyKnock.wav")
                if state.flags.noche4:
                    # Power hit tuning (keep consistent with global lower drain).
                    state.office.power_remaining -= 6 * 0.55
                    if state.office.power_remaining < 0:
                        state.office.power_remaining = 0
                anims.foxy.stage = 1
                state.timers.foxy_time = False
            state.timers.foxy_time_timer = 0

    # Night 1 baseline AI values (from Noche1.run): Main.Ai = 3
    if state.flags.noche1 and not (state.flags.noche2 or state.flags.noche3 or state.flags.noche4 or state.flags.custom):
        set_ai(3)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            if anims.bonnie.in_room != before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            before = anims.chicka.in_room
            anims.chicka.tick(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            if anims.chicka.in_room != before:
                trigger_camera_blackout(ticks=6)

    # Night 2: AI=5, Freddy ticks at (Difficulty-200), Foxy ticks at Difficulty
    if state.flags.noche2:
        set_ai(5)

        freddy_threshold = max(1, difficulty - 200)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            anims.freddy.tick(office=state.office, chicka_in_room=anims.chicka.in_room, bonnie_in_room=anims.bonnie.in_room)
            if anims.freddy.in_room != before:
                assets_play("laught.wav")

        state.timers.foxy_tick += 1
        if state.timers.foxy_tick >= difficulty:
            state.timers.foxy_tick = 0
            before_stage = anims.foxy.stage
            advanced = anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location)
            if advanced:
                assets_play("tatan.wav")
            if anims.foxy.stage != before_stage:
                trigger_camera_blackout(ticks=6)

        return

    # Night 3: AI=7, Bonnie tick1 every 1000 ticks with 10sec sound, Chicka tick1 at Difficulty
    if state.flags.noche3:
        set_ai(7)

        if state.timers.bonnie_tick < 1000:
            if state.timers.bonnie_tick == 0 and anims.bonnie.in_room != 8:
                assets_play("10sec.wav")
            state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= 1000:
            before = anims.bonnie.in_room
            anims.bonnie.tick1(office=state.office)
            if anims.bonnie.in_room != before:
                trigger_camera_blackout(ticks=6)
            state.timers.bonnie_tick = 0

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            before = anims.chicka.in_room
            moved = anims.chicka.tick1(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            if moved:
                assets_play("nose.wav")
            if anims.chicka.in_room != before:
                trigger_camera_blackout(ticks=6)

        return

    # Night 4: AI=9, Bonnie tick2 at Difficulty, Chicka tick2 at Difficulty, Freddy tick at (Difficulty-200), Foxy tick1 at Difficulty
    if state.flags.noche4:
        set_ai(9)

        state.timers.bonnie_tick += 1
        if state.timers.bonnie_tick >= difficulty:
            state.timers.bonnie_tick = 0
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            if anims.bonnie.in_room != before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            before = anims.chicka.in_room
            anims.chicka.tick2(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            if anims.chicka.in_room != before:
                trigger_camera_blackout(ticks=6)

        freddy_threshold = max(1, difficulty - 200)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            anims.freddy.tick(office=state.office, chicka_in_room=anims.chicka.in_room, bonnie_in_room=anims.bonnie.in_room)
            if anims.freddy.in_room != before:
                assets_play("laught.wav")

        state.timers.foxy_tick += 1
        if state.timers.foxy_tick >= difficulty:
            state.timers.foxy_tick = 0
            before_stage = anims.foxy.stage
            advanced = anims.foxy.tick1(office=state.office, camera_location=state.flags.camera_location)
            if advanced:
                assets_play("tatan.wav")
            if anims.foxy.stage != before_stage:
                trigger_camera_blackout(ticks=6)

        # If Bonnie is right at the left door on Night 4, briefly disrupt the cameras.
        if state.office.monitor_up and anims.bonnie.in_room == 8:
            trigger_camera_blackout(ticks=20)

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
            before = anims.bonnie.in_room
            anims.bonnie.tick2(office=state.office, chicka_in_room=anims.chicka.in_room, freddy_in_room=anims.freddy.in_room)
            if anims.bonnie.in_room != before:
                trigger_camera_blackout(ticks=6)

        state.timers.chicka_tick += 1
        if state.timers.chicka_tick >= difficulty:
            state.timers.chicka_tick = 0
            before = anims.chicka.in_room
            anims.chicka.tick2(office=state.office, bonnie_in_room=anims.bonnie.in_room, freddy_in_room=anims.freddy.in_room)
            if anims.chicka.in_room != before:
                trigger_camera_blackout(ticks=6)

        # Freddy ticks a bit faster in later nights in the Java code; approximate with (difficulty - 200) floor.
        freddy_threshold = max(1, difficulty - 200)
        state.timers.freddy_tick += 1
        if state.timers.freddy_tick >= freddy_threshold:
            state.timers.freddy_tick = 0
            before = anims.freddy.in_room
            anims.freddy.tick(office=state.office, chicka_in_room=anims.chicka.in_room, bonnie_in_room=anims.bonnie.in_room)
            if anims.freddy.in_room != before:
                assets_play("laught.wav")

        state.timers.foxy_tick += 1
        if state.timers.foxy_tick >= difficulty:
            state.timers.foxy_tick = 0
            before_stage = anims.foxy.stage
            advanced = anims.foxy.tick(office=state.office, camera_location=state.flags.camera_location)
            if advanced:
                assets_play("tatan.wav")
            if anims.foxy.stage != before_stage:
                trigger_camera_blackout(ticks=6)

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
    assets_stop("6-Am.wav")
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
        state.menu.costom = True

    state.menu.contu1 = False

    _reset_to_menu_after_run(state, anims)

    return True
