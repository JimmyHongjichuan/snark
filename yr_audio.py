"""Event-based original unit voices, lazily loaded on reserved mixer channels."""
from pathlib import Path
import random
import pygame

ROOT=Path(__file__).parent/'assets'/'red2'/'audio'/'red alert 2 yuris revenge'
VOICE_DIRS={
 '盟军':dict(infantry='美国大兵',guardian='重装大兵',engineer='工程师（盟军）',tank='灰熊坦克',harvester='超时空矿车',mcv='盟军基地车',ifv='多功能步兵车',prism='光棱坦克',mirage='幻影坦克',harrier='入侵者战机',rocketeer='火箭飞行兵',seal='海豹部队',tanya='谭雅',chrono_legion='超时空军团兵',sniper='狙击手',tank_destroyer='坦克杀手',black_eagle='黑鹰战机',nighthawk='夜鹰直升机',battle_fortress='战斗要塞',amphibious='气垫登陆船（盟军）',destroyer='驱逐舰',aegis='神盾巡洋舰',carrier='航空母舰',paratrooper='美国大兵'),
 '苏军':dict(infantry='动员兵',engineer='工程师（苏联）',tank='犀牛坦克',harvester='武装探矿车',mcv='苏军基地车',flak_soldier='防空炮兵',tesla_soldier='磁暴步兵',flak_track='防空履带车',apocalypse='天启坦克',kirov='基洛夫空艇',v3='V3火箭发射车',tesla_tank='磁能坦克',desolator='辐射工兵',terrorist='恐怖分子',demolition_truck='自爆卡车',crazy_ivan='疯狂伊文',boris='鲍里斯',siege_chopper='武装直升机',amphibious='气垫登陆艇（苏联）',typhoon='旋风级潜艇',sea_scorpion='海蝎号',dreadnought='无畏级战舰',cosmonaut='登月火箭员',mig='米格战机'),
 '尤里':dict(initiate='尤里新兵',engineer='工程师（尤里）',brute='狂兽人',virus='病毒狙击手',yuri_clone='尤里',yuri_prime='尤里X',lasher='狂风坦克',gattling_tank='盖特坦克',magnetron='电磁坦克',floating_disc='镭射幽浮',harvester='奴隶矿场',slave_miner='奴隶矿场',mcv='尤里基地车',boomer='雷鸣潜艇'),
}
EVENT_CODES={'select':('se',),'move':('mo','go'),'attack':('at','a1','a2','ai','ex'),'fear':('fe',),'deploy':('cr','st','lo'), 'ready':('re',), 'death':('de',),'harvest':('ha',)}

class UnitAudio:
    def __init__(self,root=ROOT):
        self.root=Path(root);self.index={};self.cache={};self.errors={};self.muted=False;self.last_play=-10000;self.last_file=None
        self.enabled=bool(pygame.mixer.get_init())
        if self.enabled:
            pygame.mixer.set_num_channels(max(16,pygame.mixer.get_num_channels()))
            pygame.mixer.set_reserved(2);self.voice_channel=pygame.mixer.Channel(0)
        for faction,mapping in VOICE_DIRS.items():
            parent={'盟军':'盟军','苏军':'苏联','尤里':'尤里'}[faction]
            for kind,folder in mapping.items():
                files=sorted((self.root/parent/folder).glob('*.wav'))
                for event,codes in EVENT_CODES.items():
                    self.index[faction,kind,event]=[f for f in files if (f.stem[3:5] if f.stem.startswith('igi') and not f.stem.startswith('iggi') else f.stem[4:6]) in codes]

    def choices(self,faction,kind,event):return self.index.get((faction,kind,event),[])

    def play(self,faction,kind,event,volume=.65,force=False):
        if not self.enabled or self.muted:return False
        now=pygame.time.get_ticks()
        if not force and (now-self.last_play<350 or self.voice_channel.get_busy()):return False
        files=self.choices(faction,kind,event)
        if not files and event=='deploy':files=self.choices(faction,kind,'move')
        if not files and event=='death':files=self.choices(faction,kind,'fear')
        if not files:return False
        candidates=[p for p in files if p!=self.last_file] or files
        path=random.choice(candidates)
        try:
            if path not in self.cache:self.cache[path]=pygame.mixer.Sound(str(path))
            self.voice_channel.set_volume(max(0,min(1,volume)))
            self.voice_channel.play(self.cache[path]);self.last_play=now;self.last_file=path
            return True
        except (pygame.error,OSError) as exc:
            self.errors[str(path)]=str(exc);return False
