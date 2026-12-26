import os
import random
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_MOUSE_FOCUS_CLICKTHROUGH", "1")
try:
    import pygame
    import pygame.freetype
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
FRAME_RATE = 200
FRAME_INTERVAL = 1 / FRAME_RATE
FPS_BADGE = pygame.Rect(WIDTH - 149, 20, 119, 36)
WHITE = (255, 255, 255)
BLACK = (22, 24, 28)
BLUE = (30, 79, 164)
RED = (157, 50, 51)
SEA = (219, 235, 245)
LAND_BORDER = (119, 143, 161)
VIEWPORT_PURPLE = (133, 48, 189)
UI_TEXT = (231, 241, 251)
UI_MUTED = (178, 201, 218)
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
TECH_TABLE_LEFT = 88
TECH_TABLE_WIDTH = WIDTH - 2 * TECH_TABLE_LEFT
TECH_TABLE_TOP, TECH_TABLE_STEP = 280, 68
CONSTRUCTION_ROW_TOP, CONSTRUCTION_ROW_STEP = 536, 44
NICKNAME_FILE = Path(__file__).resolve().with_name("cf_nickname.txt")
BACKGROUND_MUSIC = Path(__file__).resolve().parent / "assets" / "BLOODSEEKER.mp3"


@dataclass(frozen=True)
class MineralGroup:
    name: str
    map_color: tuple
    panel_color: tuple
    minerals: tuple


MINERAL_GROUPS = (
    MineralGroup("基础资源", (17, 72, 146), (109, 185, 255), ("铁", "铜", "铝", "煤")),
    MineralGroup("进阶资源", (102, 43, 148), (199, 158, 255), ("锡", "镍", "钨", "铬", "锌", "锰", "铅", "铀")),
    MineralGroup("特殊矿物", (0, 98, 72), (107, 220, 151), ("硅", "磷", "硫", "石油", "萤石")),
)
DEPOSIT_COUNT = sum(len(group.minerals) for group in MINERAL_GROUPS)
GASES = ("氢", "氧", "氮", "氦")
LIQUIDS = tuple("液态" + gas for gas in GASES)
MINERAL_GROUPS += (
    MineralGroup("产出资源", (35, 98, 130), (116, 214, 235), ("钢", "水", "水泥", "混凝土", "炸药")),
    MineralGroup("气态", (151, 69, 38), (255, 185, 134), GASES),
    MineralGroup("液态", (30, 95, 141), (133, 211, 255), LIQUIDS),
)
MINERALS = tuple(name for group in MINERAL_GROUPS for name in group.minerals)
MINERAL_INDEX = {name: index for index, name in enumerate(MINERALS)}
MINERAL_COLORS = tuple((group.map_color, group.panel_color)
                       for group in MINERAL_GROUPS for _ in group.minerals)
MIN_DEPOSITS, MAX_DEPOSITS = 5, 10


def mineral_amounts(amounts):
    return tuple(amounts.get(name, 0) for name in MINERALS)


SITE_FLAGS = {"矿井": "has_mine", "采矿场": "has_mining_site"}
BUILDING_COSTS = {
    "矿井": mineral_amounts({}),
    "采矿场": mineral_amounts({"铁": 2, "铜": 2, "铝": 1, "煤": 2}),
    "电厂": mineral_amounts({"铁": 3, "铜": 1, "铝": 2, "煤": 1}),
    "冶炼厂": mineral_amounts({"铁": 4, "铜": 2, "铝": 3, "煤": 3}),
    "兵营": mineral_amounts({"钢": 2, "铁": 2, "铜": 1, "铝": 3, "煤": 2}),
    "水厂": mineral_amounts({"钢": 1, "铁": 5, "铜": 1, "铝": 3}),
    "水泥厂": mineral_amounts({"钢": 4, "铁": 3, "铜": 3, "铝": 3, "煤": 3}),
    "混凝土厂": mineral_amounts({"钢": 4, "铁": 4, "铜": 2, "铝": 3, "煤": 2}),
    "制气所": mineral_amounts({"混凝土": 3, "铁": 2}),
    "液态富集厂": mineral_amounts({"混凝土": 4, "铁": 2, "铝": 3}),
    "炸药厂": mineral_amounts({"混凝土": 4, "铝": 2}),
}
BUILDINGS = tuple(BUILDING_COSTS)

# 每座每回合最多加工一批，上游产物可在本回合继续加工。
RECIPES = {
    "冶炼厂": ({"铁": 1}, {"钢": 1}, 1),
    "水泥厂": ({"硅": 3, "水": 2}, {"水泥": 1}, 0),
    "混凝土厂": ({"水": 2, "水泥": 2}, {"混凝土": 1}, 0),
    "制气所": ({"镍": 4, "锌": 2, "锰": 3, "硅": 2, "磷": 1, "硫": 1, "水": 3},
              {"氢": 2, "氧": 1, "氮": 2, "氦": 1}, 2),
    "液态富集厂": (dict.fromkeys(GASES, 1), dict.fromkeys(LIQUIDS, 1), 2),
    "炸药厂": ({"铝": 2, "锰": 1, "硫": 1, "液态氦": 3}, {"炸药": 2}, 0),
}


RESOURCE_WEIGHTS = tuple(
    1 + sum(cost[i] > 0 for cost in BUILDING_COSTS.values())
    + sum(name in inputs for inputs, _, _ in RECIPES.values())
    for i, name in enumerate(MINERALS)
)


@lru_cache(maxsize=len(MINERALS))
def mineral_uses(mineral):
    """Derive per-building costs and per-batch uses from the game rules."""
    name = MINERALS[mineral]
    lines = []
    costs = [f"{building} {cost[mineral]}" for building, cost in BUILDING_COSTS.items() if cost[mineral]]
    for start in range(0, len(costs), 4):
        lines.append(("每座用  " if not start else "　　　  ") + "、".join(costs[start:start + 4]))
    for building, (inputs, outputs, _) in RECIPES.items():
        if building == "液态富集厂" and name in inputs:
            lines.append(f"液态富集厂每回合可将 1{name} 转为 1液态{name}")
        elif name in inputs:
            products = "、".join(f"{amount}{item}" for item, amount in outputs.items())
            lines.append(f"{building}每批用 {inputs[name]}{name}，产出 {products}")
    return tuple(lines) or ("可采集入库，当前暂无用途",)


TECH_BRANCHES = {
    "采矿场": ("采矿升级",),
    "电厂": ("电厂升级",),
    "冶炼厂": ("冶炼升级",),
    "兵营": ("兵力升级", "进攻", "防御", "通用战力", "运输"),
    "水厂": ("蓄水升级",),
    "制气所": ("制气升级",),
    "液态富集厂": ("富集升级",),
    "炸药厂": ("炸药升级",),
}
TREE_VIEW = pygame.Rect(88, 220, 1744, 816)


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
MIN_ZOOM_STEP, MAX_ZOOM_STEP = -2, 10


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
    deposits = range(DEPOSIT_COUNT)
    required = dict(zip(random.sample(range(len(layout)), len(deposits)), deposits))
    lands = []
    for i, (polygon, center, neighbors) in enumerate(layout):
        minerals = random.sample(deposits, random.randint(MIN_DEPOSITS, MAX_DEPOSITS))
        deposit = required.get(i)
        if deposit is not None and deposit not in minerals:
            minerals[0] = deposit
        lands.append(Land(polygon, center, set(neighbors), minerals=tuple(sorted(minerals))))
    return lands, crossings


