import os
import random
import sys
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_MOUSE_FOCUS_CLICKTHROUGH", "1")
try:
    import pygame
except ModuleNotFoundError as error:
    if error.name != "pygame" or __name__ != "__main__":
        raise
    script = Path(__file__).resolve()
    virtual_env = script.parent / ".venv"
    python_path = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    interpreter = virtual_env / python_path
    if interpreter.is_file() and Path(sys.prefix).resolve() != virtual_env.resolve():
        os.execv(str(interpreter), [str(interpreter), str(script), *sys.argv[1:]])
    raise SystemExit("找不到 Pygame。请在游戏的 Python 环境中运行 python -m pip install pygame。") from None


WIDTH, HEIGHT = 1920, 1080
FRAME_RATE = 60
FRAME_INTERVAL = 1000 // FRAME_RATE
FPS_BADGE = pygame.Rect(WIDTH - 149, 20, 119, 36)
WHITE = (255, 255, 255)
BLACK = (22, 24, 28)
BLUE = (30, 79, 164)
RED = (157, 50, 51)
SEA = (229, 239, 247)
VIEWPORT_PURPLE = (133, 48, 189)
UI_TEXT = (231, 241, 251)
UI_MUTED = (157, 185, 205)
UI_DIM = (105, 134, 157)
UI_ACCENT = (91, 226, 226)
UI_PANEL = (15, 30, 47)
UI_FIELD = (10, 23, 38)
UI_BORDER = (42, 68, 92)
UI_WARNING = (255, 189, 115)
UI_DANGER = (255, 143, 152)
PLAYER = 1
FACTION_COLORS = (
    (BLUE, (194, 219, 255)), (RED, (255, 205, 199)),
    ((108, 57, 153), (228, 207, 249)), ((144, 76, 20), (255, 219, 182)),
    ((29, 109, 88), (185, 233, 210)), ((143, 53, 103), (251, 205, 229)),
    ((88, 95, 32), (223, 230, 164)),
)
MAX_ENEMIES = len(FACTION_COLORS) - 1
DEFAULT_NICKNAME = "玩家"
NICKNAME_LIMIT = 12
BUILDINGS = ("矿井", "采矿场", "电厂", "工厂", "铁路", "研究所")
PROGRESS_UNITS = 5  # 每单位等于 0.2 技术推进
RESEARCH_INSTITUTE_OUTPUT = 1
TECHNOLOGY_COSTS = (4, 9, 14, 24, 39)  # 以技术推进单位计
TECH_TABLE_LEFT = 88
TECH_TABLE_WIDTH = WIDTH - 2 * TECH_TABLE_LEFT
TECH_TABLE_TOP, TECH_TABLE_STEP = 280, 68
CONSTRUCTION_ROW_TOP, CONSTRUCTION_ROW_STEP = 378, 69
RESEARCH_ROW_TOP, RESEARCH_ROW_STEP = 396, 88
NICKNAME_FILE = Path(__file__).resolve().with_name("cf_nickname.txt")
BACKGROUND_MUSIC = Path(__file__).resolve().parent / "assets" / "BLOODSEEKER.mp3"


@dataclass(frozen=True)
class MineralGroup:
    name: str
    map_color: tuple
    panel_color: tuple
    minerals: tuple


MINERAL_GROUPS = (
    MineralGroup("基础资源", (28, 87, 179), (109, 185, 255), ("铁", "铜", "铝", "煤")),
    MineralGroup("进阶资源", (108, 52, 171), (199, 158, 255), ("锡", "镍", "钨", "铬", "锌", "锰", "铀")),
    MineralGroup("特殊矿物", (25, 111, 65), (107, 220, 151), ("硅", "磷", "硫", "石油")),
    MineralGroup("气体资源", (174, 45, 62), (255, 133, 147), ("氢", "氦", "氧", "氮")),
)
MINERALS = tuple(name for group in MINERAL_GROUPS for name in group.minerals)
MINERAL_INDEX = {name: index for index, name in enumerate(MINERALS)}
MINERAL_COLORS = tuple((group.map_color, group.panel_color)
                       for group in MINERAL_GROUPS for _ in group.minerals)
MIN_DEPOSITS, MAX_DEPOSITS = 5, 10


def mineral_amounts(amounts):
    return tuple(amounts.get(name, 0) for name in MINERALS)


BUILDING_COSTS = {
    "矿井": mineral_amounts({}),
    "采矿场": mineral_amounts({"铁": 1, "铜": 2, "铝": 1}),
    "电厂": mineral_amounts({"铁": 2, "铜": 1, "铝": 1, "煤": 1}),
    "工厂": mineral_amounts({"铁": 5, "铜": 4, "铝": 4, "煤": 5, "石油": 4}),
    "研究所": mineral_amounts({"铁": 2, "铜": 1, "铝": 1, "煤": 1, "石油": 2}),
}


@dataclass(frozen=True)
class Technology:
    factories_per_level: int
    strength_per_level: int
    effect: str
    materials_per_level: tuple


@dataclass(frozen=True)
class ResearchRequirements:
    factories: int
    institutes: int
    progress: int
    materials: tuple


TECHNOLOGIES = {
    "进攻": Technology(1, 20, "进攻兵力 +{}%", mineral_amounts({"铁": 2, "铜": 1, "铝": 1})),
    "防御": Technology(2, 30, "防御兵力 +{}%", mineral_amounts({"铁": 3, "铝": 1, "煤": 1})),
    "通用战力": Technology(3, 10, "攻防兵力各 +{}%", mineral_amounts({"铁": 1, "铜": 2, "铝": 1, "石油": 1})),
    "运输": Technology(4, 2, "第 4 回合起每块领地预备役 +{}W", mineral_amounts({"铁": 2, "铜": 1, "煤": 1, "石油": 2})),
    "矿业": Technology(5, 1, "矿井每种矿物产量 +{}", mineral_amounts({"铁": 2, "铜": 1, "煤": 2, "石油": 1})),
}


def format_minerals(quantities):
    return "、".join(f"{amount} {mineral}" for mineral, amount in zip(MINERALS, quantities) if amount)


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
    bounds: pygame.Rect = field(init=False)

    def __post_init__(self):
        xs, ys = zip(*self.polygon)
        self.bounds = pygame.Rect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


# Each continent has an origin and inclusive column spans from north to south.
CONTINENTS = (
    ((1, 0), ((5, 16), (3, 19), (2, 20), (1, 21), (0, 22), (0, 22), (0, 21), (1, 20),
              (2, 20), (2, 19), (3, 18), (4, 18), (5, 17), (6, 16), (7, 15), (8, 14))),
    ((9, 22), ((3, 11), (2, 13), (1, 14), (0, 15), (0, 15), (0, 14),
               (1, 13), (1, 13), (2, 12), (3, 11), (4, 10), (5, 9))),
    ((33, 0), ((9, 21), (5, 25), (4, 27), (3, 28), (2, 29), (1, 29), (1, 28), (1, 29),
               (2, 28), (3, 27), (4, 26), (5, 23), (6, 21), (7, 19), (9, 17), (11, 14))),
    ((34, 22), ((3, 12), (1, 14), (0, 15), (0, 16), (1, 15), (2, 15), (2, 14),
                (3, 14), (3, 13), (4, 13), (5, 12), (6, 11), (7, 10))),
    ((56, 24), ((5, 10), (3, 12), (2, 14), (1, 15), (0, 15),
                (0, 14), (1, 13), (2, 12), (4, 11), (6, 9))),
)
TILE_WIDTH, TILE_HEIGHT = 44, 42
NORTH, EAST, SOUTH, WEST = range(4)
MAP_VIEW = pygame.Rect(0, 132, WIDTH, 878)
MINIMAP_AREA = pygame.Rect(WIDTH - 368, MAP_VIEW.top + 16, 348, 184)
ZOOM_FACTOR = 1.15
MIN_ZOOM_STEP, MAX_ZOOM_STEP = -2, 7


def map_bounds(lands):
    return lands[0].bounds.unionall([land.bounds for land in lands[1:]]).inflate(48, 48)


def fit_map(bounds, area):
    scale = min(area.width / bounds.width, area.height / bounds.height)
    rect = pygame.Rect(0, 0, round(bounds.width * scale), round(bounds.height * scale))
    rect.center = area.center

    def project(point):
        x, y = point
        return (rect.left + round((x - bounds.left) * scale),
                rect.top + round((y - bounds.top) * scale))

    return rect, scale, project


