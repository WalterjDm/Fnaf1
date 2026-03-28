from __future__ import annotations

import pygame

from .animatronics import Animatronics
from .assets import AssetManager
from .constants import WINDOW_HEIGHT, WINDOW_WIDTH
from .state import GameState


class Renderer:
    def __init__(self, assets: AssetManager):
        self.assets = assets


        self._hud_font = pygame.font.Font(None, 26)


        self.img_loading = assets.image("jump.jpg")

        self.main_menu_frames = [
            assets.image("431.png"),
            assets.image("440.png"),
            assets.image("441.png"),
            assets.image("442.png"),
        ]
        self.img_menu_title = assets.image("444.png")
        self.img_new = assets.image("new.png")
        self.img_continue = assets.image("continue.png")
        self.img_arrow = assets.image("450.png")
        self.img_name = assets.image("si.PNG") if (assets.resources_dir / "si.PNG").exists() else assets.image("si.png")
        self.img_night = assets.image("Nights.png")
        self.img_newspaper = assets.image("539.png")

        self.img_lose = assets.image("Lose.png")


        self.img_hour12 = assets.image("12am.png", colorkey_black=True)
        self.img_hour1 = assets.image("1am.png", colorkey_black=True)
        self.img_hour2 = assets.image("2am.png", colorkey_black=True)
        self.img_hour3 = assets.image("3am.png", colorkey_black=True)
        self.img_hour4 = assets.image("4am.png", colorkey_black=True)
        self.img_hour5 = assets.image("5am.png", colorkey_black=True)
        self.img_hour6 = assets.image("6am.png", colorkey_black=True)
        self.img_am = assets.image("251.png", colorkey_black=True)


        self.img_use_label = assets.image("189.png", colorkey_black=True)
        self.img_use_1 = assets.image("212.png", colorkey_black=True)
        self.img_use_2 = assets.image("213.png", colorkey_black=True)
        self.img_use_3 = assets.image("214.png", colorkey_black=True)
        self.img_use_4 = assets.image("456.png", colorkey_black=True)
        self.img_use_5 = assets.image("455.png", colorkey_black=True)
        self.img_power_left = assets.image("207.png", colorkey_black=True)
        self.img_percent_sign = assets.image("208.png", colorkey_black=True)


        self.pct_100 = assets.image("onehundred.png", colorkey_black=True)

        self.pct_95 = assets.image("ninetynine.png", colorkey_black=True)
        self.pct_90 = assets.image("ninety.png", colorkey_black=True)
        self.pct_85 = assets.image("eightyfive.png", colorkey_black=True)
        self.pct_80 = assets.image("eighty.png", colorkey_black=True)
        self.pct_75 = assets.image("seventyfive.png", colorkey_black=True)
        self.pct_70 = assets.image("seventy.png", colorkey_black=True)
        self.pct_65 = assets.image("sixtyfive.png", colorkey_black=True)
        self.pct_60 = assets.image("sixty.png", colorkey_black=True)
        self.pct_55 = assets.image("fiftyfive.png", colorkey_black=True)
        self.pct_50 = assets.image("fifty.png", colorkey_black=True)
        self.pct_45 = assets.image("fortyfive.png", colorkey_black=True)
        self.pct_40 = assets.image("forty.png", colorkey_black=True)
        self.pct_35 = assets.image("thirtyfive.png", colorkey_black=True)
        self.pct_30 = assets.image("thirty.png", colorkey_black=True)
        self.pct_25 = assets.image("twentyfive.png", colorkey_black=True)
        self.pct_20 = assets.image("twenty.png", colorkey_black=True)
        self.pct_15 = assets.image("fifteen.png", colorkey_black=True)
        self.pct_10 = assets.image("ten.png", colorkey_black=True)
        self.pct_5 = assets.image("five.png", colorkey_black=True)
        self.pct_0 = assets.image("zero.png", colorkey_black=True)


        self.win_frames = [assets.image(f"win6-{i:04d}.jpg") for i in range(50)]


        self.img_night1 = assets.image("1st.png")
        self.img_night2 = assets.image("2nd.png")
        self.img_night3 = assets.image("3rd.png")
        self.img_night4 = assets.image("4th.png")


        self.monitor_frames = [
            assets.image("132.png"),
            assets.image("133.png"),
            assets.image("136.png"),
            assets.image("137.png"),
            assets.image("138.png"),
            assets.image("139.png"),
            assets.image("140.png"),
        ]


        self.camera_bar = assets.image("420.png", colorkey_black=True)
        self.camera_minimap = assets.image("145.png", colorkey_black=True)
        self.blank = assets.image("blank.png")

        self.cam_a1 = assets.image("170.png", colorkey_black=True)
        self.cam_b1 = assets.image("171.png", colorkey_black=True)
        self.cam_c1 = assets.image("177.png", colorkey_black=True)
        self.cam_a2 = assets.image("172.png", colorkey_black=True)
        self.cam_b2 = assets.image("165.png", colorkey_black=True)
        self.cam_3 = assets.image("168.png", colorkey_black=True)
        self.cam_a4 = assets.image("169.png", colorkey_black=True)
        self.cam_b4 = assets.image("173.png", colorkey_black=True)
        self.cam_5 = assets.image("174.png", colorkey_black=True)
        self.cam_6 = assets.image("175.png", colorkey_black=True)


        self.static_frames = [
            assets.image("12.png"),
            assets.image("13.png"),
            assets.image("14.png"),
            assets.image("15.png"),
            assets.image("16.png"),
            assets.image("17.png"),
            assets.image("18.png"),
            assets.image("20.png"),
        ]


        self.static_frames_soft = [s.copy() for s in self.static_frames]
        for s in self.static_frames_soft:
            s.set_alpha(110)


        self.office_base = assets.image("39.png")
        self.office_left_light = assets.image("58.png")
        self.office_right_light = assets.image("127.png")
        self.office_bonnie = assets.image("225.png")
        self.office_chica = assets.image("227.png")


        self.fan_frames = [
            assets.image("57.png"),
            assets.image("59.png"),
            assets.image("60.png"),
        ]


        self.panel_left_none = assets.image("122.png", colorkey_black=True)
        self.panel_left_light = assets.image("125.png", colorkey_black=True)
        self.panel_right_none = assets.image("134.png", colorkey_black=True)
        self.panel_right_light = assets.image("131.png", colorkey_black=True)


        left_files = [
            "89.png", "91.png", "92.png", "93.png", "94.png", "95.png",
            "96.png", "97.png", "98.png", "99.png", "100.png", "101.png",
            "102.png",
        ]
        right_files = [
            "106.png", "107.png", "108.png", "109.png", "110.png", "111.png",
            "112.png", "113.png", "114.png", "115.png", "116.png", "117.png",
            "118.png",
        ]


        self.left_door_frames = [
            assets.image(f, colorkey_black=True) for f in left_files[:-1]
        ] + [assets.image(left_files[-1], colorkey=(255, 255, 255))]
        self.right_door_frames = [
            assets.image(f, colorkey_black=True) for f in right_files[:-1]
        ] + [assets.image(right_files[-1], colorkey=(255, 255, 255))]


        self.stage = assets.image("19.png")
        self.showstage1 = assets.image("2.png")
        self.stage_none = assets.image("484.png")
        self.stage_no_bonnie = assets.image("68.png")
        self.stage_no_chica = assets.image("223.png")
        self.freddilook = assets.image("355.png")
        self.stage_sin_fred = assets.image("sinFred.png")
        self.overlay_showstage = assets.image("54.png", colorkey_black=True)

        self.dining_none = assets.image("48.png")
        self.dining_bonnie_far = assets.image("90.png")
        self.dining_bonnie_close = assets.image("120.png")
        self.dining_chica_far = assets.image("215.png")
        self.dining_chica_close = assets.image("222.png")
        self.dining_freddy = assets.image("492.png")
        self.overlay_dining = assets.image("72.png", colorkey_black=True)

        self.east_a_none = assets.image("67.png")
        self.east_a_chica_far = assets.image("221.png")
        self.east_a_chica_close = assets.image("226.png")
        self.east_a_freddy = assets.image("487.png")
        self.overlay_east = assets.image("79.png", colorkey_black=True)

        self.east_b_none = assets.image("49.png")
        self.east_b_chica = assets.image("220.png")
        self.east_b_freddy = assets.image("486.png")
        self.overlay_ehallcorner = assets.image("75.png", colorkey_black=True)

        self.backstage_none = assets.image("83.png")
        self.backstage_far = assets.image("205.png")
        self.backstage_close = assets.image("555.png")
        self.overlay_backstage = assets.image("71.png", colorkey_black=True)

        self.pirate_0 = assets.image("66.png")
        self.pirate_1 = assets.image("211.png")
        self.pirate_2 = assets.image("338.png")
        self.pirate_3 = assets.image("553.png")
        self.overlay_pirate = assets.image("70.png", colorkey_black=True)

        self.rest_none = assets.image("41.png")
        self.kitchen = assets.image("42.png")
        self.rest_chica_far = assets.image("217.png")
        self.rest_chica_close = assets.image("219.png")
        self.rest_freddy = assets.image("494.png")
        self.overlay_rest = assets.image("77.png", colorkey_black=True)

        self.west_a_none = assets.image("44.png")
        self.west_a_bonnie = assets.image("206.png")
        self.overlay_west = assets.image("74.png", colorkey_black=True)

        self.west_b_none = assets.image("0.png")
        self.west_b_bonnie = assets.image("188.png")
        self.golden_post = assets.image("540.png")
        self.overlay_whallcorner = assets.image("76.png", colorkey_black=True)

        self.supply_none = assets.image("62.png")
        self.supply_bonnie = assets.image("190.png")
        self.overlay_supply = assets.image("50.png", colorkey_black=True)


        foxrun_files = [
            "244.png",
            "245.png",
            "246.png",
            "247.png",
            "248.png",
            "250.png",
            "280.png",
            "282.png",
            "283.png",
            "284.png",
            "285.png",
            "286.png",
            "287.png",
            "288.png",
            "289.png",
            "290.png",
            "292.png",
            "302.png",
            "306.png",
            "327.png",
            "329.png",
            "330.png",
            "331.png",
            "332.png",
            "333.png",
            "334.png",
            "335.png",
            "336.png",
            "337.png",
            "339-241.png",
            "340.png",
        ]
        self.foxrun_frames = [assets.image(f) for f in foxrun_files]


        self.bonnie_death = [assets.image(f) for f in [
            "291.png", "293.png", "294.png", "295.png", "296.png", "297.png",
            "298.png", "299.png", "300.png", "301.png", "303.png",
        ]]
        self.chica_death = [assets.image(f) for f in [
            "65.png", "69.png", "216.png", "228.png", "229.png", "230.png",
            "231.png", "232.png", "233.png", "234.png", "235.png", "236.png",
            "237.png", "239.png", "279.png", "281.png",
        ]]
        self.freddy_death = [assets.image(f) for f in [
            "489.png", "490.png", "491.png", "493.png", "495.png", "496.png",
            "497.png", "498.png", "499.png", "500.png", "501.png", "502.png",
            "503.png", "504.png", "505.png", "506.png", "507.png", "508.png",
            "509.png", "510.png", "511.png", "512.png", "513.png", "514.png",
            "515.png", "516.png", "517.png", "518.png",
        ]]
        self.foxy_death = [assets.image(f) for f in [
            "242.png", "243.png", "396.png", "397.png", "398.png", "399.png",
            "400.png", "401.png", "402.png", "403.png", "404.png", "405.png",
            "406.png", "407.png", "408.png", "409.png", "410.png", "411.png",
            "412.png",
        ]]
        self.golden_room = assets.image("goldenAtRoom.png")
        self.golden_scare = assets.image("GoldenScare2.png")

        powerout_files = [
            "326.png", "307.png", "348.png", "308.png", "310.png", "311.png",
            "312.png", "313.png", "314.png", "315.png", "316.png", "317.png",
            "318.png", "319.png", "320.png", "321.png", "322.png", "323.png",
            "324.png", "325.png",
        ]
        self.powerout_frames = [assets.image(f) for f in powerout_files]


        self.lightoff1 = assets.image("304.png")
        self.lightoff2 = assets.image("305.png")

        self._lightoff2_states = {
            3, 6, 11, 12, 15, 17, 18, 20, 22, 23, 25, 26, 27, 28, 29, 30, 31
        }

        self._last_death_kind: str = ""

    def draw(self, screen: pygame.Surface, state: GameState, anims: Animatronics) -> None:
        screen.fill((0, 0, 0))

        if not state.flags.death:
            self._last_death_kind = ""

        if state.flags.if_loading:
            screen.blit(self.img_loading, (370, 200))
            return

        if state.flags.lose_screen:
            screen.blit(self.img_lose, (0, 0))
            return

        if not state.flags.start_game:
            self._draw_menu(screen, state)
            return

        self._draw_game(screen, state, anims)

    def _draw_menu(self, screen: pygame.Surface, state: GameState) -> None:
        frame_idx = state.timers.menu_bg_frame % len(self.main_menu_frames)
        screen.blit(self.main_menu_frames[frame_idx], (0, 0))

        screen.blit(self.img_menu_title, (100, 50))


        screen.blit(self.img_new, (100, 400))

        if state.menu.contu:
            screen.blit(self.img_night, (100, 450))
            screen.blit(self.img_continue, (100, 530))
            if state.menu.contu1:

                screen.blit(self.img_night1, (360, 450))
                if state.menu.noche2_unlocked:
                    screen.blit(self.img_night2, (570, 450))
                if state.menu.noche3_unlocked:
                    screen.blit(self.img_night3, (360, 500))
                if state.menu.noche4_unlocked:
                    screen.blit(self.img_night4, (570, 500))


        if state.menu.arrow == 1:

            screen.blit(self.img_arrow, (30, 409))
        elif state.menu.arrow == 2:
            screen.blit(self.img_arrow, (30, 455))
        elif state.menu.arrow == 3:
            screen.blit(self.img_arrow, (30, 535))

        screen.blit(self.img_name, (1050, 700))

        if state.flags.start_clicked:
            screen.blit(self.img_newspaper, (0, 0))

    def _draw_game(self, screen: pygame.Surface, state: GameState, anims: Animatronics) -> None:
        if state.flags.game_win:
            frame = max(1, min(50, state.timers.win_frame)) - 1
            screen.blit(self.win_frames[frame], (0, 0))
            return

        if state.flags.power_out_flicker:
            s = state.timers.lightoff_state
            if s == 0:

                return
            screen.blit(self.lightoff2 if s in self._lightoff2_states else self.lightoff1, (0, 0))
            return

        if state.flags.death:
            self._draw_death(screen, state)
            return

        if state.office.monitor_up:
            self._draw_cameras(screen, state, anims)
        else:
            self._draw_office(screen, state, anims)


        if state.flags.monitor_transition and 1 <= state.timers.monitor_frame <= 7:
            screen.blit(self.monitor_frames[state.timers.monitor_frame - 1], (0, 0))

        self._draw_clock(screen, state)


        self._draw_camera_bar(screen)


        self._draw_power(screen, state)

    def _draw_camera_bar(self, screen: pygame.Surface) -> None:
        screen.blit(self.camera_bar, (262, 660))

    def _draw_clock(self, screen: pygame.Surface, state: GameState) -> None:
        t = state.timers.game_timer

        if t < 60000:
            hour = self.img_hour12
        elif t < 120000:
            hour = self.img_hour1
        elif t < 180000:
            hour = self.img_hour2
        elif t < 240000:
            hour = self.img_hour3
        elif t < 300000:
            hour = self.img_hour4
        elif t < 360000:
            hour = self.img_hour5
        else:
            hour = self.img_hour6

        screen.blit(hour, (1170, 31))
        screen.blit(self.img_am, (1220, 31))

    def _draw_power(self, screen: pygame.Surface, state: GameState) -> None:

        usage = int(state.office.usage)
        if usage == 1:
            screen.blit(self.img_use_1, (90, 672))
        elif usage == 2:
            screen.blit(self.img_use_2, (90, 672))
        elif usage == 3:
            screen.blit(self.img_use_3, (90, 672))
        elif usage == 4:
            screen.blit(self.img_use_4, (90, 672))
        elif usage >= 5:
            screen.blit(self.img_use_5, (90, 672))

        screen.blit(self.img_use_label, (10, 680))
        screen.blit(self.img_power_left, (10, 650))
        screen.blit(self.img_percent_sign, (215, 650))

        fg = (235, 235, 235)
        shadow = (0, 0, 0)


        has_model = (abs(state.ai.learned_offset_common) > 1e-6) or (abs(state.ai.learned_offset_foxy) > 1e-6)
        if state.flags.advanced_ai:
            label = "AI+ ON"
        elif has_model:
            label = "AI SAVED"
        else:
            label = ""

        if label:
            t = self._hud_font.render(label, True, fg)
            s = self._hud_font.render(label, True, shadow)
            screen.blit(s, (12, 622))
            screen.blit(t, (10, 620))


        p = int(max(0.0, min(100.0, float(state.office.power_remaining))))
        power_text = str(p)
        txt = self._hud_font.render(power_text, True, fg)
        sh = self._hud_font.render(power_text, True, shadow)

        x = 210 - txt.get_width()
        screen.blit(sh, (x + 2, 648))
        screen.blit(txt, (x, 646))

    def _draw_office(self, screen: pygame.Surface, state: GameState, anims: Animatronics) -> None:
        office_view = state.flags.office_view


        if state.office.light1on and anims.bonnie.in_room == 8:
            bg = self.office_bonnie
            left_panel = self.panel_left_light
            right_panel = self.panel_right_none
        elif state.office.light1on:
            bg = self.office_left_light
            left_panel = self.panel_left_light
            right_panel = self.panel_right_none
        elif state.office.light2on and anims.chica.in_room == 8:
            bg = self.office_chica
            left_panel = self.panel_left_none
            right_panel = self.panel_right_light
        elif state.office.light2on:
            bg = self.office_right_light
            left_panel = self.panel_left_none
            right_panel = self.panel_right_light
        else:
            bg = self.office_base
            left_panel = self.panel_left_none
            right_panel = self.panel_right_none

        screen.blit(bg, (office_view, 0))


        fan_idx = state.timers.fan_frame % 3
        screen.blit(self.fan_frames[fan_idx], (office_view + 780, 303))

        screen.blit(left_panel, (office_view, 250))
        screen.blit(right_panel, (office_view + 1490, 250))


        lf = state.timers.left_door_frame
        if 1 <= lf <= 13:
            screen.blit(self.left_door_frames[lf - 1], (office_view + 80, 0))

        rf = state.timers.right_door_frame
        if 1 <= rf <= 13:
            screen.blit(self.right_door_frames[rf - 1], (office_view + 1270, 0))

    def _draw_cameras(self, screen: pygame.Surface, state: GameState, anims: Animatronics) -> None:

        if state.timers.camera_blackout_remaining > 0:
            screen.fill((0, 0, 0))
            return

        loc = state.flags.camera_location
        cam_x = state.flags.camera_position - 200

        overlay: pygame.Surface | None = None

        if loc == "Show Stage":
            if anims.bonnie.in_room != 0 and anims.chica.in_room != 0 and anims.freddy.in_room != 0:
                screen.blit(self.stage_none, (cam_x, 0))
            elif anims.bonnie.in_room == 0 and anims.chica.in_room == 0 and anims.freddy.in_room == 0:
                if state.flags.noche4:
                    screen.blit(self.showstage1, (cam_x, 0))
                else:
                    screen.blit(self.stage, (cam_x, 0))
            elif anims.bonnie.in_room != 0 and anims.chica.in_room == 0 and anims.freddy.in_room == 0:
                screen.blit(self.stage_no_bonnie, (cam_x, 0))
            elif anims.bonnie.in_room == 0 and anims.chica.in_room != 0 and anims.freddy.in_room == 0:
                screen.blit(self.stage_no_chica, (cam_x, 0))
            elif anims.bonnie.in_room != 0 and anims.chica.in_room != 0 and anims.freddy.in_room == 0:
                screen.blit(self.freddilook, (cam_x, 0))
            elif anims.bonnie.in_room == 0 and anims.chica.in_room == 0 and anims.freddy.in_room != 0:
                screen.blit(self.stage_sin_fred, (cam_x, 0))
            else:
                screen.blit(self.stage, (cam_x, 0))
            overlay = self.overlay_showstage

        elif loc == "Dining Area":
            if (
                anims.bonnie.in_room not in (1, 2)
                and anims.chica.in_room not in (1, 2)
                and anims.freddy.in_room != 1
            ):
                screen.blit(self.dining_none, (cam_x, 0))
            elif anims.bonnie.in_room == 1 and anims.chica.in_room != 1 and anims.freddy.in_room != 1:
                screen.blit(self.dining_bonnie_far, (cam_x, 0))
            elif anims.chica.in_room == 1 and anims.bonnie.in_room != 1 and anims.freddy.in_room != 1:
                screen.blit(self.dining_chica_far, (cam_x, 0))
            elif anims.bonnie.in_room == 2:
                screen.blit(self.dining_bonnie_close, (cam_x, 0))
            elif anims.chica.in_room == 2:
                screen.blit(self.dining_chica_close, (cam_x, 0))
            elif anims.freddy.in_room == 1:
                screen.blit(self.dining_freddy, (cam_x, 0))
            else:
                screen.blit(self.dining_none, (cam_x, 0))
            overlay = self.overlay_dining

        elif loc == "East Hall A":
            if anims.chica.in_room == 5 and anims.freddy.in_room != 3 and anims.chica.in_room != 6:
                screen.blit(self.east_a_chica_far, (cam_x, 0))
            elif anims.chica.in_room == 6 and anims.freddy.in_room != 3 and anims.chica.in_room != 5:
                screen.blit(self.east_a_chica_close, (cam_x, 0))
            elif anims.freddy.in_room == 3 and anims.chica.in_room not in (5, 6):
                screen.blit(self.east_a_freddy, (cam_x, 0))
            else:
                screen.blit(self.east_a_none, (cam_x, 0))
            overlay = self.overlay_east

        elif loc == "East Hall B":
            if anims.chica.in_room == 7 and anims.freddy.in_room != 4:
                screen.blit(self.east_b_chica, (cam_x, 0))
            elif anims.freddy.in_room == 4 and anims.chica.in_room != 7:
                screen.blit(self.east_b_freddy, (cam_x, 0))
            else:
                screen.blit(self.east_b_none, (cam_x, 0))
            overlay = self.overlay_ehallcorner

        elif loc == "Backstage":
            if anims.bonnie.in_room == 3:
                screen.blit(self.backstage_far, (cam_x, 0))
            elif anims.bonnie.in_room == 4:
                screen.blit(self.backstage_close, (cam_x, 0))
            else:
                screen.blit(self.backstage_none, (cam_x, 0))
            overlay = self.overlay_backstage

        elif loc == "Pirate Cove":
            if anims.foxy.stage == 0:
                screen.blit(self.pirate_0, (-100, 0))
            elif anims.foxy.stage == 1:
                screen.blit(self.pirate_1, (-100, 0))
            elif anims.foxy.stage == 2:
                screen.blit(self.pirate_2, (-100, 0))
            else:
                screen.blit(self.pirate_3, (-100, 0))
            overlay = self.overlay_pirate

        elif loc == "Restrooms":
            if anims.chica.in_room == 3 and anims.freddy.in_room != 2 and anims.chica.in_room != 4:
                screen.blit(self.rest_chica_far, (cam_x, 0))
            elif anims.chica.in_room == 4 and anims.freddy.in_room != 2 and anims.chica.in_room != 3:
                screen.blit(self.rest_chica_close, (cam_x, 0))
            elif anims.freddy.in_room == 2 and anims.chica.in_room not in (3, 4):
                screen.blit(self.rest_freddy, (cam_x, 0))
            else:
                screen.blit(self.rest_none, (cam_x, 0))
            overlay = self.overlay_rest

        elif loc == "Kitchen":


            screen.blit(self.kitchen, (0, 0))

        elif loc == "West Hall A":
            if state.timers.foxy_run_frame and 1 <= state.timers.foxy_run_frame <= len(self.foxrun_frames):
                screen.blit(self.foxrun_frames[state.timers.foxy_run_frame - 1], (cam_x, 0))
            elif anims.bonnie.in_room == 5:
                screen.blit(self.west_a_bonnie, (cam_x, 0))
            else:
                screen.blit(self.west_a_none, (cam_x, 0))
            overlay = self.overlay_west

        elif loc == "West Hall B":
            if anims.bonnie.in_room == 7:
                screen.blit(self.west_b_bonnie, (cam_x, 0))
            elif anims.golden.in_room == 2:
                screen.blit(self.golden_post, (cam_x, 0))
            else:
                screen.blit(self.west_b_none, (cam_x, 0))
            overlay = self.overlay_whallcorner

        elif loc == "Supply Closet":
            if anims.bonnie.in_room == 6:
                screen.blit(self.supply_bonnie, (-100, 0))
            else:
                screen.blit(self.supply_none, (-100, 0))
            overlay = self.overlay_supply

        else:

            screen.blit(self.stage, (cam_x, 0))

        if overlay is not None:
            screen.blit(overlay, (800, 290))

        self._draw_camera_interference(screen, state)
        self._draw_camera_minimap(screen, state)
        self._draw_static_overlay(screen, state)

    def _draw_camera_interference(self, screen: pygame.Surface, state: GameState) -> None:
        if not state.office.monitor_up:
            return
        if state.flags.monitor_transition:
            return
        if state.flags.death or state.flags.power_out or state.flags.power_out_flicker or state.flags.game_win:
            return

        idx = max(1, min(8, state.timers.camera_interference_frame)) - 1
        ox = state.timers.camera_interference_offset_x
        oy = state.timers.camera_interference_offset_y
        screen.blit(self.static_frames_soft[idx], (ox, oy))

    def _draw_camera_minimap(self, screen: pygame.Surface, state: GameState) -> None:

        screen.blit(self.camera_minimap, (825, 325))


        for x, y in (
            (923, 343),
            (904, 399),
            (877, 481),
            (926, 596),
            (926, 631),
            (850, 578),
            (1034, 596),
            (1034, 631),
            (796, 431),
            (1146, 436),
        ):
            screen.blit(self.blank, (x, y))


        selected = {
            "Show Stage": (923, 343),
            "Dining Area": (904, 399),
            "Pirate Cove": (877, 481),
            "West Hall A": (926, 596),
            "West Hall B": (926, 631),
            "Supply Closet": (850, 578),
            "East Hall A": (1034, 596),
            "East Hall B": (1034, 631),
            "Backstage": (796, 431),
            "Restrooms": (1146, 436),
            "Kitchen": (1146, 436),
        }.get(state.flags.camera_location)

        if selected is not None:
            bw, bh = self.blank.get_size()
            rect = pygame.Rect(selected[0], selected[1], bw, bh).inflate(6, 6)
            pygame.draw.rect(screen, (255, 255, 255), rect, 2)

        screen.blit(self.cam_a1, (927, 347))
        screen.blit(self.cam_b1, (908, 403))
        screen.blit(self.cam_c1, (881, 485))
        screen.blit(self.cam_a2, (930, 600))
        screen.blit(self.cam_b2, (930, 635))
        screen.blit(self.cam_3, (855, 582))
        screen.blit(self.cam_a4, (1038, 600))
        screen.blit(self.cam_b4, (1038, 635))
        screen.blit(self.cam_5, (800, 435))
        screen.blit(self.cam_6, (1150, 440))

    def _draw_static_overlay(self, screen: pygame.Surface, state: GameState) -> None:
        if state.timers.static_remaining <= 0:
            return
        idx = max(1, min(8, state.timers.static_frame)) - 1
        screen.blit(self.static_frames[idx], (0, 0))

    def _draw_death(self, screen: pygame.Surface, state: GameState) -> None:
        kind = state.timers.death_kind
        frame = state.timers.death_frame


        if kind and kind != self._last_death_kind and frame <= 1:
            if kind == "bonnie":
                self.assets.play("scream6.wav")
            elif kind in ("chica", "freddy", "foxy", "powerout"):
                self.assets.play("scream.wav")
            elif kind == "golden":
                self.assets.play("goldenScream.wav")
            self._last_death_kind = kind

        if kind == "bonnie":
            idx = max(1, min(len(self.bonnie_death), frame)) - 1
            screen.blit(self.bonnie_death[idx], (0, 0))
            return
        if kind == "chica":
            idx = max(1, min(len(self.chica_death), frame)) - 1
            screen.blit(self.chica_death[idx], (0, 0))
            return
        if kind == "freddy":
            idx = max(1, min(len(self.freddy_death), frame)) - 1
            screen.blit(self.freddy_death[idx], (0, 0))
            return
        if kind == "foxy":
            idx = max(1, min(len(self.foxy_death), frame)) - 1
            screen.blit(self.foxy_death[idx], (0, 0))
            return
        if kind == "golden":
            scare_frames = {7, 9, 11, 13, 14, 15, 16}
            screen.blit(self.golden_scare if frame in scare_frames else self.golden_room, (0, 0))
            return
        if kind == "powerout":
            idx = max(1, min(len(self.powerout_frames), frame)) - 1
            screen.blit(self.powerout_frames[idx], (0, 0))
            return


        screen.fill((0, 0, 0))
