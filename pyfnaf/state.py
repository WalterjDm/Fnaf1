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
    arrow: int = 0


    noche1_unlocked: bool = True
    noche2_unlocked: bool = False
    noche3_unlocked: bool = False
    noche4_unlocked: bool = False


@dataclass(slots=True)
class GameFlags:
    start_game: bool = False
    start_clicked: bool = False
    if_loading: bool = True

    nightmare: bool = False
    difficulty: int = 1000


    noche1: bool = False
    noche2: bool = False
    noche3: bool = False
    noche4: bool = False


    camera_location: str = "Show Stage"
    camera_position: int = 0


    office_view: int = -100


    monitor_transition: bool = False
    monitor_target_up: bool = False


    death: bool = False
    death_timer: int = 0


    power_out: bool = False

    power_out_flicker: bool = False
    game_win: bool = False
    game_win_timer: int = 0


    lose_screen: bool = False


    advanced_ai: bool = False


    ml_ai: bool = False


@dataclass(slots=True)
class AdvancedAIState:


    ticks_in_run: int = 0
    last_power_remaining: float = 100.0

    ema_monitor_up: float = 0.0
    ema_left_door_closed: float = 0.0
    ema_right_door_closed: float = 0.0
    ema_left_light_on: float = 0.0
    ema_right_light_on: float = 0.0
    ema_power_drain_per_tick: float = 0.0
    ema_camera_switch_rate: float = 0.0


    camera_ticks: dict[str, int] = field(default_factory=dict)
    total_camera_ticks: int = 0
    last_camera_location: str = "Show Stage"


    learned_offset_common: float = 0.0
    learned_offset_foxy: float = 0.0


    ticks_since_learn: int = 0


    last_difficulty_signal: float = 0.0



    move_nudge_cooldown: int = 0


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


    ticks_in_run: int = 0
    last_power_remaining: float = 100.0

    ema_monitor_up: float = 0.0
    ema_left_door_closed: float = 0.0
    ema_right_door_closed: float = 0.0


    bandit: dict[str, dict[str, list[float]]] = field(default_factory=dict)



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


    event_log: list[dict] = field(default_factory=list)
    event_seq: int = 0
    run_id: int = 0


    pending: dict | None = None




    bonnie_rush_ticks: int = 0

    bonnie_no_door_ticks: int = 0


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

        self.last_camera_location = ""

    def log_event(self, event_type: str, **payload) -> None:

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


        max_events = 800
        if len(self.event_log) > max_events:
            del self.event_log[: len(self.event_log) - max_events]


@dataclass(slots=True)
class Timers:

    startup_loading_ticks: int = 0


    news_timer: int = 0


    menu_bg_frame: int = 0
    menu_bg_tick: int = 0


    game_timer: int = 0
    sixam_played: bool = False


    win_frame: int = 0
    win_tick: int = 0


    power_tick: int = 0


    left_door_frame: int = 0
    left_door_tick: int = 0
    right_door_frame: int = 0
    right_door_tick: int = 0


    bonnie_tick: int = 0
    chica_tick: int = 0
    freddy_tick: int = 0
    foxy_tick: int = 0
    golden_tick: int = 0
    chica_minute_ticks: int = 0
    chica_reached_door_in_window: bool = False


    foxy_time: bool = False
    foxy_time_timer: int = 0

    foxy_watch_freeze: int = 0




    night4_bonnie_rush_ticks: int = 0
    night4_bonnie_no_door_ticks: int = 0
    night4_hybrid_cooldown: int = 0

    night4_freddy_door_hack_cooldown: int = 0

    night4_chica_missing_ticks: int = 0


    static_remaining: int = 0
    static_frame: int = 1
    static_tick: int = 0


    camera_blackout_remaining: int = 0


    camera_interference_frame: int = 1
    camera_interference_tick: int = 0
    camera_interference_offset_x: int = 0
    camera_interference_offset_y: int = 0


    camera_pan_timer_ms: int = 0
    camera_pan_reversed: bool = False


    fan_frame: int = 0
    fan_tick: int = 0


    monitor_frame: int = 0
    monitor_tick: int = 0


    foxy_run_frame: int = 0
    foxy_run_tick: int = 0


    death_kind: str = ""
    death_frame: int = 1
    death_frame_tick: int = 0


    powerout_frame: int = 0
    powerout_tick: int = 0


    lightoff_state: int = 0
    lightoff_tick: int = 0
    lightoff_boxmus_started: bool = False


    ambient_mode: str = ""


    light_hum_playing: bool = False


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
