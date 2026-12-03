"""The viewer draws marked bricks, falling capsules, extra balls and the power ball without a window."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from server.config import load_config  # noqa: E402
from server.highscores import HighScoreManager  # noqa: E402
from server.logic import Arkanoid  # noqa: E402
from viewer.viewer import ArkanoidViewer  # noqa: E402


class TestPowerupViewer(unittest.TestCase):
    def setUp(self) -> None:
        pygame.init()
        pygame.font.init()
        self.viewer = ArkanoidViewer(server_uri="ws://x:1/ws", width=600, height=800)
        self.viewer.init_pygame()

    def tearDown(self) -> None:
        pygame.quit()

    def test_render_a_state_with_every_power_up_element(self) -> None:
        cfg = load_config("config.json")
        game = Arkanoid(cfg, high_score_manager=HighScoreManager(None), seed=1)
        game.bricks[0].powerup = "multiball"
        game.bricks[1].powerup = "power_ball"
        game.powerups = [
            {"id": 0, "type": "multiball", "state": "falling", "x": 200.0, "y": 300.0, "brick": 0},
            {"id": 1, "type": "power_ball", "state": "falling", "x": 400.0, "y": 350.0, "brick": 1},
        ]
        game.ball_power = True
        game.extra_balls = [{"x": 100.0, "y": 500.0, "vx": 50.0, "vy": -200.0, "power": False}]
        state = game.get_state()
        state["bricks"] = [b.to_dict() for b in game.bricks if b.active]
        self.viewer.connected = True
        self.viewer.latest_state = state
        screen = self.viewer.screen
        assert screen is not None
        before = pygame.image.tostring(screen, "RGB")
        self.viewer.render()
        self.assertNotEqual(before, pygame.image.tostring(screen, "RGB"))

    def test_render_an_old_state_without_balls_or_power_ups(self) -> None:
        cfg = load_config("config.json")
        state = Arkanoid(cfg, high_score_manager=HighScoreManager(None), seed=1).get_state()
        for key in ("balls", "powerups", "ball_power"):
            state.pop(key)
        self.viewer.connected = True
        self.viewer.latest_state = state
        self.viewer.render()


if __name__ == "__main__":
    unittest.main()
