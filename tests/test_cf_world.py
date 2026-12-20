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
            ("进阶资源", ("锡", "镍", "钨", "铬", "锌", "锰", "铀")),
            ("特殊矿物", ("硅", "磷", "硫", "石油")),
            ("气体资源", ("氢", "氦", "氧", "氮")),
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
        self.assertEqual({mineral for land in match.lands for mineral in land.minerals}, set(range(len(ordered))))
        self.assertEqual({len(land.minerals) for land in match.lands}, set(range(5, 11)))
        for land in match.lands:
            self.assertEqual(land.minerals, tuple(sorted(set(land.minerals))))
            land.owner = player
            land.has_mine = True
        match.begin_turn()
        self.assertTrue(all(amount > 0 for amount in match.mineral_totals[player]))

    def test_factory_uses_oil_at_its_new_index_and_preserves_unrelated_minerals(self):
        self.start_match()
        match, player = self.game.match, self.world["PLAYER"]
        amounts = self.world["mineral_amounts"]
        match.mineral_totals[player] = list(amounts({"铁": 5, "铜": 4, "铝": 4, "煤": 5, "石油": 3, "锡": 4}))
        self.assertEqual(match.build(player, None, "工厂"), "矿物库存不足。")
        match.mineral_totals[player][self.world["MINERAL_INDEX"]["石油"]] = 4
        self.assertIsNone(match.build(player, None, "工厂"))
        self.assertEqual(match.mineral_totals[player], list(amounts({"锡": 4})))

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
                self.click(game.start_button.center)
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

    def test_research_checks_factory_count_and_spends_fractional_progress(self):
        self.start_match()
        game, player = self.game, self.world["PLAYER"]
        match = game.match
        self.click(game.technology_button.center)
        self.click(game.research_tab.center)
        button = game.research_buttons[0].center

        match.technology_progress[player] = 4
        self.click(button)
        self.assertEqual(game.building_notice, "研发需要至少 1 座工厂。")
        self.assertEqual(match.technology_progress[player], 4)
        match.factories[player] = 1
        self.click(button)
        self.assertEqual(game.building_notice, "研发需要至少 1 座研究所。")

        match.research_institutes[player] = 1
        match.power_plants[player] = 2
        match.technology_progress[player] = 3
        self.click(button)
        self.assertEqual(game.building_notice, "技术推进不足。")

        match.technology_progress[player] = 5
        amounts = self.world["mineral_amounts"]
        match.mineral_totals[player] = list(amounts({"铁": 3, "铜": 2, "铝": 1}))
        self.click(button)
        self.assertEqual(match.technology_levels[player]["进攻"], 1)
        self.assertEqual(match.technology_progress[player], 1)
        self.assertEqual(match.mineral_totals[player], list(amounts({"铁": 1, "铜": 1})))
        self.assertEqual(match.factories[player], 1)
        requirements = match.next_research(player, "进攻")
        self.assertEqual((requirements.factories, requirements.institutes, requirements.progress), (2, 1, 9))
        self.assertEqual(match.attack_percent(player), 120)

    def test_research_levels_scale_and_use_increasing_noninteger_costs(self):
        self.start_match()
        match, player = self.game.match, self.world["PLAYER"]
        units = self.world["PROGRESS_UNITS"]
        for technology, definition in self.world["TECHNOLOGIES"].items():
            last_cost = 0
            for level in range(1, 6):
                requirements = match.next_research(player, technology)
                self.assertEqual(requirements.factories, definition.factories_per_level * level)
                self.assertEqual(requirements.institutes, (level + 1) // 2)
                self.assertEqual(requirements.materials, tuple(amount * level for amount in definition.materials_per_level))
                self.assertGreater(requirements.progress, last_cost)
                self.assertNotEqual(requirements.progress % units, 0)
                match.factories[player] = requirements.factories
                match.research_institutes[player] = requirements.institutes
                match.power_plants[player] = requirements.factories + requirements.institutes
                match.technology_progress[player] = requirements.progress
                match.mineral_totals[player] = list(requirements.materials)
                self.assertIsNone(match.research(player, technology))
                self.assertEqual(match.technology_strength(player, technology), definition.strength_per_level * level)
                self.assertEqual(match.technology_progress[player], 0)
                self.assertEqual(match.mineral_totals[player], [0] * len(requirements.materials))
                last_cost = requirements.progress
            self.assertIsNone(match.next_research(player, technology))

    def test_research_stops_when_power_or_prototype_materials_are_unavailable(self):
        self.start_match()
        match, player = self.game.match, self.world["PLAYER"]
        requirements = match.next_research(player, "运输")
        match.factories[player] = requirements.factories
        match.research_institutes[player] = requirements.institutes
        match.technology_progress[player] = requirements.progress
        stock = list(requirements.materials)
        match.mineral_totals[player] = stock.copy()
        match.update_overload(player)
        match.round += 2
        self.assertEqual(match.research(player, "运输"), "供电超负荷，恢复供电后才能继续研发。")
        self.assertEqual(match.mineral_totals[player], stock)
        self.assertEqual(match.technology_progress[player], requirements.progress)

        match.power_plants[player] = requirements.factories + requirements.institutes
        match.update_overload(player)
        stock[self.world["MINERAL_INDEX"]["石油"]] -= 1
        match.mineral_totals[player] = stock.copy()
        self.assertEqual(match.research(player, "运输"), "试制材料不足，还缺 1 石油。")
        self.assertEqual(match.mineral_totals[player], stock)
        self.assertEqual(match.technology_progress[player], requirements.progress)
        self.assertEqual(match.technology_levels[player]["运输"], 0)

    def test_research_institute_output_and_technology_bonuses(self):
        self.start_match()
        match, player = self.game.match, self.world["PLAYER"]
        match.start(0)
        land = match.lands[0]
        land.has_mine = land.has_mining_site = True
        match.round = 4
        match.research_institutes[player] = 2
        match.power_plants[player] = 3
        match.technology_levels[player].update({"进攻": 1, "防御": 2, "通用战力": 2, "运输": 2, "矿业": 2})

        match.begin_turn()
        self.assertEqual(match.technology_progress[player], 2)
        self.assertEqual(match.attack_percent(player), 140)
        self.assertEqual(match.defense_percent(player), 180)
        self.assertEqual(match.reserves[player], 9)
        for mineral in land.minerals:
            self.assertEqual(match.mineral_totals[player][mineral], 4)
