from __future__ import annotations

from pathlib import Path

import pygame

from .animatronics import Animatronics
from .assets import AssetManager
from .constants import FPS, JAVA_TICK_MS, WINDOW_HEIGHT, WINDOW_WIDTH
from .logic import (
    JavaTickStepper,
    reset_advanced_ai_run,
    update_ml_ai,
    update_camera_blackout,
    update_camera_interference,
    update_camera_static,
    update_camera_pan,
    update_ambient_audio,
    update_advanced_ai,
    update_animatronics,
    update_death,
    update_door_animation,
    update_fan_animation,
    update_looping_sfx,
    update_lose_screen,
    update_menu_background,
    update_office_pan,
    update_game_clock,
    update_game_win,
    update_menu_transition,
    update_monitor_transition,
    update_power,
    update_powerout_flicker,
    update_startup_loading,
)
from .progress import apply_progress_to_state, clear_progress, load_progress, save_progress
from .render import Renderer
from .state import GameState


def _handle_menu_click(state: GameState, x: int, y: int, *, on_progress_change=None) -> None:
    if not state.menu.costom1:
        # New game
        if (not state.flags.start_game) and 100 <= x <= 310 and 400 <= y <= 450:
            state.flags.noche1 = True
            state.flags.noche2 = state.flags.noche3 = state.flags.noche4 = False
            state.flags.custom = False
            state.flags.start_clicked = True
            return

        # Toggle continue list
        if (not state.flags.start_game) and 100 <= x <= 310 and 460 <= y <= 500 and state.menu.contu:
            state.menu.contu1 = not state.menu.contu1
            return

        # Select nights when continue list is open (positions match Java Window.paintComponent)
        if (not state.flags.start_game) and state.menu.contu and state.menu.contu1:
            if 360 <= x <= 520 and 450 <= y <= 490:
                state.flags.noche1 = True
                state.flags.noche2 = state.flags.noche3 = state.flags.noche4 = False
                state.flags.custom = False
                state.flags.start_clicked = True
                return
            if 570 <= x <= 730 and 450 <= y <= 490:
                if not state.menu.noche2_unlocked:
                    return
                state.flags.noche2 = True
                state.flags.noche1 = state.flags.noche3 = state.flags.noche4 = False
                state.flags.custom = False
                state.flags.start_clicked = True
                return
            if 360 <= x <= 520 and 500 <= y <= 540:
                if not state.menu.noche3_unlocked:
                    return
                state.flags.noche3 = True
                state.flags.noche1 = state.flags.noche2 = state.flags.noche4 = False
                state.flags.custom = False
                state.flags.start_clicked = True
                return
            if 570 <= x <= 730 and 500 <= y <= 540:
                if not state.menu.noche4_unlocked:
                    return
                state.flags.noche4 = True
                state.flags.noche1 = state.flags.noche2 = state.flags.noche3 = False
                state.flags.custom = False
                state.flags.start_clicked = True
                return

        # Open custom night menu
        if (not state.flags.start_game) and 100 <= x <= 310 and 590 <= y <= 650 and state.menu.costom:
            state.menu.costom1 = True
            return

        # Unlock nights (name icon)
        if (not state.flags.start_game) and 1050 <= x <= 1120 and 700 <= y <= 800:
            state.menu.contu = True
            state.menu.costom = True
            state.menu.noche2_unlocked = True
            state.menu.noche3_unlocked = True
            state.menu.noche4_unlocked = True
            if on_progress_change is not None:
                on_progress_change()
            return

    else:
        # Back button area (custom screen). Java UI includes a back affordance in the image.
        # We support a simple top-left hotzone.
        if not state.flags.start_game and 0 <= x <= 220 and 0 <= y <= 120:
            state.menu.costom1 = False
            return

        # Custom AI adjusters (very close to Main.mouseClicked)
        if not state.flags.start_game:
            if 280 <= x <= 340 and 500 <= y <= 540 and state.menu.numfred < 20:
                state.menu.numfred += 1
                return
            if 120 <= x <= 230 and 500 <= y <= 540 and state.menu.numfred > 0:
                state.menu.numfred -= 1
                return

            if 550 <= x <= 600 and 500 <= y <= 540 and state.menu.numbon < 20:
                state.menu.numbon += 1
                return
            if 400 <= x <= 420 and 500 <= y <= 540 and state.menu.numbon > 0:
                state.menu.numbon -= 1
                return

            if 840 <= x <= 870 and 500 <= y <= 540 and state.menu.numchick < 20:
                state.menu.numchick += 1
                return
            if 660 <= x <= 710 and 500 <= y <= 540 and state.menu.numchick > 0:
                state.menu.numchick -= 1
                return

            if 1130 <= x <= 1155 and 500 <= y <= 540 and state.menu.numfox < 20:
                state.menu.numfox += 1
                return
            if 985 <= x <= 1000 and 500 <= y <= 540 and state.menu.numfox > 0:
                state.menu.numfox -= 1
                return

            # Start custom
            if 1130 <= x <= 1155 and 600 <= y <= 800:
                state.flags.noche1 = state.flags.noche2 = state.flags.noche3 = state.flags.noche4 = False
                state.flags.custom = True
                state.flags.start_clicked = True
                return


