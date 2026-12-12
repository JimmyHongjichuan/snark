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
MINERALS = ("铁", "铜", "铝", "煤", "石油")
BUILDINGS = ("矿井", "采矿场", "电厂", "工厂", "铁路", "研究所")
BUILDING_COSTS = {"矿井": (0, 0, 0, 0, 0), "采矿场": (1, 2, 1, 0, 0),
                  "电厂": (2, 1, 1, 1, 0), "工厂": (2, 1, 4, 3, 3),
                  "研究所": (2, 1, 1, 1, 2)}
TECHNOLOGIES = ("进攻", "防御", "通用战力", "运输", "矿业")
TECHNOLOGY_COSTS = (1, 2, 3, 5, 8)
ATTACK_STRENGTH_PERCENT = (100, 120, 145, 165, 225, 350)
DEFENSE_STRENGTH_PERCENT = (100, 135, 155, 175, 245, 400)
PROGRESS_UNITS = 5  # 每单位等于 0.2 技术推进
NICKNAME_FILE = Path(__file__).resolve().with_name("cf_nickname.txt")
BACKGROUND_MUSIC = Path(__file__).resolve().parent / "assets" / "BLOODSEEKER.mp3"


@dataclass
class Land:
    polygon: tuple
    center: tuple
    neighbors: set
    owner: int = 0
    troops: int = 0
    ready: int = 0
    minerals: tuple = ()
    has_mine: bool = False
    has_mining_site: bool = False


# Each continent has an origin and inclusive column spans from north to south.
CONTINENTS = (
    ((1, 0), ((2, 9), (1, 11), (0, 11), (0, 10), (1, 9), (2, 8), (4, 7), (5, 7))),
    ((6, 12), ((2, 7), (1, 8), (0, 8), (0, 7), (1, 6), (2, 6), (3, 5))),
    ((21, 0), ((3, 15), (1, 17), (0, 17), (0, 17), (1, 16), (2, 14), (4, 9), (6, 9))),
    ((19, 12), ((1, 7), (0, 8), (0, 8), (1, 8), (2, 8), (3, 8), (4, 7))),
    ((32, 13), ((2, 6), (1, 7), (0, 7), (0, 6), (1, 6), (3, 4))),
)
TILE_WIDTH, TILE_HEIGHT = 44, 42
MAP_ORIGIN = (65, 133)


def land_outline(corners, edges, rng):
    outline = []
    for start, end in zip(corners, corners[1:] + corners[:1]):
        key = tuple(sorted((start, end)))
        if key not in edges:
            (ax, ay), (bx, by) = key
            dx, dy = bx - ax, by - ay
            bend = rng.uniform(-0.12, 0.12)
            edges[key] = (key[0], *(
                (round(ax + dx * t - dy * bend * 4 * t * (1 - t)),
                 round(ay + dy * t + dx * bend * 4 * t * (1 - t)))
                for t in (rng.uniform(.22, .36), rng.uniform(.62, .78))
            ), key[1])
        edge = edges[key]
        outline.extend(edge[:-1] if start == key[0] else edge[:0:-1])
    return tuple(outline)


