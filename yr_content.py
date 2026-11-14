"""Yuri's Revenge content data. Icon names refer to the supplied original cameos.

A complete icon library is preserved; combat abilities are implemented in Red2.py.
Presence in this catalog is not a claim of original-engine behavior parity.
"""
from pathlib import Path

ICON_ROOT=Path(__file__).parent/'assets'/'red2'/'R&Y原版无文本图标icons'
FACTION_DIR={'盟军':'盟军','苏军':'苏俄','尤里':'尤里'}
ICONS={
 '盟军':dict(infantry='giicon',allied_dog='adogicon',engineer='aengicon',guardian='gdgiicon',rocketeer='jjeticon',seal='sealicon',spy='spyicon',tanya='tanyicon',chrono_legion='clegicon',tank='gtnkicon',harvester='ahrvicon',ifv='fvicon',prism='sreficon',mirage='rtnkicon',harrier='falcicon',mcv='mcvicon',sniper='snipicon',tank_destroyer='tnkdicon',black_eagle='beagicon',paratrooper='aparicon',robot_tank='roboicon',battle_fortress='bfrticon',nighthawk='shadicon',amphibious='landicon',destroyer='desticon',aegis='agisicon',carrier='carricon',dolphin='dlphicon',power='powricon',refinery='reficon',barracks='brrkicon',factory='gwepicon',radar='heliicon',airfield='heliicon',battlelab='techicon',service_depot='fixicon',ore_purifier='gorep',turret='pillicon',flak_cannon='samicon',prism_tower='prisicon',grand_cannon_defense='gcanicon',wall='wallicon',shipyard='ayaricon',robot_control='rbccicon',gap_generator='gapicon',spy_satellite='asaticon',chronosphere='csphicon',weather_control='wethicon'),
 '苏军':dict(infantry='e2icon',soviet_dog='dogicon',engineer='engnicon',flak_soldier='flakicon',tesla_soldier='shkicon',crazy_ivan='ivanicon',boris='brisicon',tank='htnkicon',harvester='harvicon',flak_track='htkicon',v3='v3icon',apocalypse='mtnkicon',kirov='zepicon',mcv='smcvicon',tesla_tank='ttnkicon',desolator='desoicon',terrorist='trsticon',demolition_truck='trkaicon',terror_drone='dronicon',siege_chopper='schpicon',amphibious='sapcicon',typhoon='subicon',sea_scorpion='hovricon',dreadnought='dredicon',giant_squid='sqdicon',power='npwricon',refinery='nreficon',barracks='handicon',factory='nwepicon',radar='nradicon',battlelab='ntchicon',nuclear='nrcticon',service_depot='rfixicon',turret='plticon',flak_cannon='flkticon',tesla='tslaicon',wall='nwalicon',shipyard='yardicon',industrial_plant='indpicon',battle_bunker='bnkricon',psychic_sensor='psisicon',iron_curtain='ironicon',nuclear_silo='nukeicon'),
 '尤里':dict(harvester='sminicon',initiate='initicon',engineer='yengicon',brute='bruticon',virus='vrusicon',yuri_clone='yclnicon',yuri_prime='yypricon',lasher='ltnkicon',gattling_tank='ytnkicon',chaos_drone='caosicon',magnetron='teleicon',mastermind='mindicon',floating_disc='diskicon',slave_miner='sminicon',mcv='ypcvicon',amphibious='yhvricon',boomer='bsubicon',power='ypwricon',refinery='sminicon',barracks='brckicon',factory='ywepicon',radar='psisicon',battlelab='ytchicon',turret='ggunicon',gattling_cannon='ggunicon',psychic_tower='psyticon',tank_bunker='tbnkicon',wall='citwicon',shipyard='yyrdicon',grinder='grndicon',cloning_vats='clonicon',genetic_mutator='muteicon',psychic_dominator='pdomicon'),
}
# kind, display name, stat template, cost, technology prerequisites
UNITS={
 '盟军':[
 ('spy','间谍','infantry',1000,('battlelab',)),('tanya','谭雅','seal',1000,('battlelab',)),('chrono_legion','超时空军团兵','tesla_soldier',1500,('battlelab',)),
 ('robot_tank','遥控坦克','tank',600,('robot_control',)),('battle_fortress','战斗要塞','apocalypse',2000,('battlelab',)),('nighthawk','夜鹰直升机','rocketeer',1000,('airfield',)),
 ('amphibious','两栖运输车','harvester',900,('shipyard',)),('destroyer','驱逐舰','tank',1000,('shipyard',)),('aegis','神盾巡洋舰','flak_track',1200,('shipyard','battlelab')),('carrier','航空母舰','v3',2000,('shipyard','battlelab')),('dolphin','海豚','tank',500,('shipyard',))],
 '苏军':[
 ('crazy_ivan','疯狂伊文','infantry',600,('radar',)),('boris','鲍里斯','seal',1000,('battlelab',)),('terror_drone','恐怖机器人','tank',500,()),('siege_chopper','武装直升机','rocketeer',1400,('battlelab',)),
 ('typhoon','台风级攻击潜艇','tank',1000,('shipyard',)),('sea_scorpion','海蝎','flak_track',600,('shipyard',)),('dreadnought','无畏级战舰','v3',2000,('shipyard','battlelab')),('giant_squid','巨型乌贼','tank',1000,('shipyard','battlelab'))],
 '尤里':[
 ('initiate','尤里新兵','infantry',200,()),('brute','狂兽人','tesla_soldier',500,()),('virus','病毒狙击手','sniper',700,('radar',)),('yuri_clone','尤里复制人','tesla_soldier',800,('radar',)),('yuri_prime','尤里X','tesla_soldier',1500,('battlelab',)),
 ('lasher','狂风坦克','tank',700,()),('gattling_tank','盖特机炮坦克','flak_track',600,()),('chaos_drone','神经突击车','tank',1000,('radar',)),('magnetron','磁电坦克','prism',1000,('radar',)),('mastermind','精神控制车','apocalypse',1750,('battlelab',)),('floating_disc','镭射幽浮','kirov',1750,('battlelab',)),('slave_miner','奴隶矿车','harvester',1500,()),('boomer','雷鸣攻击潜艇','v3',2000,('shipyard',))],
}
BUILDINGS={
 'wall':(100,300,'围墙'), 'shipyard':(1000,1000,'造船厂'),'robot_control':(600,600,'控制中心'),'gap_generator':(1000,600,'裂缝产生器'),'spy_satellite':(1500,800,'间谍卫星'),'chronosphere':(2500,1000,'超时空传送仪'),'weather_control':(5000,1000,'天气控制仪'),
 'industrial_plant':(2500,1000,'工业工厂'),'battle_bunker':(500,700,'战斗碉堡'),'psychic_sensor':(1000,600,'心灵探测器'),'iron_curtain':(2500,1000,'铁幕装置'),'nuclear_silo':(5000,1000,'核弹发射井'),
 'gattling_cannon':(1000,600,'盖特机炮'),'psychic_tower':(1500,600,'心灵控制塔'),'tank_bunker':(400,1000,'坦克碉堡'),'grinder':(600,900,'部队回收厂'),'cloning_vats':(2500,1000,'复制中心'),'genetic_mutator':(2500,1000,'基因突变器'),'psychic_dominator':(5000,1000,'心灵控制器'),
}
DEFENSES={'wall','battle_bunker','gattling_cannon','psychic_tower','tank_bunker','chronosphere','weather_control','iron_curtain','nuclear_silo','genetic_mutator','psychic_dominator'}
NAVAL={'destroyer','aegis','carrier','dolphin','typhoon','sea_scorpion','dreadnought','giant_squid','boomer'}

def icon_path(faction,kind):
    name=ICONS.get(faction,{}).get(kind)
    return ICON_ROOT/FACTION_DIR[faction]/(name+'.png') if name else None