def _handle_game_click(state: GameState, x: int, y: int, assets: AssetManager) -> None:
    if not state.flags.start_game:
        return
    if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
        return
    if state.flags.monitor_transition:
        return

    # Camera location selection (only when monitor is up)
    if state.office.monitor_up:
        def set_cam(name: str) -> None:
            prev = state.flags.camera_location
            state.flags.camera_location = name
            # Slightly longer camera-switch transition (visual static + sound)
            # 1 unit decrements every 2 Java ticks (~20ms), so 24 ~= 480ms.
            state.timers.static_remaining = 24
            state.timers.static_frame = 1
            state.timers.static_tick = 0
            assets.play("blip.wav")
            assets.stop("Static2.wav")
            assets.play("Static2.wav")

            if state.flags.ml_ai and prev != name:
                state.ml.log_event("camera", frm=prev, to=name)

        if 923 <= x <= 973 and 343 <= y <= 377:
            set_cam("Show Stage")
        elif 904 <= x <= 954 and 399 <= y <= 433:
            set_cam("Dining Area")
        elif 877 <= x <= 927 and 481 <= y <= 515:
            set_cam("Pirate Cove")
        elif 926 <= x <= 976 and 596 <= y <= 630:
            set_cam("West Hall A")
        elif 926 <= x <= 976 and 631 <= y <= 665:
            set_cam("West Hall B")
        elif 850 <= x <= 900 and 578 <= y <= 612:
            set_cam("Supply Closet")
        elif 1034 <= x <= 1084 and 596 <= y <= 630:
            set_cam("East Hall A")
        elif 1034 <= x <= 1084 and 631 <= y <= 665:
            set_cam("East Hall B")
        elif 796 <= x <= 846 and 431 <= y <= 465:
            set_cam("Backstage")
        elif 1146 <= x <= 1196 and 436 <= y <= 470:
            # CAM 6 toggle: Kitchen (audio-only style) <-> Restrooms
            if state.flags.camera_location == "Kitchen":
                set_cam("Restrooms")
            else:
                set_cam("Kitchen")
        return

    # Lights
    if 30 <= x <= 68 and 383 <= y <= 437:
        state.office.light1on = not state.office.light1on
        if state.flags.ml_ai:
            state.ml.left_light_toggles += 1
            state.ml.log_event("light", side="left", on=bool(state.office.light1on))
        return

    if 1212 <= x <= 1246 and 383 <= y <= 437:
        state.office.light2on = not state.office.light2on
        if state.flags.ml_ai:
            state.ml.right_light_toggles += 1
            state.ml.log_event("light", side="right", on=bool(state.office.light2on))
        return

    # Doors
    if 30 <= x <= 68 and 300 <= y <= 357:
        state.office.door1open = not state.office.door1open
        # Start door animation like Java (1..13 when closing, 13..0 when opening)
        state.timers.left_door_frame = 1 if (not state.office.door1open) else 13
        assets.play("Door.wav")
        if state.flags.ml_ai:
            state.ml.left_door_toggles += 1
            state.ml.log_event("door", side="left", open=bool(state.office.door1open))
        return

    if 1212 <= x <= 1246 and 300 <= y <= 357:
        state.office.door2open = not state.office.door2open
        state.timers.right_door_frame = 1 if (not state.office.door2open) else 13
        assets.play("Door.wav")
        if state.flags.ml_ai:
            state.ml.right_door_toggles += 1
            state.ml.log_event("door", side="right", open=bool(state.office.door2open))
        return

    # Nose easter egg
    if 674 <= x <= 681 and 235 <= y <= 240:
        assets.play("mamahuevo.wav")
        return