def make_map():
    lands = []
    indices = {}
    continents = []
    rng = random.Random(618)
    vertices = {}
    edges = {}

    def vertex(column, row):
        cell = (column, row)
        if cell not in vertices:
            vertices[cell] = (
                MAP_ORIGIN[0] + column * TILE_WIDTH + rng.randint(-6, 6),
                MAP_ORIGIN[1] + row * TILE_HEIGHT + rng.randint(-6, 6),
            )
        return vertices[cell]

    for (west, north), rows in CONTINENTS:
        first = len(lands)
        for row, (left, right) in enumerate(rows, north):
            for column in range(west + left, west + right + 1):
                corners = (vertex(column, row), vertex(column + 1, row),
                           vertex(column + 1, row + 1), vertex(column, row + 1))
                outline = land_outline(corners, edges, rng)
                indices[column, row] = len(lands)
                minerals = tuple(sorted(random.sample(range(len(MINERALS)), random.randint(1, 3))))
                center = tuple(sum(point[axis] for point in corners) // 4 for axis in (0, 1))
                lands.append(Land(outline, center, set(), minerals=minerals))
        continents.append(range(first, len(lands)))

    for (column, row), index in indices.items():
        for cell in ((column + 1, row), (column, row + 1)):
            if cell in indices:
                neighbor = indices[cell]
                lands[index].neighbors.add(neighbor)
                lands[neighbor].neighbors.add(index)

    def distance(pair):
        start, end = (pygame.Vector2(lands[index].center) for index in pair)
        return start.distance_squared_to(end)

    def crosses_land(a, b):
        start = pygame.Vector2(lands[a].center)
        end = pygame.Vector2(lands[b].center)
        steps = int(start.distance_to(end) / 4)
        for step in range(1, steps):
            point = start.lerp(end, step / steps)
            column = int((point.x - MAP_ORIGIN[0]) // TILE_WIDTH)
            row = int((point.y - MAP_ORIGIN[1]) // TILE_HEIGHT)
            for x in range(column - 1, column + 2):
                for y in range(row - 1, row + 2):
                    index = indices.get((x, y))
                    if index is not None and index not in (a, b):
                        if contains(lands[index].polygon, point):
                            return True
        return False

    crossings = []
    for i, continent in enumerate(continents):
        for other in continents[i + 1:]:
            a, b = min(((a, b) for a in continent for b in other), key=distance)
            if crosses_land(a, b):
                continue
            crossings.append((a, b))
            lands[a].neighbors.add(b)
            lands[b].neighbors.add(a)
    return lands, tuple(crossings)


def draw_mineral(surface, mineral, center):
    x, y = center
    black = (0, 0, 0)
    if mineral < 3:
        direction = 1 if mineral == 2 else -1
        points = ((x, y + direction * 4),
                  (x - 4, y - direction * 3), (x + 4, y - direction * 3))
        pygame.draw.polygon(surface, black, points, 0 if mineral == 1 else 1)
    elif mineral == 3:
        pygame.draw.rect(surface, black, (x - 3, y - 3, 7, 7))
    else:
        pygame.draw.circle(surface, black, center, 4)


def draw_building_icon(surface, building, center, color=BLACK):
    x, y = center
    if building == "矿井":
        pygame.draw.line(surface, color, (x - 5, y - 4), (x + 5, y - 4), 2)
        pygame.draw.line(surface, color, (x, y - 4), (x, y + 4), 2)
        pygame.draw.lines(surface, color, False, ((x - 3, y + 1), (x, y + 4),
                                                   (x + 3, y + 1)), 2)
    else:
        pygame.draw.line(surface, color, (x - 4, y + 5), (x + 2, y - 3), 2)
        pygame.draw.lines(surface, color, False, ((x - 3, y - 5), (x + 1, y - 4),
                                                   (x + 5, y - 1), (x + 6, y + 2)), 2)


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
        self.mineral_totals = {owner: [0] * len(MINERALS)
                               for owner in range(PLAYER, PLAYER + enemy_count + 1)}
        self.reserves = dict.fromkeys(self.mineral_totals, 0)
        self.overload_since = {}
        self.power_plants = dict.fromkeys(self.mineral_totals, 0)
        self.factories = dict.fromkeys(self.mineral_totals, 0)
        self.research_institutes = dict.fromkeys(self.mineral_totals, 0)
        self.technology_progress = dict.fromkeys(self.mineral_totals, 0)
        self.technology_levels = {owner: dict.fromkeys(TECHNOLOGIES, 0)
                                  for owner in self.mineral_totals}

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
        minerals = self.mineral_totals[self.side]
        self.update_overload(self.side)
        powered = not self.power_stopped(self.side)
        if powered:
            self.technology_progress[self.side] += self.research_institutes[self.side]
        for land in self.lands:
            land.ready = 0
            if land.owner == self.side:
                if land.has_mine:
                    for mineral in land.minerals:
                        minerals[mineral] += 1 + (land.has_mining_site and powered)
                if self.round >= 4:
                    self.reserves[self.side] += 5
                land.ready = land.troops

    def power(self, owner):
        demand = self.factories[owner] + self.research_institutes[owner]
        for land in self.lands:
            if land.owner == owner:
                demand += land.has_mining_site
        return self.power_plants[owner], demand

    def update_overload(self, owner):
        supply, demand = self.power(owner)
        if demand > supply:
            self.overload_since.setdefault(owner, self.round)
        else:
            self.overload_since.pop(owner, None)

    def power_stopped(self, owner):
        return owner in self.overload_since and self.round - self.overload_since[owner] >= 2

    def active_troops(self, owner):
        return sum(land.troops for land in self.lands if land.owner == owner)

    def deploy(self, owner, index, amount):
        if self.side != owner:
            return "请在自己的回合部署。"
        if index is None or self.lands[index].owner != owner:
            return "请先在地图上选中自己的领地。"
        if not 1 <= amount <= self.reserves[owner]:
            return "请输入有效数量，且不能超过预备役。"
        self.reserves[owner] -= amount
        self.lands[index].troops += amount
        self.lands[index].ready += amount
        return None

    def build(self, owner, index, building, quantity=1, *, batch=False):
        if self.side != owner:
            return "请在自己的回合建造。"
        if building not in BUILDING_COSTS:
            return "此建筑尚未开放。"
        if quantity < 1:
            return "请输入有效的建造数量。"
        sites = []
        if building in ("矿井", "采矿场"):
            attribute = "has_mine" if building == "矿井" else "has_mining_site"
            selected_owned = index is not None and self.lands[index].owner == owner
            if quantity == 1 and building == "采矿场" and not selected_owned and not batch:
                return "请先在地图上选中自己的领地。"
            if selected_owned and not getattr(self.lands[index], attribute):
                sites.append(self.lands[index])
            elif selected_owned and not batch:
                return f"这块领地已经建有{building}。"
            if batch or not selected_owned:
                sites.extend(land for site, land in enumerate(self.lands)
                             if site != index and land.owner == owner and not getattr(land, attribute))
            if len(sites) < quantity:
                return f"可建造{building}的己方领地不足。"
        stock = self.mineral_totals[owner]
        cost = tuple(needed * quantity for needed in BUILDING_COSTS[building])
        if any(available < needed for available, needed in zip(stock, cost)):
            return "矿物库存不足。"
        for mineral, needed in enumerate(cost):
            stock[mineral] -= needed
        if building == "电厂":
            self.power_plants[owner] += quantity
        elif building == "工厂":
            self.factories[owner] += quantity
        elif building == "研究所":
            self.research_institutes[owner] += quantity
        else:
            for land in sites[:quantity]:
                setattr(land, attribute, True)
        self.update_overload(owner)
        return None

    def research(self, owner, technology):
        if self.side != owner:
            return "请在自己的回合研发。"
        levels = self.technology_levels[owner]
        level = levels[technology]
        if level == len(TECHNOLOGY_COSTS):
            return "该技术已达到最高等级。"
        cost = TECHNOLOGY_COSTS[level] * PROGRESS_UNITS
        if self.technology_progress[owner] < cost:
            return "技术推进不足。"
        self.technology_progress[owner] -= cost
        levels[technology] += 1
        return None

    def build_mines(self, owner):
        if self.side != owner:
            return 0
        count = 0
        for index, land in enumerate(self.lands):
            if land.owner == owner and not land.has_mine:
                self.build(owner, index, "矿井")
                count += 1
        return count

    def end_turn(self):
        active = sorted({land.owner for land in self.lands if land.owner})
        next_side = next((owner for owner in active if owner > self.side), None)
        if next_side is None:
            next_side = active[0]
            self.round += 1
        self.side = next_side
        self.begin_turn()

    def capture(self, land):
        previous = land.owner
        land.owner, land.troops, land.ready = self.side, 0, 0
        self.update_overload(self.side)
        if previous:
            self.update_overload(previous)

    def attack_percent(self, owner):
        return ATTACK_STRENGTH_PERCENT[self.technology_levels[owner]["进攻"]]

    def defense_percent(self, owner):
        return DEFENSE_STRENGTH_PERCENT[self.technology_levels[owner]["防御"]]

    def minimum_attackers(self, target):
        if not target.owner:
            return 1
        defense = target.troops * self.defense_percent(target.owner)
        return defense // self.attack_percent(self.side) + 1

    def move(self, source, target, amount=None):
        a, b = self.lands[source], self.lands[target]
        if a.owner != self.side or not a.ready or target not in a.neighbors:
            return "请选择有可移动兵力的领地，再点相邻领地。"
        amount = a.ready if amount is None else amount
        if not 1 <= amount <= a.ready:
            return "派兵数量必须在 1W 和当前可移动兵力之间。"
        if b.owner not in (0, self.side) and amount < self.minimum_attackers(b):
            return "进攻折算兵力必须严格多于守军折算兵力。"
        if b.owner != self.side:
            self.capture(b)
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
        minimum = self.minimum_attackers(land)
        if total < minimum:
            return f"考虑攻防技术后，合攻至少需要 {minimum}W 兵力。"
        self.capture(land)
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
        self.build_mines(self.side)
        sites = sorted(
            (index for index, land in enumerate(self.lands)
             if land.owner == self.side and not land.has_mining_site),
            key=lambda index: -len(self.lands[index].minerals),
        )
        supply, demand = self.power(self.side)
        if sites and supply <= demand and not self.build(self.side, None, "电厂"):
            supply += 1
        for index in sites[:max(0, supply - demand)]:
            if self.build(self.side, index, "采矿场"):
                break
        targets = [i for i, land in enumerate(self.lands) if land.owner not in (0, self.side)]
        if not targets:
            return
        if self.reserves[self.side]:
            distance = distances(self.lands, targets)
            front = min((i for i, land in enumerate(self.lands) if land.owner == self.side),
                        key=distance.__getitem__)
            self.deploy(self.side, front, self.reserves[self.side])
        for target in sorted(targets, key=lambda i: (self.lands[i].troops, i)):
            sources = self.attack_sources(target)
            if (len(sources) >= 2 and max(self.lands[i].ready for i in sources)
                    < self.minimum_attackers(self.lands[target])):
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
            self.expand_from(index, distance)
            if self.winner():
                return

    def expand_from(self, index, distance):
        land = self.lands[index]
        candidates = sorted(
            (target for target in land.neighbors if self.lands[target].owner != self.side),
            key=lambda target: (self.lands[target].owner == 0, distance[target], target),
        )
        remaining = land.ready
        orders = []
        for target in candidates:
            minimum = self.minimum_attackers(self.lands[target])
            if minimum <= remaining:
                orders.append((target, minimum))
                remaining -= minimum

        if orders:
            extra, remainder = divmod(remaining, len(orders))
            for position, (target, minimum) in enumerate(orders):
                self.move(index, target, minimum + extra + (position < remainder))
            return

        closer = (target for target in land.neighbors
                  if self.lands[target].owner == self.side and distance[target] < distance[index])
        target = min(closer, key=lambda target: (distance[target], target), default=None)
        if target is not None:
            self.move(index, target)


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
        self.technology_open = False
        self.technology_section = "矿物"
        self.building_notice = ""
        self.technology_quantity = ""
        self.batch_building = None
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
        size = 14
        while size > 12 and self.font(size, "number").size(number)[0] > 41:
            size -= 1
        value = self.font(size, "number").render(number, True, WHITE)
        unit = self.font(10, "number").render("W", True, light)
        width = value.get_width() + unit.get_width() + 3
        badge = pygame.Rect(x - (width + 12) // 2, y - 8, width + 12, 16)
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
    mineral_tab = pygame.Rect(32, 87, 120, 42)
    building_tab = pygame.Rect(164, 87, 120, 42)
    power_tab = pygame.Rect(296, 87, 120, 42)
    troops_tab = pygame.Rect(428, 87, 120, 42)
    research_tab = pygame.Rect(560, 87, 120, 42)
    research_buttons = tuple(pygame.Rect(838, 215 + row * 62, 120, 42)
                             for row in range(len(TECHNOLOGIES)))
    deploy_button = pygame.Rect(838, 680, 120, 42)
    technology_back_button = pygame.Rect(1720, 30, 168, 42)
    construction_buttons = tuple(pygame.Rect(838, 215 + row * 62, 120, 42)
                                 for row in range(len(BUILDINGS)))
    batch_buttons = tuple(pygame.Rect(970, 215 + row * 62, 140, 42)
                          for row in range(len(BUILDINGS)))
    batch_confirm_button = pygame.Rect(660, 675, 140, 42)
    batch_cancel_button = pygame.Rect(812, 675, 120, 42)
    technology_button = pygame.Rect(30, 1025, 108, 42)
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

    def draw_technology(self):
        self.screen.fill(WHITE)
        self.label("科技", (32, 20), 38, style="bold")
        self.button(self.technology_back_button, "返回地图", False)
        self.button(self.mineral_tab, "矿物", self.technology_section == "矿物")
        self.button(self.building_tab, "建筑", self.technology_section == "建筑")
        self.button(self.power_tab, "电力", self.technology_section == "电力")
        self.button(self.troops_tab, "兵力", self.technology_section == "兵力")
        self.button(self.research_tab, "技术", self.technology_section == "技术")
        if self.technology_section == "技术":
            self.draw_research()
            return
        if self.technology_section == "建筑":
            self.draw_buildings()
            return
        if self.technology_section == "电力":
            self.draw_power()
            return
        if self.technology_section == "兵力":
            self.draw_reserves()
            return

        self.label("阵营", (52, 164), 22, style="bold")
        for mineral, name in enumerate(MINERALS):
            x = 365 + mineral * 140
            draw_mineral(self.screen, mineral, (x - 24, 181))
            self.label(name, (x + 4, 181), 22, center=True, style="bold")
        for owner, totals in self.match.mineral_totals.items():
            y = 211 + (owner - PLAYER) * 53
            pygame.draw.rect(self.screen, (242, 246, 252), (32, y, 988, 46), border_radius=6)
            name = f"{self.nickname}（己方）" if owner == PLAYER else f"敌军 {owner - 1}"
            self.label(name, (52, y + 9), 21, FACTION_COLORS[owner - 1][0],
                       style="bold", max_width=240)
            for mineral, count in enumerate(totals):
                self.label(str(count), (365 + mineral * 140, y + 23), 22,
                           center=True, style="number")

    def draw_power(self):
        for x, label in zip((52, 340, 530, 720, 930),
                            ("阵营", "总电力", "已使用电力", "使用比率", "状态")):
            self.label(label, (x, 164), 22, style="bold")
        for owner in self.match.reserves:
            y = 215 + (owner - PLAYER) * 53
            supply, demand = self.match.power(owner)
            ratio = demand / supply if supply else (float("inf") if demand else 0)
            color = ((115, 50, 154) if ratio > 1 else RED if ratio > .7 else
                     (143, 103, 0) if ratio >= .3 else (28, 122, 68))
            name = self.nickname if owner == PLAYER else f"敌军 {owner - 1}"
            self.label(name, (52, y), 22, max_width=260)
            self.label(str(supply), (340, y), 22)
            self.label(str(demand), (530, y), 22)
            percent = "∞" if ratio == float("inf") else f"{ratio:.0%}"
            self.label(percent, (720, y), 22, color, style="bold")
            if ratio > 1:
                if self.match.power_stopped(owner):
                    status = "超负荷 · 用电建筑已停工"
                else:
                    left = 2 - (self.match.round - self.match.overload_since[owner])
                    status = f"超负荷 · {left} 回合后停工"
                self.label(status, (930, y), 22, color)

    def draw_reserves(self):
        for x, label in zip((52, 340, 530, 720), ("阵营", "总兵力", "现役兵力", "预备役")):
            self.label(label, (x, 164), 22, style="bold")
        for owner, reserves in self.match.reserves.items():
            y = 215 + (owner - PLAYER) * 53
            name = self.nickname if owner == PLAYER else f"敌军 {owner - 1}"
            active = self.match.active_troops(owner)
            self.label(name, (52, y), 22, max_width=260)
            for x, count in zip((340, 530, 720), (active + reserves, active, reserves)):
                self.label(f"{count}W", (x, y), 22)
        target = f"领地 {self.selected + 1}" if self.selected is not None else "请先在地图上选中己方领地"
        self.label(f"{target} · 键盘输入部署数量（W）", (52, 686), 21)
        self.label(self.technology_quantity or "0", (720, 686), 22)
        self.button(self.deploy_button, "部署")
        self.label(self.building_notice, (52, 738), 21)

    def draw_research(self):
        progress = self.match.technology_progress[PLAYER]
        institutes = self.match.research_institutes[PLAYER]
        production = 0 if self.match.power_stopped(PLAYER) else institutes
        self.label(f"技术推进 {progress / PROGRESS_UNITS:.1f} · "
                   f"研究所 {institutes} 座 · 每回合 +{production / PROGRESS_UNITS:.1f}",
                   (32, 158), 22)
        for row, (technology, button) in enumerate(zip(TECHNOLOGIES, self.research_buttons)):
            y = 211 + row * 62
            pygame.draw.rect(self.screen, (242, 246, 252), (32, y, 956, 50), border_radius=6)
            level = self.match.technology_levels[PLAYER][technology]
            self.label(technology, (52, y + 11), 21, style="bold")
            self.label(f"等级 {level} / {len(TECHNOLOGY_COSTS)}", (240, y + 11), 21)
            if technology == "进攻":
                percent = self.match.attack_percent(PLAYER)
                self.label(f"进攻兵力 {percent}%", (650, y + 11), 20)
            elif technology == "防御":
                percent = self.match.defense_percent(PLAYER)
                self.label(f"防御兵力 {percent}%", (650, y + 11), 20)
            if level < len(TECHNOLOGY_COSTS):
                cost = TECHNOLOGY_COSTS[level]
                self.label(f"下一级需要 {cost} 技术推进", (440, y + 11), 20)
                self.button(button, "研发", self.match.side == PLAYER
                            and progress >= cost * PROGRESS_UNITS)
            else:
                self.label("已满级", (440, y + 11), 20)
        self.label(self.building_notice, (32, 540), 21)

    def draw_buildings(self):
        land = self.match.lands[self.selected] if self.selected is not None else None
        owned = land is not None and land.owner == PLAYER
        selection = f"已选领地 {self.selected + 1}" if owned else "单独建造采矿场时，请先在地图上选中自己的领地"
        self.label(selection, (32, 158), 22)
        details = {
            "矿井": "免费 · 每块己方领地可建 1 座",
            "采矿场": "1 铁、2 铜、1 铝 · 本地每种矿物产量 +1 · 用电 1",
            "电厂": "每座 2 铁、1 铜、1 铝、1 煤 · 发电 1",
            "工厂": "2 铁、1 铜、4 铝、3 煤、3 石油 · 用电 1",
            "研究所": "2 铁、1 铜、1 铝、1 煤、2 石油 · 用电 1 · 每回合 +0.2 技术推进",
        }
        for row, building in enumerate(BUILDINGS):
            y = 211 + row * 62
            pygame.draw.rect(self.screen, (242, 246, 252), (32, y, 1098, 50), border_radius=6)
            self.label(building, (79, y + 11), 21, style="bold")
            if building in ("矿井", "采矿场"):
                draw_building_icon(self.screen, building, (56, y + 25))
            self.label(details.get(building, "尚未开放"), (220, y + 11), 20)
            available = building in BUILDING_COSTS and self.match.side == PLAYER
            self.button(self.construction_buttons[row], "建造", available)
            self.button(self.batch_buttons[row], "批量建造", available)
        self.label(self.building_notice, (32, 601), 21)
        if self.batch_building:
            self.label(f"批量建造{self.batch_building} · 键盘输入数量", (32, 683), 22)
            pygame.draw.rect(self.screen, (242, 246, 252), (470, 675, 176, 42), border_radius=6)
            self.label(self.technology_quantity, (486, 683), 22)
            self.button(self.batch_confirm_button, "确认建造")
            self.button(self.batch_cancel_button, "取消", False)

    def draw_faction_totals(self):
        self.label("总兵力", (32, 89), 18, style="bold")
        self.label("总领地", (32, 109), 16, style="bold")
        land_totals = dict.fromkeys(self.match.reserves, 0)
        for land in self.match.lands:
            if land.owner:
                land_totals[land.owner] += 1
        for owner, reserves in self.match.reserves.items():
            name = f"{self.nickname}（己方）" if owner == PLAYER else f"敌军 {owner - 1}"
            color = FACTION_COLORS[owner - 1][0]
            x = 112 + (owner - PLAYER) * 208
            self.label(f"{name}  {self.match.active_troops(owner) + reserves}W", (x, 89), 18, color,
                       style="bold", max_width=196)
            self.label(f"{land_totals[owner]} 块", (x, 109), 16, color)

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
            x, y = land.center
            if land.owner:
                color, accent = FACTION_COLORS[land.owner - 1]
                self.draw_troop_count(land.troops, (x, y - 5), color, accent)
            for slot, mineral in enumerate(land.minerals):
                offset = 12 * slot - 6 * (len(land.minerals) - 1)
                draw_mineral(self.screen, mineral, (x + offset, y + 8 if land.owner else y))
            if land.has_mine:
                draw_building_icon(self.screen, "矿井", (x - 6 if land.has_mining_site else x, y + 17), RED)
            if land.has_mining_site:
                draw_building_icon(self.screen, "采矿场", (x + 6 if land.has_mine else x, y + 17), RED)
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
            self.draw_faction_totals()
        else:
            self.label("选择一块土地作为起点", (32, 59))
        for mineral, name in enumerate(MINERALS):
            x = 720 + mineral * 79
            draw_mineral(self.screen, mineral, (x, 43))
            self.label(name, (x + 11, 32), 17)
        self.label("蓝色：己方    敌军按颜色编号    虚线：海上通路", (1370, 31), 17)

        pygame.draw.rect(self.screen, (242, 246, 252), (0, 1010, WIDTH, 70))
        self.button(self.technology_button, "科技", False)
        self.label(self.notice, (154, 1031), 21, max_width=1028)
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
            self.technology_section = "矿物"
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
            self.technology_open = False
            self.enemy_at = None
        return winner

    def map_click(self, position):
        if (self.split_target is None or self.split_target < 0) and self.technology_button.collidepoint(position):
            self.technology_open = True
            self.building_notice = ""
            self.technology_quantity = ""
            return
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
                self.back_button, self.technology_button, self.technology_back_button,
                self.mineral_tab, self.building_tab, self.power_tab, self.troops_tab,
                self.deploy_button, self.research_tab, *self.construction_buttons, *self.research_buttons,
                *self.batch_buttons, self.batch_confirm_button, self.batch_cancel_button,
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
        elif self.technology_open:
            self.handle_technology_event(event)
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

    def handle_technology_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.batch_building:
                    self.close_batch()
                else:
                    self.technology_open = False
            elif self.batch_building and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.confirm_batch()
            elif self.batch_building or self.technology_section == "兵力":
                if event.key == pygame.K_BACKSPACE:
                    self.technology_quantity = self.technology_quantity[:-1]
                elif getattr(event, "unicode", "") in tuple("0123456789"):
                    self.technology_quantity = (self.technology_quantity + event.unicode)[:9]
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        position = event.pos
        if self.technology_back_button.collidepoint(position):
            self.close_batch()
            self.technology_open = False
            return
        for tab, section in ((self.mineral_tab, "矿物"), (self.building_tab, "建筑"),
                             (self.power_tab, "电力"), (self.troops_tab, "兵力"),
                             (self.research_tab, "技术")):
            if tab.collidepoint(position):
                self.technology_section = section
                self.close_batch()
                self.building_notice = ""
                return
        if self.technology_section == "兵力" and self.deploy_button.collidepoint(position):
            amount = int(self.technology_quantity or "0")
            error = self.match.deploy(PLAYER, self.selected, amount)
            self.building_notice = error or f"已部署 {amount}W 预备役。"
            if not error:
                self.technology_quantity = ""
        elif self.technology_section == "技术":
            for technology, button in zip(TECHNOLOGIES, self.research_buttons):
                if button.collidepoint(position):
                    error = self.match.research(PLAYER, technology)
                    level = self.match.technology_levels[PLAYER][technology]
                    self.building_notice = error or f"已研发{technology} {level} 级。"
                    break
        elif self.technology_section == "建筑":
            if self.batch_building:
                if self.batch_confirm_button.collidepoint(position):
                    self.confirm_batch()
                elif self.batch_cancel_button.collidepoint(position):
                    self.close_batch()
                return
            for building, single, batch in zip(BUILDINGS, self.construction_buttons, self.batch_buttons):
                if single.collidepoint(position):
                    self.construct(building)
                    break
                if batch.collidepoint(position):
                    if building in BUILDING_COSTS:
                        self.batch_building = building
                        self.technology_quantity = ""
                        self.building_notice = ""
                    else:
                        self.building_notice = "此建筑尚未开放。"
                    break

    def close_batch(self):
        self.batch_building = None
        self.technology_quantity = ""

    def confirm_batch(self):
        quantity = int(self.technology_quantity or "0")
        if self.construct(self.batch_building, quantity, batch=True):
            self.close_batch()

    def construct(self, building, quantity=1, *, batch=False):
        error = self.match.build(PLAYER, self.selected, building, quantity, batch=batch)
        self.building_notice = error or f"已建造 {quantity} 座{building}。"
        return error is None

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

    def start_background_music(self):
        if not BACKGROUND_MUSIC.is_file():
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(str(BACKGROUND_MUSIC))
            pygame.mixer.music.set_volume(0.25)
            pygame.mixer.music.play(-1)
        except pygame.error as error:
            print(f"《BLOODSEEKER》播放失败：{error}")

    def run(self):
        self.start_background_music()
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
                elif self.technology_open:
                    self.draw_technology()
                else:
                    self.draw_map()
                if self.paused_at is not None:
                    self.draw_pause()
                self.scene_dirty = False
            self.display.blit(self.screen, (0, 0))
            if not self.technology_open:
                self.draw_fps()
            pygame.display.flip()
            self.count_frame(pygame.time.get_ticks())
        self.save_nickname()
        pygame.quit()


if __name__ == "__main__":
    Game().run()
