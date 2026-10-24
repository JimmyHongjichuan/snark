import pygame
import random
import math


pygame.init()
screen = pygame.display.set_mode((1920, 1080))
pygame.display.set_caption("无敌飞机✈")
icon = pygame.image.load("ufo.png")
pygame.display.set_icon(icon)
bgImg = pygame.transform.smoothscale(
    pygame.image.load("bg.png").convert(), screen.get_size()
)
player_speed = 5
enemy_spawn_interval = 250
enemy_spawn_event = pygame.USEREVENT + 1
pygame.time.set_timer(enemy_spawn_event, enemy_spawn_interval)
BLUE = (40, 120, 255)
CYAN = (0, 240, 240)
RED = (255, 55, 55)
PLAYER_MAX_HP = 100
ENEMY_MAX_HP = 5
player_hp = PLAYER_MAX_HP
game_over = False
HOMING_COOLDOWN_MS = 3000
homing_ready_at = 0
explosions = []
fire_keys = {
    pygame.K_i: "double",
    pygame.K_o: "spread",
    pygame.K_p: "homing",
}
clock = pygame.time.Clock()

score = 0


def load_ui_font(size, bold=False, title=False):
    # Prefer clean system fonts, with portable fallbacks when unavailable.
    families = ("dincondensed", "bahnschrift", "dejavusans", "arial") if title else (
        "dinalternate", "avenirnext", "segoeui", "dejavusans", "arial"
    )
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


def draw_ui_text(text, ui_font, color, position, centered=False):
    rendered = ui_font.render(text, True, color)
    rect = rendered.get_rect()
    if centered:
        rect.center = position
    else:
        rect.topleft = position
    shadow = ui_font.render(text, True, (5, 12, 22))
    screen.blit(shadow, rect.move(0, 2))
    screen.blit(rendered, rect)
    return rect


def shou_score():
    draw_ui_text("SCORE", label_font, (159, 184, 205), (28, 20))
    draw_ui_text(f"{score:06d}", font, (238, 246, 255), (28, 42))
    draw_ui_text("ARMOR", label_font, (159, 184, 205), (210, 20))
    hp_color = (111, 233, 188) if player_hp > 25 else RED
    draw_ui_text(f"{player_hp} / {PLAYER_MAX_HP}", font, hp_color, (210, 42))


def show_key_indicators():
    keys = (("W", pygame.K_w), ("A", pygame.K_a), ("S", pygame.K_s),
            ("D", pygame.K_d), ("I", pygame.K_i), ("O", pygame.K_o),
            ("P", pygame.K_p))
    pressed = pygame.key.get_pressed()
    remaining = max(0, homing_ready_at - pygame.time.get_ticks())
    for index, (letter, key) in enumerate(keys):
        center = (screen.get_width() - 440 + index * 64, 52)
        color = CYAN if letter == "P" else BLUE if letter in ("I", "O") else (180, 203, 224)
        # Render at double resolution to keep the circles and sector edges smooth.
        icon = pygame.Surface((112, 112), pygame.SRCALPHA)
        pygame.draw.circle(icon, (17, 29, 44, 235), (56, 56), 52)
        if pressed[key] and not game_over:
            pygame.draw.circle(icon, (*color, 90), (56, 56), 50)
        if letter == "P" and remaining:
            fraction = min(1, remaining / HOMING_COOLDOWN_MS)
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
        screen.blit(icon, icon.get_rect(center=center))
        draw_ui_text(letter, key_font, (240, 247, 255), center, centered=True)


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