def _handle_mouse_motion(state: GameState, x: int, y: int, assets: AssetManager) -> None:
    state.input.mouse_x = x
    state.input.mouse_y = y

    if not state.flags.start_game:
        if state.menu.costom1:
            state.menu.arrow = 0
            return
        # menu arrow highlights
        state.menu.arrow = 0
        if 100 <= x <= 310 and 400 <= y <= 450:
            state.menu.arrow = 1
        elif 100 <= x <= 310 and 460 <= y <= 500 and state.menu.contu:
            state.menu.arrow = 2
        elif 100 <= x <= 310 and 530 <= y <= 600 and state.menu.contu:
            state.menu.arrow = 3
        elif 100 <= x <= 310 and 590 <= y <= 650 and state.menu.contu1:
            state.menu.arrow = 4
        return

    # Monitor up/down is triggered by hover in the Java version.
    # Use a hotzone edge so we don't flip every MOUSEMOTION.
    if (
        not state.flags.start_game
        or state.flags.monitor_transition
        or state.flags.death
        or state.flags.power_out
        or state.flags.power_out_flicker
        or state.flags.game_win
    ):
        return

    inside = (360 < x < 860 and y > 660)
    if not inside:
        state.input.monitor_hotzone = False
        return

    if state.input.monitor_hotzone:
        return

    state.input.monitor_hotzone = True
    assets.play("blip.wav")

    # If a camera static sound is playing, cut it when toggling the monitor.
    assets.stop("Static2.wav")

    if not state.office.monitor_up:
        if state.flags.ml_ai:
            state.ml.log_event("monitor", target_up=True)
        state.flags.monitor_transition = True
        state.flags.monitor_target_up = True
        state.timers.monitor_frame = 1
        state.timers.monitor_tick = 0
    else:
        if state.flags.ml_ai:
            state.ml.log_event("monitor", target_up=False)
        state.flags.monitor_transition = True
        state.flags.monitor_target_up = False
        state.timers.monitor_frame = 7
        state.timers.monitor_tick = 0


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]

    pygame.init()
    try:
        pygame.mixer.init()
        sound_enabled = True
    except Exception:
        sound_enabled = False

    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    pygame.display.set_caption("FNAF (Python port)")

    assets = AssetManager.from_repo_root(repo_root)
    assets.sound_enabled = sound_enabled

    renderer = Renderer(assets)

    state = GameState()

    # Load progression (unlocked nights)
    data = load_progress(repo_root)
    if data:
        apply_progress_to_state(state, data)

    anims = Animatronics()

    def stop_controlled_sounds() -> None:
        for snd in (
            "Mainmenu1.wav",
            "Ambiance1.wav",
            "Ambience2.wav",
            "Ambiance3.wav",
            "Static2.wav",
            "boxmus.wav",
            "blackout.wav",
            "6-Am.wav",
            "scream.wav",
            "scream6.wav",
            "goldenScream.wav",
            "correr.wav",
        ):
            assets.stop(snd)

    clock = pygame.time.Clock()
    stepper = JavaTickStepper()

    running = True
    while running:
        dt_ms = clock.tick(FPS)

        # Keep the latest mouse position even without MOUSEMOTION events.
        mx, my = pygame.mouse.get_pos()
        state.input.mouse_x = mx
        state.input.mouse_y = my

        keys = pygame.key.get_pressed()
        # Test helper: hold F1 to fast-forward the night clock to reach 6AM quickly.
        clock_boost = 50 if keys[pygame.K_F1] else 1

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_BACKSPACE:
                if (not state.flags.if_loading) and (not state.flags.start_game) and state.menu.costom1:
                    state.menu.costom1 = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F5:
                # Toggle adaptive "advanced AI" at the start (menu).
                if (not state.flags.if_loading) and (not state.flags.start_game):
                    state.flags.advanced_ai = not state.flags.advanced_ai
                    reset_advanced_ai_run(state)
                    assets.play("blip.wav")
                    print(f"[Advanced AI] {'ON' if state.flags.advanced_ai else 'OFF'}")
                    save_progress(repo_root, state)
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F6:
                # Toggle ML AI policy (menu only).
                if (not state.flags.if_loading) and (not state.flags.start_game):
                    state.flags.ml_ai = not state.flags.ml_ai
                    state.ml.reset_run(initial_power_remaining=state.office.power_remaining)
                    assets.play("blip.wav")
                    print(f"[ML AI] {'ON' if state.flags.ml_ai else 'OFF'}")
                    save_progress(repo_root, state)
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F2:
                # Hard reset: reinicia noches/menú, pero conserva lo aprendido (ML/Advanced AI).
                clear_progress(repo_root)
                stop_controlled_sounds()
                state = GameState()
                state.flags.if_loading = False
                # Reaplicar aprendizaje persistido (si existe) después del reset.
                data = load_progress(repo_root)
                if data:
                    apply_progress_to_state(state, data)
                anims = Animatronics()
                stepper = JavaTickStepper()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
                # Unlock everything.
                if (not state.flags.if_loading) and (not state.flags.start_game):
                    state.menu.contu = True
                    state.menu.costom = True
                    state.menu.noche1_unlocked = True
                    state.menu.noche2_unlocked = True
                    state.menu.noche3_unlocked = True
                    state.menu.noche4_unlocked = True
                    save_progress(repo_root, state)
            elif event.type == pygame.MOUSEMOTION:
                if not state.flags.if_loading:
                    _handle_mouse_motion(state, event.pos[0], event.pos[1], assets)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if state.flags.if_loading:
                    continue

                x, y = event.pos
                if not state.flags.start_game:
                    _handle_menu_click(state, x, y, on_progress_change=lambda: save_progress(repo_root, state))
                else:
                    _handle_game_click(state, x, y, assets)

        java_ticks = stepper.advance(dt_ms, java_tick_ms=JAVA_TICK_MS)
        for _ in range(java_ticks):
            update_startup_loading(state)
            update_lose_screen(state)
            update_ambient_audio(state, assets_play=assets.play, assets_stop=assets.stop)
            update_menu_background(state)
            update_menu_transition(state, assets_play=assets.play)

            # If we are still in the menu/newspaper transition, don't spend CPU
            # calling game update functions that will early-return anyway.
            if not state.flags.start_game:
                continue

            for _ in range(clock_boost):
                update_game_clock(state, assets_play=assets.play)
            if update_game_win(state, anims, assets_stop=assets.stop):
                save_progress(repo_root, state)
            update_monitor_transition(state)
            update_camera_static(state, assets_stop=assets.stop)
            update_camera_blackout(state)
            update_camera_interference(state)
            update_camera_pan(state)
            update_office_pan(state)
            update_door_animation(state)
            update_fan_animation(state)
            update_power(state)
            update_powerout_flicker(state, assets_play=assets.play, assets_stop=assets.stop)
            update_looping_sfx(state, assets_play=assets.play, assets_stop=assets.stop)
            update_advanced_ai(state, anims, assets_play=assets.play)
            update_ml_ai(state, anims, assets_play=assets.play)
            update_animatronics(state, anims, assets_play=assets.play)
            update_death(state, anims, assets_stop=assets.stop)

            # Persist learned Advanced AI model on run end (loss).
            if state.flags.lose_screen and state.timers.lose_ticks == 0:
                save_progress(repo_root, state)

        renderer.draw(screen, state, anims)
        pygame.display.flip()

    pygame.quit()
    return 0
