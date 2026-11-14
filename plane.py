import pygame

import random
import math
import json
from pathlib import Path
from functools import lru_cache


pygame.init()
fullscreen = False
display_surface = pygame.display.set_mode((1920, 1080), pygame.SCALED)
# Keep the drawing canvas independent of display mode changes.
screen = pygame.Surface((1920, 1080)).convert()
pygame.display.set_caption("无敌飞机✈")
icon = pygame.image.load("ufo.png")
pygame.display.set_icon(icon)
bgImg = pygame.transform.smoothscale(
    pygame.image.load("bg.png").convert(), screen.get_size()
)
# Mirror alternate copies so the scrolling image joins without a hard seam.
background_strip = pygame.Surface((bgImg.get_width(), bgImg.get_height() * 2)).convert()
background_strip.blit(bgImg, (0, 0))
background_strip.blit(pygame.transform.flip(bgImg, False, True), (0, bgImg.get_height()))
player_speed = 5
background_brightness = 100
effects_enabled = True
music_volume = 25
sound_effects = {}
current_music = None
settings_open = False
pause_started_at = 0
paused_duration = 0
enemy_spawn_interval = 500
enemy_spawn_event = pygame.USEREVENT + 1
pygame.time.set_timer(enemy_spawn_event, enemy_spawn_interval)
strong_enemy_spawn_interval = 2000
strong_enemy_spawn_event = pygame.USEREVENT + 2
pygame.time.set_timer(strong_enemy_spawn_event, strong_enemy_spawn_interval)
BLUE = (40, 120, 255)
CYAN = (0, 240, 240)
PURPLE = (190, 85, 255)
RED = (255, 55, 55)
PLAYER_MAX_HP = 200
ENEMY_MAX_HP = 10
player_hp = PLAYER_MAX_HP
game_over = False
game_won = False
TOTAL_LEVELS = 50
LEVELS_PER_PAGE = 20
level_page = 0
BOSS_MAX_HP = 1000
current_level = 1
level_start_score = 0
on_main_screen = True
completed_levels = set()
hard_completed_levels = set()
difficulty = "easy"
selected_level = None
resume_prompt = False
saved_run = None
coins = 0
upgrades = {"health": 0, "damage": 0, "speed": 0}
shop_open = False
endless_mode = False
choosing_boost = False
run_boosts = {"health": 0, "damage": 0, "speed": 0}
reward_claimed = False
GREEN = (72, 205, 135)
GRAY = (110, 121, 137)


SAVE_PATH = Path(__file__).resolve().with_name("plane_save.json")


def save_progress():
    data = {
        "version": 1,
        "saved_run": saved_run,
        "coins": coins,
        "upgrades": upgrades,
        "completed_levels": sorted(completed_levels),
        "hard_completed_levels": sorted(hard_completed_levels),
        "settings": {"player_speed": player_speed,
                     "background_brightness": background_brightness,
                     "effects_enabled": effects_enabled, "music_volume": music_volume},
    }
    temporary = SAVE_PATH.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(SAVE_PATH)
    except OSError as error:
        print(f"保存游戏进度失败：{error}")


def load_progress():
    global player_speed, background_brightness, effects_enabled, music_volume, coins, saved_run
    try:
        data = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1:
            return
        saved_run = data.get("saved_run") if isinstance(data.get("saved_run"), dict) else None
        balance = data.get("coins", 0)
        if type(balance) is int and balance >= 0:
            coins = balance
        saved_upgrades = data.get("upgrades", {})
        if isinstance(saved_upgrades, dict):
            for name in upgrades:
                value = saved_upgrades.get(name, 0)
                if type(value) is int:
                    upgrades[name] = max(0, min(10, value))
        levels = data.get("completed_levels", [])
        if isinstance(levels, list):
            completed_levels.update(level for level in levels
                                    if type(level) is int and 1 <= level <= TOTAL_LEVELS)
        hard_levels = data.get("hard_completed_levels", [])
        if isinstance(hard_levels, list):
            hard_completed_levels.update(level for level in hard_levels
                                         if type(level) is int and level in completed_levels)
        settings = data.get("settings", {})
        if not isinstance(settings, dict):
            return
        speed = settings.get("player_speed")
        brightness = settings.get("background_brightness")
        effects = settings.get("effects_enabled")
        volume = settings.get("music_volume")
        if type(volume) is int:
            music_volume = max(0, min(100, volume))
        if type(speed) is int:
            player_speed = max(2, min(10, speed))
        if type(brightness) is int:
            background_brightness = max(20, min(100, brightness))
        if type(effects) is bool:
            effects_enabled = effects
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as error:
        print(f"读取游戏进度失败，将使用默认进度：{error}")



def game_ticks():
    now = pause_started_at if settings_open or choosing_boost else pygame.time.get_ticks()
    return now - paused_duration



def is_boss_level(level=None):
    return (current_level if level is None else level) % 5 == 0 and not (level is None and endless_mode)


def late_level_scale(boost):
    # Extra pressure starts at level 21 and ramps up through level 50.
    progress = max(0, current_level - 20)
    return 1 + boost * progress / 30


def enemy_attack_delay(milliseconds):
    return round(milliseconds / late_level_scale(0.75))


def level_target():
    return 20 + (current_level - 1) * 10


HOMING_COOLDOWN_MS = 3000
homing_ready_at = 0
BURST_COOLDOWN_MS = 10000
burst_ready_at = 0
explosions = []
fire_keys = {
    pygame.K_u: "burst",
    pygame.K_i: "split",
    pygame.K_o: "spread",
    pygame.K_p: "homing",
}
FIRE_REPEAT_MS = 150
held_fire_keys = {}
clock = pygame.time.Clock()

score = 0


def load_ui_font(size, bold=False, title=False):
    # Prefer fonts with Chinese glyphs on macOS, Windows and Linux.
    families = ("pingfangsc", "pingfang", "microsoftyahei", "simhei",
                "notosanscjksc", "notosanscjk", "wenquanyizenhei",
                "stheitilight", "stheitimedium", "arialunicodems", "dejavusans")
    path = pygame.font.match_font(families, bold=bold)
    return pygame.font.Font(path, size)


