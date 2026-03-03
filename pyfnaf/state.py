from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class OfficeState:
    light1on: bool = False
    light2on: bool = False
    door1open: bool = True
    door2open: bool = True
    monitor_up: bool = False
    power_remaining: float = 100.0

    @property
    def usage(self) -> int:
        usage = 0
        if self.light1on:
            usage += 1
        if self.light2on:
            usage += 1
        if not self.door1open:
            usage += 1
        if not self.door2open:
            usage += 1
        if self.monitor_up:
            usage += 1
        return usage


@dataclass(slots=True)
class MenuState:
    contu: bool = False
    contu1: bool = False
    costom: bool = False
    costom1: bool = False
    arrow: int = 0

    # Progression / unlocks (mirrors the Java menu gating)
    noche1_unlocked: bool = True
    noche2_unlocked: bool = False
    noche3_unlocked: bool = False
    noche4_unlocked: bool = False

    # Custom night configuration (0-20)
    numfred: int = 1
    numbon: int = 1
    numchick: int = 1
    numfox: int = 1

    # Custom night "night" selectors (1-4)
    nightnumfred: int = 1
    nightnumbon: int = 1
    nightnumchick: int = 1
    nightnumfox: int = 1


@dataclass(slots=True)
class GameFlags:
    start_game: bool = False
    start_clicked: bool = False
    if_loading: bool = True

    nightmare: bool = False
    difficulty: int = 1000  # Java uses 1000 normal, 500 nightmare

    # Which night mode is active (mirrors Main.noche1.. etc)
    noche1: bool = False
    noche2: bool = False
    noche3: bool = False
    noche4: bool = False
    custom: bool = False

    # Camera
    camera_location: str = "Show Stage"
    camera_position: int = 0

    # Office pan
    office_view: int = -100

    # Transitions
    monitor_transition: bool = False
    monitor_target_up: bool = False

    # Global death/win
    death: bool = False
    death_timer: int = 0

    # Power-out (simplified sequence)
    power_out: bool = False
    # Pre power-out flicker (Java: Window.lightof1 / lightoffjump)
    power_out_flicker: bool = False
    game_win: bool = False
    game_win_timer: int = 0

    # Post-death screen
    lose_screen: bool = False


@dataclass(slots=True)
class Timers:
    # Startup loading screen (jump.jpg) timer
    startup_loading_ticks: int = 0

    # Main menu newspaper transition
    news_timer: int = 0

    # Main menu background animation (431/440/441/442)
    menu_bg_frame: int = 0  # 0..3
    menu_bg_tick: int = 0

    # Night clock (ported from Main.gameTimer)
    game_timer: int = 0
    sixam_played: bool = False

    # Win sequence (ported from Window.winnTimer + Main.wintimer)
    win_frame: int = 0  # 1..50 while playing
    win_tick: int = 0

    # Power drain pacing
    power_tick: int = 0

    # Door animation frames (ported from Window.leftTimer/rightTimer)
    left_door_frame: int = 0  # 0=none, 1..13 visible
    left_door_tick: int = 0
    right_door_frame: int = 0
    right_door_tick: int = 0

    # Animatronic pacing
    bonnie_tick: int = 0
    chicka_tick: int = 0
    freddy_tick: int = 0
    foxy_tick: int = 0
    golden_tick: int = 0

    # Foxy run sequence (simplified)
    foxy_time: bool = False
    foxy_time_timer: int = 0

    # Camera static overlay when switching cameras
    static_remaining: int = 0
    static_frame: int = 1
    static_tick: int = 0

    # Camera interference (subtle static while the monitor is up)
    camera_interference_frame: int = 1  # 1..8
    camera_interference_tick: int = 0
    camera_interference_offset_x: int = 0
    camera_interference_offset_y: int = 0

    # Camera panning (ported from Main.run: cameraPosition + timer + isReversed)
    camera_pan_timer_ms: int = 0
    camera_pan_reversed: bool = False

    # Office fan animation (57/59/60)
    fan_frame: int = 0  # 0..2
    fan_tick: int = 0

    # Monitor transition frames (pantalla1..7)
    monitor_frame: int = 0
    monitor_tick: int = 0

    # Foxy run camera animation (foxrun1..31)
    foxy_run_frame: int = 0
    foxy_run_tick: int = 0

    # Death/power-out animation
    death_kind: str = ""
    death_frame: int = 1
    death_frame_tick: int = 0

    # Power-out jumpscare frames (powerout1..20)
    powerout_frame: int = 0
    powerout_tick: int = 0

    # Power-out pre-flicker (Java: lightoff / Window.lightof1 0..31)
    lightoff_state: int = 0
    lightoff_tick: int = 0
    lightoff_boxmus_started: bool = False

    # Ambient audio state machine (prevents overlapping loops)
    ambient_mode: str = ""  # "menu" | "game" | "" (off)

    # Looping SFX guard flags
    light_hum_playing: bool = False

    # Lose screen timer
    lose_ticks: int = 0


@dataclass(slots=True)
class InputState:
    mouse_x: int = 0
    mouse_y: int = 0
    mouse_clicked: bool = False
    monitor_hotzone: bool = False


@dataclass(slots=True)
class GameState:
    menu: MenuState = field(default_factory=MenuState)
    flags: GameFlags = field(default_factory=GameFlags)
    timers: Timers = field(default_factory=Timers)
    office: OfficeState = field(default_factory=OfficeState)
    input: InputState = field(default_factory=InputState)
