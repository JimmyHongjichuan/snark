import pygame
import random
import math


pygame.init()
screen = pygame.display.set_mode((800, 600))
pygame.display.set_caption("无敌飞机✈")
icon = pygame.image.load("ufo.png")
pygame.display.set_icon(icon)
bgImg = pygame.image.load("bg.png")
playerImg = pygame.image.load("player.png")
playerX = 400
playerY = 500
playerStep = 0
number_of_enemies = 6
bulletImg = pygame.transform.smoothscale(
    pygame.image.load("bullet.png").convert_alpha(), (6, 22)
)
bullet_type = "single"
bullet_names = {"single": "Single", "spread": "Spread", "double": "Double"}
clock = pygame.time.Clock()

score = 0
font = pygame.font.Font('freesansbold.ttf', 32)
hint_font = pygame.font.Font('freesansbold.ttf', 18)


def shou_score():
    text = f"Score:{score}"
    score_render = font.render(text, True, (0, 255, 0))
    screen.blit(score_render, (10, 10))
    hint = f"1: Single  2: Spread  3: Double  |  Space: Fire  |  {bullet_names[bullet_type]}"
    screen.blit(hint_font.render(hint, True, (255, 255, 255)), (10, 565))


class Enemy:
    def __init__(self):
        self.img = pygame.image.load("enemy.png")
        self.x = random.randint(200, 600)
        self.y = random.randint(50, 250)
        self.step = random.randint(2, 4)

    def reset(self):
        self.x = random.randint(200, 600)
        self.y = random.randint(50, 200)


enemies = []
for i in range(number_of_enemies):
    enemies.append(Enemy())


def distance(bx, by, ex, ey):
    a = bx - ex
    b = by - ey
    return math.sqrt(a*a + b*b)


class Bullet:
    def __init__(self, x, y, angle=0):
        self.img = pygame.transform.rotate(bulletImg, -angle)
        self.x = x
        self.y = y
        radians = math.radians(angle)
        self.vx = math.sin(radians) * 8
        self.vy = -math.cos(radians) * 8

    def rect(self):
        return self.img.get_rect(center=(round(self.x), round(self.y)))

    def hit(self):
        global score
        for e in enemies:
            if self.rect().colliderect(e.img.get_rect(topleft=(e.x, e.y))):
                e.reset()
                score += 1
                return True
        return False


bullets = []


def fire_bullets():
    center_x = playerX + playerImg.get_width() / 2
    muzzle_y = playerY
    if bullet_type == "spread":
        for angle in (-20, 0, 20):
            bullets.append(Bullet(center_x, muzzle_y, angle))
    elif bullet_type == "double":
        for offset in (-16, 16):
            bullets.append(Bullet(center_x + offset, muzzle_y))
    else:
        bullets.append(Bullet(center_x, muzzle_y))


def shou_bullet():
    for b in bullets[:]:
        b.x += b.vx
        b.y += b.vy
        rect = b.rect()
        if b.hit() or not screen.get_rect().colliderect(rect):
            bullets.remove(b)
            continue
        screen.blit(b.img, rect)



def shou_enemy():
    for e in enemies:
        screen.blit(e.img, (e.x, e.y))
        e.x += e.step
        if e.x > 736 or e.x < 0:
            e.step *= -1
            e.y += 40


def move_player():
    global playerX
    playerX += playerStep
    if playerX > 720:
        playerX = 720
    if playerX < 0:
        playerX = 0


running = True
screen.blit(bgImg, (0, 0))


while running:
    screen.blit(bgImg, (0, 0))
    shou_score()
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RIGHT:
                playerStep = 5
            elif event.key == pygame.K_LEFT:
                playerStep = -5
            elif event.key == pygame.K_SPACE:
                fire_bullets()
            elif event.key == pygame.K_1:
                bullet_type = "single"
            elif event.key == pygame.K_2:
                bullet_type = "spread"
            elif event.key == pygame.K_3:
                bullet_type = "double"
        if event.type == pygame.KEYUP:
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                playerStep = 0


    screen.blit(playerImg, (playerX, playerY))
    move_player()
    shou_enemy()
    shou_bullet()
    pygame.display.update()
    clock.tick(60)

pygame.quit()