# 按名称匹配本地符号，避免资源分组变动导致空心、实心互换。
MINERAL_SYMBOLS = {
    "铁": ("△", False), "铜": ("△", True),
    "铝": ("▽", False), "煤": ("▽", True),
    "锡": ("□", False), "镍": ("□", True),
    "钨": ("◇", False), "铬": ("◇", True),
    "锌": ("◁", False), "锰": ("◁", True),
    "铅": ("▷", False), "铀": ("▷", True),
    "硅": ("○", False), "磷": ("○", True),
    "硫": ("十", False), "石油": ("十", True),
    "萤石": ("✧", False),
    "钢": ("⬠", False), "水": ("梯形", False),
    "炸药": ("⬠", False), "水泥": ("⬠", False), "混凝土": ("⬠", False),
    "氢": ("六边形", False), "氧": ("六边形", True),
    "氮": ("梯形", True), "氦": ("✧", True),
}
SYMBOL_POINTS = {
    "六边形": ((-3,0), (-1.5,-3), (1.5,-3), (3,0), (1.5,3), (-1.5,3)),
    "⬠": ((0,-3), (3,-1), (2,3), (-2,3), (-3,-1)),
    "梯形": ((-1.5,-3), (1.5,-3), (3,3), (-3,3)),
    "△": ((0,-3), (3,3), (-3,3)),
    "▽": ((0,3), (3,-3), (-3,-3)),
    "□": ((-3,-3), (3,-3), (3,3), (-3,3)),
    "◇": ((0,-3), (3,0), (0,3), (-3,0)),
    "◁": ((-3,0), (3,-3), (3,3)),
    "▷": ((3,0), (-3,-3), (-3,3)),
    "十": ((-1,-3), (1,-3), (1,-1), (3,-1), (3,1), (1,1),
           (1,3), (-1,3), (-1,1), (-3,1), (-3,-1), (-1,-1)),
    "✧": ((0,-3), (1,-1), (3,0), (1,1), (0,3), (-1,1), (-3,0), (-1,-1)),
}