class Enemy:
    def __init__(self):
        # A fixed canvas keeps movement boundaries stable while turning.
        self.img = pygame.Surface((104, 104), pygame.SRCALPHA)
        self.reset()

    def reset(self):
        self.hp = ENEMY_MAX_HP
        self.x = random.randint(0, screen.get_width() - self.img.get_width())
        self.y = -self.img.get_height()
        # Start downward so the plane can enter before bouncing off the top.
        angle = random.uniform(math.radians(25), math.radians(155))
        speed = random.uniform(2, 4)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.entered_screen = False
        self.next_shot_at = pygame.time.get_ticks() + random.randint(1500, 3000)
        self.update_image()

    def shoot(self):
        now = pygame.time.get_ticks()
        if self.entered_screen and now >= self.next_shot_at:
            origin = enemy_center(self)
            target = pygame.Vector2(playerX + playerImg.get_width() / 2,
                                    playerY + playerImg.get_height() / 2)
            direction = target - origin
            angle = math.degrees(math.atan2(direction.x, -direction.y))
            enemy_bullets.append(EnemyBullet(origin.x, origin.y, angle))
            self.next_shot_at = now + random.randint(1500, 3000)

    def update_image(self):
        angle = math.degrees(math.atan2(-self.vx, -self.vy))
        if getattr(self, "image_angle", None) == angle:
            return
        self.image_angle = angle
        aircraft = pygame.transform.rotozoom(enemy_aircraft, angle, 1)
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


enemies = [Enemy()]


def visible_enemies():
    return [e for e in enemies
            if screen.get_rect().colliderect(e.img.get_rect(topleft=(e.x, e.y)))]


def enemy_center(enemy):
    return pygame.Vector2(enemy.x + enemy.img.get_width() / 2,
                          enemy.y + enemy.img.get_height() / 2)


class Bullet:
    def __init__(self, x, y, angle=0, homing=False, target=None):
        self.homing = homing
        self.damage = 3 if homing else 1
        self.target = target
        self.speed = 7 if homing else 8
        self.frames_left = 360
        self.base_img = pygame.Surface((8, 22) if homing else (6, 18), pygame.SRCALPHA)
        pygame.draw.rect(self.base_img, CYAN if homing else BLUE,
                         self.base_img.get_rect(), border_radius=3)
        self.x = x
        self.y = y
        radians = math.radians(angle)
        self.vx = math.sin(radians) * self.speed
        self.vy = -math.cos(radians) * self.speed
        self.update_image()

    def update_image(self):
        angle = math.degrees(math.atan2(-self.vx, -self.vy))
        self.img = pygame.transform.rotate(self.base_img, angle)
        self.mask = pygame.mask.from_surface(self.img)

    def move(self):
        if self.homing:
            candidates = visible_enemies()
            if self.target not in candidates:
                position = pygame.Vector2(self.x, self.y)
                self.target = min(candidates,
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

    def hit(self):
        global score
        for e in enemies:
            enemy_rect = e.img.get_rect(topleft=(e.x, e.y))
            bullet_rect = self.rect()
            offset = (bullet_rect.x - enemy_rect.x, bullet_rect.y - enemy_rect.y)
            if bullet_rect.colliderect(enemy_rect) and e.mask.overlap(self.mask, offset):
                e.hp = max(0, e.hp - self.damage)
                if e.hp == 0:
                    enemies.remove(e)
                    score += 1
                return True
        return False


class EnemyBullet(Bullet):
    def __init__(self, x, y, angle):
        super().__init__(x, y, angle)
        self.vx *= 0.75
        self.vy *= 0.75
        self.base_img.fill((0, 0, 0, 0))
        pygame.draw.rect(self.base_img, RED, self.base_img.get_rect(), border_radius=3)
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
    global player_hp, game_over
    player_hp = max(0, player_hp - damage)
    if player_hp == 0:
        game_over = True
        pygame.time.set_timer(enemy_spawn_event, 0)


class Explosion:
    def __init__(self, position):
        self.position = pygame.Vector2(position)
        self.started_at = pygame.time.get_ticks()
        self.duration = 550
        self.sparks = [
            (pygame.Vector2(1, 0).rotate(random.uniform(0, 360)),
             random.uniform(35, 80), random.randint(2, 5))
            for _ in range(20)
        ]

    def draw(self):
        progress = (pygame.time.get_ticks() - self.started_at) / self.duration
        if progress >= 1:
            return False
        surface = pygame.Surface((200, 200), pygame.SRCALPHA)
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
            enemies.remove(enemy)
            damage_player(5)
            if game_over:
                break


def show_explosions():
    for explosion in explosions[:]:
        if not explosion.draw():
            explosions.remove(explosion)


def fire_bullets(bullet_type):
    global homing_ready_at
    center_x = playerX + playerImg.get_width() / 2
    muzzle_y = playerY
    if bullet_type == "spread":
        for angle in (-24, -8, 8, 24):
            bullets.append(Bullet(center_x, muzzle_y, angle))
    elif bullet_type == "double":
        for offset in (-16, 16):
            bullets.append(Bullet(center_x + offset, muzzle_y))
    elif bullet_type == "homing":
        now = pygame.time.get_ticks()
        if now < homing_ready_at:
            return
        homing_ready_at = now + HOMING_COOLDOWN_MS
        position = pygame.Vector2(center_x, muzzle_y)
        targets = sorted(visible_enemies(),
                         key=lambda e: position.distance_squared_to(enemy_center(e)))
        for i, offset in enumerate((-16, 0, 16)):
            target = targets[i % len(targets)] if targets else None
            bullets.append(Bullet(center_x + offset, muzzle_y,
                                  homing=True, target=target))


def shou_bullet():
    for b in bullets[:]:
        b.move()
        rect = b.rect()
        if b.hit() or b.frames_left <= 0 or not screen.get_rect().colliderect(rect):
            bullets.remove(b)
            continue
        screen.blit(b.img, rect)



def shou_enemy():
    for e in enemies:
        e.move()
        e.shoot()
        screen.blit(e.img, (e.x, e.y))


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


def restart_game():
    global playerX, playerY, player_hp, score, game_over, homing_ready_at
    playerX = (screen.get_width() - playerImg.get_width()) / 2
    playerY = screen.get_height() - playerImg.get_height() - 20
    player_hp = PLAYER_MAX_HP
    score = 0
    game_over = False
    homing_ready_at = 0
    bullets.clear()
    enemy_bullets.clear()
    explosions.clear()
    enemies.clear()
    enemies.append(Enemy())
    pygame.event.clear(enemy_spawn_event)
    pygame.time.set_timer(enemy_spawn_event, enemy_spawn_interval)


def show_game_over():
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 185))
    screen.blit(overlay, (0, 0))
    draw_ui_text("YOU ARE DIED!", death_font, (241, 246, 255),
                 screen.get_rect().center, centered=True)
    for rect, label, color in ((restart_button, "restrant", (0, 255, 0)),
                                (close_button, "stop and close", RED)):
        pygame.draw.rect(screen, (24, 29, 36), rect, border_radius=10)
        pygame.draw.rect(screen, color, rect, width=2, border_radius=10)
        draw_ui_text(label, button_font, color, rect.center, centered=True)


