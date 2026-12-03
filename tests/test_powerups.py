"""Power-ups: a brick can hold a multi-ball or a power ball; levels with them load, fall, get caught and play."""

import json
import math
import os
import tempfile
import unittest
from typing import Any

from server.config import load_config
from server.highscores import HighScoreManager
from server.logic import Arkanoid


def make_game(bricks: list[dict[str, Any]], seed: int = 1) -> Arkanoid:
    """A one-level game whose map holds `bricks` (x/y style entries)."""
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "level1.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "T", "bricks": bricks}, f)
    cfg = load_config("config.json")
    cfg.game.maps_dir = tmp
    cfg.game.level_sequence = ["level1.json"]
    cfg.game.level_time_limit = 0.0
    return Arkanoid(cfg, high_score_manager=HighScoreManager(None), seed=seed)


def brick(x: float, y: float, kind: str = "red", **extra: Any) -> dict[str, Any]:
    return {"x": x, "y": y, "type": kind, **extra}


def release(game: Arkanoid, index: int = 0) -> None:
    """Destroy brick `index` and let its power-up start to fall."""
    b = game.bricks[index]
    b.health = 1
    game._handle_brick_hit(b, 0.0, 1.0)


class TestPowerupMaps(unittest.TestCase):
    def test_power_up_in_state_and_brick(self) -> None:
        game = make_game([brick(35, 120, powerup="multiball"), brick(95, 120)])
        state = game.get_state()
        self.assertEqual([p["state"] for p in state["powerups"]], ["inside_brick"])
        self.assertEqual(state["powerups"][0]["type"], "multiball")
        self.assertEqual(state["bricks"][0]["powerup"], "multiball")
        self.assertIsNone(state["bricks"][1]["powerup"])
        self.assertEqual(len(state["balls"]), 1)
        self.assertFalse(state["ball_power"])

    def test_unknown_power_up_and_metal_brick_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            make_game([brick(35, 120, powerup="laser")])
        with self.assertRaises(ValueError):
            make_game([brick(35, 120, "metal", powerup="multiball"), brick(95, 120)])

    def test_levels_5_and_6_hold_one_power_up_of_each_type(self) -> None:
        for level in (5, 6):
            path = f"maps/level{level}.json"
            if not os.path.exists(path):
                self.skipTest(f"{path} not built yet")
            cfg = load_config("config.json")
            cfg.game.level_sequence = [f"level{level}.json"]
            game = Arkanoid(cfg, high_score_manager=HighScoreManager(None), seed=1)
            kinds = sorted(p["type"] for p in game.powerups)
            self.assertEqual(kinds, ["multiball", "power_ball"], path)


class TestPowerupFlow(unittest.TestCase):
    def test_release_fall_and_lost(self) -> None:
        game = make_game([brick(35, 120, powerup="power_ball"), brick(95, 120)])
        game.paddle_x = 400.0
        release(game)
        self.assertEqual(game.powerups[0]["state"], "falling")
        x0, y0 = game.powerups[0]["x"], game.powerups[0]["y"]
        game._step_powerups(0.5)
        self.assertEqual(game.powerups[0]["x"], x0)  # straight line
        self.assertGreater(game.powerups[0]["y"], y0)
        for _ in range(200):
            game._step_powerups(0.1)
        self.assertEqual(game.powerups[0]["state"], "lost")
        self.assertFalse(game.ball_power)

    def test_catch_power_ball(self) -> None:
        game = make_game([brick(35, 120, powerup="power_ball"), brick(95, 120)])
        release(game)
        game.paddle_x = 0.0
        game.powerups[0]["y"] = game.paddle_y - 3.0
        game._step_powerups(0.01)
        self.assertEqual(game.powerups[0]["state"], "consumed")
        self.assertTrue(game.ball_power)
        self.assertTrue(game.get_state()["balls"][0]["power"])

    def test_catch_multiball_splits_into_three_with_equal_speed(self) -> None:
        game = make_game([brick(35, 120, powerup="multiball"), brick(95, 120)])
        release(game)
        game.paddle_x = 0.0
        game.powerups[0]["y"] = game.paddle_y - 3.0
        game._step_powerups(0.01)
        self.assertEqual(len(game.extra_balls), 2)
        for ball in game.get_state()["balls"]:
            self.assertAlmostEqual(math.hypot(ball["vx"], ball["vy"]), game.ball_speed, places=4)
        angles = {round(math.degrees(math.atan2(b["vx"], -b["vy"])), 3) for b in game.get_state()["balls"]}
        self.assertEqual(len(angles), 3)

    def test_life_is_lost_only_when_all_balls_fall(self) -> None:
        game = make_game([brick(35, 120), brick(95, 120)])
        game.extra_balls = [{"x": 300.0, "y": 600.0, "vx": 0.0, "vy": 200.0, "power": False}]
        game.ball_x, game.ball_y, game.ball_vx, game.ball_vy = 100.0, game.height - 12.0, 0.0, 300.0
        game.paddle_x = 500.0
        for _ in range(3):
            game.update(1.0 / 30.0)
        self.assertEqual(game.lives, 3)  # the main ball fell, the extra ball took over
        self.assertEqual(game.extra_balls, [])
        for _ in range(60):
            game.update(1.0 / 30.0)
            if game.lives < 3:
                break
        self.assertEqual(game.lives, 2)  # the last ball fell
        self.assertEqual(len(game.get_state()["balls"]), 1)

    def test_extra_ball_that_falls_costs_no_life(self) -> None:
        game = make_game([brick(35, 120), brick(95, 120)])
        game.paddle_x = 500.0
        game.ball_x, game.ball_y, game.ball_vx, game.ball_vy = 300.0, 400.0, 0.0, -game.ball_speed
        game.extra_balls = [{"x": 100.0, "y": game.height - 12.0, "vx": 0.0, "vy": 300.0, "power": False}]
        for _ in range(5):
            game.update(1.0 / 30.0)
        self.assertEqual(game.lives, 3)
        self.assertEqual(game.extra_balls, [])

    def test_losing_the_ball_loses_falling_power_ups_and_the_power(self) -> None:
        game = make_game([brick(35, 120, powerup="power_ball"), brick(95, 120)])
        release(game)
        game.ball_power = True
        game.reset_paddle_and_ball()
        self.assertEqual(game.powerups[0]["state"], "lost")
        self.assertFalse(game.ball_power)


