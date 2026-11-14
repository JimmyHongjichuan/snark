"""Headless regression checks: .venv/bin/python -m unittest discover -s tests."""
import os
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path

os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'


class PlaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save_directory = tempfile.TemporaryDirectory()
        cls.game = {}
        path = Path(__file__).resolve().parents[1] / 'plane.py'
        cls.game['__file__'] = str(path)
        source = path.read_text().split('\nrunning = True\n')[0]
        exec(compile(source, str(path), 'exec'), cls.game)
        cls.game['SAVE_PATH'] = Path(cls.save_directory.name) / 'save.json'

    @classmethod
    def tearDownClass(cls):
        cls.game['pygame'].quit()
        cls.save_directory.cleanup()

    def setUp(self):
        self.game['close_settings']()
        self.game['paused_duration'] = 0
        self.game['player_speed'] = 5
        self.game['background_brightness'] = 100
        self.game['effects_enabled'] = True
        self.game['completed_levels'].clear()
        self.game['restart_game']()

    def test_late_levels_scale_enemy_pressure(self):
        g = self.game
        for level in (20, 21, 35, 50):
            g['restart_game'](level)
            scale = 1 + max(0, level - 20) / 30
            enemy = g['Enemy']()
            self.assertEqual(enemy.hp, round((10 + (level - 1) * 4) * scale))
            self.assertEqual(g['enemy_attack_delay'](1800),
                             round(1800 / (1 + .75 * max(0, level - 20) / 30)))

    def test_shop_and_completion_rewards(self):
        g = self.game
        old_coins, old_upgrades = g['coins'], g['upgrades'].copy()
        try:
            g['coins'] = 2000
            g['buy_upgrade']('health')
            self.assertEqual(g['coins'], 2000)
            g['completed_levels'].add(25)
            g['buy_upgrade']('health')
            self.assertEqual(g['coins'], 1000)
            self.assertEqual(g['upgrades']['health'], 1)
            g['restart_game'](1)
            self.assertEqual(g['player_hp'], 240)
            g['award_level_reward']()
            g['award_level_reward']()
            self.assertEqual(g['coins'], 2000)
            g['completed_levels'].add(1)
            g['restart_game'](1, 'hard')
            g['score'] = 37
            g['award_level_reward']()
            self.assertEqual(g['coins'], 3037)
            g['show_shop']()
        finally:
            g['coins'] = old_coins
            g['upgrades'].update(old_upgrades)
            g['restart_game']()

    def test_endless_progress_and_unlimited_boosts(self):
        g = self.game
        old_coins = g['coins']
        old_completed = g['completed_levels'].copy()
        g['restart_game'](1, 'endless')
        for stage in range(1, 56):
            self.assertEqual(g['current_level'], stage)
            g['score'] += g['level_target']()
            g['update_level']()
            self.assertTrue(g['choosing_boost'])
            g['choose_run_boost']('damage')
            self.assertEqual(g['run_boosts']['damage'], stage)
        self.assertEqual(g['current_level'], 56)
        self.assertEqual(g['coins'], old_coins)
        self.assertEqual(g['completed_levels'], old_completed)
        g['restart_game']()
        self.assertEqual(g['run_boosts']['damage'], 0)

    def test_save_and_resume_endless_run(self):
        g = self.game
        g['restart_game'](1, 'endless')
        g['score'] = 17
        g['player_hp'] = 123
        g['run_boosts']['damage'] = 12
        g['fire_bullets']('spread')
        enemy_hp = g['enemies'][0].hp
        g['return_to_main_screen']()
        g['load_progress']()
        g['resume_run']()
        self.assertFalse(g['on_main_screen'])
        self.assertTrue(g['endless_mode'])
        self.assertEqual(g['score'], 17)
        self.assertEqual(g['player_hp'], 123)
        self.assertEqual(g['run_boosts']['damage'], 12)
        self.assertEqual(len(g['bullets']), 4)
        self.assertEqual(g['enemies'][0].hp, enemy_hp)
        g['restart_game'](1, 'endless')
        self.assertEqual(g['score'], 0)
        self.assertEqual(g['run_boosts']['damage'], 0)
        g['restart_game']()

    def test_homing_impact_spawns_three_fragments(self):
        g = self.game
        enemy = self.solid_enemy()
        enemy.hp = 100
        g['bullets'].clear()
        shot = g['Bullet'](130, 130, homing=True)
        self.assertEqual(shot.damage, 5)
        self.assertTrue(shot.hit())
        self.assertEqual(enemy.hp, 95)
        self.assertEqual(len(g['bullets']), 3)
        self.assertTrue(all(b.homing and b.damage == 3 and b.homing_fragment
                            for b in g['bullets']))
        fragment = g['bullets'].pop()
        g['bullets'].clear()
        fragment.x = fragment.y = 130
        self.assertTrue(fragment.hit())
        self.assertEqual(enemy.hp, 92)
        self.assertEqual(g['bullets'], [])

    def test_fullscreen_preserves_complete_drawing_canvas(self):
        g = self.game
        canvas = g['screen']
        display = g['display_surface']
        original = g['fullscreen']
        try:
            with patch.object(g['pygame'].display, 'set_mode', return_value=display) as mode:
                g['toggle_fullscreen']()
                self.assertIs(g['screen'], canvas)
                self.assertEqual(g['fullscreen'], not original)
                g['draw_background']()
                g['toggle_fullscreen']()
                self.assertIs(g['screen'], canvas)
                self.assertEqual(mode.call_count, 2)
        finally:
            g['fullscreen'] = original

    def solid_enemy(self, x=120, y=120):
        g = self.game
        enemy = g['Enemy']()
        enemy.img = g['pygame'].Surface((20, 20), g['pygame'].SRCALPHA)
        enemy.img.fill((255, 255, 255))
        enemy.mask = g['pygame'].mask.from_surface(enemy.img)
        enemy.x, enemy.y = x, y
        g['enemies'][:] = [enemy]
        return enemy

    def test_burst_and_independent_cooldowns(self):
        g = self.game
        g['restart_game'](5)
        g['fire_bullets']('burst')
        self.assertEqual(len(g['bullets']), 100)
        self.assertTrue(all(b.homing and b.damage == 5 and b.color == g['PURPLE']
                            for b in g['bullets']))
        g['fire_bullets']('burst')
        self.assertEqual(len(g['bullets']), 100)
        g['fire_bullets']('homing')
        self.assertEqual(len(g['bullets']), 103)
        g['show_key_indicators']()

    def test_split_impact_across_grid_boundary(self):
        g = self.game
        self.solid_enemy()
        g['bullets'][:] = [g['Bullet'](128, 138, splitting=True)]
        g['enemy_bullets'][:] = [g['EnemyBullet'](128, 125, 0)]
        g['shou_bullet']()
        self.assertEqual(g['enemies'], [])
        self.assertEqual(g['enemy_bullets'], [])
        self.assertEqual(g['score'], 1)
        self.assertEqual(len(g['explosions']), 1)
        self.assertEqual(len(g['bullets']), 5)
        self.assertTrue(all(not b.splitting and b.damage == 1 for b in g['bullets']))

    def test_retarget_after_enemy_killed_in_same_frame(self):
        g = self.game
        dead = self.solid_enemy()
        live = g['Enemy']()
        live.x, live.y = 400, 400
        g['enemies'].append(live)
        bullet = g['Bullet'](300, 600, homing=True, target=dead)
        bullet.move([dead, live], {live})
        self.assertIs(bullet.target, live)

    def test_shared_art_does_not_change_friendly_bullets(self):
        g = self.game
        first = g['Bullet'](100, 100)
        second = g['Bullet'](200, 100)
        self.assertIs(first.img, second.img)
        g['EnemyBullet'](100, 100, 0)
        self.assertEqual(tuple(first.img.get_at((3, 9)))[:3], g['BLUE'])

    def test_spread_and_restart(self):
        g = self.game
        g['fire_bullets']('split')
        self.assertEqual(len(g['bullets']), 3)
        self.assertLess(g['bullets'][0].vx, 0)
        self.assertGreater(g['bullets'][2].vx, 0)
        g['fire_bullets']('burst')
        g['restart_game']()
        self.assertEqual(g['burst_ready_at'], 0)
        self.assertEqual(g['player_hp'], 200)
        self.assertEqual(g['bullets'], [])

    def test_strong_enemy_forward_volley_and_cooldown(self):
        g = self.game
        enemy = g['StrongEnemy']()
        speed = g['pygame'].Vector2(enemy.vx, enemy.vy).length()
        self.assertGreaterEqual(speed, 5)
        self.assertLessEqual(speed, 7)
        self.assertEqual(enemy.hp, 30)
        self.assertIsNot(enemy.aircraft, g['enemy_aircraft'])
        enemy.x = enemy.y = 300
        enemy.entered_screen = True
        for direction in ((0, 6), (6, 0), (0, -6), (-6, 0)):
            g['enemy_bullets'].clear()
            enemy.vx, enemy.vy = direction
            enemy.next_shot_at = 0
            enemy.shoot()
            self.assertEqual(len(g['enemy_bullets']), 4)
            self.assertEqual(len({(b.x, b.y) for b in g['enemy_bullets']}), 4)
            for bullet in g['enemy_bullets']:
                velocity = g['pygame'].Vector2(bullet.vx, bullet.vy)
                self.assertGreater(velocity.dot(direction), 0)
                self.assertAlmostEqual(velocity.cross(direction), 0, places=5)
            enemy.shoot()
            self.assertEqual(len(g['enemy_bullets']), 4)

    def test_both_spawn_events_and_game_over(self):
        g = self.game
        g['enemies'].clear()
        for event_type in (g['enemy_spawn_event'], g['strong_enemy_spawn_event']):
            g['handle_event'](g['pygame'].event.Event(event_type))
        self.assertEqual([type(e) for e in g['enemies']], [g['Enemy'], g['StrongEnemy']])
        self.assertEqual(g['strong_enemy_spawn_interval'], 2000)
        g['damage_player'](200)
        g['handle_event'](g['pygame'].event.Event(g['strong_enemy_spawn_event']))
        self.assertEqual(len(g['enemies']), 2)
        g['restart_game']()
        self.assertFalse(g['game_over'])

    def test_twenty_levels_and_four_bosses(self):
        g = self.game
        pg = g['pygame']
        for level in range(1, 21):
            g['restart_game'](level)
            if level % 5:
                self.assertGreater(g['level_target'](), 10 + (level - 1) * 5)
                g['fire_bullets']('burst')
                self.assertEqual(g['bullets'], [])
                self.assertEqual(g['burst_ready_at'], 0)
                g['score'] = g['level_target']() - 1
                g['update_level']()
                self.assertFalse(g['on_main_screen'])
                g['score'] += 1
                g['update_level']()
            else:
                boss, = g['enemies']
                hp = round((1000 + (level // 5 - 1) * 500) * (1 + max(0, level - 20) / 30))
                self.assertEqual(boss.hp, hp)
                self.assertEqual(boss.max_hp, hp)
                position = boss.x, boss.y
                boss.move()
                self.assertEqual((boss.x, boss.y), position)
                for event_type in (g['enemy_spawn_event'], g['strong_enemy_spawn_event']):
                    g['handle_event'](pg.event.Event(event_type))
                self.assertEqual(g['enemies'], [boss])
                boss.next_release_at = 0
                boss.shoot()
                self.assertEqual(len(g['enemies']), 4)
                g['show_level_status']()
                g['damage_enemy'](boss, hp - 1)
                self.assertFalse(g['on_main_screen'])
                g['damage_enemy'](boss, 1)
                self.assertEqual(g['game_won'], level == g['TOTAL_LEVELS'])
                self.assertEqual(g['game_over'], level == g['TOTAL_LEVELS'])
            self.assertIn(level, g['completed_levels'])
            self.assertEqual(g['on_main_screen'], level != g['TOTAL_LEVELS'])
        g['show_game_over']()
        g['return_to_main_screen']()
        g['show_main_screen']()
        self.assertTrue(all(g['level_color'](level) == g['GREEN'] for level in range(1, 21)))

    def test_main_screen_colors_selection_and_no_spawning(self):
        g = self.game
        pg = g['pygame']
        g['return_to_main_screen']()
        self.assertEqual(g['level_color'](1), g['BLUE'])
        self.assertEqual(g['level_color'](2), g['GRAY'])
        before = len(g['enemies'])
        g['handle_event'](pg.event.Event(g['enemy_spawn_event']))
        self.assertEqual(len(g['enemies']), before)
        def click(level):
            g['handle_event'](pg.event.Event(pg.MOUSEBUTTONDOWN, button=1,
                                           pos=g['level_button'](level).center))
        click(2)
        self.assertTrue(g['on_main_screen'])
        click(1)
        g['restart_game'](1, 'hard')
        self.assertTrue(g['on_main_screen'])
        g['restart_game'](1)
        g['score'] = g['level_target']()
        g['update_level']()
        g['restart_game'](1, 'hard')
        self.assertFalse(g['on_main_screen'])
        self.assertEqual(g['enemies'][0].hp, 30)
        g['return_to_main_screen']()
        self.assertEqual(g['current_level'], 2)
        click(2)
        g['restart_game'](2)
        self.assertEqual(g['current_level'], 2)
        self.assertEqual(g['score'], 0)
        g['handle_event'](pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
        self.assertTrue(g['settings_open'])
        self.assertFalse(g['on_main_screen'])

    def test_settings_pause_clock_and_inputs(self):
        g = self.game
        pg = g['pygame']
        with patch.object(pg.time, 'get_ticks', return_value=10000):
            before = g['game_ticks']()
            g['homing_ready_at'] = before + 3000
            g['enemies'][0].next_shot_at = before + 2000
            g['handle_event'](pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
        with patch.object(pg.time, 'get_ticks', return_value=20000):
            self.assertEqual(g['game_ticks'](), before)
            count = len(g['enemies'])
            g['handle_event'](pg.event.Event(g['enemy_spawn_event']))
            g['handle_event'](pg.event.Event(pg.KEYDOWN, key=pg.K_i))
            self.assertEqual(len(g['enemies']), count)
            self.assertEqual(g['bullets'], [])
            g['show_settings']()
            g['handle_event'](pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
            self.assertEqual(g['game_ticks'](), before)
            self.assertEqual(g['homing_ready_at'] - g['game_ticks'](), 3000)
            self.assertEqual(g['enemies'][0].next_shot_at - g['game_ticks'](), 2000)
        self.assertFalse(g['settings_open'])
        self.assertFalse(g['on_main_screen'])

    def test_settings_controls_and_main_screen_entry(self):
        g = self.game
        pg = g['pygame']
        def click(rect):
            g['handle_event'](pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        g['return_to_main_screen']()
        click(g['settings_button'])
        self.assertTrue(g['settings_open'])
        click(g['settings_control'](0, True))
        self.assertEqual(g['player_speed'], 6)
        for _ in range(15):
            click(g['settings_control'](1))
        self.assertEqual(g['background_brightness'], 20)
        click(g['settings_control'](2))
        self.assertFalse(g['effects_enabled'])
        g['draw_background']()
        g['show_settings']()
        click(g['settings_action'](0))
        self.assertFalse(g['settings_open'])
        self.assertFalse(g['on_main_screen'])
        g['restart_game'](5)
        g['open_settings']()
        click(g['settings_action'](1))
        self.assertTrue(g['on_main_screen'])
        self.assertFalse(g['settings_open'])
        self.assertEqual(g['player_speed'], 6)

    def test_save_and_restore_progress_and_settings(self):
        g = self.game
        g['completed_levels'].update(range(1, 11))
        g['player_speed'] = 8
        g['background_brightness'] = 60
        g['effects_enabled'] = False
        g['save_progress']()
        g['completed_levels'].clear()
        g['player_speed'] = 5
        g['background_brightness'] = 100
        g['effects_enabled'] = True
        g['load_progress']()
        g['return_to_main_screen']()
        self.assertEqual(g['completed_levels'], set(range(1, 11)))
        self.assertEqual(g['current_level'], 11)
        self.assertEqual(g['player_speed'], 8)
        self.assertEqual(g['background_brightness'], 60)
        self.assertFalse(g['effects_enabled'])
        self.assertFalse(g['SAVE_PATH'].with_suffix('.tmp').exists())

    def test_invalid_save_values_are_ignored_or_bounded(self):
        g = self.game
        g['SAVE_PATH'].write_text(
            '{"version": 1, "completed_levels": [1, 0, 51, true, "2"], '
            '"settings": {"player_speed": 99, "background_brightness": -2, '
            '"effects_enabled": "false"}}')
        g['load_progress']()
        self.assertEqual(g['completed_levels'], {1})
        self.assertEqual(g['player_speed'], 10)
        self.assertEqual(g['background_brightness'], 20)
        self.assertTrue(g['effects_enabled'])
        g['SAVE_PATH'].write_text('{broken')
        with patch('builtins.print'):
            g['load_progress']()
        self.assertEqual(g['completed_levels'], {1})

    def test_split_and_collision_do_not_remove_boss(self):
        g = self.game
        g['restart_game'](5)
        boss = g['Boss']()
        g['enemies'][:] = [boss]
        point = next((x, y) for y in range(boss.img.get_height())
                     for x in range(boss.img.get_width()) if boss.mask.get_at((x, y)))
        g['Bullet'](0, 0, splitting=True).explode((boss.x + point[0], boss.y + point[1]))
        self.assertIn(boss, g['enemies'])
        self.assertEqual(boss.hp, 999)
        boss.x, boss.y = g['playerX'] - 200, g['playerY'] - 150
        g['check_aircraft_collisions']()
        self.assertIn(boss, g['enemies'])


if __name__ == '__main__':
    unittest.main()
