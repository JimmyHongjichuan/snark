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
        self.game = self.world["Game"]()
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
            ("产出资源", ("钢", "水", "水泥", "混凝土", "炸药")),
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

    def test_building_costs_and_unlocks(self):
        self.start_match()
        match = self.game.match
        player = self.world["PLAYER"]
        match.lands[0].owner = player
        costs = {
            "采矿场": (2, 2, 1, 2, 0, "采矿升级"),
            "电厂": (3, 1, 2, 1, 0, "电厂升级"),
            "冶炼厂": (4, 2, 3, 3, 0, "冶炼升级"),
            "兵营": (2, 1, 3, 2, 2, "兵力升级"),
            "水厂": (5, 1, 3, 0, 1, "蓄水升级"),
        }
        self.assertEqual(self.world["BUILDINGS"], ("矿井", *costs, "水泥厂", "混凝土厂", "制气所", "液态富集厂", "炸药厂"))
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
            self.assertIn(tech, match.unlocked_technologies(player))
        self.game.draw_buildings()
        self.game.draw_research()

    def test_smelting_and_shared_water_capacity(self):
        self.start_match()
        match = self.game.match
        player = self.world["PLAYER"]
        index = self.world["MINERAL_INDEX"]
        stock = match.mineral_totals[player]
        match.power_plants[player] = 3
        stock[:] = [100] * len(stock)
        self.assertIsNone(match.build(player, None, "冶炼厂", 3))
        self.assertIsNone(match.build(player, None, "水厂", 2))
        self.assertEqual(stock[index["钢"]], 98)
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
        with patch.object(pygame.display, "update", wraps=pygame.display.update) as update:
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
        self.assertEqual(match.reserves[1], 5)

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
        self.assertIn("兵力升级", game.match.unlocked_technologies(1))
        self.assertTrue(game.technology_open)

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
        with patch.object(game, "label", wraps=game.label) as label:
            game.draw_research()
        names = {call.args[0] for call in label.call_args_list}
        branches = self.world["TECH_BRANCHES"]
        self.assertEqual(names, {"科技", *branches, *(n for group in branches.values() for n in group)})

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
        self.click(point(target))
        self.assertEqual(game.match.lands[target].troops, 100)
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
            ("水泥厂", {"钢": 4, "铁": 3, "铜": 3, "铝": 3, "煤": 3}),
            ("混凝土厂", {"钢": 4, "铁": 4, "铜": 2, "铝": 3, "煤": 2}),
            ("制气所", {"混凝土": 3, "铁": 2}),
        ):
            match.mineral_totals[1][:] = self.world["mineral_amounts"](cost)
            self.assertNotIn("制气升级", match.unlocked_technologies(1))
            self.assertIsNone(match.build(1, None, name))
            self.assertFalse(any(match.mineral_totals[1]))
        self.assertIn("制气升级", match.unlocked_technologies(1))
        self.game.panel_building = "制气所"
        self.game.draw_buildings()
        self.game.draw_power()

    def test_water_cement_concrete_and_gas_in_one_turn(self):
        self.start_match()
        match = self.game.match
        amounts = self.world["mineral_amounts"]
        for name, count in (("水厂", 5), ("水泥厂", 2), ("混凝土厂", 1), ("制气所", 1), ("电厂", 2)):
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
        self.assertIn("中立", labels)
        self.assertFalse(any(label.startswith("领地 ") for label in labels))
        self.assertIn("无建筑", labels)
        game.handle_event(pygame.event.Event(pygame.WINDOWLEAVE))
        self.assertIsNone(game.hover_land)

    def test_mineral_uses_match_costs_and_recipes(self):
        uses = self.world["mineral_uses"]
        index = self.world["MINERAL_INDEX"]
        iron = " ".join(uses(index["铁"]))
        self.assertIn("制气所 2", iron)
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
            ("液态富集厂", {"混凝土": 4, "铁": 2, "铝": 3}, "富集升级"),
            ("炸药厂", {"混凝土": 4, "铝": 2}, "炸药升级"),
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

    def test_ai_builds_every_building_through_normal_costs(self):
        m = self.world["Match"]()
        m.side = 2
        m.lands[0].owner = 2
        stock = m.mineral_totals[2]
        stock[:] = [200] * len(stock)
        with patch.object(m, "build", wraps=m.build) as build:
            m.play_enemy()
        self.assertEqual({call.args[2] for call in build.call_args_list}, set(self.world["BUILDINGS"]))
        expected = [200] * len(stock)
        for name, cost in self.world["BUILDING_COSTS"].items():
            count = m.building_count(2, name)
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