font = load_ui_font(34, bold=True)
key_font = load_ui_font(27, bold=True)
death_font = load_ui_font(88, bold=True, title=True)
button_font = load_ui_font(34, bold=True)
label_font = load_ui_font(18)
restart_button = pygame.Rect(0, 0, 340, 64)
restart_button.center = (screen.get_width() // 2, screen.get_height() // 2 + 100)
close_button = pygame.Rect(0, 0, 340, 64)
close_button.center = (screen.get_width() // 2, screen.get_height() // 2 + 185)


settings_button = pygame.Rect(screen.get_width() - 220, 28, 190, 58)
settings_panel = pygame.Rect(screen.get_width() // 2 - 360, 100, 720, 950)


def settings_control(row, right=False):
    return pygame.Rect(settings_panel.x + (580 if right else 390),
                       settings_panel.y + 150 + row * 95, 70, 52)


def settings_action(index):
    return pygame.Rect(settings_panel.x + 100, settings_panel.y + 550 + index * 75,
                       520, 56)


def open_settings():
    global settings_open, pause_started_at
    if settings_open:
        return
    held_fire_keys.clear()
    pause_started_at = pygame.time.get_ticks()
    settings_open = True
    pygame.time.set_timer(enemy_spawn_event, 0)
    pygame.time.set_timer(strong_enemy_spawn_event, 0)
    pygame.event.clear(enemy_spawn_event)
    pygame.event.clear(strong_enemy_spawn_event)


def close_settings():
    global settings_open, paused_duration
    if not settings_open:
        return
    paused_duration += pygame.time.get_ticks() - pause_started_at
    settings_open = False
    save_progress()
    if not on_main_screen and not game_over:
        configure_spawning()


def draw_button(rect, label, color=BLUE):
    pygame.draw.rect(screen, (24, 37, 55), rect, border_radius=9)
    pygame.draw.rect(screen, color, rect, width=2, border_radius=9)
    draw_ui_text(label, key_font, color, rect.center, centered=True)


def show_settings():
    overlay = overlay_surface((0, 0, 0, 190))
    screen.blit(overlay, (0, 0))
    pygame.draw.rect(screen, (13, 23, 38), settings_panel, border_radius=20)
    pygame.draw.rect(screen, BLUE, settings_panel, width=2, border_radius=20)
    draw_ui_text("设置", death_font, (238, 246, 255),
                 (settings_panel.centerx, settings_panel.y + 65), centered=True)
    rows = (("移动速度", str(player_speed)),
            ("背景亮度", f"{background_brightness}%"),
            ("爆炸特效", "开" if effects_enabled else "关"),
            ("音乐音量", f"{music_volume}%"))
    for row, (label, value) in enumerate(rows):
        y = settings_panel.y + 176 + row * 95
        draw_ui_text(label, key_font, (190, 208, 226), (settings_panel.x + 45, y - 16))
        draw_button(settings_control(row), "-" if row != 2 else "关")
        draw_ui_text(value, key_font, (238, 246, 255),
                     (settings_panel.x + 520, y), centered=True)
        draw_button(settings_control(row, True), "+" if row != 2 else "开")
    draw_button(settings_action(0), "继续游戏", GREEN if not on_main_screen or saved_run else GRAY)
    draw_button(settings_action(3), "重新开始", RED)
    draw_ui_text("F11 / Alt+Enter 切换全屏", label_font, (190, 208, 226),
                 (settings_panel.centerx, settings_panel.bottom - 35), centered=True)
    draw_button(settings_action(1), "关卡选择")
    draw_button(settings_action(2), "退出游戏", RED)


def handle_settings_event(event):
    global player_speed, background_brightness, effects_enabled, music_volume, running
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        close_settings()
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        for row in range(4):
            for right in (False, True):
                if settings_control(row, right).collidepoint(event.pos):
                    step = 1 if right else -1
                    if row == 0:
                        player_speed = max(2, min(10, player_speed + step))
                    elif row == 1:
                        background_brightness = max(20, min(100, background_brightness + step * 10))
                    elif row == 2:
                        effects_enabled = right
                    else:
                        music_volume = max(0, min(100, music_volume + step * 10))
                        if pygame.mixer.get_init():
                            pygame.mixer.music.set_volume(music_volume / 100)
        if settings_action(0).collidepoint(event.pos):
            close_settings()
            if on_main_screen:
                resume_run()
        elif settings_action(1).collidepoint(event.pos):
            return_to_main_screen()
            close_settings()
        elif settings_action(3).collidepoint(event.pos):
            close_settings()
            if not on_main_screen:
                restart_game(1 if endless_mode else current_level, "endless" if endless_mode else difficulty)
            elif saved_run:
                restart_game(1 if saved_run["mode"] == "endless" else saved_run["level"], saved_run["mode"])
        elif settings_action(2).collidepoint(event.pos):
            capture_run()
            running = False


@lru_cache(maxsize=8)
def overlay_surface(color):
    surface = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    surface.fill(color)
    return surface.convert_alpha()


@lru_cache(maxsize=2)
def shaded_background(brightness):
    image = background_strip.copy()
    if brightness < 100:
        value = round(255 * brightness / 100)
        image.fill((value, value, value), special_flags=pygame.BLEND_RGB_MULT)
    return image


def draw_background():
    image = shaded_background(background_brightness)
    # Copy only the visible rectangle, instead of blending full-screen layers.
    offset = 0 if on_main_screen else int(game_ticks() * 0.045) % image.get_height()
    source_y = (-offset) % image.get_height()
    height = min(screen.get_height(), image.get_height() - source_y)
    screen.blit(image, (0, 0), (0, source_y, screen.get_width(), height))
    if height < screen.get_height():
        screen.blit(image, (0, height),
                    (0, 0, screen.get_width(), screen.get_height() - height))


def show_fps():
    label = f"{round(clock.get_fps())}fps"
    rendered, _ = render_ui_text(label, label_font, (111, 233, 188))
    rect = rendered.get_rect(topright=(screen.get_width() - 12, 4))
    pygame.draw.rect(screen, (13, 23, 38), rect.inflate(10, 4), border_radius=4)
    screen.blit(rendered, rect)


@lru_cache(maxsize=256)
def render_ui_text(text, ui_font, color):
    return (ui_font.render(text, True, color).convert_alpha(),
            ui_font.render(text, True, (5, 12, 22)).convert_alpha())


def draw_ui_text(text, ui_font, color, position, centered=False):
    rendered, shadow = render_ui_text(text, ui_font, color)
    rect = rendered.get_rect()
    if centered:
        rect.center = position
    else:
        rect.topleft = position
    screen.blit(shadow, rect.move(0, 2))
    screen.blit(rendered, rect)
    return rect


@lru_cache(maxsize=8)
def coin_icon(size=30):
    surface = pygame.Surface((96, 96), pygame.SRCALPHA)
    pygame.draw.circle(surface, (115, 65, 12), (48, 51), 43)
    pygame.draw.circle(surface, (255, 193, 42), (48, 46), 42)
    pygame.draw.circle(surface, (255, 235, 133), (48, 46), 35, 4)
    pygame.draw.circle(surface, (204, 132, 19), (48, 46), 28, 2)
    pygame.draw.line(surface, (255, 244, 175), (48, 27), (48, 65), 8)
    pygame.draw.line(surface, (255, 244, 175), (36, 35), (60, 35), 6)
    pygame.draw.line(surface, (255, 244, 175), (36, 56), (60, 56), 6)
    return pygame.transform.smoothscale(surface, (size, size))


def draw_coin_amount(amount, position, ui_font=key_font, centered=False):
    text = str(amount)
    size = ui_font.get_height()
    width = size + 8 + ui_font.size(text)[0]
    x, y = position
    if centered:
        x -= width // 2
        y -= size // 2
    screen.blit(coin_icon(size), (x, y))
    draw_ui_text(text, ui_font, (255, 215, 90), (x + size + 8, y))


def shou_score():
    draw_ui_text("得分", label_font, (159, 184, 205), (28, 20))
    draw_ui_text(f"{score:06d}", font, (238, 246, 255), (28, 42))
    draw_ui_text("生命值", label_font, (159, 184, 205), (210, 20))
    hp_color = (111, 233, 188) if player_hp > 25 else RED
    draw_ui_text(f"{player_hp} / {PLAYER_MAX_HP + (upgrades['health'] + run_boosts['health']) * 40}", font, hp_color, (210, 42))


def show_level_status():
    progress = "首领战" if is_boss_level() else (
        f"击落 {score - level_start_score} / {level_target()}")
    draw_ui_text(f"{'无尽阶段' if endless_mode else '关卡'} {current_level} / {'∞' if endless_mode else TOTAL_LEVELS}  {'困难' if difficulty == 'hard' else '简单'}  {progress}",
                 key_font, (238, 246, 255), (440, 32))
    boss = next((e for e in enemies if isinstance(e, Boss)), None)
    if boss is not None:
        bar = pygame.Rect(screen.get_width() // 2 - 260, 94, 520, 20)
        pygame.draw.rect(screen, (45, 25, 35), bar, border_radius=5)
        fill = bar.copy()
        fill.width = round(bar.width * boss.hp / boss.max_hp)
        pygame.draw.rect(screen, RED, fill, border_radius=5)
        draw_ui_text(f"首领生命值 {boss.hp} / {boss.max_hp}", label_font,
                     (255, 225, 225), (bar.centerx, 130), centered=True)


def show_key_indicators():
    keys = (("I", pygame.K_i), ("O", pygame.K_o), ("P", pygame.K_p),
            ("U", pygame.K_u))
    pressed = pygame.key.get_pressed()
    now = game_ticks()
    for index, (letter, key) in enumerate(keys):
        center = (screen.get_width() - 56 - (len(keys) - 1 - index) * 64, 52)
        disabled = letter == "U" and not is_boss_level()
        color = PURPLE if letter == "U" else CYAN if letter == "P" else BLUE
        ready_at, cooldown = ((burst_ready_at, BURST_COOLDOWN_MS) if letter == "U"
                              else (homing_ready_at, HOMING_COOLDOWN_MS))
        remaining = max(0, ready_at - now) if letter in ("P", "U") else 0
        # Quantize only the visual sector; the actual cooldown remains exact.
        sector = math.ceil(remaining / cooldown * 60) if remaining else 0
        if disabled:
            color, sector = GRAY, 60
        icon = render_key_icon(color, bool(pressed[key] and not game_over and not disabled), sector)
        screen.blit(icon, icon.get_rect(center=center))
        draw_ui_text(letter, key_font, (240, 247, 255), center, centered=True)



@lru_cache(maxsize=512)
def render_key_icon(color, active, sector):
    icon = pygame.Surface((112, 112), pygame.SRCALPHA)
    pygame.draw.circle(icon, (17, 29, 44, 235), (56, 56), 52)
    if active:
        pygame.draw.circle(icon, (*color, 90), (56, 56), 50)
    if sector:
        fraction = sector / 60
        if fraction >= 1:
            pygame.draw.circle(icon, (120, 126, 136, 230), (56, 56), 50)
        else:
            steps = max(2, math.ceil(fraction * 120))
            points = [(56, 56)]
            for step in range(steps + 1):
                angle = -math.pi / 2 + math.tau * fraction * step / steps
                points.append((56 + 50 * math.cos(angle), 56 + 50 * math.sin(angle)))
            pygame.draw.polygon(icon, (120, 126, 136, 230), points)
    pygame.draw.circle(icon, color, (56, 56), 52, width=3)
    icon = pygame.transform.smoothscale(icon, (56, 56))
    return icon.convert_alpha()


def create_player_aircraft():
    # Blue-and-white twin-engine fighter, drawn large for smooth downsampling.
    surface = pygame.Surface((160, 160), pygame.SRCALPHA)

    def polygon(color, points):
        pygame.draw.polygon(surface, color, [(x * 2, y * 2) for x, y in points])

    outline = (24, 46, 67)
    blue = (49, 103, 157)
    white = (214, 226, 233)
    # Broad delta wings give the player a different silhouette from enemies.
    polygon(outline, [(34, 26), (46, 26), (74, 54), (74, 60),
                      (49, 54), (31, 54), (6, 60), (6, 54)])
    polygon(white, [(34, 29), (46, 29), (71, 54), (71, 57),
                    (48, 51), (32, 51), (9, 57), (9, 54)])
    polygon(blue, [(31, 36), (24, 49), (10, 55), (27, 51), (35, 34)])
    polygon(blue, [(49, 36), (56, 49), (70, 55), (53, 51), (45, 34)])
    # Two separate engine nacelles, tail planes and exhaust nozzles.
    for left in (29, 43):
        polygon(outline, [(left, 34), (left + 8, 34),
                          (left + 8, 70), (left, 70)])
        polygon(blue, [(left + 1, 36), (left + 7, 36),
                       (left + 6, 66), (left + 1, 66)])
        pygame.draw.rect(surface, (35, 40, 48), (left * 2, 132, 16, 10))
        pygame.draw.rect(surface, (157, 110, 69), (left * 2 + 4, 136, 8, 4))
    polygon(outline, [(30, 56), (50, 56), (61, 70), (48, 67),
                      (40, 63), (32, 67), (19, 70)])
    polygon(white, [(31, 58), (49, 58), (57, 67), (40, 61), (23, 67)])
    # Long pointed nose and raised blue glass canopy.
    polygon(outline, [(40, 4), (44, 14), (47, 35), (45, 58),
                      (40, 66), (35, 58), (33, 35), (36, 14)])
    polygon(white, [(40, 7), (43, 19), (45, 36), (43, 56),
                    (40, 61), (37, 56), (35, 36), (37, 19)])
    polygon((244, 248, 250), [(40, 8), (40, 56), (37, 51), (36, 35)])
    pygame.draw.ellipse(surface, outline, (71, 39, 18, 37))
    pygame.draw.ellipse(surface, (28, 119, 169), (74, 42, 12, 30))
    pygame.draw.line(surface, (164, 231, 247), (77, 47), (77, 63), 2)
    # Paired outward-canted vertical stabilizers.
    polygon(blue, [(29, 54), (33, 58), (32, 67), (26, 71)])
    polygon(blue, [(51, 54), (47, 58), (48, 67), (54, 71)])
    return pygame.transform.smoothscale(surface, (80, 80))


playerImg = create_player_aircraft()
player_mask = pygame.mask.from_surface(playerImg)
playerX = (screen.get_width() - playerImg.get_width()) / 2
playerY = screen.get_height() - playerImg.get_height() - 20


def create_enemy_aircraft():
    # Draw at double resolution for smooth edges; the nose points upward.
    surface = pygame.Surface((192, 192), pygame.SRCALPHA)

    def polygon(color, points):
        pygame.draw.polygon(surface, color, [(x * 2, y * 2) for x, y in points])

    outline = (43, 51, 57)
    metal = (128, 141, 147)
    light = (177, 188, 192)
    # Swept wings and horizontal tail planes.
    polygon(outline, [(45, 32), (51, 32), (84, 61), (84, 67),
                      (52, 57), (44, 57), (12, 67), (12, 61)])
    polygon(metal, [(45, 35), (51, 35), (81, 61), (81, 63),
                    (51, 54), (45, 54), (15, 63), (15, 61)])
    polygon(outline, [(44, 66), (52, 66), (65, 79), (65, 83),
                      (48, 78), (31, 83), (31, 79)])
    polygon(metal, [(45, 68), (51, 68), (62, 79), (48, 75), (34, 79)])
    # Tapered fuselage, intake shoulders and engine exhaust.
    polygon(outline, [(48, 10), (52, 20), (56, 43), (54, 68),
                      (52, 81), (44, 81), (42, 68), (40, 43), (44, 20)])
    polygon(metal, [(48, 13), (51, 25), (53, 44), (51, 76),
                    (45, 76), (43, 44), (45, 25)])
    polygon(light, [(48, 14), (48, 73), (45, 68), (44, 43), (46, 24)])
    polygon((47, 59, 66), [(41, 40), (44, 43), (43, 55), (40, 51)])
    polygon((47, 59, 66), [(55, 40), (52, 43), (53, 55), (56, 51)])
    pygame.draw.rect(surface, (38, 42, 46), (90, 152, 12, 12))
    pygame.draw.rect(surface, (110, 85, 64), (93, 155, 6, 7))
    # Glass canopy and narrow dorsal tail fin.
    pygame.draw.ellipse(surface, outline, (87, 48, 18, 36))
    pygame.draw.ellipse(surface, (47, 98, 123), (90, 51, 12, 28))
    pygame.draw.line(surface, (166, 210, 223), (93, 55), (93, 70), 2)
    polygon((73, 85, 94), [(48, 61), (51, 75), (48, 79), (47, 72)])
    return pygame.transform.smoothscale(surface, (96, 96))


enemy_aircraft = create_enemy_aircraft()


def create_strong_enemy_aircraft():
    # A red, broad-winged interceptor with four visible gun pods.
    surface = pygame.Surface((192, 192), pygame.SRCALPHA)
    pygame.draw.polygon(surface, (58, 19, 30),
                        [(96, 8), (118, 66), (180, 120), (180, 144),
                         (116, 124), (120, 174), (96, 158), (72, 174),
                         (76, 124), (12, 144), (12, 120), (74, 66)])
    pygame.draw.polygon(surface, (202, 53, 65),
                        [(96, 18), (110, 72), (170, 126), (170, 132),
                         (108, 112), (110, 160), (96, 148), (82, 160),
                         (84, 112), (22, 132), (22, 126), (82, 72)])
    pygame.draw.polygon(surface, (255, 158, 74),
                        [(96, 22), (102, 76), (96, 136), (90, 76)])
    pygame.draw.ellipse(surface, (33, 35, 56), (84, 54, 24, 42))
    pygame.draw.ellipse(surface, (255, 208, 100), (89, 59, 14, 28))
    for x in (44, 68, 124, 148):
        pygame.draw.rect(surface, (63, 66, 78), (x - 5, 88, 10, 42), border_radius=3)
        pygame.draw.rect(surface, (255, 187, 87), (x - 3, 88, 6, 10))
    return pygame.transform.smoothscale(surface, (96, 96)).convert_alpha()


strong_enemy_aircraft = create_strong_enemy_aircraft()


class Enemy:
    aircraft = enemy_aircraft
    max_hp = ENEMY_MAX_HP
    speed_range = (2, 4)

    def __init__(self):
        # A fixed canvas keeps movement boundaries stable while turning.
        self.img = pygame.Surface((104, 104), pygame.SRCALPHA)
        self.reset()

    def reset(self):
        self.hp = round((self.max_hp + (current_level - 1) * 4) * (3 if difficulty == "hard" else 1) * late_level_scale(1.0))
        self.x = random.randint(0, screen.get_width() - self.img.get_width())
        self.y = -self.img.get_height()
        # Start downward so the plane can enter before bouncing off the top.
        angle = random.uniform(math.radians(25), math.radians(155))
        speed = random.uniform(*self.speed_range) * (1 + (current_level - 1) * 0.08) * (1.7 if difficulty == "hard" else 1) * late_level_scale(0.3)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.entered_screen = False
        self.next_shot_at = game_ticks() + enemy_attack_delay(random.randint(1500, 3000))
        self.update_image()

    def shoot(self):
        now = game_ticks()
        if self.entered_screen and now >= self.next_shot_at:
            origin = enemy_center(self)
            target = pygame.Vector2(playerX + playerImg.get_width() / 2,
                                    playerY + playerImg.get_height() / 2)
            direction = target - origin
            angle = math.degrees(math.atan2(direction.x, -direction.y))
            enemy_bullets.append(EnemyBullet(origin.x, origin.y, angle))
            self.next_shot_at = now + enemy_attack_delay(random.randint(1500, 3000))

    def update_image(self):
        angle = math.degrees(math.atan2(-self.vx, -self.vy))
        if getattr(self, "image_angle", None) == angle:
            return
        self.image_angle = angle
        aircraft = pygame.transform.rotozoom(self.aircraft, angle, 1)
        self.img.fill((0, 0, 0, 0))
        self.img.blit(aircraft, aircraft.get_rect(center=(52, 52)))
        self.mask = pygame.mask.from_surface(self.img)

    def move(self):
        self.x += self.vx
        self.y += self.vy
        max_x = screen.get_width() - self.img.get_width()
        max_y = screen.get_height() - self.img.get_height()
        if self.x <= 0:
            self.x = 0
            self.vx = abs(self.vx)
        elif self.x >= max_x:
            self.x = max_x
            self.vx = -abs(self.vx)

        if self.y >= 0:
            self.entered_screen = True
        if self.y >= max_y:
            self.y = max_y
            self.vy = -abs(self.vy)
        elif self.entered_screen and self.y <= 0:
            self.y = 0
            self.vy = abs(self.vy)
        self.update_image()


class StrongEnemy(Enemy):
    aircraft = strong_enemy_aircraft
    max_hp = 30
    speed_range = (5, 7)

    def shoot(self):
        now = game_ticks()
        if not self.entered_screen or now < self.next_shot_at:
            return
        forward = pygame.Vector2(self.vx, self.vy).normalize()
        sideways = pygame.Vector2(-forward.y, forward.x)
        origin = enemy_center(self) + forward * 38
        angle = math.degrees(math.atan2(forward.x, -forward.y))
        for offset in (-24, -8, 8, 24):
            muzzle = origin + sideways * offset
            enemy_bullets.append(EnemyBullet(muzzle.x, muzzle.y, angle))
        self.next_shot_at = now + enemy_attack_delay(1500)


class Boss:
    max_hp = BOSS_MAX_HP

    def __init__(self):
        self.img = pygame.transform.smoothscale(strong_enemy_aircraft, (480, 320))
        self.mask = pygame.mask.from_surface(self.img)
        self.x = (screen.get_width() - self.img.get_width()) / 2
        self.y = 155
        self.max_hp = round((BOSS_MAX_HP + (current_level // 5 - 1) * 500) * (3 if difficulty == "hard" else 1) * late_level_scale(1.0))
        self.hp = self.max_hp
        self.next_release_at = game_ticks() + enemy_attack_delay(1800)

    def move(self):
        pass

    def shoot(self):
        now = game_ticks()
        if now < self.next_release_at:
            return
        for offset, enemy_type in ((-145, Enemy), (0, StrongEnemy), (145, Enemy)):
            enemy = enemy_type()
            enemy.x = self.x + self.img.get_width() / 2 + offset - enemy.img.get_width() / 2
            enemy.y = self.y + self.img.get_height() - 30
            enemy.vx = offset / 40 * (1.7 if difficulty == "hard" else 1) * late_level_scale(0.3)
            enemy.vy = 5 * (1.7 if difficulty == "hard" else 1) * late_level_scale(0.3)
            enemy.entered_screen = True
            enemy.update_image()
            enemies.append(enemy)
        self.next_release_at = now + enemy_attack_delay(1800)


enemies = [Enemy()]


def configure_spawning():
    final = is_boss_level()
    pygame.time.set_timer(enemy_spawn_event, 0 if final else enemy_attack_delay(max(180, 500 - (current_level - 1) * 35)))
    pygame.time.set_timer(strong_enemy_spawn_event, 0 if final else enemy_attack_delay(max(650, 2000 - (current_level - 1) * 150)))
    pygame.event.clear(enemy_spawn_event)
    pygame.event.clear(strong_enemy_spawn_event)


def capture_run():
    global saved_run
    if on_main_screen or game_over or reward_claimed:
        return
    now = game_ticks()
    def pack(obj):
        values = {k: v for k, v in vars(obj).items()
                  if type(v) in (int, float, bool, str) or (k == "color" and isinstance(v, tuple))}
        for timer in ("next_shot_at", "next_release_at"):
            if timer in values:
                values[timer] -= now
        return {"kind": type(obj).__name__, "values": values}
    saved_run = {"level": current_level, "mode": "endless" if endless_mode else difficulty,
                 "score": score, "level_start_score": level_start_score,
                 "hp": player_hp, "x": playerX, "y": playerY,
                 "boosts": run_boosts.copy(), "choosing": choosing_boost,
                 "homing": max(0, homing_ready_at - now),
                 "burst": max(0, burst_ready_at - now),
                 "enemies": [pack(e) for e in enemies],
                 "bullets": [pack(b) for b in bullets],
                 "enemy_bullets": [pack(b) for b in enemy_bullets]}
    save_progress()


def resume_run():
    global score, level_start_score, player_hp, playerX, playerY
    global homing_ready_at, burst_ready_at
    if not saved_run:
        return
    state = saved_run
    try:
        level, mode = state["level"], state["mode"]
        if type(level) is not int or level < 1 or mode not in ("easy", "hard", "endless"):
            return
        if mode != "endless" and level > TOTAL_LEVELS:
            return
        restart_game(level, mode)
        run_boosts.update(state["boosts"])
        score, level_start_score = state["score"], state["level_start_score"]
        player_hp, playerX, playerY = state["hp"], state["x"], state["y"]
        now = game_ticks()
        homing_ready_at, burst_ready_at = now + state["homing"], now + state["burst"]
        kinds = {c.__name__: c for c in (Enemy, StrongEnemy, Boss, Bullet, EnemyBullet)}
        for field, destination in (("enemies", enemies), ("bullets", bullets),
                                   ("enemy_bullets", enemy_bullets)):
            destination.clear()
            for item in state[field]:
                cls = kinds[item["kind"]]
                obj = cls() if field == "enemies" else cls(0, 0, 0)
                values = item["values"].copy()
                for timer in ("next_shot_at", "next_release_at"):
                    if timer in values:
                        values[timer] += now
                if "color" in values:
                    values["color"] = tuple(values["color"])
                obj.__dict__.update(values)
                if not isinstance(obj, Boss):
                    obj.update_image()
                destination.append(obj)
        if state["choosing"]:
            begin_boost_selection()
    except (KeyError, TypeError, ValueError):
        return_to_main_screen()


def return_to_main_screen():
    global on_main_screen, current_level, level_page, choosing_boost, paused_duration
    capture_run()
    if choosing_boost:
        paused_duration += pygame.time.get_ticks() - pause_started_at
        choosing_boost = False
    held_fire_keys.clear()
    on_main_screen = True
    current_frontier = min(TOTAL_LEVELS, max(completed_levels, default=0) + 1)
    current_level = current_frontier
    level_page = (current_level - 1) // LEVELS_PER_PAGE
    pygame.time.set_timer(enemy_spawn_event, 0)
    pygame.time.set_timer(strong_enemy_spawn_event, 0)
    pygame.event.clear(enemy_spawn_event)
    pygame.event.clear(strong_enemy_spawn_event)


def award_level_reward():
    global coins, reward_claimed, saved_run
    if reward_claimed:
        return
    coins += 1000 + (score if difficulty == "hard" else 0)
    reward_claimed = True
    saved_run = None
    save_progress()


def shop_button(index):
    return pygame.Rect(screen.get_width() // 2 - 330, 330 + index * 100, 660, 72)


def buy_upgrade(name):
    global coins
    if 25 not in completed_levels or name not in upgrades:
        return
    rank = upgrades[name]
    cost = 1000 * (rank + 1)
    if rank >= 10 or coins < cost:
        return
    coins -= cost
    upgrades[name] += 1
    save_progress()


def show_shop():
    overlay = overlay_surface((5, 12, 24, 245))
    screen.blit(overlay, (0, 0))
    draw_ui_text("飞机增幅商店", font, (255, 215, 90),
                 (screen.get_width() // 2, 230), centered=True)
    draw_coin_amount(coins, (screen.get_width() // 2, 285), centered=True)
    for index, (name, label) in enumerate((("health", "生命 +40"),
                                          ("damage", "伤害 +1"), ("speed", "移速 +0.5"))):
        rank = upgrades[name]
        price = "" if rank < 10 else "已满级"
        draw_button(shop_button(index), f"{label}  {rank}/10  {price}" if rank >= 10 else "",
                    GREEN if rank < 10 and coins >= 1000 * (rank + 1) else GRAY)
        if rank < 10:
            rect = shop_button(index)
            draw_ui_text(f"{label}  {rank}/10", key_font, (238, 246, 255),
                         (rect.x + 24, rect.centery - key_font.get_height() // 2))
            draw_coin_amount(1000 * (rank + 1), (rect.right - 115, rect.centery),
                             centered=True)
    draw_ui_text("永久生效 · 每次购买提升一级 · 最高十级", label_font,
                 (190, 208, 226), (screen.get_width() // 2, 660), centered=True)
    draw_button(shop_button(4), "返回")


def begin_boost_selection():
    global choosing_boost, pause_started_at
    if choosing_boost:
        return
    choosing_boost = True
    pause_started_at = pygame.time.get_ticks()
    held_fire_keys.clear()
    pygame.time.set_timer(enemy_spawn_event, 0)
    pygame.time.set_timer(strong_enemy_spawn_event, 0)
    pygame.event.clear(enemy_spawn_event)
    pygame.event.clear(strong_enemy_spawn_event)


def choose_run_boost(name):
    global choosing_boost, paused_duration, current_level, level_start_score, player_hp
    if not choosing_boost or name not in run_boosts:
        return
    run_boosts[name] += 1
    if name == "health":
        player_hp += 40
    paused_duration += pygame.time.get_ticks() - pause_started_at
    choosing_boost = False
    current_level += 1
    level_start_score = score
    enemies.clear()
    bullets.clear()
    enemy_bullets.clear()
    explosions.clear()
    enemies.append(Enemy())
    configure_spawning()


def show_run_boosts():
    overlay = overlay_surface((5, 12, 24, 240))
    screen.blit(overlay, (0, 0))
    draw_ui_text(f"阶段 {current_level} 完成 · 选择增幅", font, GREEN,
                 (screen.get_width() // 2, 230), centered=True)
    for index, (name, label) in enumerate((("health", "生命 +40（同时恢复40）"),
                                          ("damage", "子弹伤害 +1"), ("speed", "移速 +0.5"))):
        draw_button(shop_button(index), f"{label}  已选 {run_boosts[name]} 次", GREEN)
    draw_ui_text("本局生效 · 可无限叠加", key_font, (238, 246, 255),
                 (screen.get_width() // 2, 680), centered=True)


def update_level():
    global current_level
    if game_over or is_boss_level():
        return
    if score - level_start_score >= level_target():
        if endless_mode:
            begin_boost_selection()
            return
        (hard_completed_levels if difficulty == "hard" else completed_levels).add(current_level)
        award_level_reward()
        current_level = min(TOTAL_LEVELS, max(completed_levels) + 1)
        return_to_main_screen()


def level_button(level):
    column = (level - 1) % 5
    row = ((level - 1) % LEVELS_PER_PAGE) // 5
    return pygame.Rect(screen.get_width() // 2 - 590 + column * 240,
                       300 + row * 150, 220, 130)


def visible_levels():
    start = level_page * LEVELS_PER_PAGE + 1
    return range(start, min(TOTAL_LEVELS + 1, start + LEVELS_PER_PAGE))


def page_button(right=False):
    return pygame.Rect(screen.get_width() // 2 + (170 if right else -350), 980, 180, 60)


def difficulty_button(index):
    return pygame.Rect(screen.get_width() // 2 - 230, 410 + index * 100, 460, 72)


def show_difficulty_selection():
    overlay = overlay_surface((5, 12, 24, 240))
    screen.blit(overlay, (0, 0))
    draw_ui_text(f"关卡 {selected_level} · 选择难度", font, (238, 246, 255),
                 (screen.get_width() // 2, 320), centered=True)
    draw_button(difficulty_button(0), "简单模式", GREEN)
    unlocked = selected_level in completed_levels
    draw_button(difficulty_button(1), "困难模式" if unlocked else "困难模式    未解锁",
                GREEN if selected_level in hard_completed_levels else RED)
    if not unlocked:
        rect = difficulty_button(1)
        lock = pygame.Rect(rect.x + 20, rect.y + 32, 22, 20)
        pygame.draw.rect(screen, RED, lock, border_radius=3)
        pygame.draw.arc(screen, RED, (lock.x + 3, lock.y - 13, 16, 24), 0, math.pi, 3)
        draw_ui_text("通关本关简单模式后解锁", label_font, GRAY,
                     (screen.get_width() // 2, 735), centered=True)
    draw_button(difficulty_button(2), "返回")


def level_color(level):
    if level in completed_levels:
        return GREEN
    return BLUE if level == current_level else GRAY


def show_main_screen():
    overlay = overlay_surface((5, 12, 24, 220))
    screen.blit(overlay, (0, 0))
    draw_ui_text("关卡选择", death_font, (238, 246, 255),
                 (screen.get_width() // 2, 175), centered=True)
    draw_ui_text("请选择已通关或正在挑战的关卡", label_font,
                 (170, 191, 211), (screen.get_width() // 2, 255), centered=True)
    draw_button(settings_button, "设置")
    draw_button(pygame.Rect(28, 110, 300, 58), "商店" if 25 in completed_levels else "商店 · 25关解锁", GREEN if 25 in completed_levels else GRAY)
    draw_coin_amount(coins, (28, 180))
    draw_button(pygame.Rect(28, 240, 300, 58), "无尽模式", PURPLE)
    for level in visible_levels():
        rect = level_button(level)
        color = level_color(level)
        pygame.draw.rect(screen, (20, 32, 49), rect, border_radius=14)
        pygame.draw.rect(screen, color, rect, width=3, border_radius=14)
        draw_ui_text(f"{level:02d}", death_font, color,
                     (rect.centerx, rect.y + 57), centered=True)
        status = "已通关" if level in completed_levels else (
            "正在挑战" if level == current_level else "未解锁")
        draw_ui_text("首领 / " + status if is_boss_level(level) else status,
                     label_font, color, (rect.centerx, rect.bottom - 27), centered=True)
    draw_button(page_button(), "上一页", BLUE if level_page > 0 else GRAY)
    draw_button(page_button(True), "下一页",
                BLUE if (level_page + 1) * LEVELS_PER_PAGE < TOTAL_LEVELS else GRAY)
    draw_ui_text(f"{level_page + 1} / {math.ceil(TOTAL_LEVELS / LEVELS_PER_PAGE)}",
                 key_font, (238, 246, 255), (screen.get_width() // 2, 1010), centered=True)
    for index, (text, color) in enumerate((("已通关", GREEN), ("正在挑战", BLUE),
                                          ("未通关", GRAY))):
        draw_ui_text(text, key_font, color,
                     (screen.get_width() // 2 - 260 + index * 260, 930), centered=True)


def damage_enemy(enemy, damage):
    global score, game_over, game_won
    damage += (upgrades["damage"] + run_boosts["damage"])
    play_sound("hit")
    enemy.hp = max(0, enemy.hp - damage)
    if enemy.hp > 0:
        return
    play_sound("explosion")
    enemies.remove(enemy)
    score += 1
    if isinstance(enemy, Boss):
        (hard_completed_levels if difficulty == "hard" else completed_levels).add(current_level)
        award_level_reward()
        game_won = current_level == TOTAL_LEVELS
        game_over = game_won
        if not game_won:
            return_to_main_screen()
        pygame.time.set_timer(enemy_spawn_event, 0)
        pygame.time.set_timer(strong_enemy_spawn_event, 0)
        enemy_bullets.clear()
        explosions.append(Explosion(enemy_center(enemy)))


def visible_enemies():
    return [e for e in enemies
            if screen.get_rect().colliderect(e.img.get_rect(topleft=(e.x, e.y)))]


def enemy_center(enemy):
    return pygame.Vector2(enemy.x + enemy.img.get_width() / 2,
                          enemy.y + enemy.img.get_height() / 2)


@lru_cache(maxsize=1024)
def bullet_art(homing, color, angle):
    base = pygame.Surface((8, 22) if homing else (6, 18), pygame.SRCALPHA)
    pygame.draw.rect(base, color, base.get_rect(), border_radius=3)
    image = pygame.transform.rotate(base, angle).convert_alpha()
    return image, pygame.mask.from_surface(image)


class Bullet:
    def __init__(self, x, y, angle=0, homing=False, target=None, damage=None, color=None,
                 splitting=False, homing_fragment=False):
        self.homing_fragment = homing_fragment
        self.splitting = splitting
        self.homing = homing
        self.damage = damage if damage is not None else (5 if homing else 1)
        self.target = target
        self.speed = 7 if homing else 8
        self.frames_left = 360
        self.color = color if color is not None else (CYAN if homing else BLUE)
        self.x = x
        self.y = y
        radians = math.radians(angle)
        self.vx = math.sin(radians) * self.speed
        self.vy = -math.cos(radians) * self.speed
        self.update_image()

    def update_image(self):
        angle = math.degrees(math.atan2(-self.vx, -self.vy))
        angle = round(angle / 3) * 3 % 360
        self.img, self.mask = bullet_art(self.homing, self.color, angle)

    def move(self, candidates=None, active_targets=None):
        if self.homing:
            if candidates is None:
                candidates = visible_enemies()
            if active_targets is None:
                active_targets = set(candidates)
            if self.target not in active_targets:
                position = pygame.Vector2(self.x, self.y)
                self.target = min((enemy for enemy in candidates if enemy in active_targets),
                                  key=lambda e: position.distance_squared_to(enemy_center(e)),
                                  default=None)
            if self.target is not None:
                direction = enemy_center(self.target) - pygame.Vector2(self.x, self.y)
                if direction.length_squared() > 0:
                    velocity = direction.normalize() * self.speed
                    self.vx, self.vy = velocity.x, velocity.y
                    self.update_image()
        self.x += self.vx
        self.y += self.vy
        self.frames_left -= 1

    def rect(self):
        return self.img.get_rect(center=(round(self.x), round(self.y)))

    def hit(self, candidates=None, active_targets=None):
        global score
        bullet_rect = self.rect()
        for e in enemies if candidates is None else candidates:
            if active_targets is not None and e not in active_targets:
                continue
            enemy_rect = e.img.get_rect(topleft=(e.x, e.y))
            offset = (bullet_rect.x - enemy_rect.x, bullet_rect.y - enemy_rect.y)
            contact = e.mask.overlap(self.mask, offset) if bullet_rect.colliderect(enemy_rect) else None
            if contact is not None:
                if self.splitting:
                    position = (enemy_rect.x + contact[0], enemy_rect.y + contact[1])
                    self.explode(position)
                    if active_targets is not None:
                        active_targets.intersection_update(enemies)
                    return True
                damage_enemy(e, self.damage)
                if self.homing:
                    position = (enemy_rect.x + contact[0], enemy_rect.y + contact[1])
                    self.homing_explosion(position)
                if active_targets is not None and e not in enemies:
                    active_targets.discard(e)
                return True
        return False

    def homing_explosion(self, position):
        explosions.append(Explosion(position))
        play_sound("explosion")
        if self.homing_fragment:
            return
        targets = sorted(visible_enemies(), key=lambda e:
                         enemy_center(e).distance_squared_to(pygame.Vector2(position)))
        for index, angle in enumerate((0, 120, 240)):
            direction = pygame.Vector2(0, -1).rotate(angle)
            spawn = pygame.Vector2(position) + direction * 16
            target = targets[index % len(targets)] if targets else None
            bullets.append(Bullet(spawn.x, spawn.y, angle=angle, homing=True,
                                  target=target, damage=3, color=self.color,
                                  homing_fragment=True))

    def explode(self, position):
        global score
        area = pygame.Rect(0, 0, 10, 10)
        area.center = position
        explosions.append(Explosion(position))
        area_mask = pygame.mask.Mask(area.size, fill=True)
        for enemy in enemies[:]:
            enemy_rect = enemy.img.get_rect(topleft=(enemy.x, enemy.y))
            if not area.colliderect(enemy_rect):
                continue
            if enemy.mask.overlap(area_mask, (area.x - enemy_rect.x, area.y - enemy_rect.y)):
                damage_enemy(enemy, self.damage if isinstance(enemy, Boss) else enemy.hp)
        for bullet in enemy_bullets[:]:
            if area.colliderect(bullet.rect()):
                enemy_bullets.remove(bullet)
        for angle in range(0, 360, 72):
            bullets.append(Bullet(*position, angle=angle))


class EnemyBullet(Bullet):
    def __init__(self, x, y, angle):
        super().__init__(x, y, angle, color=RED)
        self.vx *= 0.75 * (1.5 if difficulty == "hard" else 1) * late_level_scale(0.25)
        self.vy *= 0.75 * (1.5 if difficulty == "hard" else 1) * late_level_scale(0.25)
        self.update_image()

    def hit(self):
        player_rect = playerImg.get_rect(topleft=(round(playerX), round(playerY)))
        rect = self.rect()
        offset = (rect.x - player_rect.x, rect.y - player_rect.y)
        if rect.colliderect(player_rect) and player_mask.overlap(self.mask, offset):
            damage_player(1)
            return True
        return False


bullets = []
enemy_bullets = []


def damage_player(damage):
    global player_hp, game_over, saved_run
    play_sound("hit")
    player_hp = max(0, player_hp - damage * (3 if difficulty == "hard" else 1))
    if player_hp == 0:
        saved_run = None
        save_progress()
        game_over = True
        pygame.time.set_timer(enemy_spawn_event, 0)
        pygame.time.set_timer(strong_enemy_spawn_event, 0)


class Explosion:
    def __init__(self, position):
        self.position = pygame.Vector2(position)
        self.started_at = game_ticks()
        self.duration = 550
        self.surface = pygame.Surface((200, 200), pygame.SRCALPHA).convert_alpha()
        self.sparks = [
            (pygame.Vector2(1, 0).rotate(random.uniform(0, 360)),
             random.uniform(35, 80), random.randint(2, 5))
            for _ in range(20)
        ]

    def draw(self):
        if not effects_enabled:
            return False
        progress = (game_ticks() - self.started_at) / self.duration
        if progress >= 1:
            return False
        surface = self.surface
        surface.fill((0, 0, 0, 0))
        alpha = round(255 * (1 - progress))
        radius = max(1, round(8 + 42 * progress))
        pygame.draw.circle(surface, (255, 85, 25, alpha), (100, 100), radius)
        pygame.draw.circle(surface, (255, 193, 55, alpha), (100, 100),
                           max(1, round(radius * 0.7)))
        pygame.draw.circle(surface, (255, 247, 205, alpha), (100, 100),
                           max(1, round(radius * 0.35)))
        for direction, distance, size in self.sparks:
            point = pygame.Vector2(100, 100) + direction * distance * progress
            pygame.draw.circle(surface, (255, 184, 55, alpha),
                               (round(point.x), round(point.y)), size)
        screen.blit(surface, surface.get_rect(center=self.position))
        return True


def check_aircraft_collisions():
    if game_over:
        return
    player_rect = playerImg.get_rect(topleft=(round(playerX), round(playerY)))
    for enemy in enemies[:]:
        enemy_rect = enemy.img.get_rect(topleft=(enemy.x, enemy.y))
        if not player_rect.colliderect(enemy_rect):
            continue
        offset = (enemy_rect.x - player_rect.x, enemy_rect.y - player_rect.y)
        contact = player_mask.overlap(enemy.mask, offset)
        if contact is not None:
            explosions.append(Explosion((player_rect.x + contact[0],
                                         player_rect.y + contact[1])))
            if not isinstance(enemy, Boss):
                enemies.remove(enemy)
            damage_player(5)
            if game_over:
                break


def show_explosions():
    for explosion in explosions[:]:
        if not explosion.draw():
            explosions.remove(explosion)


def fire_bullets(bullet_type):
    global homing_ready_at, burst_ready_at
    if bullet_type == "burst" and not is_boss_level():
        return
    center_x = playerX + playerImg.get_width() / 2
    muzzle_y = playerY
    if bullet_type in ("spread", "split"):
        play_sound("shoot")
    if bullet_type == "spread":
        for angle in (-24, -8, 8, 24):
            bullets.append(Bullet(center_x, muzzle_y, angle))
    elif bullet_type == "split":
        for angle in (-20, 0, 20):
            bullets.append(Bullet(center_x, muzzle_y, angle, splitting=True))
    elif bullet_type in ("homing", "burst"):
        now = game_ticks()
        burst = bullet_type == "burst"
        if now < (burst_ready_at if burst else homing_ready_at):
            return
        if burst:
            burst_ready_at = now + BURST_COOLDOWN_MS
        else:
            homing_ready_at = now + HOMING_COOLDOWN_MS
        play_sound("shoot")
        position = pygame.Vector2(center_x, muzzle_y)
        targets = sorted(visible_enemies(),
                         key=lambda e: position.distance_squared_to(enemy_center(e)))
        offsets = [((i % 20) - 9.5) * 4 for i in range(100)] if burst else (-16, 0, 16)
        for i, offset in enumerate(offsets):
            target = targets[i % len(targets)] if targets else None
            bullets.append(Bullet(center_x + offset, muzzle_y + (i // 20) * 6 if burst else muzzle_y,
                                  homing=True, target=target,
                                  damage=5 if burst else None,
                                  color=PURPLE if burst else None))


def shou_bullet():
    # Build a broad phase once per frame, then keep pixel masks for precise hits.
    cell_size = 128
    grid = {}
    active_targets = set(enemies)
    targets = visible_enemies()
    for enemy in enemies:
        rect = enemy.img.get_rect(topleft=(enemy.x, enemy.y))
        for cx in range(rect.left // cell_size, (rect.right - 1) // cell_size + 1):
            for cy in range(rect.top // cell_size, (rect.bottom - 1) // cell_size + 1):
                grid.setdefault((cx, cy), []).append(enemy)
    pending = bullets[:]
    bullets.clear()
    draws = []
    for bullet in pending:
        bullet.move(targets, active_targets)
        rect = bullet.rect()
        if bullet.frames_left <= 0 or not screen.get_rect().colliderect(rect):
            continue
        nearby = []
        seen = set()
        for cx in range(rect.left // cell_size, (rect.right - 1) // cell_size + 1):
            for cy in range(rect.top // cell_size, (rect.bottom - 1) // cell_size + 1):
                for enemy in grid.get((cx, cy), ()):
                    if enemy not in seen:
                        seen.add(enemy)
                        nearby.append(enemy)
        if bullet.hit(nearby, active_targets):
            continue
        bullets.append(bullet)
        draws.append((bullet.img, rect))
    screen.blits(draws, doreturn=False)



def shou_enemy():
    draws = []
    for e in enemies[:]:
        e.move()
        e.shoot()
        draws.append((e.img, (e.x, e.y)))
    screen.blits(draws, doreturn=False)


def show_enemy_bullets():
    for bullet in enemy_bullets[:]:
        bullet.move()
        rect = bullet.rect()
        if bullet.hit() or bullet.frames_left <= 0 or not screen.get_rect().colliderect(rect):
            enemy_bullets.remove(bullet)
        else:
            screen.blit(bullet.img, rect)
        if game_over:
            break


def restart_game(level=1, mode="easy"):
    global difficulty, selected_level, reward_claimed, endless_mode, choosing_boost
    endless_mode = mode == "endless"
    choosing_boost = False
    for name in run_boosts:
        run_boosts[name] = 0
    if mode == "hard" and level not in completed_levels:
        return
    reward_claimed = False
    difficulty = mode
    selected_level = None
    global playerX, playerY, player_hp, score, game_over, homing_ready_at, burst_ready_at
    global current_level, level_start_score, game_won
    global on_main_screen
    held_fire_keys.clear()
    current_level = level
    on_main_screen = False
    level_start_score = 0
    game_won = False
    playerX = (screen.get_width() - playerImg.get_width()) / 2
    playerY = screen.get_height() - playerImg.get_height() - 20
    player_hp = PLAYER_MAX_HP + (upgrades["health"] + run_boosts["health"]) * 40
    score = 0
    game_over = False
    homing_ready_at = 0
    burst_ready_at = 0
    bullets.clear()
    enemy_bullets.clear()
    explosions.clear()
    enemies.clear()
    enemies.append(Boss() if is_boss_level() else Enemy())
    pygame.event.clear(enemy_spawn_event)
    pygame.event.clear(strong_enemy_spawn_event)
    configure_spawning()


def show_game_over():
    overlay = overlay_surface((0, 0, 0, 185))
    screen.blit(overlay, (0, 0))
    draw_ui_text("游戏胜利！" if game_won else "挑战失败！", death_font, (241, 246, 255),
                 screen.get_rect().center, centered=True)
    for rect, label, color in ((restart_button, "关卡选择", GREEN),
                                (close_button, "退出游戏", RED)):
        pygame.draw.rect(screen, (24, 29, 36), rect, border_radius=10)
        pygame.draw.rect(screen, color, rect, width=2, border_radius=10)
        draw_ui_text(label, button_font, color, rect.center, centered=True)


def toggle_fullscreen():
    global display_surface, fullscreen
    target = not fullscreen
    flags = pygame.SCALED | (pygame.FULLSCREEN if target else 0)
    try:
        display_surface = pygame.display.set_mode((1920, 1080), flags)
        fullscreen = target
    except pygame.error as error:
        print(f"全屏切换失败：{error}")


def show_resume_prompt():
    screen.blit(overlay_surface((5, 12, 24, 245)), (0, 0))
    stage = saved_run.get("level", 1) if saved_run else 1
    draw_ui_text(f"无尽挑战 · 阶段 {stage}", font, (238, 246, 255),
                 (screen.get_width() // 2, 300), centered=True)
    draw_ui_text("发现上次的挑战进度", key_font, (190, 208, 226),
                 (screen.get_width() // 2, 355), centered=True)
    draw_button(difficulty_button(0), "继续游戏", GREEN)
    draw_button(difficulty_button(1), "重新开始", RED)


def handle_event(event):
    global running, selected_level, level_page, shop_open, resume_prompt
    if event.type == pygame.QUIT:
        capture_run()
        running = False
    elif event.type == pygame.KEYDOWN and (
            event.key == pygame.K_F11 or
            (event.key == pygame.K_RETURN and getattr(event, "mod", 0) & pygame.KMOD_ALT)):
        held_fire_keys.clear()
        toggle_fullscreen()
    elif event.type == pygame.KEYUP and event.key in fire_keys:
        held_fire_keys.pop(event.key, None)
    elif event.type == pygame.WINDOWFOCUSLOST:
        held_fire_keys.clear()
    elif resume_prompt:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if difficulty_button(0).collidepoint(event.pos):
                resume_prompt = False
                resume_run()
            elif difficulty_button(1).collidepoint(event.pos):
                resume_prompt = False
                restart_game(1, "endless")
                capture_run()
    elif choosing_boost:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return_to_main_screen()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, name in enumerate(run_boosts):
                if shop_button(index).collidepoint(event.pos):
                    choose_run_boost(name)
                    break
    elif shop_open:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            shop_open = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, name in enumerate(upgrades):
                if shop_button(index).collidepoint(event.pos):
                    buy_upgrade(name)
            if shop_button(4).collidepoint(event.pos):
                shop_open = False
    elif settings_open:
        handle_settings_event(event)
    elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        open_settings()
    elif on_main_screen:
        if selected_level is not None:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if difficulty_button(0).collidepoint(event.pos):
                    restart_game(selected_level, "easy")
                elif difficulty_button(1).collidepoint(event.pos):
                    restart_game(selected_level, "hard")
                elif difficulty_button(2).collidepoint(event.pos):
                    selected_level = None
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if pygame.Rect(28, 240, 300, 58).collidepoint(event.pos):
                if saved_run and saved_run.get("mode") == "endless":
                    resume_prompt = True
                else:
                    restart_game(1, "endless")
                return
            if pygame.Rect(28, 110, 300, 58).collidepoint(event.pos):
                if 25 in completed_levels:
                    shop_open = True
                return
            if settings_button.collidepoint(event.pos):
                open_settings()
                return
            if page_button().collidepoint(event.pos):
                level_page = max(0, level_page - 1)
                return
            if page_button(True).collidepoint(event.pos):
                level_page = min((TOTAL_LEVELS - 1) // LEVELS_PER_PAGE, level_page + 1)
                return
            for level in visible_levels():
                if level_button(level).collidepoint(event.pos):
                    if level in completed_levels or level == current_level:
                        selected_level = level
                    break
    elif game_over:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if restart_button.collidepoint(event.pos):
                return_to_main_screen()
            elif close_button.collidepoint(event.pos):
                running = False
    elif event.type == enemy_spawn_event and not is_boss_level():
        enemies.append(Enemy())
    elif event.type == strong_enemy_spawn_event and not is_boss_level():
        enemies.append(StrongEnemy())
    elif event.type == pygame.KEYDOWN and event.key in fire_keys:
        if event.key not in held_fire_keys:
            fire_bullets(fire_keys[event.key])
            held_fire_keys[event.key] = game_ticks() + FIRE_REPEAT_MS


def repeat_fire():
    now = game_ticks()
    for key, ready_at in list(held_fire_keys.items()):
        if now >= ready_at:
            fire_bullets(fire_keys[key])
            held_fire_keys[key] = now + FIRE_REPEAT_MS


def move_player():
    global playerX, playerY
    keys = pygame.key.get_pressed()
    direction = pygame.Vector2(
        int(keys[pygame.K_d]) - int(keys[pygame.K_a]),
        int(keys[pygame.K_s]) - int(keys[pygame.K_w]),
    )
    if direction.length_squared() > 0:
        direction = direction.normalize() * (player_speed + (upgrades["speed"] + run_boosts["speed"]) * 0.5)
        playerX += direction.x
        playerY += direction.y
    playerX = max(0, min(playerX, screen.get_width() - playerImg.get_width()))
    playerY = max(0, min(playerY, screen.get_height() - playerImg.get_height()))


def play_sound(name):
    sound = sound_effects.get(name)
    if sound is not None:
        sound.play()


def update_music():
    global current_music
    track = "background" if on_main_screen else f"battle_{(current_level - 1) % 5 + 1}"
    if track == current_music or not pygame.mixer.get_init():
        return
    try:
        pygame.mixer.music.load(str(Path(__file__).resolve().parent / "assets" / f"{track}.wav"))
        pygame.mixer.music.set_volume(music_volume / 100)
        pygame.mixer.music.play(-1)
        current_music = track
    except (pygame.error, OSError) as error:
        print(f"背景音乐播放失败：{error}")


def start_background_music():
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        for name in ("shoot", "hit", "explosion"):
            sound = pygame.mixer.Sound(str(Path(__file__).resolve().parent / "assets" / f"{name}.wav"))
            sound.set_volume(0.25)
            sound_effects[name] = sound
        update_music()
    except (pygame.error, OSError) as error:
        print(f"音频初始化失败：{error}")


running = True
load_progress()
start_background_music()
return_to_main_screen()
resume_prompt = False
screen.blit(bgImg, (0, 0))


while running:
    update_music()
    for event in pygame.event.get():
        handle_event(event)
    if not running:
        break
    draw_background()
    if not on_main_screen:
        if not game_over and not settings_open and not choosing_boost:
            move_player()
            repeat_fire()
            screen.blit(playerImg, (playerX, playerY))
            shou_enemy()
            shou_bullet()
            if not game_over:
                show_enemy_bullets()
                check_aircraft_collisions()
                update_level()
        else:
            screen.blit(playerImg, (playerX, playerY))
            for e in enemies:
                screen.blit(e.img, (e.x, e.y))
            for bullet in bullets + enemy_bullets:
                screen.blit(bullet.img, bullet.rect())
        show_explosions()
        shou_score()
        show_level_status()
        show_key_indicators()
        if game_over:
            show_game_over()
    if on_main_screen:
        show_main_screen()
    if on_main_screen and selected_level is not None:
        show_difficulty_selection()
    if choosing_boost:
        show_run_boosts()
    if shop_open:
        show_shop()
    if settings_open:
        show_settings()
    if resume_prompt:
        show_resume_prompt()
    show_fps()
    display_surface.blit(screen, (0, 0))
    pygame.display.flip()
    clock.tick(0)

save_progress()
pygame.quit()
