import os
import random
from collections import deque
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame


WIDTH, HEIGHT = 1920, 1080
WHITE = (255, 255, 255)
BLACK = (22, 24, 28)
BLUE = (30, 79, 164)
RED = (157, 50, 51)
PLAYER = 1
FACTION_COLORS = (
    (BLUE, (194, 219, 255)), (RED, (255, 205, 199)),
    ((108, 57, 153), (228, 207, 249)), ((144, 76, 20), (255, 219, 182)),
    ((29, 109, 88), (185, 233, 210)), ((143, 53, 103), (251, 205, 229)),
    ((88, 95, 32), (223, 230, 164)),
)
MAX_ENEMIES = len(FACTION_COLORS) - 1
DEFAULT_NICKNAME = "玩家"
NICKNAME_FILE = Path(__file__).resolve().with_name("cf_nickname.txt")


@dataclass
class Land:
    polygon: tuple
    center: tuple
    neighbors: set
    owner: int = 0
    troops: int = 0
    ready: int = 0


# Inclusive column spans, arranged north to south for each continent.
CONTINENTS = (
    (0, (((0, 7),), ((0, 8),), ((1, 7),), ((1, 6),),
         ((1, 5),), ((2, 4),), ((3, 4),), ((4, 5),))),
    (7, (((6, 8),), ((5, 9),), ((5, 9),), ((5, 8),), ((6, 8),), ((6, 7),))),
    (0, (((12, 24),), ((12, 25),), ((11, 25),), ((12, 24),),
         ((12, 21),), ((14, 20),), ((16, 19),))),
    (5, (((10, 13),), ((9, 14),), ((10, 14),), ((11, 14),),
         ((10, 14),), ((11, 14),), ((12, 13),))),
    (8, (((19, 22),), ((18, 22),), ((17, 22),), ((18, 21),), ((20, 21),))),
)

# Greenland, Iceland, the British Isles, the Caribbean, Japan, island
# Southeast Asia, Madagascar and New Zealand.
ISLANDS = (
    ((9, 0), (10, 0), (9, 1), (10, 1)), ((11, 1),), ((10, 3),),
    ((6, 5), (7, 5)), ((8, 6),), ((23, 4),), ((22, 5),), ((21, 6),),
    ((18, 7), (19, 7)), ((21, 7),), ((15, 9),), ((23, 10), (23, 11)),
    ((24, 5),), ((25, 7),), ((23, 8),), ((25, 10),), ((22, 12),),
    ((16, 8),), ((17, 7),), ((9, 4),), ((9, 6),), ((9, 11),),
    ((1, 7),), ((2, 9),), ((3, 11),), ((15, 12),),
)

SEA_ROUTES = (
    ((8, 1), (9, 1)), ((10, 1), (11, 1)), ((11, 1), (11, 2)), ((10, 3), (11, 2)),
    ((6, 3), (10, 3)), ((5, 4), (6, 5)), ((7, 5), (8, 6)),
    ((8, 6), (8, 7)), ((5, 7), (6, 7)), ((9, 8), (11, 8)),
    ((13, 4), (13, 5)), ((14, 6), (15, 5)), ((14, 8), (15, 9)),
    ((22, 3), (23, 4)), ((23, 4), (22, 5)), ((22, 5), (21, 6)), ((20, 4), (21, 6)),
    ((18, 6), (18, 7)), ((19, 7), (19, 8)), ((21, 6), (21, 7)),
    ((21, 7), (21, 8)), ((22, 10), (23, 10)),
    ((23, 4), (24, 5)), ((24, 5), (25, 7)), ((25, 7), (23, 8)),
    ((23, 8), (22, 8)), ((25, 7), (25, 10)), ((25, 10), (23, 10)),
    ((23, 11), (22, 12)), ((22, 12), (21, 12)), ((21, 6), (23, 8)),
    ((18, 7), (17, 7)), ((17, 7), (16, 8)), ((16, 8), (15, 9)),
    ((16, 8), (17, 10)), ((10, 3), (9, 4)), ((9, 4), (9, 6)),
    ((9, 6), (8, 7)), ((9, 6), (10, 5)), ((9, 8), (9, 11)),
    ((9, 11), (11, 10)), ((9, 11), (8, 10)), ((1, 7), (3, 6)),
    ((1, 7), (2, 9)), ((2, 9), (3, 11)), ((3, 11), (6, 11)),
    ((15, 12), (13, 11)), ((15, 12), (17, 10)), ((15, 12), (15, 9)),
)