def curved_border(start, end, coast_corner, rng):
    ax, ay = start
    bx, by = end
    samples = (0.25, 0.5, 0.75)
    if coast_corner is not None:
        cx, cy = coast_corner
        middle = ((round((1 - t) ** 2 * ax + 2 * t * (1 - t) * cx + t ** 2 * bx),
                   round((1 - t) ** 2 * ay + 2 * t * (1 - t) * cy + t ** 2 * by)) for t in samples)
    else:
        dx, dy = bx - ax, by - ay
        bend_a, bend_b = rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18)
        offsets = (3 * (1 - t) * t * ((1 - t) * bend_a + t * bend_b) for t in samples)
        middle = ((round(ax + t * dx - bend * dy), round(ay + t * dy + bend * dx))
                  for t, bend in zip(samples, offsets))
    return tuple(dict.fromkeys((start, *middle, end)))


def land_outline(corners, edges, rng):
    outline = []
    borders = []
    for (incoming, outgoing, coast_corner), (next_incoming, _, _) in zip(corners, corners[1:] + corners[:1]):
        for start, end, control in ((incoming, outgoing, coast_corner), (outgoing, next_incoming, None)):
            if start == end:
                continue
            key = tuple(sorted((start, end)))
            if key not in edges:
                edges[key] = curved_border(*key, control, rng)
            edge = edges[key]
            outline.extend(edge[:-1] if start == key[0] else edge[:0:-1])
            borders.append(key)
    return tuple(outline), borders


