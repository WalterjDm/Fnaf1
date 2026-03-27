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

    # Advanced AI (adaptive difficulty)
    advanced_ai: bool = False

    # ML policy (online bandit) for animatronic pressure
    ml_ai: bool = False


@dataclass(slots=True)
class AdvancedAIState:
    """Online player telemetry + lightweight adaptive difficulty state.

    Keeps learning across runs in the same process; learned offsets can be saved
    via `progress.json`.
    """

    # Per-run telemetry
    ticks_in_run: int = 0
    last_power_remaining: float = 100.0

    ema_monitor_up: float = 0.0
    ema_left_door_closed: float = 0.0
    ema_right_door_closed: float = 0.0
    ema_left_light_on: float = 0.0
    ema_right_light_on: float = 0.0
    ema_power_drain_per_tick: float = 0.0
    ema_camera_switch_rate: float = 0.0

    # Camera usage
    camera_ticks: dict[str, int] = field(default_factory=dict)
    total_camera_ticks: int = 0
    last_camera_location: str = "Show Stage"

    # Persistent learning (kept across nights/runs)
    learned_offset_common: float = 0.0  # Bonnie/Chicka/Freddy (higher => harder)
    learned_offset_foxy: float = 0.0  # Foxy is inverted in this port (lower ia => harder)

    # Learning cadence
    ticks_since_learn: int = 0

    # Last computed difficulty signal (-1..+1). Positive => player doing well.
    last_difficulty_signal: float = 0.0

    # Movement nudge cooldown (Java ticks, 10ms each). Limits how often Advanced AI can
    # "push" animatronics outside their normal pacing.
    move_nudge_cooldown: int = 0

    # Confusion SFX (used by Advanced AI)
    confuse_sfx_cooldown: int = 0

    def reset_run(self, *, initial_power_remaining: float = 100.0, camera_location: str = "Show Stage") -> None:
        self.ticks_in_run = 0
        self.last_power_remaining = float(initial_power_remaining)
        self.ema_monitor_up = 0.0
        self.ema_left_door_closed = 0.0
        self.ema_right_door_closed = 0.0
        self.ema_left_light_on = 0.0
        self.ema_right_light_on = 0.0
        self.ema_power_drain_per_tick = 0.0
        self.ema_camera_switch_rate = 0.0
        self.camera_ticks.clear()
        self.total_camera_ticks = 0
        self.last_camera_location = camera_location
        self.ticks_since_learn = 0
        self.last_difficulty_signal = 0.0
        self.move_nudge_cooldown = 0
        self.confuse_sfx_cooldown = 0


@dataclass(slots=True)
class MLPolicyState:
    """Online learning policy state (contextual bandit-lite).

    Learns across runs via persisted Beta(alpha,beta) parameters per context bucket
    and animatronic action label.
    """

    # Per-run telemetry (kept independent from AdvancedAIState)
    ticks_in_run: int = 0
    last_power_remaining: float = 100.0

    ema_monitor_up: float = 0.0
    ema_left_door_closed: float = 0.0
    ema_right_door_closed: float = 0.0

    # Thompson-sampling parameters: bucket -> action -> [alpha, beta]
    bandit: dict[str, dict[str, list[float]]] = field(default_factory=dict)

    # --- Persisted player telemetry (helps ML understand the user) ---
    # Aggregated stats
    total_ticks: int = 0
    camera_ticks: dict[str, int] = field(default_factory=dict)
    total_camera_ticks: int = 0
    camera_switches: int = 0
    last_camera_location: str = ""

    left_door_closed_ticks: int = 0
    right_door_closed_ticks: int = 0
    left_light_on_ticks: int = 0
    right_light_on_ticks: int = 0

    left_door_toggles: int = 0
    right_door_toggles: int = 0
    left_light_toggles: int = 0
    right_light_toggles: int = 0

    # Circular event log (bounded)
    event_log: list[dict] = field(default_factory=list)
    event_seq: int = 0
    run_id: int = 0

    # Pending outcome attribution for the last nudge
    pending: dict | None = None

    # Mecánica especial (estilo Noche 3): Bonnie puede "cargar" un salto a puerta
    # tras un aviso (10sec.wav). Esto permite que el modo ML use esa mecánica
    # independientemente de la noche actual.
    bonnie_rush_ticks: int = 0
    # Night 3 ML helper: elapsed ticks since Bonnie was last at the door (room 8).
    bonnie_no_door_ticks: int = 0

    # Cooldown in Java ticks (limits how often ML can force a nudge)
    nudge_cooldown: int = 0

    def reset_run(self, *, initial_power_remaining: float = 100.0) -> None:
        self.run_id += 1
        self.ticks_in_run = 0
        self.last_power_remaining = float(initial_power_remaining)
        self.ema_monitor_up = 0.0
        self.ema_left_door_closed = 0.0
        self.ema_right_door_closed = 0.0
        self.pending = None
        self.nudge_cooldown = 0
        self.bonnie_rush_ticks = 0
        self.bonnie_no_door_ticks = 0
        # Per-run camera edge tracking only (do not clear aggregated stats)
        self.last_camera_location = ""

    def log_event(self, event_type: str, **payload) -> None:
        """Append an event to a capped circular log.

        Stored in progress.json when ML is enabled.
        """

        if not isinstance(event_type, str) or not event_type:
            return

        self.event_seq += 1
        e = {
            "id": int(self.event_seq),
            "run": int(self.run_id),
            "t": int(self.ticks_in_run),
            "type": event_type,
        }
        for k, v in payload.items():
            if isinstance(k, str) and k:
                e[k] = v

        self.event_log.append(e)

        # Keep only the last N events (avoid unbounded growth)
        max_events = 800
        if len(self.event_log) > max_events:
            del self.event_log[: len(self.event_log) - max_events]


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
    # After checking Pirate Cove, Foxy movement is frozen for 5 seconds (500 Java ticks).
    foxy_watch_freeze: int = 0

    # Night 4 hybrid behavior state:
    # - scheduled Bonnie rush (Noche 3 style warning + delayed door pressure)
    # - watchdog to force pressure if Bonnie has not reached door recently
    night4_bonnie_rush_ticks: int = 0
    night4_bonnie_no_door_ticks: int = 0
    night4_hybrid_cooldown: int = 0
    # Freddy sabotage (Night 4): laugh can toggle a door with short cooldown.
    night4_freddy_door_hack_cooldown: int = 0
    # Chicka recovery (Night 4): avoid staying hidden in room 0 for too long.
    night4_chicka_missing_ticks: int = 0

    # Camera static overlay when switching cameras
    static_remaining: int = 0
    static_frame: int = 1
    static_tick: int = 0

    # Brief blackout when camera image changes (anim movement)
    camera_blackout_remaining: int = 0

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
    ai: AdvancedAIState = field(default_factory=AdvancedAIState)
    ml: MLPolicyState = field(default_factory=MLPolicyState)