def make_map():
    rng = random.Random(618)
    regions = {
        (column, row): region
        for region, (north, rows) in enumerate(CONTINENTS)
        for row, spans in enumerate(rows, north)
        for west, east in spans
        for column in range(west, east + 1)
    }
    for region, island in enumerate(ISLANDS, len(CONTINENTS)):
        regions.update(dict.fromkeys(island, region))
    vertices = {
        (c, r): (32 + c * 71 + rng.randint(-17, 17),
                 115 + r * 67 + rng.randint(-16, 16))
        for r in range(14) for c in range(27)
    }
    junctions = {}
    diagonal_neighbors = {cell: set() for cell in regions}
    for (c, r), (x, y) in vertices.items():
        around = ((c - 1, r - 1), (c, r - 1), (c, r), (c - 1, r))
        region = regions.get(around[0])
        if region is None or any(regions.get(cell) != region for cell in around):
            continue
        first = rng.randrange(2)
        a, b = around[first], around[first + 2]
        diagonal_neighbors[a].add(b)
        diagonal_neighbors[b].add(a)
        offsets = ((-9, -9), (9, -9), (9, 9), (-9, 9))
        for i, cell in enumerate(around):
            # Two opposite territories share a short border at this junction.
            tips = ((i + 1) % 4, (i - 1) % 4) if i % 2 == first else (i,)
            junctions[(c, r), cell] = tuple(
                (x + offsets[j][0], y + offsets[j][1]) for j in tips)

    curves = {}
    index = {}
    lands = []
    for c, r in sorted(regions, key=lambda cell: (cell[1], cell[0])):
        corners = ((c, r), (c + 1, r), (c + 1, r + 1), (c, r + 1))
        neighbors = ((c, r - 1), (c + 1, r), (c, r + 1), (c - 1, r))
        region = regions[c, r]
        shared = {neighbor for neighbor in neighbors if regions.get(neighbor) == region}
        points = []
        inset = set()
        for start, end, neighbor in zip(corners, corners[1:] + corners[:1], neighbors):
            ax, ay = vertices[start]
            bx, by = vertices[end]
            points.extend(junctions.get((start, (c, r)), ((ax, ay),)))
            if neighbor not in shared:
                midpoint = ((ax + bx) // 2 + rng.randint(-11, 11),
                            (ay + by) // 2 + rng.randint(-11, 11))
                inset.add(midpoint)
                points.append(midpoint)
        center = tuple(sum(vertices[p][axis] for p in corners) // 4 for axis in (0, 1))
        if len(shared) < 4:
            # Inset exposed coastline points while preserving shared borders.
            for i, point in enumerate(points):
                if point in inset or all(
                    point not in (
                        *junctions.get((a, (c, r)), (vertices[a],)),
                        *junctions.get((b, (c, r)), (vertices[b],)),
                    )
                    for a, b, neighbor in zip(corners, corners[1:] + corners[:1], neighbors)
                    if neighbor in shared
                ):
                    weight = 2 if region >= len(CONTINENTS) else 5
                    points[i] = tuple((weight * position + middle) // (weight + 1)
                                      for position, middle in zip(point, center))
        outline = []
        for a, b in zip(points, points[1:] + points[:1]):
            edge = tuple(sorted((a, b)))
            if edge not in curves:
                (ax, ay), (bx, by) = edge
                dx, dy = bx - ax, by - ay
                bend = rng.uniform(-0.12, 0.12)
                curves[edge] = tuple(
                    (round(ax + dx * t - dy * bend * 4 * t * (1 - t)),
                     round(ay + dy * t + dx * bend * 4 * t * (1 - t)))
                    for t in (0, .25, .5, .75, 1)
                )
            curve = curves[edge]
            outline.extend(curve[:-1] if a == edge[0] else curve[:0:-1])

        index[c, r] = len(lands)
        adjacent = shared | diagonal_neighbors[c, r]
        lands.append(Land(tuple(outline), center, {index[n] for n in adjacent if n in index}))
        for neighbor in lands[-1].neighbors:
            lands[neighbor].neighbors.add(index[c, r])

    crossings = tuple((index[a], index[b]) for a, b in SEA_ROUTES)
    for a, b in crossings:
        lands[a].neighbors.add(b)
        lands[b].neighbors.add(a)
    return lands, crossings


def draw_sea_route(surface, color, start, end, width):
    a, b = pygame.Vector2(start), pygame.Vector2(end)
    direction = b - a
    length = direction.length()
    if length:
        direction /= length
        for offset in range(0, int(length), 14):
            pygame.draw.line(surface, color, a + direction * offset,
                             a + direction * min(offset + 8, length), width)


def distances(lands, sources):
    result = dict.fromkeys(sources, 0)
    queue = deque(result)
    while queue:
        index = queue.popleft()
        for neighbor in lands[index].neighbors:
            if neighbor not in result:
                result[neighbor] = result[index] + 1
                queue.append(neighbor)
    return result


def contains(polygon, point):
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
            inside = not inside
    return inside


class Match:
    def __init__(self, enemy_count=1):
        self.lands, self.crossings = make_map()
        self.side = PLAYER
        self.round = 1
        self.enemy_count = enemy_count

    def start(self, home):
        bases = [home]
        for _ in range(self.enemy_count):
            distance = distances(self.lands, bases)
            farthest = max(distance.values())
            bases.append(random.choice([i for i, steps in distance.items() if steps == farthest]))
        for owner, index in enumerate(bases, PLAYER):
            self.lands[index].owner = owner
            self.lands[index].troops = 100
        self.begin_turn()

    def begin_turn(self):
        for land in self.lands:
            land.ready = 0
            if land.owner == self.side:
                if self.round >= 4:
                    land.troops += 5
                land.ready = land.troops

    def end_turn(self):
        active = sorted({land.owner for land in self.lands if land.owner})
        next_side = next((owner for owner in active if owner > self.side), None)
        if next_side is None:
            next_side = active[0]
            self.round += 1
        self.side = next_side
        self.begin_turn()

    def move(self, source, target, amount=None):
        a, b = self.lands[source], self.lands[target]
        if a.owner != self.side or not a.ready or target not in a.neighbors:
            return "请选择有可移动兵力的领地，再点相邻领地。"
        amount = a.ready if amount is None else amount
        if not 1 <= amount <= a.ready:
            return "派兵数量必须在 1W 和当前可移动兵力之间。"
        if b.owner not in (0, self.side) and amount <= b.troops:
            return "进攻需要严格多于守军的兵力。"
        if b.owner != self.side:
            b.owner, b.troops, b.ready = self.side, 0, 0
        b.troops += amount
        a.troops -= amount
        a.ready -= amount
        return ""

    def attack_sources(self, target):
        return sorted(source for source in self.lands[target].neighbors
                      if self.lands[source].owner == self.side and self.lands[source].ready)

    def joint_attack(self, target):
        land = self.lands[target]
        if land.owner in (0, self.side):
            return "请选择一块敌方领地。"
        sources = self.attack_sources(target)
        if len(sources) < 2:
            return "合攻需要至少两块相邻己方领地拥有可移动兵力。"
        total = sum(self.lands[source].ready for source in sources)
        if total <= land.troops:
            return f"合攻兵力 {total}W 必须严格多于守军 {land.troops}W。"
        land.owner = self.side
        land.troops = 0
        land.ready = 0
        for source in sources:
            self.move(source, target)
        return ""

    def gather(self, target):
        destination = self.lands[target]
        if destination.owner != self.side:
            return 0
        gathered = 0
        for source in destination.neighbors:
            land = self.lands[source]
            if land.owner == self.side and land.ready:
                amount = land.ready
                if not self.move(source, target, amount):
                    gathered += amount
        return gathered

    def winner(self):
        owners = {land.owner for land in self.lands if land.owner}
        return next(iter(owners)) if len(owners) == 1 else None

    def play_enemy(self):
        targets = [i for i, land in enumerate(self.lands) if land.owner not in (0, self.side)]
        if not targets:
            return
        for target in sorted(targets, key=lambda i: (self.lands[i].troops, i)):
            sources = self.attack_sources(target)
            if len(sources) >= 2 and max(self.lands[i].ready for i in sources) <= self.lands[target].troops:
                self.joint_attack(target)
                if self.winner():
                    return
        targets = [i for i, land in enumerate(self.lands) if land.owner not in (0, self.side)]
        distance = distances(self.lands, targets)
        sources = sorted(
            (i for i, land in enumerate(self.lands) if land.owner == self.side and land.ready),
            key=lambda i: -self.lands[i].ready,
        )
        for index in sources:
            land = self.lands[index]
            options = [
                i for i in land.neighbors
                if self.lands[i].owner in (0, self.side) or land.ready > self.lands[i].troops
            ]
            if options:
                target = min(options, key=lambda i: (
                    self.lands[i].owner in (0, self.side), distance[i],
                    self.lands[i].owner != 0, i,
                ))
                if distance[target] < distance[index] or self.lands[target].owner == 0:
                    self.move(index, target)
            if self.winner():
                return


def font_paths():
    for regular, bold in (
        ("/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"),
        (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
         "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    ):
        if os.path.isfile(regular):
            return regular, bold if os.path.isfile(bold) else None
    families = ("pingfangsc", "hiraginosansgb", "notosanscjk",
                "microsoftyahei", "wenquanyizenhei", "arialunicode")
    return pygame.font.match_font(families), None


class Game:
    def __init__(self):
        pygame.init()
        self.display = pygame.display.set_mode((WIDTH, HEIGHT))
        self.screen = pygame.Surface((WIDTH, HEIGHT)).convert()
        self.scene_dirty = True
        self.hovered_button = None
        self.enemy_count = 1
        pygame.display.set_caption("CF世界纷争")
        self.fps = None
        self.fps_badge = None
        self.fps_badge_value = None
        self.fps_frames = 0
        self.fps_sample_at = 0
        self.menu_background = self.build_menu_background()
        self.regular_font, self.bold_font = font_paths()
        self.title_font = next((path for path in (
            "/System/Library/Fonts/Supplemental/Songti.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
        ) if os.path.isfile(path)), self.bold_font)
        din = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
        self.number_font = din if os.path.isfile(din) else pygame.font.match_font(
            ("dejavusansmono", "consolas", "arial"), bold=True)
        self.fonts = {}
        self.running = True
        self.match = None
        self.nickname = self.load_nickname()
        self.saved_nickname = self.nickname
        self.nickname_save_failed = False
        self.editing = False
        self.composition = ""
        self.result = ""
        self.selected = None
        self.started = False
        self.notice = ""
        self.enemy_at = None
        self.paused_at = None
        self.split_target = None
        self.split_amount = ""
        self.joint_mode = False

    def font(self, size, style):
        key = (size, style)
        if key not in self.fonts:
            path = {"regular": self.regular_font, "bold": self.bold_font,
                    "number": self.number_font, "title": self.title_font}[style]
            font = pygame.font.Font(path or self.regular_font, size)
            if style != "regular" and path is None:
                font.set_bold(True)
            self.fonts[key] = font
        return self.fonts[key]

    def label(self, text, position, size=20, color=BLACK, center=False,
              *, style="regular", max_width=None):
        font = self.font(size, style)
        if max_width is not None:
            while size > 12 and font.size(text)[0] > max_width:
                size -= 1
                font = self.font(size, style)
        surface = font.render(text, True, color)
        rect = surface.get_rect(center=position) if center else surface.get_rect(topleft=position)
        self.screen.blit(surface, rect)

    def draw_menu_title(self):
        self.label("CF", (86, 236), 100, (129, 193, 255), style="number")
        x = 113 + self.font(100, "number").size("CF")[0]
        for character in "世界纷争":
            self.label(character, (x, 247), 86, WHITE, style="title")
            x += self.font(86, "title").size(character)[0] + 8

    def draw_troop_count(self, troops, center, color, light):
        x, y = center
        number = str(troops)
        size = 22
        while size > 12 and self.font(size, "number").size(number)[0] > 41:
            size -= 1
        value = self.font(size, "number").render(number, True, WHITE)
        unit = self.font(13, "number").render("W", True, light)
        width = value.get_width() + unit.get_width() + 3
        badge = pygame.Rect(x - (width + 12) // 2, y - 12, width + 12, 24)
        pygame.draw.rect(self.screen, color, badge, border_radius=7)
        left = x - width // 2
        self.screen.blit(value, value.get_rect(midleft=(left, y)))
        self.screen.blit(unit, unit.get_rect(midleft=(left + value.get_width() + 3, y + 2)))

    def button(self, rect, label, primary=True):
        bg = BLUE if primary else (236, 241, 249)
        if rect.collidepoint(pygame.mouse.get_pos()):
            bg = (45, 99, 188) if primary else (219, 228, 243)
        pygame.draw.rect(self.screen, bg, rect, border_radius=8)
        self.label(label, rect.center, 22, WHITE if primary else BLUE, True, style="bold")

    nickname_box = pygame.Rect(86, 113, 410, 62)
    fewer_enemies_button = pygame.Rect(1438, 410, 52, 42)
    more_enemies_button = pygame.Rect(1736, 410, 52, 42)
    start_button = pygame.Rect(1438, 471, 350, 72)
    quit_button = pygame.Rect(1438, 562, 350, 72)
    confirm_button = pygame.Rect(1618, 1025, 113, 42)
    cancel_button = pygame.Rect(1745, 1025, 129, 42)
    joint_button = pygame.Rect(1202, 1025, 125, 42)
    gather_button = pygame.Rect(1340, 1025, 125, 42)
    split_button = pygame.Rect(1478, 1025, 125, 42)
    amount_box = pygame.Rect(700, 526, 520, 58)
    send_button = pygame.Rect(700, 614, 253, 48)
    back_button = pygame.Rect(967, 614, 253, 48)
    resume_button = pygame.Rect(790, 488, 340, 62)
    exit_button = pygame.Rect(790, 569, 340, 62)

    def build_menu_background(self):
        background = pygame.Surface((WIDTH, HEIGHT))
        for y in range(HEIGHT):
            shade = y * 23 // HEIGHT
            pygame.draw.line(background, (12, 23 + shade // 2, 42 + shade),
                             (0, y), (WIDTH, y))
        for x in range(86, WIDTH - 80, 48):
            pygame.draw.line(background, (28, 44, 66), (x, 226), (x, 976))
        for y in range(226, 977, 48):
            pygame.draw.line(background, (28, 44, 66), (86, y), (1834, y))

        lands, crossings = make_map()
        def menu_point(point):
            x, y = point
            return x * 7 // 10 + 38, y * 7 // 10 + 267

        for a, b in crossings:
            draw_sea_route(background, (74, 108, 141),
                             menu_point(lands[a].center), menu_point(lands[b].center), 4)
        for i, land in enumerate(lands):
            points = [menu_point(point) for point in land.polygon]
            fill = (36, 63 + i % 4 * 4, 91 + i % 4 * 5)
            if i in (16, 17, 22, 23):
                fill = (37, 94, 155)
            elif i in (62, 63, 69, 70):
                fill = (132, 64, 70)
            pygame.draw.polygon(background, fill, points)
            pygame.draw.polygon(background, (93, 132, 168), points, 2)
        pygame.draw.line(background, (84, 115, 150), (86, 225), (1834, 225))
        pygame.draw.line(background, (84, 115, 150), (86, 977), (1834, 977))
        pygame.draw.rect(background, (17, 32, 53), (1398, 389, 430, 295), border_radius=18)
        pygame.draw.rect(background, (69, 98, 130), (1398, 389, 430, 295), 1, border_radius=18)
        return background

    def draw_menu(self):
        self.screen.blit(self.menu_background, (0, 0))
        self.label("游戏昵称", (86, 75), 20, (182, 207, 233))
        pygame.draw.rect(self.screen, (22, 41, 65), self.nickname_box, border_radius=10)
        border = (110, 184, 255) if self.editing else (74, 105, 139)
        pygame.draw.rect(self.screen, border, self.nickname_box, 2, border_radius=10)
        self.label(self.nickname + self.composition + ("|" if self.editing else ""),
                   (105, 128), 27, WHITE, max_width=372)
        if self.nickname_save_failed:
            self.label("昵称保存失败", (86, 183), 17, (255, 171, 163))
        self.draw_menu_title()
        pygame.draw.rect(self.screen, (100, 178, 255), (86, 365, 86, 5), border_radius=2)
        self.button(self.fewer_enemies_button, "−", False)
        self.label(f"敌军数量  {self.enemy_count}", (1613, 431), 22, WHITE, True)
        self.button(self.more_enemies_button, "+", False)
        self.button(self.start_button, "开始游戏")
        self.button(self.quit_button, "结束游戏", False)
        if self.result:
            pygame.draw.rect(self.screen, (17, 32, 53), (1398, 706, 430, 65), border_radius=10)
            self.label(self.result, (1613, 738), 25, WHITE, True, style="bold", max_width=390)

    def draw_map(self):
        self.screen.fill(WHITE)
        match = self.match
        lands = match.lands
        for a, b in match.crossings:
            draw_sea_route(self.screen, (78, 122, 162), lands[a].center, lands[b].center, 3)
        for i, land in enumerate(lands):
            fill = FACTION_COLORS[land.owner - 1][1] if land.owner else WHITE
            if i == self.selected:
                fill = (255, 226, 153)
            pygame.draw.polygon(self.screen, fill, land.polygon)
        for land in lands:
            pygame.draw.aalines(self.screen, BLACK, True, land.polygon)
            if land.owner:
                x, y = land.center
                initial = self.nickname[0].upper() if land.owner == PLAYER else f"敌{land.owner - 1}"
                color, accent = FACTION_COLORS[land.owner - 1]
                self.label(initial, (x, y - 14), 23, color, True, style="bold", max_width=50)
                self.draw_troop_count(land.troops, (x, y + 13), color, accent)
        if self.joint_mode:
            for i, land in enumerate(lands):
                if land.owner not in (0, PLAYER) and len(match.attack_sources(i)) >= 2:
                    pygame.draw.polygon(self.screen, (178, 104, 24), land.polygon, 3)
        if self.started and self.selected is not None:
            for neighbor in lands[self.selected].neighbors:
                pygame.draw.polygon(self.screen, (44, 128, 92), lands[neighbor].polygon, 3)
        if self.selected is not None:
            pygame.draw.polygon(self.screen, BLUE, lands[self.selected].polygon, 3)

        pygame.draw.rect(self.screen, WHITE, (0, 0, WIDTH, 90))
        self.label("世界地图", (32, 13), 36, style="bold")
        if self.started:
            side = self.nickname if match.side == PLAYER else f"敌军 {match.side - 1}"
            self.label(f"第 {match.round} 回合 · {side}行动", (32, 59))
        else:
            self.label("选择一块土地作为起点", (32, 59))
        self.label("蓝色：己方    敌军按颜色编号    虚线：海上通路", (1370, 31), 17)

        pygame.draw.rect(self.screen, (242, 246, 252), (0, 1010, WIDTH, 70))
        self.label(self.notice, (30, 1031), 21)
        if self.started and match.side == PLAYER:
            self.button(self.cancel_button, "结束回合")
            self.button(self.joint_button, "取消合攻" if self.joint_mode else "合攻", False)
            if self.selected is not None:
                self.button(self.gather_button, "集兵", False)
                if lands[self.selected].ready:
                    self.button(self.split_button,
                                "取消分兵" if self.split_target == -1 else "分兵", False)
        elif not self.started and self.selected is not None:
            self.button(self.confirm_button, "确定")
            self.button(self.cancel_button, "取消", False)

        if self.split_target is not None and self.split_target >= 0:
            self.draw_split()

    def draw_split(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((22, 24, 28, 100))
        self.screen.blit(overlay, (0, 0))
        pygame.draw.rect(self.screen, WHITE, (665, 390, 590, 310), border_radius=14)
        source = self.match.lands[self.selected]
        target = self.match.lands[self.split_target]
        self.label("向相邻领地分兵", (700, 425), 34, style="bold")
        detail = f"可派 1–{source.ready}W"
        if target.owner not in (0, PLAYER):
            detail += f" · 敌方守军 {target.troops}W"
        self.label(detail, (700, 484))
        pygame.draw.rect(self.screen, BLUE, self.amount_box, 2, border_radius=8)
        if self.split_amount:
            self.label(f"{self.split_amount} W", (717, 537), 32, style="number")
        else:
            self.label("输入派兵数量", (717, 543), 25, (89, 105, 126))
        self.button(self.send_button, "确定派兵")
        self.button(self.back_button, "取消", False)
        self.label(self.notice, (700, 670), 17)

    def close_split(self):
        self.split_target = None
        self.split_amount = ""
        pygame.key.stop_text_input()

    def confirm_split(self):
        if not self.split_amount:
            self.notice = "请输入派兵数量。"
            return
        error = self.match.move(self.selected, self.split_target, int(self.split_amount))
        if error:
            self.notice = error
            return
        remaining = self.match.lands[self.selected].ready
        self.close_split()
        if remaining:
            self.split_target = -1
            self.notice = f"剩余 {remaining}W 可移动。点击另一块相邻领地继续分兵。"
        else:
            self.selected = None
            self.notice = "分兵完成。可选择其他领地，或结束回合。"
        self.finish_if_won()

    @staticmethod
    def load_nickname():
        try:
            return NICKNAME_FILE.read_text(encoding="utf-8").strip()[:12] or DEFAULT_NICKNAME
        except (OSError, UnicodeError):
            return DEFAULT_NICKNAME

    def save_nickname(self):
        self.nickname = self.nickname.strip() or DEFAULT_NICKNAME
        self.nickname_save_failed = False
        if self.nickname == self.saved_nickname:
            return
        temporary = NICKNAME_FILE.with_suffix(".tmp")
        try:
            temporary.write_text(self.nickname, encoding="utf-8")
            temporary.replace(NICKNAME_FILE)
        except OSError:
            self.nickname_save_failed = True
        else:
            self.saved_nickname = self.nickname

    def set_editing(self, editing):
        if self.editing and not editing:
            self.save_nickname()
        self.editing = editing
        self.composition = ""
        if editing:
            pygame.key.set_text_input_rect(self.nickname_box)
            pygame.key.start_text_input()
        else:
            pygame.key.stop_text_input()

    def menu_click(self, position):
        self.set_editing(self.nickname_box.collidepoint(position))
        if self.fewer_enemies_button.collidepoint(position):
            self.enemy_count = max(1, self.enemy_count - 1)
        elif self.more_enemies_button.collidepoint(position):
            self.enemy_count = min(MAX_ENEMIES, self.enemy_count + 1)
        elif self.start_button.collidepoint(position):
            self.save_nickname()
            self.match = Match(self.enemy_count)
            self.started = False
            self.selected = None
            self.joint_mode = False
            self.notice = "点击任一块土地，再确认。"
        elif self.quit_button.collidepoint(position):
            self.running = False

    def finish_if_won(self):
        winner = self.match.winner()
        if winner:
            self.close_split()
            name = self.nickname if winner == PLAYER else f"敌军 {winner - 1}"
            self.result = f"{name}获胜！"
            self.match = None
            self.enemy_at = None
        return winner

    def map_click(self, position):
        if self.match.side != PLAYER:
            return
        if self.split_target is not None and self.split_target >= 0:
            if self.send_button.collidepoint(position):
                self.confirm_split()
            elif self.back_button.collidepoint(position):
                self.close_split()
                self.split_target = -1
                self.notice = "点击相邻领地，输入派兵数量。"
            return
        if self.started and self.joint_button.collidepoint(position):
            self.close_split()
            self.selected = None
            self.joint_mode = not self.joint_mode
            self.notice = ("点击橙色边框的敌方领地，调动相邻己方可移动兵力。"
                           if self.joint_mode else "已取消合攻。")
            return
        if self.started and self.selected is not None and self.gather_button.collidepoint(position):
            self.close_split()
            gathered = self.match.gather(self.selected)
            self.notice = (f"已集结 {gathered}W。调入的兵力下次己方回合可再次移动。"
                           if gathered else "相邻己方领地没有可集结的兵力。")
            return
        if (self.started and self.selected is not None and self.match.lands[self.selected].ready
                and self.split_button.collidepoint(position)):
            self.split_target = -1 if self.split_target is None else None
            if self.split_target == -1:
                self.notice = "点击相邻领地，输入派兵数量。"
            else:
                self.notice = "点击相邻领地，移动全部可用兵力。"
            return
        if not self.started and self.selected is not None:
            if self.confirm_button.collidepoint(position):
                self.match.start(self.selected)
                self.selected = None
                self.started = True
                self.notice = "点击自己的领地，再点击相邻领地移动兵力。"
                return
            if self.cancel_button.collidepoint(position):
                self.selected = None
                return
        if self.started and self.cancel_button.collidepoint(position):
            self.close_split()
            self.match.end_turn()
            self.selected = None
            self.joint_mode = False
            self.notice = f"敌军 {self.match.side - 1} 正在行动……"
            self.enemy_at = pygame.time.get_ticks() + 450
            return

        lands = self.match.lands
        index = next((i for i, land in enumerate(lands) if contains(land.polygon, position)), None)
        if index is None:
            return
        if not self.started:
            self.selected = index
            return
        if self.joint_mode:
            error = self.match.joint_attack(index)
            self.notice = error or "合攻成功。调入的兵力下次己方回合可再次移动。"
            if not error:
                self.joint_mode = False
                self.finish_if_won()
            return
        if index == self.selected:
            self.close_split()
            self.selected = None
            self.notice = "已取消选中。"
            return
        if (self.selected is not None and lands[self.selected].ready
                and index in lands[self.selected].neighbors):
            if self.split_target == -1:
                self.split_target = index
                self.split_amount = ""
                self.notice = ""
                pygame.key.set_text_input_rect(self.amount_box)
                pygame.key.start_text_input()
                return
            error = self.match.move(self.selected, index)
            self.notice = error or "移动完成。点击其他领地，或结束回合。"
            if not error:
                self.selected = None
                self.finish_if_won()
        elif lands[index].owner == PLAYER:
            self.close_split()
            self.selected = index
            ready = lands[index].ready
            self.notice = (f"可移动 {ready}W。点击相邻领地，或选择分兵、集兵。"
                           if ready else "此地暂无可移动兵力，可点击「集兵」。")
        elif self.selected is not None:
            self.notice = "每次只能移动到相邻领地。"
        else:
            self.notice = "请选择己方领地。"

    def count_frame(self, now):
        self.fps_frames += 1
        elapsed = now - self.fps_sample_at
        if elapsed >= 1000:
            self.fps = round(self.fps_frames * 1000 / elapsed)
            self.fps_frames = 0
            self.fps_sample_at = now

    def draw_fps(self):
        badge = pygame.Rect(WIDTH - 149, 20, 119, 36)
        if self.fps != self.fps_badge_value or self.fps_badge is None:
            self.fps_badge_value = self.fps
            self.fps_badge = pygame.Surface(badge.size, pygame.SRCALPHA)
            pygame.draw.rect(self.fps_badge, (22, 41, 65), self.fps_badge.get_rect(), border_radius=9)
            value = "—" if self.fps is None else str(self.fps)
            text = self.font(19, "number").render(f"{value} FPS", True, WHITE)
            self.fps_badge.blit(text, text.get_rect(center=self.fps_badge.get_rect().center))
        self.display.blit(self.fps_badge, badge)

    def toggle_pause(self):
        now = pygame.time.get_ticks()
        if self.paused_at is None:
            self.paused_at = now
            pygame.key.stop_text_input()
        else:
            if self.enemy_at is not None:
                self.enemy_at += now - self.paused_at
            self.paused_at = None
            if self.split_target is not None and self.split_target >= 0:
                pygame.key.set_text_input_rect(self.amount_box)
                pygame.key.start_text_input()

    def draw_pause(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((12, 23, 42, 156))
        self.screen.blit(overlay, (0, 0))
        pygame.draw.rect(self.screen, WHITE, (741, 372, 438, 305), border_radius=18)
        self.label("设置", (960, 430), 36, center=True, style="bold")
        self.button(self.resume_button, "继续游戏")
        self.button(self.exit_button, "退出游戏", False)

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            buttons = (
                self.fewer_enemies_button, self.more_enemies_button, self.start_button,
                self.quit_button, self.confirm_button, self.cancel_button,
                self.joint_button, self.gather_button, self.split_button, self.send_button,
                self.back_button,
                self.resume_button, self.exit_button,
            )
            hovered = next((button for button in buttons if button.collidepoint(event.pos)), None)
            self.scene_dirty |= hovered != self.hovered_button
            self.hovered_button = hovered
            return
        if event.type in (pygame.KEYDOWN, pygame.TEXTINPUT, pygame.TEXTEDITING,
                          pygame.MOUSEBUTTONDOWN):
            self.scene_dirty = True
        if event.type == pygame.QUIT:
            self.running = False
        elif self.match is not None and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.toggle_pause()
        elif self.paused_at is not None:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.resume_button.collidepoint(event.pos):
                    self.toggle_pause()
                elif self.exit_button.collidepoint(event.pos):
                    self.running = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.match is None:
                self.menu_click(event.pos)
            else:
                self.map_click(event.pos)
        elif self.split_target is not None and self.split_target >= 0:
            if event.type == pygame.TEXTINPUT:
                digits = "".join(c for c in event.text if c in "0123456789")
                self.split_amount = (self.split_amount + digits)[:12]
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_BACKSPACE:
                    self.split_amount = self.split_amount[:-1]
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.confirm_split()
        elif self.editing and event.type == pygame.TEXTINPUT:
            self.nickname = (self.nickname + event.text)[:12]
            self.composition = ""
        elif self.editing and event.type == pygame.TEXTEDITING:
            self.composition = event.text[:12 - len(self.nickname)]
        elif self.editing and event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE and not self.composition:
                self.nickname = self.nickname[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_ESCAPE) and not self.composition:
                self.set_editing(False)

    def advance_enemy(self, now):
        if self.paused_at is not None or self.enemy_at is None or now < self.enemy_at:
            return
        self.scene_dirty = True
        self.enemy_at = None
        self.match.play_enemy()
        if self.finish_if_won():
            return
        self.match.end_turn()
        if self.match.side == PLAYER:
            self.notice = "轮到你了。点击自己的领地选择兵力。"
        else:
            self.notice = f"敌军 {self.match.side - 1} 正在行动……"
            self.enemy_at = now + 450

    def run(self):
        self.set_editing(False)
        self.fps_sample_at = pygame.time.get_ticks()
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
            if not self.running:
                break
            self.advance_enemy(pygame.time.get_ticks())
            if self.scene_dirty:
                if self.match is None:
                    self.draw_menu()
                else:
                    self.draw_map()
                if self.paused_at is not None:
                    self.draw_pause()
                self.scene_dirty = False
            self.display.blit(self.screen, (0, 0))
            self.draw_fps()
            pygame.display.flip()
            self.count_frame(pygame.time.get_ticks())
        self.save_nickname()
        pygame.quit()


if __name__ == "__main__":
    Game().run()
