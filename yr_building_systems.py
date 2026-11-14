"""Interactive building systems; rules are supplied by the host game class."""
import math

SUPERWEAPONS={'chronosphere':180,'iron_curtain':180,'genetic_mutator':180,'weather_control':300,'nuclear_silo':300,'psychic_dominator':300}
CONTAINERS={'tank_bunker':1,'battle_bunker':5,'battle_fortress':5,'nighthawk':5,'amphibious':12,'power':5,'tesla':2}

class BuildingSystems:
    def side_money(self,side,delta=0):
        if side==0:
            self.money=max(0,self.money+delta);return self.money
        ai=getattr(self,'enemy_ais',{}).get(side)
        if ai:
            ai['money']=max(0,ai['money']+delta);return ai['money']
        return 0

    def structure_powered(self,side):
        supply,demand=self.power() if side==0 else self.enemy_power(side)
        return supply>=demand

    def can_enter_structure(self,unit,host):
        if host['hp']<=0 or host['side']!=unit['side'] or host is unit:return False
        kind=host['kind'];spec=self.unit_rules[unit['kind']]
        if kind=='grinder':return not spec.get('air') and not spec.get('naval')
        if kind not in CONTAINERS:return False
        weight=lambda u:1 if self.unit_rules[u['kind']]['producer']=='barracks' else 3
        capacity_used=sum(weight(u) for u in host.get('occupants',[])) if kind=='amphibious' else len(host.get('occupants',[]))
        if capacity_used+(weight(unit) if kind=='amphibious' else 1)>CONTAINERS[kind]:return False
        infantry=spec['producer']=='barracks'
        if kind=='power':return self.faction_rules.get(host['side'])=='尤里' and infantry
        if kind=='tesla':return unit['kind']=='tesla_soldier'
        if kind=='amphibious':return not spec.get('air') and not spec.get('naval') and unit['kind'] not in ('kirov',)
        if kind=='tank_bunker':return not infantry and spec['producer']=='factory' and spec['damage']>0 and not spec.get('air') and not spec.get('naval') and unit['kind'] not in ('mastermind','terror_drone','chaos_drone','battle_fortress')
        return infantry and unit['kind'] not in ('brute',)

    def order_structure_entry(self,unit,host):
        if not self.can_enter_structure(unit,host):return False
        unit.update(entry_target=host,target=None,attack=None,attack_move=False)
        return True

    def update_structure_order(self,unit,dt):
        host=unit.get('entry_target')
        if host is None:return False
        if not self.can_enter_structure(unit,host):unit.pop('entry_target',None);return False
        point=(host['x']+self.FOOTPRINTS.get(host['kind'],(50,50))[0]/2+18,host['y']+30)
        if math.dist((unit['x'],unit['y']),point)>35:
            self.move_unit(unit,point,dt*self.unit_rules[unit['kind']]['speed']);return True
        unit.pop('entry_target',None)
        self.action_effects.append(dict(kind='enter',x=host['x'],y=host['y'],born=self.elapsed,duration=.7,unit=dict(unit)))
        self.play_unit_voice(unit,'deploy')
        if host['kind']=='grinder':
            self.side_money(unit['side'],unit.get('cost',self.unit_rules[unit['kind']]['cost']))
            unit['hp']=0
        else:
            host.setdefault('occupants',[]).append(unit)
            unit.update(container=host,target=None,attack=None)
            if not any(host is h for h in self.container_hosts):self.container_hosts.append(host)
            self.units=[u for u in self.units if u is not unit]
        self.selected=[u for u in self.selected if u is not unit]
        return True

    def eject_structure(self,host,damaged=False):
        occupants=host.pop('occupants',[])
        for i,unit in enumerate(occupants):
            unit.pop('container',None)
            self.action_effects.append(dict(kind='exit',x=host['x'],y=host['y'],born=self.elapsed,duration=.7))
            unit.update(x=max(25,min(self.map_width-25,host['x']+70+(i%3)*25)),y=max(180,min(self.map_height-25,host['y']+60+(i//3)*25)),target=None,attack=None)
            unit.pop('route_key',None);unit.pop('render_x',None);unit.pop('render_y',None)
            if damaged:unit['hp']*=.5
            if unit['hp']>0 and not any(unit is u for u in self.units):self.units.append(unit)
        return occupants

    def update_building_functions(self,dt):
        now=self.elapsed
        for u in self.units:
            if u.get('controller') and u['controller']['hp']<=0:
                u['side']=u.pop('original_side',u['side']);u.pop('controller',None);u.update(attack=None,target=None)
        for host in self.container_hosts[:]:
            alive=host['hp']>0 and any(host is h for h in self.buildings+self.units)
            if not alive or any(u['side']!=host['side'] for u in host.get('occupants',[])):
                self.eject_structure(host,damaged=True);self.container_hosts.remove(host);continue
            if host['kind'] not in ('tank_bunker','battle_bunker','battle_fortress'):continue
            if host['kind']=='tank_bunker' and not self.structure_powered(host['side']):continue
            for unit in host.get('occupants',[]):
                unit['cooldown']=unit.get('cooldown',0)-dt
                spec=self.unit_rules[unit['kind']]
                targets=[v for v in self.units+self.buildings if v['hp']>0 and self.are_hostile(host['side'],v['side']) and (not self.unit_rules.get(v.get('kind'),{}).get('air') or spec['aa']) and math.dist((host['x'],host['y']),(v['x'],v['y']))<spec['reach']*1.3]
                if targets and unit['cooldown']<=0 and spec['damage']>0:
                    victim=min(targets,key=lambda v:math.dist((host['x'],host['y']),(v['x'],v['y'])))
                    self.apply_damage(victim,spec['damage']*1.25,unit);unit['cooldown']=spec['rof']*.8
                    self.shots.append([host['x'],host['y'],victim['x'],victim['y'],.15])
        for b in self.buildings:
            if b['hp']<=0:continue
            powered=self.structure_powered(b['side'])
            if b['kind'] in SUPERWEAPONS:
                b['charge']=min(SUPERWEAPONS[b['kind']],b.get('charge',0)+(dt if powered else 0))
            if b['kind']=='psychic_tower' and powered:
                held=[u for u in self.units if u.get('controller') is b and u['hp']>0]
                if len(held)<3:
                    candidates=[u for u in self.units if u['hp']>0 and self.are_hostile(b['side'],u['side']) and not u.get('controller') and not self.unit_rules[u['kind']].get('air') and not self.unit_rules[u['kind']].get('naval') and u['kind'] not in ('yuri_clone','yuri_prime','mastermind','terror_drone') and math.dist((b['x'],b['y']),(u['x'],u['y']))<220]
                    if candidates:
                        u=min(candidates,key=lambda u:math.dist((b['x'],b['y']),(u['x'],u['y'])))
                        u.update(original_side=u['side'],side=b['side'],controller=b,attack=None,target=None)
            if b['kind']=='psychic_sensor' and b['side']==0 and powered:
                for u in self.units:
                    if self.are_hostile(0,u['side']) and math.dist((b['x'],b['y']),(u['x'],u['y']))<400:u['detected_until']=now+1
        # Invulnerability is duration-based, including units that leave a bunker.
        for u in self.units:
            if u.get('invulnerable_until',0)<=now:u.pop('invulnerable',None)

    def activate_superweapon(self,building,pos):
        kind=building['kind'];duration=SUPERWEAPONS.get(kind)
        if not duration or building['hp']<=0 or not any(building is b for b in self.buildings):return False
        if building.get('charge',0)<duration or not self.structure_powered(building['side']):return False
        x,y=pos;side=building['side']
        victims=[u for u in self.units if u['hp']>0 and math.dist((u['x'],u['y']),pos)<180]
        if kind=='chronosphere':
            movable=[u for u in self.selected if u['side']==side and self.unit_rules[u['kind']]['producer']!='barracks' and not self.unit_rules[u['kind']].get('air') and not self.unit_rules[u['kind']].get('naval')]
            if not movable or y<180:return False
            for i,u in enumerate(movable):u.update(x=max(25,min(self.map_width-25,x+(i%3)*30)),y=max(180,min(self.map_height-25,y+(i//3)*30)),target=None,attack=None)
        elif kind=='iron_curtain':
            for u in victims:
                if u['side']==side and self.unit_rules[u['kind']]['producer']!='barracks':u.update(invulnerable=True,invulnerable_until=self.elapsed+30)
        elif kind=='genetic_mutator':
            for u in victims:
                if self.unit_rules[u['kind']]['producer']=='barracks':u.update(kind='brute',hp=self.unit_rules['brute']['hp'],side=side,cost=500,target=None,attack=None)
        elif kind=='psychic_dominator':
            for u in victims:
                if self.are_hostile(side,u['side']) and not self.unit_rules[u['kind']].get('air') and not self.unit_rules[u['kind']].get('naval'):
                    u.pop('controller',None);u.pop('original_side',None);u.update(side=side,attack=None,target=None)
            for b in self.buildings:
                if self.are_hostile(side,b['side']) and math.dist((b['x'],b['y']),pos)<180:self.apply_damage(b,500)
        else:
            for target in self.units+self.buildings+self.bases:
                distance=math.dist((target['x'],target['y']),pos)
                if distance<220:self.apply_damage(target,1800*(1-distance/300))
        self.action_effects.append(dict(kind=kind,x=x,y=y,born=self.elapsed,duration=2.5))
        building['charge']=0
        self.sparks.append([x,y,.6]);return True

    def pack_slave_miner(self,miner):
        if miner.get('miner_deployed'):self.action_effects.append(dict(kind='deploy',x=miner['x'],y=miner['y'],born=self.elapsed,duration=.8))
        miner['miner_deployed']=False
        for slave in self.units[:]:
            if slave.get('slave_owner') is miner:
                self.units.remove(slave)
                self.selected=[u for u in self.selected if u is not slave]
        miner['slave_timer']=0

    def update_slave_miner(self,miner,dt):
        if miner.get('target'):
            if miner.get('miner_deployed'):self.pack_slave_miner(miner)
            dest=miner['target']
            if math.dist((miner['x'],miner['y']),dest)>25:self.move_unit(miner,dest,dt*self.unit_rules['harvester']['speed'])
            else:miner['target']=None
            return
        if not miner.get('miner_deployed'):return
        workers=[u for u in self.units if u.get('slave_owner') is miner and u['hp']>0]
        miner['slave_timer']=miner.get('slave_timer',0)+dt
        if len(workers)<5 and miner['slave_timer']>=2:
            self.spawn(miner['side'],'slave',miner['x']+35,miner['y']+30)
            self.units[-1].update(slave_owner=miner,cargo=0,target=None)
            miner['slave_timer']=0

    def update_slave_worker(self,unit,dt):
        owner=unit.get('slave_owner')
        if owner is None:return False
        if owner['hp']<=0:
            unit.pop('slave_owner',None);unit['target']=None;return False
        if not owner.get('miner_deployed'):return True
        ores=[o for o in self.ore if o[2]>0 and math.dist(o[:2],(owner['x'],owner['y']))<240]
        if unit.get('cargo',0)>=20 or not ores:
            dest=(owner['x']+35,owner['y']+30)
            if math.dist((unit['x'],unit['y']),dest)<30:
                self.side_money(owner['side'],unit.get('cargo',0));unit['cargo']=0
                return True
        else:
            ore=min(ores,key=lambda o:math.dist(o[:2],(unit['x'],unit['y'])))
            dest=ore[:2]
            if math.dist((unit['x'],unit['y']),dest)<22:
                amount=min(ore[2],dt*12,20-unit.get('cargo',0))
                ore[2]-=amount;unit['cargo']=unit.get('cargo',0)+amount;return True
        self.move_unit(unit,dest,dt*self.unit_rules['slave']['speed']);return True

    def production_price(self,kind,side=0):
        spec=self.unit_rules[kind]
        discount=spec['producer']=='factory' and any(b['side']==side and b['kind']=='industrial_plant' and b['hp']>0 for b in self.buildings)
        return round(spec['cost']*(.75 if discount else 1))
