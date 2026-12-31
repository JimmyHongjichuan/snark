"""Run with .venv/bin/python tests/benchmark_cf_map.py. Measures CPU-side
frame times with SDL's dummy driver and a simulated ARGB window, not screen FPS.
"""
import os
import random
import runpy
import statistics
import time
from pathlib import Path
from unittest.mock import patch


def main():
    os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    random.seed(445)
    world = runpy.run_path(str(Path(__file__).resolve().parents[1] / "CF世界纷争.py"))
    pygame = world["pygame"]
    game = world["Game"]()
    try:
        game.window = pygame.Surface(game.display.get_size(), pygame.SRCALPHA)
        game.save_nickname = lambda: None
        game.menu_click(game.start_button.center)
        # map_layout creates an independent generator, unaffected by random.seed.
        with patch.object(random, "Random", return_value=random.Random(445)):
            for tick in range(60):
                if game.loading is None:
                    break
                game.advance_loading(game.loading_start + tick * 100)
        assert game.loading is None
        game.present_frame(0)
        start = game.camera.topleft
        center = world["MAP_VIEW"].center
        visible = [i for i, land in enumerate(game.match.lands)
                   if game.camera.collidepoint(land.center)]
        print("scenario    median ms    mean ms     p95 ms")
        for name in ("publish", "pan", "hover", "zoom", "idle"):
            times = []
            for i in range(36 if name == "zoom" else 100):
                begin = time.perf_counter()
                if name == "publish":
                    game.present_map_frame()
                elif name == "pan":
                    game.set_camera((start[0] + i % 16 * 5, start[1]))
                elif name == "hover":
                    game.hover_dirty = True
                    game.hover_land = visible[i % len(visible)]
                elif name == "zoom":
                    game.hover_land = None
                    game.zoom_map(center, 1 if i % 12 < 6 else -1)
                game.present_frame(1000)
                times.append(1000 * (time.perf_counter() - begin))
            print(f"{name:10} {statistics.median(times):10.3f} {statistics.mean(times):10.3f}"
                  f" {sorted(times)[int(len(times) * .95)]:10.3f}")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