@lru_cache(maxsize=1)
def map_layout():
    cells = []
    continents = []
    for (west, north), rows in CONTINENTS:
        first = len(cells)
        for row, (left, right) in enumerate(rows, north):
            cells.extend((column, row) for column in range(west + left, west + right + 1))
        continents.append(range(first, len(cells)))
    indices = {cell: i for i, cell in enumerate(cells)}

    rng = random.Random(618)
    edges = {}
    border_owners = {}
    lands = []

    @lru_cache(maxsize=None)
    def junction(column, row):
        x = column * TILE_WIDTH + rng.randint(-6, 6)
        y = row * TILE_HEIGHT + rng.randint(-6, 6)
        occupied = sum((column + dx, row + dy) in indices for dx in (-1, 0) for dy in (-1, 0))
        if occupied >= 3:
            # Give two opposite cells a common border by splitting the four-way junction.
            dx = rng.choice((-1, 1)) * rng.randint(6, 9)
            dy = rng.randint(6, 9)
            north, south = (x + dx, y - dy), (x - dx, y + dy)
            east, west = (north, south) if dx > 0 else (south, north)
            return (x, y), (north, east, south, west), None
        if occupied == 1:
            radius = rng.randint(7, 12)
            directions = ((x, y - radius), (x + radius, y), (x, y + radius), (x - radius, y))
            return (x, y), directions, (x, y)
        return (x, y), ((x, y),) * 4, None

    for index, (column, row) in enumerate(cells):
        corner_sides = ((column, row, SOUTH, EAST), (column + 1, row, WEST, SOUTH),
                        (column + 1, row + 1, NORTH, WEST), (column, row + 1, EAST, NORTH))
        corners = []
        anchors = []
        for x, y, entry, exit_ in corner_sides:
            anchor, points, coast_corner = junction(x, y)
            corners.append((points[entry], points[exit_], coast_corner))
            anchors.append(anchor)
        outline, borders = land_outline(corners, edges, rng)
        center = tuple(sum(point[axis] for point in anchors) // 4 for axis in (0, 1))
        lands.append(Land(outline, center, set()))
        for border in borders:
            neighbor = border_owners.setdefault(border, index)
            if neighbor != index:
                lands[index].neighbors.add(neighbor)
                lands[neighbor].neighbors.add(index)

    def distance(pair):
        a, b = pair
        ax, ay = lands[a].center
        bx, by = lands[b].center
        return (ax - bx) ** 2 + (ay - by) ** 2

    def crosses_land(a, b):
        start = pygame.Vector2(lands[a].center)
        end = pygame.Vector2(lands[b].center)
        steps = int(start.distance_to(end) / 4)
        for step in range(1, steps):
            point = start.lerp(end, step / steps)
            column = int(point.x // TILE_WIDTH)
            row = int(point.y // TILE_HEIGHT)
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
    layout = tuple((land.polygon, land.center, frozenset(land.neighbors)) for land in lands)
    return layout, tuple(crossings)


def make_map():
    layout, crossings = map_layout()
    deposits = range(len(MINERALS))
    required = dict(zip(random.sample(range(len(layout)), len(deposits)), deposits))
    lands = []
    for i, (polygon, center, neighbors) in enumerate(layout):
        minerals = random.sample(deposits, random.randint(MIN_DEPOSITS, MAX_DEPOSITS))
        deposit = required.get(i)
        if deposit is not None and deposit not in minerals:
            minerals[0] = deposit
        lands.append(Land(polygon, center, set(neighbors), minerals=tuple(sorted(minerals))))
    return lands, crossings


# Each icon fits a nine-pixel grid so deposits remain legible on the main map.
MINERAL_GLYPHS = {
    "铁": "........./..#####../.#######./........./........./..#####../.#######./........./.........",
    "铜": "..#####../.##...##./##.....##/#.......#/#...#...#/#.......#/##.....##/.##...##./..#####..",
    "铝": "....#..../...###.../...###.../..#####../..#####../.#######./.#######./#########/.........",
    "煤": "........./...##..../..#####../.#######./#######../########./.########/..#####../.........",
    "锡": ".#######./..#####../...###.../....#..../....#..../....#..../...###.../..#####../.#######.",
    "镍": "..#####../.#######./.#######./.###.###./.###.###./.###.###./..#####../...###.../....#....",
    "钨": "##.....##/##.....##/.##...##./.##...##./..##.##../..#####../...###.../...###.../....#....",
    "铬": "...###.../...###.../...###.../#########/#########/#########/...###.../...###.../...###...",
    "锌": ".....##../....##.../...##..../..##...../.#######./.....##../....##.../...##..../..##.....",
    "锰": "##.....##/###...###/###...###/##.#.#.##/##..#..##/##.....##/##.....##/##.....##/##.....##",
    "铀": "...###.../...###.../....#..../........./..#.#.#../.##...##./###...###/.#.....#./.........",
    "硅": "..#.#.#../..#.#.#../.#######./##.....##/.#..#..#./##.....##/.#######./..#.#.#../..#.#.#..",
    "磷": "#...#...#/.#..#..#./..#.#.#../...###.../#########/...###.../..#.#.#../.#..#..#./#...#...#",
    "硫": "....#..../...#.#.../..#...#../.#.....#./#.......#/.#.....#./..#...#../...#.#.../....#....",
    "石油": "....#..../...###.../...###.../..#####../.#######./.#######./.##.####./..#####../...###...",
    "氢": "........./........./###...###/###...###/#########/###...###/###...###/........./.........",
    "氦": "....#..../..#####../..#...#../..#...#../..#...#../..#####../....#..../....##.../.....##..",
    "氧": "..##...../.#..#..../#....#.../#....#.../.#..#.##./..##.#..#/.....#..#/......##./.........",
    "氮": "........./##..##.../.####.###/........./##..##.../.####.###/........./##..##.../.####.###",
}


@lru_cache(maxsize=38)
def base_mineral_icon(mineral, on_dark):
    color = MINERAL_COLORS[mineral][on_dark]
    icon = pygame.Surface((9, 9), pygame.SRCALPHA)
    for y, row in enumerate(MINERAL_GLYPHS[MINERALS[mineral]].split("/")):
        for x, pixel in enumerate(row):
            if pixel == "#":
                icon.set_at((x, y), color)
    return icon


@lru_cache(maxsize=256)
def mineral_icon(mineral, size, on_dark):
    icon = base_mineral_icon(mineral, on_dark)
    return icon if size == 9 else pygame.transform.scale(icon, (size, size))


def draw_mineral(surface, mineral, center, *, size=9, on_dark=False):
    icon = mineral_icon(mineral, size, on_dark)
    surface.blit(icon, icon.get_rect(center=center))


def mineral_cluster_size(count, rows, icon_size):
    columns = (count + rows - 1) // rows
    return columns * (icon_size + 1) - 1, rows * (icon_size + 1) - 1


@lru_cache(maxsize=2048)
def mineral_cluster(minerals, rows, icon_size, pixel_size=None):
    width, height = mineral_cluster_size(len(minerals), rows, icon_size)
    pixel_width, pixel_height = pixel_size or (width, height)
    cluster = pygame.Surface((pixel_width, pixel_height), pygame.SRCALPHA)
    sx, sy = pixel_width / width, pixel_height / height
    pixel_icon_size = round(icon_size * min(sx, sy))
    spacing = icon_size + 1
    start = 0
    for row in range(rows):
        remaining = rows - row
        count = (len(minerals) - start + remaining - 1) // remaining
        entries = minerals[start:start + count]
        left = (width - (count * spacing - 1)) // 2
        for column, mineral in enumerate(entries):
            icon = mineral_icon(mineral, pixel_icon_size, False)
            cluster.blit(icon, (round((left + column * spacing) * sx), round(row * spacing * sy)))
        start += count
    return cluster


@lru_cache(maxsize=64)
def mineral_cluster_mask(size):
    return pygame.mask.Mask(size, fill=True)


@lru_cache(maxsize=4096)
def mineral_cluster_position(polygon, center, count, owned):
    xs, ys = zip(*polygon)
    left, top = min(xs), min(ys)
    shape = pygame.Surface((max(xs) - left + 1, max(ys) - top + 1), pygame.SRCALPHA)
    pygame.draw.polygon(shape, WHITE, [(x - left, y - top) for x, y in polygon])
    mask = pygame.mask.from_surface(shape)
    cx, cy = center[0] - left, center[1] - top
    bands = [(0, shape.get_height())]
    if owned:
        bands.insert(0, (max(0, cy - 4), min(shape.get_height(), cy + 12)))
    anchor_y = cy + 4 if owned else cy
    for y_min, y_max in bands:
        for icon_size in (7, 6, 5, 4):
            for rows in range(2, min(5, count) + 1):
                width, height = mineral_cluster_size(count, rows, icon_size)
                if width > shape.get_width() or height > y_max - y_min:
                    continue
                xs = sorted(range(shape.get_width() - width + 1), key=lambda x: abs(x + width / 2 - cx))
                ys = sorted(range(y_min, y_max - height + 1), key=lambda y: abs(y + height / 2 - anchor_y))
                footprint = mineral_cluster_mask((width, height))
                for y in ys:
                    for x in xs:
                        if mask.overlap_area(footprint, (x, y)) == width * height:
                            return left + x, top + y, rows, icon_size
    width, height = mineral_cluster_size(count, 2, 4)
    return center[0] - width // 2, center[1] - height // 2, 2, 4


def draw_building_icon(surface, building, center, color=BLACK, *, scale=1):
    x, y = center
    width = round(2 * scale)

    def point(dx, dy):
        return x + round(dx * scale), y + round(dy * scale)

    if building == "矿井":
        pygame.draw.line(surface, color, point(-5, -4), point(5, -4), width)
        pygame.draw.line(surface, color, point(0, -4), point(0, 4), width)
        pygame.draw.lines(surface, color, False, (point(-3, 1), point(0, 4), point(3, 1)), width)
    else:
        pygame.draw.line(surface, color, point(-4, 5), point(2, -3), width)
        pygame.draw.lines(surface, color, False, (point(-3, -5), point(1, -4), point(5, -1), point(6, 2)), width)


def draw_sea_route(surface, color, start, end, width, *, dash=8, gap=6):
    a, b = pygame.Vector2(start), pygame.Vector2(end)
    direction = b - a
    length = direction.length()
    if length:
        direction /= length
        for offset in range(0, int(length), dash + gap):
            pygame.draw.line(surface, color, a + direction * offset,
                             a + direction * min(offset + dash, length), width)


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
        self.bounds = map_bounds(self.lands)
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
        self.technology_progress[self.side] += self.research_production(self.side)
        mining_yield = 1 + self.technology_strength(self.side, "矿业")
        reserves_per_land = 5 + self.technology_strength(self.side, "运输") if self.round >= 4 else 0
        for land in self.lands:
            land.ready = 0
            if land.owner == self.side:
                if land.has_mine:
                    amount = mining_yield + (land.has_mining_site and powered)
                    for mineral in land.minerals:
                        minerals[mineral] += amount
                self.reserves[self.side] += reserves_per_land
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

    def research_production(self, owner):
        return 0 if self.power_stopped(owner) else self.research_institutes[owner] * RESEARCH_INSTITUTE_OUTPUT

    def technology_strength(self, owner, technology):
        return self.technology_levels[owner][technology] * TECHNOLOGIES[technology].strength_per_level

    def next_research(self, owner, technology):
        level = self.technology_levels[owner][technology] + 1
        if level > len(TECHNOLOGY_COSTS):
            return None
        definition = TECHNOLOGIES[technology]
        return ResearchRequirements(
            factories=definition.factories_per_level * level,
            institutes=(level + 1) // 2,
            progress=TECHNOLOGY_COSTS[level - 1],
            materials=tuple(amount * level for amount in definition.materials_per_level),
        )

    def research_error(self, owner, requirements):
        if self.side != owner:
            return "请在自己的回合研发。"
        if requirements is None:
            return "该技术已达到最高等级。"
        if self.factories[owner] < requirements.factories:
            return f"研发需要至少 {requirements.factories} 座工厂。"
        if self.research_institutes[owner] < requirements.institutes:
            return f"研发需要至少 {requirements.institutes} 座研究所。"
        if self.power_stopped(owner):
            return "供电超负荷，恢复供电后才能继续研发。"
        if self.technology_progress[owner] < requirements.progress:
            return "技术推进不足。"
        stock = self.mineral_totals[owner]
        missing = tuple(max(0, needed - have) for needed, have in zip(requirements.materials, stock))
        if any(missing):
            return f"试制材料不足，还缺 {format_minerals(missing)}。"
        return None

    def research(self, owner, technology):
        requirements = self.next_research(owner, technology)
        error = self.research_error(owner, requirements)
        if error:
            return error
        self.technology_progress[owner] -= requirements.progress
        stock = self.mineral_totals[owner]
        for mineral, amount in enumerate(requirements.materials):
            stock[mineral] -= amount
        self.technology_levels[owner][technology] += 1
        return None

    def build_mines(self, owner):
        if self.side != owner:
            return 0
        count = sum(land.owner == owner and not land.has_mine for land in self.lands)
        if count:
            self.build(owner, None, "矿井", count, batch=True)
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
        if land.has_mining_site:
            self.update_overload(self.side)
            if previous:
                self.update_overload(previous)

    def attack_percent(self, owner):
        return 100 + self.technology_strength(owner, "进攻") + self.technology_strength(owner, "通用战力")

    def defense_percent(self, owner):
        return 100 + self.technology_strength(owner, "防御") + self.technology_strength(owner, "通用战力")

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
                if not any(self.lands[i].owner != self.side for i in targets):
                    return
        targets = [i for i, land in enumerate(self.lands) if land.owner not in (0, self.side)]
        distance = distances(self.lands, targets)
        sources = sorted(
            (i for i, land in enumerate(self.lands) if land.owner == self.side and land.ready),
            key=lambda i: -self.lands[i].ready,
        )
        for index in sources:
            self.expand_from(index, distance)
            if not any(self.lands[i].owner != self.side for i in targets):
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


@lru_cache(maxsize=256)
def render_text(font, text, color):
    return font.render(text, True, color)


class Game:
    def __init__(self):
        pygame.init()
        self.display = pygame.display.set_mode((WIDTH, HEIGHT))
        self.screen = pygame.Surface((WIDTH, HEIGHT)).convert()
        self.map_screen = self.screen.subsurface(MAP_VIEW)
        self.zoom_surface = None
        self.scene_dirty = True
        self.hovered_button = None
        self.visible_buttons = []
        self.enemy_count = 1
        pygame.display.set_caption("CF世界纷争")
        self.fps = None
        self.fps_badge = None
        self.fps_badge_value = None
        self.fps_frames = 0
        self.fps_sample_at = 0
        self.menu_background = self.build_menu_background()
        self.technology_background = self.build_interface_background((115, 8))
        self.regular_font, self.bold_font = font_paths()
        din = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
        self.number_font = din if os.path.isfile(din) else pygame.font.match_font(
            ("dejavusansmono", "consolas", "arial"), bold=True)
        self.fonts = {}
        self.running = True
        self.match = None
        self.camera = MAP_VIEW.copy()
        self.zoom_step = 0
        self.minimap_drag = None
        self.nickname = self.load_nickname()
        self.saved_nickname = self.nickname
        self.nickname_save_failed = False
        self.editing = False
        self.nickname_selected = False
        self.nickname_dirty = False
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
            path = {"regular": self.regular_font, "bold": self.bold_font, "number": self.number_font}[style]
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
        surface = render_text(font, text, color)
        rect = surface.get_rect(center=position) if center else surface.get_rect(topleft=position)
        self.screen.blit(surface, rect)

    def draw_menu_title(self):
        self.label("CF", (92, 111), 136, UI_ACCENT, style="number")
        x = 118 + self.font(136, "number").size("CF")[0]
        self.label("世界纷争", (x, 131), 99, UI_TEXT, style="bold")

    def draw_troop_count(self, surface, troops, center, color, light, scale=1):
        x, y = center
        number = str(troops)
        size = round(14 * scale)
        while size > round(12 * scale) and self.font(size, "number").size(number)[0] > 41 * scale:
            size -= 1
        value = render_text(self.font(size, "number"), number, WHITE)
        unit = render_text(self.font(round(10 * scale), "number"), "W", light)
        gap = round(3 * scale)
        width = value.get_width() + unit.get_width() + gap
        badge = pygame.Rect(0, 0, width + round(12 * scale), round(16 * scale))
        badge.center = center
        pygame.draw.rect(surface, color, badge, border_radius=round(7 * scale))
        left = x - width // 2
        surface.blit(value, value.get_rect(midleft=(left, y)))
        surface.blit(unit, unit.get_rect(midleft=(left + value.get_width() + gap, y + round(2 * scale))))

    def button(self, rect, label, primary=True):
        self.visible_buttons.append(rect)
        bg = BLUE if primary else (236, 241, 249)
        if rect.collidepoint(pygame.mouse.get_pos()):
            bg = (45, 99, 188) if primary else (219, 228, 243)
        pygame.draw.rect(self.screen, bg, rect, border_radius=8)
        self.label(label, rect.center, 22, WHITE if primary else BLUE, True, style="bold")

    def interface_panel(self, rect, *, fill=UI_PANEL, border=UI_BORDER):
        pygame.draw.rect(self.screen, fill, rect, border_radius=10)
        pygame.draw.rect(self.screen, border, rect, width=1, border_radius=10)

    def interface_button(self, rect, label, *, primary=False, enabled=True, size=21):
        self.visible_buttons.append(rect)
        hovered = rect.collidepoint(pygame.mouse.get_pos())
        if not enabled:
            fill, border, color = UI_FIELD, UI_BORDER, UI_DIM
        elif primary:
            fill = (142, 245, 240) if hovered else UI_ACCENT
            border, color = fill, (7, 31, 42)
        else:
            fill = (27, 54, 73) if hovered else (18, 37, 55)
            border, color = (UI_ACCENT, UI_TEXT) if hovered else (UI_BORDER, UI_TEXT)
        self.interface_panel(rect, fill=fill, border=border)
        self.label(label, rect.center, size, color, True, style="bold")

    nickname_box = pygame.Rect(1370, 440, 392, 58)
    nickname_area = pygame.Rect(1370, 440, 392, 86)
    fewer_enemies_button = pygame.Rect(1572, 552, 50, 48)
    more_enemies_button = pygame.Rect(1712, 552, 50, 48)
    start_button = pygame.Rect(1370, 651, 392, 68)
    quit_button = pygame.Rect(1370, 738, 392, 54)
    mineral_tab = pygame.Rect(88, 135, 142, 48)
    building_tab = pygame.Rect(244, 135, 142, 48)
    power_tab = pygame.Rect(400, 135, 142, 48)
    troops_tab = pygame.Rect(556, 135, 142, 48)
    research_tab = pygame.Rect(712, 135, 142, 48)
    technology_tabs = ((mineral_tab, "矿物"), (building_tab, "建筑"), (power_tab, "电力"),
                       (troops_tab, "兵力"), (research_tab, "技术"))
    research_buttons = tuple(pygame.Rect(1656, RESEARCH_ROW_TOP + 15 + row * RESEARCH_ROW_STEP, 144, 48)
                             for row in range(len(TECHNOLOGIES)))
    deploy_button = pygame.Rect(1636, 838, 164, 50)
    technology_back_button = pygame.Rect(1656, 54, 176, 48)
    construction_buttons = tuple(pygame.Rect(1486, CONSTRUCTION_ROW_TOP + 9 + row * CONSTRUCTION_ROW_STEP, 124, 44)
                                 for row in range(len(BUILDINGS)))
    batch_buttons = tuple(pygame.Rect(1626, CONSTRUCTION_ROW_TOP + 9 + row * CONSTRUCTION_ROW_STEP, 174, 44)
                          for row in range(len(BUILDINGS)))
    batch_confirm_button = pygame.Rect(1126, 878, 170, 48)
    batch_cancel_button = pygame.Rect(1312, 878, 140, 48)
    technology_button = pygame.Rect(30, 1025, 108, 42)
    end_match_button = pygame.Rect(150, 1025, 112, 42)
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

    def build_interface_background(self, glow_center):
        glow = pygame.Surface((120, 68)).convert()
        cx, cy = glow_center
        for y in range(68):
            for x in range(120):
                intensity = max(0, 1 - ((x - cx) / 88) ** 2 - ((y - cy) / 47) ** 2)
                glow.set_at((x, y), (7 + int(5 * intensity), 13 + int(17 * intensity), 24 + int(25 * intensity)))
        return pygame.transform.smoothscale(glow, (WIDTH, HEIGHT))

    def build_menu_background(self):
        background = self.build_interface_background((31, 33))
        map_panel = pygame.Rect(88, 305, 1164, 604)
        settings_panel = pygame.Rect(1328, 305, 476, 604)
        for panel in (map_panel, settings_panel):
            pygame.draw.rect(background, UI_PANEL, panel, border_radius=14)
            pygame.draw.rect(background, UI_BORDER, panel, width=1, border_radius=14)
            pygame.draw.line(background, UI_ACCENT, (panel.left + 26, panel.top), (panel.left + 114, panel.top), 2)

        map_field = pygame.Rect(108, 381, 1124, 502)
        pygame.draw.rect(background, UI_FIELD, map_field, border_radius=8)
        previous_clip = background.get_clip()
        background.set_clip(map_field.inflate(-4, -4))
        for x in range(map_field.left + 22, map_field.right, 36):
            pygame.draw.line(background, (20, 38, 55), (x, map_field.top), (x, map_field.bottom))
        for y in range(map_field.top + 22, map_field.bottom, 36):
            pygame.draw.line(background, (20, 38, 55), (map_field.left, y), (map_field.right, y))
        center = map_field.center
        for radius in (103, 174, 244):
            pygame.draw.circle(background, (24, 48, 65), center, radius, 1)

        layout, crossings = map_layout()
        lands = [Land(polygon, center, set()) for polygon, center, _ in layout]
        _, _, project = fit_map(map_bounds(lands), map_field.inflate(-54, -30))
        for a, b in crossings:
            draw_sea_route(background, (63, 151, 171), project(lands[a].center), project(lands[b].center), 2)
        coast = set()
        for i, land in enumerate(lands):
            points = tuple(map(project, land.polygon))
            shade = i % 5 * 3
            pygame.draw.polygon(background, (24 + shade, 62 + shade, 79 + shade), points)
            pygame.draw.lines(background, (42, 88, 108), True, points)
            for a, b in zip(land.polygon, land.polygon[1:] + land.polygon[:1]):
                edge = (a, b) if a < b else (b, a)
                if edge in coast:
                    coast.remove(edge)
                else:
                    coast.add(edge)
        for a, b in coast:
            pygame.draw.aaline(background, (84, 170, 189), project(a), project(b))
        background.set_clip(previous_clip)
        pygame.draw.line(background, UI_BORDER, (88, 269), (1804, 269))
        pygame.draw.line(background, UI_ACCENT, (88, 269), (238, 269), 3)
        pygame.draw.line(background, UI_BORDER, (1370, 628), (1762, 628))
        return background

    def draw_menu(self):
        self.screen.blit(self.menu_background, (0, 0))
        self.draw_menu_title()
        self.label("世界地图", (118, 327), 27, UI_TEXT, style="bold")
        self.label(f"{len(map_layout()[0]):,} 块领地", (1176, 347), 19, UI_MUTED, True)
        self.label("对局设置", (1370, 342), 40, UI_TEXT, style="bold")
        self.label("游戏昵称", (1370, 407), 21, UI_MUTED)
        self.draw_nickname()
        self.label("敌军数量", (1370, 563), 23, UI_MUTED)
        self.interface_button(self.fewer_enemies_button, "−", enabled=self.enemy_count > 1, size=28)
        self.label(str(self.enemy_count), (1667, 576), 35, UI_TEXT, True, style="number")
        self.interface_button(self.more_enemies_button, "+", enabled=self.enemy_count < MAX_ENEMIES, size=26)
        self.interface_button(self.start_button, "开始游戏", primary=True, size=26)
        self.interface_button(self.quit_button, "退出游戏")
        if self.result:
            self.interface_panel(pygame.Rect(1370, 819, 392, 50), fill=UI_FIELD)
            self.label(self.result, (1566, 844), 23, UI_ACCENT, True, style="bold", max_width=360)

    def draw_nickname(self):
        box = self.nickname_box
        self.interface_panel(box, fill=UI_FIELD, border=UI_ACCENT if self.editing else UI_BORDER)
        position = box.left + 18, box.top + 12
        text = self.nickname
        if self.editing and self.nickname_selected and not self.composition:
            width = min(box.width - 36, self.font(27, "regular").size(text)[0])
            pygame.draw.rect(self.screen, (31, 89, 106), (position[0] - 2, position[1] - 2, width + 4, 38), border_radius=4)
        elif self.editing:
            if self.nickname_selected:
                text = ""
            text += self.composition + "|"
        self.label(text, position, 27, UI_TEXT, max_width=box.width - 36)
        if self.nickname_save_failed:
            self.label("昵称保存失败", (box.left, box.bottom + 4), 17, UI_DANGER)

    def draw_technology(self):
        self.screen.blit(self.technology_background, (0, 0))
        pygame.draw.rect(self.screen, UI_ACCENT, (88, 57, 4, 50), border_radius=2)
        self.label("科技", (106, 45), 55, UI_TEXT, style="bold")
        self.interface_button(self.technology_back_button, "‹  返回地图")
        for tab, name in self.technology_tabs:
            self.interface_button(tab, name, primary=self.technology_section == name)
        pygame.draw.line(self.screen, UI_BORDER, (88, 201), (1832, 201))
        pages = {"矿物": self.draw_mineral_stock, "建筑": self.draw_buildings, "电力": self.draw_power,
                 "兵力": self.draw_reserves, "技术": self.draw_research}
        pages[self.technology_section]()

    def draw_inventory_strip(self):
        totals = self.match.mineral_totals[PLAYER]
        progress = f"{self.match.technology_progress[PLAYER] / PROGRESS_UNITS:.1f}"
        x = TECH_TABLE_LEFT
        cell_width = 70
        for group in MINERAL_GROUPS:
            width = len(group.minerals) * cell_width + 24
            self.interface_panel(pygame.Rect(x, 222, width, 98))
            self.label(group.name, (x + 14, 230), 17, group.panel_color, style="bold")
            for column, name in enumerate(group.minerals):
                mineral = MINERAL_INDEX[name]
                cell = x + 12 + column * cell_width
                draw_mineral(self.screen, mineral, (cell + 10, 264), size=13, on_dark=True)
                self.label(name, (cell + 22, 253), 17, group.panel_color)
                self.label(str(totals[mineral]), (cell + 31, 296), 26, UI_TEXT, True,
                           style="number", max_width=cell_width - 8)
            x += width + 14
        width = TECH_TABLE_LEFT + TECH_TABLE_WIDTH - x
        self.interface_panel(pygame.Rect(x, 222, width, 98))
        self.label("技术推进", (x + 19, 236), 19, UI_MUTED)
        self.label(progress, (x + 19, 264), 38, UI_ACCENT, style="number", max_width=width - 38)

    def draw_technology_row(self, y, height=58):
        self.interface_panel(pygame.Rect(TECH_TABLE_LEFT, y, TECH_TABLE_WIDTH, height))

    def draw_mineral_stock(self):
        self.label("阵营", (112, 257), 21, UI_MUTED, style="bold")
        columns = []
        x = 352
        cell_width = 75
        for group in MINERAL_GROUPS:
            span = len(group.minerals) * cell_width
            self.label(group.name, (x + span // 2, 233), 18, group.panel_color, True, style="bold")
            pygame.draw.line(self.screen, group.panel_color, (x + 6, 249), (x + span - 6, 249))
            for column, name in enumerate(group.minerals):
                mineral = MINERAL_INDEX[name]
                center = x + column * cell_width + cell_width // 2
                draw_mineral(self.screen, mineral, (center - 21, 275), size=14, on_dark=True)
                self.label(name, (center + 7, 275), 19, group.panel_color, True)
                columns.append((mineral, center, group.panel_color))
            x += span + 14
        for owner, totals in self.match.mineral_totals.items():
            y = TECH_TABLE_TOP + 28 + (owner - PLAYER) * TECH_TABLE_STEP
            self.draw_technology_row(y)
            name = f"{self.nickname}（己方）" if owner == PLAYER else f"敌军 {owner - 1}"
            self.label(name, (112, y + 14), 24, FACTION_COLORS[owner - 1][1], style="bold", max_width=215)
            for mineral, center, color in columns:
                self.label(str(totals[mineral]), (center, y + 29), 24, color, True, style="number",
                           max_width=cell_width - 8)

    def draw_power(self):
        for x, label in zip((112, 490, 720, 948, 1438),
                            ("阵营", "总电力", "已使用电力", "使用比率", "状态")):
            self.label(label, (x, 235), 21, UI_MUTED, style="bold")
        for owner in self.match.reserves:
            y = TECH_TABLE_TOP + (owner - PLAYER) * TECH_TABLE_STEP
            self.draw_technology_row(y)
            supply, demand = self.match.power(owner)
            ratio = demand / supply if supply else (float("inf") if demand else 0)
            color = UI_DANGER if ratio > 1 else UI_WARNING if ratio > .7 else UI_ACCENT
            name = self.nickname if owner == PLAYER else f"敌军 {owner - 1}"
            self.label(name, (112, y + 14), 24, FACTION_COLORS[owner - 1][1], max_width=350)
            self.label(str(supply), (490, y + 13), 27, UI_TEXT, style="number")
            self.label(str(demand), (720, y + 13), 27, UI_TEXT, style="number")
            percent = "∞" if ratio == float("inf") else f"{ratio:.0%}"
            self.label(percent, (948, y + 13), 24, color, style="number", max_width=104)
            pygame.draw.rect(self.screen, UI_BORDER, (1070, y + 26, 278, 7), border_radius=3)
            used = round(278 * min(ratio, 1))
            if used:
                pygame.draw.rect(self.screen, color, (1070, y + 26, used, 7), border_radius=3)
            status = "供电正常"
            if ratio > 1:
                if self.match.power_stopped(owner):
                    status = "超负荷 · 用电建筑已停工"
                else:
                    left = 2 - (self.match.round - self.match.overload_since.get(owner, self.match.round))
                    status = f"超负荷 · {left} 回合后停工"
            self.label(status, (1438, y + 15), 21, UI_MUTED if ratio <= 1 else color)

    def draw_reserves(self):
        columns = (112, 595, 1010, 1425)
        for x, label in zip(columns, ("阵营", "总兵力", "现役兵力", "预备役")):
            self.label(label, (x, 235), 21, UI_MUTED, style="bold")
        for owner, reserves in self.match.reserves.items():
            y = TECH_TABLE_TOP + (owner - PLAYER) * TECH_TABLE_STEP
            self.draw_technology_row(y)
            name = self.nickname if owner == PLAYER else f"敌军 {owner - 1}"
            active = self.match.active_troops(owner)
            self.label(name, (112, y + 14), 24, FACTION_COLORS[owner - 1][1], max_width=350)
            for x, count in zip(columns[1:], (active + reserves, active, reserves)):
                self.label(f"{count}W", (x, y + 13), 27, UI_TEXT, style="number")
        self.interface_panel(pygame.Rect(88, 810, TECH_TABLE_WIDTH, 108))
        target = f"领地 {self.selected + 1}" if self.selected is not None else "请先在地图上选中己方领地"
        self.label("预备役部署", (112, 828), 26, UI_TEXT, style="bold")
        self.label(target, (112, 868), 20, UI_MUTED)
        self.label("键盘输入部署数量（W）", (1090, 851), 20, UI_MUTED)
        self.interface_panel(pygame.Rect(1340, 838, 280, 50), fill=UI_FIELD)
        self.label(self.technology_quantity or "0", (1360, 846), 28, UI_TEXT, style="number")
        self.interface_button(self.deploy_button, "部署", primary=True)
        self.label(self.building_notice, (112, 936), 21, UI_ACCENT)

    def draw_research(self):
        self.draw_inventory_strip()
        institutes = self.match.research_institutes[PLAYER]
        production = self.match.research_production(PLAYER)
        factories = self.match.factories[PLAYER]
        supply, demand = self.match.power(PLAYER)
        status = "停工" if self.match.power_stopped(PLAYER) else "超负荷" if demand > supply else "正常"
        self.label(f"研究所 {institutes} 座    每回合 +{production / PROGRESS_UNITS:.1f}    "
                   f"工厂 {factories} 座    供电 {supply}/{demand}（{status}）", (88, 349), 22,
                   UI_MUTED if status == "正常" else UI_WARNING)
        for row, (technology, button) in enumerate(zip(TECHNOLOGIES, self.research_buttons)):
            y = RESEARCH_ROW_TOP + row * RESEARCH_ROW_STEP
            self.draw_technology_row(y, 78)
            level = self.match.technology_levels[PLAYER][technology]
            self.label(technology, (112, y + 21), 26, UI_TEXT, style="bold")
            self.label(f"等级 {level} / {len(TECHNOLOGY_COSTS)}", (328, y + 13), 21, UI_MUTED)
            for step in range(len(TECHNOLOGY_COSTS)):
                pygame.draw.rect(self.screen, UI_ACCENT if step < level else UI_BORDER,
                                 (328 + step * 30, y + 48, 24, 5), border_radius=2)
            strength = self.match.technology_strength(PLAYER, technology)
            self.label(TECHNOLOGIES[technology].effect.format(strength), (535, y + 24), 21,
                       UI_ACCENT if level else UI_MUTED, max_width=370)
            requirements = self.match.next_research(PLAYER, technology)
            if requirements is not None:
                self.label(f"下一级需 {requirements.factories} 座工厂 · {requirements.institutes} 座研究所 · "
                           f"{requirements.progress / PROGRESS_UNITS:.1f} 技术推进", (945, y + 12), 20, UI_TEXT)
                self.label(f"试制材料 {format_minerals(requirements.materials)}", (945, y + 43), 18, UI_MUTED)
                self.interface_button(button, "研发", primary=True,
                                      enabled=self.match.research_error(PLAYER, requirements) is None)
            else:
                self.label("已满级", (945, y + 24), 21, UI_ACCENT)
        self.label(self.building_notice, (112, 850), 21, UI_ACCENT)

    def draw_buildings(self):
        self.draw_inventory_strip()
        land = self.match.lands[self.selected] if self.selected is not None else None
        owned = land is not None and land.owner == PLAYER
        selection = f"已选领地 {self.selected + 1}" if owned else "单独建造采矿场时，请先在地图上选中自己的领地"
        self.label(selection, (88, 337), 22, UI_MUTED)
        details = {
            "矿井": "免费 · 每块己方领地可建 1 座",
            "采矿场": "1 铁、2 铜、1 铝 · 本地每种矿物产量 +1 · 用电 1",
            "电厂": "每座 2 铁、1 铜、1 铝、1 煤 · 发电 1",
            "工厂": f"{format_minerals(BUILDING_COSTS['工厂'])} · 用电 1",
            "研究所": ("2 铁、1 铜、1 铝、1 煤、2 石油 · 用电 1 · "
                      f"每回合 +{RESEARCH_INSTITUTE_OUTPUT / PROGRESS_UNITS:.1f} 技术推进"),
        }
        for row, building in enumerate(BUILDINGS):
            y = CONSTRUCTION_ROW_TOP + row * CONSTRUCTION_ROW_STEP
            self.draw_technology_row(y, 62)
            self.label(building, (154, y + 15), 24, UI_TEXT, style="bold")
            if building in ("矿井", "采矿场"):
                draw_building_icon(self.screen, building, (120, y + 31), UI_ACCENT)
            self.label(details.get(building, "尚未开放"), (385, y + 16), 22, UI_MUTED)
            available = building in BUILDING_COSTS and self.match.side == PLAYER
            self.interface_button(self.construction_buttons[row], "建造", primary=True, enabled=available)
            self.interface_button(self.batch_buttons[row], "批量建造", enabled=available)
        self.label(self.building_notice, (112, 808), 21, UI_ACCENT)
        if self.batch_building:
            self.interface_panel(pygame.Rect(88, 852, TECH_TABLE_WIDTH, 100))
            self.label(f"批量建造{self.batch_building}", (112, 869), 27, UI_TEXT, style="bold")
            self.label("键盘输入数量", (112, 907), 20, UI_MUTED)
            self.interface_panel(pygame.Rect(866, 878, 244, 48), fill=UI_FIELD)
            self.label(self.technology_quantity or "0", (886, 886), 26, UI_TEXT, style="number")
            self.interface_button(self.batch_confirm_button, "确认建造", primary=True)
            self.interface_button(self.batch_cancel_button, "取消")

    def draw_faction_totals(self):
        self.label("总兵力", (32, 89), 18, style="bold")
        self.label("总领地", (32, 109), 16, style="bold")
        land_totals = dict.fromkeys(self.match.reserves, 0)
        troop_totals = self.match.reserves.copy()
        for land in self.match.lands:
            if land.owner:
                land_totals[land.owner] += 1
                troop_totals[land.owner] += land.troops
        for owner, troops in troop_totals.items():
            name = f"{self.nickname}（己方）" if owner == PLAYER else f"敌军 {owner - 1}"
            color = FACTION_COLORS[owner - 1][0]
            x = 112 + (owner - PLAYER) * 208
            self.label(f"{name}  {troops}W", (x, 89), 18, color, style="bold", max_width=196)
            self.label(f"{land_totals[owner]} 块", (x, 109), 16, color)

    def terrain_point(self, point):
        x, y = point
        return x - self.match.bounds.left, y - self.match.bounds.top

    def minimap_local_point(self, point):
        x, y = self.minimap_point(point)
        return x - self.minimap_rect.left, y - self.minimap_rect.top

    def refresh_map_surfaces(self):
        match = self.match
        owners = tuple(land.owner for land in match.lands)
        if owners == self.map_owners:
            return
        self.map_owners = owners
        self.terrain_surface.fill(SEA)
        self.minimap_surface.fill(SEA)
        for a, b in match.crossings:
            start, end = match.lands[a].center, match.lands[b].center
            draw_sea_route(self.terrain_surface, (78, 122, 162),
                           self.terrain_point(start), self.terrain_point(end), 3)
            draw_sea_route(self.minimap_surface, (78, 122, 162),
                           self.minimap_local_point(start), self.minimap_local_point(end), 1, dash=3, gap=2)

        for owner, points, mini_points in zip(owners, self.terrain_polygons, self.minimap_polygons):
            color, fill = FACTION_COLORS[owner - 1] if owner else ((198, 210, 220), WHITE)
            pygame.draw.polygon(self.terrain_surface, fill, points)
            pygame.draw.polygon(self.minimap_surface, color, mini_points)
            pygame.draw.polygon(self.minimap_surface, (113, 136, 156), mini_points, 1)
        for points in self.terrain_polygons:
            pygame.draw.aalines(self.terrain_surface, BLACK, True, points)

    def draw_magnified_terrain(self, surface, polygons, project, scale):
        lands = self.match.lands
        surface.fill(SEA)
        for a, b in self.match.crossings:
            draw_sea_route(surface, (78, 122, 162), project(lands[a].center), project(lands[b].center),
                           round(3 * scale), dash=round(8 * scale), gap=round(6 * scale))
        for i, points in polygons.items():
            owner = lands[i].owner
            fill = FACTION_COLORS[owner - 1][1] if owner else WHITE
            pygame.draw.polygon(surface, fill, points)
        for points in polygons.values():
            pygame.draw.aalines(surface, BLACK, True, points)

    def draw_map_terrain(self):
        match = self.match
        lands = match.lands
        camera = self.camera
        magnified = camera.width < MAP_VIEW.width
        visible = [(i, land) for i, land in enumerate(lands) if camera.colliderect(land.bounds.inflate(14, 12))]
        surface = self.map_screen
        if camera.width > MAP_VIEW.width:
            if self.zoom_surface is None or self.zoom_surface.get_size() != camera.size:
                self.zoom_surface = pygame.Surface(camera.size).convert()
            surface = self.zoom_surface
        sx = MAP_VIEW.width / camera.width if magnified else 1
        sy = MAP_VIEW.height / camera.height if magnified else 1

        def project(point):
            x, y = point
            return round((x - camera.left) * sx), round((y - camera.top) * sy)

        polygons = {}
        if magnified:
            polygons = {i: tuple(map(project, land.polygon)) for i, land in visible}
            self.draw_magnified_terrain(surface, polygons, project, sx)
        else:
            area = camera.move(-match.bounds.left, -match.bounds.top)
            surface.blit(self.terrain_surface, (0, 0), area)

        highlights = {}
        if self.selected is not None:
            land = lands[self.selected]
            points = polygons.get(self.selected) or tuple(map(project, land.polygon))
            pygame.draw.polygon(surface, (255, 226, 153), points)
            highlights[self.selected] = BLUE
            if self.started:
                for neighbor in land.neighbors:
                    highlights[neighbor] = (44, 128, 92)
        if self.joint_mode:
            for i, land in visible:
                if land.owner not in (0, PLAYER) and len(match.attack_sources(i)) >= 2:
                    highlights.setdefault(i, (178, 104, 24))
        for i, color in highlights.items():
            points = polygons.get(i) or tuple(map(project, lands[i].polygon))
            pygame.draw.polygon(surface, color, points, round(3 * sx))

        for _, land in visible:
            x, y = land.center
            if land.owner:
                color, accent = FACTION_COLORS[land.owner - 1]
                self.draw_troop_count(surface, land.troops, project((x, y - 13)), color, accent, sx)
            if land.minerals:
                count = len(land.minerals)
                mx, my, rows, size = mineral_cluster_position(land.polygon, land.center, count, bool(land.owner))
                pixel_size = None
                if magnified:
                    width, height = mineral_cluster_size(count, rows, size)
                    pixel_size = round(width * sx), round(height * sy)
                surface.blit(mineral_cluster(land.minerals, rows, size, pixel_size), project((mx, my)))
            if land.has_mine:
                draw_building_icon(surface, "矿井", project((x - 6 if land.has_mining_site else x, y + 17)), RED, scale=sx)
            if land.has_mining_site:
                draw_building_icon(surface, "采矿场", project((x + 6 if land.has_mine else x, y + 17)), RED, scale=sx)
        if surface is not self.map_screen:
            pygame.transform.smoothscale(surface, MAP_VIEW.size, self.map_screen)

    def minimap_viewport(self):
        left, top = self.minimap_point(self.camera.topleft)
        right, bottom = self.minimap_point(self.camera.bottomright)
        return pygame.Rect(left, top, right - left, bottom - top)

    def draw_minimap(self):
        rect = self.minimap_rect
        pygame.draw.rect(self.screen, (61, 83, 109), rect.inflate(8, 8), border_radius=6)
        self.screen.blit(self.minimap_surface, rect)
        pygame.draw.rect(self.screen, VIEWPORT_PURPLE, self.minimap_viewport(), 3)

    def draw_mineral_legend(self):
        x = 550
        cell_width = 57
        for group in MINERAL_GROUPS:
            span = len(group.minerals) * cell_width
            self.label(group.name, (x, 10), 16, group.map_color, style="bold")
            pygame.draw.line(self.screen, group.map_color, (x, 32), (x + span - 6, 32))
            for column, name in enumerate(group.minerals):
                left = x + column * cell_width
                draw_mineral(self.screen, MINERAL_INDEX[name], (left + 6, 49), size=11)
                self.label(name, (left + 16, 38), 17, group.map_color)
            x += span + 20

    def draw_map(self):
        self.screen.fill(WHITE, (0, 0, WIDTH, MAP_VIEW.top))
        match = self.match
        lands = match.lands
        self.refresh_map_surfaces()
        self.draw_map_terrain()
        self.draw_minimap()

        self.label("世界地图", (32, 13), 36, style="bold")
        if self.started:
            side = self.nickname if match.side == PLAYER else f"敌军 {match.side - 1}"
            self.label(f"第 {match.round} 回合 · {side}行动", (32, 59))
            self.draw_faction_totals()
        else:
            self.label("选择一块土地作为起点", (32, 59))
        self.draw_mineral_legend()
        self.label("蓝色：己方    敌军按颜色编号    虚线：海上通路", (550, 63), 17)

        pygame.draw.rect(self.screen, (242, 246, 252), (0, MAP_VIEW.bottom, WIDTH, HEIGHT - MAP_VIEW.bottom))
        self.button(self.technology_button, "科技", False)
        self.button(self.end_match_button, "结束游戏", False)
        self.label(self.notice, (278, 1031), 21, max_width=904)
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
        self.visible_buttons.clear()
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
            return NICKNAME_FILE.read_text(encoding="utf-8").strip()[:NICKNAME_LIMIT] or DEFAULT_NICKNAME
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

    def set_editing(self, editing, *, commit=True):
        if self.editing == editing:
            return
        self.editing = editing
        self.nickname_selected = editing
        self.nickname_dirty = True
        self.composition = ""
        if editing:
            pygame.key.set_text_input_rect(self.nickname_box)
            pygame.key.start_text_input()
        else:
            pygame.key.stop_text_input()
            if commit:
                self.save_nickname()
            else:
                self.nickname = self.saved_nickname

    def handle_nickname_input(self, event):
        if event.type == pygame.TEXTINPUT:
            prefix = "" if self.nickname_selected else self.nickname
            self.nickname = (prefix + event.text)[:NICKNAME_LIMIT]
            self.nickname_selected = False
            self.composition = ""
        elif event.type == pygame.TEXTEDITING:
            self.composition = event.text
        elif not self.composition:
            if event.key == pygame.K_a and getattr(event, "mod", 0) & (pygame.KMOD_CTRL | pygame.KMOD_GUI):
                self.nickname_selected = True
            elif event.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                if self.nickname_selected:
                    self.nickname = ""
                    self.nickname_selected = False
                elif event.key == pygame.K_BACKSPACE:
                    self.nickname = self.nickname[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
                self.set_editing(False, commit=event.key != pygame.K_ESCAPE)
        self.nickname_dirty = True

    def menu_click(self, position):
        if self.nickname_box.collidepoint(position):
            self.set_editing(True)
            return
        self.set_editing(False)
        if self.fewer_enemies_button.collidepoint(position):
            self.enemy_count = max(1, self.enemy_count - 1)
            self.scene_dirty = True
        elif self.more_enemies_button.collidepoint(position):
            self.enemy_count = min(MAX_ENEMIES, self.enemy_count + 1)
            self.scene_dirty = True
        elif self.start_button.collidepoint(position):
            self.match = Match(self.enemy_count)
            self.zoom_step = 0
            self.camera.size = MAP_VIEW.size
            self.camera.topleft = self.match.bounds.topleft
            self.minimap_drag = None
            self.minimap_rect, self.minimap_scale, self.minimap_point = fit_map(self.match.bounds, MINIMAP_AREA)
            self.minimap_polygons = [tuple(map(self.minimap_local_point, land.polygon)) for land in self.match.lands]
            self.terrain_polygons = [tuple(map(self.terrain_point, land.polygon)) for land in self.match.lands]
            self.minimap_surface = pygame.Surface(self.minimap_rect.size).convert()
            self.terrain_surface = pygame.Surface(self.match.bounds.size).convert()
            self.map_owners = None
            self.technology_section = "矿物"
            self.started = False
            self.selected = None
            self.joint_mode = False
            self.notice = "点击任一块土地，再确认。"
            self.scene_dirty = True
        elif self.quit_button.collidepoint(position):
            self.running = False

    def return_to_menu(self, result=""):
        self.close_split()
        self.close_batch()
        self.match = None
        self.result = result
        self.selected = None
        self.started = False
        self.notice = ""
        self.enemy_at = None
        self.paused_at = None
        self.technology_open = False
        self.building_notice = ""
        self.joint_mode = False
        self.minimap_drag = None
        self.terrain_surface = None
        self.terrain_polygons = ()
        self.zoom_surface = None
        self.minimap_surface = None
        self.minimap_polygons = ()
        self.map_owners = None
        self.hovered_button = None
        self.scene_dirty = True

    def finish_if_won(self):
        winner = self.match.winner()
        if winner:
            name = self.nickname if winner == PLAYER else f"敌军 {winner - 1}"
            self.return_to_menu(f"{name}获胜！")
        return winner

    def set_camera(self, position):
        previous = self.camera.topleft
        self.camera.topleft = position
        self.camera.clamp_ip(self.match.bounds)
        self.scene_dirty |= self.camera.topleft != previous

    def map_view_fraction(self, position):
        x, y = position
        return ((x - MAP_VIEW.left) / MAP_VIEW.width, (y - MAP_VIEW.top) / MAP_VIEW.height)

    def zoom_map(self, position, steps):
        self.zoom_step = max(MIN_ZOOM_STEP, min(MAX_ZOOM_STEP, self.zoom_step + steps))
        scale = ZOOM_FACTOR ** self.zoom_step
        width, height = round(MAP_VIEW.width / scale), round(MAP_VIEW.height / scale)
        if self.camera.size == (width, height):
            return
        x, y = self.map_view_fraction(position)
        left = round(self.camera.left + x * (self.camera.width - width))
        top = round(self.camera.top + y * (self.camera.height - height))
        self.camera.size = width, height
        self.set_camera((left, top))
        self.scene_dirty = True

    def minimap_click(self, position):
        if not self.minimap_viewport().collidepoint(position):
            x, y = position
            left = self.match.bounds.left + (x - self.minimap_rect.left) / self.minimap_scale
            top = self.match.bounds.top + (y - self.minimap_rect.top) / self.minimap_scale
            self.set_camera((round(left - self.camera.width / 2), round(top - self.camera.height / 2)))
        self.minimap_drag = position, self.camera.topleft

    def move_minimap_drag(self, position):
        (start_x, start_y), (left, top) = self.minimap_drag
        x, y = position
        self.set_camera((round(left + (x - start_x) / self.minimap_scale),
                         round(top + (y - start_y) / self.minimap_scale)))

    def map_click(self, position):
        if self.minimap_rect.inflate(8, 8).collidepoint(position):
            if self.minimap_rect.collidepoint(position) and (self.split_target is None or self.split_target < 0):
                self.minimap_click(position)
            return

        if self.split_target is None or self.split_target < 0:
            if self.end_match_button.collidepoint(position):
                self.return_to_menu()
                return
            if self.technology_button.collidepoint(position):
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

        if not MAP_VIEW.collidepoint(position):
            return
        lands = self.match.lands
        x, y = self.map_view_fraction(position)
        world_point = (self.camera.left + x * self.camera.width, self.camera.top + y * self.camera.height)
        index = next((i for i, land in enumerate(lands)
                      if land.bounds.collidepoint(world_point) and contains(land.polygon, world_point)), None)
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
        if self.fps != self.fps_badge_value or self.fps_badge is None:
            self.fps_badge_value = self.fps
            self.fps_badge = pygame.Surface(FPS_BADGE.size, pygame.SRCALPHA)
            pygame.draw.rect(self.fps_badge, (22, 41, 65), self.fps_badge.get_rect(), border_radius=9)
            value = "—" if self.fps is None else str(self.fps)
            text = self.font(19, "number").render(f"{value} FPS", True, WHITE)
            self.fps_badge.blit(text, text.get_rect(center=self.fps_badge.get_rect().center))
        self.display.blit(self.fps_badge, FPS_BADGE)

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
        self.visible_buttons.clear()
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((12, 23, 42, 156))
        self.screen.blit(overlay, (0, 0))
        pygame.draw.rect(self.screen, WHITE, (741, 372, 438, 305), border_radius=18)
        self.label("设置", (960, 430), 36, center=True, style="bold")
        self.button(self.resume_button, "继续游戏")
        self.button(self.exit_button, "结束游戏", False)

    def handle_event(self, event):
        if event.type == pygame.MOUSEWHEEL:
            if (self.match is not None and self.paused_at is None and not self.technology_open
                    and self.minimap_drag is None and (self.split_target is None or self.split_target < 0)):
                position = getattr(event, "pos", None) or pygame.mouse.get_pos()
                if MAP_VIEW.collidepoint(position):
                    if self.minimap_rect.inflate(8, 8).collidepoint(position):
                        position = MAP_VIEW.center
                    self.zoom_map(position, getattr(event, "precise_y", 0) or event.y)
            return
        if event.type in (pygame.WINDOWEXPOSED, pygame.WINDOWRESTORED, pygame.WINDOWSHOWN):
            self.scene_dirty = True
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.minimap_drag = None
            if self.editing:
                self.composition = ""
                self.nickname_dirty = True
        elif event.type == pygame.WINDOWFOCUSGAINED and self.editing:
            pygame.key.set_text_input_rect(self.nickname_box)
            pygame.key.start_text_input()
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.minimap_drag is not None:
            self.move_minimap_drag(event.pos)
            self.minimap_drag = None
        if event.type == pygame.MOUSEMOTION:
            if self.minimap_drag is not None:
                if event.buttons[0]:
                    self.move_minimap_drag(event.pos)
                    return
                self.minimap_drag = None
            hovered = next((button for button in self.visible_buttons if button.collidepoint(event.pos)), None)
            self.scene_dirty |= hovered != self.hovered_button
            self.hovered_button = hovered
            return
        if self.match is None:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.menu_click(event.pos)
                return
            if self.editing and event.type in (pygame.KEYDOWN, pygame.TEXTINPUT, pygame.TEXTEDITING):
                self.handle_nickname_input(event)
                return
        if event.type in (pygame.KEYDOWN, pygame.TEXTINPUT, pygame.TEXTEDITING,
                          pygame.MOUSEBUTTONDOWN):
            self.scene_dirty = True
        if event.type == pygame.QUIT:
            self.running = False
        elif self.technology_open:
            self.handle_technology_event(event)
        elif self.match is not None and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.minimap_drag = None
            self.toggle_pause()
        elif self.paused_at is not None:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.resume_button.collidepoint(event.pos):
                    self.toggle_pause()
                elif self.exit_button.collidepoint(event.pos):
                    self.return_to_menu()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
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
        for tab, section in self.technology_tabs:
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

    def present_scene(self):
        self.visible_buttons.clear()
        if self.match is None:
            self.draw_menu()
        elif self.technology_open:
            self.draw_technology()
        else:
            self.draw_map()
        if self.paused_at is not None:
            self.draw_pause()
        pointer = pygame.mouse.get_pos()
        self.hovered_button = next((button for button in self.visible_buttons if button.collidepoint(pointer)), None)
        self.scene_dirty = False
        self.nickname_dirty = False
        self.display.blit(self.screen, (0, 0))
        if not self.technology_open:
            self.draw_fps()
        pygame.display.flip()

    def present_updates(self):
        areas = []
        if self.match is None and self.nickname_dirty:
            area = self.nickname_area
            self.screen.blit(self.menu_background, area, area)
            self.draw_nickname()
            self.display.blit(self.screen, area, area)
            self.nickname_dirty = False
            areas.append(area)
        if not self.technology_open and self.fps != self.fps_badge_value:
            self.display.blit(self.screen, FPS_BADGE, FPS_BADGE)
            self.draw_fps()
            areas.append(FPS_BADGE)
        if areas:
            pygame.display.update(areas)

    def run(self):
        try:
            self.start_background_music()
            pygame.key.stop_text_input()
            next_frame = self.fps_sample_at = pygame.time.get_ticks()
            first_event = None
            while self.running:
                events = pygame.event.get()
                if first_event is not None and first_event.type != pygame.NOEVENT:
                    events.insert(0, first_event)
                immediate = False
                for event in events:
                    self.handle_event(event)
                    if not self.running:
                        break
                    immediate |= event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
                                                pygame.KEYDOWN, pygame.TEXTINPUT, pygame.TEXTEDITING)
                if not self.running:
                    break
                now = pygame.time.get_ticks()
                self.advance_enemy(now)
                frame_due = now >= next_frame
                if frame_due:
                    self.count_frame(now)
                    next_frame = now + FRAME_INTERVAL
                if self.scene_dirty and (frame_due or immediate):
                    self.present_scene()
                else:
                    self.present_updates()
                first_event = pygame.event.wait(max(1, next_frame - pygame.time.get_ticks()))
        finally:
            self.save_nickname()
            pygame.quit()


if __name__ == "__main__":
    Game().run()
