"""Original default keyboard behavior and legacy-conflict regressions."""
import os
import unittest
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import pygame
import Red2 as game

class HotkeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.r=game.RedAlertGame()
    def setUp(self):
        self.r.skirmish=self.r.default_skirmish();self.r.reset();self.r.menu_page=None
    def key(self,key,mod=0):self.r.handle_key(pygame.event.Event(pygame.KEYDOWN,key=key,mod=mod,unicode=''))
    def test_m_cycles_units_instead_of_muting_music(self):
        before=self.r.music.muted;first=self.r.selected[0]
        self.key(pygame.K_n);self.assertIsNot(self.r.selected[0],first)
        self.key(pygame.K_m);self.assertIs(self.r.selected[0],first)
        self.assertEqual(self.r.music.muted,before)
    def test_space_jumps_to_event_without_pausing(self):
        self.r.last_radar_event=(1200,900);self.key(pygame.K_SPACE)
        self.assertEqual(self.r.camera_center,(1200,900));self.assertFalse(self.r.paused)
    def test_f9_f10_do_not_restart_or_open_menu(self):
        units=self.r.units;self.key(pygame.K_F9);self.key(pygame.K_F10)
        self.assertIs(self.r.units,units);self.assertIsNone(self.r.menu_page)
    def test_bookmark_and_team_double_press_center(self):
        self.r.camera_center=(1200,900);self.key(pygame.K_F2,pygame.KMOD_CTRL)
        self.r.camera_center=(800,600);self.key(pygame.K_F2)
        self.assertEqual(self.r.camera_center,(1200,900))
        self.r.units[0].update(x=1200,y=900);self.r.selected=[self.r.units[0]]
        self.key(pygame.K_1,pygame.KMOD_CTRL)
        self.r.camera_center=(800,600);self.key(pygame.K_1);self.key(pygame.K_1)
        self.assertEqual(self.r.camera_center,(1200,900))
    def test_c_cheers_and_does_not_cancel_construction(self):
        project=dict(kind='power',left=2,total=5,cost=250);self.r.constructions['structures']=project
        self.r.spawn(0,'infantry',500,500);unit=self.r.units[-1]
        self.key(pygame.K_c)
        self.assertIs(self.r.constructions['structures'],project)
        self.assertGreater(unit['cheer_until'],self.r.elapsed)
    def test_b_beacon_and_d_transport_unload(self):
        self.key(pygame.K_b);self.assertEqual(self.r.mode,'beacon')
        self.r.spawn(0,'battle_fortress',600,600);host=self.r.units[-1]
        self.r.spawn(0,'infantry',643,630);unit=self.r.units[-1]
        self.r.order_structure_entry(unit,host);self.r.update_structure_order(unit,.1)
        self.r.selected=[host];self.key(pygame.K_d)
        self.assertFalse(host.get('occupants'))
        self.assertTrue(any(unit is u for u in self.r.units))
    def test_waypoints_wait_for_z_release(self):
        unit=self.r.selected[0];unit['target']=None
        self.key(pygame.K_z)
        self.assertTrue(self.r.original_order_click((600,600),0))
        self.assertTrue(self.r.original_order_click((900,800),0))
        self.assertIsNone(unit['target'])
        self.r.finish_waypoints()
        self.assertEqual(unit['target'],(600,600));self.assertEqual(unit['waypoints'],[(900,800)])
    def test_ctrl_attack_alt_move_and_guard_escort(self):
        unit=self.r.selected[0]
        self.assertTrue(self.r.original_order_click((800,600),pygame.KMOD_CTRL));self.assertTrue(unit['force_fire'])
        self.assertTrue(self.r.original_order_click((900,700),pygame.KMOD_ALT));self.assertTrue(unit['force_move'])
        self.r.spawn(0,'tank',700,500);escort=self.r.units[-1]
        self.r.original_order_click((700,500),pygame.KMOD_CTRL|pygame.KMOD_ALT)
        self.assertIs(unit['escort_target'],escort)
    def test_tab_diplomacy_and_alliance_changes_hostility(self):
        self.key(pygame.K_TAB);self.assertEqual(self.r.menu_page,'diplomacy')
        self.assertTrue(game.hostile(0,1));self.r.toggle_alliance(1);self.assertFalse(game.hostile(0,1))
        self.r.toggle_alliance(1);self.assertTrue(game.hostile(0,1))
    def test_esc_options_and_p_select_all(self):
        self.key(pygame.K_p)
        self.assertEqual(len(self.r.selected),sum(u['side']==0 for u in self.r.units))
        self.key(pygame.K_ESCAPE);self.assertEqual(self.r.menu_page,'main')

if __name__=='__main__':unittest.main()
