"""Procedural drawing of the power-ups: marked bricks, falling capsules and the power ball (animated)."""

import math

import pygame

COLORS: dict[str, tuple[int, int, int]] = {
    "multiball": (129, 161, 193),  # frost blue
    "power_ball": (208, 135, 112),  # aurora orange
}
LETTERS: dict[str, str] = {"multiball": "M", "power_ball": "P"}
GOLD = (235, 203, 139)


def draw_marked_brick(surface: pygame.Surface, rect: pygame.Rect, kind: str, ticks: int = 0) -> None:
    """A brick that holds a power-up: pulsing gold frame and a small icon of the power-up in its middle."""
    pulse = 0.5 + 0.5 * math.sin(ticks / 220.0)
    width = 1 + int(round(pulse))
    pygame.draw.rect(surface, GOLD, rect.inflate(-2, -2), width=width, border_radius=3)
    cx, cy = rect.center
    color = COLORS.get(kind, GOLD)
    if kind == "multiball":
        for dx in (-7, 0, 7):
            pygame.draw.circle(surface, color, (cx + dx, cy), 3)
            pygame.draw.circle(surface, (46, 52, 64), (cx + dx, cy), 3, width=1)
    else:
        pygame.draw.circle(surface, color, (cx, cy), 5)
        pygame.draw.circle(surface, (235, 203, 139), (cx, cy), 2)
        pygame.draw.circle(surface, (46, 52, 64), (cx, cy), 5, width=1)


def draw_capsule(
    surface: pygame.Surface,
    x: float,
    y: float,
    kind: str,
    width: float,
    height: float,
    font: pygame.font.Font | None = None,
) -> None:
    """A falling power-up: a capsule centred on (x, y) with the letter of its type."""
    rect = pygame.Rect(0, 0, int(width), int(height))
    rect.center = (int(round(x)), int(round(y)))
    color = COLORS.get(kind, GOLD)
    pygame.draw.rect(surface, color, rect, border_radius=rect.height // 2)
    pygame.draw.rect(surface, (236, 239, 244), rect, width=2, border_radius=rect.height // 2)
    if font is not None:
        label = font.render(LETTERS.get(kind, "?"), True, (46, 52, 64))
        surface.blit(label, label.get_rect(center=rect.center))


def draw_power_ball(
    surface: pygame.Surface, x: float, y: float, vx: float, vy: float, radius: float, ticks: int = 0
) -> None:
    """The power ball: a pulsing fire halo and a trail of embers behind it (opposite to its velocity)."""
    speed = math.hypot(vx, vy) or 1.0
    ux, uy = vx / speed, vy / speed
    glow = pygame.Surface((int(radius * 8), int(radius * 8)), pygame.SRCALPHA)
    gc = glow.get_width() // 2
    pulse = 0.5 + 0.5 * math.sin(ticks / 90.0)
    for i in range(4, 0, -1):  # halo: from the outside in, getting hotter
        color = (208, 135, 112, 38 + 20 * (4 - i)) if i > 2 else (235, 203, 139, 70 + 40 * (3 - i))
        pygame.draw.circle(glow, color, (gc, gc), int(radius * (1.0 + 0.55 * i + 0.25 * pulse)))
    surface.blit(glow, (int(round(x)) - gc, int(round(y)) - gc))
    for k in range(1, 7):  # embers
        wobble = math.sin(ticks / 70.0 + k * 1.7) * radius * 0.35
        ex = x - ux * radius * 0.9 * k - uy * wobble
        ey = y - uy * radius * 0.9 * k + ux * wobble
        shade = max(0, 255 - 38 * k)
        size = max(1, int(radius * (1.0 - 0.13 * k)))
        pygame.draw.circle(surface, (shade, max(60, shade - 80), 40), (int(round(ex)), int(round(ey))), size)
    pygame.draw.circle(surface, (255, 244, 214), (int(round(x)), int(round(y))), max(2, int(radius)))
    pygame.draw.circle(surface, (208, 135, 112), (int(round(x)), int(round(y))), max(2, int(radius)), width=2)
