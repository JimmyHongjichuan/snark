"""Faction-aware RTS opponent using the same economy and technology as the player."""
import math
import random
import pygame
from yr_building_systems import SUPERWEAPONS

class EnemyAI:
    def ai_build_position(self,side,kind):
        anchors=[b for b in [self.bases[side]]+self.buildings if b.get('side',side)==side and b['hp']>0 and b.get('deployed',True)]
        blockers=[self.building_rect(b).inflate(8,8) for b in self.buildings+self.bases if b['hp']>0 and b.get('deployed',True)]
        units=[pygame.Rect(u['x']-14,u['y']-14,28,28) for u in self.units if u['hp']>0 and not self.unit_rules[u['kind']].get('air')]
        base=self.bases[side]
        enemies=[b for i,b in enumerate(self.bases) if self.are_hostile(side,i)]
        enemy=min(enemies,key=lambda b:math.dist((b['x'],b['y']),(base['x'],base['y'])),default=base)
        angle=math.atan2(enemy['y']-base['y'],enemy['x']-base['x'])
        front=kind in ('turret','tesla','flak_cannon','gattling_cannon','psychic_tower','prism_tower','tank_bunker','grand_cannon_defense')
        preferred=(base['x']+math.cos(angle)*(130 if front else -50),base['y']+math.sin(angle)*(130 if front else -50))
        candidates=[];seen=set()
        for anchor in anchors:
            aw,ah=self.FOOTPRINTS[anchor.get('kind','hq')];w,h=self.FOOTPRINTS[kind]
            for gap in (20,40,60):
                for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
                    pos=self.snap_building((anchor['x']+dx*((aw+w)/2+gap),anchor['y']+dy*((ah+h)/2+gap)),kind)
                    if pos in seen:continue
                    seen.add(pos);rect=self.building_rect(dict(kind=kind,x=pos[0],y=pos[1]))
                    if not pygame.Rect(15,165,self.map_width-30,self.map_height-180).contains(rect):continue
                    if kind=='shipyard' and not 180<=pos[1]<=240:continue
                    if any(rect.colliderect(r) for r in blockers+units):continue
                    # Same maximum edge-to-edge expansion radius used by player placement.
                    if not any(math.hypot(max(0,abs(pos[0]-a['x'])-(w+self.FOOTPRINTS[a.get('kind','hq')][0])/2),max(0,abs(pos[1]-a['y'])-(h+self.FOOTPRINTS[a.get('kind','hq')][1])/2))<=80 for a in anchors):continue
                    candidates.append((math.dist(pos,preferred),pos))
        return min(candidates)[1] if candidates else None

    def ai_choose_building(self,side,category,ai,army,known):
        available=self.available_roster(side,category)
        owned=[b for b in self.buildings if b['side']==side and b['hp']>0]
        counts={kind:sum(b['kind']==kind for b in owned) for kind in available}
        supply,demand=self.enemy_power(side)
        if category=='structures':
            if supply<demand+75 and 'power' in available:return 'power'
            priorities=['power','refinery','barracks','factory','radar']
            if self.faction_rules[side]=='盟军':priorities+=['airfield']
            if self.elapsed>75:priorities+=['battlelab']
            if self.elapsed>110:
                priorities+=['cloning_vats','industrial_plant','ore_purifier','service_depot','robot_control','nuclear']
            for kind in priorities:
                if kind in available and not counts[kind]:return kind
            return None
        air=any(self.unit_rules[u['kind']].get('air') for u in known)
        if air:
            for kind in ('flak_cannon','gattling_cannon'):
                if kind in available and counts[kind]<2:return kind
        if self.elapsed>180 and ai['money']>5500:
            for kind in SUPERWEAPONS:
                if kind in available and not counts.get(kind):return kind
        current=sum(b['kind'] in self.ai_defenses for b in owned)
        if current>=min(5,1+len(army)//6):return None
        for kind in ('tank_bunker','battle_bunker'):
            if kind in available and not counts.get(kind) and len(army)>=5:return kind
        for kind in ('psychic_tower','prism_tower','tesla','gattling_cannon','turret'):
            if kind in available and counts[kind]<2:return kind
        if self.elapsed>180:
            for kind in SUPERWEAPONS:
                if kind in available and not counts.get(kind):return kind
        return None

    def ai_choose_unit(self,side,line,ai,army,known):
        eligible=self.available_roster(side,line)
        eligible=[k for k in eligible if not self.unit_rules[k].get('naval') and k not in ('amphibious','nighthawk','mcv','spy','slave_miner','slave')]
        counts=lambda k:sum(u['kind']==k and u['side']==side and u['hp']>0 for u in self.units)
        miners=counts('harvester')
        if line=='vehicles' and miners<2 and 'harvester' in eligible:return 'harvester'
        if len(army)>=ai.get('army_limit',30):return None
        air=any(self.unit_rules[u['kind']].get('air') for u in known)
        preferred=[]
        if air:preferred+=['gattling_tank','ifv','flak_track','flak_soldier','guardian']
        if line=='infantry':
            preferred+=['yuri_clone','virus','tesla_soldier','rocketeer','guardian','brute','initiate','infantry']
        else:
            preferred+=['mastermind','magnetron','prism','apocalypse','v3','mirage','lasher','tank','floating_disc','kirov','harrier']
        special=self.national_units.get(self.country_rules.get(side))
        if special and counts(special)<2:preferred.insert(5 if air else 0,special)
        for kind in preferred:
            if kind in eligible and counts(kind)<(2 if kind in ('yuri_clone','virus','mastermind','magnetron','v3','prism','apocalypse','kirov','floating_disc','harrier') else 5):
                limit=self.unit_rules[kind].get('build_limit')
                if not limit or counts(kind)<limit:return kind
        pool=[k for k in eligible if self.unit_rules[k]['damage']>0 and k!='harvester' and (not self.unit_rules[k].get('build_limit') or not counts(k))]
        return random.choice(pool) if pool else None

    def update_ai_enemy(self,side,ai,dt):
        base=self.bases[side]
        if base['hp']<=0:return
        ai.setdefault('army_limit',18 if ai.get('speed',1)<1 else 42 if ai.get('speed',1)>1 else 30)
        ai.setdefault('construction_lines',{'structures':None,'defenses':None})
        ai.setdefault('production_lines',{'infantry':None,'vehicles':None})
        if not base.get('deployed',True):
            mcv=next((u for u in self.units if u['side']==side and u['kind']=='mcv' and u['hp']>0),None)
            if mcv and self.elapsed>=2:
                if not self.deploy_mcv(mcv):
                    destination=(max(120,min(self.map_width-120,base['x']+80)),max(220,min(self.map_height-120,base['y']+80)))
                    mcv['target']=destination
            return
        powered=self.structure_powered(side)
        rate=(1 if powered else .35)*ai.get('speed',1)
        for category,project in list(ai['construction_lines'].items()):
            if not project:continue
            project['left']=max(0,project['left']-dt*rate)
            if project['left']>0:continue
            pos=self.ai_build_position(side,project['kind'])
            if not pos:
                project['blocked']=project.get('blocked',0)+dt
                if project['blocked']>15:
                    self.side_money(side,project['cost']);ai['construction_lines'][category]=None
                continue
            kind=project['kind']
            self.buildings.append(dict(kind=kind,x=pos[0],y=pos[1],side=side,hp=self.BUILDINGS[kind][1],cooldown=0,born=self.elapsed))
            if kind=='refinery':self.spawn(side,'harvester',pos[0]+60,pos[1]+40)
            ai['construction_lines'][category]=None
        owned={b['kind'] for b in self.buildings if b['side']==side and b['hp']>0}
        for line,job in list(ai['production_lines'].items()):
            if not job:continue
            spec=self.unit_rules[job['kind']]
            if spec['producer'] not in owned:
                self.side_money(side,job['cost']);ai['production_lines'][line]=None;continue
            job['left']-=dt*rate
            if job['left']>0:continue
            producer=next(b for b in self.buildings if b['side']==side and b['kind']==spec['producer'] and b['hp']>0)
            copies=2 if line=='infantry' and 'cloning_vats' in owned and not spec.get('build_limit') else 1
            for _ in range(copies):
                self.spawn(side,job['kind'],producer['x']+65,producer['y']+45)
                self.units[-1]['role']='reserve'
            ai['production_lines'][line]=None
        ai['construction']=next((p for p in ai['construction_lines'].values() if p),None)
        ai['production']=next((p for p in ai['production_lines'].values() if p),None)
        for b in [base]+[b for b in self.buildings if b['side']==side and b['hp']>0]:
            maximum=1600 if b is base else self.BUILDINGS[b['kind']][1]
            if b['hp']<maximum*.7 and ai['money']>500:
                amount=min(dt*22,maximum-b['hp']);b['hp']+=amount;self.side_money(side,-amount*.5)
        ai['think']-=dt;ai['attack_in']-=dt
        if ai['think']>0:return
        ai['think']=ai.get('reaction',1)
        army=[u for u in self.units if u['side']==side and u['hp']>0 and u['kind'] not in ('harvester','mcv','slave')]
        scouts=army+[base]+[b for b in self.buildings if b['side']==side and b['hp']>0]
        visible=lambda target:any(math.dist((target['x'],target['y']),(scout['x'],scout['y']))<260 for scout in scouts)
        known=[u for u in self.units if u['hp']>0 and self.are_hostile(side,u['side']) and visible(u)]
        assets=[base]+[b for b in self.buildings if b['side']==side and b['hp']>0]
        threats=[u for u in known if any(math.dist((u['x'],u['y']),(b['x'],b['y']))<330 for b in assets)]
        for b in self.buildings+self.bases:
            if b['hp']>0 and self.are_hostile(side,b.get('side',0)) and visible(b) and not any(b is seen for seen in ai['discovered']):ai['discovered'].append(b)
        ai['discovered']=[b for b in ai['discovered'] if b['hp']>0 and self.are_hostile(side,b.get('side',0)) and any(b is live for live in self.buildings+self.bases)]
        for category in ('structures','defenses'):
            if ai['construction_lines'][category]:continue
            kind=self.ai_choose_building(side,category,ai,army,known)
            if kind and ai['money']>=self.BUILDINGS[kind][0]+(0 if kind in ('power','refinery') else 300) and self.ai_build_position(side,kind):
                cost=self.BUILDINGS[kind][0];self.side_money(side,-cost);ai['spent']+=cost
                ai['construction_lines'][category]=dict(kind=kind,left=cost/55,cost=cost)
        for line in ('infantry','vehicles'):
            if ai['production_lines'][line]:continue
            kind=self.ai_choose_unit(side,line,ai,army,known)
            if not kind:continue
            cost=self.production_price(kind,side)
            if ai['money']>=cost:
                self.side_money(side,-cost);ai['spent']+=cost
                ai['production_lines'][line]=dict(kind=kind,left=self.unit_rules[kind]['time']*cost/max(1,self.unit_rules[kind]['cost']),cost=cost)
        reserves=[u for u in army if u.get('role')!='attack']
        if ai['attack_in']<=0 and len(army)>=6:
            for u in reserves[2:]:u['role']='attack'
            ai['attack_in']=ai.get('attack_interval',55)
        destinations=[b for b in ai['discovered'] if self.are_hostile(side,b.get('side',0))]
        if not destinations:destinations=[b for i,b in enumerate(self.bases) if b['hp']>0 and self.are_hostile(side,i)]
        priority=lambda b:{'refinery':0,'power':1,'factory':2,'barracks':3}.get(b.get('kind'),4)
        for host in self.buildings:
            if host['side']!=side or host['hp']<=0 or host['kind'] not in ('tank_bunker','battle_bunker'):continue
            if any(u.get('entry_target') is host for u in army):continue
            candidate=next((u for u in army if u.get('role') not in ('attack','scout') and not u.get('entry_target') and self.can_enter_structure(u,host)),None)
            if candidate:self.order_structure_entry(candidate,host)
        for index,u in enumerate(army):
            if u.get('entry_target') or u.get('returning'):continue
            if threats:
                target=min(threats,key=lambda t:math.dist((u['x'],u['y']),(t['x'],t['y'])))
                if not self.unit_rules[target['kind']].get('air') or self.unit_rules[u['kind']]['aa']:
                    u.update(attack=target,target=(target['x'],target['y']),attack_move=True);continue
            if u.get('role')=='attack' or index==0 and not threats:
                if destinations:
                    target=min(destinations,key=lambda b:(priority(b),math.dist((u['x'],u['y']),(b['x'],b['y']))))
                    nearby=[t for t in known if not self.unit_rules[t['kind']].get('air') or self.unit_rules[u['kind']]['aa']]
                    u.update(attack=min(nearby,key=lambda t:math.dist((u['x'],u['y']),(t['x'],t['y']))) if nearby else None,target=(target['x'],target['y']),attack_move=True)
                    u['role']='attack' if u.get('role')=='attack' else 'scout'
            else:
                u.update(attack=None,attack_move=False,target=(max(30,min(self.map_width-30,base['x']+70+(index%3)*35)),max(180,min(self.map_height-30,base['y']+80+(index//3%3)*35))))
        for b in self.buildings:
            if b['side']!=side or b['hp']<=0 or b.get('kind') not in SUPERWEAPONS or b.get('charge',0)<SUPERWEAPONS[b['kind']]:continue
            if b['kind']=='iron_curtain' and army:
                target=army[0];self.activate_superweapon(b,(target['x'],target['y']))
            elif destinations and b['kind']!='chronosphere':
                target=destinations[0];self.activate_superweapon(b,(target['x'],target['y']))
        ai['stage']='基地防御' if threats else '进攻' if any(u.get('role')=='attack' for u in army) else '侦察与集结'
