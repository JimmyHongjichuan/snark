"""Behavioral integration checks for interactive YR buildings."""
import os
import unittest
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import pygame
import Red2 as game
from yr_building_systems import SUPERWEAPONS

class BuildingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.r=game.RedAlertGame()
    def setUp(self):
        self.r.skirmish=self.r.default_skirmish();self.r.reset()
        self.r.units=[];self.r.buildings=[]
        for base in self.r.bases:base['deployed']=True
        for ai in self.r.enemy_ais.values():ai['think']=10000
    def building(self,kind,side=0,x=600,y=600):
        b=dict(kind=kind,side=side,x=x,y=y,hp=self.r.BUILDINGS[kind][1],cooldown=0)
        self.r.buildings.append(b);return b
    def unit(self,kind='tank',side=0,x=658,y=630):
        self.r.spawn(side,kind,x,y);return self.r.units[-1]
    def test_tank_bunker_admits_one_vehicle_and_ejects(self):
        host=self.building('tank_bunker');tank=self.unit();other=self.unit()
        self.assertTrue(self.r.order_structure_entry(tank,host))
        self.r.update_structure_order(tank,.1)
        self.assertFalse(any(tank is u for u in self.r.units))
        self.assertFalse(self.r.can_enter_structure(other,host))
        self.assertFalse(self.r.can_enter_structure(self.unit('infantry'),host))
        self.r.eject_structure(host)
        self.assertTrue(any(tank is u for u in self.r.units))
        self.assertNotIn('container',tank)
    def test_bunker_gun_and_destroyed_host_release(self):
        host=self.building('tank_bunker');tank=self.unit();enemy=self.unit(side=1,x=700)
        self.r.order_structure_entry(tank,host);self.r.update_structure_order(tank,.1)
        hp=enemy['hp'];self.r.update_building_functions(.1)
        self.assertLess(enemy['hp'],hp)
        host['hp']=0;self.r.update_building_functions(.1)
        self.assertTrue(any(tank is u for u in self.r.units))
        self.assertLess(tank['hp'],game.UNIT_SPECS['tank']['hp'])
    def test_battle_bunker_rejects_tanks(self):
        b=self.building('battle_bunker')
        self.assertFalse(self.r.can_enter_structure(self.unit(),b))
        self.assertTrue(self.r.can_enter_structure(self.unit('infantry'),b))
    def test_grinder_consumes_unit_and_refunds(self):
        b=self.building('grinder');u=self.unit();before=self.r.money
        self.r.order_structure_entry(u,b);self.r.update_structure_order(u,.1)
        self.assertEqual(u['hp'],0)
        self.assertEqual(self.r.money,before+u['cost'])
    def test_slave_miner_can_pack_move_and_mine_without_refinery(self):
        game.SIDE_FACTIONS[0]='尤里'
        miner=self.unit('harvester',x=600,y=600)
        self.r.ore=[[650,640,600]]
        before=self.r.money
        for _ in range(160):self.r.update(.1)
        self.assertGreater(self.r.money,before)
        self.assertTrue(any(u.get('slave_owner') is miner for u in self.r.units))
        self.r.selected=[miner];self.r.command((850,700))
        self.assertFalse(miner['miner_deployed'])
        self.assertFalse(any(u.get('slave_owner') is miner for u in self.r.units))
        old=miner['x']
        for _ in range(20):self.r.update(.1)
        self.assertGreater(miner['x'],old)
        self.r.handle_key(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_d,mod=0))
        self.assertTrue(miner['miner_deployed'])
    def test_industrial_discount_and_exact_cancellation_refund(self):
        self.building('industrial_plant');self.building('factory')
        before=self.r.money;self.r.buy('tank')
        self.assertEqual(before-self.r.money,225)
        self.assertEqual(self.r.unit_queues['vehicles'][0][2],225)
    def test_superweapon_requires_charge_and_iron_curtain_expires(self):
        b=self.building('iron_curtain');u=self.unit()
        self.assertFalse(self.r.activate_superweapon(b,(u['x'],u['y'])))
        b['charge']=SUPERWEAPONS['iron_curtain']
        self.assertTrue(self.r.activate_superweapon(b,(u['x'],u['y'])))
        hp=u['hp'];game.deal_damage(u,50);self.assertEqual(u['hp'],hp)
        self.r.elapsed+=31;self.r.update_building_functions(.1)
        game.deal_damage(u,50);self.assertLess(u['hp'],hp)
    def test_psychic_tower_control_and_release(self):
        b=self.building('psychic_tower');u=self.unit(side=1)
        self.r.update_building_functions(.1);self.assertEqual(u['side'],0)
        b['hp']=0;self.r.update_building_functions(.1)
        self.assertEqual(u['side'],1)
    def test_satellite_reveals_map_and_gap_restores_shroud(self):
        self.building('spy_satellite');self.r.refresh_visibility()
        self.assertTrue(self.r.visible(2000,1400))
        self.building('gap_generator',side=1,x=2000,y=1400)
        self.r.refresh_visibility();self.assertFalse(self.r.visible(2000,1400))
    def test_transport_remains_selectable_and_accepts_vehicles(self):
        host=self.unit('amphibious',x=600,y=600);tank=self.unit()
        self.assertTrue(self.r.can_enter_structure(tank,host))
        self.r.camera_center=(600,600);self.r.selected=[]
        pos=self.r.project(host['x'],host['y'])[0]
        self.r.drag=pos;self.r.finish_left_click(pos)
        self.assertTrue(any(host is u for u in self.r.selected))
    def test_bioreactor_garrison_increases_power(self):
        game.SIDE_FACTIONS[0]='尤里'
        host=self.building('power');u=self.unit('initiate')
        before=self.r.power()[0]
        self.r.order_structure_entry(u,host);self.r.update_structure_order(u,.1)
        self.assertGreater(self.r.power()[0],before)
        self.r.eject_structure(host)
        self.assertEqual(self.r.power()[0],before)

    def test_all_superweapons_activate(self):
        for kind in SUPERWEAPONS:
            b=self.building(kind);b['charge']=SUPERWEAPONS[kind]
            for _ in range(4):self.building('nuclear')
            u=self.unit();self.r.selected=[u]
            self.assertTrue(self.r.activate_superweapon(b,(700,700)),kind)
            self.assertEqual(b['charge'],0)

if __name__=='__main__':unittest.main()
