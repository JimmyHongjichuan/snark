"""红色警戒风格轻量 RTS。运行：python3 Red2.py（需要 pygame）。"""
import math
import heapq
import random
from pathlib import Path
import pygame
import yr_content as YR
from yr_audio import UnitAudio
from yr_ai import EnemyAI
from yr_hotkeys import OriginalHotkeys
from yr_building_systems import BuildingSystems, SUPERWEAPONS, CONTAINERS

WIDTH, HEIGHT, FIELD = 1200, 760, 960
WINDOW_W, WINDOW_H = 1920, 1080
MAP_W, MAP_H = 2400, 1800
SPAWN_POINTS=[(250,250),(1200,250),(2150,250),(2150,900),(2150,1550),(1200,1550),(250,1550),(250,900),(1200,900)]
SIDE_TEAMS={}
SIDE_ALLIANCES={}
SPRITE_DIRECTIONS = 128
PLAYER_COLOR, ENEMY_COLOR = (240, 90, 80), (70, 165, 240)


def viewport_geometry():
    display=pygame.display.get_surface()
    w,h=display.get_size() if display else (WINDOW_W,WINDOW_H)
    scale=min(w/WIDTH,h/HEIGHT)
    size=(round(WIDTH*scale),round(HEIGHT*scale))
    return scale,((w-size[0])//2,(h-size[1])//2),size


def ui_mouse_pos():
    x,y=pygame.mouse.get_pos()
    scale,(ox,oy),_=viewport_geometry()
    return (round((x-ox)/scale),round((y-oy)/scale))


def ui_events():
    events=pygame.event.get()
    scale,(ox,oy),_=viewport_geometry()
    for event in events:
        if hasattr(event,'pos'):
            event.pos=(round((event.pos[0]-ox)/scale),round((event.pos[1]-oy)/scale))
        if hasattr(event,'rel'):event.rel=(event.rel[0]/scale,event.rel[1]/scale)
    return events


def present_screen(surface):
    display=pygame.display.get_surface()
    _,offset,size=viewport_geometry()
    display.fill((0,0,0))
    display.blit(pygame.transform.smoothscale(surface,size),offset)
    pygame.display.flip()


UNIT_SPECS = {
 'mcv':dict(name='基地车',cost=3000,hp=1000,speed=40,damage=0,reach=0,rof=1,time=30,producer='factory',requires=('battlelab',),aa=False),
 'tank':dict(name='犀牛坦克',cost=300,hp=240,speed=65,damage=46,reach=155,rof=1.1,time=5,producer='factory',requires=(),aa=False),
 'infantry':dict(name='动员兵',cost=120,hp=95,speed=90,damage=10,reach=105,rof=.55,time=5,producer='barracks',requires=(),aa=False),
 'harvester':dict(name='苏军采矿车',cost=500,hp=550,speed=58,damage=0,reach=0,rof=1,time=10,producer='refinery',requires=(),aa=False),
 'flak_soldier':dict(name='防空步兵',cost=300,hp=110,speed=74,damage=18,reach=180,rof=.65,time=6,producer='barracks',requires=('radar',),aa=True),
 'tesla_soldier':dict(name='磁暴步兵',cost=500,hp=190,speed=57,damage=55,reach=125,rof=1.35,time=8,producer='barracks',requires=('radar',),aa=False),
 'flak_track':dict(name='防空履带车',cost=500,hp=260,speed=100,damage=24,reach=195,rof=.6,time=8,producer='factory',requires=(),aa=True),
 'apocalypse':dict(name='天启坦克',cost=1750,hp=700,speed=43,damage=85,reach=175,rof=1.5,time=18,producer='factory',requires=('battlelab',),aa=True),
 'kirov':dict(name='基洛夫飞艇',cost=2000,hp=1000,speed=32,damage=200,reach=38,rof=1.7,time=22,producer='factory',requires=('battlelab',),aa=False,air=True),
}

COUNTRIES={'苏军':['苏联','伊拉克','古巴','利比亚'],'盟军':['美国','英国','法国','德国','韩国']}
TEAM_COLORS=[('红色',(240,80,65)),('蓝色',(70,155,245)),('黄色',(245,211,65)),('绿色',(80,210,105)),('紫色',(190,110,230)),('橙色',(245,151,55)),('青色',(65,220,220)),('粉色',(245,135,185)),('白色',(225,225,210))]
SIDE_COLORS={0:PLAYER_COLOR,1:ENEMY_COLOR}
SIDE_FACTIONS={0:'苏军',1:'盟军'}

def side_color(side):return SIDE_COLORS.get(side,ENEMY_COLOR)
def hostile(a,b):return a!=b and not SIDE_ALLIANCES.get(frozenset((a,b)),SIDE_TEAMS.get(a,a)==SIDE_TEAMS.get(b,b))

UNIT_SPECS['ifv']=dict(UNIT_SPECS['flak_track'],name='多功能步兵车')
UNIT_SPECS['prism']=dict(UNIT_SPECS['apocalypse'],name='光棱坦克',hp=320,speed=60,damage=95,reach=240,rof=1.7,aa=False)
UNIT_SPECS['rocketeer']=dict(UNIT_SPECS['kirov'],name='火箭飞行兵',cost=600,hp=130,speed=85,damage=18,reach=145,rof=.5,time=8,requires=('radar',),aa=True)

# Country-exclusive units use the existing production and targeting systems.
SIDE_COUNTRIES={0:'苏联',1:'美国'}
COUNTRY_UNITS={'苏联':'tesla_tank','伊拉克':'desolator','古巴':'terrorist','利比亚':'demolition_truck','美国':'paratrooper','英国':'sniper','法国':'grand_cannon','德国':'tank_destroyer','韩国':'black_eagle'}
SPECIAL_SOURCES={'tesla_tank':'tank','desolator':'tesla_soldier','terrorist':'infantry','demolition_truck':'harvester','paratrooper':'infantry','sniper':'infantry','grand_cannon':'apocalypse','tank_destroyer':'tank','black_eagle':'kirov'}
for kind,source,options in [
 ('tesla_tank','tank',dict(name='磁能坦克',cost=1200,hp=360,damage=100,reach=180,time=15,requires=('radar',))),
 ('desolator','tesla_soldier',dict(name='辐射工兵',cost=600,damage=42,reach=145,splash=65,time=9)),
 ('terrorist','infantry',dict(name='恐怖分子',cost=200,speed=110,damage=250,reach=24,splash=65,suicide=True)),
 ('demolition_truck','harvester',dict(name='自爆卡车',cost=1500,hp=240,speed=85,damage=650,reach=32,splash=120,suicide=True,producer='factory',time=18,requires=('radar',))),
 ('paratrooper','infantry',dict(name='空降精锐',cost=220,hp=150,damage=18,reach=135,time=6)),
 ('sniper','infantry',dict(name='狙击手',cost=600,damage=25,reach=290,rof=2,anti_infantry=6,time=9,requires=('radar',))),
 ('grand_cannon','apocalypse',dict(name='巨炮支援车',cost=2000,hp=500,speed=25,damage=150,reach=330,rof=3,aa=False,splash=55,time=22)),
 ('tank_destroyer','tank',dict(name='坦克杀手',cost=1000,hp=320,damage=65,anti_armor=2.5,reach=225,rof=1.6,time=13,requires=('radar',))),
 ('black_eagle','kirov',dict(name='黑鹰战机',cost=1400,hp=220,speed=155,damage=130,reach=170,rof=2.8,time=17,requires=('radar',))),
]:UNIT_SPECS[kind]=dict(UNIT_SPECS[source],**options)

EXTRA_UNITS={
 'allied_dog':('infantry',dict(name='盟军警犬',cost=200,hp=100,speed=135,damage=12,reach=28,anti_infantry=10,time=4)),
 'soviet_dog':('infantry',dict(name='苏军警犬',cost=200,hp=100,speed=135,damage=12,reach=28,anti_infantry=10,time=4)),
 'guardian':('infantry',dict(name='重装大兵',cost=400,hp=160,speed=65,damage=32,reach=190,aa=True,anti_armor=1.8,time=7,requires=('radar',))),
 'seal':('infantry',dict(name='海豹突击队',cost=1000,hp=220,damage=45,speed=105,reach=155,anti_infantry=3,time=12,requires=('battlelab',))),
 'v3':('tank',dict(name='V3火箭车',cost=800,hp=180,speed=48,damage=140,reach=360,rof=4,splash=70,time=12,requires=('radar',))),
 'mirage':('tank',dict(name='幻影坦克',cost=1000,hp=210,speed=85,damage=65,reach=210,anti_infantry=2,time=13,requires=('battlelab',))),
 'harrier':('kirov',dict(name='入侵者战机',cost=1200,hp=200,speed=140,damage=100,reach=165,rof=2.5,time=15,requires=('airfield',))),
}
for kind,(source,options) in EXTRA_UNITS.items():
    UNIT_SPECS[kind]=dict(UNIT_SPECS[source],**options)
    SPECIAL_SOURCES[kind]=source
BUILDING_REQUIREMENTS={'battlelab':'radar','nuclear':'battlelab','tesla':'radar','flak_cannon':'radar','airfield':'radar','service_depot':'factory','ore_purifier':'battlelab','grand_cannon_defense':'battlelab','prism_tower':'radar'}

# Shared faction rosters plus national exclusives.
FACTION_UNITS={
 '盟军':{'infantry':('infantry','allied_dog','rocketeer'),'vehicles':('tank','harvester','ifv','prism','mirage','harrier','mcv')},
 '苏军':{'infantry':('infantry','soviet_dog','flak_soldier','tesla_soldier'),'vehicles':('tank','harvester','flak_track','v3','apocalypse','kirov','mcv')},
}
FACTION_BUILDINGS={
 '盟军':{'structures':('power','refinery','barracks','factory','radar','airfield','service_depot','battlelab','ore_purifier'),'defenses':('turret','flak_cannon','prism_tower')},
 '苏军':{'structures':('power','refinery','barracks','factory','radar','service_depot','battlelab','nuclear'),'defenses':('turret','flak_cannon','tesla')},
}
COUNTRY_UNITS.pop('法国',None)
BUILDING_REQUIREMENTS.update(refinery='power',barracks='power',factory='refinery',radar='refinery',turret='barracks')
UNIT_SPECS['rocketeer']['producer']='barracks'
UNIT_SPECS['black_eagle']['requires']=('airfield',)
UNIT_SPECS['paratrooper']['requires']=('airfield',)


UNIT_SPECS['engineer']=dict(UNIT_SPECS['infantry'],name='工程师',cost=500,hp=75,speed=65,damage=0,time=8)
SPECIAL_SOURCES['engineer']='infantry'
for faction in FACTION_UNITS:FACTION_UNITS[faction]['infantry']+=('engineer',)
for kind in ('harrier','black_eagle'):UNIT_SPECS[kind]['ammo']=1

COUNTRIES['尤里']=['尤里']
for faction,rows in YR.UNITS.items():
    for kind,name,source,cost,requires in rows:
        UNIT_SPECS[kind]=dict(UNIT_SPECS[source],name=name,cost=cost,requires=requires,time=max(5,cost/90))
        SPECIAL_SOURCES[kind]=source
        if kind in YR.NAVAL:
            UNIT_SPECS[kind].update(producer='shipyard',naval=True,air=False)
        elif kind=='amphibious':UNIT_SPECS[kind].update(producer='shipyard',air=False)
for faction in ('盟军','苏军'):
    for kind,_,_,_,_ in YR.UNITS[faction]:
        category='infantry' if UNIT_SPECS[kind]['producer']=='barracks' else 'vehicles'
        FACTION_UNITS[faction][category]+= (kind,)
FACTION_UNITS['盟军']['infantry']+=('guardian','seal')
FACTION_UNITS['苏军']['vehicles']+=('amphibious',)
FACTION_UNITS['尤里']={'infantry':('initiate','engineer','brute','virus','yuri_clone','yuri_prime'),'vehicles':('lasher','harvester','gattling_tank','chaos_drone','magnetron','mastermind','floating_disc','mcv','amphibious','boomer')}
FACTION_BUILDINGS['尤里']={'structures':('power','refinery','barracks','factory','radar','battlelab','shipyard','grinder','cloning_vats'),'defenses':('wall','gattling_cannon','psychic_tower','tank_bunker','genetic_mutator','psychic_dominator')}
FACTION_BUILDINGS['盟军']['structures']+=('shipyard','robot_control','gap_generator','spy_satellite')
FACTION_BUILDINGS['苏军']['structures']+=('shipyard','industrial_plant','psychic_sensor')
FACTION_BUILDINGS['盟军']['defenses']+=('wall','chronosphere','weather_control')
FACTION_BUILDINGS['苏军']['defenses']+=('wall','battle_bunker','iron_curtain','nuclear_silo')
BUILDING_REQUIREMENTS.update({kind:('refinery' if kind=='shipyard' else 'radar' if kind in ('robot_control','gap_generator','psychic_sensor','gattling_cannon','psychic_tower','grinder') else 'barracks' if kind in ('wall','battle_bunker','tank_bunker') else 'battlelab') for kind in YR.BUILDINGS})

# Specialist roles must not inherit inappropriate weapons or movement types.
for kind in ('spy','engineer'):UNIT_SPECS[kind]['damage']=0
for kind in ('yuri_clone','yuri_prime','mastermind'):UNIT_SPECS[kind].update(damage=0,reach=200,rof=1.5,aa=False)
UNIT_SPECS['brute'].update(reach=30,damage=70,speed=80)
UNIT_SPECS['terror_drone'].update(hp=100,speed=150,reach=24,damage=40,rof=.35)
UNIT_SPECS['floating_disc'].update(hp=600,speed=85,reach=180,damage=40,aa=True)
UNIT_SPECS['virus'].update(damage=25,anti_infantry=6,splash=45)
UNIT_SPECS['magnetron'].update(hp=160,damage=65,reach=300,speed=55,aa=False)
UNIT_SPECS['chaos_drone'].update(hp=150,speed=110,damage=15,reach=75,splash=80)
UNIT_SPECS['battle_fortress'].update(hp=600,speed=45)
UNIT_SPECS['yuri_prime']['build_limit']=1
UNIT_SPECS['tanya']['build_limit']=1
UNIT_SPECS['boris']['build_limit']=1

for kind in ('nighthawk','siege_chopper'):UNIT_SPECS[kind]['producer']='factory'

UNIT_SPECS['slave']=dict(UNIT_SPECS['infantry'],name='奴隶',cost=0,hp=60,speed=75,damage=0)


def unit_name(kind):
    if SIDE_FACTIONS.get(0)=='盟军':return {'tank':'灰熊坦克','infantry':'美国大兵','harvester':'盟军采矿车','mcv':'盟军基地车'}.get(kind,UNIT_SPECS[kind]['name'])
    if SIDE_FACTIONS.get(0)=='尤里':return {'harvester':'奴隶矿车','mcv':'尤里基地车'}.get(kind,UNIT_SPECS[kind]['name'])
    return UNIT_SPECS[kind]['name']

def can_hit(unit,target):
    if target.get('infesting'):return False
    return not UNIT_SPECS.get(target.get('kind'),{}).get('air',False) or UNIT_SPECS[unit['kind']]['aa']


def tank_rank(unit):
    """Experience is the total production value of destroyed enemies."""
    spec=UNIT_SPECS.get(unit.get('kind'),{})
    if not spec or unit.get('kind') in ('harvester','mcv','slave','engineer','spy','terror_drone','amphibious') or spec.get('trainable') is False:return 0
    xp=unit.get('xp',0)
    cost=UNIT_SPECS.get(unit.get('kind'),{}).get('cost',unit.get('cost',300))
    return 2 if xp>=cost*6 else 1 if xp>=cost*3 else 0


def rank_stars(unit):
    return ('','⌃','≋')[tank_rank(unit)]


def draw_rank_insignia(surface,unit,x,y):
    rank=tank_rank(unit)
    for i in range(1 if rank==1 else 3 if rank==2 else 0):
        yy=round(y+i*4)
        points=[(round(x)-5,yy+3),(round(x),yy),(round(x)+5,yy+3)]
        pygame.draw.lines(surface,(35,25,12),False,[(px,py+1) for px,py in points],3)
        pygame.draw.lines(surface,(255,215,65),False,points,2)


def deal_damage(target, amount, attacker=None):
    if target['hp']<=0 or target.get('invulnerable'):return 0
    rank=tank_rank(target)
    amount/=1.5 if rank else 1
    target['hp']-=amount
    if attacker is not None and target['hp']<=0 and (target.get('side') is not None and hostile(attacker.get('side',0),target['side'])):
        attacker['kills']=attacker.get('kills',0)+1
        if attacker.get('kind') in UNIT_SPECS:
            old=tank_rank(attacker)
            spec=UNIT_SPECS.get(target.get('kind'),{})
            building=getattr(globals().get('Game3D'), 'BUILDINGS',{}).get(target.get('kind'))
            value=spec.get('cost',building[0] if building else target.get('cost',1000))
            cost=UNIT_SPECS[attacker['kind']]['cost']
            attacker['xp']=min(cost*6,attacker.get('xp',0)+value)
            if tank_rank(attacker)>old:attacker['promoted']=True
    return amount


class BackgroundMusic:
    def __init__(self):
        self.volume=.35
        self.muted=False
        self.paused=False
        self.loaded=False
        self.error=''
        path=Path(__file__).resolve().parent/'assets'/'red2'/'music'/'hell_march_2.mp3'
        try:
            if not path.is_file():self.error='未找到音乐文件';return
            if not pygame.mixer.get_init():pygame.mixer.init()
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.set_volume(self.volume)
            pygame.mixer.music.play(-1,fade_ms=1200)
            self.loaded=True
        except (pygame.error,OSError) as exc:self.error=str(exc)

    def change_volume(self,delta):
        self.volume=max(0,min(1,round(self.volume+delta,2)))
        if self.loaded:pygame.mixer.music.set_volume(0 if self.muted else self.volume)

    def toggle(self):
        self.muted=not self.muted
        self.change_volume(0)

    def sync(self,paused):
        if self.loaded and self.paused!=paused:
            if paused:pygame.mixer.music.pause()
            else:pygame.mixer.music.unpause()
            self.paused=paused


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_mode((WINDOW_W, WINDOW_H))
        self.screen = pygame.Surface((WIDTH, HEIGHT)).convert()
        pygame.display.set_caption('红色警戒：钢铁前线')
        chinese_font = pygame.font.match_font('pingfangsc,hiraginosansgb,microsoftyahei,simhei,notosanscjksc,wenquanyizenhei,arialunicodems')
        self.font = pygame.font.Font(chinese_font, 18)
        self.big = pygame.font.Font(chinese_font, 30)
        self.clock = pygame.time.Clock()
        self.unit_sprites = self.load_unit_sprites()
        self.reset()

    def load_unit_sprites(self):
        """Load once; cache the 128 facing directions for each unit."""
        path = Path(__file__).resolve().parent / 'assets' / 'red2' / 'units.png'
        if not path.exists():
            return {}
        sheet = pygame.image.load(str(path)).convert_alpha()
        sprites = {}
        for index, (kind, size) in enumerate([('tank', 58), ('infantry', 30), ('harvester', 60)]):
            left = index * sheet.get_width() // 3
            right = (index + 1) * sheet.get_width() // 3
            tile = sheet.subsurface((left, 0, right-left, sheet.get_height())).copy()
            bounds = tile.get_bounding_rect(min_alpha=30)
            if not bounds.width or not bounds.height:
                continue
            tile = tile.subsurface(bounds).copy()
            scale = size / max(tile.get_size())
            tile = pygame.transform.smoothscale(tile, (max(1, round(tile.get_width()*scale)), max(1, round(tile.get_height()*scale))))
            for side in (0, 1):
                for direction in range(SPRITE_DIRECTIONS):
                    variant=tile.copy()
                    if side==0:variant.fill((255,145,135,255),special_flags=pygame.BLEND_RGBA_MULT)
                    else:variant.fill((150,195,255,255),special_flags=pygame.BLEND_RGBA_MULT)
                    sprites[kind, side, direction] = pygame.transform.rotate(variant, -direction * 360 / SPRITE_DIRECTIONS)
        return sprites

    def draw_unit_sprite(self, unit):
        direction = round(unit.get('render_angle',unit['angle']) * SPRITE_DIRECTIONS / math.tau) % SPRITE_DIRECTIONS
        sprite = self.unit_sprites.get((unit['kind'],unit['side'],direction)) or self.unit_sprites.get((unit['kind'],1,direction))
        if sprite is None:
            return False
        x, y = round(unit.get('render_x',unit['x'])), round(unit.get('render_y',unit['y']))
        pygame.draw.ellipse(self.screen, (18, 27, 23), (x-17, y+7, 34, 12))
        self.screen.blit(sprite, sprite.get_rect(center=(x, y)))
        color = side_color(unit['side'])
        pygame.draw.circle(self.screen, color, (x, y+19), 3)
        return True

    def reset(self):
        self.units, self.shots, self.sparks = [], [], []
        self.bases = [{'x': 110, 'y': 380, 'hp': 1600}, {'x': 850, 'y': 380, 'hp': 1600}]
        self.money, self.elapsed, self.wave = 900, 0, 12
        self.selected, self.drag, self.paused, self.result = [], None, False, None
        for side in (0, 1):
            for i in range(4):
                self.spawn(side, 'tank', 150 + side * 650, 280 + i * 65)
        self.ore = [(random.randint(340, 610), random.randint(80, 680)) for _ in range(65)]

    def spawn(self, side, kind, x=None, y=None):
        base = self.bases[side]
        self.units.append(dict(x=x if x is not None else base['x'] + (60 if side == 0 else -60),
                               y=y if y is not None else base['y'] + random.randint(-100, 100),
                               side=side, kind=kind, hp=UNIT_SPECS[kind]['hp'],
                               cooldown=0, target=None, angle=0, xp=0, kills=0, cost=UNIT_SPECS[kind]['cost']))

    def buy(self, kind):
        cost = 300 if kind == 'tank' else 120
        if self.money >= cost and not self.result and not self.paused:
            self.money -= cost
            self.spawn(0, kind)

    def command(self, pos):
        for i, unit in enumerate(self.selected):
            unit['target'] = (max(15, min(MAP_W - 15, pos[0] + (i % 4) * 27)),
                              max(20, min(MAP_H - 20, pos[1] + (i // 4) * 27)))

    def update_special_unit(self,u,dt):
        parasite=u.get('parasite')
        if parasite:
            if parasite['hp']<=0:
                u.pop('parasite',None)
            else:
                parasite.update(x=u['x'],y=u['y'])
                deal_damage(u,35*dt,parasite)
        if u['kind']=='terror_drone':
            host=u.get('infesting')
            if host:
                if host['hp']<=0 or not any(host is v for v in self.units):
                    u.pop('infesting',None)
                    host.pop('parasite',None)
                    u['target']=None
                else:
                    u.update(x=host['x'],y=host['y'])
                    return True
            victims=[v for v in self.units if v is not u and v['hp']>0
                     and hostile(u['side'],v['side']) and not v.get('parasite')
                     and UNIT_SPECS[v['kind']]['producer']=='factory'
                     and not UNIT_SPECS[v['kind']].get('air')
                     and not UNIT_SPECS[v['kind']].get('naval')
                     and v['kind'] not in ('terror_drone','chaos_drone')]
            explicit=u.get('attack')
            victim=next((v for v in victims if v is explicit),None)
            if victim is None and victims and not u.get('target'):
                victim=min(victims,key=lambda v:math.dist((u['x'],u['y']),(v['x'],v['y'])))
                if math.dist((u['x'],u['y']),(victim['x'],victim['y']))>230:victim=None
            if victim:
                if math.dist((u['x'],u['y']),(victim['x'],victim['y']))<25:
                    victim['parasite']=u
                    u.update(infesting=victim,attack=None,target=None)
                else:self.move_unit(u,(victim['x'],victim['y']),dt*UNIT_SPECS[u['kind']]['speed'])
                return True
        if u['kind']=='robot_tank' and (not self.structure_powered(u['side']) or not any(b['side']==u['side'] and b['kind']=='robot_control' and b['hp']>0 for b in self.buildings)):return True
        if self.update_structure_order(u,dt):return True
        if u['kind']=='slave' and self.update_slave_worker(u,dt):return True
        if u.get('controller'):
            controller=u['controller']
            if controller['hp']<=0 or not any(controller is v for v in self.units+self.buildings):
                u['side']=u.pop('original_side');u.pop('controller',None);u.update(attack=None,target=None)
        if u['kind'] in ('yuri_clone','yuri_prime','mastermind'):
            controlled=[v for v in self.units+self.buildings if v.get('controller') is u and v['hp']>0]
            capacity=3 if u['kind']=='mastermind' else 1
            if u['cooldown']<=0 and len(controlled)<capacity:
                targets=[v for v in self.units if hostile(u['side'],v['side']) and v['hp']>0 and not v.get('controller') and not UNIT_SPECS[v['kind']].get('air') and not UNIT_SPECS[v['kind']].get('naval') and v['kind'] not in ('yuri_prime','yuri_clone','mastermind','terror_drone') and math.dist((u['x'],u['y']),(v['x'],v['y']))<=UNIT_SPECS[u['kind']]['reach']]
                if u['kind']=='yuri_prime':targets.extend(v for v in self.buildings if v['hp']>0 and hostile(u['side'],v['side']) and not v.get('controller') and math.dist((u['x'],u['y']),(v['x'],v['y']))<200)
                if targets:
                    target=min(targets,key=lambda v:math.dist((u['x'],u['y']),(v['x'],v['y'])))
                    target.update(original_side=target['side'],side=u['side'],controller=u,attack=None,target=None)
                    u['cooldown']=1.5
                    self.shots.append([u['x'],u['y'],target['x'],target['y'],.3])
        if u['kind']=='spy':
            target=u.get('engineer_target')
            if not target or target['hp']<=0:return False
            dest=(target['x']+45,target['y']+40)
            if math.dist((u['x'],u['y']),dest)>45:self.move_unit(u,dest,dt*UNIT_SPECS['spy']['speed'])
            elif hostile(u['side'],target.get('side',0)):
                victim_ai=getattr(self,'enemy_ais',{}).get(target['side'])
                if target.get('kind')=='refinery':
                    balance=self.money if target['side']==0 else victim_ai['money'] if victim_ai else 0
                    amount=balance*.5
                    if target['side']==0:self.money-=amount
                    elif victim_ai:victim_ai['money']-=amount
                    if u['side']==0:self.money+=amount
                    elif u['side'] in self.enemy_ais:self.enemy_ais[u['side']]['money']+=amount
                u['hp']=0
            return True
        if u['kind']=='engineer':
            target=u.get('engineer_target')
            if not target:return False
            if target['hp']<=0 or not any(target is b for b in self.buildings+self.bases):
                u.pop('engineer_target',None);return False
            dest=(target['x']+45,target['y']+40)
            if math.dist((u['x'],u['y']),dest)>45:self.move_unit(u,dest,dt*UNIT_SPECS['engineer']['speed'])
            else:
                if hostile(u['side'],target.get('side',0)) and any(target is b for b in self.buildings):target.setdefault('original_side',target['side']);target['side']=u['side'];target['repairing']=False
                elif not hostile(u['side'],target.get('side',0)):
                    maximum=1600 if any(target is b for b in self.bases) else self.BUILDINGS[target['kind']][1]
                    target['hp']=maximum
                else:u.pop('engineer_target',None);return False
                u['hp']=0;u.pop('engineer_target',None)
            return True
        if UNIT_SPECS[u['kind']].get('ammo') and u.get('returning'):
            pads=[b for b in self.buildings if b['side']==u['side'] and b['hp']>0 and b['kind']=='airfield']
            if not pads:return True
            pad=min(pads,key=lambda b:math.dist((u['x'],u['y']),(b['x'],b['y'])))
            if math.dist((u['x'],u['y']),(pad['x'],pad['y']))>25:self.move_unit(u,(pad['x'],pad['y']),dt*UNIT_SPECS[u['kind']]['speed'])
            else:
                u['reload']=u.get('reload',0)+dt
                if u['reload']>=4:u.update(ammo=1,returning=False,reload=0,attack=None,target=None)
            return True
        return False

    def elite_shell(self,unit,target,damage):
        deal_damage(target,damage,unit)
        self.shots.append([unit['x'],unit['y'],target['x'],target['y'],.13])
        if hasattr(self,'elite_trails'):self.elite_trails.append([unit['x'],unit['y'],target['x'],target['y'],.22])

    def update(self, dt):
        self.elapsed += dt
        self.money += dt * 24
        self.wave -= dt
        if self.wave <= 0 and not hasattr(self,'enemy_ai'):
            self.wave = max(5, 16 - self.elapsed / 35)
            for _ in range(2 + int(self.elapsed / 65)):
                choices=['tank','infantry']+(['flak_track'] if self.elapsed>60 else [])
                self.spawn(1,random.choice(choices))
        for u in self.units[:]:
            if u['hp']<=0:
                self.play_unit_voice(u,'death')
                self.units.remove(u);self.sparks.append([u['x'],u['y'],.5]);continue
            rank=tank_rank(u)
            if rank==2:
                u['heal_timer']=u.get('heal_timer',0)+dt
                while u['heal_timer']>=1:
                    u['hp']=min(UNIT_SPECS[u['kind']]['hp'],u['hp']+5);u['heal_timer']-=1
            if u.get('burst_target') is not None:
                u['burst_delay']-=dt
                if u['burst_delay']<=0:
                    target=u.pop('burst_target')
                    if target['hp']>0 and math.hypot(target['x']-u['x'],target['y']-u['y'])<=UNIT_SPECS[u['kind']]['reach']*1.2 and can_hit(u,target):
                        self.elite_shell(u,target,u['burst_damage'])
            u['cooldown'] -= dt
            if self.update_special_unit(u,dt):continue
            enemies = [e for e in self.units + getattr(self, 'buildings', []) if hostile(e['side'],u['side']) and e['hp'] > 0 and can_hit(u,e)]
            base = min((b for i,b in enumerate(self.bases) if hostile(u['side'],i) and b['hp']>0),key=lambda b:math.dist((b['x'],b['y']),(u['x'],u['y'])),default=None)
            candidates=enemies+([base] if base and base.get('deployed',True) else [])
            if not candidates:continue
            enemy=min(candidates,key=lambda e:math.hypot(e['x']-u['x'],e['y']-u['y']))
            explicit = u.get('attack')
            if explicit and explicit['hp'] > 0 and (u.get('force_fire') or hostile(u['side'],explicit.get('side',next((i for i,b in enumerate(self.bases) if b is explicit),u['side'])))) and can_hit(u,explicit):
                enemy = explicit
            elif explicit:
                u['attack'] = None
            dist = math.hypot(enemy['x']-u['x'], enemy['y']-u['y'])
            reach = UNIT_SPECS[u['kind']]['reach']*(1.15 if rank==2 else 1)
            if u.get('deployed'):reach=320 if u['kind']=='siege_chopper' else 250 if u['kind']=='guardian' else max(reach,155)
            destination = u['target']
            if (u.get('attack') or (destination is None and u['side'] == 1 and not hasattr(self,'enemy_ai')) or u.get('attack_move')) and dist > reach * .85 and (u.get('attack') or u['side'] == 1 or dist < 230):
                destination = (enemy['x'], enemy['y'])
            if u.get('attack_move') and dist <= reach:
                destination = None
            if u.get('deployed'):destination=None
            if destination:
                if hasattr(self, 'move_unit'):
                    self.move_unit(u,destination,dt*UNIT_SPECS[u['kind']]['speed']*(1.2 if rank==1 else 1))
                else:
                    dx,dy=destination[0]-u['x'],destination[1]-u['y']
                    length=math.hypot(dx,dy)
                    if length>5:
                        step=min(length,dt*65);u['x']+=dx/length*step;u['y']+=dy/length*step
                    else:u['target']=None
            if dist < reach and UNIT_SPECS[u['kind']]['damage']>0:
                u['angle'] = math.atan2(enemy['y']-u['y'], enemy['x']-u['x'])
                if u['cooldown'] <= 0:
                    u['cooldown'] = UNIT_SPECS[u['kind']]['rof']*(.6 if rank==2 else 1)
                    if UNIT_SPECS[u['kind']].get('ammo'):
                        u['ammo']=max(0,u.get('ammo',1)-1);u['returning']=True
                    damage=UNIT_SPECS[u['kind']]['damage']
                    if u['kind']=='siege_chopper' and u.get('deployed'):damage=100
                    if u['kind']=='guardian' and not u.get('deployed'):damage=8
                    if u['kind']=='tank':damage=46 if SIDE_FACTIONS.get(u['side'],'苏军')=='苏军' else 38
                    if u['kind'] in ('tank','apocalypse'):damage*=(1,1.1,1.1)[rank]
                    elif rank:damage*=1.1
                    spec=UNIT_SPECS[u['kind']]
                    infantry=UNIT_SPECS.get(enemy.get('kind'),{}).get('producer')=='barracks'
                    damage*=spec.get('anti_infantry',1) if infantry else spec.get('anti_armor',1) if enemy in self.units and not UNIT_SPECS[enemy['kind']].get('air') else 1
                    deal_damage(enemy,damage,u)
                    if spec.get('splash'):
                        for victim in self.units+self.buildings+self.bases:
                            if victim is not enemy and victim.get('side') is not None and hostile(u['side'],victim['side']) and victim['hp']>0 and math.dist((victim['x'],victim['y']),(enemy['x'],enemy['y']))<spec['splash']:deal_damage(victim,damage*.45,u)
                    if spec.get('suicide'):u['hp']=0
                    if rank==2 or u['kind']=='apocalypse':
                        if hasattr(self,'elite_trails'):self.elite_trails.append([u['x'],u['y'],enemy['x'],enemy['y'],.22])
                        u.update(burst_target=enemy,burst_delay=.12,burst_damage=damage)
                    self.shots.append([u['x'], u['y'], enemy['x'], enemy['y'], .13])
            if u['hp'] <= 0:
                self.units.remove(u)
                self.sparks.append([u['x'], u['y'], .5])
                if u['side'] == 1:
                    self.money += 45
        self.selected = [u for u in self.selected if u['hp'] > 0 and not u.get('infesting')]
        for collection in (self.shots, self.sparks):
            for effect in collection[:]:
                effect[-1] -= dt
                if effect[-1] <= 0:
                    collection.remove(effect)
        if self.bases[0]['hp'] <= 0:
            self.result = '基地沦陷'
        elif all(b['hp']<=0 for i,b in enumerate(self.bases) if hostile(0,i)):
            self.result = '任务胜利'

    def text(self, label, x, y, color=(210, 225, 219), big=False):
        self.screen.blit((self.big if big else self.font).render(label, True, color), (x, y))

    def draw(self, present=True):
        s = self.screen
        s.fill((29, 44, 37))
        for x in range(0, FIELD, 40):
            pygame.draw.line(s, (34, 51, 42), (x, 0), (x, HEIGHT))
        for y in range(0, HEIGHT, 40):
            pygame.draw.line(s, (34, 51, 42), (0, y), (FIELD, y))
        for x, y in self.ore:
            pygame.draw.polygon(s, (154, 130, 55), [(x, y-4), (x+5, y), (x, y+5), (x-4, y)])
        for side, base in enumerate(self.bases):
            x, y = base['x'], base['y']
            c = side_color(side)
            pygame.draw.rect(s, (17, 25, 25), (x-39, y-46, 78, 92))
            pygame.draw.rect(s, c, (x-32, y-36, 64, 72), 3)
            pygame.draw.rect(s, c, (x-12, y-58, 24, 35))
            pygame.draw.rect(s, c, (x-40, y+54, 80*max(0, base['hp'])/1600, 5))
            self.text('基地', x-14, y-12, c)
        for u in self.units:
            x, y = int(u['x']), int(u['y'])
            c = PLAYER_COLOR if u['side'] == 0 else ENEMY_COLOR
            if any(u is selected for selected in self.selected):
                pygame.draw.circle(s, (230, 240, 165), (x, y), 23, 1)
            if self.draw_unit_sprite(u):
                pass
            elif u['kind'] == 'tank':
                pygame.draw.rect(s, (15, 21, 22), (x-17, y-14, 34, 28), border_radius=4)
                pygame.draw.rect(s, c, (x-13, y-10, 26, 20), border_radius=3)
                pygame.draw.circle(s, (100, 122, 106), (x, y), 8)
                pygame.draw.line(s, c, (x, y), (x+25*math.cos(u['angle']), y+25*math.sin(u['angle'])), 5)
            else:
                pygame.draw.circle(s, c, (x, y), 7)
                pygame.draw.line(s, c, (x, y), (x+15*math.cos(u['angle']), y+15*math.sin(u['angle'])), 3)
            pygame.draw.rect(s, c, (x-14, y-23, 28*max(0,u['hp'])/(UNIT_SPECS[u['kind']]['hp']), 3))
        for x, y, xx, yy, _ in self.shots:
            pygame.draw.line(s, (255, 230, 133), (x,y), (xx,yy), 2)
        for x,y,t in self.sparks:
            pygame.draw.circle(s, (255, 150, 45), (int(x),int(y)), int(30*(.6-t)), 3)
        if self.drag:
            pygame.draw.rect(s, PLAYER_COLOR, pygame.Rect(self.drag, (0,0)).union(pygame.Rect(ui_mouse_pos(), (1,1))), 1)
        pygame.draw.rect(s, (16, 24, 27), (FIELD,0,WIDTH-FIELD,HEIGHT))
        self.text('钢铁前线', 980, 25, PLAYER_COLOR, True)
        self.text('指挥中心', 980, 68)
        self.text(f'资金  $ {int(self.money)}', 980, 115, (240,211,115))
        for y,label in [(175,'[1] 坦克 $300'), (235,'[2] 步兵 $120')]:
            pygame.draw.rect(s, (40,61,60), (975,y,210,45), border_radius=5)
            self.text(label, 985,y+12)
        for i,label in enumerate(['左键：选择单位', '拖动：框选部队', '右键：移动', 'A：全选部队', '空格：暂停', 'R：重新开始', 'Esc：退出', '', 'Destroy enemy 基地.', '收入：每秒 $24', f'敌军增援：{max(0,int(self.wave))}s']):
            self.text(label, 980, 320+i*27)
        if self.result or self.paused:
            overlay = pygame.Surface((FIELD, HEIGHT), pygame.SRCALPHA)
            overlay.fill((0,0,0,165))
            s.blit(overlay,(0,0))
            self.text(self.result or '游戏暂停', 355,330, PLAYER_COLOR, True)
            self.text('按 R 重新开始' if self.result else '按空格继续', 365,380)
        if present:
            present_screen(self.screen)

    def run(self):
        running = True
        while running:
            dt = min(self.clock.tick(60)/1000, .05)
            for e in ui_events():
                if e.type == pygame.QUIT:
                    running = False
                elif e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_ESCAPE: running = False
                    elif e.key == pygame.K_r: self.reset()
                    elif e.key == pygame.K_SPACE: self.paused = not self.paused
                    elif e.key == pygame.K_1: self.buy('tank')
                    elif e.key == pygame.K_2: self.buy('infantry')
                    elif e.key == pygame.K_a: self.selected = [u for u in self.units if u['side'] == 0]
                elif e.type == pygame.MOUSEBUTTONDOWN:
                    if e.button == 1:
                        if e.pos[0] < FIELD: self.drag = e.pos
                        elif 175 <= e.pos[1] <= 220: self.buy('tank')
                        elif 235 <= e.pos[1] <= 280: self.buy('infantry')
                    elif e.button == 3 and e.pos[0] < FIELD: self.command(e.pos)
                elif e.type == pygame.MOUSEBUTTONUP and e.button == 1 and self.drag:
                    rect = pygame.Rect(self.drag, (0,0)).union(pygame.Rect(e.pos,(1,1)))
                    self.selected = [u for u in self.units if u['side']==0 and (rect.collidepoint(u['x'],u['y']) if rect.width+rect.height > 12 else math.hypot(u['x']-e.pos[0],u['y']-e.pos[1]) < 25)]
                    self.drag = None
            if not self.paused and not self.result: self.update(dt)
            self.draw()
        pygame.quit()


# Expansion: economy, construction, power, production and reconnaissance.
class CommandGame(Game):
    BUILDINGS = {'power': (250, 500, '发电厂'), 'refinery': (600, 700, '矿石精炼厂'),
                 'barracks': (350, 500, '兵营'), 'factory': (800, 900, '战车工厂'),
                 'turret': (400, 450, '哨戒炮')}

    def reset(self):
        super().reset()
        self.money = 10000
        self.buildings = []
        self.queue = []
        self.placing = None
        self.explored = set()
        self.wave = 40
        for side in (0, 1):
            x = 110 if side == 0 else 850
            for kind, y in [('power', 160), ('refinery', 560), ('barracks', 660)]:
                self.buildings.append(dict(x=x, y=y, hp=self.BUILDINGS[kind][1], kind=kind, side=side, cooldown=0))
            self.spawn(side, 'harvester', x+45 if side == 0 else x-45, 550)
        self.ore = [[random.randint(330, 620), random.randint(70, 690), 600] for _ in range(55)]

    def spawn(self, side, kind, x=None, y=None):
        super().spawn(side, kind, x, y)
        if kind == 'harvester':
            self.units[-1].update(hp=550, cargo=0, harvesting=None)

    def power(self):
        supply = 100 + sum(150+100*len(b.get('occupants',[])) if b['kind']=='power' else 1000 if b['kind']=='nuclear' else 0 for b in self.buildings if b['side']==0)
        demand = sum(0 if b['kind'] in ('power','nuclear') else 100 if b['kind']=='tesla' else 50 for b in self.buildings if b['side']==0)
        return supply, demand

    def buy(self, kind):
        if self.paused or self.result:return
        spec=UNIT_SPECS[kind]
        queue=self.unit_queues['infantry' if spec['producer']=='barracks' else 'vehicles'] if hasattr(self,'unit_queues') else self.queue
        owned={b['kind'] for b in self.buildings if b['side']==0 and b['hp']>0}
        price=self.production_price(kind)
        if self.money>=price and spec['producer'] in owned and set(spec['requires'])<=owned and len(queue)<8:
            self.money-=price;queue.append([kind,spec['time']*price/max(1,spec['cost']),price])

    def visible(self, x, y):
        return (int(x)//40*40,int(y)//40*40) in getattr(self,'vision_cells',set())

    def update_ore_growth(self,dt):
        self.ore_growth_timer=getattr(self,'ore_growth_timer',0)+dt
        if self.ore_growth_timer<6:return
        self.ore_growth_timer=0
        for mx,my in getattr(self,'ore_drills',[]):
            nearby=[o for o in self.ore if math.dist(o[:2],(mx,my))<180]
            depleted=[o for o in nearby if o[2]<600]
            if depleted:
                patch=random.choice(depleted);patch[2]=min(600,patch[2]+120)
            elif len(nearby)<45:
                angle=random.random()*math.tau;radius=random.randint(45,170)
                self.ore.append([max(20,min(MAP_W-20,mx+math.cos(angle)*radius)),max(20,min(MAP_H-20,my+math.sin(angle)*radius)),120])

    def refresh_visibility(self):
        # Shared allied sight, with permanent terrain discovery.
        sources=[]
        for u in self.units:
            if u['hp']>0 and not hostile(0,u['side']):
                spec=UNIT_SPECS[u['kind']]
                radius=280 if spec.get('air') else 240 if spec['producer']=='factory' else 200
                sources.append((u['x'],u['y'],radius))
        for b in self.buildings+[dict(b,side=i) for i,b in enumerate(self.bases)]:
            if b['hp']>0 and b.get('deployed',True) and not hostile(0,b['side']):sources.append((b['x'],b['y'],220))
        cells=set()
        for x,y,radius in sources:
            for cx in range(max(0,int((x-radius)//40)*40),min(MAP_W,int(x+radius)+40),40):
                for cy in range(max(0,int((y-radius)//40)*40),min(MAP_H,int(y+radius)+40),40):
                    if math.hypot(cx+20-x,cy+20-y)<=radius:cells.add((cx,cy))
        local_cells=set(cells)
        if any(b['side']==0 and b['kind']=='spy_satellite' and b['hp']>0 for b in self.buildings) and self.structure_powered(0):cells={(x,y) for x in range(0,MAP_W,40) for y in range(0,MAP_H,40)}
        hidden=set()
        for b in self.buildings:
            if b['kind']=='gap_generator' and b['hp']>0 and hostile(0,b['side']) and self.structure_powered(b['side']):
                hidden.update((x,y) for x in range(max(0,int((b['x']-320)//40)*40),min(MAP_W,int(b['x']+320)),40) for y in range(max(0,int((b['y']-320)//40)*40),min(MAP_H,int(b['y']+320)),40) if math.dist((x+20,y+20),(b['x'],b['y']))<320 and (x,y) not in local_cells)
        cells.difference_update(hidden)
        self.vision_cells=cells
        self.explored.update(cells);self.explored.difference_update(hidden)
        if not hasattr(self,'remembered_buildings'):self.remembered_buildings={}
        live={id(b):b for b in self.buildings+self.bases}
        for key,b in list(self.remembered_buildings.items()):
            if self.visible(b['x'],b['y']):self.remembered_buildings.pop(key)
        for key,b in live.items():
            if b['hp']>0 and b.get('deployed',True) and hostile(0,b.get('side',0)) and self.visible(b['x'],b['y']):self.remembered_buildings[key]=dict(b)
        mask=pygame.Surface((MAP_W//40,MAP_H//40),pygame.SRCALPHA)
        mask.fill((0,0,0,255))
        for cx,cy in self.explored:mask.set_at((cx//40,cy//40),(0,0,0,0 if (cx,cy) in cells else 65))
        self.shroud_surface=pygame.transform.smoothscale(mask,(MAP_W,MAP_H))

    def update(self, dt):
        # Harvesters use their own state machine and never participate in combat.
        harvesters = [u for u in self.units if u['kind']=='harvester']
        self.units = [u for u in self.units if u['kind']!='harvester']
        before = self.money
        super().update(dt)
        self.money -= dt*24
        self.units.extend(harvesters)
        self.update_ore_growth(dt)
        for u in harvesters:
            if u['hp']<=0:
                self.units.remove(u);continue
            if u.get('slave_miner'):
                self.update_slave_miner(u,dt);continue
            refineries=[b for b in self.buildings if b['kind']=='refinery' and b['side']==u['side'] and b['hp']>0]
            u.setdefault('cargo',0)
            if SIDE_FACTIONS.get(u['side'])=='苏军':
                u['miner_rof']=max(0,u.get('miner_rof',0)-dt)
                threats=[v for v in self.units if hostile(u['side'],v['side']) and v['hp']>0 and not UNIT_SPECS[v['kind']].get('air') and math.dist((u['x'],u['y']),(v['x'],v['y']))<130]
                if threats and u['miner_rof']<=0:
                    victim=min(threats,key=lambda v:math.dist((u['x'],u['y']),(v['x'],v['y'])));deal_damage(victim,15,u);u['miner_rof']=.5
                    self.shots.append([u['x'],u['y'],victim['x'],victim['y'],.13])
            capacity=700 if SIDE_FACTIONS.get(u['side'])=='苏军' else 350
            minerals=[o for o in self.ore if o[2]>0]
            if u.get('target'):
                dest=u['target'];u['mining_state']='移动'
                if math.dist((u['x'],u['y']),dest)<25:u['target']=None
            elif u['cargo']>=capacity or u.get('mining_state') in ('卸矿','返回矿场') or (not minerals and u['cargo']>0):
                u.pop('ore_target',None)
                if not refineries:
                    u['mining_state']='等待矿场'
                    continue
                b=min(refineries,key=lambda b:math.dist((b['x'],b['y']),(u['x'],u['y'])))
                dest=(b['x']+60,b['y']+40);u['mining_state']='返回矿场'
                if SIDE_FACTIONS.get(u['side'])=='盟军' and u['cargo']>0 and not u.get('chrono_used'):
                    u['chrono_charge']=u.get('chrono_charge',0)+dt
                    if u['chrono_charge']<1.5:continue
                    u.update(x=dest[0],y=dest[1],chrono_used=True,chrono_charge=0)
                if math.dist((u['x'],u['y']),dest)<35:
                    u['mining_state']='卸矿'
                    amount=min(u['cargo'],dt*240);u['cargo']-=amount
                    if u['side']==0:self.money+=amount*(1.25 if any(b['side']==0 and b['kind']=='ore_purifier' and b['hp']>0 for b in self.buildings) else 1)
                    elif u['side'] in getattr(self,'enemy_ais',{}):self.enemy_ais[u['side']]['money']+=amount
                    if u['cargo']<=0:u.update(mining_state='寻矿',chrono_used=False)
                    continue
            else:
                if not minerals:
                    u['mining_state']='矿区耗尽'
                    u.pop('ore_target',None)
                    continue
                ore=u.get('ore_target')
                if not any(ore is o for o in minerals):
                    def mining_score(o):
                        assigned=sum(v is not u and v.get('ore_target') is o and v['hp']>0 for v in harvesters)
                        return math.dist(o[:2],(u['x'],u['y']))+assigned*100
                    ore=min(minerals,key=mining_score)
                    u['ore_target']=ore
                dest=ore[:2];u['mining_state']='前往矿区'
                if math.dist((u['x'],u['y']),dest)<24:
                    amount=min(ore[2],dt*90,capacity-u['cargo']);ore[2]-=amount;u['cargo']+=amount
                    u['mining_state']='采集中';continue
            self.move_unit(u,dest,dt*UNIT_SPECS['harvester']['speed'])
        supply,demand=self.power()
        production_lines=self.unit_queues.values() if hasattr(self,'unit_queues') else [self.queue]
        for queue in production_lines:
            if getattr(self,'production_paused',{}).get('infantry' if queue is getattr(self,'unit_queues',{}).get('infantry') else 'vehicles',False):continue
            if queue and any(b['side']==0 and b['hp']>0 and b['kind']==UNIT_SPECS[queue[0][0]]['producer'] for b in self.buildings):
                queue[0][1]-=dt*(1 if supply>=demand else .35)
                if queue[0][1]<=0:
                    kind,_,_=queue.pop(0);self.spawn(0,kind)
                    self.play_unit_voice(self.units[-1],'ready')
                    if UNIT_SPECS[kind]['producer']=='barracks' and not UNIT_SPECS[kind].get('build_limit') and any(b['side']==0 and b['kind']=='cloning_vats' and b['hp']>0 for b in self.buildings):self.spawn(0,kind)
        for b in self.buildings[:]:
            b['cooldown']-=dt
            enemies=[u for u in self.units if hostile(u['side'],b['side']) and u['hp']>0 and (UNIT_SPECS[u['kind']].get('air',False) if b['kind']=='flak_cannon' else True if b['kind']=='gattling_cannon' else not UNIT_SPECS[u['kind']].get('air',False))]
            if b['kind'] in ('turret','tesla','flak_cannon','prism_tower','grand_cannon_defense','gattling_cannon') and (self.structure_powered(b['side']) or b['kind']=='tesla' and len(b.get('occupants',[]))>=2) and enemies:
                target=min(enemies,key=lambda u: math.hypot(u['x']-b['x'],u['y']-b['y']))
                if math.hypot(target['x']-b['x'],target['y']-b['y'])<(380 if b['kind']=='grand_cannon_defense' else 260 if b['kind']=='prism_tower' else 210 if b['kind']=='tesla' else 190) and b['cooldown']<=0:
                    deal_damage(target,160 if b['kind']=='grand_cannon_defense' else 100 if b['kind']=='prism_tower' else 110*(1.5 if b.get('occupants') else 1) if b['kind']=='tesla' else 35 if b['kind']=='flak_cannon' else 30); b['cooldown']=1.6 if b['kind']=='tesla' else .8
                    self.shots.append([b['x'],b['y'],target['x'],target['y'],.15])
            if b['hp']<=0: self.buildings.remove(b)
        self.refresh_visibility()

    def draw(self):
        ores=self.ore
        self.ore=[(x,y) for x,y,amount in ores if amount>0]
        super().draw(present=False)
        self.ore=ores
        s=self.screen
        for b in self.buildings:
            x,y=b['x'],b['y']; c=side_color(b['side'])
            pygame.draw.rect(s,(14,21,24),(x-30,y-25,60,50),border_radius=4)
            pygame.draw.rect(s,c,(x-27,y-22,54,44),2)
            if b['kind'] in YR.BUILDINGS:
                footprint=self.building_rect(b)
                pygame.draw.rect(s,(78,84,71),footprint.inflate(-6,-6))
                pygame.draw.rect(s,c,footprint,3)
                pygame.draw.line(s,(152,150,118),footprint.topleft,footprint.topright,3)
            if b['kind']=='power':
                for offset in (-13,10): pygame.draw.rect(s,c,(x+offset,y-38,9,30))
            elif b['kind']=='refinery': pygame.draw.circle(s,(188,163,67),(x,y),15)
            elif b['kind']=='turret': pygame.draw.circle(s,c,(x,y),14,4)
            self.text({'power':'电厂','refinery':'矿场','barracks':'兵营','factory':'工厂','turret':'哨戒'}[b['kind']],x-18,y-10)
            pygame.draw.rect(s,c,(x-28,y+30,56*max(0,b['hp'])/self.BUILDINGS[b['kind']][1],4))
        for u in self.units:
            if u['kind']=='harvester':
                x,y=int(u['x']),int(u['y'])
                if not self.unit_sprites:
                    pygame.draw.rect(s,(219,180,67),(x-17,y-12,34,24),border_radius=3)
                pygame.draw.rect(s,(219,180,67),(x-15,y+25,30*u['cargo']/(700 if SIDE_FACTIONS.get(u['side'])=='苏军' else 350),3))
        for x in range(0,MAP_W,40):
            for y in range(0,MAP_H,40):
                if (x,y) not in self.explored:
                    pygame.draw.rect(s,(8,14,16),(x,y,40,40))
                elif not self.visible(x+20,y+20):
                    shade=pygame.Surface((40,40),pygame.SRCALPHA); shade.fill((4,9,15,170)); s.blit(shade,(x,y))
        if self.placing:
            x,y=ui_mouse_pos()
            pygame.draw.rect(s,PLAYER_COLOR,(x-30,y-25,60,50),2)
        pygame.draw.rect(s,(16,24,27),(FIELD,0,WIDTH-FIELD,HEIGHT))
        self.text('苏军指挥部',975,15,PLAYER_COLOR)
        self.text(f'$ {int(self.money)}',975,45,(240,211,115),True)
        supply,demand=self.power()
        self.text(f'电力 {demand} / {supply}',975,88,PLAYER_COLOR if supply>=demand else ENEMY_COLOR)
        labels=['1  犀牛坦克 $300','2  动员兵 $120','3  苏军采矿车 $500','Q  发电厂 $250','W  矿石精炼厂 $600','E  兵营 $350','T  战车工厂 $800','Y  哨戒炮 $400']
        for i,label in enumerate(labels):
            pygame.draw.rect(s,(38,57,58),(973,123+i*37,215,32),border_radius=3)
            self.text(label,982,130+i*37)
        self.text('生产队列',978,429,PLAYER_COLOR)
        for i,(kind,left,_) in enumerate(self.queue[:4]): self.text(f'{ {"tank":"坦克","infantry":"步兵","harvester":"采矿车"}[kind]}：{max(0,left):.0f}秒',978,455+i*22)
        for i,label in enumerate(['左键：选择／放置建筑','右键：移动／取消放置','A：全选作战单位','空格：暂停 | R: reset']): self.text(label,975,554+i*23)
        pygame.draw.rect(s,(38,57,45),(978,660,205,84))
        for u in self.units:
            if u['side']==0 or self.visible(u['x'],u['y']): pygame.draw.circle(s,side_color(u['side']),(978+int(u['x']/FIELD*205),660+int(u['y']/HEIGHT*84)),2)
        if self.result or self.paused:
            self.text(self.result or '游戏暂停',350,330,PLAYER_COLOR,True)
        present_screen(self.screen)

    def place(self,pos):
        kind=self.placing
        if not kind or pos[0]>=FIELD or self.paused or self.result:return
        cost,hp,_=self.BUILDINGS[kind]
        allies=[self.bases[0]]+[b for b in self.buildings if b['side']==0]
        if self.money>=cost and any(math.hypot(pos[0]-b['x'],pos[1]-b['y'])<180 for b in allies) and all(math.hypot(pos[0]-b['x'],pos[1]-b['y'])>75 for b in allies) and 35<pos[0]<FIELD-35 and 40<pos[1]<HEIGHT-40:
            self.money-=cost
            self.buildings.append(dict(x=pos[0],y=pos[1],kind=kind,hp=hp,side=0,cooldown=0))
            self.placing=None

    def run(self):
        running=True
        keys={pygame.K_q:'power',pygame.K_w:'refinery',pygame.K_e:'barracks',pygame.K_t:'factory',pygame.K_y:'turret'}
        while running:
            dt=min(self.clock.tick(60)/1000,.05)
            for e in ui_events():
                if e.type==pygame.QUIT: running=False
                elif e.type==pygame.KEYDOWN:
                    if e.key==pygame.K_ESCAPE: running=False
                    elif e.key==pygame.K_r:self.reset()
                    elif e.key==pygame.K_SPACE:self.paused=not self.paused
                    elif e.key in keys:self.placing=keys[e.key]
                    elif e.key in (pygame.K_1,pygame.K_2,pygame.K_3):self.buy({pygame.K_1:'tank',pygame.K_2:'infantry',pygame.K_3:'harvester'}[e.key])
                    elif e.key==pygame.K_a:self.selected=[u for u in self.units if u['side']==0 and u['kind'] not in ('harvester','mcv')]
                elif e.type==pygame.MOUSEBUTTONDOWN:
                    if self.result:
                        if e.button==1:
                            for index,(rect,_) in enumerate(self.debrief_buttons()):
                                if rect.collidepoint(e.pos):self.menu_action('new' if index==0 else 'back')
                        continue
                    if e.button==3:
                        if self.placing:self.placing=None
                        elif e.pos[0]<FIELD and not self.paused and not self.result:self.command(e.pos)
                    elif e.button==1:
                        if e.pos[0]>=FIELD:
                            index=(e.pos[1]-123)//37
                            if 123<=e.pos[1]<419:
                                if index<3:self.buy(['tank','infantry','harvester'][index])
                                else:self.placing=['power','refinery','barracks','factory','turret'][index-3]
                        elif self.placing:self.place(e.pos)
                        else:self.drag=e.pos
                elif e.type==pygame.MOUSEBUTTONUP and e.button==1 and self.drag:
                    rect=pygame.Rect(self.drag,(0,0)).union(pygame.Rect(e.pos,(1,1)))
                    self.selected=[u for u in self.units if u['side']==0 and (rect.collidepoint(u['x'],u['y']) if rect.width+rect.height>12 else math.hypot(u['x']-e.pos[0],u['y']-e.pos[1])<25)]
                    self.drag=None
            if not self.paused and not self.result:self.update(dt)
            self.draw()
        pygame.quit()


class Game3D(OriginalHotkeys,EnemyAI,BuildingSystems,CommandGame):
    ui_pointer=staticmethod(ui_mouse_pos)
    unit_rank=staticmethod(tank_rank)
    national_units=COUNTRY_UNITS
    country_rules=SIDE_COUNTRIES
    ai_defenses={'turret','tesla','flak_cannon','gattling_cannon','psychic_tower','prism_tower','tank_bunker','grand_cannon_defense'}
    unit_rules=UNIT_SPECS
    faction_rules=SIDE_FACTIONS
    are_hostile=staticmethod(hostile)
    apply_damage=staticmethod(deal_damage)
    map_width,map_height=MAP_W,MAP_H
    """Perspective software 3D renderer; world coordinates remain simulation coordinates."""
    BUILDINGS = dict(CommandGame.BUILDINGS, radar=(650,600,'雷达站'), battlelab=(1500,850,'作战实验室'), nuclear=(1000,1000,'核子反应堆'), tesla=(1200,600,'磁暴线圈'), flak_cannon=(800,500,'防空炮'),airfield=(1000,700,'空军指挥部'),service_depot=(800,850,'维修厂'),ore_purifier=(2500,900,'矿石精炼器'),prism_tower=(1500,650,'光棱塔'),grand_cannon_defense=(2000,900,'巨炮'))

    @staticmethod
    def building_category(kind):
        return 'defenses' if kind in YR.DEFENSES or kind in ('turret','tesla','flak_cannon','prism_tower','grand_cannon_defense') else 'structures'

    @property
    def construction(self):
        category=getattr(self,'sidebar_tab','structures')
        return self.constructions.get(category if category=='defenses' else 'structures')

    @construction.setter
    def construction(self,value):
        if not hasattr(self,'constructions'):self.constructions={'structures':None,'defenses':None}
        category=self.building_category(value['kind']) if value else ('defenses' if getattr(self,'sidebar_tab','')=='defenses' else 'structures')
        self.constructions[category]=value

    @property
    def queue(self):
        return self.unit_queues['infantry' if getattr(self,'sidebar_tab','')=='infantry' else 'vehicles']

    @queue.setter
    def queue(self,value):
        if not hasattr(self,'unit_queues'):self.unit_queues={'infantry':[],'vehicles':[]}
        self.unit_queues['infantry' if getattr(self,'sidebar_tab','')=='infantry' else 'vehicles']=value

    def __init__(self):
        self.zoom = 1.0
        self.yaw = 0.0
        self.pitch = .92
        self.meshes = []
        super().__init__()
        pygame.display.set_caption('红色警戒：钢铁前线 3D')
        self.unit_sprites.clear()

    def load_unit_sprites(self):
        return {}  # This view renders geometric models rather than image billboards.

    def reset(self):
        self.constructions={'structures':None,'defenses':None}
        self.unit_queues={'infantry':[],'vehicles':[]}
        super().reset()
        self.mode = None
        self.buildings=[]
        self.units=[u for u in self.units if u['kind'] not in ('harvester','mcv')]
        for u in self.units:u['x']=220 if u['side']==0 else 740
        for side,base in enumerate(self.bases):
            base.update(deployed=False,hp=1600)
            self.spawn(side,'mcv',base['x'],base['y'])
        self.selected=[u for u in self.units if u['side']==0 and u['kind']=='mcv']
        self.notice = '基地车就绪！选中基地车，按 D 展开建造厂。'
        self.notice_until = 8
        self.sidebar_scroll = 0
        self.groups = {}
        self.elite_trails = []
        self.init_hotkeys()
        self.container_hosts=[]
        self.action_effects=[]
        self.selected_structure=None
        self.pending_superweapon=None
        self.order_markers = []
        self.camera_drag=None
        self.minimap_drag=False
        self.scroll_velocity=(0.,0.)
        self.construction = None
        self.rally = (260, 400)
        self.sidebar_tab = 'structures'
        self.last_type_time = -10
        self.camera_center = (FIELD/2, HEIGHT/2)
        self.enemy_ai=dict(money=10000,production=None,construction=None,think=0,attack_in=65,stage='建立基地',spent=0,discovered=[])

    def play_unit_voice(self,unit,event):
        audio=getattr(self,'unit_audio',None)
        if audio and unit.get('side')==0:
            faction=SIDE_FACTIONS.get(unit.get('original_side',unit['side']),'苏军')
            return audio.play(faction,unit['kind'],event)
        return False

    def notify(self, message):
        self.notice = message
        self.notice_until = self.elapsed + 5

    def command(self, pos):
        if self.paused or self.result: return
        if self.original_order_click(pos):return
        for u in self.selected:
            for field in ('force_fire','escort_target','waypoints','force_move'):u.pop(field,None)
        enemies = [u for u in self.units+self.buildings if hostile(0,u['side']) and u['hp']>0 and self.visible(u['x'],u['y'])]
        enemies.extend(b for b in self.bases[1:] if hostile(0,b.get('side',1)) and b['hp']>0 and b.get('deployed',True) and self.visible(b['x'],b['y']))
        nearby = [u for u in enemies if math.dist((u['x'],u['y']),pos)<40]
        target = min(nearby,key=lambda u:math.dist((u['x'],u['y']),pos)) if nearby else None
        for unit in self.selected:
            unit.pop('entry_target',None)
            if unit.get('slave_miner'):self.pack_slave_miner(unit)
        super().command(pos)
        buildings=[b for b in self.buildings+self.bases if b['hp']>0 and math.dist((b['x'],b['y']),pos)<50]
        for unit in self.selected:
            if unit['kind'] in ('engineer','spy'):
                if buildings:unit['engineer_target']=min(buildings,key=lambda b:math.dist((b['x'],b['y']),pos))
                else:unit.pop('engineer_target',None)
        for u in self.selected:
            u['deployed']=False;u['guard']=False
            u['attack'] = target if u['kind']!='harvester' else None
            u['attack_move'] = self.mode=='attack_move' and u['kind']!='harvester'
        hosts=[b for b in self.buildings+self.units if b['hp']>0 and b['side']==0 and b.get('kind') in set(CONTAINERS)|{'grinder'} and math.dist((b['x'],b['y']),pos)<45]
        entered=0
        if hosts:
            host=min(hosts,key=lambda b:math.dist((b['x'],b['y']),pos))
            for unit in self.selected:
                if self.order_structure_entry(unit,host):entered+=1
        if self.selected:self.play_unit_voice(self.selected[0],'attack' if target else 'harvest' if self.selected[0]['kind']=='harvester' and any(o[2]>0 and math.dist(o[:2],pos)<35 for o in self.ore) else 'move')
        if entered:self.notify('正在进入建筑／载具；选中容器后按 D 或 U 释放')
        else:self.notify('攻击目标已确认' if target else '移动攻击' if self.mode=='attack_move' else '收到，正在移动')
        self.mode = None

    def buy(self, kind):
        category='infantry' if UNIT_SPECS[kind]['producer']=='barracks' else 'vehicles'
        limit=UNIT_SPECS[kind].get('build_limit')
        if limit and sum(v['side']==0 and v['kind']==kind and v['hp']>0 for v in self.units)+sum(item[0]==kind for queue in self.unit_queues.values() for item in queue)>=limit:
            self.notify('该英雄单位已达到建造上限');return
        if kind not in self.available_roster(0,category):self.notify('该单位不属于当前国家或科技条件未满足');return
        queue=self.unit_queues[category]
        count=len(queue)
        if kind in COUNTRY_UNITS.values() and COUNTRY_UNITS.get(SIDE_COUNTRIES.get(0))!=kind:
            self.notify('该单位为其他国家专属');return
        super().buy(kind)
        self.notify('单位已加入生产队列' if len(queue)>count else '无法生产：检查资金、生产建筑、雷达站或作战实验室')

    FOOTPRINTS = {'hq':(80,80),'power':(60,60),'refinery':(80,60),
                  'barracks':(60,60),'factory':(80,60),'turret':(40,40),'radar':(60,60),'battlelab':(80,80),'nuclear':(80,80),'tesla':(40,40),'flak_cannon':(40,40),'airfield':(80,80),'service_depot':(80,60),'ore_purifier':(80,80),'prism_tower':(40,40),'grand_cannon_defense':(60,60)}

    BUILDINGS.update(YR.BUILDINGS)
    FOOTPRINTS.update({kind:((20,20) if kind=='wall' else (80,60)) for kind in YR.BUILDINGS})

    def building_rect(self,building):
        w,h=self.FOOTPRINTS[building.get('kind','hq')]
        return pygame.Rect(round(building['x']-w/2),round(building['y']-h/2),w,h)

    def snap_building(self,pos,kind=None):
        w,h=self.FOOTPRINTS[kind or self.placing]
        # Align footprint edges to the same 20-pixel cells used by pathfinding.
        return (math.floor((pos[0]-w/2)/20+.5)*20+w/2,
                math.floor((pos[1]-h/2)/20+.5)*20+h/2)

    def placement_status(self,pos):
        if not self.placing:return False,'请先选中已完成的建筑',[]
        x,y=self.snap_building(pos)
        footprint=self.building_rect(dict(x=x,y=y,kind=self.placing))
        allies=[b for b in [self.bases[0]]+self.buildings if b.get('side',0)==0 and b['hp']>0 and b.get('deployed',True)]
        # Construction radius grows from the edges of completed allied buildings.
        in_range=any(math.hypot(max(0,abs(x-b['x'])-(footprint.width+self.building_rect(b).width)/2),
                                   max(0,abs(y-b['y'])-(footprint.height+self.building_rect(b).height)/2))<=80 for b in allies)
        blockers=[self.building_rect(b) for b in self.buildings+self.bases if b['hp']>0 and b.get('deployed',True)]
        cells=[];reason=''
        for cx in range(footprint.left,footprint.right,20):
            for cy in range(footprint.top,footprint.bottom,20):
                cell=pygame.Rect(cx,cy,20,20)
                issue=''
                if self.placing=='shipyard' and not 140<=y<=240:issue='造船厂须放置在北岸（纵坐标140—240）'
                elif cy<160 and self.placing!='shipyard':issue='海域不能放置陆地建筑'
                elif not pygame.Rect(0,0,MAP_W,MAP_H).contains(cell):issue='超出地图边界'
                elif not self.visible(cx+10,cy+10):issue='需要当前可见的地形'
                elif any(cell.colliderect(r) for r in blockers):issue='与现有建筑重叠'
                elif any(u['hp']>0 and not UNIT_SPECS[u['kind']].get('air') and cell.colliderect(pygame.Rect(u['x']-12,u['y']-12,24,24)) for u in self.units):issue='部队占用，先移开单位'
                if issue and not reason:reason=issue
                cells.append((cell,not issue and in_range))
        if not in_range:reason='超出基地扩建范围'
        return not reason,reason,cells

    def can_place(self,pos):
        return self.placement_status(pos)[0]

    def start_build(self, kind):
        if self.paused or self.result:return
        if not self.bases[0].get('deployed',True):self.notify('请先选中基地车并按 D 展开建造厂');return
        category=self.building_category(kind)
        if kind in SUPERWEAPONS:
            device=next((b for b in self.buildings if b['kind']==kind and b['side']==0 and b['hp']>0),None)
            if device:
                if device.get('charge',0)>=SUPERWEAPONS[kind] and self.structure_powered(0):self.pending_superweapon=device;self.mode='superweapon';self.placing=None
                else:self.notify('超级武器充能中或供电不足')
                return
        if kind not in self.available_roster(0,category):self.notify('该建筑不属于当前国家或科技条件未满足');return
        if self.constructions[category]:
            if self.constructions[category]['kind']==kind and self.constructions[category].get('paused'):
                self.constructions[category]['paused']=False;self.notify('施工继续');return
            if self.constructions[category]['kind']==kind and self.constructions[category]['left']<=0:
                self.placing=kind
                self.mode=None;self.drag=None
                self.notify('已选中建筑，左键点击地图放置，右键取消选择')
            else:self.notify('建筑正在施工，请先完成或取消当前项目')
            return
        owned={b['kind'] for b in self.buildings if b['side']==0}
        required=BUILDING_REQUIREMENTS.get(kind)
        if required and required not in owned:self.notify('需要先建造'+self.BUILDINGS[required][2]);return
        cost=self.BUILDINGS[kind][0]
        if self.money<cost:self.notify('资金不足');return
        self.money-=cost
        duration=cost/55
        self.constructions[category]=dict(kind=kind,left=duration,total=duration,cost=cost)
        self.placing=None
        self.notify('建筑施工开始')

    def cancel_build(self):
        if self.construction:
            self.money+=self.construction['cost']
            self.construction=None;self.placing=None
            self.notify('已取消施工，资金全额返还')

    def place(self,pos):
        if self.paused or self.result:return
        if not self.placing:return
        category=self.building_category(self.placing)
        project=self.constructions[category]
        if not project or project['left']>0 or self.placing!=project['kind']:return
        if self.can_place(pos):
            kind=self.placing
            pos=self.snap_building(pos)
            self.buildings.append(dict(x=pos[0],y=pos[1],hp=self.BUILDINGS[kind][1],kind=kind,side=0,cooldown=0,born=self.elapsed))
            self.constructions[category]=None;self.placing=None
            if kind=='refinery':self.spawn(0,'harvester',pos[0]+55,pos[1]+40)
            self.notify('建筑部署完成')
        else:self.notify('无法部署：'+self.placement_status(pos)[1])

    def radar_online(self):
        supply,demand=self.power()
        return supply>=demand and any(b['side']==0 and b['kind']=='radar' for b in self.buildings)

    def set_group(self, number, save=False):
        if save:
            self.groups[number]=list(self.selected)
            self.notify(f'已保存第 {number} 编队')
        else:
            self.selected=[u for u in self.groups.get(number,[]) if any(u is alive for alive in self.units)]
            self.notify(f'已选择第 {number} 编队：{len(self.selected)} 个单位')
            if self.selected:self.play_unit_voice(self.selected[0],'select')

    def spawn(self, side, kind, x=None, y=None):
        super().spawn(side,kind,x,y)
        if kind=='harvester' and SIDE_FACTIONS.get(side)=='尤里':self.units[-1].update(slave_miner=True,miner_deployed=True,slave_timer=0)
        if UNIT_SPECS[kind].get('naval'):
            self.units[-1].update(x=self.bases[side]['x'],y=90)
        if side==0 and x is None and hasattr(self,'buildings'):
            required=UNIT_SPECS[kind]['producer']
            producers=[b for b in self.buildings if b['side']==0 and b['kind']==required]
            if producers:
                b=producers[0];self.units[-1].update(x=min(MAP_W-25,b['x']+45),y=b['y']+35)
            if UNIT_SPECS[kind].get('naval'):self.units[-1].update(y=90)
            if kind!='harvester' and not UNIT_SPECS[kind].get('naval'):self.units[-1]['target']=producers[0].get('rally',getattr(self,'rally',(260,400))) if producers else getattr(self,'rally',(260,400))

    def service_building(self,pos):
        if self.paused or self.result:return
        allies=[self.bases[0]]+[b for b in self.buildings if b['side']==0]
        nearby=[b for b in allies if math.dist((b['x'],b['y']),pos)<45]
        if not nearby:return
        b=min(nearby,key=lambda b:math.dist((b['x'],b['y']),pos))
        if self.mode=='sell':
            if b is self.bases[0]:self.notify('建造厂不能出售');return
            self.money+=self.BUILDINGS[b['kind']][0]*.5
            self.eject_structure(b)
            self.buildings.remove(b);self.notify('建筑已出售，返还一半资金')
        else:
            b['repairing']=not b.get('repairing',False)
            self.notify('开始维修，每点耐久消耗 $0.5' if b['repairing'] else '维修已停止')

    def update(self,dt):
        self.update_tactical_orders(dt)
        self.update_building_functions(dt)
        supply,demand=self.power()
        for project in self.constructions.values():
            if project and project['left']>0 and not project.get('paused',False):
                project['left']=max(0,project['left']-dt*(1 if supply>=demand else .35))
                if project['left']==0:self.notify(self.BUILDINGS[project['kind']][2]+'建造完成，点击侧栏选择放置')
        for depot in self.buildings:
            if depot['kind'] in ('service_depot','shipyard') and depot['hp']>0 and self.structure_powered(depot['side']):
                for unit in self.units:
                    spec=UNIT_SPECS[unit['kind']]
                    compatible=bool(spec.get('naval'))==(depot['kind']=='shipyard')
                    if unit['side']==depot['side'] and spec['producer']!='barracks' and not spec.get('air') and compatible and unit['hp']>0 and math.dist((unit['x'],unit['y']),(depot['x'],depot['y']))<120:
                        amount=max(0,min(dt*20,spec['hp']-unit['hp'],self.side_money(unit['side'])*2))
                        unit['hp']+=amount;self.side_money(unit['side'],-amount*.5)
                        parasite=unit.pop('parasite',None)
                        if parasite:parasite['hp']=0
        for building in self.buildings:
            controller=building.get('controller')
            if controller and (controller['hp']<=0 or not any(controller is u for u in self.units)):
                building['side']=building.pop('original_side');building.pop('controller',None)
        self.update_enemy_ai(dt)
        super().update(dt)
        for side,base in enumerate(self.bases):
            if not base.get('deployed',True):
                vehicles=[u for u in self.units if u['side']==side and u['kind']=='mcv' and u['hp']>0]
                if vehicles:base.update(x=vehicles[0]['x'],y=vehicles[0]['y'])
                else:
                    base['hp']=0;self.result='基地沦陷' if side==0 else ('任务胜利' if all(b['hp']<=0 for i,b in enumerate(self.bases) if hostile(0,i)) else self.result)
        for effect in self.elite_trails[:]:
            effect[-1]-=dt
            if effect[-1]<=0:self.elite_trails.remove(effect)
        for u in self.units:
            if u.pop('promoted',False) and u['side']==0:
                self.notify('单位晋升：'+('精英单位' if tank_rank(u)==2 else '老兵单位'))
        for b in [self.bases[0]]+[b for b in self.buildings if b['side']==0]:
            maximum=1600 if b is self.bases[0] else self.BUILDINGS[b['kind']][1]
            if b.get('repairing') and b['hp']>0:
                amount=min(dt*35,maximum-b['hp'],self.money*2)
                b['hp']+=amount;self.money-=amount*.5
                if b['hp']>=maximum:b['repairing']=False
        # Separate overlapping units so production does not leave a stack of tanks.
        for i,u in enumerate(self.units):
            for v in self.units[i+1:]:
                if UNIT_SPECS[u['kind']].get('air') or UNIT_SPECS[v['kind']].get('air'):continue
                dx,dy=u['x']-v['x'],u['y']-v['y'];distance=math.hypot(dx,dy)
                minimum=16 if u['kind']=='infantry' and v['kind']=='infantry' else 29
                if distance<minimum:
                    if distance<.001:dx,dy,distance=1,0,1
                    push=min((minimum-distance)/2,dt*25)
                    for unit,sign in [(u,1),(v,-1)]:
                        unit['x']=max(20,min(MAP_W-20,unit['x']+sign*dx/distance*push))
                        unit['y']=max(20,min(MAP_H-20,unit['y']+sign*dy/distance*push))

    def deploy_mcv(self,unit):
        if self.paused or self.result or unit['hp']<=0:return False
        x,y=self.snap_building((unit['x'],unit['y']),'hq')
        rect=self.building_rect(dict(x=x,y=y))
        blockers=[self.building_rect(b) for b in self.buildings+self.bases if b['hp']>0 and b.get('deployed',True)]
        obstructed=(not pygame.Rect(0,0,MAP_W,MAP_H).contains(rect) or any(rect.colliderect(b) for b in blockers) or any(v is not unit and v['hp']>0 and not UNIT_SPECS[v['kind']].get('air') and rect.colliderect(pygame.Rect(v['x']-12,v['y']-12,24,24)) for v in self.units))
        if obstructed:
            if unit['side']==0:self.notify('无法展开：需要一块空地，请先移开附近部队')
            return False
        base=self.bases[unit['side']]
        base.update(x=x,y=y,hp=1600*unit['hp']/UNIT_SPECS['mcv']['hp'],deployed=True,born=self.elapsed)
        self.units=[v for v in self.units if v is not unit]
        self.selected=[v for v in self.selected if v is not unit]
        self.play_unit_voice(unit,'deploy')
        if unit['side']==0:self.notify('建造厂已展开！先建发电厂，再建矿场发展经济。')
        return True

    def update_enemy_ai(self,dt):
        if not hasattr(self,'enemy_ais'):
            self.ai_side=1;self.update_one_enemy(dt);return
        primary=self.enemy_ais[1]
        for side,ai in self.enemy_ais.items():
            self.ai_side=side;self.enemy_ai=ai;self.update_one_enemy(dt)
        self.ai_side=1;self.enemy_ai=primary

    def enemy_power(self,side=None):
        side=getattr(self,'ai_side',1) if side is None else side
        buildings=[b for b in self.buildings if b['side']==side and b['hp']>0]
        supply=100+sum(150+100*len(b.get('occupants',[])) if b['kind']=='power' else 1000 if b['kind']=='nuclear' else 0 for b in buildings)
        demand=sum(0 if b['kind'] in ('power','nuclear') else 100 if b['kind']=='tesla' else 50 for b in buildings)
        return supply,demand

    def enemy_build_position(self,kind):
        return self.ai_build_position(getattr(self,'ai_side',1),kind)

    def update_one_enemy(self,dt):
        self.update_ai_enemy(getattr(self,'ai_side',1),self.enemy_ai,dt)

    def cancel_mouse(self):
        self.placing=None
        self.mode=None
        self.drag=None
        self.selected=[]

    def selection_rect(self,start,end):
        # Inclusive bounds work identically in all four drag directions.
        x=max(0,min(MAP_W-1,end[0]));y=max(0,min(MAP_H-1,end[1]))
        return pygame.Rect(min(start[0],x),min(start[1],y),abs(start[0]-x)+1,abs(start[1]-y)+1)

    def box_candidates(self,rect):
        picked=[u for u in self.units if u['side']==0 and u['hp']>0 and not u.get('infesting') and rect.collidepoint(self.project(u['x'],u['y'],12)[0])]
        fighters=[u for u in picked if u['kind'] not in ('harvester','mcv')]
        return fighters or picked

    def finish_left_click(self,pos,mods=0):
        if not self.drag:return
        start=self.drag;self.drag=None
        dragging=math.dist(start,pos)>8
        if dragging:
            picked=self.box_candidates(self.selection_rect(start,pos))
        else:
            if not (0<=pos[0]<FIELD and 0<=pos[1]<HEIGHT):return
            if self.selected_structure and not self.selected and self.selected_structure.get('kind') in ('barracks','factory','refinery','airfield','shipyard'):
                world=self.ground(pos)
                if math.dist((self.selected_structure['x'],self.selected_structure['y']),world)>55:self.selected_structure['rally']=world;self.notify('生产建筑集结点已设置');return
            if self.selected and not mods & pygame.KMOD_SHIFT:
                self.command(self.ground(pos));return
            world=self.ground(pos)
            structures=[b for b in self.buildings if b.get('side')==0 and b['hp']>0 and math.dist((b['x'],b['y']),world)<40]
            self.selected_structure=min(structures,key=lambda b:math.dist((b['x'],b['y']),world)) if structures else None
            if self.selected_structure:
                self.selected=[];self.notify('选中'+self.BUILDINGS.get(self.selected_structure['kind'],(0,0,UNIT_SPECS.get(self.selected_structure['kind'],{}).get('name','建筑')))[2]+'：D 释放驻军；超武点击侧栏');return
            candidates=[u for u in self.units if u['side']==0 and u['hp']>0 and not u.get('infesting')]
            nearby=[u for u in candidates if math.dist(self.project(u['x'],u['y'],12)[0],pos)<max(12,22*self.zoom)]
            picked=[min(nearby,key=lambda u:math.dist(self.project(u['x'],u['y'],12)[0],pos))] if nearby else []
        if mods & pygame.KMOD_SHIFT:
            for u in picked:
                exists=any(u is v for v in self.selected)
                if exists and not dragging:self.selected=[v for v in self.selected if v is not u]
                elif not exists:self.selected.append(u)
        else:self.selected=picked
        if self.selected:self.play_unit_voice(self.selected[0],'select')

    def draw_selection_box(self):
        if not self.drag or math.dist(self.drag,ui_mouse_pos())<=8:return
        rect=self.selection_rect(self.drag,ui_mouse_pos())
        tint=pygame.Surface(rect.size,pygame.SRCALPHA);tint.fill((90,230,110,24))
        self.screen.blit(tint,rect)
        pygame.draw.rect(self.screen,(105,240,125),rect,1)
        picked=self.box_candidates(rect)
        for u in picked:
            (x,y),_=self.project(u['x'],u['y'],12)
            radius=round((14 if u['kind']=='infantry' else 26)*self.zoom)
            for dx,dy in ((-1,-1),(1,-1),(-1,1),(1,1)):
                corner=(x+dx*radius,y+dy*radius)
                pygame.draw.line(self.screen,(170,255,170),corner,(corner[0]-dx*7,corner[1]),2)
                pygame.draw.line(self.screen,(170,255,170),corner,(corner[0],corner[1]-dy*7),2)
        self.text(f'选择 {len(picked)} 个单位'+(' · 追加' if pygame.key.get_mods() & pygame.KMOD_SHIFT else ''),max(4,min(MAP_W-190,rect.right+8)),max(6,min(MAP_H-25,rect.bottom+6)),(155,255,160))

    def available_roster(self,side,category,technology=True):
        faction=SIDE_FACTIONS.get(side,'苏军')
        country=SIDE_COUNTRIES.get(side,'苏联')
        owned={b['kind'] for b in self.buildings if b['side']==side and b['hp']>0}
        if category in ('structures','defenses'):
            kinds=list(FACTION_BUILDINGS[faction][category])
            if country=='法国' and category=='defenses':kinds.append('grand_cannon_defense')
            if not technology:return kinds
            if not self.bases[side].get('deployed',True) or self.bases[side]['hp']<=0:return []
            return [k for k in kinds if not BUILDING_REQUIREMENTS.get(k) or BUILDING_REQUIREMENTS[k] in owned]
        kinds=list(FACTION_UNITS[faction][category])
        special=COUNTRY_UNITS.get(country)
        if special and ('infantry' if UNIT_SPECS[special]['producer']=='barracks' else 'vehicles')==category:kinds.append(special)
        if not technology:return kinds
        return [k for k in kinds if UNIT_SPECS[k]['producer'] in owned and set(UNIT_SPECS[k]['requires'])<=owned]

    def sidebar_items(self):
        kinds=self.available_roster(0,self.sidebar_tab)
        if self.sidebar_tab in ('structures','defenses'):
            names={'turret':'机枪碉堡','flak_cannon':'爱国者防空'} if SIDE_FACTIONS.get(0)=='盟军' else {}
            return [(k,f'{names.get(k,self.BUILDINGS[k][2])} ${self.BUILDINGS[k][0]}') for k in kinds]
        return [(k,f'{unit_name(k)} ${UNIT_SPECS[k]["cost"]}') for k in kinds]

    def activate_production_tab(self,category):
        self.sidebar_tab=category
        self.sidebar_scroll=0
        self.placing=None
        self.mode=None
        self.drag=None
        if category not in ('structures','defenses') or self.paused or self.result:return
        project=self.constructions[category]
        if not project:return
        items=self.sidebar_items()
        index=next((i for i,(kind,_) in enumerate(items) if kind==project['kind']),0)
        self.sidebar_scroll=max(0,index//2-8)
        if project['left']<=0:
            self.placing=project['kind']
            self.notify('已选中'+self.BUILDINGS[self.placing][2]+'：左键放置，右键／Esc取消选择')
        else:
            self.notify(self.BUILDINGS[project['kind']][2]+f'施工中：剩余 {project["left"]:.0f}秒')

    def handle_key(self, e):
        key=e.key
        if key==pygame.K_ESCAPE:
            self.placing=None;self.mode=None;self.drag=None
        elif key in (pygame.K_q,pygame.K_w,pygame.K_e,pygame.K_r):
            self.activate_production_tab({pygame.K_q:'structures',pygame.K_w:'defenses',pygame.K_e:'infantry',pygame.K_r:'vehicles'}[key])
        elif pygame.K_0<=key<=pygame.K_9:self.set_group(key-pygame.K_0,bool(e.mod & pygame.KMOD_CTRL))
        elif key==pygame.K_h:
            self.camera_center=(self.bases[0]['x'],self.bases[0]['y']);self.zoom=max(.85,self.zoom)
            if hasattr(self,'clamp_camera'):self.clamp_camera();self.scroll_velocity=(0.,0.)
        elif key==pygame.K_t and self.selected:
            kinds={u['kind'] for u in self.selected}
            all_map=self.elapsed-self.last_type_time<.5
            self.selected=[u for u in self.units if u['side']==0 and not u.get('infesting') and u['kind'] in kinds and (all_map or pygame.Rect(0,0,FIELD,HEIGHT).collidepoint(self.project(u['x'],u['y'])[0]))]
            self.last_type_time=self.elapsed
            if self.selected:self.play_unit_voice(self.selected[0],'select')
        elif key==pygame.K_s:
            for u in self.selected:u.update(target=None,attack=None,attack_move=False,guard=False)
            self.notify('部队停止')
        elif key==pygame.K_g:
            for u in self.selected:u.update(target=None,attack=None,attack_move=False,guard=True)
            self.notify('警戒当前位置')
        elif key==pygame.K_d:
            if self.paused or self.result:return
            if self.selected_structure:self.eject_structure(self.selected_structure)
            for u in self.selected[:]:
                self.play_unit_voice(u,'deploy')
                if u.get('slave_miner'):
                    if u.get('miner_deployed'):self.pack_slave_miner(u)
                    else:u.update(miner_deployed=True,target=None,attack=None)
                    self.notify('奴隶矿车已展开／收起');continue
                if u.get('occupants'):self.eject_structure(u)
                elif u['kind']=='mcv':self.deploy_mcv(u)
                elif u['kind'] in ('yuri_clone','yuri_prime'):
                    if self.elapsed>=u.get('psychic_blast_ready',0):
                        for victim in self.units:
                            if hostile(u['side'],victim['side']) and UNIT_SPECS[victim['kind']]['producer']=='barracks' and math.dist((u['x'],u['y']),(victim['x'],victim['y']))<140:deal_damage(victim,1000,u)
                        u['psychic_blast_ready']=self.elapsed+10
                        self.action_effects.append(dict(kind='psychic_dominator',x=u['x'],y=u['y'],born=self.elapsed,duration=1))
                elif u['kind'] in ('infantry','guardian','desolator','siege_chopper'):u.update(deployed=not u.get('deployed',False),target=None,attack=None)
            if any(u['kind']=='infantry' for u in self.selected):self.notify('步兵部署／解除部署')
        elif key==pygame.K_x:
            if self.paused or self.result:return
            for u in self.selected:
                angle=random.random()*math.tau
                u.update(target=(max(20,min(MAP_W-20,u['x']+math.cos(angle)*65)),max(20,min(MAP_H-20,u['y']+math.sin(angle)*65))),attack=None,attack_move=False,deployed=False)
            self.notify('部队散开')
        elif key==pygame.K_k:self.mode='repair';self.placing=None
        elif key==pygame.K_l:self.mode='sell';self.placing=None

    def project(self, x, y, z=0):
        dx, dy = x-self.camera_center[0], y-self.camera_center[1]
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        rx, ry = dx*c-dy*s, dx*s+dy*c
        depth = 1250 + ry*math.cos(self.pitch)-z*math.sin(self.pitch)
        scale = 1050*self.zoom / max(100, depth)
        return (FIELD/2+rx*scale, HEIGHT/2+(ry*math.sin(self.pitch)-z*math.cos(self.pitch))*scale), depth

    def ground(self, pos):
        # Inverse of the perspective camera on the ground plane.
        sx=(pos[0]-FIELD/2)/(1050*self.zoom)
        sy=(pos[1]-HEIGHT/2)/(1050*self.zoom)
        denom=math.sin(self.pitch)-sy*math.cos(self.pitch)
        if abs(denom)<1e-6: return (-1000,-1000)
        ry=1250*sy/denom
        rx=sx*(1250+ry*math.cos(self.pitch))
        c,s=math.cos(self.yaw),math.sin(self.yaw)
        return (rx*c+ry*s+self.camera_center[0], -rx*s+ry*c+self.camera_center[1])

    def face(self, vertices, color):
        projected=[self.project(*v) for v in vertices]
        self.meshes.append((sum(p[1] for p in projected)/len(projected),[p[0] for p in projected],color))

    def box(self,x,y,z,w,d,h,color,angle=0):
        c,s=math.cos(angle),math.sin(angle)
        pts=[]
        for zz in (z,z+h):
            for xx,yy in [(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)]:
                pts.append((x+xx*c-yy*s,y+xx*s+yy*c,zz))
        for ids,factor in [((0,1,5,4),.60),((1,2,6,5),.78),((2,3,7,6),.70),((3,0,4,7),.86),((4,5,6,7),1.15)]:
            self.face([pts[i] for i in ids],tuple(min(255,int(v*factor)) for v in color))

    def ring(self,x,y,r,color):
        points=[self.project(x+math.cos(i*math.tau/32)*r,y+math.sin(i*math.tau/32)*r,1)[0] for i in range(32)]
        pygame.draw.lines(self.screen,color,True,points,2)

    def model_unit(self,u):
        x,y,a=u['x'],u['y'],u['angle']; team=side_color(u['side'])
        if u['kind']=='infantry':
            phase=math.sin(self.elapsed*12) if u['target'] or u['side']==1 else 0
            self.box(x-3,y,0,4,5,10+phase*2,(48,56,47),a)
            self.box(x+3,y,0,4,5,10-phase*2,(48,56,47),a)
            if u.get('deployed'):self.box(x,y,0,20,18,8,(156,144,99),a)
            self.box(x,y,10,11,8,12,team,a)
            self.box(x,y,22,8,8,7,(131,140,85),a)
            self.box(x+math.cos(a)*9,y+math.sin(a)*9,16,19,3,3,(62,66,61),a)
        else:
            width=40 if u['kind']=='tank' else 45
            for offset in (-13,13):
                self.box(x-math.sin(a)*offset,y+math.cos(a)*offset,0,width,8,10,(43,48,46),a)
            self.box(x,y,7,width-5,23,12,(135,141,91) if u['kind']=='tank' else (189,145,49),a)
            self.box(x,y,19,17,18,10,team,a)
            if u['kind']=='tank':
                self.box(x+math.cos(a)*22,y+math.sin(a)*22,24,38,5 if u['side']==0 else 4,5 if u['side']==0 else 4,(122,135,107),a)
                if u['side']==0:
                    self.box(x,y,29,19,19,5,(145,75,61),a)
            else:
                self.box(x-math.cos(a)*9,y-math.sin(a)*9,20,19,19,8,(79,89,76),a)
                if u['cargo']>0:self.box(x-math.cos(a)*9,y-math.sin(a)*9,28,16,16,7*u['cargo']/350,(226,189,69),a)

    def model_building(self,b,hq=False):
        x,y=b['x'],b['y']; team=PLAYER_COLOR if b.get('side',0)==0 else ENEMY_COLOR
        kind='hq' if hq else b['kind']
        self.box(x,y,0,76 if hq else 62,65 if hq else 52,7,(71,77,73))
        if kind=='hq':
            self.box(x,y,7,63,50,40,(114,129,126))
            self.box(x,y,47,37,32,16,team)
            self.box(x+18,y,63,3,3,32,(178,188,184))
        elif kind=='power':
            self.box(x,y,7,47,38,20,team)
            for offset in (-15,15):self.box(x+offset,y,27,13,18,43,(125,134,132))
        elif kind=='refinery':
            self.box(x-13,y,7,25,38,46,(150,148,105))
            self.box(x+17,y,7,24,42,24,team)
            self.box(x+17,y,31,18,31,5,(200,173,73))
        elif kind=='radar':
            self.box(x,y,7,43,36,27,(110,130,130))
            self.box(x,y,34,7,7,28,team)
            self.box(x,y,57,37,9,19,(166,186,181),self.elapsed*.25)
        elif kind=='factory':
            self.box(x,y,7,55,45,35,(119,132,128))
            self.box(x,y,42,48,36,7,team)
            self.box(x,y+23,7,30,3,24,(35,45,48))
        elif kind=='turret':
            self.box(x,y,7,26,26,18,(124,132,122))
            self.box(x,y,25,20,20,13,team)
            self.box(x+16,y,31,33,5,5,(110,123,113))
        else:
            self.box(x,y,7,48,39,28,(129,139,121))
            self.box(x,y,35,52,43,9,team)
            self.box(x,y+20,7,12,3,20,(40,50,44))

    def draw(self):
        screen=self.screen
        screen.fill((15,23,32))
        screen.set_clip((0,0,FIELD,HEIGHT))
        self.meshes=[]
        for x in range(0,MAP_W,40):
            for y in range(0,MAP_H,40):
                seen=(x,y) in self.explored
                lit=self.visible(x+20,y+20)
                color=(47,66,47) if lit else (29,39,34) if seen else (10,18,23)
                if lit and (x//40+y//40)%2:color=(43,61,44)
                self.face([(x,y,0),(x+40,y,0),(x+40,y+40,0),(x,y+40,0)],color)
        # Paint terrain separately so ground tiles never cover tall models.
        self.flush_meshes()
        for x,y,amount in self.ore:
            if amount>0 and self.visible(x,y): self.box(x,y,0,7,8,5,(200,170,65),.5)
        for side,base in enumerate(self.bases):
            if side==0 or self.visible(base['x'],base['y']):self.model_building(dict(base,side=side),True)
        for b in self.buildings:
            if b['side']==0 or self.visible(b['x'],b['y']):self.model_building(b)
        for u in self.units:
            if u['side']==0 or self.visible(u['x'],u['y']):self.model_unit(u)
        self.flush_meshes()
        if self.rally:
            self.ring(*self.rally,12,(100,180,240))
        for u in self.selected:self.ring(u['x'],u['y'],24,(226,231,136))
        for u in self.units:
            if u['side']==1 and not self.visible(u['x'],u['y']):continue
            (x,y),_=self.project(u['x'],u['y'],40)
            hpmax=UNIT_SPECS[u['kind']]['hp']
            draw_rank_insignia(self.screen,u,x,y-27)
            pygame.draw.rect(screen,(23,29,28),(x-15,y-5,30,4))
            pygame.draw.rect(screen,side_color(u['side']),(x-15,y-5,30*max(0,u['hp'])/hpmax,4))
        for side,b in enumerate(self.bases):
            if side==0 or self.visible(b['x'],b['y']):
                (x,y),_=self.project(b['x'],b['y'],100)
                self.text('苏军基地' if side==0 else '敌军基地',x-36,y-25,side_color(side))
                pygame.draw.rect(screen,side_color(side),(x-30,y,60*max(0,b['hp'])/1600,4))
        for x,y,xx,yy,_ in self.shots:
            if self.visible(x,y):pygame.draw.line(screen,(255,227,133),self.project(x,y,24)[0],self.project(xx,yy,15)[0],2)
        for x,y,t in self.sparks:
            if self.visible(x,y):pygame.draw.circle(screen,(255,157,47),self.project(x,y,12)[0],max(2,int((.6-t)*35)),3)
        if self.placing:
            wx,wy=self.ground(ui_mouse_pos())
            valid=self.can_place((wx,wy))
            self.ring(wx,wy,40,PLAYER_COLOR if valid else ENEMY_COLOR)
        if self.drag:
            rect=pygame.Rect(self.drag,(0,0)).union(pygame.Rect(ui_mouse_pos(),(1,1)))
            pygame.draw.rect(screen,PLAYER_COLOR,rect,1)
        if self.elapsed<self.notice_until:self.text(self.notice,20,18,(240,220,145))
        if self.mode:self.text({'beacon':'信标：点击地图，Enter输入信息，Delete删除','superweapon':'超级武器：点击目标区域','repair':'维修模式：点击己方建筑','sell':'出售模式：点击己方建筑','attack_move':'移动攻击：右键指定目的地','rally':'集结点：左键点击战场，新部队将自动前往'}[self.mode],20,46,PLAYER_COLOR)
        screen.set_clip(None)
        self.draw_panel()
        if self.result or self.paused:
            overlay=pygame.Surface((FIELD,HEIGHT),pygame.SRCALPHA);overlay.fill((0,0,0,140));screen.blit(overlay,(0,0))
            self.text(self.result or '游戏暂停',350,320,PLAYER_COLOR,True)
            self.text('点击结算按钮重新作战' if self.result else 'Esc 打开菜单',360,365)
        present_screen(self.screen)

    def flush_meshes(self):
        for _,points,color in sorted(self.meshes,key=lambda item:item[0],reverse=True):
            pygame.draw.polygon(self.screen,color,points)
            pygame.draw.lines(self.screen,tuple(max(0,int(c*.7)) for c in color),True,points,1)
        self.meshes=[]

    RADAR_RECT = pygame.Rect(978,40,204,132)
    TABS = [('Q 建筑','structures'),('W 防御','defenses'),('E 步兵','infantry'),('R 战车','vehicles')]

    def card_rect(self,index):
        return pygame.Rect(979+(index%2)*104,294+(index//2-getattr(self,'sidebar_scroll',0))*48,100,46)

    def sidebar_right_click(self,pos):
        if self.paused or self.result:return
        for i,(kind,_) in enumerate(self.sidebar_items()):
            if not pygame.Rect(977,294,208,432).collidepoint(pos) or not self.card_rect(i).collidepoint(pos):continue
            if self.sidebar_tab in ('structures','defenses'):
                project=self.constructions[self.sidebar_tab]
                if not project or project['kind']!=kind:return
                if project.get('paused') or project['left']<=0:self.cancel_build()
                else:
                    project['paused']=True;self.placing=None
                    self.notify('施工暂停：左键继续，右键取消并退款')
            else:
                queue=self.unit_queues[self.sidebar_tab]
                if not queue:return
                if not hasattr(self,'production_paused'):self.production_paused={}
                if queue[0][0]==kind and not self.production_paused.get(self.sidebar_tab):
                    self.production_paused[self.sidebar_tab]=True
                    self.notify('生产暂停：左键继续，右键退订一个单位')
                else:
                    index=next((j for j in range(len(queue)-1,-1,-1) if queue[j][0]==kind),None)
                    if index is not None:
                        self.money+=queue.pop(index)[2]
                        if not queue:self.production_paused[self.sidebar_tab]=False
                        self.notify('单位订单已取消，资金全额返还')
            return
        self.cancel_mouse()

    def sidebar_click(self,pos):
        for i,(_,tab) in enumerate(self.TABS):
            if pygame.Rect(977+i*54,260,52,32).collidepoint(pos):self.activate_production_tab(tab);return
        for i,(kind,_) in enumerate(self.sidebar_items()):
            if pygame.Rect(977,294,208,432).collidepoint(pos) and self.card_rect(i).collidepoint(pos):
                if self.sidebar_tab in ('structures','defenses'):self.start_build(kind)
                else:
                    if getattr(self,'production_paused',{}).get(self.sidebar_tab) and self.queue and self.queue[0][0]==kind:
                        self.production_paused[self.sidebar_tab]=False;self.notify('生产继续')
                    else:
                        for _ in range(5 if pygame.key.get_mods() & pygame.KMOD_SHIFT else 1):self.buy(kind)
                return
        for i,mode in enumerate(('repair','sell','rally')):
            if pygame.Rect(979+i*69,224,65,28).collidepoint(pos):
                self.mode=mode;self.placing=None;return
        

    def cameo_label(self,label,x,y,width,color=(238,225,187)):
        text=self.font.render(label,True,color)
        scale=min(width/max(1,text.get_width()),11/max(1,text.get_height()))
        image=pygame.transform.smoothscale(text,(max(1,round(text.get_width()*scale)),max(1,round(text.get_height()*scale))))
        self.screen.blit(image,(x,y))

    def draw_production_shade(self,rect,remaining):
        remaining=max(0,min(1,remaining))
        height=round((rect.h-4)*remaining)
        if height<=0:return
        # Reveal from the top; unfinished work remains gray at the bottom.
        mask=pygame.Surface((rect.w-4,height),pygame.SRCALPHA)
        mask.fill((115,115,115,200))
        self.screen.blit(mask,(rect.x+2,rect.bottom-2-height))
        pygame.draw.line(self.screen,(197,197,183),(rect.x+2,rect.bottom-2-height),(rect.right-3,rect.bottom-2-height))

    def draw_cameo(self,kind,rect):
        if not hasattr(self,'cameos'):self.cameos={}
        icon_key=(SIDE_FACTIONS.get(0,'苏军'),kind)
        original=YR.icon_path(icon_key[0],kind)
        if original and original.is_file():
            if icon_key not in self.cameos:self.cameos[icon_key]=pygame.image.load(str(original)).convert()
            self.screen.blit(pygame.transform.smoothscale(self.cameos[icon_key],(rect.w-6,rect.h-6)),(rect.x+3,rect.y+3));return
        if kind not in self.cameos:
            tile=pygame.Surface((91,45));tile.fill((29,36,34))
            for y in range(45):pygame.draw.line(tile,(43-y//4,47-y//5,44-y//5),(0,y),(91,y))
            sprite=self.unit_sprites.get((kind,0,0))
            if sprite:
                tile.blit(sprite,sprite.get_rect(center=(45,24)))
            else:
                pygame.draw.rect(tile,(58,59,54),(13,18,64,23))
                pygame.draw.rect(tile,(169,72,57),(17,13,56,23),2)
                if kind=='power':
                    for x in (25,52):pygame.draw.rect(tile,(142,149,140),(x,4,10,28))
                elif kind=='refinery':
                    for x in (30,56):pygame.draw.circle(tile,(170,145,72),(x,23),12)
                elif kind=='radar':
                    pygame.draw.line(tile,(161,166,153),(45,31),(45,8),3)
                    pygame.draw.ellipse(tile,(163,181,167),(29,3,32,14),3)
                elif kind=='nuclear':
                    for x in (29,58):
                        pygame.draw.polygon(tile,(159,164,137),[(x-9,35),(x-5,5),(x+5,5),(x+9,35)])
                elif kind=='tesla':
                    pygame.draw.line(tile,(160,171,160),(45,35),(45,4),5)
                    for y in (8,15,22):pygame.draw.ellipse(tile,(123,201,237),(32,y,26,6),2)
                elif kind in ('turret','flak_cannon'):
                    pygame.draw.circle(tile,(173,74,58),(44,23),11)
                    pygame.draw.line(tile,(187,166,121),(44,23),(76,16),5)
                else:
                    pygame.draw.polygon(tile,(119,132,116),[(15,14),(43,3),(76,14)])
                    pygame.draw.rect(tile,(14,21,23),(34,23,20,17))
            self.cameos[kind]=tile
        self.screen.blit(pygame.transform.smoothscale(self.cameos[kind],(94,38)),(rect.x+3,rect.y+3))

    def panel_label(self,label,x,y,width,color=(238,225,187),large=False):
        rendered=(self.big if large else self.font).render(label,True,color)
        if rendered.get_width()>width:
            ratio=width/rendered.get_width()
            rendered=pygame.transform.smoothscale(rendered,(width,max(1,round(rendered.get_height()*ratio))))
        self.screen.blit(rendered,(x,y))

    def draw_panel(self):
        s=self.screen
        pygame.draw.rect(s,(42,37,35),(FIELD,0,WIDTH-FIELD,HEIGHT))
        pygame.draw.rect(s,(119,53,43),(FIELD,0,5,HEIGHT))
        for x in (970,WIDTH-10):
            pygame.draw.line(s,(85,77,67),(x,0),(x,HEIGHT),2)
            for y in range(16,HEIGHT,64):
                pygame.draw.circle(s,(18,21,21),(x,y),3)
                pygame.draw.circle(s,(111,105,87),(x-1,y-1),1)
        self.text('★ '+SIDE_FACTIONS.get(0,'苏军')+'作战指挥部 ★',985,9,(232,185,115))
        
        pygame.draw.rect(s,(12,17,16),self.RADAR_RECT.inflate(6,6))
        pygame.draw.rect(s,(119,106,80),self.RADAR_RECT.inflate(6,6),2)
        radar=self.RADAR_RECT
        pygame.draw.rect(s,(17,28,22),radar)
        if self.radar_online():
            for x in range(0,MAP_W,40):
                for y in range(0,MAP_H,40):
                    if (x,y) in self.explored:pygame.draw.rect(s,(47,67,43),(radar.x+x/MAP_W*radar.w,radar.y+y/MAP_H*radar.h,math.ceil(40/MAP_W*radar.w),math.ceil(40/MAP_H*radar.h)))
            for b in self.buildings+[dict(v,side=i) for i,v in enumerate(self.bases)]:
                if b['hp']>0 and b.get('deployed',True) and (b['side']==0 or self.visible(b['x'],b['y'])):pygame.draw.rect(s,side_color(b['side']),(radar.x+b['x']/MAP_W*radar.w-2,radar.y+b['y']/MAP_H*radar.h-2,5,5))
            for u in self.units:
                if u['side']==0 or self.visible(u['x'],u['y']):pygame.draw.circle(s,side_color(u['side']),(round(radar.x+u['x']/MAP_W*radar.w),round(radar.y+u['y']/MAP_H*radar.h)),2)
            left=max(0,self.camera_center[0]-FIELD/(2*self.zoom));top=max(0,self.camera_center[1]-HEIGHT/(2*self.zoom))
            right=min(MAP_W,self.camera_center[0]+FIELD/(2*self.zoom));bottom=min(MAP_H,self.camera_center[1]+HEIGHT/(2*self.zoom))
            pygame.draw.rect(s,(225,228,178),(radar.x+left/MAP_W*radar.w,radar.y+top/MAP_H*radar.h,max(1,(right-left)/MAP_W*radar.w),max(1,(bottom-top)/MAP_H*radar.h)),1)
        else:
            for y in range(radar.top,radar.bottom,5):pygame.draw.line(s,(26,35,28),(radar.left,y),(radar.right-1,y))
            self.text('雷达离线',1039,83,(133,151,131))
            self.text('建造雷达站并保持供电',988,117,(133,151,131))
        self.panel_label(f'$ {int(self.money):,}',986,177,194,(255,216,105),True)
        supply,demand=self.power();powered=supply>=demand
        pygame.draw.rect(s,(18,22,19),(979,215,203,5))
        pygame.draw.rect(s,(108,194,89) if powered else (239,79,51),(979,215,203*min(1,supply/max(1,demand)),5))
        self.panel_label(f'电力 {demand}/{supply}',1082,204,99,(171,193,135) if powered else (255,117,80))
        for i,(label,mode) in enumerate([('维修 K','repair'),('出售 L','sell'),('集结点','rally')]):
            rect=pygame.Rect(979+i*69,224,65,28)
            pygame.draw.rect(s,(117,60,46) if self.mode==mode else (65,62,52),rect)
            self.text(label,rect.x+4,rect.y+4,(220,210,176))
        for i,(label,tab) in enumerate(self.TABS):
            rect=pygame.Rect(977+i*54,260,52,32)
            pygame.draw.rect(s,(138,57,42) if self.sidebar_tab==tab else (56,52,45),rect)
            self.panel_label(label,rect.x+3,rect.y+8,46,(245,215,165))
            busy=self.constructions.get(tab) if tab in ('structures','defenses') else self.unit_queues[tab]
            if busy:pygame.draw.circle(s,(127,245,113) if isinstance(busy,dict) and busy['left']<=0 else (255,204,80),(rect.right-5,rect.top+4),3)
        s.set_clip((977,294,208,432))
        self.sidebar_scroll=min(self.sidebar_scroll,max(0,math.ceil(len(self.sidebar_items())/2)-9))
        for i,(kind,label) in enumerate(self.sidebar_items()):
            rect=self.card_rect(i);active=self.construction and self.construction['kind']==kind
            pygame.draw.rect(s,(137,62,44) if self.placing==kind else (94,87,68),rect)
            pygame.draw.line(s,(166,155,120),rect.topleft,rect.topright,2)
            pygame.draw.line(s,(26,28,23),rect.bottomleft,rect.bottomright,3)
            self.draw_cameo(kind,rect)
            pygame.draw.rect(s,(15,19,16),(rect.x+3,rect.y+2,rect.w-6,12))
            self.cameo_label(label.split(' $')[0],rect.x+4,rect.y+2,rect.w-8)
            price=self.BUILDINGS[kind][0] if kind in self.BUILDINGS else UNIT_SPECS[kind]['cost']
            pygame.draw.rect(s,(15,19,16),(rect.x+3,rect.bottom-14,48,11))
            self.cameo_label(f'${price}',rect.x+4,rect.bottom-14,48,(245,206,106))
            if active:
                c=self.construction
                if c['left']>0:
                    self.draw_production_shade(rect,c['left']/c['total'])
                    if c.get('paused'):self.panel_label('暂停',rect.x+52,rect.y+25,44,(255,221,133))
                else:
                    self.text('选中' if self.placing==kind else '就绪',rect.right-40,rect.y+23,(163,255,144))
            owned={b['kind'] for b in self.buildings if b['side']==0 and b['hp']>0}
            if kind in UNIT_SPECS:
                spec=UNIT_SPECS[kind];missing=set((spec['producer'],)+tuple(spec['requires']))-owned
            else:
                requirement=BUILDING_REQUIREMENTS.get(kind)
                missing={requirement} - owned if requirement else set()
                if not self.bases[0].get('deployed',True):missing.add('hq')
            if missing:
                veil=pygame.Surface(rect.size,pygame.SRCALPHA);veil.fill((0,0,0,145));s.blit(veil,rect)
                self.panel_label('科技未解锁',rect.x+5,rect.y+15,90,(191,183,157))
            queued=sum(item[0]==kind for item in self.queue)
            if queued:
                self.text(str(queued),rect.right-19,rect.y+4,(255,237,114))
                if self.queue[0][0]==kind:
                    if getattr(self,'production_paused',{}).get(self.sidebar_tab):self.text('暂停',rect.x+5,rect.y+4,(255,211,101))
                    duration=UNIT_SPECS[kind]['time']
                    self.draw_production_shade(rect,self.queue[0][1]/duration)
        s.set_clip(None)
        # Empty cameos retain the original two-column production rack.
        for i in range(len(self.sidebar_items()),18):
            rect=self.card_rect(i)
            pygame.draw.rect(s,(31,33,28),rect)
            pygame.draw.rect(s,(76,74,57),rect,1)
        if self.selected_structure and self.selected_structure['hp']>0:
            selected=self.selected_structure
            status=f'驻军 {len(selected.get("occupants",[]))} · D释放'
            if selected['kind'] in SUPERWEAPONS:status=f'充能 {selected.get("charge",0):.0f}/{SUPERWEAPONS[selected["kind"]]} · 点击侧栏启动'
            self.panel_label(status,984,735,200,(225,210,139))
        else:self.panel_label(f'已选 {len(self.selected)}   左键生产 / 右键暂停、退订',984,735,200,(190,179,140))

    def run(self):
        keys={pygame.K_q:'power',pygame.K_w:'refinery',pygame.K_e:'barracks',pygame.K_t:'factory',pygame.K_y:'turret',pygame.K_d:'radar'}
        running=True
        while running:
            dt=min(self.clock.tick(120)/1000,.05)*self.game_speed
            if getattr(self,'menu_page',None):
                for event in ui_events():
                    if event.type==pygame.QUIT:running=False
                    elif self.menu_page:self.menu_event(event)
                if running and self.menu_page:self.draw_menu()
                continue
            for e in ui_events():
                if e.type==pygame.QUIT:running=False
                elif e.type==pygame.MOUSEWHEEL:
                    if ui_mouse_pos()[0]>=FIELD:self.sidebar_scroll=max(0,min(max(0,math.ceil(len(self.sidebar_items())/2)-9),self.sidebar_scroll-e.y))
                    elif isinstance(self,Game2D):self.zoom_camera(e.y,ui_mouse_pos())
                    else:self.zoom=max(.65,min(1.65,self.zoom+e.y*.08))
                elif e.type==pygame.KEYDOWN:self.handle_key(e)
                elif e.type==pygame.KEYUP and e.key==pygame.K_z:self.finish_waypoints()
                elif e.type==pygame.MOUSEBUTTONDOWN:
                    if self.result:
                        if e.button==1:
                            for index,(rect,_) in enumerate(self.debrief_buttons()):
                                if rect.collidepoint(e.pos):self.menu_action('new' if index==0 else 'back')
                        continue
                    if e.button==3:
                        if e.pos[0]>=FIELD:self.sidebar_right_click(e.pos)
                        elif isinstance(self,Game2D):self.begin_camera_drag(e.pos)
                        else:self.cancel_mouse()
                        continue
                    if isinstance(self,Game2D) and self.RADAR_RECT.collidepoint(e.pos):
                        self.minimap_drag=e.button==1
                        self.minimap_click(e.pos,e.button);continue
                    if e.button==1:
                        if e.pos[0]>=FIELD:
                            self.sidebar_click(e.pos)
                        elif pygame.key.get_mods() & pygame.KMOD_CTRL and pygame.key.get_mods() & pygame.KMOD_SHIFT:
                            self.mode='attack_move';self.command(self.ground(e.pos))
                        elif self.mode=='beacon':
                            point=self.ground(e.pos);self.beacons.append(dict(x=point[0],y=point[1],born=self.elapsed,text='信标'));self.last_radar_event=point;self.mode=None
                        elif self.mode=='superweapon':
                            if self.pending_superweapon and self.activate_superweapon(self.pending_superweapon,self.ground(e.pos)):self.notify('超级武器已启动')
                            else:self.notify('无法启动：检查充能、供电或目标')
                            self.mode=None;self.pending_superweapon=None
                        elif self.mode=='rally':
                            pos=self.ground(e.pos)
                            self.rally=(max(25,min(MAP_W-25,pos[0])),max(25,min(MAP_H-25,pos[1])))
                            self.mode=None;self.notify('生产集结点已设置')
                        elif self.mode in ('repair','sell'):self.service_building(self.ground(e.pos))
                        elif self.placing:self.place(self.ground(e.pos))
                        else:self.drag=e.pos
                elif e.type==pygame.MOUSEMOTION:
                    if isinstance(self,Game2D):self.move_camera_drag(e.pos)
                    if self.minimap_drag:self.minimap_click(e.pos,1)
                elif e.type==pygame.MOUSEBUTTONUP:
                    if e.button==3 and isinstance(self,Game2D):self.end_camera_drag(e.pos)
                    elif e.button==1:
                        self.minimap_drag=False
                        if self.drag:self.finish_left_click(e.pos,pygame.key.get_mods())
            if getattr(self,'menu_page',None):continue
            pressed=pygame.key.get_pressed()
            if isinstance(self,Game2D):self.update_camera(dt,pressed)
            else:self.yaw+=(pressed[pygame.K_RIGHT]-pressed[pygame.K_LEFT])*dt*.7
            if not self.paused and not self.result:self.update(dt)
            self.draw()
        pygame.quit()


class Game2D(Game3D):
    """Top-down sprite view sharing the current economy and command system."""
    def __init__(self):
        super().__init__()
        self.unit_sprites = Game.load_unit_sprites(self)
        self.add_expansion_sprites()
        self.music=BackgroundMusic()
        self.unit_audio=UnitAudio()
        self.world_surface = pygame.Surface((MAP_W, MAP_H)).convert()
        self.terrain_surface=pygame.Surface((MAP_W,MAP_H)).convert()
        self.terrain_surface.fill((29,44,37))
        pygame.draw.rect(self.terrain_surface,(24,57,76),(0,0,MAP_W,160))
        pygame.draw.line(self.terrain_surface,(145,135,85),(0,160),(MAP_W,160),5)
        for x in range(0,MAP_W,40):pygame.draw.line(self.terrain_surface,(36,53,43),(x,0),(x,MAP_H))
        for y in range(0,MAP_H,40):pygame.draw.line(self.terrain_surface,(36,53,43),(0,y),(MAP_W,y))
        self.fog_tile=pygame.Surface((40,40),pygame.SRCALPHA)
        self.fog_tile.fill((4,9,15,165))
        pygame.display.set_caption('红色警戒2：尤里的复仇 · 重制项目')

    def add_expansion_sprites(self):
        for kind in ('mcv','flak_soldier','tesla_soldier','flak_track','apocalypse','kirov'):
            for side in (0,1):
                c=side_color(side)
                tile=pygame.Surface((80,64),pygame.SRCALPHA)
                if kind=='mcv':
                    pygame.draw.rect(tile,(38,42,35),(8,18,65,32),border_radius=5)
                    pygame.draw.rect(tile,(151,155,119),(12,20,55,24))
                    pygame.draw.rect(tile,c,(13,22,18,20))
                    for x in (37,48,59):pygame.draw.rect(tile,(80,88,77),(x,18,5,28))
                elif kind=='kirov':
                    pygame.draw.ellipse(tile,(158,154,121),(4,13,72,33))
                    pygame.draw.ellipse(tile,c,(4,13,72,33),3)
                    pygame.draw.rect(tile,(91,95,86),(29,45,23,9))
                    pygame.draw.polygon(tile,c,[(7,18),(2,4),(21,15)])
                elif kind in ('flak_track','apocalypse'):
                    pygame.draw.rect(tile,(29,36,31),(15,15,49,35),border_radius=4)
                    pygame.draw.rect(tile,(129,139,101),(18,20,44,25))
                    pygame.draw.rect(tile,c,(29,23,24,19))
                    for offset in (-5,5):pygame.draw.line(tile,(202,202,156),(42,32+offset),(75,32+offset),4)
                    if kind=='flak_track':pygame.draw.circle(tile,(97,108,83),(43,32),12,3)
                else:
                    pygame.draw.circle(tile,(107,127,98),(39,28),10)
                    pygame.draw.rect(tile,c,(31,32,18,15))
                    pygame.draw.line(tile,(120,204,250) if kind=='tesla_soldier' else (172,176,132),(41,31),(66,26),5)
                size=30 if 'soldier' in kind else 68 if kind=='kirov' else 60
                tile=pygame.transform.smoothscale(tile,(size,round(size*.8)))
                for direction in range(SPRITE_DIRECTIONS):self.unit_sprites[kind,side,direction]=pygame.transform.rotate(tile,-direction*360/SPRITE_DIRECTIONS)

    def command(self,pos):
        if self.paused or self.result or not self.selected:return
        super().command(pos)
        attacking=any(u.get('attack') for u in self.selected)
        self.order_markers.append(dict(x=pos[0],y=pos[1],time=self.elapsed,attack=attacking))
        self.order_markers=self.order_markers[-6:]

    def draw_damage_smoke(self,entity,maximum):
        if entity['hp']<=0 or entity['hp']>=maximum*.5:return
        if entity.get('side',0)>0 and not self.visible(entity['x'],entity['y']):return
        x=entity.get('render_x',entity['x']);y=entity.get('render_y',entity['y'])
        for i in range(3):
            age=(self.elapsed*.7+i/3)%1
            shade=round(90-age*40)
            pygame.draw.circle(self.screen,(shade,shade,shade-5),(round(x+math.sin(i*2+age*3)*7),round(y-10-age*29)),round(2+age*5))
        if entity['hp']<maximum*.25:
            pygame.draw.circle(self.screen,(245,135,40),(round(x+4),round(y-7)),3+int(self.elapsed*8)%3)

    def draw_battle_details(self):
        s=self.screen
        for b in self.buildings+[v for v in self.bases if v.get('deployed',True)]:
            if b.get('side',0)>0 and not self.visible(b['x'],b['y']):continue
            maximum=1600 if 'kind' not in b else self.BUILDINGS[b['kind']][1]
            self.draw_damage_smoke(b,maximum)
            age=self.elapsed-b.get('born',-10)
            if 0<=age<1.2:
                rect=self.building_rect(b)
                height=max(2,round(rect.height*(1-age/1.2)))
                mask=pygame.Surface((rect.width,height),pygame.SRCALPHA);mask.fill((175,146,71,100))
                s.blit(mask,(rect.left,rect.bottom-height))
                pygame.draw.rect(s,(221,187,94),rect,1)
                for x in range(rect.left,rect.right,12):pygame.draw.line(s,(210,181,102),(x,rect.bottom),(min(rect.right,x+7),rect.bottom-7),2)
        for u in self.units:
            self.draw_damage_smoke(u,UNIT_SPECS[u['kind']]['hp'])
            if any(u is v for v in self.selected):
                groups=[str(number) for number,units in self.groups.items() if any(u is v for v in units)]
                if groups:self.text('/'.join(groups),u.get('render_x',u['x'])+18,u.get('render_y',u['y'])-18,(210,239,191))
        for x,y,xx,yy,t in self.shots:
            if not self.visible(x,y):continue
            source=min(self.units,key=lambda u:math.dist((x,y),(u['x'],u['y'])),default=None)
            kind=source['kind'] if source and math.dist((x,y),(source['x'],source['y']))<30 else ''
            angle=math.atan2(yy-y,xx-x)
            muzzle=(round(x+math.cos(angle)*24),round(y+math.sin(angle)*24))
            if kind=='tesla_soldier':
                points=[(x+(xx-x)*i/8,y+(yy-y)*i/8+(0 if i in (0,8) else math.sin(i*4+self.elapsed*60)*6)) for i in range(9)]
                pygame.draw.lines(s,(104,189,255),False,points,3)
                pygame.draw.lines(s,(229,247,255),False,points,1)
            else:
                pygame.draw.circle(s,(255,161,54),muzzle,6 if t>.07 else 3)
                pygame.draw.circle(s,(255,246,181),muzzle,3)
                progress=max(0,min(1,1-t/.13))
                pygame.draw.circle(s,(255,228,145),(round(x+(xx-x)*progress),round(y+(yy-y)*progress)),3)

    def draw_order_overlay(self):
        for marker in self.order_markers:
            age=self.elapsed-marker['time'];(x,y),_=self.project(marker['x'],marker['y'])
            color=(255,105,80) if marker['attack'] else (112,248,128)
            radius=round(8+age*15)
            for dx,dy in ((-1,-1),(1,-1),(-1,1),(1,1)):
                corner=(x+dx*radius,y+dy*radius)
                pygame.draw.line(self.screen,color,corner,(corner[0]-dx*7,corner[1]),2)
                pygame.draw.line(self.screen,color,corner,(corner[0],corner[1]-dy*7),2)
        supply,demand=self.power()
        if supply<demand and int(self.elapsed*2)%2==0:self.text('电力不足：生产减速，雷达与防御受影响',18,70,(255,144,75))

    def draw_context_cursor(self):
        x,y=ui_mouse_pos()
        if self.camera_drag and self.camera_drag['moved']:
            pygame.mouse.set_visible(False)
            pygame.draw.circle(self.screen,(235,214,147),(x,y),8,2)
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):pygame.draw.line(self.screen,(235,214,147),(x+dx*10,y+dy*10),(x+dx*16,y+dy*16),2)
            return
        direction=self.scroll_direction((x,y),pygame.key.get_pressed(),pygame.mouse.get_focused())
        edge=(x<12 or x>=WIDTH-12 or FIELD-12<=x<FIELD or (x<FIELD and (y<12 or y>=HEIGHT-12)))
        if edge and any(direction) and not self.paused and not self.result:
            pygame.mouse.set_visible(False)
            dx,dy=direction
            cx=max(18,min(WIDTH-18,x));cy=max(18,min(MAP_H-18,y))
            tip=(cx+dx*11,cy+dy*11)
            tail=(cx-dx*8,cy-dy*8)
            pygame.draw.line(self.screen,(238,213,137),tail,tip,3)
            pygame.draw.polygon(self.screen,(238,213,137),[tip,(cx+dx*3-dy*7,cy+dy*3+dx*7),(cx+dx*3+dy*7,cy+dy*3-dx*7)])
            return
        custom=(pygame.mouse.get_focused() and 0<=x<FIELD and 0<=y<HEIGHT and not self.placing and not self.drag and not self.paused and not self.result and (self.selected or self.mode))
        pygame.mouse.set_visible(not custom)
        if not custom:return
        world=self.ground((x,y))
        enemies=[u for u in self.units+self.buildings if hostile(0,u['side']) and u['hp']>0 and self.visible(u['x'],u['y']) and math.dist((u['x'],u['y']),world)<35]
        enemies += [b for b in self.bases[1:] if hostile(0,b.get('side',1)) and b['hp']>0 and b.get('deployed') and self.visible(b['x'],b['y']) and math.dist((b['x'],b['y']),world)<45]
        color=(255,105,80) if enemies else (112,248,128)
        if self.mode in ('repair','sell'):
            self.text('+' if self.mode=='repair' else '$',x+8,y-12,(245,219,103))
        elif enemies:
            pygame.draw.circle(self.screen,color,(x,y),10,1)
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):pygame.draw.line(self.screen,color,(x+dx*6,y+dy*6),(x+dx*15,y+dy*15),2)
        else:
            pygame.draw.lines(self.screen,color,False,[(x-9,y-6),(x,y),(x+9,y-6)],2)
            pygame.draw.lines(self.screen,color,False,[(x-9,y+1),(x,y+7),(x+9,y+1)],2)

    def draw_debriefing(self):
        """A full-screen command dossier; values are surviving battlefield assets."""
        s=self.screen;w,h=s.get_size()
        pygame.mouse.set_visible(True)
        s.fill((12,15,12))
        for y in range(0,h,4):pygame.draw.line(s,(17,21,16),(0,y),(w,y))
        frame=pygame.Rect(100,65,w-200,h-130)
        pygame.draw.rect(s,(29,32,24),frame)
        pygame.draw.rect(s,(135,123,71),frame,2)
        pygame.draw.rect(s,(72,24,18),(frame.x+8,frame.y+8,frame.width-16,83))
        victory='胜利' in self.result
        gold=(229,202,116);muted=(160,164,129)
        self.text('作 战 结 算',frame.x+30,frame.y+20,gold,True)
        self.text('MISSION ACCOMPLISHED' if victory else 'MISSION FAILED',frame.x+30,frame.y+59,(220,157,91))
        self.text(self.result,frame.right-220,frame.y+28,(153,223,119) if victory else (241,105,78),True)
        minutes,seconds=divmod(int(self.elapsed),60)
        self.text(f'作战时间  {minutes:02d}:{seconds:02d}',frame.x+30,frame.y+110,gold)
        self.text('战场态势报告 / 存续兵力',frame.x+30,frame.y+151,muted)
        columns=[frame.x+30,frame.x+290,frame.x+440,frame.x+590]
        for x,label in zip(columns,('参战方','存活单位','存活建筑','战场状态')):self.text(label,x,frame.y+193,gold)
        for side,base in enumerate(self.bases):
            y=frame.y+235+side*43
            if y>frame.bottom-150:break
            pygame.draw.line(s,(67,70,47),(frame.x+24,y-9),(frame.right-24,y-9))
            units=sum(u['side']==side and u['hp']>0 for u in self.units)
            buildings=sum(b['side']==side and b['hp']>0 for b in self.buildings)+int(base['hp']>0 and base.get('deployed',True))
            color=side_color(side)
            for x,label in zip(columns,((('指挥官' if side==0 else f'敌军 {side}')+' / '+SIDE_FACTIONS.get(side,'未知')),str(units),str(buildings),'仍在作战' if base['hp']>0 else '基地沦陷')):self.text(label,x,y,color)
        self.text(f'剩余资金  $ {int(self.money):,}',frame.x+30,frame.bottom-115,gold)
        self.text('战报仅列出当前存活资产',frame.x+30,frame.bottom-83,muted)
        for rect,label in self.debrief_buttons():
            hover=rect.collidepoint(ui_mouse_pos())
            pygame.draw.rect(s,(97,63,32) if hover else (53,49,33),rect)
            pygame.draw.rect(s,gold if hover else (127,115,68),rect,2)
            self.text(label,rect.x+20,rect.y+13,gold)

    def debrief_buttons(self):
        w,h=self.screen.get_size()
        return [(pygame.Rect(w-570,h-128,210,47),'再次作战'),(pygame.Rect(w-340,h-128,210,47),'返回主菜单')]

    def draw_sidebar_tooltip(self):
        mouse=ui_mouse_pos()
        if not pygame.Rect(977,294,208,432).collidepoint(mouse):return
        for i,(kind,label) in enumerate(self.sidebar_items()):
            if not self.card_rect(i).collidepoint(mouse):continue
            owned={b['kind'] for b in self.buildings if b['side']==0 and b['hp']>0}
            if kind in UNIT_SPECS:
                spec=UNIT_SPECS[kind];needs=[spec['producer']]+list(spec['requires'])
                missing=[self.BUILDINGS[k][2] for k in needs if k not in owned]
                lines=[label,f'耐久 {spec["hp"]}  建造 {spec["time"]}秒',('可对空／对地' if spec['aa'] else '空中轰炸单位' if spec.get('air') else '地面单位')]
            else:
                need=BUILDING_REQUIREMENTS.get(kind)
                missing=[self.BUILDINGS[need][2]] if need and need not in owned else []
                if not self.bases[0].get('deployed'):missing.insert(0,'展开基地车')
                lines=[label,f'耐久 {self.BUILDINGS[kind][1]}',f'占地 {self.FOOTPRINTS[kind][0]//20} × {self.FOOTPRINTS[kind][1]//20} 格']
            lines.append('需要：'+'、'.join(missing) if missing else '左键生产；右键暂停／退订')
            if kind in UNIT_SPECS:lines.append('Shift+左键订购5个；左键继续暂停生产')
            if kind=='engineer':lines.append('进入敌方建筑占领；进入己方建筑修复')
            if kind in ('harrier','black_eagle'):lines.append('一次攻击后返航空军指挥部补弹')
            if kind=='harvester':lines.append('盟军超时空返矿；苏军武装采矿；尤里 D 展开奴隶矿车')
            rect=pygame.Rect(FIELD-355,max(90,min(HEIGHT-140,mouse[1])),340,118)
            pygame.draw.rect(self.screen,(20,26,23),rect);pygame.draw.rect(self.screen,(183,149,81),rect,1)
            for index,line in enumerate(lines):self.panel_label(line,rect.x+12,rect.y+10+index*26,316,(238,203,136) if index==0 else (193,205,171))
            break

    def blocked_cells(self):
        blocked={(x,y) for x in range(MAP_W//20) for y in range(8)}
        for b in self.buildings+[v for v in self.bases if v['hp']>0]:
            if b['hp']<=0 or not b.get('deployed',True):continue
            rect=self.building_rect(b).inflate(12,12)
            for gx in range(max(0,rect.left//20),min(MAP_W//20,(rect.right-1)//20+1)):
                for gy in range(max(0,rect.top//20),min(MAP_H//20,(rect.bottom-1)//20+1)):blocked.add((gx,gy))
        return blocked

    def find_path(self,start,destination):
        blocked=self.blocked_cells()
        origin=(max(0,min(MAP_W//20-1,int(start[0]//20))),max(0,min(MAP_H//20-1,int(start[1]//20))))
        goal=(max(0,min(MAP_W//20-1,int(destination[0]//20))),max(0,min(MAP_H//20-1,int(destination[1]//20))))
        if goal in blocked:
            goal=min(((x,y) for x in range(MAP_W//20) for y in range(MAP_H//20) if (x,y) not in blocked),key=lambda c:math.dist(c,goal))
        frontier=[(0,origin)];cost={origin:0};parent={}
        while frontier:
            _,cell=heapq.heappop(frontier)
            if cell==goal:
                route=[]
                while cell!=origin:
                    route.append((cell[0]*20+10,cell[1]*20+10));cell=parent[cell]
                return self.smooth_path(start,route[::-1],blocked)
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                nxt=(cell[0]+dx,cell[1]+dy)
                if not (0<=nxt[0]<MAP_W//20 and 0<=nxt[1]<MAP_H//20) or nxt in blocked:continue
                if dx and dy and ((cell[0]+dx,cell[1]) in blocked or (cell[0],cell[1]+dy) in blocked):continue
                new=cost[cell]+math.hypot(dx,dy)
                if new<cost.get(nxt,float('inf')):
                    cost[nxt]=new;parent[nxt]=cell
                    heapq.heappush(frontier,(new+math.dist(nxt,goal),nxt))
        return []

    def smooth_path(self,start,route,blocked):
        def clear(a,b):
            count=max(1,math.ceil(math.dist(a,b)/5))
            previous=(int(a[0]//20),int(a[1]//20))
            for i in range(1,count+1):
                t=i/count
                cell=(int((a[0]+(b[0]-a[0])*t)//20),int((a[1]+(b[1]-a[1])*t)//20))
                if cell in blocked:return False
                if cell[0]!=previous[0] and cell[1]!=previous[1]:
                    if (cell[0],previous[1]) in blocked or (previous[0],cell[1]) in blocked:return False
                previous=cell
            return True
        result=[];origin=start;index=0
        while index<len(route):
            far=index
            while far+1<len(route) and clear(origin,route[far+1]):far+=1
            result.append(route[far]);origin=route[far];index=far+1
        return result

    def move_unit(self,u,dest,step):
        if UNIT_SPECS[u['kind']].get('air') or UNIT_SPECS[u['kind']].get('naval'):
            if UNIT_SPECS[u['kind']].get('naval'):dest=(max(20,min(MAP_W-20,dest[0])),max(20,min(140,dest[1])))
            dx,dy=dest[0]-u['x'],dest[1]-u['y'];length=math.hypot(dx,dy)
            if length>1:
                travel=min(length,step);u['x']+=dx/length*travel;u['y']+=dy/length*travel;u['angle']=math.atan2(dy,dx)
            else:u['target']=None
            return
        signature=(int(dest[0]//20),int(dest[1]//20),tuple((b['x'],b['y']) for b in self.buildings))
        if u.get('route_key')!=signature:
            u['route_key']=signature;u['route']=self.find_path((u['x'],u['y']),dest)
        route=u.get('route',[])
        if not route:
            if u.get('target'):u['target']=None
            return
        if u['kind']=='tank':
            dt=getattr(self,'movement_dt',1/120)
            remaining=math.dist((u['x'],u['y']),route[0])+sum(math.dist(a,b) for a,b in zip(route,route[1:]))
            top_speed=step/max(dt,1e-6)
            desired=min(top_speed,math.sqrt(max(0,2*160*remaining)))
            speed=u.get('drive_speed',0)
            rate=120 if desired>speed else 160
            new_speed=speed+max(-rate*dt,min(rate*dt,desired-speed))
            step=(speed+new_speed)*.5*dt
            u['drive_speed']=new_speed
            u['moved_this_frame']=True
        # Spend the entire movement budget across waypoints, including corners.
        # Previously the unused part of a frame's step was lost at every waypoint.
        while route and step>0:
            x,y=route[0];dx,dy=x-u['x'],y-u['y'];length=math.hypot(dx,dy)
            if length<.001:route.pop(0);continue
            u['angle']=math.atan2(dy,dx)
            u['drive_angle']=u['angle']
            travel=min(length,step)
            u['x']+=dx/length*travel;u['y']+=dy/length*travel
            step-=travel
            if travel>=length:route.pop(0)
        if not route and u.get('target'):u['target']=None

    def update(self,dt):
        self.order_markers=[m for m in self.order_markers if self.elapsed-m['time']<1.1]
        self.movement_dt=dt
        for u in self.units:u['moved_this_frame']=False
        previous={id(u):(u['x'],u['y']) for u in self.units}
        health={id(u):u['hp'] for u in self.units+self.buildings+self.bases if u.get('side',0)==0}
        super().update(dt)
        for entity in self.units+self.buildings+self.bases:
            if entity.get('side',0)==0 and entity['hp']<health.get(id(entity),entity['hp']):self.last_radar_event=(entity['x'],entity['y'])
        blend=1-math.exp(-22*dt)
        for u in self.units:
            old=previous.get(id(u),(u['x'],u['y']))
            if math.dist(old,(u['x'],u['y']))>.05:u['moved_this_frame']=True
            # Smooth display coordinates only; combat and hit testing use simulation.
            for axis,position in [('x',old[0]),('y',old[1])]:
                field='render_'+axis
                start=u.get(field,position)
                if abs(start-u[axis])>100:start=u[axis]
                u[field]=start+(u[axis]-start)*blend
            if not u.get('moved_this_frame'):u['drive_speed']=0
            desired=u.get('drive_angle',u['angle']) if u['kind']=='tank' else u['angle']
            angle=u.get('render_angle',desired)
            delta=(desired-angle+math.pi)%math.tau-math.pi
            max_turn=math.radians(300 if u['kind']=='tank' else 420)*dt
            u['render_angle']=angle+max(-max_turn,min(max_turn,delta))


    def clamp_camera(self):
        cx,cy=self.camera_center
        hx,hy=FIELD/(2*self.zoom),HEIGHT/(2*self.zoom)
        self.camera_center=(MAP_W/2 if hx>=MAP_W/2 else max(hx,min(MAP_W-hx,cx)),
                            MAP_H/2 if hy>=MAP_H/2 else max(hy,min(MAP_H-hy,cy)))

    def zoom_camera(self,steps,pos):
        anchor=self.ground(pos)
        self.zoom=max(.6,min(2.2,self.zoom+steps*.1))
        after=self.ground(pos)
        self.camera_center=(self.camera_center[0]+anchor[0]-after[0],self.camera_center[1]+anchor[1]-after[1])
        self.clamp_camera();self.scroll_velocity=(0.,0.)

    def begin_camera_drag(self,pos):
        self.camera_drag=dict(start=pos,center=self.camera_center,moved=False)
        self.scroll_velocity=(0.,0.)

    def move_camera_drag(self,pos):
        gesture=self.camera_drag
        if not gesture:return
        dx,dy=pos[0]-gesture['start'][0],pos[1]-gesture['start'][1]
        if math.hypot(dx,dy)>5:gesture['moved']=True
        if gesture['moved']:
            self.camera_center=(gesture['center'][0]-dx/self.zoom,gesture['center'][1]-dy/self.zoom)
            self.clamp_camera()

    def end_camera_drag(self,pos):
        if not self.camera_drag:return
        self.move_camera_drag(pos)
        moved=self.camera_drag['moved'];self.camera_drag=None
        if not moved:self.cancel_mouse()

    def scroll_direction(self,pos,pressed,focused=True):
        if not focused or self.camera_drag or self.minimap_drag or self.drag:return (0,0)
        x,y=pos
        dx=int(pressed[pygame.K_RIGHT])-int(pressed[pygame.K_LEFT])
        dy=int(pressed[pygame.K_DOWN])-int(pressed[pygame.K_UP])
        if 0<=x<WIDTH and 0<=y<HEIGHT:
            dx+=-1 if x<12 else 1 if x>=WIDTH-12 or FIELD-12<=x<FIELD else 0
            if x<FIELD:dy+=-1 if y<12 else 1 if y>=HEIGHT-12 else 0
        length=math.hypot(dx,dy)
        return (dx/length,dy/length) if length else (0,0)

    def update_camera(self,dt,pressed):
        direction=self.scroll_direction(ui_mouse_pos(),pressed,pygame.mouse.get_focused())
        if pressed[pygame.K_h]:self.camera_center=(self.bases[0]['x'],self.bases[0]['y']);self.clamp_camera()
        if any(direction) or self.camera_drag:self.follow_unit=None
        speed=520/self.zoom
        desired=(direction[0]*speed,direction[1]*speed)
        blend=1-math.exp(-18*dt)
        vx,vy=self.scroll_velocity
        if self.camera_drag or self.minimap_drag or self.drag:vx=vy=0
        else:vx+=(desired[0]-vx)*blend;vy+=(desired[1]-vy)*blend
        if math.hypot(vx,vy)<.5:vx=vy=0
        self.scroll_velocity=(vx,vy)
        self.camera_center=(self.camera_center[0]+vx*dt,self.camera_center[1]+vy*dt)
        self.clamp_camera()

    def minimap_click(self,pos,button):
        if not self.radar_online() or button!=1:return
        rect=self.RADAR_RECT
        self.camera_center=(max(0,min(MAP_W,(pos[0]-rect.x)/rect.w*MAP_W)),max(0,min(MAP_H,(pos[1]-rect.y)/rect.h*MAP_H)))
        self.clamp_camera();self.scroll_velocity=(0.,0.)

    def project(self, x, y, z=0):
        return ((FIELD/2+(x-self.camera_center[0])*self.zoom,
                 HEIGHT/2+(y-self.camera_center[1])*self.zoom), 0)

    def ground(self, pos):
        return (self.camera_center[0]+(pos[0]-FIELD/2)/self.zoom,
                self.camera_center[1]+(pos[1]-HEIGHT/2)/self.zoom)

    def draw_action_effects(self):
        self.action_effects=[effect for effect in self.action_effects if self.elapsed-effect['born']<effect['duration']]
        for effect in self.action_effects:
            if not self.visible(effect['x'],effect['y']):continue
            progress=(self.elapsed-effect['born'])/effect['duration']
            x,y=effect['x'],effect['y']
            kind=effect['kind']
            if kind in ('enter','exit','deploy'):
                radius=round(10+progress*28)
                pygame.draw.ellipse(self.screen,(174,209,126),(x-radius,y-radius/2,radius*2,radius),2)
                if effect.get('unit'):
                    image=self.world_icon(effect['unit'],(40,28))
                    if image:
                        image=image.copy();image.set_alpha(round(255*(1-progress)))
                        self.screen.blit(image,image.get_rect(center=(x,y-progress*12)))
            else:
                color=(169,108,242) if kind=='psychic_dominator' else (123,211,255) if kind=='chronosphere' else (239,128,62)
                pygame.draw.circle(self.screen,color,(round(x),round(y)),round(15+progress*170),3)
        for b in self.buildings:
            if b['hp']<=0 or not self.visible(b['x'],b['y']):continue
            if b.get('occupants'):
                phase=self.elapsed*3
                for i in range(len(b['occupants'])):
                    pygame.draw.circle(self.screen,(216,209,128),(round(b['x']-15+i*7),round(b['y']+25+math.sin(phase+i)*2)),2)
            if b.get('repairing'):
                y=b['y']+18-((self.elapsed*20)%30)
                self.cameo_label('+',b['x']+20,y,12,(113,244,127))
        for u in self.units:
            controller=u.get('controller')
            if controller and self.visible(u['x'],u['y']):
                pygame.draw.line(self.screen,(171,101,223),(controller['x'],controller['y']),(u['x'],u['y']),1)
                pygame.draw.circle(self.screen,(190,126,243),(round(u['x']),round(u['y']-20)),3+int(self.elapsed*4)%3,1)

    def world_icon(self,entity,size,base=False):
        """Preserve original cameo colors and aspect ratio; borders identify ownership."""
        faction=SIDE_FACTIONS.get(entity.get('original_side',entity.get('side',0)),'苏军')
        kind='mcv' if base else entity['kind']
        path=YR.icon_path(faction,kind)
        if not path or not path.is_file():
            path=next((p for other in YR.ICONS if (p:=YR.icon_path(other,kind)) and p.is_file()),None)
        cutout_index={'tank':0,'infantry':1,'harvester':2}.get(kind) if faction=='苏军' and not base else None
        cutout_path=Path(__file__).resolve().parent/'assets'/'red2'/'unit_cutouts.png'
        if cutout_index is not None and cutout_path.is_file():
            if not hasattr(self,'cutout_cache'):self.cutout_cache={}
            key=(cutout_index,tuple(size))
            if key not in self.cutout_cache:
                sheet=pygame.image.load(str(cutout_path)).convert_alpha()
                width=sheet.get_width()//3
                tile=sheet.subsurface((cutout_index*width,0,width,sheet.get_height())).copy()
                # Discard the generated faint halo while preserving solid unit pixels.
                for py in range(tile.get_height()):
                    for px in range(tile.get_width()):
                        c=tile.get_at((px,py))
                        if c.a<100:tile.set_at((px,py),(0,0,0,0))
                bounds=tile.get_bounding_rect(min_alpha=100)
                tile=tile.subsurface(bounds).copy()
                scale=min(size[0]/tile.get_width(),size[1]/tile.get_height())
                self.cutout_cache[key]=pygame.transform.smoothscale(tile,(max(1,round(tile.get_width()*scale)),max(1,round(tile.get_height()*scale))))
            return self.cutout_cache[key]
        if path is None:return None
        if not hasattr(self,'world_icon_cache'):self.world_icon_cache={}
        key=(str(path),tuple(size))
        if key not in self.world_icon_cache:
            source=pygame.image.load(str(path)).convert_alpha()
            scale=min(size[0]/source.get_width(),size[1]/source.get_height())
            self.world_icon_cache[key]=pygame.transform.smoothscale(source,(max(1,round(source.get_width()*scale)),max(1,round(source.get_height()*scale))))
        return self.world_icon_cache[key]

    def draw_world_icon(self,entity,size,base=False,remembered=False):
        icon=self.world_icon(entity,size,base)
        x=round(entity.get('render_x',entity['x']));y=round(entity.get('render_y',entity['y']))
        if entity.get('kind') in UNIT_SPECS and not any(entity is b for b in self.buildings):
            spec=UNIT_SPECS[entity['kind']]
            if spec.get('air'):y+=round(math.sin(self.elapsed*2+entity['x']*.01)*3)
            elif spec['producer']=='barracks' and entity.get('moved_this_frame'):y+=round(math.sin(self.elapsed*16)*1.5)
        rect=icon.get_rect(center=(x,y)) if icon else pygame.Rect(x-size[0]//2,y-size[1]//2,*size)
        cutout=entity.get('kind') in ('tank','infantry','harvester') and SIDE_FACTIONS.get(entity.get('original_side',entity.get('side',0)))=='苏军' and not base
        if not cutout:pygame.draw.rect(self.screen,(12,16,14),rect.inflate(4,4))
        age=self.elapsed-entity.get('born',-10)
        constructing=(base or any(entity is b for b in self.buildings)) and 0<=age<1.2 and not remembered
        if icon and constructing:
            progress=max(.02,min(1,age/1.2))
            height=max(1,round(rect.h*progress))
            self.screen.blit(icon,(rect.x,rect.bottom-height),pygame.Rect(0,rect.h-height,rect.w,height))
            pygame.draw.line(self.screen,(228,203,123),(rect.left,rect.bottom-height),(rect.right,rect.bottom-height),2)
        elif icon:self.screen.blit(icon,rect)
        else:pygame.draw.rect(self.screen,(80,83,70),rect)
        if cutout:
            pygame.draw.ellipse(self.screen,side_color(entity.get('side',0)),(rect.centerx-9,rect.bottom+1,18,5),1)
        else:pygame.draw.rect(self.screen,side_color(entity.get('side',0)),rect.inflate(2,2),1)
        if remembered:
            shade=pygame.Surface(rect.size,pygame.SRCALPHA);shade.fill((20,24,20,110));self.screen.blit(shade,rect)
        return rect

    def draw_unit_sprite(self,unit):
        if unit.get('infesting'):return True
        spec=UNIT_SPECS[unit['kind']]
        size=(38,28) if spec['producer']=='barracks' else (64,44) if spec.get('air') or spec.get('naval') else (48,34)
        rect=self.draw_world_icon(unit,size)
        moving=unit.get('moved_this_frame') or unit.get('drive_speed',0)>2
        if moving:
            angle=unit.get('render_angle',unit.get('angle',0))
            for i in range(3):
                phase=(self.elapsed*3+i/3)%1
                px=unit['x']-math.cos(angle)*(12+phase*18);py=unit['y']-math.sin(angle)*(12+phase*18)
                pygame.draw.circle(self.screen,(115,105,78),(round(px),round(py)),max(1,round(3*(1-phase))))
            nose=(round(unit['x']+math.cos(angle)*28),round(unit['y']+math.sin(angle)*28))
            pygame.draw.line(self.screen,side_color(unit['side']),rect.center,nose,1)
        if unit['kind']=='harvester':
            capacity=700 if SIDE_FACTIONS.get(unit['side'])=='苏军' else 350
            cargo=unit.get('cargo',0)
            if not unit.get('slave_miner'):
                bar=pygame.Rect(rect.left,rect.bottom+4,rect.width,4)
                pygame.draw.rect(self.screen,(35,38,30),bar)
                pygame.draw.rect(self.screen,(225,185,65),(bar.x,bar.y,round(bar.width*min(1,cargo/capacity)),bar.height))
                if any(unit is selected for selected in self.selected):self.cameo_label(unit.get('mining_state','寻矿')+' '+str(round(cargo))+'/'+str(capacity),rect.centerx,rect.bottom+12,12,(235,215,140))
        if unit.get('parasite'):self.cameo_label('寄生',rect.centerx,rect.top-18,14,(255,115,75))
        if unit.get('occupants'):self.cameo_label(str(len(unit['occupants'])),rect.right-10,rect.top-11,20,(255,232,110))
        if unit.get('invulnerable'):pygame.draw.rect(self.screen,(247,239,185),rect.inflate(5,5),2)
        if unit.get('slave_miner') and unit.get('miner_deployed'):
            offset=round(math.sin(self.elapsed*5)*3)
            pygame.draw.line(self.screen,(224,191,91),(rect.left+5,rect.bottom+offset),(rect.right-5,rect.bottom+offset),2)
        return True

    def draw(self):
        self.music.sync(self.paused)
        display=self.screen
        self.screen=self.world_surface
        s=self.screen
        s.blit(self.terrain_surface,(0,0))
        for x,y,amount in self.ore:
            if amount>0:pygame.draw.polygon(s,(177,150,63),[(x,y-5),(x+5,y),(x,y+5),(x-5,y)])
        for x,y in getattr(self,'ore_drills',[]):
            pygame.draw.ellipse(s,(47,42,29),(x-18,y+4,36,16))
            pygame.draw.polygon(s,(163,132,65),[(x-12,y+8),(x-7,y-33),(x+7,y-33),(x+12,y+8)],3)
            pygame.draw.line(s,(214,189,103),(x,y-29),(x,y+7),3)
            offset=math.sin(self.elapsed*4)*5
            pygame.draw.line(s,(128,133,112),(x-9,y-17+offset),(x+9,y-17+offset),4)
        for side,b in enumerate(self.bases):
            if not b.get('deployed',True) or b['hp']<=0:continue
            if side and not self.visible(b['x'],b['y']):continue
            rect=self.draw_world_icon(b,(80,60),base=True)
            pygame.draw.rect(s,(18,23,19),(rect.x,rect.bottom+3,rect.w,4))
            pygame.draw.rect(s,side_color(side),(rect.x,rect.bottom+3,rect.w*max(0,b['hp'])/1600,4))
        for b in self.buildings:
            if b['hp']<=0 or b['side'] and not self.visible(b['x'],b['y']):continue
            footprint=self.building_rect(b)
            rect=self.draw_world_icon(b,(max(32,footprint.w),max(24,round(footprint.h*.8))))
            maximum=self.BUILDINGS[b['kind']][1]
            pygame.draw.rect(s,(18,23,19),(rect.x,rect.bottom+3,rect.w,4))
            pygame.draw.rect(s,side_color(b['side']),(rect.x,rect.bottom+3,rect.w*max(0,b['hp'])/maximum,4))
            if b.get('repairing'):self.text('+',rect.right-8,rect.top-14,PLAYER_COLOR)
            if b.get('occupants'):self.cameo_label(str(len(b['occupants'])),rect.x,rect.top-13,35,(255,232,110))
            if b is self.selected_structure:pygame.draw.rect(s,(120,255,125),rect.inflate(8,8),2)
        for u in sorted(self.units,key=lambda u:u['y']):
            if u['side'] and not self.visible(u['x'],u['y']):continue
            x,y=round(u.get('render_x',u['x'])),round(u.get('render_y',u['y']));c=side_color(u['side'])
            if any(u is v for v in self.selected):
                pygame.draw.ellipse(s,(100,245,115),(x-23,y+9,46,17),2)
            if u.get('deployed'):pygame.draw.rect(s,(161,146,98),(x-12,y-10,24,20),3)
            if not self.draw_unit_sprite(u):
                pygame.draw.circle(s,c,(x,y),8 if u['kind']=='infantry' else 16)
                pygame.draw.line(s,c,(x,y),(x+25*math.cos(u['angle']),y+25*math.sin(u['angle'])),4)
            maximum=UNIT_SPECS[u['kind']]['hp']
            hovered=math.dist(self.project(x,y)[0],ui_mouse_pos())<23*self.zoom
            if hovered or u['hp']<maximum or any(u is v for v in self.selected):
                health=u['hp']/maximum
                bar=(95,226,87) if health>.5 else (238,213,68) if health>.25 else (239,76,53)
                pygame.draw.rect(s,(16,24,24),(x-16,y-26,32,4))
                pygame.draw.rect(s,bar,(x-16,y-26,32*max(0,health),4))
            if u['kind']=='harvester':pygame.draw.rect(s,(224,188,72),(x-15,y+25,30*u['cargo']/(700 if SIDE_FACTIONS.get(u['side'])=='苏军' else 350),3))
            draw_rank_insignia(self.screen,u,x,y-47)
        for x,y,xx,yy,_ in self.shots:
            if self.visible(x,y):pygame.draw.line(s,(255,229,140),(x,y),(xx,yy),2)
        for x,y,t in self.sparks:
            if self.visible(x,y):pygame.draw.circle(s,(255,150,45),(int(x),int(y)),max(2,int(35*(.6-t))),3)
        for x,y,xx,yy,t in self.elite_trails:
            if self.visible(x,y):
                pygame.draw.line(s,(255,77,35),(x,y),(xx,yy),5)
                pygame.draw.line(s,(255,233,158),(x,y),(xx,yy),2)
                pygame.draw.circle(s,(255,136,42),(round(xx),round(yy)),max(3,round(t*55)),2)
        self.draw_battle_details()
        self.draw_action_effects()
        for b in getattr(self,'remembered_buildings',{}).values():
            if not self.visible(b['x'],b['y']):
                footprint=self.building_rect(b)
                self.draw_world_icon(b,(max(32,footprint.w),max(24,round(footprint.h*.8))),base='kind' not in b,remembered=True)
        if hasattr(self,'shroud_surface'):s.blit(self.shroud_surface,(0,0))
        if self.rally:
            x,y=self.rally
            pygame.draw.circle(s,(110,183,245),(int(x),int(y)),12,1)
            pygame.draw.line(s,(110,183,245),(x,y),(x,y-22),2)
        self.screen=display
        display.fill((10,17,20))
        display.set_clip((0,0,FIELD,HEIGHT))
        scaled=self.world_surface if abs(self.zoom-1)<.001 else pygame.transform.smoothscale(self.world_surface,(round(MAP_W*self.zoom),round(MAP_H*self.zoom)))
        display.blit(scaled,(round(FIELD/2-self.camera_center[0]*self.zoom),round(HEIGHT/2-self.camera_center[1]*self.zoom)))
        if self.placing:
            world=self.ground(ui_mouse_pos())
            valid,reason,cells=self.placement_status(world)
            for cell,available in cells:
                (sx,sy),_=self.project(cell.x,cell.y)
                size=max(1,round(20*self.zoom))
                tile=pygame.Surface((size,size),pygame.SRCALPHA)
                color=(85,235,105) if available else (245,75,65)
                tile.fill((*color,90));display.blit(tile,(round(sx),round(sy)))
                pygame.draw.rect(display,color,(round(sx),round(sy),size,size),1)
            x,y=self.snap_building(world)
            footprint=self.building_rect(dict(x=x,y=y,kind=self.placing))
            (sx,sy),_=self.project(footprint.left,footprint.top)
            pygame.draw.rect(display,(185,255,190) if valid else (255,130,110),(sx,sy,footprint.width*self.zoom,footprint.height*self.zoom),2)
            self.text(self.BUILDINGS[self.placing][2]+('：左键放置' if valid else '：'+reason),18,HEIGHT-35,(170,245,175) if valid else (255,155,135))
        self.draw_order_overlay()
        self.draw_selection_box()
        if self.elapsed<self.notice_until:self.text(self.notice,18,16,(240,220,145))
        if self.mode:self.text({'beacon':'信标：点击地图，Enter输入信息，Delete删除','superweapon':'超级武器：点击目标区域','repair':'维修：点击建筑','sell':'出售：点击建筑','attack_move':'移动攻击：指定目的地','rally':'集结点：点击战场'}[self.mode],18,43,PLAYER_COLOR)
        display.set_clip(None)
        self.draw_panel()
        self.draw_sidebar_tooltip()
        self.draw_context_cursor()
        self.draw_tactical_overlay()
        if self.result:self.draw_debriefing()
        elif self.paused:
            overlay=pygame.Surface((FIELD,HEIGHT),pygame.SRCALPHA);overlay.fill((0,0,0,150));display.blit(overlay,(0,0))
            self.text(self.result or '游戏暂停',350,320,PLAYER_COLOR,True)
            self.text('点击结算按钮重新作战' if self.result else 'Esc 打开菜单',370,365)
        present_screen(self.screen)


class RedAlertGame(Game2D):
    """Front end: menus never advance the battle simulation."""
    def __init__(self):
        self.skirmish=self.default_skirmish()
        self.setup_popup=None
        super().__init__()
        self.menu_page='main'
        self.battle_started=False
        self.menu_focus=0
        self.menu_title=pygame.font.Font(pygame.font.match_font('pingfangsc,hiraginosansgb,microsoftyahei,simhei,notosanscjksc'),64)
        self.menu_backdrop=self.make_menu_backdrop()
        self.refresh_team_sprites()

    @staticmethod
    def default_skirmish():
        return dict(count=1,players=[dict(faction='苏军' if i==0 else '盟军',country='苏联' if i==0 else '随机',color=i,team='A队' if i==0 else 'B队',spawn=i+1,difficulty='普通') for i in range(9)])

    def reset(self):
        super().reset()
        config=getattr(self,'skirmish',self.default_skirmish())
        participants=self.resolve_participants(config)
        SIDE_COLORS.clear();SIDE_FACTIONS.clear();SIDE_COUNTRIES.clear();SIDE_TEAMS.clear();SIDE_ALLIANCES.clear()
        for side,row in enumerate(participants):SIDE_COLORS[side]=TEAM_COLORS[row['color']][1];SIDE_FACTIONS[side]=row['faction'];SIDE_COUNTRIES[side]=row['country'];SIDE_TEAMS[side]=row['team']
        global PLAYER_COLOR,ENEMY_COLOR
        PLAYER_COLOR=SIDE_COLORS[0];ENEMY_COLOR=SIDE_COLORS[1]
        positions=[SPAWN_POINTS[row['spawn']-1] for row in participants]
        self.ore=[]
        self.ore_growth_timer=0
        self.ore_drills=[(x,min(MAP_H-100,y+210)) for x,y in SPAWN_POINTS]
        for x,y in SPAWN_POINTS:
            self.ore.extend([max(40,min(MAP_W-40,x+random.randint(-150,150))),max(40,min(MAP_H-40,y+random.randint(160,260))),600] for _ in range(35))
        self.units=[];self.bases=[];self.buildings=[]
        for side,(x,y) in enumerate(positions):
            self.bases.append(dict(x=x,y=y,hp=1600,deployed=False,side=side))
            self.spawn(side,'mcv',x,y)
            for dy in (-50,45):self.spawn(side,'lasher' if SIDE_FACTIONS.get(side)=='尤里' else 'tank',x+(110 if side==0 else -110),max(35,min(MAP_H-35,y+dy)))
        self.vision_cells=set();self.explored=set();self.remembered_buildings={}
        self.refresh_visibility()
        self.selected=[self.units[0]]
        self.zoom=.85
        self.camera_center=(self.bases[0]['x'],self.bases[0]['y'])
        self.clamp_camera()
        self.enemy_ais={}
        for side,row in enumerate(participants[1:],1):
            speed,reaction,interval={'简单':(.7,1.8,80),'普通':(1,1,55),'困难':(1.3,.5,35)}[row['difficulty']]
            self.enemy_ais[side]=dict(money=10000,production=None,construction=None,think=0,attack_in=interval+15,stage='建立基地',spent=0,discovered=[],speed=speed,reaction=reaction,attack_interval=interval)
        self.enemy_ai=self.enemy_ais[1]
        if hasattr(self,'unit_sprites') and self.unit_sprites:
            self.unit_sprites=Game.load_unit_sprites(self);self.add_expansion_sprites();self.refresh_team_sprites()
        if hasattr(self,'cameos'):self.cameos.clear()

    def refresh_team_sprites(self):
        for side in range(len(self.bases)):
            color=side_color(side)
            for kind in UNIT_SPECS:
                source=SPECIAL_SOURCES.get(kind,{'ifv':'flak_track','prism':'apocalypse','rocketeer':'tesla_soldier'}.get(kind,kind))
                for direction in range(SPRITE_DIRECTIONS):
                    sprite=self.unit_sprites.get((source,0 if side==0 else 1,direction))
                    if sprite:
                        image=sprite.copy()
                        image.fill((max(140,color[0]),max(140,color[1]),max(140,color[2]),255),special_flags=pygame.BLEND_RGBA_MULT)
                        self.unit_sprites[kind,side,direction]=image

    def setup_fields(self):
        fields=[(pygame.Rect(850,113,235,34),'count',-1)]
        for row in range(self.skirmish['count']+1):
            y=206+row*44
            for field,x,w in [('country',490,145),('color',645,98),('team',753,88),('spawn',851,90),('difficulty',951,133)]:
                if row==0 and field=='difficulty':continue
                fields.append((pygame.Rect(x,y,w,34),field,row))
        return fields

    @staticmethod
    def resolve_participants(config):
        participants=[dict(row) for row in config['players'][:config['count']+1]]
        countries=[country for group in COUNTRIES.values() for country in group]
        reserved={row['color'] for row in participants if row['color']!='随机'}
        available=[i for i in range(len(TEAM_COLORS)) if i not in reserved]
        random.shuffle(available)
        slots=[i for i in range(1,10) if i not in {r.get('spawn') for r in participants if r.get('spawn')!='随机'}]
        random.shuffle(slots)
        for row in participants:
            row.setdefault('team','A队' if row is participants[0] else 'B队')
            if row.get('spawn','随机')=='随机':row['spawn']=slots.pop()
            if row['country']=='随机':row['country']=random.choice(countries)
            row['faction']=next(faction for faction,group in COUNTRIES.items() if row['country'] in group)
            if row['color']=='随机':row['color']=available.pop()
        return participants

    def cycle_setup(self,field,row):
        choices=[value for value,_ in self.setup_choices(field,row)]
        current=self.skirmish['count'] if field=='count' else self.skirmish['players'][row][field]
        value=choices[(choices.index(current)+1)%len(choices)]
        if field=='count':self.skirmish['count']=value
        else:self.skirmish['players'][row][field]=value

    def setup_choices(self,field,row):
        if field=='count':return [(i,f'{i} 个敌军') for i in range(1,9)]
        if field=='team':return [(v,v) for v in ('A队','B队','C队','D队')]
        if field=='spawn':
            used={r.get('spawn') for i,r in enumerate(self.skirmish['players'][:self.skirmish['count']+1]) if i!=row}
            return [('随机','随机')]+[(i,str(i)) for i in range(1,10) if i not in used]
        if field=='country':return [('随机','随机国家')]+[(v,v) for group in COUNTRIES.values() for v in group]
        if field=='difficulty':return [(v,v) for v in ('简单','普通','困难')]
        used={v['color'] for i,v in enumerate(self.skirmish['players'][:self.skirmish['count']+1]) if i!=row}
        return [('随机','随机颜色')]+[(i,v[0]) for i,v in enumerate(TEAM_COLORS) if i not in used]

    def setup_popup_rows(self):
        if not self.setup_popup:return []
        anchor,field,row=self.setup_popup;choices=self.setup_choices(field,row)
        top=anchor.bottom+2
        if top+len(choices)*34>HEIGHT-40:top=max(40,anchor.top-len(choices)*34-2)
        return [(pygame.Rect(anchor.x,top+i*34,anchor.w,34),value,label) for i,(value,label) in enumerate(choices)]

    def setup_event(self,event):
        if event.type==pygame.KEYDOWN:
            if event.key==pygame.K_ESCAPE:
                if self.setup_popup:self.setup_popup=None
                else:self.menu_page='main'
            elif event.key in (pygame.K_RETURN,pygame.K_KP_ENTER) and not self.setup_popup:self.menu_action('launch')
        elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            if self.setup_popup:
                _,field,row=self.setup_popup
                for rect,value,_ in self.setup_popup_rows():
                    if rect.collidepoint(event.pos):
                        if field=='count':
                            self.skirmish['count']=value
                            used=set()
                            for player in self.skirmish['players'][:value+1]:
                                if player['color']!='随机' and player['color'] in used:player['color']=next(i for i in range(len(TEAM_COLORS)) if i not in used)
                                used.add(player['color'])
                        else:
                            self.skirmish['players'][row][field]=value
                        break
                self.setup_popup=None;return
            if pygame.Rect(836,656,265,52).collidepoint(event.pos):self.menu_action('launch');return
            if pygame.Rect(92,656,210,52).collidepoint(event.pos):self.menu_page='main';return
            for rect,field,row in self.setup_fields():
                if rect.collidepoint(event.pos):self.setup_popup=(rect,field,row);break

    def draw_setup_map(self):
        rect=pygame.Rect(80,205,285,330)
        pygame.draw.rect(self.screen,(17,32,27),rect)
        pygame.draw.rect(self.screen,(171,138,74),rect,2)
        for x in range(rect.x,rect.right,24):pygame.draw.line(self.screen,(35,55,41),(x,rect.y),(x,rect.bottom))
        for y in range(rect.y,rect.bottom,24):pygame.draw.line(self.screen,(35,55,41),(rect.x,y),(rect.right,y))
        for index,(x,y) in enumerate(SPAWN_POINTS,1):
            px=rect.x+x/MAP_W*rect.w;py=rect.y+y/MAP_H*rect.h
            owners=[r for r in self.skirmish['players'][:self.skirmish['count']+1] if r.get('spawn')==index]
            color=TEAM_COLORS[owners[0]['color']][1] if owners and owners[0]['color']!='随机' else (203,186,118)
            pygame.draw.circle(self.screen,color,(round(px),round(py)),14,0 if owners else 2)
            self.text(str(index),px-5,py-10,(15,18,14) if owners else color)
        self.text('战术地图 / 1—9 出生点',83,550,(205,184,123))

    def draw_color_swatch(self,rect,value):
        swatch=pygame.Rect(rect.x+10,rect.y+7,rect.w-43,rect.h-14)
        if value=='随机':
            for i,(_,color) in enumerate(TEAM_COLORS):
                left=swatch.x+i*swatch.w//len(TEAM_COLORS)
                right=swatch.x+(i+1)*swatch.w//len(TEAM_COLORS)
                pygame.draw.rect(self.screen,color,(left,swatch.y,right-left,swatch.h))
            glyph=self.font.render('?',True,(255,255,235))
            shadow=self.font.render('?',True,(0,0,0))
            self.screen.blit(shadow,shadow.get_rect(center=(swatch.centerx+1,swatch.centery+1)))
            self.screen.blit(glyph,glyph.get_rect(center=swatch.center))
        else:pygame.draw.rect(self.screen,TEAM_COLORS[value][1],swatch)
        pygame.draw.rect(self.screen,(190,178,129),swatch,1)

    def draw_setup(self):
        self.music.sync(False)
        s=self.screen;s.fill((22,18,16))
        for y in range(0,HEIGHT,4):pygame.draw.line(s,(28,22,18),(0,y),(WIDTH,y))
        pygame.draw.rect(s,(150,98,48),(55,38,1090,685),2)
        self.text('遭遇战 · 作战部署',80,65,(239,199,119),True)
        self.text('钢铁前线 / 2400 × 1800',80,140,(204,188,150))
        self.text('敌军数量',730,144,(226,207,163))
        for label,x in [('指挥官',400),('国家',495),('颜色',650),('队伍',755),('出生点',853),('难度',955)]:self.text(label,x,177,(211,171,104))
        for row in range(self.skirmish['count']+1):
            y=200+row*44
            pygame.draw.rect(s,(55,40,29) if row==0 else (36,34,28),(390,y,705,40))
            self.text('玩家' if row==0 else f'电脑 {row}',400,y+10,(245,212,148))
            if row==0:self.text('人类指挥官',960,y+10,(170,165,141))
        self.draw_setup_map()
        for rect,field,row in self.setup_fields():
            pygame.draw.rect(s,(20,26,23),rect);pygame.draw.rect(s,(125,101,63),rect,1)
            if field=='count':label=f'{self.skirmish["count"]} 个敌军'
            else:
                player=self.skirmish['players'][row]
                label=('随机颜色' if player['color']=='随机' else TEAM_COLORS[player['color']][0]) if field=='color' else ('随机国家' if field=='country' and player[field]=='随机' else str(player[field]))
                if field=='color':self.draw_color_swatch(rect,player['color'])
            if field!='color':self.panel_label(label,rect.x+12,rect.y+10,rect.w-47,(222,211,172))
            pygame.draw.polygon(s,(185,151,88),[(rect.right-21,rect.y+16),(rect.right-9,rect.y+16),(rect.right-15,rect.y+23)])
        self.text('点击下拉框配置；敌军为联合阵营，同队互为盟友，不同队伍互相交战。',91,581,(188,170,128))
        self.text('随机国家与颜色在开战时确定；随机颜色不会与其他指挥官重复。',91,609,(160,153,127))
        for rect,label in [(pygame.Rect(92,656,210,52),'返回主菜单'),(pygame.Rect(836,656,265,52),'开始游戏')]:
            pygame.draw.rect(s,(112,46,32),rect);pygame.draw.rect(s,(214,161,83),rect,2)
            self.panel_label(label,rect.x+34,rect.y+16,rect.w-60,(245,212,151))
        for rect,value,label in self.setup_popup_rows():
            hover=rect.collidepoint(ui_mouse_pos())
            pygame.draw.rect(s,(104,68,37) if hover else (31,36,29),rect)
            pygame.draw.rect(s,(161,129,73),rect,1)
            if self.setup_popup[1]=='color':self.draw_color_swatch(rect,value)
            else:self.panel_label(label,rect.x+12,rect.y+8,rect.w-22,(241,220,177))
        present_screen(self.screen)

    def draw_icon_library(self):
        s=self.screen;s.fill((18,22,19))
        files=sorted(YR.ICON_ROOT.rglob('*.png'))
        page=getattr(self,'icon_page',0)
        self.text('尤里的复仇 / 原版图标图鉴',70,40,(235,207,133),True)
        self.text(f'共 {len(files)} 张素材 · 第 {page+1}/{max(1,math.ceil(len(files)/50))} 页',70,93,(177,180,149))
        if not hasattr(self,'icon_library_cache'):self.icon_library_cache={}
        for index,path in enumerate(files[page*50:(page+1)*50]):
            x=70+(index%10)*105;y=140+(index//10)*101
            pygame.draw.rect(s,(63,60,44),(x,y,99,94),1)
            if path not in self.icon_library_cache:self.icon_library_cache[path]=pygame.transform.smoothscale(pygame.image.load(str(path)).convert(),(94,58))
            s.blit(self.icon_library_cache[path],(x+2,y+2))
            self.panel_label(path.stem,x+3,y+61,94,(229,217,177))
            self.panel_label(path.parent.name,x+3,y+78,94,(158,172,138))
        for rect,label in [(pygame.Rect(70,670,200,46),'返回 / Esc'),(pygame.Rect(780,670,150,46),'上一页 / ←'),(pygame.Rect(950,670,150,46),'下一页 / →')]:
            pygame.draw.rect(s,(83,59,37),rect);pygame.draw.rect(s,(178,151,89),rect,2)
            self.panel_label(label,rect.x+15,rect.y+12,rect.w-25)
        present_screen(s)

    def make_menu_backdrop(self):
        surface=pygame.Surface((WIDTH,HEIGHT)).convert()
        surface.fill((12,16,16))
        # Steel command console, inset map glass and machined seams.
        for y in range(HEIGHT):
            shade=23+int(9*math.sin(y*.025))
            pygame.draw.line(surface,(shade+4,shade,shade-3),(0,y),(WIDTH,y))
        for rect in (pygame.Rect(24,24,1152,712),pygame.Rect(46,46,662,626),pygame.Rect(735,138,385,531)):
            pygame.draw.rect(surface,(8,11,11),rect)
            pygame.draw.line(surface,(137,130,101),rect.topleft,rect.topright,2)
            pygame.draw.line(surface,(111,107,83),rect.topleft,rect.bottomleft,2)
            pygame.draw.line(surface,(4,5,5),rect.bottomleft,rect.bottomright,4)
            pygame.draw.line(surface,(4,5,5),rect.topright,rect.bottomright,4)
            for x in (rect.left+8,rect.right-9):
                for y in (rect.top+8,rect.bottom-9):
                    pygame.draw.circle(surface,(87,88,73),(x,y),3)
                    pygame.draw.line(surface,(19,21,19),(x-2,y+1),(x+2,y-1))
        glass=pygame.Rect(58,58,638,602)
        pygame.draw.rect(surface,(16,27,26),glass)
        for x in range(58,696,32):pygame.draw.line(surface,(25,43,39),(x,58),(x,660))
        for y in range(58,660,32):pygame.draw.line(surface,(25,43,39),(58,y),(696,y))
        # Schematic continents suggest the global strategic display.
        for points in ([(86,195),(150,155),(224,164),(259,206),(222,244),(190,246),(165,301),(121,275)],[(210,316),(265,334),(279,387),(254,447),(229,494),(207,409)],[(356,187),(414,158),(470,178),(515,157),(646,201),(664,256),(600,287),(552,263),(509,314),(451,276),(424,224)],[(391,278),(448,298),(475,354),(448,420),(414,402),(384,333)],[(557,441),(618,424),(655,466),(603,487) ]):
            pygame.draw.polygon(surface,(33,58,49),points)
            pygame.draw.polygon(surface,(68,91,65),points,2)
        for radius in (100,175,250):pygame.draw.circle(surface,(76,83,54),(350,365),radius,1)
        points=[]
        for i in range(10):
            angle=-math.pi/2+i*math.pi/5;radius=145 if i%2==0 else 63
            points.append((350+math.cos(angle)*radius,345+math.sin(angle)*radius))
        pygame.draw.circle(surface,(18,22,20),(350,345),169)
        pygame.draw.circle(surface,(169,134,65),(350,345),169,3)
        pygame.draw.circle(surface,(76,68,43),(350,345),159,2)
        pygame.draw.polygon(surface,(119,32,24),points)
        pygame.draw.polygon(surface,(222,172,80),points,3)
        for y in range(60,660,3):pygame.draw.line(surface,(0,0,0),(59,y),(695,y),1)
        return surface

    def menu_buttons(self):
        if self.menu_page=='main':
            choices=[('开始遭遇战','new'),('继续战斗','resume'),('作战手册','help'),('声音设置','settings'),('原版图标图鉴','icons'),('退出游戏','quit')]
        elif self.menu_page=='settings':
            choices=[('音乐：'+('关闭' if self.music.muted else '开启'),'mute'),('单位语音：'+('关闭' if self.unit_audio.muted else '开启'),'voices'),('降低音量  −','down'),('提高音量  +','up'),('返回主菜单','back')]
        else:choices=[('返回主菜单','back')]
        top=230 if self.menu_page!='help' else 584
        return [(pygame.Rect(774,top+i*72,307,54),label,action) for i,(label,action) in enumerate(choices)]

    def menu_action(self,action):
        if action=='new':self.menu_page='skirmish';self.menu_focus=0
        elif action=='launch':
            if len({r.get('team') for r in self.skirmish['players'][:self.skirmish['count']+1]})<2:return
            self.reset();self.battle_started=True;self.menu_page=None;self.music.sync(False)
        elif action=='resume':
            if self.battle_started and not self.result:self.menu_page=None;self.music.sync(self.paused)
        elif action=='icons':self.menu_page='icons';self.icon_page=0
        elif action in ('help','settings'):self.menu_page=action;self.menu_focus=0
        elif action=='back':self.menu_page='main';self.menu_focus=0
        elif action=='voices':
            self.unit_audio.muted=not self.unit_audio.muted
            if self.unit_audio.enabled:self.unit_audio.voice_channel.stop()
        elif action=='mute':self.music.toggle()
        elif action=='down':self.music.change_volume(-.1)
        elif action=='up':self.music.change_volume(.1)
        elif action=='quit':pygame.event.post(pygame.event.Event(pygame.QUIT))

    def menu_event(self,event):
        if self.menu_page=='diplomacy':
            if event.type==pygame.KEYDOWN and event.key in (pygame.K_ESCAPE,pygame.K_TAB):self.menu_page=None
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                side=(event.pos[1]-155)//54
                if 0<side<len(self.bases) and 80<=event.pos[0]<=1100:self.toggle_alliance(side)
            return
        if self.menu_page=='icons':
            files=sorted(YR.ICON_ROOT.rglob('*.png'));last=max(0,(len(files)-1)//50)
            if event.type==pygame.KEYDOWN:
                if event.key==pygame.K_ESCAPE:self.menu_page='main'
                elif event.key==pygame.K_RIGHT:self.icon_page=min(last,self.icon_page+1)
                elif event.key==pygame.K_LEFT:self.icon_page=max(0,self.icon_page-1)
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                if pygame.Rect(70,670,200,46).collidepoint(event.pos):self.menu_page='main'
                elif pygame.Rect(780,670,150,46).collidepoint(event.pos):self.icon_page=max(0,self.icon_page-1)
                elif pygame.Rect(950,670,150,46).collidepoint(event.pos):self.icon_page=min(last,self.icon_page+1)
            return
        if self.menu_page=='skirmish':self.setup_event(event);return
        buttons=self.menu_buttons()
        if event.type==pygame.KEYDOWN:
            if event.key==pygame.K_ESCAPE:
                if self.menu_page!='main':self.menu_action('back')
                elif self.battle_started and not self.result:self.menu_action('resume')
            elif event.key in (pygame.K_DOWN,pygame.K_UP):self.menu_focus=(self.menu_focus+(1 if event.key==pygame.K_DOWN else -1))%len(buttons)
            elif event.key in (pygame.K_RETURN,pygame.K_KP_ENTER):self.menu_action(buttons[self.menu_focus][2])
            elif event.key==pygame.K_m:self.music.toggle()
        elif event.type==pygame.MOUSEMOTION:
            for i,(rect,_,_) in enumerate(buttons):
                if rect.collidepoint(event.pos):self.menu_focus=i
        elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            for rect,_,action in buttons:
                if rect.collidepoint(event.pos):self.menu_action(action);break

    def handle_key(self,event):
        if self.handle_original_hotkey(event):return
        super().handle_key(event)

    def toggle_alliance(self,side):
        if side==0:return
        allied=hostile(0,side)
        SIDE_ALLIANCES[frozenset((0,side))]=allied
        for u in self.units:
            if u.get('attack') and not hostile(u['side'],u['attack'].get('side',-1)):u['attack']=None
        self.notify(f'阵营 {side}：'+('已结盟' if allied else '已解除结盟'))

    def draw_diplomacy(self):
        s=self.screen;s.fill((23,27,23))
        self.text('外交 / 阵营关系',80,55,(239,210,143),True)
        self.text('点击阵营行切换结盟；Esc 或 Tab 返回',80,107,(192,184,147))
        for side,base in enumerate(self.bases):
            y=155+side*54
            rect=pygame.Rect(80,y,1020,45)
            pygame.draw.rect(s,(58,59,42),rect);pygame.draw.rect(s,side_color(side),rect,1)
            self.text(f'{side+1}  '+SIDE_COUNTRIES.get(side,''),100,y+10,side_color(side))
            self.text('本方' if side==0 else '敌对' if hostile(0,side) else '盟友',470,y+10,(231,214,169))
            self.text(SIDE_TEAMS.get(side,''),700,y+10,(185,187,151))
        present_screen(s)

    def draw_menu(self):
        pygame.mouse.set_visible(True)
        if self.menu_page=='skirmish':self.draw_setup();return
        if self.menu_page=='icons':self.draw_icon_library();return
        if self.menu_page=='diplomacy':self.draw_diplomacy();return
        self.music.sync(False)
        s=self.screen;s.fill((15,18,16));s.blit(self.menu_backdrop,(0,0))
        seconds=pygame.time.get_ticks()/1000
        for radius in (100,175,250):
            angle=seconds*.35
            end=(350+math.cos(angle)*radius,365+math.sin(angle)*radius)
            pygame.draw.line(s,(136,65,36),(350,365),end,1)
        for i,label in enumerate(['红色警戒','钢铁前线']):
            rendered=self.menu_title.render(label,True,(231,190,109) if i==0 else (190,78,52))
            shadow=self.menu_title.render(label,True,(5,7,6))
            s.blit(shadow,shadow.get_rect(center=(353,113+i*490)))
            s.blit(rendered,rendered.get_rect(center=(350,110+i*490)))
        self.text('尤里的复仇  /  指挥网络已连接',199,631,(174,153,94))
        self.text('COMMAND & CONQUER',780,65,(179,170,131))
        self.text('RED ALERT',780,92,(224,181,91),True)
        self.text('最高权限 / 指挥终端待命',782,651,(126,147,113))
        pulse=int(130+80*math.sin(seconds*3))
        pygame.draw.circle(s,(85,pulse,64),(1097,104),4)
        sweep=58+int(seconds*45)%600
        pygame.draw.line(s,(66,97,67),(59,sweep),(695,sweep),1)
        title={'main':'最高指挥部','help':'作战手册','settings':'音频控制'}[self.menu_page]
        self.text(title,841,171,(231,190,109),True)
        if self.menu_page=='help':
            lines=['开局：选中基地车，D 展开','左键拖动：框选部队','左键单击：移动／攻击','右键单击取消，按住拖动画面','Shift：追加框选／增减选择','Q 建筑／W 防御：选取就绪建筑','Ctrl+数字：编组  数字：选组','S 停止 G 警戒 D 部署／释放','T 同类  X 散开  H 回基地','Z 航点 F 跟随 F1—F4 书签','空格跳到事件  Esc 打开菜单','贴边／方向键滚屏，滚轮缩放']
            for i,line in enumerate(lines):self.panel_label(line,770,222+i*27,315,(201,191,160))
        elif self.menu_page=='settings':
            self.text(f'当前音量：{self.music.volume:.0%}',821,610,(224,194,123))
        for i,(rect,label,action) in enumerate(self.menu_buttons()):
            disabled=action=='resume' and (not self.battle_started or self.result)
            color=(31,31,27) if disabled else (112,45,32) if i==self.menu_focus else (53,37,29)
            pygame.draw.rect(s,(5,7,6),rect.move(3,4))
            pygame.draw.rect(s,color,rect)
            pygame.draw.line(s,(152,128,79),rect.topleft,rect.topright,2)
            pygame.draw.line(s,(130,108,68),rect.topleft,rect.bottomleft,2)
            pygame.draw.rect(s,(85,70,48) if disabled else (206,154,77) if i==self.menu_focus else (122,84,49),rect,2)
            rendered=self.font.render(label,True,(104,101,83) if disabled else (240,212,157))
            s.blit(rendered,rendered.get_rect(center=rect.center))
            if i==self.menu_focus and not disabled:pygame.draw.polygon(s,(255,202,105),[(rect.x+16,rect.centery-7),(rect.x+16,rect.centery+7),(rect.x+26,rect.centery)])
        self.text('Hell March 2 · Frank Klepacki   |   M 静音',57,700,(153,123,81))
        self.text('方向键选择 · Enter 确认',807,692,(163,139,100))
        present_screen(self.screen)


if __name__ == '__main__':
    RedAlertGame().run()
