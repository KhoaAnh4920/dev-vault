from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    background: str
    foreground: str
    accent: str
    label: str


PALETTES = {
    "security": Palette("#B3121F", "#FFFFFF", "#FFD2D2", "BẢO MẬT"),
    "ai": Palette("#14123A", "#FFFFFF", "#FFB020", "AI"),
    "dev": Palette("#1F4FD1", "#FFFFFF", "#BFD3FF", "DEV"),
    "vietnam": Palette("#9A3412", "#FFFFFF", "#FED7AA", "VIỆT NAM"),
    "tools": Palette("#5B3DF5", "#FFFFFF", "#DDD6FE", "ĐỒ CHƠI DEV"),
    "guide": Palette("#0E7A70", "#FFFFFF", "#B6F0E8", "HƯỚNG DẪN"),
    "video": Palette("#0F0F10", "#FFFFFF", "#FF3B30", "VIDEO"),
    "release": Palette("#111214", "#FFFFFF", "#5EEAD4", "RELEASE"),
    "discussion": Palette("#C2410C", "#FFFFFF", "#FFEDD5", "THẢO LUẬN"),
}
DEFAULT_PALETTE = Palette("#3D434B", "#FFFFFF", "#E5E7EB", "TIN")


def palette_for(category: str) -> Palette:
    return PALETTES.get(category, DEFAULT_PALETTE)
