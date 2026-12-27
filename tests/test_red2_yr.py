"""Headless integration checks for the Yuri's Revenge conversion."""
import os
import unittest
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import pygame
import Red2 as game
import yr_content as content


class YuriConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game=game.RedAlertGame()

    def setUp(self):
        self.r=self.game
        self.r.skirmish=self.r.default_skirmish()
        self.r.reset()

    def test_terror_drone_infests_and_releases_destroyed_vehicle(self):
        r=self.r
        r.spawn(0,'terror_drone',600,600)
        r.spawn(1,'tank',610,600)
        drone,vehicle=r.units[-2:]
        drone['attack']=vehicle
        self.assertTrue(r.update_special_unit(drone,.1))
        self.assertIs(vehicle['parasite'],drone)
        self.assertFalse(game.can_hit(vehicle,drone))
        hp=vehicle['hp']
        r.update_special_unit(vehicle,1)
        self.assertLess(vehicle['hp'],hp)
        vehicle['hp']=0
        r.update_special_unit(drone,.1)
        self.assertNotIn('infesting',drone)
        self.assertNotIn('parasite',vehicle)

    def test_powered_depot_clears_parasite(self):
        r=self.r
        r.spawn(0,'tank',600,600)
        r.spawn(1,'terror_drone',600,600)
        vehicle,drone=r.units[-2:]
        vehicle['parasite']=drone
        drone['infesting']=vehicle
        r.buildings.append(dict(kind='service_depot',side=0,x=600,y=600,hp=1000,cooldown=0))
        r.buildings.append(dict(kind='power',side=0,x=800,y=800,hp=1000,cooldown=0))
        r.update(.01)
        self.assertNotIn('parasite',vehicle)
        self.assertLessEqual(drone['hp'],0)

    def test_miner_finishes_partial_unload(self):
        r=self.r
        r.spawn(0,'harvester',660,640)
        miner=r.units[-1]
        miner.update(cargo=100,mining_state='卸矿',chrono_used=True)
        r.buildings.append(dict(kind='refinery',side=0,x=600,y=600,hp=1000,cooldown=0))
        r.update(.1)
        self.assertAlmostEqual(miner['cargo'],76)
        r.update(.1)
        self.assertAlmostEqual(miner['cargo'],52)
        for _ in range(3):r.update(.1)
        self.assertEqual(miner['cargo'],0)
        self.assertEqual(miner['mining_state'],'寻矿')

    def test_veterancy_uses_destroyed_value_for_infantry(self):
        unit=dict(kind='infantry',side=0,hp=100,kills=0,xp=0)
        cost=game.UNIT_SPECS['infantry']['cost']
        unit['xp']=cost*3-1
        self.assertEqual(game.tank_rank(unit),0)
        victim=dict(kind='infantry',side=1,hp=1)
        game.deal_damage(victim,10,unit)
        self.assertEqual(game.tank_rank(unit),1)
        unit['xp']=cost*6
        self.assertEqual(game.tank_rank(unit),2)
        unit.update(xp=0,kills=100)
        self.assertEqual(game.tank_rank(unit),0)
        miner=dict(kind='harvester',xp=999999)
        self.assertEqual(game.tank_rank(miner),0)
        surface=pygame.Surface((40,40),pygame.SRCALPHA)
        unit['xp']=cost*6
        game.draw_rank_insignia(surface,unit,20,5)
        self.assertIsNotNone(surface.get_bounding_rect())

    def test_national_rosters_hide_technology_and_use_valid_icons(self):
        for faction,countries in game.COUNTRIES.items():
            self.r.skirmish['players'][0]['country']=countries[0]
            self.r.reset()
            self.assertEqual(self.r.available_roster(0,'infantry'),[])
            self.r.bases[0]['deployed']=True
            self.assertEqual(self.r.available_roster(0,'structures'),['power'])
            for kind in self.r.BUILDINGS:
                self.r.buildings.append(dict(kind=kind,side=0,x=600,y=600,hp=500,cooldown=0))
            for category in ('infantry','vehicles','structures','defenses'):
                for kind in self.r.available_roster(0,category):
                    path=content.icon_path(faction,kind)
                    self.assertIsNotNone(path,(faction,kind))
                    self.assertTrue(path.is_file(),(faction,kind))
                self.r.sidebar_tab=category
                self.r.draw()

    def test_control_is_released_when_controller_dies(self):
        self.r.spawn(0,'yuri_clone',900,500);controller=self.r.units[-1]
        self.r.spawn(1,'infantry',920,500);target=self.r.units[-1]
        self.r.update_special_unit(controller,.1)
        self.assertEqual(target['side'],0)
        controller['hp']=0
        self.r.update_special_unit(target,.1)
        self.assertEqual(target['side'],1)
        self.assertNotIn('controller',target)

    def test_naval_movement_stays_in_sea(self):
        self.r.spawn(0,'boomer',400,90);ship=self.r.units[-1]
        for _ in range(50):self.r.move_unit(ship,(450,600),10)
        self.assertLessEqual(ship['y'],140)
        self.assertGreaterEqual(ship['y'],20)
        self.assertTrue(self.r.find_path((250,250),(400,400)))

    def test_all_supplied_images_decode(self):
        paths=list(content.ICON_ROOT.rglob('*.png'))
        self.assertEqual(len(paths),197)
        for path in paths:
            image=pygame.image.load(str(path))
            self.assertGreater(image.get_width(),0)
        self.r.menu_action('icons')
        for page in range(4):
            self.r.icon_page=page;self.r.draw_icon_library()


if __name__=='__main__':unittest.main()
