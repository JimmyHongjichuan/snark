"""Default keyboard behavior from the original Yuri's Revenge manual, pp.3–6."""
import math
import pygame

MANUAL_URL="https://static.wikia.nocookie.net/cnc_gamepedia_en/images/8/8e/Red_Alert_2_-_Yuri%27s_Revenge_-_English.pdf/revision/latest"

class OriginalHotkeys:
    def init_hotkeys(self):
        self.camera_bookmarks={};self.follow_unit=None;self.waypoint_mode=False
        self.beacons=[];self.last_radar_event=None;self.last_team_key=None;self.last_team_time=-10
        self.chat_input=None;self.chat_scope='all';self.local_messages=[];self.game_speed=1.
        self.veterancy_filter=0

    def hotkey_select(self,units):
        self.selected=units;self.selected_structure=None
        if units:self.play_unit_voice(units[0],'select')

    def handle_original_hotkey(self,event):
        key=event.key;mods=getattr(event,'mod',0)
        ctrl=bool(mods & pygame.KMOD_CTRL);shift=bool(mods & pygame.KMOD_SHIFT)
        if self.chat_input is not None:
            if key==pygame.K_ESCAPE:self.chat_input=None
            elif key in (pygame.K_RETURN,pygame.K_KP_ENTER):
                if self.chat_input:
                    if self.chat_scope=='beacon' and self.beacons:self.beacons[-1]['text']=self.chat_input
                    else:self.local_messages.append((self.elapsed,self.chat_scope,self.chat_input))
                self.chat_input=None
            elif key==pygame.K_BACKSPACE:self.chat_input=self.chat_input[:-1]
            else:self.chat_input+=getattr(event,'unicode','')
            return True
        if key==pygame.K_ESCAPE:
            self.cancel_mouse();self.menu_page='main';self.menu_focus=1;self.follow_unit=None
            return True
        if pygame.K_F1<=key<=pygame.K_F4:
            index=key-pygame.K_F1
            if ctrl:self.camera_bookmarks[index]=self.camera_center;self.notify(f'已设置视角书签 F{index+1}')
            elif index in self.camera_bookmarks:self.camera_center=self.camera_bookmarks[index];self.clamp_camera();self.follow_unit=None
            return True
        if pygame.K_F5<=key<=pygame.K_F12:
            self.notify('多人嘲讽快捷键：当前为离线遭遇战，无联网接收方');return True
        if key==pygame.K_SPACE:
            if self.last_radar_event:self.camera_center=self.last_radar_event;self.clamp_camera();self.follow_unit=None
            return True
        if key==pygame.K_m or key==pygame.K_n:
            units=[u for u in self.units if u['side']==0 and u['hp']>0]
            if units:
                current=next((i for i,u in enumerate(units) if self.selected and u is self.selected[0]),-1 if key==pygame.K_n else 0)
                self.hotkey_select([units[(current+(1 if key==pygame.K_n else -1))%len(units)]])
            return True
        if key==pygame.K_p:
            self.hotkey_select([u for u in self.units if u['side']==0 and u['hp']>0]);return True
        if key==pygame.K_y:
            self.veterancy_filter=(self.veterancy_filter+1)%2
            rank=1 if self.veterancy_filter else 2
            self.hotkey_select([u for u in self.units if u['side']==0 and u['hp']>0 and self.unit_rank(u)==rank]);return True
        if key==pygame.K_f:
            self.follow_unit=self.selected[0] if self.selected else None;return True
        if key==pygame.K_h:
            self.camera_center=(self.bases[0]['x'],self.bases[0]['y']);self.clamp_camera();self.follow_unit=None;return True
        if key==pygame.K_c:
            for u in self.units:
                if u['side']==0 and self.unit_rules[u['kind']]['producer']=='barracks':u['cheer_until']=self.elapsed+2
            return True
        if key==pygame.K_b:self.mode='beacon';self.placing=None;return True
        if key==pygame.K_DELETE:
            if self.beacons:self.beacons.pop()
            return True
        if key==pygame.K_z:self.waypoint_mode=True;return True
        if key==pygame.K_TAB:self.menu_page='diplomacy';return True
        if key==pygame.K_a:
            point=self.ground(self.ui_pointer())
            targets=[u for u in self.units+self.buildings if u['side']!=0 and math.dist((u['x'],u['y']),point)<45]
            if targets:self.toggle_alliance(min(targets,key=lambda u:math.dist((u['x'],u['y']),point))['side'])
            else:self.notify('将光标移到其他阵营的单位或建筑上，再按 A 切换结盟')
            return True
        if key in (pygame.K_RETURN,pygame.K_KP_ENTER,pygame.K_BACKSPACE,pygame.K_BACKSLASH):
            self.chat_scope='allies' if key==pygame.K_BACKSPACE else 'all'
            if self.beacons and key==pygame.K_RETURN and self.elapsed-self.beacons[-1]['born']<10:self.chat_scope='beacon'
            self.chat_input='';return True
        if key==pygame.K_u:
            self.notify('U：原版在线用户寻呼；当前离线遭遇战不可用');return True
        if key==pygame.K_v:
            return True  # No default superweapon shortcut; click its cameo instead.
        if key in (pygame.K_MINUS,pygame.K_KP_MINUS,pygame.K_EQUALS,pygame.K_PLUS,pygame.K_KP_PLUS):
            self.game_speed=max(.25,min(3,self.game_speed+(-.25 if key in (pygame.K_MINUS,pygame.K_KP_MINUS) else .25)))
            self.notify(f'游戏速度 {self.game_speed:g}×');return True
        if pygame.K_0<=key<=pygame.K_9:
            number=key-pygame.K_0
            if ctrl:self.set_group(number,True)
            elif shift:
                for u in self.groups.get(number,[]):
                    if any(u is v for v in self.units) and not any(u is v for v in self.selected):self.selected.append(u)
            else:
                self.set_group(number,False)
                if self.last_team_key==number and self.elapsed-self.last_team_time<.5 and self.selected:
                    self.camera_center=(sum(u['x'] for u in self.selected)/len(self.selected),sum(u['y'] for u in self.selected)/len(self.selected));self.clamp_camera()
                self.last_team_key=number;self.last_team_time=self.elapsed
            return True
        if key in (pygame.K_s,pygame.K_g,pygame.K_x,pygame.K_d):
            for u in self.selected:
                for field in ('entry_target','escort_target','waypoints','forced_ground','force_fire','engineer_target'):u.pop(field,None)
        return False

    def finish_waypoints(self):
        self.waypoint_mode=False
        for u in self.selected:
            if u.get('waypoints'):u.update(target=u['waypoints'].pop(0),attack=None,attack_move=False)

    def original_order_click(self,pos,mods=None):
        mods=pygame.key.get_mods() if mods is None else mods
        ctrl=bool(mods & pygame.KMOD_CTRL);alt=bool(mods & pygame.KMOD_ALT)
        if self.waypoint_mode:
            for u in self.selected:u.setdefault('waypoints',[]).append(pos)
            self.notify('航点已加入；松开 Z 开始执行');return True
        if ctrl or alt:
            for u in self.selected:
                for field in ('escort_target','entry_target','engineer_target','force_move','force_fire','waypoints'):u.pop(field,None)
        if ctrl and alt:
            targets=[v for v in self.units+self.buildings if v['hp']>0 and math.dist((v['x'],v['y']),pos)<40 and not any(v is u for u in self.selected)]
            for u in self.selected:u.update(escort_target=targets[0] if targets else None,target=pos,guard=True,attack=None,attack_move=False)
            return True
        if ctrl and not mods & pygame.KMOD_SHIFT:
            targets=[v for v in self.units+self.buildings if v['hp']>0 and math.dist((v['x'],v['y']),pos)<40]
            victim=min(targets,key=lambda v:math.dist((v['x'],v['y']),pos)) if targets else dict(x=pos[0],y=pos[1],hp=10**9,side=-1)
            for u in self.selected:u.update(attack=victim,target=None,force_fire=True,attack_move=False)
            return True
        if alt:
            for u in self.selected:u.update(target=pos,attack=None,attack_move=False,force_move=True)
            return True
        return False

    def update_tactical_orders(self,dt):
        for u in self.units:
            if u['kind']=='desolator' and u.get('deployed'):
                for victim in self.units:
                    if self.are_hostile(u['side'],victim['side']) and not self.unit_rules[victim['kind']].get('air') and math.dist((u['x'],u['y']),(victim['x'],victim['y']))<160:self.apply_damage(victim,dt*15,u)
            escort=u.get('escort_target')
            if escort and escort['hp']>0:
                u['target']=(escort['x']+45,escort['y']+40) if math.dist((u['x'],u['y']),(escort['x'],escort['y']))>90 else None
            if u.get('waypoints') and (not u.get('target') or math.dist((u['x'],u['y']),u['target'])<25):u['target']=u['waypoints'].pop(0)
            if u.get('force_move') and self.unit_rules[u['kind']]['producer']=='factory' and not self.unit_rules[u['kind']].get('air'):
                for victim in self.units:
                    if victim['hp']>0 and self.unit_rules[victim['kind']]['producer']=='barracks' and not self.unit_rules[victim['kind']].get('build_limit') and math.dist((u['x'],u['y']),(victim['x'],victim['y']))<18:self.apply_damage(victim,1000,u)
            if not u.get('target'):u.pop('force_move',None)
        if self.follow_unit and self.follow_unit['hp']>0:
            self.camera_center=(self.follow_unit['x'],self.follow_unit['y']);self.clamp_camera()

    def draw_tactical_overlay(self):
        for beacon in self.beacons:
            (x,y),_=self.project(beacon['x'],beacon['y'])
            pygame.draw.circle(self.screen,(240,215,78),(round(x),round(y)),10+int(self.elapsed*3)%8,2)
            self.panel_label(beacon.get('text','信标'),x+15,y-10,180,(245,222,142))
        if self.chat_input is not None:self.panel_label(('信标：' if self.chat_scope=='beacon' else '离线记录：')+self.chat_input+'|',20,700,900,(245,224,151))
        for u in self.units:
            if u.get('cheer_until',0)>self.elapsed:
                (x,y),_=self.project(u['x'],u['y']);self.cameo_label('!',x,y-30,12,(255,224,120))