class TestPowerBall(unittest.TestCase):
    def test_power_ball_breaks_a_strong_brick_and_passes_through(self) -> None:
        game = make_game([brick(300, 200, "yellow"), brick(35, 120)])
        game.ball_power = True
        game.ball_x, game.ball_y, game.ball_vx, game.ball_vy = 325.0, 260.0, 0.0, -game.ball_speed
        game.paddle_x = 0.0
        score = game.score
        for _ in range(12):
            game.update(1.0 / 30.0)
            if not game.bricks[0].active:
                break
        self.assertFalse(game.bricks[0].active)
        self.assertEqual(game.score - score, game.bricks[0].points)
        self.assertLess(game.ball_vy, 0.0)  # kept going up: no bounce

    def test_power_ball_ends_after_its_duration(self) -> None:
        game = Arkanoid(load_config("config.json"))
        game._apply_powerup("multiball")
        game._apply_powerup("power_ball")
        self.assertEqual(game.get_state()["ball_power_left"], 30.0)
        game._step_power_time(29.9)
        self.assertTrue(game.ball_power)
        game._step_power_time(0.2)
        self.assertEqual(game.power_left, 0.0)
        self.assertFalse(any(b["power"] for b in game.get_state()["balls"]))
        self.assertEqual(len(game.extra_balls), 2)  # multi-ball has no time limit

    def test_power_ball_bounces_off_metal(self) -> None:
        game = make_game([brick(300, 200, "metal"), brick(35, 120)])
        game.ball_power = True
        game.ball_x, game.ball_y, game.ball_vx, game.ball_vy = 325.0, 260.0, 0.0, -game.ball_speed
        for _ in range(12):
            game.update(1.0 / 30.0)
            if game.ball_vy > 0.0:
                break
        self.assertGreater(game.ball_vy, 0.0)
        self.assertTrue(game.bricks[0].active)

    def test_normal_ball_still_bounces(self) -> None:
        game = make_game([brick(300, 200, "yellow"), brick(35, 120)])
        game.ball_x, game.ball_y, game.ball_vx, game.ball_vy = 325.0, 260.0, 0.0, -game.ball_speed
        for _ in range(12):
            game.update(1.0 / 30.0)
            if game.ball_vy > 0.0:
                break
        self.assertGreater(game.ball_vy, 0.0)
        self.assertTrue(game.bricks[0].active)

    def test_destroyed_brick_releases_its_power_up(self) -> None:
        game = make_game([brick(300, 200, "yellow", powerup="multiball"), brick(35, 120)])
        game.ball_power = True
        game.ball_x, game.ball_y, game.ball_vx, game.ball_vy = 325.0, 260.0, 0.0, -game.ball_speed
        for _ in range(12):
            game.update(1.0 / 30.0)
            if game.powerups[0]["state"] != "inside_brick":
                break
        self.assertEqual(game.powerups[0]["state"], "falling")

    def test_seeded_games_with_power_ups_are_reproducible(self) -> None:
        def play() -> tuple[int, list[dict[str, Any]]]:
            game = make_game([brick(300, 200, "yellow", powerup="multiball"), brick(35, 120)], seed=5)
            game.ball_power = True
            for _ in range(90):
                game.update(1.0 / 30.0)
            return game.score, game.get_state()["balls"]

        self.assertEqual(play(), play())


if __name__ == "__main__":
    unittest.main()
