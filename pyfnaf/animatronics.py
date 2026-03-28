from __future__ import annotations

from dataclasses import dataclass, field
import random

from .state import OfficeState


@dataclass(slots=True)
class BonnieState:
    ia: int = 0
    in_room: int = 0
    player_death: bool = False

    def tick2(self, *, office: OfficeState, chica_in_room: int, freddy_in_room: int) -> None:



        if self.in_room >= 9:
            if office.monitor_up and office.door1open:
                self.player_death = True
            else:
                self.in_room = 1 + int(random.random() * 7)
                self.player_death = False
            return

        if self.in_room == 8 and office.door1open and office.monitor_up:
            self.in_room = 9
            self.player_death = True
            return
        if self.in_room == 8 and (not office.door1open):
            self.in_room = 4
            self.player_death = False
            return

        rand2 = 1 + int(random.random() * 20)
        rand1 = 1 + int(random.random() * 7)

        if rand2 <= self.ia:
            if self.in_room == 7:
                self.in_room = 8
                return
            if rand2 >= self.in_room:
                if chica_in_room == 1 or freddy_in_room == self.in_room + 1:
                    return
                if self.in_room + 1 > 8:
                    return
                self.in_room = rand1
                return
            return


        if rand2 >= self.in_room:
            if chica_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                return
            if self.in_room + 1 < self.ia:
                return
            self.in_room = rand1 + 1
            return

        if rand2 == self.in_room:
            if chica_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                return
            self.in_room = rand1 - 1

    def tick1(self, *, office: OfficeState) -> None:

        if self.in_room == 8 and office.door1open:
            self.in_room = 9
            self.player_death = True
            return
        if self.in_room == 8 and (not office.door1open):
            self.in_room = 1 + int(random.random() * 7)
            self.player_death = False
            return

        self.in_room = 8


@dataclass(slots=True)
class ChicaState:
    ia: int = 0
    in_room: int = 0
    player_death: bool = False

    def tick(self, *, office: OfficeState, bonnie_in_room: int, freddy_in_room: int) -> None:

        if self.in_room == 8 and office.door2open:
            self.in_room = 9
            self.player_death = True
            return

        rand2 = 1 + int(random.random() * 20)
        if rand2 <= self.ia:
            if rand2 >= self.in_room:
                if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                    return
                if self.in_room + 1 > 8:
                    return
                self.in_room += 1

    def tick2(self, *, office: OfficeState, bonnie_in_room: int, freddy_in_room: int) -> None:

        if self.in_room == 7:
            self.in_room = 8

        if self.in_room == 8 and office.door2open:
            self.in_room = 9
            office.power_remaining -= 10 * 0.55
            self.player_death = False
            return

        rand2 = 1 + int(random.random() * 20)
        rand1 = 1 + int(random.random() * 8)

        if rand2 <= self.ia:
            if rand2 >= self.in_room:
                if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                    return
                if self.in_room + 1 > 8:
                    return
                self.in_room = rand1
                return
            return

        if rand2 >= self.in_room:
            if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                return
            if self.in_room + 1 > 8:
                return
            self.in_room += 1
            return

        if rand2 == self.in_room:
            if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                return
            self.in_room -= 1

    def tick1(self, *, office: OfficeState, bonnie_in_room: int, freddy_in_room: int) -> bool:

        if self.in_room == 8 and office.door2open:
            self.in_room = 9
            self.player_death = True
            return True



        if self.in_room == 8 and (not office.door2open):
            self.in_room = 1 + int(random.random() * 7)
            self.player_death = False
            return True

        rand2 = 1 + int(random.random() * 20)
        moved = False

        if rand2 <= self.ia:
            if rand2 >= self.in_room:
                if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                    return False
                if self.in_room + 1 > 8:
                    return False
                self.in_room = self.in_room + 1
                office.power_remaining -= 1 * 0.55
                return True
            return False

        if rand2 >= self.in_room:
            if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                return False
            if self.in_room + 1 > 8:
                return False
            self.in_room = self.in_room + 1
            office.power_remaining -= 1 * 0.55
            return True

        if rand2 == self.in_room:
            if bonnie_in_room == self.in_room + 1 or freddy_in_room == self.in_room + 1:
                return False
            self.in_room = self.in_room - 1
            office.power_remaining -= 1 * 0.55
            return True

        return moved


@dataclass(slots=True)
class FreddyState:
    ia: int = 0
    in_room: int = 0
    player_death: bool = False

    def tick(self, *, office: OfficeState, chica_in_room: int, bonnie_in_room: int) -> None:

        if office.door2open and self.in_room == 4:
            self.player_death = True
            self.in_room = 5
            return
        if (not office.door2open) and self.in_room == 4:
            self.player_death = False
            self.in_room = 3
            return

        rand1 = 1 + int(random.random() * 12)



        rand2 = 1 + int(random.random() * 20)
        if rand2 <= 8 and rand2 <= self.ia:
            if chica_in_room == 0 or bonnie_in_room == 0:
                self.in_room += 1


@dataclass(slots=True)
class FoxyState:
    ia: int = 0
    stage: int = 0
    player_death: bool = False

    def tick(self, *, office: OfficeState, camera_location: str) -> bool:

        if office.monitor_up and camera_location == "Pirate Cove":
            return False

        rand2 = 1 + int(random.random() * 20)
        if rand2 >= self.ia:
            if self.stage != 3:
                self.stage += 1
                return True
        return False

    def tick1(self, *, office: OfficeState, camera_location: str) -> bool:

        return self.tick(office=office, camera_location=camera_location)


@dataclass(slots=True)
class GoldenFreddyState:
    in_room: int = 0
    player_death: bool = False

    def tick(self, *, office: OfficeState) -> None:

        prob = random.randint(0, 999)
        if office.monitor_up and self.in_room == 1:
            self.in_room = 2
            self.player_death = True
            return

        if prob <= 3:
            self.in_room = 1


@dataclass(slots=True)
class Animatronics:
    bonnie: BonnieState = field(default_factory=BonnieState)
    chica: ChicaState = field(default_factory=ChicaState)
    freddy: FreddyState = field(default_factory=FreddyState)
    foxy: FoxyState = field(default_factory=FoxyState)
    golden: GoldenFreddyState = field(default_factory=GoldenFreddyState)

    def any_death(self) -> bool:
        return (
            self.bonnie.player_death
            or self.chica.player_death
            or self.freddy.player_death
            or self.foxy.player_death
            or self.golden.player_death
        )

    def reset(self) -> None:
        self.bonnie = BonnieState()
        self.chica = ChicaState()
        self.freddy = FreddyState()
        self.foxy = FoxyState()
        self.golden = GoldenFreddyState()
