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
