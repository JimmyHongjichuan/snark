"""Behavioral checks for large-map, faction-aware computer players."""
import os
import unittest
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import Red2 as game

class EnemyAITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.r=game.RedAlertGame()
    def setUp(self):
        self.r.skirmish=self.r.default_skirmish();self.r.reset()
    def add_building(self,kind,side=1,x=None,y=None):
        base=self.r.bases[side]
        b=dict(kind=kind,side=side,x=base['x']+120 if x is None else x,y=base['y']+120 if y is None else y,hp=self.r.BUILDINGS[kind][1],cooldown=0)
        self.r.buildings.append(b);return b
    def test_every_spawn_has_valid_local_build_site(self):
        self.r.skirmish['count']=8;self.r.reset()
        for side in range(1,9):
            self.r.bases[side]['deployed']=True
            pos=self.r.ai_build_position(side,'power')
            self.assertIsNotNone(pos,side)
            self.assertLess(game.math.dist(pos,(self.r.bases[side]['x'],self.r.bases[side]['y'])),240)
    def test_all_factions_progress_from_empty_base(self):
        for country in ('美国','苏联','尤里'):
            self.r.skirmish['players'][1]['country']=country;self.r.reset()
            base=self.r.bases[1];base['deployed']=True
            ai=self.r.enemy_ais[1]
            # Advance construction planning without accelerating combat or granting money.
            for i in range(160):
                self.r.elapsed=i
                self.r.update_ai_enemy(1,ai,1)
            owned={b['kind'] for b in self.r.buildings if b['side']==1}
            self.assertTrue({'power','refinery','barracks','factory','radar'}<=owned,(country,owned))
            self.assertGreaterEqual(ai['money'],0)
    def test_parallel_infantry_and_vehicle_queues(self):
        self.r.bases[1]['deployed']=True
        for kind in ('power','refinery','barracks','factory'):self.add_building(kind)
        ai=self.r.enemy_ais[1];self.r.update_ai_enemy(1,ai,.1)
        self.assertIsNotNone(ai['production_lines']['infantry'])
        self.assertIsNotNone(ai['production_lines']['vehicles'])
        self.assertLess(ai['money'],10000)
    def test_attack_orders_target_hostiles_not_team_mates(self):
        self.r.skirmish['count']=2;self.r.reset()
        for side in (1,2):self.r.bases[side]['deployed']=True
        ai=self.r.enemy_ais[1];ai['attack_in']=0
        for i in range(6):self.r.spawn(1,'tank',1300+i*35,450)
        self.r.update_ai_enemy(1,ai,.1)
        assault=[u for u in self.r.units if u['side']==1 and u.get('role')=='attack']
        self.assertTrue(assault)
        self.assertTrue(all(u['target']==(self.r.bases[0]['x'],self.r.bases[0]['y']) for u in assault))
    def test_enemy_orders_result_in_actual_damage(self):
        self.r.units=[]
        for b in self.r.bases:b['deployed']=True
        self.r.spawn(0,'tank',600,400);victim=self.r.units[-1]
        self.r.spawn(1,'tank',500,400)
        before=victim['hp']
        self.r.update(.1)
        self.assertLess(victim['hp'],before)
    def test_detected_aircraft_prioritizes_anti_air(self):
        self.r.skirmish['players'][1]['country']='苏联';self.r.reset()
        self.r.bases[1]['deployed']=True
        for k in ('power','refinery','factory','barracks','radar'):self.add_building(k)
        self.r.spawn(0,'rocketeer',1000,300);air=self.r.units[-1]
        kind=self.r.ai_choose_unit(1,'infantry',self.r.enemy_ais[1],[],[air])
        self.assertTrue(game.UNIT_SPECS[kind]['aa'])

    def test_producer_loss_refunds_actual_paid_price(self):
        self.r.bases[1]['deployed']=True
        ai=self.r.enemy_ais[1];ai['think']=1000
        ai['production_lines']={'infantry':None,'vehicles':dict(kind='tank',cost=225,left=1)}
        before=ai['money'];self.r.update_ai_enemy(1,ai,.1)
        self.assertEqual(ai['money'],before+225)
        self.assertIsNone(ai['production_lines']['vehicles'])

if __name__=='__main__':unittest.main()
