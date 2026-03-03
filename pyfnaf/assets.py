from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pygame


@dataclass(slots=True)
class AssetManager:
    resources_dir: Path
    _images: dict[tuple[str, bool, tuple[int, int, int] | None, bool], pygame.Surface]
    _sounds: dict[str, pygame.mixer.Sound]
    sound_enabled: bool = True

    @classmethod
    def from_repo_root(cls, repo_root: Path) -> "AssetManager":
        return cls(resources_dir=repo_root / "Resources", _images={}, _sounds={})

    def image(
        self,
        filename: str,
        *,
        colorkey_black: bool = False,
        colorkey: tuple[int, int, int] | None = None,
        convert_alpha: bool = True,
    ) -> pygame.Surface:
        cache_key = (filename, colorkey_black, colorkey, convert_alpha)
        cached = self._images.get(cache_key)
        if cached is not None:
            return cached

        path = self.resources_dir / filename
        try:
            surf = pygame.image.load(str(path))
            if convert_alpha:
                try:
                    surf = surf.convert_alpha()
                except pygame.error:
                    surf = surf.convert()
            if colorkey_black:
                surf.set_colorkey((0, 0, 0))
            if colorkey is not None:
                surf.set_colorkey(colorkey)
        except Exception:
            surf = pygame.Surface((64, 64))
            surf.fill((255, 0, 255))
        self._images[cache_key] = surf
        return surf

    def sound(self, filename: str) -> Optional[pygame.mixer.Sound]:
        if not self.sound_enabled:
            return None

        cached = self._sounds.get(filename)
        if cached is not None:
            return cached

        path = self.resources_dir / filename
        try:
            snd = pygame.mixer.Sound(str(path))
        except Exception:
            return None

        self._sounds[filename] = snd
        return snd

    def play(self, filename: str, *, loops: int = 0) -> None:
        snd = self.sound(filename)
        if snd is not None:
            try:
                snd.play(loops=loops)
            except Exception:
                pass

    def stop(self, filename: str) -> None:
        snd = self.sound(filename)
        if snd is not None:
            try:
                snd.stop()
            except Exception:
                pass