def handle_event(event):
    global running
    if event.type == pygame.QUIT:
        running = False
    elif game_over:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if restart_button.collidepoint(event.pos):
                restart_game()
            elif close_button.collidepoint(event.pos):
                running = False
    elif event.type == enemy_spawn_event:
        enemies.append(Enemy())
    elif event.type == pygame.KEYDOWN and event.key in fire_keys:
        fire_bullets(fire_keys[event.key])


def move_player():
    global playerX, playerY
    keys = pygame.key.get_pressed()
    direction = pygame.Vector2(
        int(keys[pygame.K_d]) - int(keys[pygame.K_a]),
        int(keys[pygame.K_s]) - int(keys[pygame.K_w]),
    )
    if direction.length_squared() > 0:
        direction = direction.normalize() * player_speed
        playerX += direction.x
        playerY += direction.y
    playerX = max(0, min(playerX, screen.get_width() - playerImg.get_width()))
    playerY = max(0, min(playerY, screen.get_height() - playerImg.get_height()))


running = True
screen.blit(bgImg, (0, 0))


while running:
    screen.blit(bgImg, (0, 0))
    for event in pygame.event.get():
        handle_event(event)
    if not running:
        break
    if not game_over:
        move_player()
        screen.blit(playerImg, (playerX, playerY))
        shou_enemy()
        shou_bullet()
        show_enemy_bullets()
        check_aircraft_collisions()
    else:
        screen.blit(playerImg, (playerX, playerY))
        for e in enemies:
            screen.blit(e.img, (e.x, e.y))
        for bullet in bullets + enemy_bullets:
            screen.blit(bullet.img, bullet.rect())
    show_explosions()
    shou_score()
    show_key_indicators()
    if game_over:
        show_game_over()
    pygame.display.update()
    clock.tick(60)

pygame.quit()