@lru_cache(maxsize=256)
def mineral_icon(mineral, size, on_dark):
    name = MINERALS[mineral]
    color = MINERAL_COLORS[mineral][on_dark]
    # Keep the pixel grid for small map marks. Supersample only larger symbols.
    factor = 4 if size >= 10 else 1
    size *= factor
    icon = pygame.Surface((size, size), pygame.SRCALPHA)
    shape, filled = MINERAL_SYMBOLS[name[2:] if name in LIQUIDS else name]
    width = 0 if filled else max(1, round(size / 8))
    if shape == "○":
        pygame.draw.circle(icon, color, (size // 2, size // 2), size // 2, width)
    else:
        points = [(round((x + 3) * (size - 1) / 6), round((y + 3) * (size - 1) / 6))
                  for x, y in SYMBOL_POINTS[shape]]
        if name in GASES:
            # 留出每条边中间的间隔，缩小后仍能辨认虚线。
            stroke = max(1, round(size / 9))
            for start, end in zip(points, points[1:] + points[:1]):
                a, b = pygame.Vector2(start), pygame.Vector2(end)
                pygame.draw.line(icon, color, a, a.lerp(b, .30), stroke)
                pygame.draw.line(icon, color, b, b.lerp(a, .30), stroke)
        elif name in LIQUIDS:
            pygame.draw.polygon(icon, color, points, max(1, round(size / 9)))
        else:
            pygame.draw.polygon(icon, color, points, width)
        if filled and (name in GASES or name in LIQUIDS):
            pygame.draw.circle(icon, color, (size // 2, size // 2), max(1, size // 7))
        if name == "炸药":
            mid, arm = size // 2, max(1, round(size * .17))
            pygame.draw.line(icon, color, (mid - arm, mid), (mid + arm, mid), width)
            pygame.draw.line(icon, color, (mid, mid - arm), (mid, mid + arm), width)
        elif name == "水泥":
            pygame.draw.line(icon, color, (1, size // 2), (size - 2, size // 2), width)
        elif name == "混凝土":
            pygame.draw.line(icon, color, (size // 2, 0), (size // 2, size - 1), width)
    if factor > 1:
        icon = pygame.transform.smoothscale_by(icon, 1 / factor)
        icon.fill((*color, 0), special_flags=pygame.BLEND_RGBA_MAX)
    return icon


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


def draw_building_icon(surface, center, color=BLACK, *, scale=1):
    x, y = center
    width = round(2 * scale)

    def point(dx, dy):
        return x + round(dx * scale), y + round(dy * scale)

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
        self.building_counts = {name: dict.fromkeys(self.mineral_totals, 0)
                                for name in BUILDINGS if name not in SITE_FLAGS}
        self.power_plants = self.building_counts["电厂"]
        self.smelters = self.building_counts["冶炼厂"]
        self.barracks = self.building_counts["兵营"]
        self.water_plants = self.building_counts["水厂"]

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
        electricity = 0 if self.power_stopped(self.side) else self.power_plants[self.side]
        reserves_per_land = 5 if self.round >= 4 else 0
        for land in self.lands:
            land.ready = 0
            if land.owner == self.side:
                powered = land.has_mining_site and electricity > 0
                if powered:
                    electricity -= 1
                if land.has_mine:
                    amount = 2 if powered else 1
                    for mineral in land.minerals:
                        minerals[mineral] += amount
                self.reserves[self.side] += reserves_per_land
                land.ready = land.troops

        water = MINERAL_INDEX["水"]
        room = max(0, self.water_capacity(self.side) - minerals[water])
        minerals[water] += min(room, 2 * self.water_plants[self.side])

        for building, (inputs, outputs, watts) in RECIPES.items():
            count = self.building_counts[building][self.side]
            if watts:
                count = min(count, electricity // watts)
                electricity -= count * watts
            if not count:
                continue
            if building == "液态富集厂":
                # 每座共用一份电力配额，四种气体分别结算。
                for gas, liquid in zip(GASES, LIQUIDS):
                    amount = min(count, minerals[MINERAL_INDEX[gas]])
                    minerals[MINERAL_INDEX[gas]] -= amount
                    minerals[MINERAL_INDEX[liquid]] += amount
                continue
            batches = min(count, *(minerals[MINERAL_INDEX[name]] // amount for name, amount in inputs.items()))
            for name, amount in inputs.items():
                minerals[MINERAL_INDEX[name]] -= batches * amount
            for name, amount in outputs.items():
                minerals[MINERAL_INDEX[name]] += batches * amount

    def water_capacity(self, owner):
        return self.water_plants[owner] * 50

    def building_count(self, owner, building):
        if building in SITE_FLAGS:
            return sum(land.owner == owner and getattr(land, SITE_FLAGS[building]) for land in self.lands)
        return self.building_counts[building][owner]

    def power(self, owner):
        supply = self.power_plants[owner]
        demand = self.building_count(owner, "采矿场")
        demand += sum(self.building_counts[name][owner] * watts for name, (_, _, watts) in RECIPES.items())
        return supply, demand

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

    def build(self, owner, index, building, quantity=1):
        if self.side != owner:
            return "请在自己的回合建造。"
        if building not in BUILDING_COSTS:
            return "此建筑尚未开放。"
        if quantity < 1:
            return "请输入有效的建造数量。"
        if building in SITE_FLAGS:
            if quantity != 1 or index is None or not 0 <= index < len(self.lands) or self.lands[index].owner != owner:
                return "请在地图上选择一块己方领地。"
            land = self.lands[index]
            if getattr(land, SITE_FLAGS[building]):
                return f"这块领地已经建有{building}。"
        stock = self.mineral_totals[owner]
        cost = tuple(needed * quantity for needed in BUILDING_COSTS[building])
        if any(available < needed for available, needed in zip(stock, cost)):
            return "矿物库存不足。"
        for mineral, needed in enumerate(cost):
            stock[mineral] -= needed
        if building in SITE_FLAGS:
            setattr(land, SITE_FLAGS[building], True)
        else:
            self.building_counts[building][owner] += quantity
        if building in ("电厂", "采矿场") or (building in RECIPES and RECIPES[building][2]):
            self.update_overload(owner)
        return None

    def unlocked_technologies(self, owner):
        return {tech for building, names in TECH_BRANCHES.items()
                if self.building_count(owner, building) for tech in names}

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
        return 100

    def defense_percent(self, owner):
        return 100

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

    def develop_economy(self):
        owner = self.side
        owned = [i for i, land in enumerate(self.lands) if land.owner == owner]
        if not owned:
            return
        for i in owned:
            if not self.lands[i].has_mine:
                self.build(owner, i, "矿井")

        stock = self.mineral_totals[owner]
        supply, demand = self.power(owner)

        def provide_power(extra):
            nonlocal supply
            while supply < demand + extra:
                if self.build(owner, None, "电厂"):
                    return False
                supply += 1
            return True

        # Secure the first generator before saving up for a smelter.
        if not provide_power(int(not supply and not demand)):
            return
        # Two cement plants feed one concrete plant. Three gas lines supply
        # enough liquid helium for one explosives plant per turn.
        lines = min(3, 1 + len(owned) // 100)
        targets = (
            ("冶炼厂", min(5, 1 + len(owned) // 8)),
            ("兵营", 1), ("水厂", 3), ("水泥厂", 2), ("混凝土厂", 1),
            ("水厂", 3 + (3 * lines + 1) // 2),
            ("制气所", 1), ("液态富集厂", 1), ("炸药厂", 1),
            ("制气所", lines), ("液态富集厂", lines),
        )
        # Protect scarce inputs for the first unfinished project while allowing
        # independent projects to proceed with surplus resources.
        reserved = [0] * len(stock)
        for building, goal in targets:
            needed = goal - self.building_count(owner, building)
            watts = RECIPES[building][2] if building in RECIPES else 0
            cost = BUILDING_COSTS[building]
            for _ in range(needed):
                if any(have < keep + use for have, keep, use in zip(stock, reserved, cost) if use):
                    for i, use in enumerate(cost):
                        reserved[i] = max(reserved[i], use)
                    break
                if not provide_power(watts):
                    return
                if self.build(owner, None, building):
                    break
                demand += watts

        # Prefer deposits that replenish scarce building and production inputs.
        valuable = self.resource_priorities()
        sites = [i for i in owned if not self.lands[i].has_mining_site]
        sites.sort(key=lambda i: sum(valuable[m] for m in self.lands[i].minerals), reverse=True)
        desired = max(1, len(owned) // 5) - (len(owned) - len(sites))
        for index in sites[:max(0, desired)]:
            costs = BUILDING_COSTS["采矿场"]
            power_cost = BUILDING_COSTS["电厂"] if supply <= demand else ()
            if any(stock[i] < reserved[i] + amount + (power_cost[i] if power_cost else 0)
                   for i, amount in enumerate(costs) if amount):
                break
            if not provide_power(1) or self.build(owner, index, "采矿场"):
                break
            demand += 1

    def resource_priorities(self):
        stock = self.mineral_totals[self.side]
        return [weight * (2 if stock[i] < 8 else 1)
                for i, weight in enumerate(RESOURCE_WEIGHTS)]

    def reinforce_front(self, fronts):
        owner = self.side
        # Neighbours with large armies or several attack routes need a garrison.
        def threat(i):
            enemies = [self.lands[j].troops for j in self.lands[i].neighbors
                       if self.lands[j].owner not in (0, owner)]
            return sum(enemies) + 5 * len(enemies) - self.lands[i].troops

        ranked = sorted(fronts, key=threat, reverse=True)
        for i in ranked:
            if threat(i) > self.reserves[owner] and all(
                    not self.lands[j].ready or self.lands[j].owner != owner or j not in fronts
                    for j in self.lands[i].neighbors):
                self.gather(i)
        available = self.reserves[owner]
        if not available:
            return
        # Give the most threatened point an extra share of reinforcements.
        chosen = ranked[:min(4, available)]
        share = available // (len(chosen) + 1)
        for i in chosen[1:]:
            if share:
                self.deploy(owner, i, share)
        self.deploy(owner, chosen[0], self.reserves[owner])

    def play_enemy(self):
        owner = self.side
        targets = [i for i, land in enumerate(self.lands) if land.owner not in (0, owner)]
        owned = [i for i, land in enumerate(self.lands) if land.owner == owner]
        if not owned:
            return
        if targets:
            distance = distances(self.lands, targets)
            fronts = {i for i in owned if distance[i] == 1}
            if fronts:
                self.reinforce_front(fronts)
            elif self.reserves[owner]:
                self.deploy(owner, min(owned, key=distance.get), self.reserves[owner])

            # Combine armies only when no individual neighbour can win.
            for target in sorted(targets, key=lambda i: self.lands[i].troops):
                sources = self.attack_sources(target)
                if len(sources) < 2:
                    continue
                minimum = self.minimum_attackers(self.lands[target])
                troops = [self.lands[i].ready for i in sources]
                if max(troops) < minimum <= sum(troops):
                    self.joint_attack(target)
            weights = self.resource_priorities()
            for i in sorted(owned, key=lambda i: -self.lands[i].ready):
                if self.lands[i].ready:
                    self.expand_from(i, distance, weights)
        # Newly captured territories can receive a mine before ending the turn.
        self.develop_economy()

    def expand_from(self, index, distance, weights):
        land = self.lands[index]
        candidates = [i for i in land.neighbors if self.lands[i].owner != self.side]
        def priority(i):
            target = self.lands[i]
            resources = sum(weights[m] for m in target.minerals)
            return (not target.owner, distance[i], -resources, target.troops, i)

        remaining = land.ready
        orders = []
        for target in sorted(candidates, key=priority):
            minimum = self.minimum_attackers(self.lands[target])
            if minimum <= remaining:
                orders.append((target, minimum))
                remaining -= minimum

        if orders:
            # Keep defenders on exposed borders instead of emptying every source.
            hostile = [i for i in candidates if self.lands[i].owner and
                       all(i != target for target, _ in orders)]
            if hostile:
                remaining -= min(remaining, max(self.lands[i].troops for i in hostile))
            extra, remainder = divmod(remaining, len(orders))
            for position, (target, minimum) in enumerate(orders):
                self.move(index, target, minimum + extra + (position < remainder))
            return

        closer = (target for target in land.neighbors
                  if self.lands[target].owner == self.side and distance[target] < distance[index])
        target = min(closer, key=lambda i: (distance[i], self.lands[i].troops), default=None)
        if target is not None:
            self.move(index, target)


@lru_cache(maxsize=1)
def pingfang_faces():
    # Font collections differ across macOS releases. Select SC faces by name and weight.
    if sys.platform != "darwin":
        return None
    paths = [Path("/System/Library/Fonts/PingFang.ttc")]
    paths.extend(Path("/System/Library/AssetsV2").glob("com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc"))
    for path in paths:
        if not path.is_file():
            continue
        faces = []
        for index in range(32):
            try:
                face = pygame.freetype.Font(str(path), 24, font_index=index)
                if face.name == "PingFang SC":
                    faces.append((sum(face.render_raw("世界地图")[0]), index))
            except (OSError, ValueError, RuntimeError, pygame.error):
                break
        if len(faces) >= 3:
            faces.sort()
            return str(path), faces[-3][1], faces[-1][1]
    return None


class ChineseFont:
    def __init__(self, path, index, size):
        self.face = pygame.freetype.Font(path, size, font_index=index)
        self.face.kerning = True
        self.face.pad = True

    def size(self, text):
        return self.face.get_rect(text).size

    def render(self, text, antialias, color):
        return self.face.render(text, color)[0]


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
        self.screen = self.display
        self.map_screen = self.screen.subsurface(MAP_VIEW)
        self.map_cache = None
        self.map_cache_key = None
        self.scene_dirty = True
        self.hovered_button = None
        self.visible_buttons = []
        self.enemy_count = 1
        self.spectating = False
        self.watch_owner = PLAYER
        self.watch_speed = 1
        pygame.display.set_caption("CF世界纷争")
        self.fps = None
        self.fps_badge = None
        self.fps_badge_value = None
        self.fps_frames = 0
        self.fps_sample_at = 0
        self.menu_background = self.build_menu_background()
        self.technology_background = self.build_interface_background((115, 8))
        self.chinese_faces = pingfang_faces()
        self.regular_font, self.bold_font = font_paths()
        din = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
        self.number_font = din if os.path.isfile(din) else pygame.font.match_font(
            ("dejavusansmono", "consolas", "arial"), bold=True)
        self.fonts = {}
        self.running = True
        self.match = None
        self.loading = None
        self.transition_image = None
        self.camera = MAP_VIEW.copy()
        self.camera_dirty = False
        self.zoom_step = 0
        self.minimap_drag = None
        self.hover_land = None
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
        self.technology_section = "矿物与建筑"
        self.building_notice = ""
        self.technology_quantity = ""
        self.panel_building = None
        self.placing = None
        self.reset_tree()
        self.split_target = None
        self.split_amount = ""
        self.joint_mode = False

    def font(self, size, style):
        key = (size, style)
        if key not in self.fonts:
            if self.chinese_faces and style in ("regular", "bold"):
                path, regular, bold = self.chinese_faces
                self.fonts[key] = ChineseFont(path, bold if style == "bold" else regular, size)
                return self.fonts[key]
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
        self.label("世界纷争", (x, 122 if self.chinese_faces else 131), 99, UI_TEXT, style="bold")

    def draw_troop_count(self, surface, troops, center, color, scale=1):
        x, y = center
        number = str(troops)
        size = round(15 * scale)
        unit = render_text(self.font(round(10 * scale), "number"), "W", color)
        gap = round(scale)
        while size > round(9 * scale) and self.font(size, "number").size(number)[0] + unit.get_width() > 37 * scale:
            size -= 1
        value = render_text(self.font(size, "number"), number, color)
        width = value.get_width() + unit.get_width() + gap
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

    skirmish_button = pygame.Rect(1370, 337, 189, 52)
    watch_button = pygame.Rect(1573, 337, 189, 52)
    nickname_box = pygame.Rect(1370, 440, 392, 58)
    nickname_area = pygame.Rect(1370, 440, 392, 86)
    fewer_enemies_button = pygame.Rect(1572, 552, 50, 48)
    more_enemies_button = pygame.Rect(1712, 552, 50, 48)
    start_button = pygame.Rect(1370, 651, 392, 68)
    quit_button = pygame.Rect(1370, 738, 392, 54)
    building_tab = pygame.Rect(88, 135, 298, 48)
    power_tab = pygame.Rect(400, 135, 142, 48)
    troops_tab = pygame.Rect(556, 135, 142, 48)
    research_tab = pygame.Rect(712, 135, 142, 48)
    technology_tabs = ((building_tab, "矿物与建筑"), (power_tab, "电力"),
                       (troops_tab, "兵力"), (research_tab, "科技树"))
    deploy_button = pygame.Rect(1636, 838, 164, 50)
    technology_back_button = pygame.Rect(1656, 54, 176, 48)
    building_names = tuple(pygame.Rect(110, CONSTRUCTION_ROW_TOP + 3 + row * CONSTRUCTION_ROW_STEP, 170, 35)
                           for row in range(len(BUILDINGS)))
    panel_confirm = pygame.Rect(968, 610, 260, 54)
    panel_cancel = pygame.Rect(700, 610, 226, 54)
    watch_stats_button = pygame.Rect(1510, 1025, 160, 42)
    watch_factions = tuple(pygame.Rect(906 + i * 133, 135, 121, 48) for i in range(MAX_ENEMIES + 1))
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
        self.interface_button(self.skirmish_button, "遭遇战", primary=not self.spectating, size=24)
        self.interface_button(self.watch_button, "观战", primary=self.spectating, size=24)
        if self.spectating:
            self.label("所有阵营由电脑控制，自动轮流行动。", (1370, 423), 21, UI_TEXT)
            self.label("拖动小地图切换视角，滚轮缩放。", (1370, 467), 20, UI_MUTED)
        else:
            self.label("游戏昵称", (1370, 407), 21, UI_MUTED)
            self.draw_nickname()
        self.label("电脑阵营" if self.spectating else "敌军数量", (1370, 563), 23, UI_MUTED)
        self.interface_button(self.fewer_enemies_button, "−", enabled=self.enemy_count > 1, size=28)
        self.label(str(self.enemy_count + int(self.spectating)), (1667, 576), 35, UI_TEXT, True, style="number")
        self.interface_button(self.more_enemies_button, "+", enabled=self.enemy_count < MAX_ENEMIES, size=26)
        self.interface_button(self.start_button, "开始观战" if self.spectating else "开始游戏", primary=True, size=26)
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
        self.label("战况" if self.spectating else "科技", (106, 45), 55, UI_TEXT, style="bold")
        if self.spectating:
            self.label(f"第 {self.match.round} 回合    {self.faction_name(self.match.side)} 行动中",
                       (290, 70), 22, UI_MUTED)
            if self.technology_section == "科技树":
                for owner, rect in zip(self.match.reserves, self.watch_factions):
                    self.interface_button(rect, self.faction_name(owner), primary=self.watch_owner == owner)
                self.label("亮色表示已解锁，暗色表示未解锁", (850, 70), 20, UI_MUTED)
        self.interface_button(self.technology_back_button, "‹  返回地图")
        for tab, name in self.technology_tabs:
            self.interface_button(tab, name, primary=self.technology_section == name)
        pygame.draw.line(self.screen, UI_BORDER, (88, 201), (1832, 201))
        pages = {"矿物与建筑": self.draw_buildings, "电力": self.draw_power,
                 "兵力": self.draw_reserves, "科技树": self.draw_research}
        pages[self.technology_section]()

    def draw_technology_row(self, y, height=58):
        self.interface_panel(pygame.Rect(TECH_TABLE_LEFT, y, TECH_TABLE_WIDTH, height))

    def draw_mineral_stock(self):
        self.label("阵营", (112, 257), 21, UI_MUTED, style="bold")
        columns = []
        x = 352
        cell_width = 47
        for group in MINERAL_GROUPS:
            span = len(group.minerals) * cell_width
            self.label(group.name, (x + span // 2, 233), 18, group.panel_color, True, style="bold")
            pygame.draw.line(self.screen, group.panel_color, (x + 6, 249), (x + span - 6, 249))
            for column, name in enumerate(group.minerals):
                mineral = MINERAL_INDEX[name]
                center = x + column * cell_width + cell_width // 2
                draw_mineral(self.screen, mineral, (center, 261), size=16, on_dark=True)
                self.label(name, (center, 281), 16, group.panel_color, True, max_width=45)
                columns.append((mineral, center, group.panel_color))
            x += span + 10
        for owner, totals in self.match.mineral_totals.items():
            y = 294 + (owner - PLAYER) * 30
            self.draw_technology_row(y, 28)
            name = self.faction_name(owner) + ("（己方）" if owner == PLAYER and not self.spectating else "")
            self.label(name, (112, y + 2), 18, FACTION_COLORS[owner - 1][1], style="bold", max_width=215)
            for mineral, center, color in columns:
                self.label(str(totals[mineral]), (center, y + 14), 19, color, True, style="number",
                           max_width=cell_width - 8)

    def draw_power(self):
        for x, label in zip((112, 490, 720, 948, 1438),
                            ("阵营", "每回合发电", "每回合需求", "负载率", "状态")):
            self.label(label, (x, 235), 21, UI_MUTED, style="bold")
        for owner in self.match.reserves:
            y = TECH_TABLE_TOP + (owner - PLAYER) * TECH_TABLE_STEP
            self.draw_technology_row(y)
            supply, demand = self.match.power(owner)
            ratio = demand / supply if supply else (float("inf") if demand else 0)
            color = UI_DANGER if ratio > 1 else UI_WARNING if ratio > .7 else UI_ACCENT
            name = self.faction_name(owner)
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

        self.label("每回合按采矿场、冶炼厂、制气所、液态富集厂的顺序供电，余电不储存。", (110, 804), 21, UI_MUTED)
        self.label("每座采矿场和冶炼厂各需 1 电，每座制气所和液态富集厂各需 2 电。持续超负荷两回合后，用电建筑全部停工。", (110, 847), 21, UI_MUTED)

    def draw_reserves(self):
        columns = (112, 595, 1010, 1425)
        for x, label in zip(columns, ("阵营", "总兵力", "现役兵力", "预备役")):
            self.label(label, (x, 235), 21, UI_MUTED, style="bold")
        for owner, reserves in self.match.reserves.items():
            y = TECH_TABLE_TOP + (owner - PLAYER) * TECH_TABLE_STEP
            self.draw_technology_row(y)
            name = self.faction_name(owner)
            active = self.match.active_troops(owner)
            self.label(name, (112, y + 14), 24, FACTION_COLORS[owner - 1][1], max_width=350)
            for x, count in zip(columns[1:], (active + reserves, active, reserves)):
                self.label(f"{count}W", (x, y + 13), 27, UI_TEXT, style="number")
        if self.spectating:
            return
        self.interface_panel(pygame.Rect(88, 810, TECH_TABLE_WIDTH, 108))
        target = f"领地 {self.selected + 1}" if self.selected is not None else "请先在地图上选中己方领地"
        self.label("预备役部署", (112, 828), 26, UI_TEXT, style="bold")
        self.label(target, (112, 868), 20, UI_MUTED)
        self.label("键盘输入部署数量（W）", (1090, 851), 20, UI_MUTED)
        self.interface_panel(pygame.Rect(1340, 838, 280, 50), fill=UI_FIELD)
        self.label(self.technology_quantity or "0", (1360, 846), 28, UI_TEXT, style="number")
        self.interface_button(self.deploy_button, "部署", primary=True)
        self.label(self.building_notice, (112, 936), 21, UI_ACCENT)

    def reset_tree(self):
        self.tree_scale = 1.0
        self.tree_offset = pygame.Vector2(TREE_VIEW.center)
        self.tree_drag = None

    def pan_tree(self, offset):
        # Keep a building or upgrade node visible even at the corners.
        scale = self.tree_scale
        inset = TREE_VIEW.inflate(-120, -90)
        self.tree_offset.update(
            max(inset.left - 749 * scale, min(inset.right + 749 * scale, offset.x)),
            max(inset.top - 75 * scale, min(inset.bottom + 112 * scale, offset.y)))
        self.scene_dirty = True

    def zoom_tree(self, pos, steps):
        anchor = pygame.Vector2(pos)
        previous = self.tree_scale
        self.tree_scale = max(.55, min(3, previous * 1.15 ** max(-20, min(20, steps))))
        self.pan_tree(anchor + (self.tree_offset - anchor) * (self.tree_scale / previous))

    def draw_research(self):
        scale = self.tree_scale
        unlocked = self.match.unlocked_technologies(self.watch_owner if self.spectating else PLAYER)
        self.interface_panel(TREE_VIEW, fill=UI_FIELD)
        self.screen.set_clip(TREE_VIEW.inflate(-4, -4))

        def point(x, y):
            v = self.tree_offset + pygame.Vector2(x, y) * scale
            return round(v.x), round(v.y)

        def branch(start, end, active):
            x, y = start
            u, v = end
            mid = (y + v) // 2
            pygame.draw.lines(self.screen, UI_ACCENT if active else UI_BORDER, False,
                              [point(x, y), point(x, mid), point(u, mid), point(u, v)], max(1, round(2 * scale)))

        nodes = [("科技", (0, -305), True)]
        # Draw unlocked paths last so shared lines stay highlighted.
        branches = sorted(enumerate(TECH_BRANCHES.items()), key=lambda item: item[1][1][0] in unlocked)
        for column, (building, names) in branches:
            x = (column - (len(TECH_BRANCHES) - 1) / 2) * 214
            active = names[0] in unlocked
            branch((0, -305), (x, -112), active)
            branch((x, -112), (x, 75), active)
            nodes.extend([(building, (x, -112), active), (names[0], (x, 75), active)])
            for i, name in enumerate(names[1:]):
                target = (x + (i - 1.5) * 254, 295)
                branch((x, 75), target, active)
                nodes.append((name, target, active))
        for name, pos, active in nodes:
            rect = pygame.Rect(0, 0, round(194 * scale), round(74 * scale))
            rect.center = point(*pos)
            self.interface_panel(rect, border=UI_ACCENT if active else UI_BORDER)
            self.label(name, rect.center, round(25 * scale), UI_ACCENT if active else UI_MUTED,
                       True, style="bold")
        self.screen.set_clip(None)

    def draw_building_comparison(self):
        self.label("各阵营建筑数量", (112, 533), 23, UI_TEXT, style="bold")
        columns = [(name, 350 + i * 125) for i, name in enumerate(BUILDINGS)]
        for name, x in columns:
            self.label(name, (x, 601), 19, UI_MUTED, True)
        self.label("蓄水上限", (1731, 601), 19, UI_MUTED, True)
        for owner in self.match.reserves:
            y = 626 + (owner - PLAYER) * 55
            self.draw_technology_row(y, 49)
            self.label(self.faction_name(owner), (112, y + 10), 21, FACTION_COLORS[owner - 1][1])
            for name, x in columns:
                count = self.match.building_count(owner, name)
                self.label(str(count), (x, y + 24), 23, UI_TEXT if count else UI_DIM, True, style="number")
            self.label(str(self.match.water_capacity(owner)), (1731, y + 24), 23, UI_ACCENT, True, style="number")

    def draw_buildings(self):
        self.draw_mineral_stock()
        if self.spectating:
            self.draw_building_comparison()
            return
        self.label("点击建筑名称查看详情", (110, 506), 20, UI_MUTED)
        water = self.match.mineral_totals[PLAYER][MINERAL_INDEX["水"]]
        details = {
            "矿井": "每回合开采本地每种矿物各 1 份，每块领地限一座",
            "采矿场": "有矿井且供电时每种矿物额外 +1 · 用电 1 · 解锁采矿升级",
            "电厂": "每回合发电 1 · 解锁电厂升级",
            "兵营": "解锁兵力升级",
            "水厂": f"每回合 +2 水 · 每座容量 50 · 共享 {water}/{self.match.water_capacity(PLAYER)} · 解锁蓄水升级",
        }
        for name, (inputs, outputs, watts) in RECIPES.items():
            if name == "液态富集厂":
                details[name] = "每回合氢、氧、氮、氦各液化 1 份 · 耗电 2 · 解锁富集升级"
                continue
            source = " ".join(f"{amount}{item}" for item, amount in inputs.items())
            result = " ".join(f"{amount}{item}" for item, amount in outputs.items())
            details[name] = f"每回合 {source} → {result}"
            if watts:
                details[name] += f" · 耗电 {watts}"
            if name in TECH_BRANCHES:
                details[name] += f" · 解锁{TECH_BRANCHES[name][0]}"
        for name, button in zip(BUILDINGS, self.building_names):
            y = button.y - 3
            self.draw_technology_row(y, 41)
            self.interface_button(button, name)
            self.label(f"× {self.match.building_count(PLAYER, name)}", (302, y + 6), 21, UI_ACCENT)
            self.label(format_minerals(BUILDING_COSTS[name]) or "免费", (419, y + 6), 20, UI_TEXT, max_width=385)
            self.label(details[name], (820, y + 6), 20, UI_MUTED, max_width=985)
        self.label(self.building_notice, (112, 1024), 22, UI_ACCENT)
        name = self.panel_building
        if not name:
            return
        self.visible_buttons.clear()
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((3, 10, 22, 180))
        self.screen.blit(shade, (0, 0))
        self.interface_panel(pygame.Rect(510, 322, 900, 420), border=UI_ACCENT)
        self.label(name, (564, 357), 36, UI_TEXT, style="bold")
        self.label(details[name], (564, 422), 22, UI_MUTED, max_width=790)
        self.label("每座所需  " + (format_minerals(BUILDING_COSTS[name]) or "免费"), (564, 478), 22, UI_TEXT)
        local = name in SITE_FLAGS
        hint = "在地图上点击己方领地即可完成选址" if local else f"数量  {self.technology_quantity or '1'}    键盘输入数量，默认 1 座"
        self.label(hint, (564, 538), 21, UI_ACCENT)
        self.interface_button(self.panel_cancel, "取消")
        self.interface_button(self.panel_confirm, "前往地图选址" if local else "确认", primary=True)
        self.label(self.building_notice, (564, 684), 19, UI_WARNING)

    def faction_name(self, owner):
        if self.spectating:
            return f"电脑 {owner}"
        return self.nickname if owner == PLAYER else f"敌军 {owner - 1}"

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
            name = self.faction_name(owner) + ("（己方）" if owner == PLAYER and not self.spectating else "")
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
            pygame.draw.aalines(self.terrain_surface, LAND_BORDER, True, points)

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
            pygame.draw.aalines(surface, LAND_BORDER, True, points)

    def draw_map_terrain(self):
        match = self.match
        lands = match.lands
        camera = self.camera
        sx, sy = MAP_VIEW.w / camera.w, MAP_VIEW.h / camera.h
        # Keep overlays in the cache only while their game state is unchanged.
        state = tuple((land.troops, land.has_mine, land.has_mining_site,
                       land.ready if self.joint_mode else 0) for land in lands if land.owner)
        key = (camera.size, self.map_owners, state, self.selected, self.started, self.joint_mode, match.side)
        if self.map_cache_key != key or not self.cache_area.contains(camera):
            # A bounded buffer allows panning without redrawing the entire world at 4x.
            area = camera.inflate(camera.w // 2, camera.h // 2)
            area.size = min(area.w, match.bounds.w), min(area.h, match.bounds.h)
            area.clamp_ip(match.bounds)
            size = round(area.w * sx), round(area.h * sy)
            self.map_cache = self.render_map_area(area, size, sx, sy)
            self.cache_area = area
            self.map_cache_key = key
        x = round((camera.x - self.cache_area.x) * sx)
        y = round((camera.y - self.cache_area.y) * sy)
        self.map_screen.blit(self.map_cache, (0, 0), (x, y, MAP_VIEW.w, MAP_VIEW.h))

    def render_map_area(self, camera, size_px, sx, sy):
        match = self.match
        lands = match.lands
        magnified = sx > 1
        visible = [(i, land) for i, land in enumerate(lands) if camera.colliderect(land.bounds.inflate(14, 12))]
        surface = pygame.Surface(size_px if magnified else camera.size).convert()
        if not magnified:
            sx = sy = 1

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
                color = FACTION_COLORS[land.owner - 1][0]
                self.draw_troop_count(surface, land.troops, project((x, y - 13)), color, sx)
            if land.minerals:
                count = len(land.minerals)
                mx, my, rows, size = mineral_cluster_position(land.polygon, land.center, count, bool(land.owner))
                pixel_size = None
                if magnified:
                    width, height = mineral_cluster_size(count, rows, size)
                    pixel_size = round(width * sx), round(height * sy)
                surface.blit(mineral_cluster(land.minerals, rows, size, pixel_size), project((mx, my)))
            if land.has_mine:
                mx = x - 6 if land.has_mining_site else x
                pygame.draw.lines(surface, RED, False, [project((mx + dx, y + dy)) for dx, dy in
                                  ((-4, 13), (-4, 21), (4, 21), (4, 13))], max(1, round(2 * sx)))
                pygame.draw.line(surface, RED, project((mx, y + 13)), project((mx, y + 21)), max(1, round(sx)))
            if land.has_mining_site:
                draw_building_icon(surface, project((x + 6 if land.has_mine else x, y + 17)), RED, scale=sx)
        if surface.get_size() != size_px:
            return pygame.transform.smoothscale(surface, size_px)
        return surface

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
        x = 440
        for group in MINERAL_GROUPS:
            start = x
            self.label(group.name, (x, 10), 16, group.map_color, style="bold")
            for name in group.minerals:
                label = name[2:] if name in LIQUIDS else name
                draw_mineral(self.screen, MINERAL_INDEX[name], (x + 7, 49), size=14)
                self.label(label, (x + 17, 38), 16, group.map_color)
                x += 21 + 16 * len(label)
            pygame.draw.line(self.screen, group.map_color, (start, 32), (x - 6, 32))
            x += 14

    def draw_land_info(self, index):
        land = self.match.lands[index]
        owner = land.owner
        x = round((land.center[0] - self.camera.left) * MAP_VIEW.w / self.camera.w)
        y = round((land.center[1] - self.camera.top) * MAP_VIEW.h / self.camera.h) + MAP_VIEW.top
        gap = max(56, round(32 * MAP_VIEW.w / self.camera.w))
        rows = [(mineral, mineral_uses(mineral)) for mineral in land.minerals]
        height = 67 + sum(12 + 23 * len(lines) for _, lines in rows)
        panel = pygame.Rect(x + gap, y - height // 2, 548, height)
        bounds = MAP_VIEW.inflate(-32, -32)
        panel.clamp_ip(bounds)
        if panel.left < x + gap or panel.colliderect(self.minimap_rect.inflate(24, 24)):
            panel.right = x - gap
            panel.clamp_ip(bounds)
        self.interface_panel(panel, border=UI_ACCENT)
        left, top = panel.x + 18, panel.y + 12
        affiliation = "中立" if not owner else self.faction_name(owner) if self.spectating or owner != PLAYER else "己方"
        self.label(affiliation, (left, top), 18, UI_TEXT, style="bold")
        if owner:
            self.label(f"{land.troops} W", (panel.right - 110, top), 20, UI_ACCENT, style="number", max_width=88)
        buildings = [building for building, flag in SITE_FLAGS.items() if getattr(land, flag)]
        self.label("  ·  ".join(buildings) or "无建筑", (left + 90, top + 1), 16, UI_MUTED)
        top += 30
        for mineral, lines in rows:
            pygame.draw.line(self.screen, UI_BORDER, (left, top), (panel.right - 18, top))
            draw_mineral(self.screen, mineral, (left + 10, top + 18), size=17, on_dark=True)
            self.label(MINERALS[mineral], (left + 29, top + 5), 18, UI_TEXT, style="bold")
            for i, line in enumerate(lines):
                self.label(line, (left + 88, top + 6 + 23 * i), 16, UI_MUTED, max_width=422)
            top += 12 + 23 * len(lines)

    def draw_map(self):
        self.screen.fill(WHITE, (0, 0, WIDTH, MAP_VIEW.top))
        match = self.match
        lands = match.lands
        self.refresh_map_surfaces()
        self.draw_map_terrain()
        self.draw_minimap()
        if self.hover_land is not None and self.minimap_drag is None and self.paused_at is None:
            self.draw_land_info(self.hover_land)

        self.label("观战" if self.spectating else "世界地图", (32, 13), 36, style="bold")
        if self.started:
            side = self.faction_name(match.side)
            self.label(f"第 {match.round} 回合 · {side}行动", (32, 59), max_width=398)
            self.draw_faction_totals()
        else:
            self.label("选择一块土地作为起点", (32, 59))
        self.draw_mineral_legend()
        self.label("颜色表示电脑阵营    虚线：海上通路" if self.spectating else "蓝色：己方    敌军按颜色编号    虚线：海上通路", (550, 63), 17)

        pygame.draw.rect(self.screen, (242, 246, 252), (0, MAP_VIEW.bottom, WIDTH, HEIGHT - MAP_VIEW.bottom))
        if self.placing:
            self.button(self.technology_button, "取消选址", False)
            self.label(self.notice, (165, 1031), 22, BLUE)
            return
        if self.spectating:
            self.button(self.technology_button, f"{self.watch_speed}× 倍速", False)
            self.button(self.end_match_button, "退出观战", False)
            self.button(self.watch_stats_button, "战况")
            self.label(self.notice, (278, 1031), 21)
            return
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
        if not self.spectating and self.nickname_box.collidepoint(position):
            self.set_editing(True)
            return
        self.set_editing(False)
        if self.skirmish_button.collidepoint(position) or self.watch_button.collidepoint(position):
            self.spectating = self.watch_button.collidepoint(position)
            self.scene_dirty = True
        elif self.fewer_enemies_button.collidepoint(position):
            self.enemy_count = max(1, self.enemy_count - 1)
            self.scene_dirty = True
        elif self.more_enemies_button.collidepoint(position):
            self.enemy_count = min(MAX_ENEMIES, self.enemy_count + 1)
            self.scene_dirty = True
        elif self.start_button.collidepoint(position):
            self.loading = self.prepare_match()
            self.loading_start = pygame.time.get_ticks()
            self.loading_progress = 0
            self.loading_text = "生成领地与矿藏"
            self.transition_image = self.screen.copy()
            self.scene_dirty = True
        elif self.quit_button.collidepoint(position):
            self.running = False

    def prepare_match(self):
        self.reset_tree()
        self.hover_land = None
        self.match = Match(self.enemy_count)
        yield 25, "绘制大陆边界"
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
        self.map_cache_key = None
        yield 45, "分配阵营与起点" if self.spectating else "准备起点选择"
        self.technology_section = "矿物与建筑"
        self.started = False
        self.selected = None
        self.joint_mode = False
        if self.spectating:
            self.watch_speed = 1
            self.watch_owner = PLAYER
            home = random.randrange(len(self.match.lands))
            self.match.start(home)
            self.started = True
            self.camera.center = self.match.lands[home].center
            self.camera.clamp_ip(self.match.bounds)
            self.zoom_map(MAP_VIEW.center, MIN_ZOOM_STEP)
            self.notice = "观战中 · 点击倍速切换速度，按 Esc 暂停。"
        else:
            self.notice = "点击任一块土地，再确认。"
        self.scene_dirty = True
        yield 55, "布置矿物标记"
        lands = self.match.lands
        for offset in range(0, len(lands), 50):
            for land in lands[offset:offset + 50]:
                mineral_cluster_position(land.polygon, land.center, len(land.minerals), bool(land.owner))
            yield 55 + 30 * min(offset + 50, len(lands)) // len(lands), "布置矿物标记"
        self.refresh_map_surfaces()
        yield 90, "绘制世界地图"
        self.draw_map_terrain()
        yield 100, "准备就绪"

    def advance_loading(self, now):
        elapsed = now - self.loading_start
        if self.loading_progress < 100:
            if elapsed >= 160 + self.loading_progress * 9:
                self.loading_progress, self.loading_text = next(self.loading)
                if self.loading_progress == 100:
                    self.fade_start = now + 120
        elif now >= self.fade_start + 300:
            self.loading = None
            self.transition_image = None
            if self.spectating:
                self.enemy_at = now + 450
        self.scene_dirty = True

    def draw_loading(self, now):
        elapsed = now - self.loading_start
        if self.loading_progress == 100 and now >= self.fade_start:
            if self.transition_image is None:
                self.transition_image = self.screen.copy()
            self.draw_map()
            alpha = max(0, 255 - (now - self.fade_start) * 255 // 300)
            self.transition_image.set_alpha(alpha)
            self.screen.blit(self.transition_image, (0, 0))
            return
        self.screen.blit(self.technology_background, (0, 0))
        mode = "观战" if self.spectating else "遭遇战"
        self.label(f"{mode}    /    世界地图", (398, 132), 37, UI_TEXT, style="bold")
        self.label(f"{self.enemy_count + 1} 个阵营", (1370, 146), 22, UI_MUTED)
        field = pygame.Rect(398, 230, 1124, 502)
        self.screen.blit(self.menu_background, field, (108, 381, field.w, field.h))
        sweep = field.x + int(field.w * min(1, elapsed / 1100))
        pygame.draw.line(self.screen, UI_ACCENT, (sweep, field.y), (sweep, field.bottom), 2)
        pygame.draw.rect(self.screen, UI_BORDER, field, 1, border_radius=8)
        self.label(self.loading_text, (398, 785), 24, UI_TEXT)
        self.label(f"{self.loading_progress}%", (1476, 802), 31, UI_ACCENT, True, style="number")
        bar = pygame.Rect(398, 851, field.w, 7)
        pygame.draw.rect(self.screen, UI_BORDER, bar, border_radius=4)
        bar.width = bar.w * self.loading_progress // 100
        if bar.width:
            pygame.draw.rect(self.screen, UI_ACCENT, bar, border_radius=4)
        self.label("Esc 返回主界面", (398, 890), 17, UI_MUTED)
        if elapsed < 160:
            self.transition_image.set_alpha(255 - elapsed * 255 // 160)
            self.screen.blit(self.transition_image, (0, 0))
        else:
            self.transition_image = None

    def return_to_menu(self, result=""):
        self.loading = self.transition_image = None
        self.close_split()
        self.close_panel()
        self.placing = None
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
        self.map_cache = None
        self.map_cache_key = None
        self.minimap_surface = None
        self.minimap_polygons = ()
        self.map_owners = None
        self.hovered_button = None
        self.scene_dirty = True

    def finish_if_won(self):
        winner = self.match.winner()
        if winner:
            name = self.faction_name(winner)
            self.return_to_menu(f"{name}获胜！")
        return winner

    def set_camera(self, position):
        previous = self.camera.topleft
        self.camera.topleft = position
        self.camera.clamp_ip(self.match.bounds)
        self.camera_dirty |= self.camera.topleft != previous

    def map_view_fraction(self, position):
        x, y = position
        return ((x - MAP_VIEW.left) / MAP_VIEW.width, (y - MAP_VIEW.top) / MAP_VIEW.height)

    def zoom_map(self, position, steps):
        self.zoom_step = max(MIN_ZOOM_STEP, min(MAX_ZOOM_STEP, self.zoom_step + steps))
        scale = min(4.0, ZOOM_FACTOR ** self.zoom_step)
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

    def land_at(self, position):
        x, y = self.map_view_fraction(position)
        point = self.camera.left + x * self.camera.width, self.camera.top + y * self.camera.height
        return next((i for i, land in enumerate(self.match.lands)
                     if land.bounds.collidepoint(point) and contains(land.polygon, point)), None)

    def finish_placement(self, index=None):
        if index is not None:
            error = self.match.build(PLAYER, index, self.placing)
            if error:
                self.notice = error
                return
            self.selected = index
            self.building_notice = f"已在领地 {index + 1} 完成{self.placing}。"
        self.placing = None
        self.minimap_drag = None
        self.technology_open = True
        self.notice = ""

    def map_click(self, position):
        if self.minimap_rect.inflate(8, 8).collidepoint(position):
            if self.minimap_rect.collidepoint(position) and (self.split_target is None or self.split_target < 0):
                self.minimap_click(position)
            return

        if self.spectating:
            if self.end_match_button.collidepoint(position):
                self.return_to_menu()
            elif self.watch_stats_button.collidepoint(position):
                self.technology_open = True
                self.minimap_drag = None
            elif self.technology_button.collidepoint(position):
                self.watch_speed = {1: 2, 2: 4, 4: 1}[self.watch_speed]
                self.enemy_at = pygame.time.get_ticks() + 450 // self.watch_speed
            return
        if self.placing:
            if self.technology_button.collidepoint(position):
                self.finish_placement()
            elif MAP_VIEW.collidepoint(position):
                index = self.land_at(position)
                if index is not None:
                    self.finish_placement(index)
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
        index = self.land_at(position)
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
        lands = self.match.lands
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
            text = self.font(19, "number").render("IDLE" if self.fps == 0 else f"{value} FPS", True, WHITE)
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
        if self.loading is not None:
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.return_to_menu()
            return
        if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWLEAVE, pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL):
            if self.hover_land is not None:
                self.hover_land = None
                self.scene_dirty = True
        if event.type == pygame.WINDOWFOCUSLOST:
            self.tree_drag = None
        if self.technology_open and self.technology_section == "科技树":
            if event.type == pygame.MOUSEWHEEL:
                pos = getattr(event, "pos", None) or pygame.mouse.get_pos()
                if TREE_VIEW.collidepoint(pos):
                    self.tree_drag = None
                    self.zoom_tree(pos, getattr(event, "precise_y", 0) or event.y)
                return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and TREE_VIEW.collidepoint(event.pos):
                self.tree_drag = self.tree_offset - pygame.Vector2(event.pos)
                return
            if self.tree_drag is not None:
                if event.type == pygame.MOUSEMOTION or (event.type == pygame.MOUSEBUTTONUP and event.button == 1):
                    self.pan_tree(self.tree_drag + pygame.Vector2(event.pos))
                    if event.type == pygame.MOUSEBUTTONUP:
                        self.tree_drag = None
                    return
                if event.type == pygame.KEYDOWN:
                    self.tree_drag = None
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
            index = None
            if (self.match and not self.technology_open and self.paused_at is None
                    and (self.split_target is None or self.split_target < 0)
                    and MAP_VIEW.collidepoint(event.pos) and not self.minimap_rect.inflate(8, 8).collidepoint(event.pos)):
                index = self.land_at(event.pos)
            self.scene_dirty |= self.hover_land != index
            self.hover_land = index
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
            if self.placing:
                self.finish_placement()
            else:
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

    def close_panel(self):
        self.panel_building = None
        self.technology_quantity = ""
        self.building_notice = ""

    def confirm_panel(self):
        name = self.panel_building
        if self.spectating or not self.started or self.match.side != PLAYER:
            self.building_notice = "请在对局开始后的己方回合操作。"
            return
        if name in SITE_FLAGS:
            if any(have < need for have, need in zip(self.match.mineral_totals[PLAYER], BUILDING_COSTS[name])):
                self.building_notice = "矿物库存不足。"
                return
            self.placing = name
            self.close_panel()
            self.close_split()
            self.joint_mode = False
            self.technology_open = False
            self.notice = f"选择一块己方领地放置{name}，按 Esc 取消。"
            return
        quantity = int(self.technology_quantity or "1")
        error = self.match.build(PLAYER, None, name, quantity)
        if error:
            self.building_notice = error
            return
        self.close_panel()
        self.building_notice = f"已完成 {quantity} 座{name}。"

    def handle_technology_event(self, event):
        if event.type == pygame.KEYDOWN:
            if self.spectating:
                if event.key == pygame.K_ESCAPE:
                    self.technology_open = False
                return
            if event.key == pygame.K_ESCAPE:
                if self.panel_building:
                    self.close_panel()
                else:
                    self.technology_open = False
            elif self.panel_building and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.confirm_panel()
            elif (self.panel_building and self.panel_building not in SITE_FLAGS) or self.technology_section == "兵力":
                if event.key == pygame.K_BACKSPACE:
                    self.technology_quantity = self.technology_quantity[:-1]
                elif getattr(event, "unicode", "") in tuple("0123456789"):
                    self.technology_quantity = (self.technology_quantity + event.unicode)[:9]
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        position = event.pos
        if self.panel_building:
            if self.panel_cancel.collidepoint(position):
                self.close_panel()
            elif self.panel_confirm.collidepoint(position):
                self.confirm_panel()
            return
        if self.technology_back_button.collidepoint(position):
            self.close_panel()
            self.technology_open = False
            return
        for tab, section in self.technology_tabs:
            if tab.collidepoint(position):
                if section == self.technology_section == "科技树":
                    self.reset_tree()
                self.technology_section = section
                self.close_panel()
                return
        if self.spectating:
            if self.technology_section == "科技树":
                for owner, rect in zip(self.match.reserves, self.watch_factions):
                    if rect.collidepoint(position):
                        self.watch_owner = owner
                        break
            return
        if self.technology_section == "兵力" and self.deploy_button.collidepoint(position):
            amount = int(self.technology_quantity or "0")
            error = self.match.deploy(PLAYER, self.selected, amount)
            self.building_notice = error or f"已部署 {amount}W 预备役。"
            if not error:
                self.technology_quantity = ""
        elif self.technology_section == "矿物与建筑":
            for name, button in zip(BUILDINGS, self.building_names):
                if button.collidepoint(position):
                    self.close_panel()
                    self.panel_building = name
                    return

    def advance_enemy(self, now):
        if self.paused_at is not None or self.enemy_at is None or now < self.enemy_at:
            return
        self.scene_dirty = True
        self.enemy_at = None
        self.match.play_enemy()
        if self.finish_if_won():
            return
        self.match.end_turn()
        if self.spectating:
            self.enemy_at = now + 450 // self.watch_speed
        elif self.match.side == PLAYER:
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
        pan_only = self.camera_dirty and not self.scene_dirty
        self.camera_dirty = False
        if (pan_only and self.match and not self.technology_open and self.paused_at is None
                and self.loading is None and self.hover_land is None and self.split_target is None):
            self.draw_map_terrain()
            self.draw_minimap()
            if self.fps_badge_value != self.fps:
                self.draw_fps()
                pygame.display.update([MAP_VIEW, FPS_BADGE])
            else:
                pygame.display.update(MAP_VIEW)
            self.fps_frames += 1
            return
        self.visible_buttons.clear()
        if self.loading is not None:
            now = pygame.time.get_ticks()
            self.advance_loading(now)
        if self.loading is not None:
            self.draw_loading(now)
        elif self.match is None:
            self.draw_menu()
        elif self.technology_open:
            self.draw_technology()
        else:
            self.draw_map()
        if self.paused_at is not None:
            self.draw_pause()
        pointer = pygame.mouse.get_pos()
        self.hovered_button = next((button for button in self.visible_buttons if button.collidepoint(pointer)), None)
        self.scene_dirty = self.loading is not None
        self.nickname_dirty = False
        if self.loading is None and not self.technology_open:
            self.draw_fps()
        pygame.display.flip()
        self.fps_frames += 1

    def present_updates(self):
        if self.loading is not None:
            return
        areas = []
        if self.match is None and not self.spectating and self.nickname_dirty:
            area = self.nickname_area
            self.screen.blit(self.menu_background, area, area)
            self.draw_nickname()
            self.nickname_dirty = False
            areas.append(area)
        if not self.technology_open and self.fps != self.fps_badge_value:
            self.draw_fps()
            areas.append(FPS_BADGE)
        if areas:
            pygame.display.update(areas)

    def run(self):
        try:
            self.start_background_music()
            pygame.key.stop_text_input()
            self.fps_sample_at = pygame.time.get_ticks()
            next_frame = time.perf_counter()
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
                self.count_frame(now)
                current = time.perf_counter()
                if (self.scene_dirty or self.camera_dirty) and (current >= next_frame or immediate):
                    self.present_scene()
                    # Preserve the 5 ms cadence across short stalls without accumulating a backlog.
                    if immediate or current - next_frame > 3 * FRAME_INTERVAL:
                        next_frame = current
                    next_frame += FRAME_INTERVAL
                else:
                    self.present_updates()

                # Sleep until input, a pending redraw, an AI turn, or the next FPS sample.
                now = pygame.time.get_ticks()
                wait_ms = max(1, self.fps_sample_at + 1000 - now)
                if self.enemy_at is not None and self.paused_at is None:
                    wait_ms = min(wait_ms, max(1, self.enemy_at - now))
                if self.scene_dirty or self.camera_dirty:
                    remaining = next_frame - time.perf_counter()
                    if remaining <= 0:
                        first_event = None
                        continue
                    wait_ms = min(wait_ms, max(1, round(remaining * 1000)))
                first_event = pygame.event.wait(wait_ms)
        finally:
            self.save_nickname()
            pygame.quit()


if __name__ == "__main__":
    Game().run()
