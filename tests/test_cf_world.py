import math
import os
import runpy
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame


class CFWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "CF世界纷争.py"
        cls.world = runpy.run_path(str(path))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.save_path = Path(directory.name) / "cf_save.json"
        self.game = self.world["Game"](save_path=self.save_path)
        self.addCleanup(pygame.quit)

    def start_match(self):
        self.click(self.game.start_button.center)
        for tick in range(60):
            if self.game.loading is None:
                break
            self.game.advance_loading(self.game.loading_start + tick * 100)
        self.assertIsNone(self.game.loading)

    def click(self, point):
        self.game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=point))

    def test_skirmish_difficulties(self):
        g = self.game
        self.assertEqual(g.difficulty, "困难")
        g.enemy_count = self.world["MAX_ENEMIES"]
        for difficulty in ("简单", "普通", "困难"):
            with self.subTest(difficulty=difficulty):
                self.click(g.difficulty_buttons[difficulty].center)
                self.assertEqual(g.difficulty, difficulty)
                self.start_match()
                m = g.match
                home = m.crossings[0][0]
                g.selected = home
                self.click(g.confirm_button.center)
                self.assertTrue(g.started)
                owned = {i for i, land in enumerate(m.lands) if land.owner == 1}
                self.assertEqual({l.owner for l in m.lands if l.owner}, set(m.reserves))
                self.assertTrue(all(m.building_count(1, name) >= 1 for name in self.world["BUILDINGS"])
                                if difficulty != "困难" else not any(m.building_count(1, name)
                                                                 for name in self.world["BUILDINGS"]))
                if difficulty == "困难":
                    self.assertEqual(owned, {home})
                else:
                    self.assertGreater(len(owned), 1)
                    self.assertNotIn(m.crossings[0][1], owned)
                    self.assertEqual(owned, m.starting_continent(home))
                    self.assertEqual(m.lands[home].plants, m.power_plants[1])
                    self.assertGreaterEqual(m.power(1)[0], m.power(1)[1])
                for branch, levels in m.tech_levels.items():
                    self.assertEqual(levels[1], len(self.world["TECH_LINES"][branch])
                                     if difficulty == "简单" else 0)
                if difficulty == "简单":
                    self.assertEqual(m.unlocked_technologies(1),
                                     {t for names in self.world["TECH_BRANCHES"].values() for t in names})
                g.draw_map()
                g.return_to_menu()

    def test_watch_ignores_skirmish_difficulty(self):
        g = self.game
        self.click(g.difficulty_buttons["简单"].center)
        self.click(g.watch_button.center)
        self.click(g.difficulty_buttons["普通"].center)
        self.assertEqual(g.difficulty, "简单")
        self.start_match()
        self.assertEqual(sum(l.owner == 1 for l in g.match.lands), 1)
        self.assertFalse(g.match.power_plants[1])

    def test_save_resume_preserves_match_and_camera_without_new_turn(self):
        g = self.game
        g.difficulty = "简单"
        self.start_match()
        g.selected = 0
        self.click(g.confirm_button.center)
        g.match.round = 17
        g.match.boost_enabled[1].add("矿井")
        g.match.research[1] = 123.5
        g.match.lands[0].ready = 5
        g.match.mineral_totals[1][0] = 473
        g.selected = 0
        g.map_mode = "地形"
        g.zoom_map(self.world["MAP_VIEW"].center, 3)
        expected = g.match.snapshot()
        camera = g.camera.copy()
        g.handle_event(pygame.event.Event(pygame.QUIT))
        with patch.object(g, "start_background_music"), patch.object(g, "save_nickname"):
            g.run()
        self.assertTrue(self.save_path.exists())
        self.game = new = self.world["Game"](save_path=self.save_path)
        self.assertTrue(new.resume_prompt)
        new.present_scene()
        self.click(new.continue_button.center)
        self.assertFalse(new.resume_prompt)
        self.assertTrue(new.started)
        self.assertEqual((new.map_mode, new.camera, new.difficulty, new.selected), ("地形", camera, "简单", 0))
        self.assertTrue(new.match.snapshot() == expected)
        self.assertIs(new.match.tech_levels["电厂"], new.match.power_level)
        self.assertIs(new.match.power_plants, new.match.building_counts["电厂"])
        new.present_scene()
        new.match.end_turn()
        new.return_to_menu()
        pygame.quit()
        self.game = other = self.world["Game"](save_path=self.save_path)
        self.press(pygame.K_RETURN)
        self.assertEqual(other.match.side, 2)
        self.assertIsNotNone(other.enemy_at)
        other.advance_enemy(other.enemy_at)
        self.assertEqual(other.match.side, 1)

    def test_restart_and_invalid_save(self):
        self.start_match()
        g = self.game
        g.selected = 0
        self.click(g.confirm_button.center)
        g.toggle_pause()
        self.click(g.exit_button.center)
        original = self.save_path.read_bytes()
        pygame.quit()
        self.game = new = self.world["Game"](save_path=self.save_path)
        self.click(new.restart_button.center)
        self.assertFalse(new.resume_prompt)
        self.assertIsNone(new.match)
        self.start_match()
        self.assertFalse(new.started)
        self.assertEqual(original, self.save_path.read_bytes())
        self.save_path.write_text("{broken", encoding="utf-8")
        pygame.quit()
        bad = self.world["Game"](save_path=self.save_path)
        self.assertFalse(bad.resume_prompt)
        self.assertIn("存档", bad.result)

    def test_bottom_bar_fits_full_hd_display(self):
        frame = self.game.display.get_rect()
        self.assertEqual(frame.size, (1920, 1080))
        for name in ("technology", "end_match", "watch_stats", "confirm", "cancel", "joint", "split"):
            button = getattr(self.game, name + "_button")
            self.assertGreaterEqual(button.top, self.world["MAP_VIEW"].bottom)
            self.assertTrue(frame.contains(button), name)


    def test_world_has_1000_connected_territories_and_a_partial_view(self):
        self.start_match()
        match = self.game.match
        visible = sum(self.game.camera.colliderect(land.bounds) for land in match.lands)
        self.assertEqual(len(match.lands), 1000)
        self.assertEqual(len(self.world["distances"](match.lands, [0])), 1000)
        self.assertGreater(visible, 0)
        self.assertLess(visible, 1000)

    def test_all_minerals_have_distinct_icons_ordered_groups_and_map_deposits(self):
        expected_groups = (
            ("基础资源", ("铁", "铜", "铝", "煤")),
            ("进阶资源", ("锡", "镍", "钨", "铬", "锌", "锰", "铅", "铀")),
            ("特殊矿物", ("硅", "磷", "硫", "石油", "萤石")),
            ("产出资源", ("钢", "水", "水泥", "混凝土", "炸药", "铝合金", "不锈钢", "浓缩铀")),
            ("气态", ("氢", "氧", "氮", "氦")),
            ("液态", ("液态氢", "液态氧", "液态氮", "液态氦")),
        )
        self.assertEqual(tuple((group.name, group.minerals) for group in self.world["MINERAL_GROUPS"]),
                         expected_groups)
        ordered = tuple(name for _, names in expected_groups for name in names)
        self.assertEqual(self.world["MINERALS"], ordered)
        icons = set()
        for mineral in range(len(ordered)):
            icon = self.world["mineral_icon"](mineral, 9, False)
            mask = pygame.mask.from_surface(icon)
            icons.add(tuple(mask.get_at((x, y)) for y in range(9) for x in range(9)))
        self.assertEqual(len(icons), len(ordered))

        self.start_match()
        match, player = self.game.match, self.world["PLAYER"]
        self.assertEqual({mineral for land in match.lands for mineral in land.minerals}, set(range(17)))
        self.assertEqual({len(land.minerals) for land in match.lands}, set(range(5, 11)))
        for land in match.lands:
            self.assertEqual(land.minerals, tuple(sorted(set(land.minerals))))
            land.owner = player
            land.has_mine = True
        match.begin_turn()
        self.assertTrue(all(amount > 0 for amount in match.mineral_totals[player][:17]))

    def test_combined_inventory_and_building_controls(self):
        self.game.enemy_count = self.world["MAX_ENEMIES"]
        self.start_match()
        self.click(self.game.technology_button.center)
        self.assertEqual(self.game.technology_section, "矿物与建筑")
        self.game.draw_technology()
        self.click(self.game.building_names[1].center)
        self.assertEqual(self.game.panel_building, "采矿场")
        self.game.draw_technology()
        self.click(self.game.panel_cancel.center)
        self.assertIsNone(self.game.panel_building)

    def test_building_scroll_and_recipes(self):
        g = self.game
        g.enemy_count = self.world["MAX_ENEMIES"]
        self.start_match()
        self.click(g.technology_button.center)
        camera = g.camera.copy()
        def wheel(steps):
            g.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=steps))
        seen = set()
        for _ in self.world["BUILDINGS"]:
            g.draw_technology()
            for name, button in zip(self.world["BUILDINGS"], g.building_names):
                if g.building_view.contains(button):
                    seen.add(name)
            wheel(-1)
        self.assertEqual(seen, set(self.world["BUILDINGS"]))
        self.assertEqual(g.building_scroll, g.building_limit)
        self.click(g.building_names[-1].center)
        self.assertEqual(g.panel_building, "运河")
        wheel(50)
        self.assertEqual(g.building_scroll, g.building_limit)
        self.click(g.panel_cancel.center)
        wheel(50)
        self.assertEqual(g.building_scroll, 0)
        self.assertEqual(g.camera, camera)
        self.assertEqual(g.building_info("水泥厂")[:2], ("硅 × 3 + 水 × 2  →  水泥 × 1", 0))
        g.match.alloy_level[1] = 3
        recipe, watts, _ = g.building_info("合金厂")
        self.assertEqual(watts, 2)
        self.assertIn("铝合金 × 7", recipe)
        self.assertIn("不锈钢 × 4", recipe)

    def test_building_partial_frames_match_fresh_render(self):
        self.start_match()
        g = self.game
        self.click(g.technology_button.center)
        g.present_frame(0)

        def check_frame(event):
            g.handle_event(event)
            with patch.object(g, "draw_technology", side_effect=AssertionError("full redraw")):
                g.present_frame(pygame.time.get_ticks())
            partial = pygame.image.tostring(g.screen, "RGB")
            g.stock_cache = None
            g.building_cards.clear()
            g.present_scene()
            self.assertTrue(partial == pygame.image.tostring(g.screen, "RGB"))

        for step in (-1, -.5, .5, 1):
            check_frame(pygame.event.Event(pygame.MOUSEWHEEL, y=int(step), precise_y=step))
        self.click(g.building_names[3].center)
        g.present_frame(pygame.time.get_ticks())
        g.present_frame(g.fade_start_ms + g.fade_duration)
        check_frame(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_3, unicode="3"))
        check_frame(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_BACKSPACE))

    def test_inventory_and_recipe_caches_refresh_after_changes(self):
        self.start_match()
        g = self.game
        self.click(g.technology_button.center)
        g.draw_technology()
        card = g.building_cards["冶炼厂"]
        table = g.stock_cache
        g.draw_technology()
        self.assertIs(table, g.stock_cache)
        self.assertIs(card, g.building_cards["冶炼厂"])
        g.match.mineral_totals[1][0] += 12
        g.match.smelting_level[1] = 1
        g.draw_technology()
        self.assertIsNot(table, g.stock_cache)
        self.assertIsNot(card, g.building_cards["冶炼厂"])

    def test_building_costs_and_unlocks(self):
        self.start_match()
        match = self.game.match
        player = self.world["PLAYER"]
        match.lands[0].owner = player
        costs = {
            "采矿场": (3, 2, 1, 1, 0, "大矿井"),
            "电厂": (3, 2, 1, 1, 0, "磁能反应炉"),
            "冶炼厂": (5, 2, 2, 3, 0, "坩埚"),
            "兵营": (2, 1, 2, 2, 3, None),
            "水厂": (4, 2, 2, 0, 2, "拦坝法"),
        }
        self.assertEqual(self.world["BUILDINGS"], ("矿井", *costs, "水泥厂", "混凝土厂", "制气所", "液态富集厂", "炸药厂", "合金厂", "工厂", "科技研究所", "浓缩铀工厂", "核电站反应堆", "运河"))
        for name, (iron, copper, aluminum, coal, steel, tech) in costs.items():
            stock = list(self.world["mineral_amounts"]({"铁": iron, "铜": copper, "铝": aluminum,
                                                        "煤": coal, "钢": steel}))
            match.mineral_totals[player] = stock
            self.assertNotIn(tech, match.unlocked_technologies(player))
            stock[0] -= 1
            before = stock.copy()
            self.assertEqual(match.build(player, 0, name), "矿物库存不足。")
            self.assertEqual(stock, before)
            stock[0] += 1
            self.assertIsNone(match.build(player, 0, name))
            self.assertFalse(any(stock))
            if tech is not None:
                self.assertIn(tech, match.unlocked_technologies(player))
        self.game.draw_buildings()
        self.game.draw_research()

    def test_water_tech_canal_wells_and_filter_draft(self):
        self.start_match()
        g = self.game
        m = g.match
        g.started = True
        shore = next(iter(m.hydrology[1]))
        a, b, c = [i for i in range(len(m.lands)) if not m.by_water(i)][:3]
        for i in (shore, a, b):
            m.lands[i].owner = 1
        m.lands[shore].has_water_plant = True
        stock = m.mineral_totals[1]
        water = self.world["MINERAL_INDEX"]["水"]
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        self.click(g.research_tabs["水厂"].center)
        for level, (cost, factories) in enumerate(((2, 3), (4, 4), (5.2, 7)), 1):
            self.assertIn("引渠发", m.build(1, a, "运河"))
            m.research[1] = cost
            m.building_counts["工厂"][1] = factories - 1
            self.assertTrue(m.research_next(1, "水厂"))
            self.assertEqual(m.research[1], cost)
            m.building_counts["工厂"][1] = factories
            self.click(g.mining_button.center)
            self.assertEqual(m.water_level[1], level)
            self.assertEqual(m.research[1], 0)
            stock[water] = 0
            m.begin_turn()
            self.assertEqual(stock[water], 2 + level)
        g.draw_technology()
        self.click(g.building_tab.center)
        stock[:] = self.world["mineral_amounts"]({"钢": 1, "混凝土": 10})
        self.assertTrue(m.build(1, [a, b], "运河"))
        self.assertFalse(m.lands[a].has_canal)
        g.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-16))
        self.click(g.building_names[self.world["BUILDINGS"].index("运河")].center)
        self.click(g.panel_confirm.center)
        with patch.object(g, "land_at", return_value=a):
            self.click(self.world["MAP_VIEW"].center)
        self.click(g.confirm_button.center)
        self.assertTrue(m.lands[a].has_canal)
        self.assertNotIn(a, m.rivers)
        self.assertFalse(any(stock))
        stock[:] = [2 * n for n in self.world["BUILDING_COSTS"]["水厂"]]
        self.assertIsNone(m.build(1, a, "水厂"))
        self.assertTrue(m.build(1, b, "水厂"))
        m.research[1] = 7.4
        self.assertIsNone(m.research_next(1, "水厂"))
        m.research[1] = 9.4
        m.building_counts["工厂"][1] = 11
        self.assertIn("还缺", m.research_next(1, "水厂"))
        self.assertEqual(m.research[1], 9.4)
        self.assertIsNone(m.build(1, b, "水厂"))
        self.assertIsNone(m.research_next(1, "水厂"))
        self.assertEqual(m.research[1], 0)
        self.assertEqual(m.water_output(1), 5)
        for i in (a, b, shore):
            m.lands[i].service_age = 1000000
        m.round = 4
        m.begin_turn()
        self.assertEqual(m.reserves[1], 300000)
        self.assertEqual(stock[water], 15)
        m.lands[c].owner = 1
        m.lands[c].service_age = 1000000
        m.round += 1
        m.begin_turn()
        self.assertEqual(m.reserves[1], 650000)
        m.round += 1
        m.begin_turn()
        self.assertEqual(m.reserves[1], m.service_limit(1))

    def test_water_plants_require_coast_or_river_and_follow_capture(self):
        self.start_match()
        g = self.game
        m = g.match
        rivers, coast = m.hydrology
        shore = next(iter(coast))
        river = next(i for i in rivers if i not in coast)
        inland = next(i for i in range(len(m.lands)) if i not in coast and i not in rivers)
        for i in (shore, river, inland):
            m.lands[i].owner = 1
        cost = self.world["BUILDING_COSTS"]["水厂"]
        stock = m.mineral_totals[1]
        stock[:] = [2 * n for n in cost]
        before = stock.copy()
        self.assertTrue(m.build(1, None, "水厂"))
        self.assertIn("沿海", m.build(1, [shore, inland], "水厂"))
        self.assertEqual(stock, before)
        self.assertEqual(m.water_capacity(1), 0)
        g.started = True
        self.click(g.technology_button.center)
        g.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-3))
        self.click(g.building_names[self.world["BUILDINGS"].index("水厂")].center)
        self.click(g.panel_confirm.center)
        self.assertEqual(g.placing, "水厂")
        g.draw_map()
        with patch.object(g, "land_at", side_effect=[inland, shore, river]):
            for _ in range(3):
                self.click(self.world["MAP_VIEW"].center)
        self.assertEqual(g.marked, {shore, river})
        self.click(g.confirm_button.center)
        self.assertFalse(any(stock))
        self.assertEqual(m.water_capacity(1), 100)
        self.assertTrue(m.build(1, shore, "水厂"))
        m.side = 2
        m.capture(m.lands[river])
        self.assertEqual((m.water_capacity(1), m.water_capacity(2)), (50, 50))
        m.begin_turn()
        self.assertEqual(m.mineral_totals[2][self.world["MINERAL_INDEX"]["水"]], 2)

    def test_smelting_and_shared_water_capacity(self):
        self.start_match()
        match = self.game.match
        player = self.world["PLAYER"]
        index = self.world["MINERAL_INDEX"]
        stock = match.mineral_totals[player]
        match.power_plants[player] = 3
        stock[:] = [100] * len(stock)
        self.assertIsNone(match.build(player, None, "冶炼厂", 3))
        for land in match.lands[:2]:
            land.owner = player
        self.assertIsNone(match.build(player, [0, 1], "水厂"))
        self.assertEqual(stock[index["钢"]], 96)
        stock[:] = [0] * len(stock)
        stock[index["铁"]] = 2
        match.begin_turn()
        self.assertEqual((stock[0], stock[index["钢"]], stock[index["水"]]), (0, 2, 4))
        stock[index["水"]] = 99
        match.begin_turn()
        match.begin_turn()
        self.assertEqual([stock[index["钢"]], stock[index["水"]]], [2, 100])
        stock[index["水"]] -= 3
        match.begin_turn()
        self.assertEqual(stock[index["水"]], 100)
        stock[0] = 10
        match.begin_turn()
        self.assertEqual((stock[0], stock[index["钢"]], stock[index["水"]]), (7, 5, 100))

    def test_territories_can_share_curved_borders_with_more_than_four_neighbors(self):
        self.start_match()
        match = self.game.match
        borders = defaultdict(list)
        for index, land in enumerate(match.lands):
            points = land.polygon
            self.assertTrue(self.world["contains"](points, land.center), index)
            for a, b in zip(points, points[1:] + points[:1]):
                borders[tuple(sorted((a, b)))].append(index)

        neighbors = [set() for _ in match.lands]
        for owners in borders.values():
            self.assertLessEqual(len(owners), 2)
            if len(owners) == 2:
                a, b = owners
                neighbors[a].add(b)
                neighbors[b].add(a)
        self.assertGreater(max(map(len, neighbors)), 4)
        for a, b in match.crossings:
            neighbors[a].add(b)
            neighbors[b].add(a)
        for index, land in enumerate(match.lands):
            self.assertEqual(land.neighbors, neighbors[index], index)

    def test_dragging_minimap_moves_camera_and_map_clicks_follow_it(self):
        self.start_match()
        game = self.game
        start = game.minimap_viewport().center
        initial_camera = game.camera.copy()
        self.click(start)
        self.assertEqual(game.camera, initial_camera)
        self.assertIsNone(game.selected)

        destination = game.minimap_rect.bottomright
        game.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=destination, buttons=(1, 0, 0)))
        self.assertEqual(game.camera.bottomright, game.match.bounds.bottomright)
        self.assertEqual(game.minimap_viewport().bottomright, game.minimap_rect.bottomright)
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=destination))
        self.assertIsNone(game.minimap_drag)

        view = self.world["MAP_VIEW"]
        for index, land in enumerate(game.match.lands):
            if initial_camera.collidepoint(land.center) or not game.camera.collidepoint(land.center):
                continue
            x, y = land.center
            click = (x - game.camera.left + view.left, y - game.camera.top + view.top)
            if not game.minimap_rect.inflate(8, 8).collidepoint(click):
                break
        else:
            self.fail("No newly visible territory can be clicked")
        self.click(click)
        self.assertEqual(game.selected, index)
        game.draw_map()
        self.assertEqual(game.screen.get_at(game.minimap_viewport().topleft)[:3],
                         self.world["VIEWPORT_PURPLE"])

    def test_minimap_drag_uses_final_position_and_stops_on_focus_loss(self):
        self.start_match()
        game = self.game
        self.click(game.minimap_viewport().center)
        point = game.minimap_rect.bottomright
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=point))
        self.assertEqual(game.camera.bottomright, game.match.bounds.bottomright)

        self.click(game.minimap_viewport().center)
        game.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        game.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=game.minimap_rect.topleft,
                                           buttons=(1, 0, 0)))
        self.assertEqual(game.camera.bottomright, game.match.bounds.bottomright)

    def press(self, key, mod=0):
        self.game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod))

    def test_map_shortcuts_and_keyboard_pan(self):
        self.start_match()
        g = self.game
        for key, mode in zip((pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_1),
                             ("地形", "盛行风", "人口", "行政")):
            self.press(key)
            self.assertEqual(g.map_mode, mode)
        self.press(pygame.K_EQUALS)
        x = g.camera.x
        self.press(pygame.K_d)
        self.assertGreater(g.camera.x, x)
        x = g.camera.x
        g.pan_keyboard(g.pan_at + 1)
        self.assertGreater(g.camera.x, x)
        g.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertFalse(g.pan_keys)
        self.assertIsNone(g.pan_at)
        self.press(pygame.K_F1)
        g.present_scene()
        self.assertIsNotNone(g.paused_at)
        self.press(pygame.K_2)
        self.assertEqual(g.map_mode, "行政")
        self.press(pygame.K_SPACE)
        self.assertIsNone(g.paused_at)
        self.press(pygame.K_t)
        self.assertTrue(g.technology_open)
        self.press(pygame.K_ESCAPE)
        self.press(pygame.K_c)
        self.assertFalse(g.climate_open)
        self.press(pygame.K_5)
        self.assertTrue(g.climate_open)

    def test_command_shortcuts_and_no_player_gather(self):
        self.start_match()
        g = self.game
        g.selected = 0
        self.press(pygame.K_RETURN)
        self.assertTrue(g.started)
        g.selected = 0
        with patch.object(g.match, "gather") as gather:
            self.press(pygame.K_g)
            self.click((1400, 1040))
            gather.assert_not_called()
        self.assertFalse(hasattr(g, "gather_button"))
        self.press(pygame.K_f)
        self.assertEqual(g.split_target, -1)
        g.split_target = next(iter(g.match.lands[0].neighbors))
        self.press(pygame.K_2)
        self.assertEqual(g.map_mode, "行政")
        g.close_split()
        self.press(pygame.K_j)
        self.assertTrue(g.joint_mode)
        self.press(pygame.K_RETURN)
        self.assertEqual(g.match.side, 1)
        self.press(pygame.K_RETURN, pygame.KMOD_SHIFT)
        self.assertNotEqual(g.match.side, 1)

    def test_spectator_shortcuts(self):
        g = self.game
        g.spectating = True
        self.start_match()
        self.press(pygame.K_v)
        self.assertEqual(g.watch_speed, 2)
        self.press(pygame.K_t)
        self.assertTrue(g.technology_open)

    def test_right_drag_tracks_zoom_and_release_without_selecting(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        g.zoom_map(view.center, 5)
        g.present_frame(0)
        before = g.camera.copy()
        x, y = view.center
        g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=(x, y)))
        g.handle_event(pygame.event.Event(pygame.MOUSEMOTION, buttons=(0, 0, 1), pos=(x-90, y-45)))
        self.assertEqual(g.camera.x, before.x + round(90 * before.w / view.w))
        g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=3, pos=(x-180, y-90)))
        self.assertEqual(g.camera.y, before.y + round(90 * before.h / view.h))
        self.assertIsNone(g.map_drag)
        self.assertIsNone(g.selected)
        with patch.object(g, "draw_map", side_effect=AssertionError("unexpected full redraw")):
            g.present_frame(10)
        g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_0))
        self.assertEqual(g.camera.size, view.size)
        self.assertTrue(g.match.bounds.contains(g.camera))

    def test_drag_stops_on_focus_loss_and_pause(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        press = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=view.center)
        g.handle_event(press)
        self.assertIsNotNone(g.map_drag)
        g.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertIsNone(g.map_drag)
        g.handle_event(press)
        g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertIsNone(g.map_drag)
        g.handle_event(press)
        self.assertIsNone(g.map_drag)
        self.assertIsNotNone(g.paused_at)

    def test_wheel_zoom_keeps_the_cursor_on_its_territory_and_resizes_minimap_viewport(self):
        self.start_match()
        game = self.game
        view = self.world["MAP_VIEW"]
        original = game.camera.copy()
        original_minimap_view = game.minimap_viewport()
        x, y = game.match.lands[0].center
        point = x - original.left + view.left, y - original.top + view.top
        game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1, pos=point))

        self.assertLess(game.camera.width, original.width)
        self.assertLess(game.minimap_viewport().width, original_minimap_view.width)
        self.click(point)
        self.assertEqual(game.selected, 0)
        with patch.object(pygame.transform, "smoothscale", side_effect=AssertionError("Zoom-in must draw at display resolution")):
            game.draw_map()
        self.assertEqual(game.screen.get_at(game.minimap_viewport().topleft)[:3],
                         self.world["VIEWPORT_PURPLE"])

        game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1, pos=point))
        self.assertEqual(game.camera.size, original.size)
        self.assertEqual(game.minimap_viewport().size, original_minimap_view.size)

    def test_zoom_and_minimap_drag_keep_camera_inside_the_map(self):
        self.start_match()
        game = self.game
        view = self.world["MAP_VIEW"]
        game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=100, pos=view.center))
        zoomed = game.camera.size
        self.click(game.minimap_viewport().center)
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=game.minimap_rect.bottomright))
        self.assertEqual(game.camera.size, zoomed)
        self.assertEqual(game.camera.bottomright, game.match.bounds.bottomright)
        self.assertEqual(game.minimap_viewport().bottomright, game.minimap_rect.bottomright)

        game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-100, pos=view.center))
        self.assertGreater(game.camera.width, view.width)
        self.assertTrue(game.match.bounds.contains(game.camera))
        self.assertTrue(game.minimap_rect.contains(game.minimap_viewport()))
        game.draw_map()

    def test_capture_front_follows_attack_direction(self):
        remaining = self.world["remaining_land"]
        square = [(0, 0), (100, 0), (100, 100), (0, 100)]
        for origins, bounds in [([(-50, 50)], (25, 100)), ([(150, 50)], (0, 75)),
                                ([(-50, 50), (150, 50)], (25, 75))]:
            points = remaining(square, (50, 50), origins, 0.25)
            xs = [x for x, y in points]
            self.assertEqual((min(xs), max(xs)), bounds)

    def test_simultaneous_captures_finish_together(self):
        self.start_match()
        game = self.game
        match = game.match
        source = next(i for i, land in enumerate(match.lands) if len(land.neighbors) >= 2)
        land = match.lands[source]
        land.owner, land.ready, land.troops = 1, 2, 2
        targets = list(land.neighbors)[:2]
        for target in targets:
            self.assertEqual(match.move(source, target, 1), "")
        with patch.object(pygame.time, "get_ticks", return_value=1000) as ticks:
            game.draw_map()
            cached = game.map_cache
            ticks.return_value = 1210
            game.draw_map()
            self.assertIs(game.map_cache, cached)
            self.assertEqual(set(game.unclaimed), set(targets))
            ticks.return_value = 1420
            game.draw_map()
            self.assertFalse(match.advances)
            self.assertFalse(game.unclaimed)

    def test_population_ceiling_and_service_age(self):
        m = self.world["Match"]()
        for land in m.lands:
            land.population = land.capacity
            land.minors = land.population // 4
            land.service_age = land.population // 3
        m.lands[0].has_water_plant = True
        self.assertEqual(m.lands[0].population_limit, m.lands[0].capacity * 6 // 5)
        for _ in range(12):
            total = m.population_total()
            m.update_population()
            self.assertEqual(m.population_total(), total + sum(l.births-l.deaths for l in m.lands))
            self.assertTrue(all(0 <= l.service_age <= l.population <= l.population_limit for l in m.lands))
            self.assertTrue(all(l.minors + l.service_age <= l.population for l in m.lands))

    def test_conscription_limit_and_demobilization(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        g.selected = 0
        land = m.lands[0]
        self.assertLessEqual(land.troops, land.service_age // 5)
        land.population, land.service_age = 3000, 1004
        land.ready = land.troops = 60
        self.assertEqual(m.service_limit(1), 200)
        self.assertTrue(m.recruit(1, 141))
        self.assertTrue(m.recruit(2, 1))
        self.click(g.technology_button.center)
        self.click(g.troops_tab.center)
        g.technology_quantity = "140"
        self.click(g.recruit_button.center)
        self.assertEqual(m.reserves[1], 140)
        self.assertTrue(m.recruit(1, 1))
        g.technology_quantity = "90"
        self.click(g.deploy_button.center)
        self.assertEqual((land.troops, m.reserves[1], m.recruitable(1)), (150, 50, 0))
        self.assertEqual(land.population, 3000)
        land.service_age = 800
        m.enforce_service_limit(1)
        self.assertEqual((land.troops, m.reserves[1]), (150, 10))
        land.service_age = 505
        m.enforce_service_limit(1)
        self.assertEqual((land.troops, land.ready, m.reserves[1]), (101, 101, 0))
        m.round = 4
        m.begin_turn()
        self.assertEqual(m.reserves[1], 0)

    def test_map_markers_fit_irregular_territories(self):
        self.start_match()
        for land in self.game.match.lands:
            x, y, side = self.world["map_label_box"](land.polygon, land.center)
            region = pygame.Rect(0, 0, side, side)
            region.center = x, y
            polygon = [(px - region.x, py - region.y) for px, py in land.polygon]
            surface = pygame.Surface(region.size, pygame.SRCALPHA)
            pygame.draw.polygon(surface, "white", polygon)
            self.assertEqual(pygame.mask.from_surface(surface).count(), side * side)
            for count in (5, 10):
                width = round(36 * side * 4 / 38)
                height = round(13 * side * 4 / 38)
                rows, size = self.world["mineral_grid"](count, width, height, 4)
                self.assertLessEqual(size[0], width)
                self.assertLessEqual(size[1], height)
                self.assertLess(rows, count)

    def test_dense_map_rows_stay_inside_tile(self):
        sites = [*self.world["SITE_FLAGS"], "电厂"]
        for scale in (1, 1.5, 3):
            canvas = pygame.Surface((240, 240), pygame.SRCALPHA)
            self.game.draw_troop_count(canvas, 987654321, (120, 120), (10, 20, 30), scale)
            bounds = canvas.get_bounding_rect()
            self.assertLessEqual(bounds.width, round(34 * scale))
            self.assertLessEqual(bounds.bottom, 120 + round(7 * scale))
            canvas.fill((0, 0, 0, 0))
            self.world["draw_site_row"](canvas, sites, (120, 120), scale)
            bounds = canvas.get_bounding_rect()
            self.assertLessEqual(bounds.width, round(36 * scale))
            self.assertGreaterEqual(bounds.top, 120 - round(4 * scale))
            self.assertLessEqual(bounds.bottom, 120 + round(5 * scale))

    def test_population_labels_use_exact_counts_at_every_zoom(self):
        self.start_match()
        g = self.game
        self.click(g.map_modes["人口"].center)
        g.draw_map()
        view = self.world["MAP_VIEW"]
        digits = self.world["population_digits"]
        for step in range(self.world["MIN_ZOOM_STEP"], self.world["MAX_ZOOM_STEP"] + 1):
            g.zoom_map(view.center, step - g.zoom_step)
            visible = [land for land in g.match.lands if g.camera.collidepoint(land.center)]
            rects = []

            def check(font, count, color, width):
                land = visible[len(rects)]
                self.assertEqual(count, land.population)
                image = digits(font, count, color, width)
                x, y = land.center
                rect = image.get_rect(center=(round((x-g.camera.x)*view.w/g.camera.w),
                                              round((y-g.camera.y)*view.h/g.camera.h)))
                self.assertEqual(rect.collidelist(rects), -1)
                rects.append(rect)
                return image

            with patch.dict(g.draw_population_labels.__globals__, population_digits=check):
                g.draw_population_labels()
            self.assertEqual(len(rects), len(visible))

    def test_population_balance_once_per_month_and_map(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        before = [l.population for l in m.lands]
        self.assertTrue(all(n > 0 for n in before))
        m.end_turn()
        self.assertEqual([l.population for l in m.lands], before)
        m.end_turn()
        self.assertEqual(m.month, 2)
        self.assertEqual(sum(l.migration for l in m.lands), 0)
        self.assertTrue(any(l.migration for l in m.lands))
        self.assertEqual(m.population_total(), sum(before) + sum(l.births-l.deaths for l in m.lands))
        for i, land in enumerate(m.lands):
            self.assertEqual(land.population, before[i]+land.births-land.deaths+land.migration)
        for a, b in m.crossings:
            self.assertNotIn(b, m.migration_links[a])
        self.click(g.map_modes["人口"].center)
        g.hover_land = 0
        g.draw_map()
        self.assertEqual(g.map_mode, "人口")
        self.assertEqual(g.terrain_surface.get_at(g.terrain_point(m.lands[0].center))[:3],
                         self.world["population_color"](m.lands[0].population))
        g.zoom_map(self.world["MAP_VIEW"].center, 4)
        g.draw_map()

    def test_population_geography_capture_and_radiation(self):
        m = self.world["Match"]()
        m.start(0)
        land = next(l for l in m.lands if l.owner == 2)
        capacity = self.world["settlement_capacity"]
        inland = capacity(land, 30, 700, False, False)
        self.assertGreater(capacity(land, 30, 700, True, False), inland)
        self.assertLess(capacity(land, 75, 700, False, False), inland)
        original = m.population_total()
        residents = land.population
        m.capture(land)
        self.assertEqual(m.population_total(), original)
        self.assertEqual(m.population_total(1), residents + m.lands[0].population)
        self.assertEqual(m.population_total(2), 0)
        self.assertGreater(land.unrest_until, m.round)
        m.lands[0].has_reactor = True
        m.force_run[1] = True
        m.run_reactors()
        for _ in range(3):
            m.update_population()
            self.assertTrue(all(m.lands[i].population == 0 for i in m.lands[0].neighbors))
            m.round += 1

    def test_rivers_reach_coast_without_sea_routes_or_cycles(self):
        self.start_match()
        g = self.game
        m = g.match
        order, receivers, borders, shores = self.world["drainage"](m.lands)
        self.assertEqual(len(order), len(m.lands))
        self.assertTrue(m.rivers)
        sea_routes = {frozenset(pair) for pair in m.crossings}
        for index, river in m.rivers.items():
            self.assertEqual(len(river.flow), 12)
            self.assertGreaterEqual(min(river.flow), 0)
            self.assertEqual(river.downstream, receivers[index])
            j = river.downstream
            if j is None:
                self.assertIn(index, shores)
                self.assertTrue(any(math.dist(a, river.path[-1]) + math.dist(b, river.path[-1])
                                    <= math.dist(a, b) + 1e-6 for a, b in shores[index]))
            else:
                self.assertIn(j, borders[index])
                self.assertNotIn(frozenset((index, j)), sea_routes)
                downstream = m.rivers[j]
                self.assertEqual(river.path[-1], downstream.path[0])
                self.assertGreater(downstream.catchment, river.catchment)
                self.assertTrue(all(x <= y for x, y in zip(river.flow, downstream.flow)))
        self.click(g.map_modes["地形"].center)
        g.draw_map()
        self.press(pygame.K_m)
        self.assertFalse(hasattr(g, "mineral_toggle"))
        g.draw_map()
        cache = g.map_cache
        m.round += 1
        g.draw_map()
        self.assertIsNot(g.map_cache, cache)
        self.assertIsNone(g.selected)

    def test_seasonal_monsoons_and_rain_shadow(self):
        climate = self.world["monthly_climate"]
        sea = pygame.Vector2(1, 0)
        for lat, summer, winter in ((22, 7, 1), (-22, 1, 7)):
            wet = climate({(0, 0): 50}, (0, 0), lat, summer, sea)
            dry = climate({(0, 0): 50}, (0, 0), lat, winter, sea)
            self.assertEqual((wet.wind.belt, dry.wind.belt), ("夏季风", "冬季风"))
            self.assertLess(wet.wind.dx, 0)
            self.assertGreater(dry.wind.dx, 0)
            self.assertGreater(wet.rain, dry.rain)
        flat = {(0, 0): 100, (-1, 0): 100}
        blocked = {(0, 0): 100, (-1, 0): 2400}
        plain = climate(flat, (0, 0), 45, 4, pygame.Vector2())
        shadow = climate(blocked, (0, 0), 45, 4, pygame.Vector2())
        self.assertEqual(shadow.slope, "背风雨影区")
        self.assertLess(shadow.rain, plain.rain)

    def test_climate_page_preserves_map_and_turn(self):
        self.start_match()
        g = self.game
        g.match.start(0)
        g.started = True
        g.selected = 0
        self.click(g.map_modes["地形"].center)
        camera = g.camera.copy()
        self.click(g.climate_button.center)
        self.assertTrue(g.climate_open)
        g.present_scene()
        self.assertEqual(g.climate_index, 0)
        self.click(g.climate_months[6].center)
        self.click(g.climate_centers[5])
        g.present_scene()
        self.assertEqual((g.climate_month, g.climate_index), (7, 5))
        self.click(g.climate_centers[8])
        with patch.dict(g.draw_climate.__globals__, draw_rivers=lambda *args: self.fail("redrew rivers")):
            g.present_scene()
        cached = pygame.image.tostring(g.screen, "RGB")
        g.climate_layers.clear()
        g.present_scene()
        self.assertTrue(cached == pygame.image.tostring(g.screen, "RGB"))
        data = g.match.climate_normals()
        self.assertEqual(len(data), 1000)
        self.assertTrue(all(len(row) == 12 and min(v.rain for v in row) >= 0 for row in data))
        self.click(g.climate_today.center)
        g.present_scene()
        self.assertEqual(g.climate_month, 1)
        self.click(g.technology_back_button.center)
        self.assertEqual((g.selected, g.map_mode, g.match.round, g.camera), (0, "地形", 1, camera))
        self.assertFalse(g.climate_open)
        self.click(g.climate_button.center)
        with patch.dict(g.draw_climate.__globals__, draw_rivers=lambda *args: self.fail("redrew cached month")):
            g.present_scene()
        g.return_to_menu()
        self.assertFalse(g.climate_layers)
        self.assertFalse(g.map_bases)

    def test_world_calendar_and_wind_belts(self):
        m = self.world["Match"]()
        m.start(0)
        self.assertEqual((m.year, m.month), (1, 1))
        m.end_turn()
        self.assertEqual((m.year, m.month), (1, 1))
        for _ in range(23):
            m.end_turn()
        self.assertEqual((m.round, m.year, m.month), (13, 2, 1))
        wind = self.world["prevailing_wind"]
        for lat, vector in ((75, (-2, 1)), (45, (2, -1)), (15, (-2, 1)),
                            (-15, (-2, -1)), (-45, (2, 1)), (-75, (-2, -1))):
            w = wind(lat, 4)
            self.assertEqual((w.dx, w.dy), vector)
        self.assertEqual(wind(0, 4).dx, 0)
        self.assertEqual(wind(5, 7).dx, 0)
        self.assertEqual(wind(-5, 1).dx, 0)
        self.assertNotEqual(wind(30, 1).belt, wind(30, 7).belt)

    def test_wind_layer_switch_and_month_refresh(self):
        self.start_match()
        g = self.game
        g.draw_map()
        original = g.map_cache
        self.click(g.map_modes["盛行风"].center)
        g.draw_map()
        self.assertEqual(g.map_mode, "盛行风")
        self.assertIsNot(original, g.map_cache)
        previous = g.map_cache
        g.match.round += 1
        g.draw_map()
        self.assertIsNot(previous, g.map_cache)
        self.click(g.map_modes["行政"].center)
        self.assertEqual(g.map_mode, "行政")
        g.draw_map()
        self.assertEqual(g.terrain_surface.get_at(g.terrain_point(g.match.lands[0].center))[:3], self.world["WHITE"])
        self.assertIsNone(g.selected)

    def test_terrain_has_no_minerals_in_play_or_watch(self):
        self.start_match()
        g = self.game
        g.map_mode = "地形"
        index = next(i for i, land in enumerate(g.match.lands) if land.minerals)
        with patch.dict(g.draw_map.__globals__, mineral_cluster=lambda *a: self.fail("矿物图标")):
            for watch in (False, True):
                g.spectating = watch
                g.map_cache_key = None
                g.hover_land = index
                with patch.object(g, "label", wraps=g.label) as label:
                    g.draw_map()
                    self.assertFalse(any("矿物" in c.args[0] for c in label.call_args_list))

    def test_elevation_bands_follow_coast_and_survive_capture(self):
        self.start_match()
        g = self.game
        m = g.match
        self.assertEqual(g.map_mode, "行政")
        self.click(g.map_modes["地形"].center)
        self.assertEqual(g.map_mode, "地形")
        peaks = [land for land in m.lands if land.elevation >= 3000]
        self.assertTrue(peaks)
        self.assertTrue(all(m.lands[i].elevation < 200 for route in m.crossings for i in route))
        self.assertEqual({self.world["elevation_band"](land.elevation) for land in m.lands},
                         set(range(len(self.world["ELEVATION_BANDS"]))))
        self.assertEqual(self.world["elevation_color"](3000), (224, 210, 244))
        self.assertNotEqual(self.world["elevation_color"](2999), self.world["elevation_color"](3000))
        peak = peaks[0]
        g.refresh_map_surfaces()
        position = g.terrain_point(peak.center)
        self.assertEqual(g.terrain_surface.get_at(position)[:3], self.world["elevation_color"](peak.elevation))
        height = peak.elevation
        for point in peak.polygon:
            interior = tuple(round((a + b) / 2) for a, b in zip(peak.center, point))
            self.assertEqual(g.terrain_surface.get_at(g.terrain_point(interior))[:3], (224, 210, 244))
        m.capture(peak)
        g.refresh_map_surfaces()
        self.assertEqual(peak.elevation, height)
        self.assertEqual(g.terrain_surface.get_at(position)[:3], self.world["relief_color"](5, 1))

    def test_map_surfaces_are_reused_while_panning_and_update_after_capture(self):
        self.start_match()
        game = self.game
        game.draw_map()
        owners = game.map_owners
        game.set_camera(game.match.bounds.bottomright)
        game.draw_map()
        self.assertIs(game.map_owners, owners)

        land = game.match.lands[-1]
        game.match.capture(land)
        game.draw_map()
        color, fill = self.world["FACTION_COLORS"][0]
        self.assertEqual(game.terrain_surface.get_at(game.terrain_point(land.center))[:3], fill)
        self.assertEqual(game.minimap_surface.get_at(game.minimap_local_point(land.center))[:3], color)

    def test_can_replace_a_full_nickname_with_chinese_input_and_save_it(self):
        game = self.game
        game.nickname = game.saved_nickname = "ABCDEFGHIJKL"
        self.click(game.nickname_box.center)
        self.assertTrue(game.nickname_selected)
        game.handle_event(pygame.event.Event(pygame.TEXTEDITING, text="xin"))
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        self.assertTrue(game.editing)
        game.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="新昵称"))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nickname.txt"
            with patch.dict(game.save_nickname.__globals__, {"NICKNAME_FILE": path}):
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
                self.assertEqual(game.load_nickname(), "新昵称")
        self.assertFalse(game.editing)

    def test_nickname_select_all_and_escape_restore_saved_name(self):
        game = self.game
        saved = game.saved_nickname
        self.click(game.nickname_box.center)
        game.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="test"))
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=pygame.KMOD_GUI))
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_BACKSPACE))
        self.assertEqual(game.nickname, "")
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertEqual(game.nickname, saved)
        self.assertFalse(game.editing)

    def test_nickname_events_update_only_the_input_area(self):
        game = self.game
        game.present_scene()
        self.click(game.nickname_box.center)
        game.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="新昵称"))
        # Test nickname invalidation between two scheduled radar frames.
        with patch.object(pygame.time, "get_ticks", return_value=game.radar_at - 1), \
                patch.object(pygame.display, "update", wraps=pygame.display.update) as update:
            game.present_updates()
        update.assert_called_once_with([game.nickname_area])
        self.assertFalse(game.scene_dirty)

    def test_one_start_click_saves_nickname_and_opens_match(self):
        game = self.game
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nickname.txt"
            with patch.dict(game.save_nickname.__globals__, {"NICKNAME_FILE": path}):
                self.click(game.nickname_box.center)
                game.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="新昵称"))
                self.start_match()
                self.assertEqual(game.load_nickname(), "新昵称")
        self.assertFalse(game.editing)
        self.assertIsNotNone(game.match)

    def test_ending_paused_match_returns_to_menu_and_allows_new_match(self):
        self.start_match()
        game = self.game
        old_match = game.match
        old_match.start(0)
        game.started = True
        self.click(game.cancel_button.center)
        self.assertIsNotNone(game.enemy_at)
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertIsNotNone(game.paused_at)

        self.click(game.exit_button.center)
        self.assertTrue(game.running)
        self.assertIsNone(game.match)
        self.assertIsNone(game.paused_at)
        self.assertIsNone(game.enemy_at)
        self.assertFalse(game.result)
        game.advance_enemy(pygame.time.get_ticks() + 1000)

        self.start_match()
        self.assertIsNot(game.match, old_match)
        self.assertFalse(game.started)
        self.assertIsNone(game.selected)

    def test_map_end_game_button_returns_to_menu_during_enemy_turn(self):
        self.start_match()
        game = self.game
        game.match.start(0)
        game.started = True
        self.click(game.cancel_button.center)
        self.assertIsNotNone(game.enemy_at)

        game.draw_map()
        self.click(game.end_match_button.center)
        self.assertTrue(game.running)
        self.assertIsNone(game.match)
        self.assertIsNone(game.enemy_at)
        self.assertTrue(game.scene_dirty)
        game.present_scene()
        self.start_match()
        self.assertIsNotNone(game.match)
        self.assertFalse(game.started)

    def test_only_mines_produce_and_powered_sites_increase_output(self):
        self.start_match()
        match = self.game.match
        match.start(0)
        land = match.lands[0]
        stock = match.mineral_totals[1]
        self.assertFalse(any(stock))
        land.has_mining_site = True
        match.power_plants[1] = 1
        match.begin_turn()
        self.assertFalse(any(stock))
        self.assertIsNone(match.build(1, 0, "矿井"))
        self.assertFalse(any(stock))
        self.assertIsNotNone(match.build(1, 0, "矿井"))
        match.begin_turn()
        self.assertEqual(sum(stock), 2 * len(land.minerals))
        match.power_plants[1] = 0
        match.update_overload(1)
        match.round += 3
        match.begin_turn()
        self.assertEqual(sum(stock), 3 * len(land.minerals))
        self.assertEqual(match.reserves[1], min(50000, match.service_limit(1) - match.active_troops(1)))

    def test_site_selection_returns_to_buildings_and_cancels_safely(self):
        self.start_match()
        game = self.game
        game.match.start(0)
        game.started = True
        view = self.world["MAP_VIEW"]
        def point(i):
            x, y = game.match.lands[i].center
            return x - game.camera.x, y - game.camera.y + view.y
        self.click(game.technology_button.center)
        for row, flag in enumerate(("has_mine", "has_mining_site")):
            stock = game.match.mineral_totals[1]
            stock[:] = self.world["BUILDING_COSTS"][self.world["BUILDINGS"][row]]
            self.click(game.building_names[row].center)
            self.click(game.panel_confirm.center)
            self.assertFalse(game.technology_open)
            self.click(point(1))
            self.assertIsNotNone(game.placing)
            self.assertFalse(getattr(game.match.lands[1], flag))
            self.click(point(0))
            self.assertFalse(getattr(game.match.lands[0], flag))
            self.click(game.confirm_button.center)
            self.assertTrue(getattr(game.match.lands[0], flag))
            self.assertFalse(any(stock))
            self.assertTrue(game.technology_open)
            self.assertEqual(game.technology_section, "矿物与建筑")
            self.assertIsNone(game.placing)
        game.draw_map()
        self.click(game.building_names[0].center)
        self.click(game.panel_confirm.center)
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertTrue(game.technology_open)
        self.assertIsNone(game.placing)
        self.assertIsNone(game.paused_at)

    def test_barracks_panel_unlocks_troop_upgrade(self):
        self.start_match()
        game = self.game
        game.match.start(0)
        game.started = True
        game.match.mineral_totals[1][:] = self.world["BUILDING_COSTS"]["兵营"]
        self.click(game.technology_button.center)
        self.click(game.building_names[4].center)
        self.assertEqual(game.panel_building, "兵营")
        self.click(game.panel_confirm.center)
        self.assertIsNone(game.panel_building)
        self.assertEqual(game.match.building_count(1, "兵营"), 1)
        self.assertNotIn("兵力升级", game.match.unlocked_technologies(1))
        self.assertTrue(game.technology_open)

    def test_tree_node_details(self):
        self.start_match()
        g = self.game
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        g.draw_technology()
        self.assertFalse({"科技研究所", "兵营", "技术", "兵力升级"} & g.tree_nodes.keys())
        for name in g.tree_nodes:
            self.assertEqual(len(g.tree_info(name, 1)), 4)
        for name, expected in (("滤水法", "10 万"), ("科学配比", "77.1"), ("盾构机", "16")):
            pos = g.tree_nodes[name].center
            g.scene_dirty = False
            self.click(pos)
            g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
            self.assertTrue(g.scene_dirty)
            self.assertEqual(g.tree_detail, name)
            with patch.object(g, "label", wraps=g.label) as label:
                g.draw_technology()
            self.assertTrue(any(expected in str(c.args[0]) for c in label.call_args_list))
            g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
            self.assertIsNone(g.tree_detail)
            self.assertTrue(g.technology_open)

    def test_tree_sidebar_and_building_spacing(self):
        self.start_match()
        g = self.game
        self.click(g.technology_button.center)
        g.draw_technology()
        for i, rect in enumerate(g.building_names):
            self.assertFalse(rect.inflate(0, 8).collidelistall(g.building_names[:i]))
            self.assertEqual(rect.x, g.building_names[0].x)
            if i:
                self.assertGreater(rect.top, g.building_names[i-1].bottom)
        self.click(g.research_tab.center)
        view = self.world["TREE_VIEW"]
        self.assertFalse(view.colliderect(self.world["TREE_DETAILS"]))
        for button in g.tree_views:
            self.click(button.center)
            g.draw_technology()
            keys = list(self.world["TECH_BRANCHES"])
            for key in (keys[:5] if button == g.tree_views[0] else keys[5:]):
                for name in (key, *self.world["TECH_BRANCHES"][key]):
                    self.assertTrue(view.contains(g.tree_nodes[name]), name)
        pos = g.tree_nodes["原子碰撞"].center
        self.click(pos)
        g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
        g.draw_technology()
        self.assertEqual(g.tree_detail, "原子碰撞")

    def test_tree_drag_zoom_and_names_only(self):
        self.start_match()
        game = self.game
        self.click(game.technology_button.center)
        self.click(game.research_tab.center)
        camera = game.camera.copy()
        center = self.world["TREE_VIEW"].center
        self.click(center)
        end = center[0] + 70, center[1] - 35
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=end))
        self.assertEqual(game.tree_offset, pygame.Vector2(end))
        self.assertIsNone(game.tree_drag)
        for step in (1, 100, -100):
            game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, pos=end, y=step))
            self.assertEqual(game.tree_offset, pygame.Vector2(end))
            game.draw_technology()
        self.assertEqual(game.camera, camera)
        self.assertLess(game.tree_scale, 1)
        with patch.object(game, "draw_tree_detail"), patch.object(game, "label", wraps=game.label) as label:
            game.draw_research()
        names = {call.args[0] for call in label.call_args_list}
        branches = self.world["TECH_BRANCHES"]
        self.assertEqual(names, {"科技", *branches, *(n for group in branches.values() for n in group)})

    def test_bulk_sites_charge_only_after_valid_confirmation(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        m.lands[1].owner = 1
        cost = self.world["BUILDING_COSTS"]["采矿场"]
        stock = m.mineral_totals[1]
        stock[:] = cost
        self.click(g.technology_button.center)
        self.click(g.building_names[1].center)
        self.click(g.panel_confirm.center)
        for i in (0, 1, 0, 0):
            x, y = m.lands[i].center
            self.click((x - g.camera.x, y - g.camera.y + self.world["MAP_VIEW"].top))
        self.assertEqual(g.marked, {0, 1})
        g.draw_map()
        self.click(g.confirm_button.center)
        self.assertEqual(tuple(stock), cost)
        self.assertFalse(any(l.has_mining_site for l in m.lands))
        stock[:] = [2 * n for n in cost]
        self.click(g.confirm_button.center)
        self.assertFalse(any(stock))
        self.assertTrue(all(l.has_mining_site for l in m.lands[:2]))
        self.assertFalse(g.marked)

    def test_shift_attack_only_moves_marked_sources(self):
        self.start_match()
        g = self.game
        g.started = True
        lands = g.match.lands
        target = next(i for i, l in enumerate(lands) if len(l.neighbors) >= 3)
        lands[target].owner, lands[target].troops = 2, 9
        a, b, c = sorted(lands[target].neighbors)[:3]
        for i in (a, b, c):
            lands[i].owner = 1
            lands[i].ready = lands[i].troops = 5
        with patch.object(g, "land_at", side_effect=[a, b, c, c, target]):
            for mod in [pygame.KMOD_SHIFT] * 4 + [0]:
                g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                               pos=self.world["MAP_VIEW"].center, mod=mod))
        self.assertEqual([lands[i].troops for i in (a, b, c, target)], [0, 0, 5, 10])
        self.assertFalse(g.marked)
        self.assertFalse(g.joint_mode)

    def test_rich_adjacent_starts_and_fresh_maps(self):
        m = self.world["Match"](2)
        other = self.world["Match"]()
        self.assertNotEqual([l.polygon for l in m.lands], [l.polygon for l in other.lands])
        for land in m.lands:
            land.minerals = (0,)
        a = next(iter(m.lands[0].neighbors))
        b = next(i for i in m.lands[a].neighbors if i != 0)
        for i in (0, a, b):
            m.lands[i].minerals = tuple(range(10))
        m.start(0)
        self.assertEqual({m.lands[a].owner, m.lands[b].owner}, {2, 3})

    def test_start_select_and_move_on_map(self):
        self.start_match()
        game = self.game
        view = self.world["MAP_VIEW"]

        def point(index):
            x, y = game.match.lands[index].center
            return x - game.camera.x, y - game.camera.y + view.y

        self.click(point(0))
        self.click(game.confirm_button.center)
        self.assertTrue(game.started)
        self.click(point(0))
        self.assertEqual(game.selected, 0)
        target = next(i for i in game.match.lands[0].neighbors
                      if view.collidepoint(point(i)) and not game.match.lands[i].owner)
        initial = game.match.lands[0].troops
        self.assertGreater(initial, 0)
        self.click(point(target))
        self.assertEqual(game.match.lands[target].troops, initial)
        self.assertEqual(game.match.lands[0].troops, 0)
        self.assertIsNone(game.selected)

    def test_pan_cache_is_invalidated_by_buildings_troops_and_zoom(self):
        self.start_match()
        g = self.game
        g.match.start(0)
        g.started = True
        g.draw_map()
        original = g.map_cache
        g.set_camera(g.camera.move(10, 10).topleft)
        g.draw_map()
        self.assertIs(g.map_cache, original)
        for change in (lambda: g.match.build(1, 0, "矿井"),
                       lambda: setattr(g.match.lands[0], "troops", 50),
                       lambda: g.zoom_map(self.world["MAP_VIEW"].center, 1)):
            before = g.map_cache
            change()
            g.draw_map()
            self.assertIsNot(g.map_cache, before)

    def test_land_index_matches_polygon_scan_after_zoom(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        for step in (-2, 3, 9):
            g.zoom_map(view.center, step - g.zoom_step)
            for x in range(0, view.w, 113):
                for y in range(view.top, view.bottom, 91):
                    u, v = g.map_view_fraction((x, y))
                    point = g.camera.x + u * g.camera.w, g.camera.y + v * g.camera.h
                    expected = next((i for i, land in enumerate(g.match.lands)
                                     if land.bounds.collidepoint(point)
                                     and self.world["contains"](land.polygon, point)), None)
                    self.assertEqual(g.land_at((x, y)), expected)

    def test_minimap_overlay_reused_and_invalidated(self):
        self.start_match()
        g = self.game
        for mode in ("地形", "盛行风"):
            g.map_mode = mode
            g.draw_map()
            cached = g.minimap_overlay
            g.zoom_map(self.world["MAP_VIEW"].center, 1)
            g.draw_minimap()
            self.assertIs(g.minimap_overlay, cached)
            pixels = pygame.image.tostring(g.screen.subsurface(g.minimap_rect), "RGB")
            g.minimap_overlay = None
            g.draw_minimap()
            self.assertEqual(pixels, pygame.image.tostring(g.screen.subsurface(g.minimap_rect), "RGB"))
            g.match.round += 1
            g.draw_minimap()
            self.assertNotEqual(g.minimap_overlay[0][1], cached[0][1])

    def test_loading_fade_draws_map_once_and_releases_frame(self):
        self.start_match()
        g = self.game
        g.loading_progress = 100
        g.fade_start = g.loading_start + 2000
        with patch.object(g, "draw_map", wraps=g.draw_map) as draw:
            for elapsed in (0, 80, 160, 240):
                g.draw_loading(g.fade_start + elapsed)
            draw.assert_called_once()
        g.advance_loading(g.fade_start + 300)
        self.assertIsNone(g.loading_map)

    def test_return_to_menu_clears_pending_map_input(self):
        self.start_match()
        g = self.game
        g.map_mode = "人口"
        g.zoom_map(self.world["MAP_VIEW"].center, 1)
        g.hover_land = 0
        g.hover_dirty = True
        g.return_to_menu()
        self.assertIsNone(g.zoom_deadline)
        self.assertIsNone(g.hover_land)
        self.assertFalse(g.camera_dirty or g.hover_dirty or g.zoom_changed)

    def test_idle_menu_waits_for_input_until_next_radar_frame(self):
        g = self.game
        with patch.object(g, "start_background_music"), patch.object(g, "save_nickname"), \
                patch.object(pygame.event, "get", return_value=[]), \
                patch.object(pygame.event, "wait", return_value=pygame.event.Event(pygame.QUIT)) as wait, \
                patch.object(pygame.time, "get_ticks", return_value=1000), \
                patch.object(pygame.display, "flip") as flip:
            g.run()
            wait.assert_called_once_with(33)
            flip.assert_called_once()

    def test_administrative_labels_match_in_play_and_watch(self):
        self.start_match()
        g = self.game
        g.map_mode = "行政"
        g.match.start(0)
        g.refresh_map_surfaces()
        land = next(l for l in g.match.lands if l.owner)
        area = land.bounds.clip(g.match.bounds)
        base = g.terrain_surface.subsurface(area.move(-g.match.bounds.x, -g.match.bounds.y))
        frames = []
        for g.spectating in (False, True):
            rendered = g.render_map_area(area, area.size, 1, 1)
            frames.append(pygame.image.tostring(rendered, "RGB"))
        self.assertTrue(frames[0] != pygame.image.tostring(base, "RGB"))
        self.assertTrue(frames[0] == frames[1])

    def test_administrative_layers_do_not_overlap(self):
        for side in (20, 24, 38, 76):
            image = self.game.admin_label(side, 1, 123456, (0,), ("矿井", "电厂"), True)
            stroke = max(1, side // 38)
            inner = side - 2 * (stroke + 1)
            top = stroke + 1 + max(6, inner // 3)
            bottom = side - stroke - 1 - inner // 3
            mask = pygame.mask.from_surface(image, 0)
            for y in (top, bottom - 1):
                self.assertFalse(any(mask.get_at((x, y)) for x in range(stroke, side - stroke)))
            for start, end in ((0, stroke), (stroke + 1, top), (top + 1, bottom - 1),
                               (bottom, side - stroke - 1)):
                self.assertTrue(any(mask.get_at((x, y)) for y in range(start, end)
                                    for x in range(stroke, side - stroke)))

    def test_overview_partial_update_matches_full_rebuild(self):
        g = self.game
        g.spectating = True
        self.start_match()
        g.draw_map()
        home = next(l for l in g.match.lands if l.owner == 1)
        home.troops += 100000
        home.has_mine = True
        with patch.object(g, "render_map_area", wraps=g.render_map_area) as draw:
            g.draw_map()
            self.assertGreater(draw.call_count, 0)
            self.assertLess(draw.call_count, len(g.overview_tiles[2]))
        pixels = pygame.image.tostring(g.map_screen, "RGB")
        g.map_cache_key = g.overview_tiles = None
        g.draw_map()
        self.assertEqual(pixels, pygame.image.tostring(g.map_screen, "RGB"))

    def test_split_typing_only_updates_amount_box(self):
        self.start_match()
        g = self.game
        g.selected = g.match.start(0)
        g.started = True
        g.split_target = next(iter(g.match.lands[g.selected].neighbors))
        g.present_scene()
        g.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="123"))
        self.assertFalse(g.scene_dirty)
        with patch.object(pygame.display, "update") as update:
            g.present_updates()
            update.assert_called_once_with([g.amount_box])
        pixels = pygame.image.tostring(g.screen, "RGB")
        g.present_scene()
        self.assertEqual(pixels, pygame.image.tostring(g.screen, "RGB"))

    def test_technology_entry_and_tab_slides(self):
        self.start_match()
        g = self.game
        g.present_frame(0)

        def check_slide(button, direction):
            previous = g.display.copy()
            self.click(button.center)
            g.present_frame(pygame.time.get_ticks())
            self.assertEqual(g.tech_slide, direction)
            start = g.fade_start_ms
            g.present_frame(start + g.fade_duration // 2)
            expected = previous.copy()
            if direction == "up":
                expected.blit(g.screen, (0, 540))
                rect = expected.get_rect()
            else:
                rect = pygame.Rect(0, 202, 1920, 878)
                offset = -960 if direction == "left" else 960
                expected.blit(previous, (offset, 202), rect)
                expected.blit(g.screen, (-offset, 202), rect)
            self.assertTrue(pygame.image.tostring(expected.subsurface(rect), "RGB") ==
                            pygame.image.tostring(g.display.subsurface(rect), "RGB"))
            g.present_frame(start + g.fade_duration)
            self.assertTrue(pygame.image.tostring(g.display, "RGB") ==
                            pygame.image.tostring(g.screen, "RGB"))

        check_slide(g.technology_button, "up")
        for index in (1, 2, 3, 0):
            check_slide(g.technology_tabs[index][0], "right" if index == 0 else "left")

    def test_burst_preserves_click_order_and_skips_superseded_motion(self):
        g = self.game
        motions = [pygame.event.Event(pygame.MOUSEMOTION, pos=(i, 60), buttons=(0, 0, 0))
                   for i in range(1000)]
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=g.watch_button.center)
        with patch.object(g, "handle_event", wraps=g.handle_event) as handle:
            g.handle_pending_events(motions[:500] + [click] + motions[500:])
        self.assertEqual([call.args[0] for call in handle.call_args_list],
                         [motions[499], click, motions[-1]])
        self.assertTrue(g.spectating)

    def test_late_transition_recovery_finishes_on_target(self):
        g = self.game
        g.present_frame(0)
        self.click(g.watch_button.center)
        g.present_frame(0)
        start = g.fade_start_ms
        g.recover_late_transition(start + 20)
        self.assertEqual(start, g.fade_start_ms)
        g.recover_late_transition(start + 90)
        g.present_frame(start + 140)
        self.assertIsNone(g.fade_at)
        self.assertTrue(pygame.image.tostring(g.display, "RGB") ==
                        pygame.image.tostring(g.screen, "RGB"))

    def test_rapid_navigation_blends_from_visible_frame_and_finishes_exactly(self):
        self.start_match()
        g = self.game
        pixels = lambda: pygame.image.tostring(g.display, "RGB")
        with patch.object(pygame.time, "get_ticks", return_value=1000) as clock:
            g.present_frame(1000)
            original = pixels()
            self.click(g.technology_button.center)
            g.present_frame(1000)
            self.assertEqual(original, pixels())
            clock.return_value = 1095
            with patch.object(g, "draw_technology", side_effect=AssertionError("redrew static page")):
                g.present_frame(1095)
            halfway = pixels()
            self.assertNotEqual(original, halfway)
            self.assertNotEqual(halfway, pygame.image.tostring(g.screen, "RGB"))
            self.click(g.technology_tabs[1][0].center)
            g.present_frame(1095)
            self.assertEqual(halfway, pixels())
            target = pygame.image.tostring(g.screen, "RGB")
            g.present_frame(1400)
            self.assertEqual(target, pixels())
            self.assertIsNone(g.fade_at)
            self.assertIsNone(g.fade_from)
            self.assertIsNone(g.fade_start_ms)

    def test_climate_month_interrupts_fade_without_blank_frame(self):
        self.start_match()
        g = self.game
        with patch.object(pygame.time, "get_ticks", return_value=1000) as clock:
            g.present_frame(1000)
            self.click(g.climate_button.center)
            g.present_frame(1000)
            for month in (7, 12, 1):
                clock.return_value += 80
                g.present_frame(clock.return_value)
                previous = pygame.image.tostring(g.display, "RGB")
                self.click(g.climate_months[month - 1].center)
                g.present_frame(clock.return_value)
                self.assertTrue(previous == pygame.image.tostring(g.display, "RGB"))
                self.assertIsNotNone(g.fade_at)
            g.present_frame(clock.return_value + g.fade_duration)
            self.assertTrue(pygame.image.tostring(g.display, "RGB") ==
                            pygame.image.tostring(g.screen, "RGB"))

    def test_menu_selection_pause_and_all_map_modes_transition(self):
        g = self.game

        def check_transition():
            before = pygame.image.tostring(g.display, "RGB")
            g.present_frame(pygame.time.get_ticks())
            self.assertIsNotNone(g.fade_at)
            self.assertTrue(before == pygame.image.tostring(g.display, "RGB"))
            start = g.fade_start_ms
            target = pygame.image.tostring(g.screen, "RGB")
            g.present_frame(start + g.fade_duration // 2)
            middle = pygame.image.tostring(g.display, "RGB")
            self.assertTrue(middle != before and middle != target)
            g.present_frame(start + g.fade_duration)
            self.assertTrue(target == pygame.image.tostring(g.display, "RGB"))

        g.present_frame(0)
        for button in (g.watch_button, g.skirmish_button, g.more_enemies_button):
            self.click(button.center)
            check_transition()
        self.start_match()
        g.present_frame(pygame.time.get_ticks())
        for mode in ("人口", "盛行风", "地形", "行政"):
            self.click(g.map_modes[mode].center)
            check_transition()
        self.click(next((x, y) for y in range(200, 900, 50) for x in range(100, 1500, 50)
                        if g.land_at((x, y)) is not None))
        check_transition()
        for _ in range(2):
            g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
            check_transition()

    def test_repeated_zoom_reuses_frames_within_memory_budget(self):
        self.start_match()
        g = self.game
        center = self.world["MAP_VIEW"].center
        g.present_frame(0)
        for _ in range(6):
            g.zoom_map(center, 1)
            g.present_frame(0)
        with patch.object(g, "render_map_area", wraps=g.render_map_area) as render:
            for step in (-1, -1, -1, -1, -1, 1, 1, 1, 1, 1):
                g.zoom_map(center, step)
                g.present_frame(0)
                used = sum(frame.get_pitch() * frame.get_height()
                           for _, frame in g.zoom_cache.values())
                self.assertLessEqual(used, self.world["ZOOM_CACHE_BYTES"])
            render.assert_not_called()
        with patch.object(g, "draw_zoom_level", wraps=g.draw_zoom_level) as badge:
            g.set_camera((g.camera.x + 10, g.camera.y))
            g.present_frame(0)
            badge.assert_not_called()

    def test_zoom_cache_reuses_only_unchanged_frames(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        g.match.start(0)
        g.started = True
        g.zoom_map(view.center, 5)
        g.draw_map()
        original = g.map_cache
        for delta in (1, 1, -1, -1):
            g.zoom_map(view.center, delta)
            g.draw_map_terrain(camera_only=True)
        self.assertIs(g.map_cache, original)
        g.zoom_map(view.center, 1)
        g.draw_map_terrain(camera_only=True)
        g.match.lands[0].troops += 1
        g.draw_map()
        g.zoom_map(view.center, -1)
        g.draw_map_terrain(camera_only=True)
        self.assertIsNot(g.map_cache, original)

    def test_zoom_replaces_stale_window_and_capture_pixels(self):
        self.start_match()
        g = self.game
        g.present_frame(0)
        view = self.world["MAP_VIEW"]
        with patch("pygame.time.get_ticks", return_value=1000), \
                patch.object(pygame.display, "update", side_effect=AssertionError("partial swap")):
            for delta in (1.25, 2.5, 4.75, -2.5, 2.5):
                g.display.fill((255, 0, 255))
                g.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, pos=view.center,
                                                 y=int(delta), precise_y=delta))
                g.present_frame(1000)
                self.assertTrue(pygame.image.tostring(g.display, "RGB") ==
                                pygame.image.tostring(g.screen, "RGB"))
            i = next(i for i, land in enumerate(g.match.lands) if g.camera.collidepoint(land.center))
            x, y = g.match.lands[i].center
            g.match.advances[i] = 1, [(x - 50, y)], 900
            g.camera_dirty = True
            g.present_frame(1000)
            expected = pygame.image.tostring(g.display, "RGB")
            g.map_screen.fill((255, 0, 255))
            g.camera_dirty = True
            g.present_frame(1000)
            self.assertTrue(expected == pygame.image.tostring(g.display, "RGB"))

    def test_rapid_zoom_keeps_map_symbols_at_native_resolution(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        for mode in ("行政", "地形", "盛行风"):
            with self.subTest(mode=mode):
                g.map_mode = mode
                g.zoom_map(view.center, -20)
                g.scene_dirty = True
                g.present_scene()
                with patch("pygame.time.get_ticks", return_value=1000):
                    for step in (2, 2, 3, 4, 1, -2):
                        g.zoom_map(view.center, step)
                        g.present_frame(1000)
                        self.assertIsNone(g.zoom_deadline)
                        self.assertEqual(g.map_cache_key[0], g.camera.size)
                        self.assertEqual(g.map_cache_key[2], mode)
                pixels = pygame.image.tostring(g.map_screen, "RGB")
                g.draw_map()
                self.assertEqual(pixels, pygame.image.tostring(g.map_screen, "RGB"))

    def test_population_zoom_interrupts_reveal_and_settles_at_native_scale(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        with patch.object(pygame.time, "get_ticks", return_value=1000) as clock:
            g.present_frame(1000)
            self.click(g.map_modes["人口"].center)
            g.present_frame(1000)
            self.assertEqual(g.fade_at, 1000 + self.world["FRAME_MS"])
            g.present_frame(1150)
            cache = g.map_cache
            for tick in range(1160, 1240, 10):
                clock.return_value = tick
                g.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=1, pos=view.center))
                g.present_frame(tick)
                self.assertIsNone(g.fade_at)
                self.assertIs(g.map_cache, cache)
                self.assertTrue(pygame.image.tostring(g.display, "RGB") ==
                                pygame.image.tostring(g.screen, "RGB"))
            g.present_frame(g.zoom_deadline)
            self.assertIsNone(g.zoom_deadline)
            self.assertEqual(g.camera.size, g.map_cache_key[0])
            pixels = pygame.image.tostring(g.display, "RGB")
            g.present_scene()
            self.assertTrue(pixels == pygame.image.tostring(g.display, "RGB"))

    def test_map_mode_fades_but_camera_motion_does_not(self):
        self.start_match()
        g = self.game
        g.present_frame(0)
        view = self.world["MAP_VIEW"]
        def map_pixels(surface):
            return pygame.image.tostring(surface.subsurface(view), "RGB")

        original = map_pixels(g.display)
        self.click(g.map_modes["地形"].center)
        g.present_frame(1)
        self.assertIsNotNone(g.fade_at)
        target = map_pixels(g.screen)
        g.present_frame(g.fade_start_ms + g.fade_duration // 2)
        middle = map_pixels(g.display)
        self.assertTrue(middle != original and middle != target)
        g.present_frame(g.fade_start_ms + g.fade_duration)
        self.assertTrue(map_pixels(g.display) == target)
        g.zoom_map(self.world["MAP_VIEW"].center, 1)
        with patch.object(g, "draw_map", side_effect=AssertionError("zoom redrew the HUD")):
            g.present_frame(pygame.time.get_ticks())
        self.assertEqual(g.camera.size, g.map_cache_key[0])
        self.assertIsNone(g.fade_at)

    def test_idle_ticks_do_not_count_as_frames(self):
        game = self.game
        game.count_frame(1000)
        self.assertEqual(game.fps, 0)
        game.present_scene()
        game.count_frame(2000)
        self.assertEqual(game.fps, 1)

    def test_new_building_costs_and_gas_unlock(self):
        self.start_match()
        match = self.game.match
        for name, cost in (
            ("水泥厂", {"钢": 4, "铁": 4, "铜": 2, "铝": 2, "煤": 4}),
            ("混凝土厂", {"钢": 4, "铁": 5, "铜": 2, "铝": 2, "煤": 2}),
            ("制气所", {"混凝土": 3, "铁": 3}),
        ):
            match.mineral_totals[1][:] = self.world["mineral_amounts"](cost)
            self.assertNotIn("勾留法", match.unlocked_technologies(1))
            self.assertIsNone(match.build(1, None, name))
            self.assertFalse(any(match.mineral_totals[1]))
        self.assertIn("勾留法", match.unlocked_technologies(1))
        self.game.panel_building = "制气所"
        self.game.draw_buildings()
        self.game.draw_power()

    def test_explosive_research_and_production(self):
        self.start_match()
        m = self.game.match
        m.building_counts["炸药厂"][1] = 1
        m.smelters[1] = 2
        m.power_plants[1] = 2
        stock = m.mineral_totals[1]
        amounts = self.world["mineral_amounts"]
        for cost, factories, extra in ((1, 0, 0), (4, 0, 1), (10, 0, 2), (10, 1, 4), (12, 4, 8)):
            m.research[1] = cost
            if factories:
                self.assertIn("工厂", m.research_next(1, "炸药厂"))
                m.building_counts["工厂"][1] = factories
            self.assertIsNone(m.research_next(1, "炸药厂"))
            self.assertEqual(m.research[1], 0)
            if extra == 1:
                g = self.game
                g.technology_open = True
                g.technology_section = "矿物与建筑"
                g.panel_building = "冶炼厂"
                g.draw_buildings()
                self.click(g.panel_boost.center)
                self.assertIn("冶炼厂", m.boost_enabled[1])
            stock[:] = amounts(dict(铁=2, 炸药=5, 铀=2))
            m.begin_turn()
            self.assertEqual(tuple(stock), amounts(dict(钢=2 + extra, 炸药=0 if extra else 5, 铀=0 if extra == 8 else 2)))
        stock[:] = amounts(dict(铁=2, 炸药=10, 铀=1))
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(钢=2, 炸药=10, 铀=1)))

    def test_explosive_boost_charges_only_active_gas_plants(self):
        self.start_match()
        m = self.game.match
        m.explosive_level[1] = 4
        m.boost_enabled[1].add("制气所")
        m.building_counts["制气所"][1] = 2
        stock = m.mineral_totals[1]
        amounts = self.world["mineral_amounts"]
        inputs = self.world["RECIPES"]["制气所"][0]
        stock[:] = amounts(dict(inputs, 炸药=10))
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(inputs, 炸药=10)))
        m.power_plants[1] = 4
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(炸药=5, 氢=6, 氮=6, 氧=5, 氦=5)))

    def test_gas_research(self):
        self.start_match()
        m = self.game.match
        m.building_counts["制气所"][1] = 1
        for cost, plants, factories, hydrogen, oxygen in (
                (3, 0, 0, 3, 1), (4, 1, 2, 4, 2), (7, 2, 4, 5, 3),
                (14, 3, 5, 6, 4), (27, 5, 10, 10, 8)):
            m.research[1] = cost
            m.power_plants[1] = plants
            if factories:
                self.assertIn("工厂", m.research_next(1, "制气所"))
                m.power_plants[1] -= 1
                m.building_counts["工厂"][1] = factories
                self.assertIn("电厂", m.research_next(1, "制气所"))
                m.power_plants[1] += 1
            self.assertIsNone(m.research_next(1, "制气所"))
            self.assertEqual(m.research[1], 0)
            self.assertEqual(self.world["gas_outputs"](m.gas_level[1]),
                             dict(氢=hydrogen, 氮=hydrogen, 氧=oxygen, 氦=oxygen))

        inputs = self.world["RECIPES"]["制气所"][0]
        m.mineral_totals[1][:] = self.world["mineral_amounts"](inputs)
        m.begin_turn()
        self.assertEqual(tuple(m.mineral_totals[1]),
                         self.world["mineral_amounts"](dict(氢=10, 氮=10, 氧=8, 氦=8)))

    def test_water_cement_concrete_and_gas_in_one_turn(self):
        self.start_match()
        match = self.game.match
        amounts = self.world["mineral_amounts"]
        for i in sorted(match.hydrology[1])[:5]:
            match.lands[i].owner = 1
            match.lands[i].has_water_plant = True
        for name, count in (("水泥厂", 2), ("混凝土厂", 1), ("制气所", 1), ("电厂", 2)):
            match.building_counts[name][1] = count
        stock = match.mineral_totals[1]
        stock[:] = amounts({"镍": 4, "锌": 2, "锰": 3, "硅": 8, "磷": 1, "硫": 1})
        match.begin_turn()
        self.assertEqual(tuple(stock), amounts({"混凝土": 1, "水": 1, "氢": 2, "氧": 1, "氮": 2, "氦": 1}))
        self.assertFalse(any(match.mineral_totals[2]))

    def test_electricity_and_partial_gas_batches(self):
        self.start_match()
        match = self.game.match
        amounts = self.world["mineral_amounts"]
        match.smelters[1] = 1
        match.building_counts["制气所"][1] = 2
        stock = match.mineral_totals[1]
        ingredients = {"镍": 8, "锌": 4, "锰": 6, "硅": 4, "磷": 2, "硫": 2, "水": 6}
        stock[:] = amounts(dict(ingredients, 铁=2))
        match.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(ingredients, 铁=2)))
        match.power_plants[1] = 2
        self.assertEqual(match.power(1), (2, 5))
        match.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(ingredients, 铁=1, 钢=1)))
        match.power_plants[1] = 3
        match.begin_turn()
        self.assertEqual(tuple(stock), amounts({"镍":4, "锌":2, "锰":3, "硅":2, "磷":1, "硫":1,
                                                "水":3, "钢":2, "氢":2, "氧":1, "氮":2, "氦":1}))
        match.power_plants[1] = 5
        stock[self.world["MINERAL_INDEX"]["硫"]] = 0
        before = stock.copy()
        match.begin_turn()
        self.assertEqual(stock, before)

    def test_admin_hover_interrupts_reveal_and_drag_clears_details(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        with patch.object(pygame.time, "get_ticks", return_value=1000):
            g.zoom_map(view.center, 5)
            g.map_mode = "地形"
            g.present_frame(1000)
            g.map_mode = "行政"
            g.scene_dirty = True
            g.present_frame(1000)
            self.assertIsNotNone(g.fade_from)
            g.hover_land = next(i for i, land in enumerate(g.match.lands)
                                if g.camera.collidepoint(land.center))
            g.hover_dirty = True
            g.present_frame(1050)
            self.assertIsNone(g.fade_from)
            self.assertIsNone(g.hover_backing)
            self.assertTrue(pygame.image.tostring(g.display, "RGB") ==
                            pygame.image.tostring(g.screen, "RGB"))
            g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=view.center))
            for dx in (12, 70, -30, 0):
                g.handle_event(pygame.event.Event(pygame.MOUSEMOTION, buttons=(0, 0, 1),
                                                  pos=(view.centerx + dx, view.centery)))
                g.present_frame(1100)
                self.assertIsNone(g.hover_backing)
                pixels = pygame.image.tostring(g.display, "RGB")
                g.present_scene()
                self.assertTrue(pixels == pygame.image.tostring(g.display, "RGB"))

    def test_direct_map_frame_is_preserved_when_starting_transition(self):
        self.start_match()
        g = self.game
        g.window = pygame.Surface(g.display.get_size(), pygame.SRCALPHA)
        g.present_frame(0)
        g.hover_land = 0
        g.hover_dirty = True
        g.present_frame(10)
        self.assertTrue(g.direct_map_frame)
        expected = pygame.image.tostring(g.window, "RGB")
        self.press(pygame.K_2)
        g.present_frame(20)
        self.assertFalse(g.direct_map_frame)
        self.assertTrue(expected == pygame.image.tostring(g.transition_source, "RGB"))

    def test_neutral_mineral_fast_path_matches_padded_label(self):
        g = self.game
        for side in (7, 14, 21, 36, 51, 72):
            minerals = (0, 1, 2)
            cluster = self.world["admin_minerals"](minerals, side, side)
            reference = g.admin_label(side, 0, 0, minerals, (), False)
            background = pygame.Surface((side, side))
            background.fill((234, 225, 204))
            expected = background.copy()
            expected.blit(reference, (0, 0))
            if cluster is not None:
                background.blit(cluster, cluster.get_rect(center=(side // 2, side // 2)))
            self.assertTrue(pygame.image.tostring(background, "RGB") ==
                            pygame.image.tostring(expected, "RGB"))

    def test_argb_window_is_opaque_after_admin_pan_and_hover(self):
        self.start_match()
        g = self.game
        g.window = pygame.Surface(g.display.get_size(), pygame.SRCALPHA)
        g.present_frame(0)
        self.assertFalse(g.screen.get_masks()[3])
        self.assertFalse(g.map_cache.get_masks()[3])
        for index, dx in ((0, 0), (None, 35), (1, 0), (None, -35)):
            g.window.fill((255, 0, 255, 0))
            g.hover_land = index
            g.hover_dirty = True
            g.set_camera((g.camera.x + dx, g.camera.y))
            g.present_frame(1000)
            self.assertEqual(pygame.mask.from_surface(g.window, 254).count(),
                             g.window.get_width() * g.window.get_height())
            self.assertTrue(pygame.image.tostring(g.window, "RGB") ==
                            pygame.image.tostring(g.screen, "RGB"))

    def test_admin_hover_and_pan_replace_all_previous_viewport_pixels(self):
        self.start_match()
        g = self.game
        view = self.world["MAP_VIEW"]
        g.zoom_map(view.center, 4)
        g.present_frame(0)
        visible = [i for i, land in enumerate(g.match.lands) if g.camera.collidepoint(land.center)]
        for index, dx in ((visible[0], 0), (visible[-1], 0), (None, 0),
                          (visible[1], 0), (None, 24), (None, -24)):
            g.map_screen.fill((255, 0, 255))
            g.display.fill((0, 255, 0), view)
            g.hover_land = index
            g.hover_dirty = True
            if dx:
                g.set_camera((g.camera.x + dx, g.camera.y))
            g.present_frame(1000)
            actual = pygame.image.tostring(g.display.subsurface(view), "RGB")
            g.present_scene()
            self.assertTrue(actual == pygame.image.tostring(g.map_screen, "RGB"))

    def test_hover_refresh_matches_full_map_without_repainting_terrain(self):
        self.start_match()
        g = self.game
        g.present_frame(0)
        for x, y in [(200, 350), (700, 400), (900, 600), (600, 125)]:
            g.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(x, y), buttons=(0, 0, 0)))
            with patch.object(g, "draw_map", side_effect=AssertionError("full map redraw")):
                g.present_frame(pygame.time.get_ticks())
            pixels = pygame.image.tostring(g.display, "RGB")
            g.present_scene()
            self.assertTrue(pixels == pygame.image.tostring(g.display, "RGB"))

    def test_hover_shows_land_details_without_changing_selection(self):
        self.start_match()
        game = self.game
        land = game.match.lands[0]
        x, y = land.center
        pos = (x - game.camera.x, y - game.camera.y + self.world["MAP_VIEW"].top)
        game.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, buttons=(0, 0, 0)))
        self.assertEqual(game.hover_land, 0)
        self.assertIsNone(game.selected)
        with patch.object(game, "label", wraps=game.label) as label:
            game.draw_map()
        labels = {call.args[0] for call in label.call_args_list}
        self.assertIn("归属  中立", labels)
        self.assertIn("领地编号  1", labels)
        self.assertIn("建筑  无", labels)
        game.handle_event(pygame.event.Event(pygame.WINDOWLEAVE))
        self.assertIsNone(game.hover_land)

    def test_mineral_uses_match_costs_and_recipes(self):
        uses = self.world["mineral_uses"]
        index = self.world["MINERAL_INDEX"]
        iron = " ".join(uses(index["铁"]))
        self.assertIn("制气所 3", iron)
        self.assertIn("冶炼厂每批用 1铁，产出 1钢", iron)
        self.assertEqual(len(uses(index["硅"])), 2)
        self.assertIn("暂无用途", uses(index["锡"])[0])

    def test_troops_use_only_faction_color_on_transparent_background(self):
        for color, _ in self.world["FACTION_COLORS"]:
            surface = pygame.Surface((90, 40), pygame.SRCALPHA)
            self.game.draw_troop_count(surface, 123, (45, 20), color)
            visible = [pixel[:3] for x in range(90) for y in range(40)
                       if (pixel := surface.get_at((x, y))).a]
            self.assertEqual(set(visible), {color})
            self.assertLess(len(visible), 400)

    def test_watch_mode_runs_all_sides_and_returns_to_skirmish(self):
        g = self.game
        self.click(g.watch_button.center)
        g.draw_menu()
        self.click(g.more_enemies_button.center)
        self.start_match()
        self.assertTrue(g.started)
        self.assertTrue(g.spectating)
        self.assertEqual(len(g.match.mineral_totals), 3)
        self.click(g.cancel_button.center)
        self.assertEqual(g.match.side, 1)
        self.click(g.technology_button.center)
        self.assertEqual(g.watch_speed, 2)
        for expected in (2, 3, 1, 2):
            g.advance_enemy(g.enemy_at)
            self.assertEqual(g.match.side, expected)
            self.assertIsNotNone(g.enemy_at)
        g.draw_map()
        g.toggle_pause()
        g.advance_enemy(g.enemy_at + 1000)
        self.assertEqual(g.match.side, 2)
        g.toggle_pause()
        self.click(g.end_match_button.center)
        self.assertIsNone(g.match)
        self.click(g.skirmish_button.center)
        self.start_match()
        self.assertFalse(g.spectating)
        self.assertFalse(g.started)
        self.assertIsNone(g.enemy_at)

    def test_watch_stats_are_live_and_read_only_for_all_factions(self):
        g = self.game
        g.enemy_count = self.world["MAX_ENEMIES"]
        self.click(g.watch_button.center)
        self.start_match()
        self.click(g.watch_stats_button.center)
        self.assertTrue(g.technology_open)
        g.match.barracks[7] = 3
        g.match.mineral_totals[7][0] = 12345
        with patch.object(g, "label", wraps=g.label) as label:
            g.draw_technology()
        labels = {call.args[0] for call in label.call_args_list}
        self.assertTrue({"电脑 7", "12345", "兵营", "3"} <= labels)
        self.click(g.building_names[0].center)
        self.assertIsNone(g.panel_building)
        for tab in (g.power_tab, g.troops_tab):
            self.click(tab.center)
            g.draw_technology()
        with patch.object(g.match, "deploy") as deploy:
            self.click(g.deploy_button.center)
            deploy.assert_not_called()
        self.click(g.research_tab.center)
        self.click(g.watch_factions[6].center)
        with patch.object(g.match, "unlocked_technologies", wraps=g.match.unlocked_technologies) as unlocks:
            g.draw_technology()
            unlocks.assert_called_once_with(7)
        g.advance_enemy(g.enemy_at)
        self.assertEqual(g.match.side, 2)
        self.assertEqual(g.watch_owner, 7)
        self.click(g.technology_back_button.center)
        self.assertFalse(g.technology_open)

    def test_loading_transition_blocks_input_and_defers_spectator_turns(self):
        g = self.game
        self.click(g.watch_button.center)
        g.present_scene()
        self.click(g.start_button.center)
        start = g.loading_start
        self.assertIsNotNone(g.loading)
        self.click(g.end_match_button.center)
        with patch.object(pygame.time, "get_ticks", return_value=start + 80):
            g.present_scene()
        self.assertIsNone(g.match)
        for i in range(40):
            g.advance_loading(start + 2000 + i)
            if g.loading_progress == 100:
                break
        self.assertEqual(g.loading_progress, 100)
        self.assertIsNone(g.enemy_at)
        for offset in (-50, 150, 310):
            with patch.object(pygame.time, "get_ticks", return_value=g.fade_start + offset):
                g.present_scene()
        self.assertIsNone(g.loading)
        self.assertIsNone(g.transition_image)
        self.assertTrue(g.started)
        self.assertGreater(g.enemy_at, g.fade_start + 310)

    def test_escape_cancels_loading_and_allows_restart(self):
        g = self.game
        self.click(g.start_button.center)
        g.advance_loading(g.loading_start + 500)
        self.assertIsNotNone(g.match)
        g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertIsNone(g.match)
        self.assertIsNone(g.loading)
        self.assertIsNone(g.enemy_at)
        self.start_match()
        self.assertFalse(g.started)

    def test_liquid_and_explosives_factory_costs_and_unlocks(self):
        self.start_match()
        g = self.game
        m = g.match
        for name, cost, tech in (
            ("液态富集厂", {"混凝土": 4, "铁": 3, "铝": 3}, "富集升级"),
            ("炸药厂", {"混凝土": 5, "铝": 2}, "黑火药"),
        ):
            self.assertNotIn(tech, m.unlocked_technologies(1))
            m.mineral_totals[1][:] = self.world["mineral_amounts"](cost)
            self.assertIsNone(m.build(1, None, name))
            self.assertFalse(any(m.mineral_totals[1]))
            self.assertIn(tech, m.unlocked_technologies(1))
        self.assertEqual(m.power(1), (0, 2))
        g.draw_research()

    def test_liquid_output_is_per_gas_and_limited_by_electricity(self):
        self.start_match()
        m = self.game.match
        stock = m.mineral_totals[1]
        amounts = self.world["mineral_amounts"]
        m.building_counts["液态富集厂"][1] = 2
        m.power_plants[1] = 1
        stock[:] = amounts({"氢": 5, "氧": 1, "氦": 3})
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts({"氢": 5, "氧": 1, "氦": 3}))
        m.power_plants[1] = 3
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts({"氢": 4, "氦": 2, "液态氢": 1, "液态氧": 1, "液态氦": 1}))
        m.power_plants[1] = 4
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts({"氢": 2, "液态氢": 3, "液态氧": 1, "液态氦": 3}))

    def test_game_production_chain_and_missing_materials(self):
        self.start_match()
        m = self.game.match
        amounts = self.world["mineral_amounts"]
        stock = m.mineral_totals[1]
        for name in ("制气所", "液态富集厂", "炸药厂"):
            m.building_counts[name][1] = 1
        m.power_plants[1] = 4
        stock[:] = amounts({"镍": 4, "锌": 2, "锰": 4, "硅": 2, "磷": 1, "硫": 2, "水": 3,
                            "液态氦": 2, "铝": 2})
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts({"氢": 1, "氮": 1, "液态氢": 1, "液态氧": 1,
                                                "液态氮": 1, "炸药": 2}))
        stock[:] = amounts({"铝": 2, "锰": 1, "硫": 1, "液态氦": 2})
        before = stock.copy()
        m.begin_turn()
        self.assertEqual(stock, before)

    def test_large_mine_research_and_factory_maintenance(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        land = m.lands[0]
        land.has_mine = True
        land.minerals = (0,)
        m.power_plants[1] = 1
        m.research[1] = 3.2
        self.assertTrue(m.research_large_mine(1))
        land.has_mining_site = True
        m.research[1] = 3.1
        self.assertTrue(m.research_large_mine(1))
        self.assertEqual(m.research[1], 3.1)
        m.research[1] = 3.2
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        g.draw_technology()
        self.click(g.large_mine_button.center)
        self.assertEqual(m.research[1], 0)
        m.research[1] = 4
        self.click(g.large_mine_button.center)
        self.assertEqual(m.research[1], 4)
        for factories, power, expected in ((0, 1, 2), (1, 1, 4), (1, 0, 2), (0, 0, 1), (1, 1, 4)):
            m.building_counts["工厂"][1] = factories
            m.power_plants[1] = power
            m.mineral_totals[1][0] = 0
            m.begin_turn()
            self.assertEqual(m.mineral_totals[1][0], expected)
        self.assertFalse(m.large_mine_active(2))

    def test_precision_drill_requires_large_mine_and_additional_factory(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        land = m.lands[0]
        land.has_mine = land.has_mining_site = True
        land.minerals = (0,)
        m.research[1] = 10.3
        self.assertNotIn("精密钻头", m.unlocked_technologies(1))
        self.assertTrue(m.research_drill(1))
        self.assertIsNone(m.research_large_mine(1))
        self.assertIn("精密钻头", m.unlocked_technologies(1))
        self.assertTrue(m.research_drill(1))
        self.assertEqual(m.research[1], 7.1)
        m.research[1] = 7.2
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        g.draw_technology()
        self.click(g.drill_button.center)
        self.assertEqual(m.research[1], 0)
        self.assertTrue(m.research_drill(1))
        for factories, power, expected in ((2, 1, 6), (1, 1, 4), (0, 1, 2), (2, 0, 3)):
            m.building_counts["工厂"][1] = factories
            m.power_plants[1] = power
            m.mineral_totals[1][0] = 0
            m.begin_turn()
            self.assertEqual(m.mineral_totals[1][0], expected)

    def test_vtol_research_and_three_factory_maintenance(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        land = m.lands[0]
        land.has_mine = land.has_mining_site = True
        land.minerals = (0,)
        m.research[1] = 20.5
        self.assertIsNone(m.research_large_mine(1))
        self.assertNotIn("垂直起降", m.unlocked_technologies(1))
        self.assertTrue(m.research_vtol(1))
        self.assertIsNone(m.research_drill(1))
        self.assertIn("垂直起降", m.unlocked_technologies(1))
        self.assertTrue(m.research_vtol(1))
        self.assertEqual(m.research[1], 10.1)
        m.research[1] = 10.2
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        g.draw_technology()
        self.click(g.mining_button.center)
        self.assertEqual(m.research[1], 0)
        self.assertTrue(m.research_vtol(1))
        g.draw_technology()
        for factories, power, expected in ((3, 1, 8), (2, 1, 6), (1, 1, 4), (0, 1, 2), (3, 0, 4)):
            m.building_counts["工厂"][1] = factories
            m.power_plants[1] = power
            m.mineral_totals[1][0] = 0
            m.begin_turn()
            self.assertEqual(m.mineral_totals[1][0], expected)

    def test_connected_veins_requires_three_more_factories_for_full_bonus(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        land = m.lands[0]
        land.has_mine = land.has_mining_site = True
        land.minerals = (0,)
        m.research[1] = 37.9
        self.assertTrue(m.research_mining(1, 3))
        for step in range(3):
            self.assertNotIn("矿脉互通", m.unlocked_technologies(1))
            self.assertIsNone(m.research_mining(1, step))
        self.assertIn("矿脉互通", m.unlocked_technologies(1))
        self.assertTrue(m.research_mining(1, 3))
        self.assertEqual(m.research[1], 17.3)
        m.research[1] = 17.4
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        g.draw_technology()
        self.click(g.mining_button.center)
        self.assertEqual(m.research[1], 0)
        self.assertTrue(m.research_mining(1, 3))
        g.draw_technology()
        for factories, power, expected in ((6, 1, 12), (5, 1, 8), (4, 1, 8), (3, 1, 8), (6, 0, 6)):
            m.building_counts["工厂"][1] = factories
            m.power_plants[1] = power
            m.mineral_totals[1][0] = 0
            m.begin_turn()
            self.assertEqual(m.mineral_totals[1][0], expected)

    def test_tunnel_boring_machine_cost_and_maintenance(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        land = m.lands[0]
        land.has_mine = land.has_mining_site = True
        land.minerals = (0,)
        m.research[1] = 60.7
        self.assertTrue(m.research_mining(1, 4))
        for step in range(4):
            self.assertNotIn("盾构机", m.unlocked_technologies(1))
            self.assertIsNone(m.research_mining(1, step))
        self.assertIn("盾构机", m.unlocked_technologies(1))
        self.assertTrue(m.research_mining(1, 4))
        self.assertEqual(m.research[1], 22.7)
        m.research[1] = 22.8
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        g.draw_technology()
        self.click(g.mining_button.center)
        self.assertEqual(m.research[1], 0)
        self.assertTrue(m.research_mining(1, 4))
        g.draw_technology()
        for factories, power, expected in ((16, 1, 18), (15, 1, 12), (6, 1, 12), (16, 0, 9)):
            m.building_counts["工厂"][1] = factories
            m.power_plants[1] = power
            m.mineral_totals[1][0] = 0
            m.begin_turn()
            self.assertEqual(m.mineral_totals[1][0], expected)

    def test_power_tech_placement_and_capture(self):
        self.start_match()
        g = self.game
        m = g.match
        river = next(iter(m.rivers))
        coast = next(i for i in m.hydrology[1] if i not in m.rivers)
        for i in (river, coast):
            m.lands[i].owner = 1
        g.started = True
        stock = m.mineral_totals[1]
        stock[:] = [n * 4 for n in self.world["BUILDING_COSTS"]["电厂"]]
        self.click(g.technology_button.center)
        self.click(g.building_names[self.world["BUILDINGS"].index("电厂")].center)
        g.technology_quantity = "2"
        self.click(g.panel_confirm.center)
        self.assertEqual(g.placing, "电厂")
        with patch.object(g, "land_at", side_effect=[coast, river]):
            for _ in range(2):
                self.click(self.world["MAP_VIEW"].center)
        g.draw_map()
        self.click(g.confirm_button.center)
        self.assertFalse(any(stock))
        self.assertEqual(m.power(1), (4, 0))
        self.click(g.research_tab.center)
        self.click(g.research_tabs["电厂"].center)
        for level, (cost, factories, output) in enumerate(((2.4, 1, 8), (3.8, 1, 12),
                                                           (5.8, 2, 20), (9.2, 5, 30)), 1):
            m.research[1] = cost
            m.building_counts["工厂"][1] = factories - 1
            self.assertTrue(m.research_next(1, "电厂"))
            self.assertEqual(m.research[1], cost)
            m.building_counts["工厂"][1] = factories
            g.draw_technology()
            self.click(g.mining_button.center)
            self.assertEqual(m.power_level[1], level)
            self.assertEqual(m.research[1], 0)
            self.assertEqual(m.power(1), (output, 0))
        self.assertTrue(m.research_next(1, "电厂"))
        m.side = 2
        m.capture(m.lands[river])
        self.assertEqual(m.power(1), (10, 0))
        self.assertEqual(m.power(2), (2, 0))
        m.lands[river].has_reactor = True
        m.force_run[2] = True
        m.run_reactors()
        self.assertEqual(m.power_plants[1], sum(l.plants for l in m.lands if l.owner == 1))

    def test_smelting_levels_costs_and_recipes(self):
        self.start_match()
        g = self.game
        m = g.match
        m.start(0)
        g.started = True
        stock = m.mineral_totals[1]
        amounts = self.world["mineral_amounts"]
        m.smelters[1] = 1
        m.building_counts["合金厂"][1] = 2
        m.stainless[1] = 1
        m.power_plants[1] = 15
        self.click(g.technology_button.center)
        self.click(g.research_tab.center)
        self.click(g.research_tabs["冶炼厂"].center)
        for cost, factories, labs, bonus in ((1, 1, 0, 1), (3.2, 1, 0, 2), (77.1, 1, 1, 3),
                                              (10.3, 3, 0, 4), (15.2, 5, 2, 6)):
            m.research[1] = cost
            m.building_counts["工厂"][1] = factories - 1
            self.assertTrue(m.research_next(1, "冶炼厂"))
            m.building_counts["工厂"][1] = factories
            if labs:
                m.building_counts["科技研究所"][1] = labs - 1
                self.assertTrue(m.research_next(1, "冶炼厂"))
            m.building_counts["科技研究所"][1] = labs
            m.research[1] = round(cost - .1, 1)
            self.assertTrue(m.research_next(1, "冶炼厂"))
            m.research[1] = cost
            g.draw_technology()
            self.click(g.mining_button.center)
            self.assertEqual(m.research[1], 0)
            self.assertEqual(m.smelting_bonus(1), bonus)
            self.assertEqual(m.building_count(1, "工厂"), factories)
            self.assertEqual(m.building_count(1, "科技研究所"), labs)
            stock[:] = amounts({"铁": 4, "铝": 4, "铬": 3, "镍": 3 if bonus == 6 else 2})
            m.begin_turn()
            self.assertEqual(tuple(stock), amounts({"钢": bonus-1, "铝合金": 4+bonus, "不锈钢": 1+bonus}))
        stock[:] = amounts({"钢": 2, "铬": 3, "镍": 2})
        before = stock.copy()
        m.begin_turn()
        self.assertEqual(stock, before)
        self.assertTrue(m.research_next(1, "冶炼厂"))
        self.assertEqual(m.smelting_bonus(2), 0)

    def test_alloy_upgrade_and_mixed_metals(self):
        m = self.world["Match"]()
        amounts = self.world["mineral_amounts"]
        stock = m.mineral_totals[1]
        m.building_counts["合金厂"][1] = 2
        m.power_plants[1] = 4
        m.stainless[1] = 1
        for cost, factories, bonus in ((2, 0, 0), (4, 0, 1), (7, 1, 3), (12, 3, 3), (15, 0, 3)):
            m.research[1] = cost
            if factories:
                self.assertIn("工厂", m.research_next(1, "合金厂"))
            m.building_counts["工厂"][1] = factories
            self.assertIsNone(m.research_next(1, "合金厂"))
            self.assertEqual(m.research[1], 0)
            stock[:] = amounts(dict(铁=3, 铝=4, 钢=2, 铬=3, 镍=2))
            m.begin_turn()
            self.assertEqual(tuple(stock), amounts(dict(铝合金=4 + bonus, 不锈钢=1 + bonus)))
        stock[:] = amounts(dict(铜=8, 锡=6, 煤=5))
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(铝合金=7, 不锈钢=4, 煤=5)))
        stock[:] = amounts(dict(铜=6, 煤=5))
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts(dict(铜=6, 煤=5)))

    def test_nppr_research_costs_and_supply(self):
        m = self.world["Match"]()
        reactor = self.world["REACTOR"]
        amounts = self.world["mineral_amounts"]
        stock = m.mineral_totals[1]
        site = m.lands[0]
        site.owner = 1
        site.has_reactor = True
        for cost, labs, factories, materials, output in (
                (9.2, 5, 5, dict(石油=10), 42),
                (15.4, 5, 5, dict(浓缩铀=10), 45),
                (27.8, 5, 10, dict(铅=20, 铀=20, 液态氢=20), 50),
                (12.2, 10, 15, dict(液态氧=30, 液态氦=30), 55),
                (74.6, 10, 20, dict(浓缩铀=50, 液态氦=40), 100)):
            m.research[1] = cost
            stock[:] = amounts(materials)
            m.building_counts["工厂"][1] = factories - 1
            m.building_counts["科技研究所"][1] = labs - 1
            self.assertIn("工厂", m.research_next(1, reactor))
            m.building_counts["工厂"][1] += 1
            self.assertIn("科技研究所", m.research_next(1, reactor))
            m.building_counts["科技研究所"][1] += 1
            last = list(materials)[-1]
            index = self.world["MINERAL_INDEX"][last]
            stock[index] -= 1
            before = stock.copy()
            self.assertIn(last, m.research_next(1, reactor))
            self.assertEqual(stock, before)
            self.assertEqual(m.research[1], cost)
            stock[index] += 1
            self.assertIsNone(m.research_next(1, reactor))
            self.assertFalse(any(stock))
            self.assertEqual(m.research[1], 0)
            stock[:] = amounts(dict(浓缩铀=5, 水=12))
            m.run_reactors()
            self.assertEqual(m.nuclear_supply[1], output)
            self.assertFalse(any(stock))
        self.assertEqual(m.reactor_output(2), 40)
        m.alloy_level[1] = 4
        m.explosive_level[1] = 4
        m.boost_enabled[1].add(reactor)
        stock[:] = amounts(dict(浓缩铀=5, 水=12, 炸药=5))
        m.run_reactors()
        self.assertEqual(m.nuclear_supply[1], 105)

    def test_alloy_user_output(self):
        m = self.world["Match"]()
        m.alloy_level[1] = 4
        m.lands[0].owner = 1
        m.lands[0].has_reactor = True
        m.building_counts["浓缩铀工厂"][1] = 1
        stock = m.mineral_totals[1]
        amounts = self.world["mineral_amounts"]
        stock[:] = amounts(dict(self.world["RECIPES"]["浓缩铀工厂"][0], 水=12, 浓缩铀=5))
        m.begin_turn()
        self.assertEqual(m.nuclear_supply[1], 41)
        self.assertEqual(tuple(stock), amounts(dict(浓缩铀=3)))

    def test_industrial_production_and_alloy_assignment(self):
        m = self.world["Match"]()
        stock = m.mineral_totals[1]
        stock[:] = [100] * len(stock)
        for name, count in (("合金厂", 2), ("科技研究所", 1), ("浓缩铀工厂", 1)):
            self.assertIsNone(m.build(1, None, name, count))
        self.assertIn("勾对法", m.unlocked_technologies(1))
        self.assertNotIn("技术", m.unlocked_technologies(1))
        m.power_plants[1] = 12
        self.assertEqual(m.power(1), (12, 12))
        m.stainless[1] = 1
        amounts = self.world["mineral_amounts"]
        stock[:] = amounts({"铁": 3, "铝": 4, "钢": 2, "铬": 3, "镍": 3, "铀": 2,
                            "萤石": 4, "液态氦": 3, "液态氮": 2})
        m.begin_turn()
        self.assertEqual(tuple(stock), amounts({"铝合金": 4, "不锈钢": 1, "浓缩铀": 2}))
        self.assertEqual(m.research[1], .2)
        m.power_plants[1] = 0
        m.begin_turn()
        self.assertEqual(m.research[1], .2)

    def test_reactor_power_shutdown_and_radiation(self):
        m = self.world["Match"]()
        site = m.lands[0]
        site.owner = 1
        stock = m.mineral_totals[1]
        stock[:] = self.world["mineral_amounts"]({"混凝土": 9, "铝合金": 4, "浓缩铀": 5, "水": 12})
        self.assertIsNone(m.build(1, 0, "核电站反应堆"))
        self.assertIn("原子碰撞", m.unlocked_technologies(1))
        m.begin_turn()
        self.assertEqual(m.power(1), (40, 0))
        self.assertFalse(any(stock))
        m.begin_turn()
        self.assertEqual(m.power(1), (0, 0))
        self.assertTrue(site.has_reactor)
        target = next(iter(site.neighbors))
        victim = m.lands[target]
        victim.owner, victim.troops, victim.has_mine = 2, 9, True
        site.troops = 5
        m.force_run[1] = True
        m.begin_turn()
        self.assertFalse(site.has_reactor)
        for i in site.neighbors:
            land = m.lands[i]
            self.assertFalse(land.owner or land.troops or land.minerals or land.has_mine)
            self.assertEqual(land.radiation_until, m.round + 3)
        for _ in range(3):
            self.assertIn("辐射", m.move(0, target))
            m.round += 1
        self.assertEqual(m.move(0, target), "")

    def test_ai_builds_every_building_through_normal_costs(self):
        m = self.world["Match"]()
        m.side = 2
        m.lands[0].owner = 2
        stock = m.mineral_totals[2]
        stock[:] = [200] * len(stock)
        with patch.object(m, "build", wraps=m.build) as build:
            m.play_enemy()
        self.assertEqual({call.args[2] for call in build.call_args_list}, set(self.world["BUILDINGS"]) - {"运河"})
        expected = [200] * len(stock)
        for name, cost in self.world["BUILDING_COSTS"].items():
            count = m.building_count(2, name)
            if name == "运河":
                self.assertEqual(count, 0)  # Locked before level three.
            else:
                self.assertGreater(count, 0)
            expected = [have - count * need for have, need in zip(expected, cost)]
        self.assertEqual(stock, expected)
        supply, demand = m.power(2)
        self.assertGreaterEqual(supply, demand)
        self.assertFalse(any(m.mineral_totals[1]))

    def test_ai_starts_empty_and_completes_supply_chain(self):
        m = self.world["Match"]()
        m.side = 2
        for land in m.lands[:20]:
            land.owner = 2
            land.minerals = tuple(range(17))
        m.play_enemy()
        self.assertEqual(m.building_count(2, "矿井"), 20)
        self.assertFalse(any(m.mineral_totals[2]))
        for _ in range(32):
            m.round += 1
            m.begin_turn()
            m.play_enemy()
            self.assertGreaterEqual(min(m.mineral_totals[2]), 0)
        self.assertGreater(m.mineral_totals[2][self.world["MINERAL_INDEX"]["炸药"]], 0)

    def test_ai_grows_research_from_empty_stock(self):
        m = self.world["Match"]()
        m.side = 2
        for land in m.lands[:20]:
            land.owner = 2
            land.has_canal = True
            land.minerals = tuple(range(self.world["DEPOSIT_COUNT"]))
        for turn in range(1, 41):
            m.round = turn
            m.begin_turn()
            m.play_enemy()
            self.assertGreaterEqual(min(m.mineral_totals[2]), 0)
        self.assertGreaterEqual(m.building_count(2, "科技研究所"), 3)
        self.assertGreater(m.power_level[2], 0)
        self.assertGreater(m.mining_level[2], 0)
        self.assertGreater(m.gas_level[2], 0)
        self.assertGreaterEqual(m.power(2)[0], m.power(2)[1])
        self.assertFalse(any(levels[1] for levels in m.tech_levels.values()))

    def test_ai_combines_armies_without_moving_twice(self):
        m = self.world["Match"]()
        m.side = 2
        target = m.lands[0]
        target.owner, target.troops = 1, 15
        for i in sorted(target.neighbors)[:2]:
            m.lands[i].owner = 2
            m.lands[i].troops = m.lands[i].ready = 10
        m.play_enemy()
        self.assertEqual((target.owner, target.troops, target.ready), (2, 20, 0))
        self.assertEqual(m.active_troops(2), 20)

    def test_ai_gathers_and_reinforces_threatened_border(self):
        m = self.world["Match"]()
        m.side = 2
        front, rear, enemy = m.lands[:3]
        front.neighbors = {1, 2}
        rear.neighbors = {0}
        front.owner = rear.owner = 2
        rear.troops = rear.ready = 12
        enemy.owner, enemy.troops = 1, 50
        m.reserves[2] = 7
        m.reinforce_front({0})
        self.assertEqual((front.troops, front.ready, rear.troops), (19, 7, 0))
        self.assertEqual(m.reserves[2], 0)
