import heapq
import json
import math
import os
import random
import sys
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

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
FPS_BADGE = pygame.Rect(WIDTH - 149, 20, 119, 36)
ZOOM_CACHE_BYTES = 56 * 1024 * 1024  # Six nearby full-HD wheel steps.
FRAME_MS = 8  # Up to 125 Hz while animating. Static scenes still sleep until input.
WHITE = (255, 255, 255)
BLACK = (22, 24, 28)
BLUE = (30, 79, 164)
RED = (157, 50, 51)
SEA = (219, 235, 245)
LAND_BORDER = (139, 155, 159)
# Lower bounds in metres, from coastal plains to the summit zone.
ELEVATION_BANDS = (
    (0, (221, 239, 213)), (200, (234, 241, 202)), (500, (248, 239, 197)),
    (1000, (246, 220, 182)), (2000, (231, 195, 167)), (3000, (224, 210, 244)),
)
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
DIFFICULTIES = {
    "简单": "整块大陆 · 全部建筑 · 全科技",
    "普通": "整块大陆 · 全部建筑 · 自主研发",
    "困难": "单块领地 · 无建筑 · 无科技",
}
DEFAULT_NICKNAME = "玩家"
NICKNAME_LIMIT = 12
TECH_TABLE_LEFT = 88
TECH_TABLE_WIDTH = WIDTH - 2 * TECH_TABLE_LEFT
TECH_TABLE_TOP, TECH_TABLE_STEP = 280, 68
BUILDING_LIST_BOTTOM = 1024
SAVE_FILE = Path(__file__).resolve().with_name("cf_save.json")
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
    MineralGroup("产出资源", (35, 98, 130), (116, 214, 235), ("钢", "水", "水泥", "混凝土", "炸药", "铝合金", "不锈钢", "浓缩铀")),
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


REACTOR = "核电站反应堆"
SITE_FLAGS = {"运河": "has_canal", "水厂": "has_water_plant", REACTOR: "has_reactor", "矿井": "has_mine", "采矿场": "has_mining_site"}
PLACED_BUILDINGS = set(SITE_FLAGS) | {"电厂"}
BUILDING_COSTS = {
    "矿井": mineral_amounts({}),
    "采矿场": mineral_amounts({"铁": 3, "铜": 2, "铝": 1, "煤": 1}),
    "电厂": mineral_amounts({"铁": 3, "铜": 2, "铝": 1, "煤": 1}),
    "冶炼厂": mineral_amounts({"铁": 5, "铜": 2, "铝": 2, "煤": 3}),
    "兵营": mineral_amounts({"钢": 3, "铁": 2, "铜": 1, "铝": 2, "煤": 2}),
    "水厂": mineral_amounts({"钢": 2, "铁": 4, "铜": 2, "铝": 2}),
    "水泥厂": mineral_amounts({"钢": 4, "铁": 4, "铜": 2, "铝": 2, "煤": 4}),
    "混凝土厂": mineral_amounts({"钢": 4, "铁": 5, "铜": 2, "铝": 2, "煤": 2}),
    "制气所": mineral_amounts({"混凝土": 3, "铁": 3}),
    "液态富集厂": mineral_amounts({"混凝土": 4, "铁": 3, "铝": 3}),
    "炸药厂": mineral_amounts({"混凝土": 5, "铝": 2}),
    "合金厂": mineral_amounts({"混凝土": 3, "钢": 5, "铁": 3, "铜": 1}),
    "工厂": mineral_amounts({"钢": 3, "混凝土": 3, "铁": 2, "铝": 2, "煤": 2}),
    "科技研究所": mineral_amounts({"钢": 4, "铁": 2, "石油": 2}),
    "浓缩铀工厂": mineral_amounts({"钢": 3, "混凝土": 4, "铝合金": 3, "铁": 2, "钨": 2}),
    REACTOR: mineral_amounts({"混凝土": 9, "铝合金": 4}),
    "运河": mineral_amounts({"钢": 1, "混凝土": 10}),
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
    "合金厂": ({"铁": 3, "铝": 4}, {"铝合金": 4}, 2),
    "科技研究所": ({}, {}, 5),
    "浓缩铀工厂": ({"镍": 1, "铀": 2, "萤石": 4, "液态氦": 3, "液态氮": 2}, {"浓缩铀": 2}, 3),
}
STAINLESS = ({"钢": 2, "铬": 3, "镍": 2}, {"不锈钢": 1}, 2)


RESOURCE_WEIGHTS = tuple(
    1 + sum(cost[i] > 0 for cost in BUILDING_COSTS.values())
    + sum(name in inputs for inputs, _, _ in RECIPES.values())
    for i, name in enumerate(MINERALS)
)


def stainless_recipe(bonus):
    inputs, outputs, watts = STAINLESS
    return ({**inputs, "镍": inputs["镍"] + int(bonus == 6)},
            {"不锈钢": outputs["不锈钢"] + bonus}, watts)


@lru_cache(maxsize=256)
def mineral_uses(mineral, bonus=0, gas_level=0, alloy_level=0):
    """Derive per-building costs and per-batch uses from the game rules."""
    name = MINERALS[mineral]
    lines = []
    costs = [f"{building} {cost[mineral]}" for building, cost in BUILDING_COSTS.items() if cost[mineral]]
    for start in range(0, len(costs), 4):
        lines.append(("每座用  " if not start else "　　　  ") + "、".join(costs[start:start + 4]))
    for building, (inputs, outputs, _) in {**RECIPES, "合金厂（不锈钢）": stainless_recipe(bonus)}.items():
        if building == "液态富集厂" and name in inputs:
            lines.append(f"液态富集厂每回合可将 1{name} 转为 1液态{name}")
        elif name in inputs:
            if building in ("合金厂", "冶炼厂"):
                outputs = {item: amount + bonus for item, amount in outputs.items()}
            if building == "制气所":
                outputs = gas_outputs(gas_level)
            extra = alloy_bonus(alloy_level, building.split("（")[0])
            products = "、".join(f"{amount + extra}{item}" for item, amount in outputs.items())
            lines.append(f"{building}每批用 {inputs[name]}{name}，产出 {products}")
    if alloy_level >= 5 and name in ALLOY_METALS:
        lines.append("合金厂可用此金属等量补足原料")
    return tuple(lines) or ("可采集入库，当前暂无用途",)


@dataclass(frozen=True)
class MiningTech:
    name: str
    cost: float
    bonus: int = 1
    factories: int = 1


MINING_TECH = (
    MiningTech("大矿井", 3.2),
    MiningTech("精密钻头", 7.2),
    MiningTech("垂直起降", 10.2),
    MiningTech("矿脉互通", 17.4, bonus=2, factories=3),
    MiningTech("盾构机", 22.8, bonus=3, factories=10),
)


def mining_factories(level):
    return sum(tech.factories for tech in MINING_TECH[:level])



@dataclass(frozen=True)
class IndustryTech:
    name: str
    cost: float
    factories: int
    output: int
    labs: int = 0
    plants: int = 0
    materials: tuple = ()


POWER_TECH = (
    IndustryTech("磁能反应炉", 2.4, 1, 2),
    IndustryTech("密集磁场", 3.8, 1, 3),
    IndustryTech("风力发电", 5.8, 2, 5),
    IndustryTech("硅晶管", 9.2, 5, 10),
)
SMELTING_TECH = (
    IndustryTech("坩埚", 1.0, 1, 1),
    IndustryTech("灌钢", 3.2, 1, 1),
    IndustryTech("科学配比", 77.1, 1, 1, labs=1),
    IndustryTech("热轧法", 10.3, 3, 1),
    IndustryTech("还能加什么呢？", 15.2, 5, 2, labs=2),
)
WATER_TECH = (
    IndustryTech("拦坝法", 2.0, 3, 3),
    IndustryTech("回水法", 4.0, 4, 4),
    IndustryTech("引渠发", 5.2, 7, 5),
    IndustryTech("凿井法", 7.4, 7, 5),
    IndustryTech("滤水法", 9.4, 11, 5),
)
GAS_TECH = (
    IndustryTech("勾留法", 3.0, 0, 1),
    IndustryTech("电离法", 4.0, 2, 1, plants=1),
    IndustryTech("捕集法", 7.0, 4, 1, plants=2),
    IndustryTech("抽取法", 14.0, 5, 1, plants=3),
    IndustryTech("采星法", 27.0, 10, 4, plants=5),
)


def gas_outputs(level):
    base = RECIPES["制气所"][1]
    return {gas: amount + sum(t.output for t in GAS_TECH[0 if gas in ("氢", "氮") else 1:level])
            for gas, amount in base.items()}


EXPLOSIVE_TECH = (
    IndustryTech("黑火药", 1.0, 0, 0),
    IndustryTech("无烟火药", 4.0, 0, 1),
    IndustryTech("硅藻土炸药", 10.0, 0, 2),
    IndustryTech("TNT", 10.0, 1, 4),
    IndustryTech("加点铀吧", 12.0, 4, 8),
)
BOOSTABLE = set(RECIPES) | {"矿井", "采矿场", "水厂", "电厂", REACTOR}


def boost_text(level):
    cost = "5炸药 + 2铀" if level == 5 else "5炸药"
    return f"每座每回合消耗{cost}，各项产量 +{EXPLOSIVE_TECH[level-1].output}"


ALLOY_TECH = (
    IndustryTech("勾对法", 2.0, 0, 0),
    IndustryTech("分层式", 4.0, 0, 1),
    IndustryTech("微控法", 7.0, 1, 2),
    IndustryTech("贫铀是什么？", 12.0, 3, 0),
    IndustryTech("更好的合金", 15.0, 0, 0),
)
ALLOY_METALS = ("铁", "铜", "铝", "锡", "镍", "钨", "铬", "锌", "锰", "铅", "钢", "铀")
ALLOY_USERS = {name for name, cost in BUILDING_COSTS.items()
               if any(cost[MINERAL_INDEX[item]] for item in ("铝合金", "不锈钢"))}


def alloy_bonus(level, building):
    if building == "合金厂":
        return sum(t.output for t in ALLOY_TECH[:level])
    return int(level >= 4 and building in ALLOY_USERS)


NPPR_TECH = (
    IndustryTech("原子碰撞", 9.2, 5, 42, labs=5, materials=(("石油", 10),)),
    IndustryTech("扇形扩散", 15.4, 5, 45, labs=5, materials=(("浓缩铀", 10),)),
    IndustryTech("裂变反应", 27.8, 10, 50, labs=5, materials=(("铅", 20), ("铀", 20), ("液态氢", 20))),
    IndustryTech("冷却液升级", 12.2, 15, 55, labs=10, materials=(("液态氧", 30), ("液态氦", 30))),
    IndustryTech("核聚变", 74.6, 20, 100, labs=10, materials=(("浓缩铀", 50), ("液态氦", 40))),
)


TECH_LINES = {"采矿场": MINING_TECH, "电厂": POWER_TECH, "冶炼厂": SMELTING_TECH, "水厂": WATER_TECH, "制气所": GAS_TECH, "炸药厂": EXPLOSIVE_TECH, "合金厂": ALLOY_TECH, REACTOR: NPPR_TECH}


TECH_BRANCHES = {
    **{building: tuple(tech.name for tech in line) for building, line in TECH_LINES.items()},
    "液态富集厂": ("富集升级",),
}
TREE_VIEW = pygame.Rect(88, 220, 1212, 816)
TREE_DETAILS = pygame.Rect(1318, 220, 514, 816)
TREE_PITCH = 204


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
    elevation: int = 0
    population: int = 0
    capacity: int = 0
    minors: int = 0
    service_age: int = 0
    births: int = 0
    deaths: int = 0
    migration: int = 0
    unrest_until: int = 0
    plants: int = 0
    has_water_plant: bool = False
    has_canal: bool = False
    has_reactor: bool = False
    radiation_until: int = 0
    has_mine: bool = False
    has_mining_site: bool = False
    bounds: pygame.Rect = field(init=False)

    @property
    def population_limit(self):
        return self.capacity * (6 if self.has_water_plant else 5) // 5

    def age_population(self):
        # Uniform ages within each cohort. Newborns enter the youngest cohort;
        # deaths and net migration take the existing age mix.
        old = self.population
        self.population += self.births - self.deaths + self.migration
        entering = self.minors / (18 * 12)
        leaving = self.service_age / (28 * 12)
        scale = (self.population - self.births) / old if old else 0
        self.minors = min(self.population, self.births + round((self.minors - entering) * scale))
        self.service_age = min(self.population - self.minors,
                               max(0, round((self.service_age + entering - leaving) * scale)))
        if not old:
            self.minors = self.population * 24 // 100
            self.service_age = self.population * 38 // 100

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


def continent_rows(rows, rng):
    # Preserve area while redistributing coastal tiles between latitudes.
    rows = list(rows)
    if rng.randrange(2):
        rows.reverse()
    width = max(right for _, right in rows)
    if rng.randrange(2):
        rows = [(width - right, width - left) for left, right in rows]
    shifts = [0] * len(rows)
    for _ in range(len(rows) // 3):
        a, b = rng.sample(range(len(rows)), 2)
        if shifts[a] > -1 and shifts[b] < 1 and rows[a][1] - rows[a][0] + shifts[a] >= 5:
            shifts[a] -= 1
            shifts[b] += 1
    drift = 0
    for (left, right), change in zip(rows, shifts):
        drift = max(-2, min(2, drift + rng.choice((-1, 0, 0, 0, 1))))
        yield left + drift - change // 2, right + drift + change - change // 2


def smooth_coastlines(lands, edges, coast):
    # Move shared shoreline vertices together so adjoining provinces stay sealed.
    neighbors = {}
    for key in coast:
        edge = edges[key]
        for a, b in zip(edge, edge[1:]):
            neighbors.setdefault(a, []).append(b)
            neighbors.setdefault(b, []).append(a)
    points = {p: pygame.Vector2(p) for p in neighbors}
    for _ in range(5):
        updated = points.copy()
        for p, adjacent in neighbors.items():
            if len(adjacent) == 2:
                a, b = adjacent
                updated[p] = (2 * points[p] + points[a] + points[b]) / 4
        points = updated
    moved = {p: (round(v.x), round(v.y)) for p, v in points.items()}
    for i, land in enumerate(lands):
        if any(p in moved for p in land.polygon):
            polygon = tuple(dict.fromkeys(moved.get(p, p) for p in land.polygon))
            lands[i] = Land(polygon, land.center, land.neighbors)


def map_layout(*, relief=True):
    rng = random.Random()
    while True:
        result = generate_layout(rng, relief=relief)
        if result is not None:
            return result


def mountain_heights(cells, continents, shores, lands, rng):
    # Measure distance inland before adding sea links. Follow the midpoint
    # between opposite shores, smoothing individual inlets over five slices.
    depth = distances(lands, set().union(*shores))
    heights = {}
    for continent in continents:
        xs, ys = zip(*(cells[i] for i in continent))
        axis = 0 if max(xs) - min(xs) >= max(ys) - min(ys) else 1
        sections = {}
        for i in continent:
            cell = cells[i]
            sections.setdefault(cell[axis], []).append(cell[1-axis])
        centers = {u: (min(v) + max(v)) / 2 for u, v in sections.items()}
        phase = rng.uniform(0, math.tau)
        for i in continent:
            u, v = cells[i][axis], cells[i][1-axis]
            nearby = [centers[j] for j in range(u-2, u+3) if j in centers]
            ridge = sum(nearby) / len(nearby) + 1.25 * math.sin(u * .49 + phase)
            peak = 3100 + 850 * math.sin(.84 * u + phase) + 380 * math.cos(u * 1.7)
            inland = depth[i]
            slope = math.exp(-((v - ridge) / 1.85) ** 2)
            heights[cells[i]] = round(rng.randint(15, 100) + 110 * inland
                                      + peak * slope * min(1, inland / 3))
    return heights


def elevation_at(point, heights):
    x, y = point[0] / TILE_WIDTH - .5, point[1] / TILE_HEIGHT - .5
    i, j = math.floor(x), math.floor(y)
    dx, dy = x - i, y - j
    return round(sum(wx * wy * heights.get((i + a, j + b), 0)
                     for a, wx in enumerate((1-dx, dx)) for b, wy in enumerate((1-dy, dy))))


def elevation_band(height):
    return max(i for i, (level, _) in enumerate(ELEVATION_BANDS) if height >= level)


def elevation_color(height):
    return ELEVATION_BANDS[elevation_band(height)][1]


@lru_cache(maxsize=None)
def relief_color(band, owner):
    terrain = ELEVATION_BANDS[band][1]
    if not owner:
        return terrain
    faction = FACTION_COLORS[owner - 1][1]
    if not band:
        return faction
    return tuple(round(.55 * f + .45 * t) for f, t in zip(faction, terrain))


def generate_layout(rng, *, relief=True):
    cells = []
    continents = []
    for (west, north), rows in CONTINENTS:
        first = len(cells)
        for row, (left, right) in enumerate(continent_rows(rows, rng), north):
            cells.extend((column, row) for column in range(west + left, west + right + 1))
        continents.append(range(first, len(cells)))
    indices = {cell: i for i, cell in enumerate(cells)}

    edges = {}
    border_owners = {}
    coast = set()
    lands = []

    @lru_cache(maxsize=None)
    def junction(column, row):
        occupied = sum((column + dx, row + dy) in indices for dx in (-1, 0) for dy in (-1, 0))
        jitter = 6 if occupied == 4 else 2
        x = column * TILE_WIDTH + rng.randint(-jitter, jitter)
        y = row * TILE_HEIGHT + rng.randint(-jitter, jitter)
        if occupied >= 3:
            # Give two opposite cells a common border by splitting the four-way junction.
            dx = rng.choice((-1, 1)) * rng.randint(6, 9)
            dy = rng.randint(6, 9)
            north, south = (x + dx, y - dy), (x - dx, y + dy)
            east, west = (north, south) if dx > 0 else (south, north)
            return (x, y), (north, east, south, west), None
        if occupied == 1:
            radius = rng.randint(13, 16)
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
            if neighbor == index:
                coast.add(border)
            else:
                coast.discard(border)
                lands[index].neighbors.add(neighbor)
                lands[neighbor].neighbors.add(index)

    smooth_coastlines(lands, edges, coast)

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

    # Only coastal tiles can host a sea route.
    coast = {i for i, (x, y) in enumerate(cells)
             if any(point not in indices for point in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)))}
    shores = [coast.intersection(continent) for continent in continents]
    if relief:
        heights = mountain_heights(cells, continents, shores, lands, rng)
    crossings = []
    for i, continent in enumerate(shores):
        for other in shores[i + 1:]:
            a, b = min(((a, b) for a in continent for b in other), key=distance)
            if crosses_land(a, b):
                continue
            crossings.append((a, b))
            lands[a].neighbors.add(b)
            lands[b].neighbors.add(a)
    if len(indices) != len(cells) or len(distances(lands, [0])) != len(lands):
        return None
    if not relief:
        return lands, tuple(crossings)

    for land in lands:
        land.elevation = elevation_at(land.center, heights)
    return lands, tuple(crossings)


def make_map():
    lands, crossings = map_layout()
    deposits = range(DEPOSIT_COUNT)
    required = dict(zip(random.sample(range(len(lands)), len(deposits)), deposits))
    for i, land in enumerate(lands):
        minerals = random.sample(deposits, random.randint(MIN_DEPOSITS, MAX_DEPOSITS))
        deposit = required.get(i)
        if deposit is not None and deposit not in minerals:
            minerals[0] = deposit
        land.minerals = tuple(sorted(minerals))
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
    "浓缩铀": ("⬠", True), "铝合金": ("合金", False), "不锈钢": ("合金", True),
    "钢": ("⬠", False), "水": ("梯形", False),
    "炸药": ("⬠", False), "水泥": ("⬠", False), "混凝土": ("⬠", False),
    "氢": ("六边形", False), "氧": ("六边形", True),
    "氮": ("梯形", True), "氦": ("✧", True),
}
SYMBOL_POINTS = {
    "合金": ((-3,-3), (3,-3), (3,1), (0,3), (-3,1)),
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


@lru_cache(maxsize=1024)
def mineral_grid(count, width, height, scale):
    rows = min(range(1, count + 1), key=lambda r:
               max(math.ceil(count / r) / width, r / height))
    w, h = mineral_cluster_size(count, rows, 7)
    ratio = min(width / w, height / h, scale)
    return rows, (max(1, round(w * ratio)), max(1, round(h * ratio)))


@lru_cache(maxsize=2048)
def mineral_cluster(minerals, rows, icon_size, pixel_size=None):
    width, height = mineral_cluster_size(len(minerals), rows, icon_size)
    pixel_width, pixel_height = pixel_size or (width, height)
    cluster = pygame.Surface((pixel_width, pixel_height), pygame.SRCALPHA)
    # Round once for the whole grid so adjacent icons never share a pixel.
    columns = math.ceil(len(minerals) / rows)
    gap = max(1, round(min(pixel_width / width, pixel_height / height)))
    spacing = max(1, min((pixel_width + gap) // columns, (pixel_height + gap) // rows))
    pixel_icon_size = max(1, spacing - gap)
    top = (pixel_height - (rows - 1) * spacing - pixel_icon_size) // 2
    start = 0
    for row in range(rows):
        remaining = rows - row
        count = (len(minerals) - start + remaining - 1) // remaining
        entries = minerals[start:start + count]
        left = (pixel_width - (count - 1) * spacing - pixel_icon_size) // 2
        for column, mineral in enumerate(entries):
            icon = mineral_icon(mineral, pixel_icon_size, False)
            cluster.blit(icon, (left + column * spacing, top + row * spacing))
        start += count
    return cluster.premul_alpha()


def admin_minerals(minerals, width, height):
    rows, size = mineral_grid(len(minerals), width, height, width / 32)
    columns = math.ceil(len(minerals) / rows)
    if size[0] < 3 * columns - 1 or size[1] < 3 * rows - 1:
        return None
    return mineral_cluster(minerals, rows, 7, size)


@lru_cache(maxsize=4096)
def map_label_box(polygon, center):
    """Find an interior square, leaving a margin for the territory border."""
    xs, ys = zip(*polygon)
    left, top = min(xs), min(ys)
    surface = pygame.Surface((max(xs) - left + 1, max(ys) - top + 1), pygame.SRCALPHA)
    pygame.draw.polygon(surface, WHITE, [(x - left, y - top) for x, y in polygon])
    mask = pygame.mask.from_surface(surface)
    # Prefer a centered box. A small offset often avoids a sloping corner.
    offsets = (0, -3, 3, -6, 6, -9, 9, -12, 12)
    for side in range(40, 5, -2):
        box = pygame.mask.Mask((side, side), fill=True)
        for dy in offsets:
            for dx in offsets:
                x, y = center[0] + dx, center[1] + dy
                origin = x - left - side // 2, y - top - side // 2
                if mask.overlap_area(box, origin) == side * side:
                    return x, y, side - 2
    return None


def draw_building_icon(surface, center, color=BLACK, *, scale=1):
    x, y = center
    width = max(1, round(2 * scale))

    def point(dx, dy):
        return x + round(dx * scale), y + round(dy * scale)

    pygame.draw.line(surface, color, point(-4, 5), point(2, -3), width)
    pygame.draw.lines(surface, color, False, (point(-3, -5), point(1, -4), point(5, -1), point(6, 2)), width)


def draw_site_row(surface, sites, center, scale):
    pitch = min(11, 36 / len(sites)) * scale
    radius = min(4 * scale, pitch * .39)
    stroke = max(1, round(radius / 3))
    for index, name in enumerate(sites):
        x = center[0] + (index - (len(sites) - 1) / 2) * pitch
        y = center[1]

        def point(dx, dy):
            return round(x + dx * radius), round(y + dy * radius)

        if name == "运河":
            for dy in (-.5, .5):
                pygame.draw.line(surface, BLUE, point(-1, dy), point(1, dy), stroke)
        elif name == "水厂":
            pygame.draw.circle(surface, BLUE, point(0, .3), max(1, round(.7 * radius)))
            pygame.draw.polygon(surface, BLUE, [point(-.6, 0), point(0, -1), point(.6, 0)])
        elif name == REACTOR:
            pygame.draw.polygon(surface, RED, [point(-.6,-1), point(.6,-1), point(.4,0),
                                               point(1,1), point(-1,1), point(-.4,0)])
        elif name == "电厂":
            pygame.draw.polygon(surface, (172, 93, 0), [point(.5,-1), point(-1,.2),
                                point(0,.2), point(-.5,1), point(1,-.2), point(0,-.2)])
        elif name == "矿井":
            pygame.draw.lines(surface, RED, False, [point(-1,-1), point(-1,1),
                              point(1,1), point(1,-1)], stroke)
            pygame.draw.line(surface, RED, point(0,-1), point(0,1), stroke)
        else:
            draw_building_icon(surface, point(0,0), RED, scale=radius / 6)


def draw_sea_route(surface, color, start, end, width, *, dash=8, gap=6):
    if not surface.get_clip().inflate(2 * width, 2 * width).clipline(start, end):
        return
    a, b = pygame.Vector2(start), pygame.Vector2(end)
    direction = b - a
    length = direction.length()
    if length:
        direction /= length
        normal = pygame.Vector2(-direction.y, direction.x) * ((width - 1) / 2)
        for offset in range(0, int(length), dash + gap):
            p = a + direction * offset
            q = a + direction * min(offset + dash, length)
            if width <= 2:
                pygame.draw.line(surface, color, p, q, width)
            else:
                corners = (p + normal, q + normal, q - normal, p - normal)
                pygame.draw.polygon(surface, color, corners)
                pygame.draw.aalines(surface, color, True, corners)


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


def remaining_land(polygon, center, origins, progress):
    """Intersect the territory with the ground ahead of every attacking front."""
    remaining = polygon
    for ox, oy in origins:
        dx, dy = center[0] - ox, center[1] - oy
        def depth(point):
            return point[0] * dx + point[1] * dy

        depths = list(map(depth, polygon))
        edge = min(depths) + progress * (max(depths) - min(depths))
        clipped = []
        for a, b in zip(remaining, remaining[1:] + remaining[:1]):
            da, db = depth(a) - edge, depth(b) - edge
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                clipped.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            if db >= 0:
                clipped.append(b)
        remaining = clipped
    return remaining


@dataclass(frozen=True)
class Wind:
    belt: str
    direction: str
    dx: float
    dy: float


def prevailing_wind(latitude, month):
    # Idealized three-cell circulation. Map y increases towards the south.
    # The convergence zone migrates farther than the polar fronts.
    season = math.cos(math.tau * (month - 7) / 12)
    convergence = 5 * season
    if abs(latitude - convergence) < 3:
        return Wind("赤道低压带", "微风多变", 0, 0)
    north = latitude > convergence
    poleward = -1 if north else 1
    distance = abs(latitude - 3 * season)
    if abs(distance - 30) < 2:
        return Wind("副热带高压带", "微风多变", 0, 0)
    if distance < 30:
        return Wind("信风带", "东北风" if north else "东南风", -2, -poleward)
    if abs(latitude - 2 * season) < 60:
        return Wind("盛行西风带", "西南风" if north else "西北风", 2, poleward)
    return Wind("极地东风带", "东北风" if north else "东南风", -2, -poleward)


def draw_wind_arrow(surface, center, wind, length, color):
    middle = pygame.Vector2(center)
    if not wind.dx and not wind.dy:
        pygame.draw.circle(surface, color, center, max(2, round(length / 6)), 1)
        return
    shaft = pygame.Vector2(wind.dx, wind.dy).normalize() * length
    tip = middle + shaft / 2
    wing = shaft * .29
    width = max(1, round(length / 12))
    pygame.draw.line(surface, color, middle - shaft / 2, tip, width)
    pygame.draw.lines(surface, color, False,
                      [tip - wing.rotate(32), tip, tip - wing.rotate(-32)], width)


RAIN_BANDS = (
    (0, (242, 221, 182)), (25, (231, 235, 198)), (50, (167, 220, 195)),
    (100, (97, 196, 194)), (150, (67, 155, 194)), (250, (76, 105, 178)),
    (400, (104, 74, 157)),
)


def rain_color(mm):
    return next(color for threshold, color in reversed(RAIN_BANDS) if mm >= threshold)


@dataclass(frozen=True)
class ClimateMonth:
    rain: int
    wind: Wind
    slope: str


def sea_exposure(grid, x, y):
    # Sample open water along eight rays. Nearby coasts have greater influence.
    exposure = pygame.Vector2()
    for angle in range(0, 360, 45):
        ray = pygame.Vector2(1, 0).rotate(angle)
        for r in range(1, 13):
            if (round(x + ray.x*r), round(y + ray.y*r)) not in grid:
                exposure += ray / r
                break
    return exposure


def monthly_climate(grid, cell, latitude, month, sea):
    # Simplified climate normals for the fictional world, not a weather forecast.
    x, y = cell
    season = math.cos(math.tau * (month - 7) / 12)
    summer = season * max(-1, min(1, latitude / 10))
    belt = prevailing_wind(latitude, month)
    flow = pygame.Vector2(belt.dx, belt.dy)
    if flow.length_squared():
        flow.normalize_ip()
    strength = max(0, min(1, (54 - abs(latitude)) / 18)) * min(1, sea.length() * 1.8)
    if sea.length_squared():
        flow -= sea.normalize() * (2.1 * strength * summer)
    phase = strength * summer
    regime = "夏季风" if phase > .48 else "冬季风" if phase < -.48 else belt.belt
    if flow.length() < .12:
        wind = Wind(regime, "风向多变", 0, 0)
        flow.update(0, 0)
    else:
        flow.normalize_ip()
        names = ("西风", "西北风", "北风", "东北风", "东风", "东南风", "南风", "西南风")
        direction = names[round(math.degrees(math.atan2(flow.y, flow.x)) / 45) % 8]
        wind = Wind(regime, direction, flow.x, flow.y)

    # Trace moisture back to the sea. An intervening ridge depletes it.
    height = grid[cell]
    upstream = []
    if flow.length_squared():
        for step in range(1, 25):
            point = (round(x - step * flow.x), round(y - step * flow.y))
            if point not in grid:
                break
            upstream.append(grid[point])
    rise = height - (upstream[0] if upstream else 0)
    barrier = max(0, max(upstream, default=0) - height)
    slope = "背风雨影区" if barrier > 550 else "迎风坡" if rise > 300 and upstream else "一般地形"
    tropical = math.exp(-((latitude - 7 * season) / 14) ** 2)
    frontal = math.exp(-((abs(latitude - 3 * season) - 49) / 14) ** 2)
    # Colder air carries less water vapor, especially in polar winter.
    cold = max(0, (abs(latitude) - 45) / 45)
    thermal = 1 - cold * (.48 - .30 * summer)
    moisture = (25 + 180 * tropical + 80 * frontal + 90 * max(0, phase)) * thermal
    moisture *= math.exp(-len(upstream) / 10)
    moisture *= math.exp(-barrier / 1700) * (1 + min(1.15, max(0, rise) / 1400))
    seasonal = 1 + 1.35 * max(0, phase) + .65 * min(0, phase)
    rain = round(moisture * seasonal * math.exp(-height / 5500))
    return ClimateMonth(rain, wind, slope)


RIVER_BLUE = (12, 106, 190)


@dataclass(frozen=True)
class River:
    downstream: Optional[int]
    path: tuple
    flow: tuple
    catchment: int

    def description(self, month):
        current = self.flow[month - 1]
        average = sum(self.flow) / 12
        stage = "丰水期" if current > average * 1.3 else "枯水期" if current < average * .7 else "平水期"
        kind = "入海口" if self.downstream is None else "河流"
        return f"{kind} · {stage} · 汇水区 {self.catchment} 块领地"


def drainage(lands):
    # Only shared land edges can carry water. Unpaired edges are actual coast.
    edges = {}
    borders = [{} for _ in lands]
    for i, land in enumerate(lands):
        for a, b in zip(land.polygon, land.polygon[1:] + land.polygon[:1]):
            key = tuple(sorted((a, b)))
            other = edges.pop(key, None)
            if other is None:
                edges[key] = i
            else:
                borders[i].setdefault(other, []).append(key)
                borders[other].setdefault(i, []).append(key)
    shores = {}
    for edge, i in edges.items():
        shores.setdefault(i, []).append(edge)

    # Priority flood: route depressions via their lowest spillway. On flats
    # the earlier upstream search parent guarantees a path to the ocean.
    queue = [(lands[i].elevation, i) for i in shores]
    heapq.heapify(queue)
    levels = {i: lands[i].elevation for i in shores}
    receivers = {i: None for i in shores}
    order = []
    while queue:
        level, i = heapq.heappop(queue)
        order.append(i)
        for j in borders[i]:
            if j not in levels:
                levels[j] = max(level, lands[j].elevation)
                receivers[j] = i
                heapq.heappush(queue, (levels[j], j))
    # Approximate small valleys below the elevation grid's resolution.
    # Prefer established channels when more than one downhill path exists.
    contributing = [1] * len(lands)
    for i in reversed(order):
        if i in shores:
            continue
        lower = [j for j in borders[i] if levels[j] < levels[i]]
        if lower:
            def gradient(j):
                slope = (levels[i] - levels[j]) / math.dist(lands[i].center, lands[j].center)
                return slope * min(3, contributing[j] ** .85)
            receivers[i] = max(lower, key=gradient)
        contributing[receivers[i]] += contributing[i]
    return order, receivers, borders, shores


def runoff(series, latitude, elevation):
    # Relative monthly water supply. Cycle through a warm season first so
    # snow carried across December and January melts in the correct hemisphere.
    water = []
    snow = 0
    for n in range(24):
        month = n % 12
        summer = math.cos(math.tau * (month - 6) / 12) * (1 if latitude >= 0 else -1)
        temperature = 28 - .55 * abs(latitude) - .006 * elevation + summer * abs(latitude) * .21
        rain = series[month].rain
        frozen = min(1, max(0, (2 - temperature) / 4))
        snow += rain * frozen
        melt = min(snow, max(0, temperature) * 14)
        snow -= melt
        water.append((rain * (1 - frozen) + melt) * (.7 - .013 * max(0, temperature)))
    return tuple(.65 * water[n] + .25 * water[n-1] + .1 * water[n-2] for n in range(12, 24))


def river_path(start, edges, end):
    # Meet the neighboring course exactly on the shared boundary.
    a, b = max(edges, key=lambda pair: math.dist(*pair))
    crossing = pygame.Vector2(a).lerp(b, .5)
    path = [start]
    for target in ([crossing] if end is None else [crossing, pygame.Vector2(end)]):
        origin = pygame.Vector2(path[-1])
        delta = target - origin
        for k in range(1, 6):
            t = k / 6
            bend = .085 * math.sin(math.pi * t) * math.sin(origin.x * .05 + origin.y * .1 + 4 * t)
            path.append(tuple(origin + delta * t + delta.rotate(90) * bend))
        path.append(tuple(target))
    return tuple(path)


def build_rivers(lands, climate, latitude):
    order, receivers, borders, shores = drainage(lands)
    flows = [runoff(series, latitude(l.center[1]), l.elevation) for l, series in zip(lands, climate)]
    areas = [1] * len(lands)
    channels = {}
    fed = set()
    for i in reversed(order):
        j = receivers[i]
        if j is not None:
            areas[j] += areas[i]
            flows[j] = tuple(a + b for a, b in zip(flows[i], flows[j]))
        if areas[i] < 2 or sum(flows[i]) < 850 or (j is None and i not in fed):
            continue
        if j is not None:
            fed.add(j)
        edges = shores[i] if j is None else borders[i][j]
        end = None if j is None else lands[j].center
        channels[i] = River(j, river_path(lands[i].center, edges, end), flows[i], areas[i])
    return channels, frozenset(shores)


def draw_rivers(surface, channels, project, month, scale, *, overview=False):
    for river in channels.values():
        flow = river.flow[month - 1]
        if overview and river.catchment < 5:
            continue
        width = max(1, round(scale * min(6, 2.1 + math.sqrt(flow / 50))))
        points = [project(point) for point in river.path]
        color = RIVER_BLUE if flow >= 15 else (55, 146, 189)
        if not overview:
            pygame.draw.lines(surface, (187, 233, 249), False, points, width + 2)
        pygame.draw.lines(surface, color, False, points, width)
        if width >= 3:
            for point in points[1:]:
                pygame.draw.circle(surface, color, point, width // 2)


POPULATION_BANDS = (
    (0, (239, 243, 239)), (100000, (211, 234, 216)), (500000, (159, 216, 194)),
    (1000000, (99, 192, 181)), (2000000, (58, 151, 168)),
    (4000000, (67, 107, 156)), (8000000, (81, 70, 133)),
)


def population_label(count):
    return f"{count:,} 人" if count < 10000 else f"{count / 10000:,.1f} 万人"


def population_color(count):
    return next(color for minimum, color in reversed(POPULATION_BANDS) if count >= minimum)


def settlement_capacity(land, latitude, annual_rain, river, coast):
    # Relative land area on an equirectangular map. The population scale is fictional.
    points = land.polygon
    area = abs(sum(x*v - y*u for (x, y), (u, v) in zip(points, points[1:] + points[:1]))) / 2
    area *= math.cos(math.radians(latitude)) / (TILE_WIDTH * TILE_HEIGHT)
    warmth = max(.045, min(1, (74 - abs(latitude)) / 29))
    moisture = min(1, .1 + annual_rain / 800)
    if river:
        moisture = max(.8, moisture)
    access = (1.75 if river else 1) * (1.4 if coast else 1)
    return max(500, round(3500000 * area * warmth * moisture * access * math.exp(-land.elevation / 1550)))


class Match:
    def __init__(self, enemy_count=1, *, saved_map=None):
        self.lands, self.crossings = make_map() if saved_map is None else saved_map
        self.advances = {}
        self.bounds = map_bounds(self.lands)
        # Keep original polygon order for points on shared edges.
        self.land_cells = {}
        for index, land in enumerate(self.lands):
            rect = land.bounds
            for row in range(rect.top // TILE_HEIGHT, (rect.bottom - 1) // TILE_HEIGHT + 1):
                for col in range(rect.left // TILE_WIDTH, (rect.right - 1) // TILE_WIDTH + 1):
                    self.land_cells.setdefault((col, row), []).append(index)
        self.climate = None
        self._hydrology = None
        self.side = PLAYER
        self.round = 1
        self.enemy_count = enemy_count
        self.mineral_totals = {owner: [0] * len(MINERALS)
                               for owner in range(PLAYER, PLAYER + enemy_count + 1)}
        self.reserves = dict.fromkeys(self.mineral_totals, 0)
        self.overload_since = {}
        self.mining_level = dict.fromkeys(self.reserves, 0)
        self.power_level = dict.fromkeys(self.reserves, 0)
        self.smelting_level = dict.fromkeys(self.reserves, 0)
        self.water_level = dict.fromkeys(self.reserves, 0)
        self.nppr_level = dict.fromkeys(self.reserves, 0)
        self.alloy_level = dict.fromkeys(self.reserves, 0)
        self.explosive_level = dict.fromkeys(self.reserves, 0)
        self.boost_enabled = {owner: set() for owner in self.reserves}
        self.extra_power = dict.fromkeys(self.reserves, 0)
        self.gas_level = dict.fromkeys(self.reserves, 0)
        self.tech_levels = {"采矿场": self.mining_level, "电厂": self.power_level,
                            "冶炼厂": self.smelting_level, "水厂": self.water_level, "制气所": self.gas_level,
                            "炸药厂": self.explosive_level, "合金厂": self.alloy_level, REACTOR: self.nppr_level}
        self.research = dict.fromkeys(self.reserves, 0)
        self.stainless = dict.fromkeys(self.reserves, 0)
        self.force_run = dict.fromkeys(self.reserves, False)
        self.nuclear_supply = dict.fromkeys(self.reserves, 0)
        self.reactor_notice = ""
        self.building_counts = {name: dict.fromkeys(self.mineral_totals, 0)
                                for name in BUILDINGS if name not in SITE_FLAGS}
        self.power_plants = self.building_counts["电厂"]
        self.smelters = self.building_counts["冶炼厂"]
        self.barracks = self.building_counts["兵营"]
        sea_links = {frozenset(link) for link in self.crossings}
        self.migration_links = [tuple(j for j in sorted(land.neighbors)
                                      if frozenset((i, j)) not in sea_links)
                                for i, land in enumerate(self.lands)]
        if saved_map is None:
            self.initialize_population()

    # Only persistent simulation state belongs in the save. Geometry indexes,
    # climate, river paths and animation frames are rebuilt on the new process.
    saved_tables = ("mineral_totals", "reserves", "overload_since", "boost_enabled",
                    "extra_power", "research", "stainless", "force_run", "nuclear_supply")

    def snapshot(self):
        return dict(enemy_count=self.enemy_count, side=self.side, round=self.round,
                    reactor_notice=self.reactor_notice, crossings=self.crossings,
                    lands=[{k: v for k, v in vars(land).items() if k != "bounds"} for land in self.lands],
                    buildings=self.building_counts, tech=self.tech_levels,
                    **{name: getattr(self, name) for name in self.saved_tables})

    @classmethod
    def restore(cls, data):
        enemies = data["enemy_count"]
        count = len(data["lands"])
        if not 1 <= enemies <= MAX_ENEMIES or count != 1000 or data["round"] < 1:
            raise ValueError("存档规模不符")
        lands = []
        for record in data["lands"]:
            land = Land(**dict(record, polygon=tuple(map(tuple, record["polygon"])),
                               center=tuple(record["center"]), neighbors=set(record["neighbors"]),
                               minerals=tuple(record["minerals"])))
            if (not 0 <= land.owner <= enemies + 1 or not all(0 <= j < count for j in land.neighbors)
                    or not all(0 <= m < len(MINERALS) for m in land.minerals)
                    or not 3 <= len(land.polygon) <= 512 or max(land.bounds.size) > 512):
                raise ValueError("存档地块无效")
            lands.append(land)
        if max(map_bounds(lands).size) > 8192:
            raise ValueError("存档地图无效")
        links = tuple(map(tuple, data["crossings"]))
        if any(not (0 <= a < count and 0 <= b < count) for a, b in links):
            raise ValueError("存档航线无效")
        match = cls(enemies, saved_map=(lands, links))
        owners = set(match.reserves)
        if data["side"] not in owners:
            raise ValueError("存档回合无效")
        match.side, match.round = data["side"], data["round"]
        match.reactor_notice = data["reactor_notice"]

        def restore_table(table, values, sparse=False):
            restored = {int(k): v for k, v in values.items()}
            if not set(restored) <= owners or (not sparse and set(restored) != owners):
                raise ValueError("存档阵营无效")
            table.update(restored)

        for name in cls.saved_tables:
            restore_table(getattr(match, name), data[name], name == "overload_since")
        for owner in owners:
            match.boost_enabled[owner] = set(match.boost_enabled[owner])
            if len(match.mineral_totals[owner]) != len(MINERALS):
                raise ValueError("存档资源无效")
        # Update in place to preserve power_plants, mining_level and other aliases.
        for name, counts in match.building_counts.items():
            restore_table(counts, data["buildings"][name])
        for name, levels in match.tech_levels.items():
            restore_table(levels, data["tech"][name])
            if any(not 0 <= level <= len(TECH_LINES[name]) for level in levels.values()):
                raise ValueError("存档科技无效")
        return match

    @property
    def year(self):
        return (self.round - 1) // 12 + 1

    @property
    def month(self):
        return (self.round - 1) % 12 + 1

    @property
    def date_label(self):
        return f"第 {self.year} 年 {self.month} 月"

    def latitude(self, y):
        return max(-90, min(90, 90 - 180 * (y - self.bounds.top) / self.bounds.height))

    def wind_at(self, y):
        return prevailing_wind(self.latitude(y), self.month)

    def climate_normals(self):
        if self.climate is None:
            cells = [(x // TILE_WIDTH, y // TILE_HEIGHT) for x, y in (l.center for l in self.lands)]
            grid = {cell: land.elevation for cell, land in zip(cells, self.lands)}
            self.climate = []
            for cell, land in zip(cells, self.lands):
                sea = sea_exposure(grid, *cell)
                latitude = self.latitude(land.center[1])
                self.climate.append(tuple(monthly_climate(grid, cell, latitude, month, sea)
                                          for month in range(1, 13)))
        return self.climate

    @property
    def hydrology(self):
        if self._hydrology is None:
            self._hydrology = build_rivers(self.lands, self.climate_normals(), self.latitude)
        return self._hydrology

    @property
    def rivers(self):
        return self.hydrology[0]

    def by_water(self, index):
        rivers, coast = self.hydrology
        return index in coast or index in rivers or self.lands[index].has_canal

    def initialize_population(self):
        rivers, coast = self.hydrology
        for i, (land, climate) in enumerate(zip(self.lands, self.climate_normals())):
            land.capacity = settlement_capacity(land, self.latitude(land.center[1]),
                                                sum(c.rain for c in climate), i in rivers, i in coast)
            # Long-established towns cluster at accessible lowland sites.
            if (i in rivers or i in coast) and land.elevation < 800 and random.random() < .16:
                land.capacity *= 3
            land.population = round(land.capacity * random.uniform(.48, .96))
            land.minors = land.population * 24 // 100
            land.service_age = land.population * 38 // 100

    def population_total(self, owner=None):
        return sum(l.population for l in self.lands if owner is None or l.owner == owner)

    def update_population(self):
        # Annual per-thousand rates converted to monthly counts. Migration is
        # computed from one common snapshot, then applied once to both ends.
        scores = []
        vacancies = []
        for land in self.lands:
            land.births = land.deaths = land.migration = 0
            if land.radiation_until > self.round:
                vacancies.append(0)
                scores.append(None)
                continue
            capacity = land.population_limit
            pressure = land.population / max(1, capacity)
            conflict = self.round < land.unrest_until
            birth_rate = max(6, 19 - 5 * pressure - 4 * conflict)
            death_rate = 8 + 12 * max(0, pressure - 1) + 6 * conflict
            land.deaths = min(land.population, round(land.population * death_rate / 12000))
            room = max(0, capacity - land.population + land.deaths)
            land.births = min(room, round(land.population * birth_rate / 12000))
            vacancies.append(room - land.births)
            scores.append(math.log1p(capacity) * .12 - pressure - 1.5 * conflict)
        for i, land in enumerate(self.lands):
            if scores[i] is None or not land.population:
                continue
            options = [j for j in self.migration_links[i] if vacancies[j] and scores[j] > scores[i]]
            if not options:
                continue
            j = max(options, key=lambda k: scores[k])
            rate = .006 if land.unrest_until > self.round else .001
            migrants = min(vacancies[j], land.population - land.deaths,
                           round(land.population * rate * min(1, scores[j] - scores[i])))
            vacancies[j] -= migrants
            land.migration -= migrants
            self.lands[j].migration += migrants
        for land in self.lands:
            land.age_population()
        for owner in self.reserves:
            self.enforce_service_limit(owner)

    def eligible_population(self, owner):
        return sum(land.service_age for land in self.lands if land.owner == owner)

    def service_limit(self, owner):
        return self.eligible_population(owner) // 5

    def recruitable(self, owner):
        return max(0, self.service_limit(owner) - self.active_troops(owner) - self.reserves[owner])

    def recruit(self, owner, amount):
        if owner != self.side:
            return "请在己方回合征召。"
        available = self.recruitable(owner)
        if not 0 < amount <= available:
            return f"征召人数须为正数，目前最多可征召 {available:,} 人。"
        self.reserves[owner] += amount
        return None

    def enforce_service_limit(self, owner):
        excess = self.active_troops(owner) + self.reserves[owner] - self.service_limit(owner)
        if excess <= 0:
            return
        released = min(excess, self.reserves[owner])
        self.reserves[owner] -= released
        excess -= released
        if excess:
            # Demobilize proportionally, keeping integer rounding exact.
            remaining = self.active_troops(owner)
            for land in self.lands:
                if land.owner == owner and land.troops:
                    released = excess * land.troops // remaining
                    remaining -= land.troops
                    land.troops -= released
                    land.ready = min(land.ready, land.troops)
                    excess -= released

    def starting_continent(self, home):
        # Population migration follows land borders only, excluding sea routes.
        territory = {home}
        pending = [home]
        while pending:
            for neighbor in self.migration_links[pending.pop()]:
                if neighbor not in territory:
                    territory.add(neighbor)
                    pending.append(neighbor)
        return territory

    def equip_continent(self, home, territory, difficulty):
        for index in territory:
            self.lands[index].owner = PLAYER
        for counts in self.building_counts.values():
            counts[PLAYER] = 1
        capital = self.lands[home]
        for flag in SITE_FLAGS.values():
            setattr(capital, flag, True)
        if difficulty == "简单":
            for building, levels in self.tech_levels.items():
                levels[PLAYER] = len(TECH_LINES[building])
            self.building_counts["工厂"][PLAYER] = mining_factories(self.mining_level[PLAYER])
        # Supply the starting industry without assuming a fueled reactor.
        demand = self.power(PLAYER)[1]
        capital.plants = max(1, math.ceil(demand / self.plant_output(PLAYER, home in self.rivers)))
        self.power_plants[PLAYER] = capital.plants

    def start(self, home=None, *, difficulty="困难"):
        bases = [] if home is None else [home]
        territory = set(bases)
        if home is not None and difficulty in ("简单", "普通"):
            territory = self.starting_continent(home)
            self.equip_continent(home, territory, difficulty)
        candidates = [i for i in range(len(self.lands)) if i not in territory]
        random.shuffle(candidates)
        candidates.sort(key=lambda i: len(self.lands[i].minerals), reverse=True)
        bases.extend(candidates[:self.enemy_count + 1 - len(bases)])
        for owner, index in enumerate(bases, PLAYER):
            self.lands[index].owner = owner
            self.lands[index].troops = min(1_000_000, self.service_limit(owner) // 2)
        self.begin_turn()
        return bases[0]

    def reactor_output(self, owner):
        level = self.nppr_level[owner]
        base = NPPR_TECH[level - 1].output if level else 40
        return base + alloy_bonus(self.alloy_level[owner], REACTOR)

    def run_reactors(self):
        owner = self.side
        stock = self.mineral_totals[owner]
        fuel, water = MINERAL_INDEX["浓缩铀"], MINERAL_INDEX["水"]
        self.nuclear_supply[owner] = 0
        self.reactor_notice = ""
        for site in self.lands:
            if site.owner != owner or not site.has_reactor:
                continue
            if stock[fuel] >= 5 and stock[water] >= 12:
                stock[fuel] -= 5
                stock[water] -= 12
                self.nuclear_supply[owner] += self.reactor_output(owner) + self.boost(REACTOR, 1)
            elif not self.force_run[owner]:
                self.reactor_notice = "反应堆缺料，已自动停运。"
            else:
                site.has_reactor = False
                self.reactor_notice = "反应堆熔毁！相邻土地受到辐射，封锁 3 回合。"
                for index in site.neighbors:
                    land = self.lands[index]
                    if land.plants:
                        self.power_plants[land.owner] -= land.plants
                        land.plants = 0
                    land.owner = land.troops = land.ready = 0
                    land.minerals = ()
                    land.population = land.births = land.deaths = land.migration = 0
                    land.minors = land.service_age = 0
                    land.unrest_until = 0
                    for flag in SITE_FLAGS.values():
                        setattr(land, flag, False)
                    land.radiation_until = self.round + 3
                    self.advances.pop(index, None)
                for affected in self.reserves:
                    self.enforce_service_limit(affected)
                    self.update_overload(affected)

    def mining_output(self, owner):
        factories = self.building_count(owner, "工厂")
        output = 1
        for tech in MINING_TECH[:self.mining_level[owner]]:
            if factories < tech.factories:
                break
            factories -= tech.factories
            output += tech.bonus
        return output

    def large_mine_active(self, owner):
        return self.mining_output(owner) >= 2

    def research_mining(self, owner, step):
        if owner != self.side:
            return "请在己方回合研发。"
        tech = MINING_TECH[step]
        name, cost = tech.name, tech.cost
        if self.mining_level[owner] > step:
            return f"{name}已研发。"
        if self.mining_level[owner] < step:
            return f"请先研发{MINING_TECH[step - 1].name}。"
        if step == 0 and not self.building_count(owner, "采矿场"):
            return "请先建造采矿场。"
        if self.research[owner] < cost:
            return "技术推进不足。"
        self.research[owner] = round(self.research[owner] - cost, 1)
        self.mining_level[owner] += 1
        return None

    def research_next(self, owner, building):
        step = self.tech_levels[building][owner]
        line = TECH_LINES[building]
        if owner != self.side:
            return "请在己方回合研发。"
        if step >= len(line):
            return "该分支已全部研发。"
        if building == "采矿场":
            return self.research_mining(owner, step)
        tech = line[step]
        if not self.building_count(owner, building):
            return f"请先建造{building}。"
        if self.power_plants[owner] < tech.plants:
            return f"研发需要 {tech.plants} 座电厂。"
        if self.building_count(owner, "工厂") < tech.factories:
            return f"研发需要 {tech.factories} 座工厂。"
        if self.building_count(owner, "科技研究所") < tech.labs:
            return f"研发需要 {tech.labs} 座科技研究所。"
        if building == "水厂" and tech == WATER_TECH[-1]:
            missing = sum(l.owner == owner and not l.has_water_plant for l in self.lands)
            if missing:
                return f"滤水法要求每块己方领地都有水厂，还缺 {missing} 座。"
        if self.research[owner] < tech.cost:
            return "技术推进不足。"
        stock = self.mineral_totals[owner]
        for name, amount in tech.materials:
            if stock[MINERAL_INDEX[name]] < amount:
                return f"研发需要 {amount} {name}，当前有 {stock[MINERAL_INDEX[name]]}。"
        for name, amount in tech.materials:
            stock[MINERAL_INDEX[name]] -= amount
        self.research[owner] = round(self.research[owner] - tech.cost, 1)
        self.tech_levels[building][owner] += 1
        if building == "电厂":
            self.update_overload(owner)
        return None

    def water_output(self, owner):
        level = self.water_level[owner]
        return WATER_TECH[level - 1].output if level else 2

    def plant_output(self, owner, river=False):
        level = self.power_level[owner]
        if not level:
            return 1
        if level == 4 and not river:
            level = 3
        return POWER_TECH[level - 1].output

    def smelting_bonus(self, owner):
        return sum(tech.output for tech in SMELTING_TECH[:self.smelting_level[owner]])

    def research_large_mine(self, owner):
        return self.research_mining(owner, 0)

    def research_drill(self, owner):
        return self.research_mining(owner, 1)

    def research_vtol(self, owner):
        return self.research_mining(owner, 2)

    def boost(self, building, count):
        """Pay once per active building and return the total extra output."""
        owner = self.side
        level = self.explosive_level[owner]
        if level < 2 or count <= 0 or building not in self.boost_enabled[owner]:
            return 0
        stock = self.mineral_totals[owner]
        explosive, uranium = MINERAL_INDEX["炸药"], MINERAL_INDEX["铀"]
        paid = min(count, stock[explosive] // 5)
        if level == 5:
            paid = min(paid, stock[uranium] // 2)
            stock[uranium] -= paid * 2
        stock[explosive] -= paid * 5
        return paid * EXPLOSIVE_TECH[level-1].output

    def begin_turn(self):
        minerals = self.mineral_totals[self.side]
        self.extra_power[self.side] = self.boost("电厂", self.power_plants[self.side])
        self.run_reactors()
        self.update_overload(self.side)
        electricity = 0 if self.power_stopped(self.side) else self.power(self.side)[0]
        yield_per_building = self.mining_output(self.side)
        draft_quota = 0
        for land in self.lands:
            land.ready = 0
            if land.owner == self.side:
                powered = land.has_mining_site and electricity > 0
                if powered:
                    electricity -= 1
                if land.has_mine:
                    amount = yield_per_building * (2 if powered else 1)
                    if land.minerals:
                        amount += self.boost("矿井", 1) + self.boost("采矿场", int(powered))
                    for mineral in land.minerals:
                        minerals[mineral] += amount
                if land.has_water_plant and self.water_level[self.side] >= 5:
                    draft_quota += 100_000
                elif self.round >= 4:
                    draft_quota += 50_000
                land.ready = land.troops

        if draft_quota:
            draft = min(draft_quota, self.recruitable(self.side))
            if draft:
                self.recruit(self.side, draft)

        water = MINERAL_INDEX["水"]
        plants = self.building_count(self.side, "水厂")
        room = max(0, plants * 50 - minerals[water])
        normal = min(room, self.water_output(self.side) * plants)
        level = self.explosive_level[self.side]
        rate = EXPLOSIVE_TECH[level - 1].output if level >= 2 else 1
        useful = min(plants, (room - normal + rate - 1) // rate)
        minerals[water] += min(room, normal + self.boost("水厂", useful))

        bonus = self.smelting_bonus(self.side)
        for building, (inputs, outputs, watts) in RECIPES.items():
            count = self.building_counts[building][self.side]
            if watts:
                count = min(count, electricity // watts)
                electricity -= count * watts
            if not count:
                continue
            if building == "液态富集厂":
                # 每座共用一份电力配额，四种气体分别结算。
                active = min(count, max(minerals[MINERAL_INDEX[g]] for g in GASES))
                boosted = self.boost(building, active) // rate
                for gas, liquid in zip(GASES, LIQUIDS):
                    amount = min(count, minerals[MINERAL_INDEX[gas]])
                    minerals[MINERAL_INDEX[gas]] -= amount
                    minerals[MINERAL_INDEX[liquid]] += amount + min(amount, boosted) * rate
                continue
            if building == "科技研究所":
                self.research[self.side] = round(self.research[self.side] + count * .2 + self.boost(building, count), 1)
                continue
            if building == "合金厂":
                steel = min(count, self.stainless[self.side])
                steel_inputs, steel_outputs, _ = stainless_recipe(bonus)
                self.process(building, minerals, steel, steel_inputs, steel_outputs)
                count -= steel
            if building in ("冶炼厂", "合金厂"):
                outputs = {name: amount + bonus for name, amount in outputs.items()}
            if building == "制气所":
                outputs = gas_outputs(self.gas_level[self.side])
            self.process(building, minerals, count, inputs, outputs)

    def process(self, building, minerals, count, inputs, outputs):
        level = self.alloy_level[self.side]
        if building == "合金厂" and level >= 5:
            # Reserve complete batches only, using the usual ingredients first.
            size = sum(inputs.values())
            batches = min(count, sum(minerals[MINERAL_INDEX[m]] for m in ALLOY_METALS) // size)
            remaining = batches * size
            for metal, amount in inputs.items():
                i = MINERAL_INDEX[metal]
                used = min(minerals[i], amount * batches)
                minerals[i] -= used
                remaining -= used
            for metal in ALLOY_METALS:
                if not remaining:
                    break
                i = MINERAL_INDEX[metal]
                used = min(minerals[i], remaining)
                minerals[i] -= used
                remaining -= used
        else:
            batches = min(count, *(minerals[MINERAL_INDEX[name]] // amount for name, amount in inputs.items()))
            for name, amount in inputs.items():
                minerals[MINERAL_INDEX[name]] -= batches * amount
        extra_per_batch = alloy_bonus(level, building)
        extra = self.boost(building, batches)
        for name, amount in outputs.items():
            minerals[MINERAL_INDEX[name]] += batches * (amount + extra_per_batch) + extra


    def water_capacity(self, owner):
        return self.building_count(owner, "水厂") * 50

    def building_count(self, owner, building):
        if building in SITE_FLAGS:
            return sum(land.owner == owner and getattr(land, SITE_FLAGS[building]) for land in self.lands)
        return self.building_counts[building][owner]

    def power(self, owner):
        base = self.plant_output(owner)
        supply = self.power_plants[owner] * base + self.nuclear_supply[owner] + self.extra_power[owner]
        if self.power_level[owner] == 4:
            river_plants = sum(self.lands[i].plants for i in self.rivers if self.lands[i].owner == owner)
            supply += river_plants * (self.plant_output(owner, True) - base)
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

    def site_error(self, owner, index, building):
        if index is None or not 0 <= index < len(self.lands) or self.lands[index].owner != owner:
            return "请在地图上选择己方领地。"
        if building == "运河" and self.water_level[owner] < 3:
            return "请先研发引渠发。"
        if building == "水厂" and self.water_level[owner] < 4 and not self.by_water(index):
            return "水厂须建在沿海、沿河或有运河的己方领地，研发凿井法后不限地形。"
        if building in SITE_FLAGS and getattr(self.lands[index], SITE_FLAGS[building]):
            return f"这块领地已经建有{building}。"

    def build(self, owner, index, building, quantity=1):
        if self.side != owner:
            return "请在自己的回合建造。"
        if building not in BUILDING_COSTS:
            return "此建筑尚未开放。"
        if quantity < 1:
            return "请输入有效的建造数量。"
        if building in PLACED_BUILDINGS:
            sites = set(index) if isinstance(index, (set, list, tuple)) else {index}
            if (quantity != 1 and building != "电厂") or not sites:
                return "请为每座建筑选择一块己方领地。"
            for site in sites:
                error = self.site_error(owner, site, building)
                if error:
                    return error
            per_site = quantity
            quantity *= len(sites)
        stock = self.mineral_totals[owner]
        cost = tuple(needed * quantity for needed in BUILDING_COSTS[building])
        if any(available < needed for available, needed in zip(stock, cost)):
            return "矿物库存不足。"
        for mineral, needed in enumerate(cost):
            stock[mineral] -= needed
        if building in SITE_FLAGS:
            for site in sites:
                setattr(self.lands[site], SITE_FLAGS[building], True)
        else:
            self.building_counts[building][owner] += quantity
            if building == "电厂":
                for site in sites:
                    self.lands[site].plants += per_site
        if building in ("电厂", "采矿场") or (building in RECIPES and RECIPES[building][2]):
            self.update_overload(owner)
        return None

    def unlocked_technologies(self, owner):
        unlocked = {tech for building, names in TECH_BRANCHES.items()
                    if self.building_count(owner, building) for tech in names}
        for building, levels in self.tech_levels.items():
            names = TECH_BRANCHES[building]
            unlocked.difference_update(names)
            level = levels[owner]
            if level or self.building_count(owner, building):
                unlocked.update(names[:level + 1])
        return unlocked

    def end_turn(self):
        active = sorted({land.owner for land in self.lands if land.owner})
        next_side = next((owner for owner in active if owner > self.side), None)
        if next_side is None:
            next_side = active[0]
            self.update_population()
            self.round += 1
        self.side = next_side
        self.begin_turn()

    def capture(self, land):
        previous = land.owner
        if previous and previous != self.side:
            land.unrest_until = self.round + 3
        land.owner, land.troops, land.ready = self.side, 0, 0
        if previous and previous != self.side:
            self.enforce_service_limit(previous)
        if land.plants and previous != self.side:
            if previous:
                self.power_plants[previous] -= land.plants
            self.power_plants[self.side] += land.plants
        if land.has_mining_site or land.plants:
            self.update_overload(self.side)
            if previous:
                self.update_overload(previous)

    def advance_into(self, target, sources):
        land = self.lands[target]
        origins = tuple(self.lands[i].center for i in sources)
        self.advances[target] = (land.owner, origins, None)
        self.capture(land)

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
        if b.radiation_until > self.round or a.radiation_until > self.round:
            return "辐射区域暂时无法操作。"
        if a.owner != self.side or not a.ready or target not in a.neighbors:
            return "请选择有可移动兵力的领地，再点相邻领地。"
        amount = a.ready if amount is None else amount
        if not 1 <= amount <= a.ready:
            return "派兵数量必须在 1 人和当前可移动兵力之间。"
        if b.owner not in (0, self.side) and amount < self.minimum_attackers(b):
            return "进攻折算兵力必须严格多于守军折算兵力。"
        if b.owner != self.side:
            self.advance_into(target, [source])
        b.troops += amount
        a.troops -= amount
        a.ready -= amount
        return ""

    def attack_sources(self, target):
        return sorted(source for source in self.lands[target].neighbors
                      if self.lands[source].owner == self.side and self.lands[source].ready)

    def joint_attack(self, target, selected=None):
        land = self.lands[target]
        if land.owner in (0, self.side):
            return "请选择一块敌方领地。"
        sources = self.attack_sources(target)
        if selected is not None:
            if not set(selected).issubset(sources):
                return "所选领地必须都有可移动兵力，并与目标相邻。"
            sources = sorted(set(selected))
        if len(sources) < 2:
            return "合攻需要至少两块相邻己方领地拥有可移动兵力。"
        total = sum(self.lands[source].ready for source in sources)
        minimum = self.minimum_attackers(land)
        if total < minimum:
            return f"考虑攻防技术后，合攻至少需要 {minimum} 人 兵力。"
        self.advance_into(target, sources)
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

        power_site = min(owned, key=lambda i: (i not in self.rivers, self.lands[i].plants))

        def provide_power(extra):
            nonlocal supply
            while supply < demand + extra:
                if self.build(owner, power_site, "电厂"):
                    return False
                supply += self.plant_output(owner, power_site in self.rivers)
            return True

        # Secure the first generator before saving up for a smelter.
        if not provide_power(int(not supply and not demand)):
            return
        # Two cement plants feed one concrete plant. Three gas lines supply
        # enough liquid helium for one explosives plant per turn.
        lines = min(4, 1 + len(owned) // 10)
        requirements = [line[self.tech_levels[name][owner]] for name, line in TECH_LINES.items()
                        if name != "采矿场" and self.tech_levels[name][owner] < len(line)
                        and (name != REACTOR or self.building_count(owner, REACTOR))]
        factories = max([mining_factories(self.mining_level[owner] + 1)] + [t.factories for t in requirements])
        labs = max([min(10, 1 + len(owned) // 6)] + [t.labs for t in requirements])
        targets = (
            ("冶炼厂", 1), ("科技研究所", 1),
            ("冶炼厂", min(5, 1 + len(owned) // 8)),
            ("水厂", 3), ("水泥厂", 2), ("混凝土厂", 1),
            ("工厂", 1), ("兵营", 1), ("科技研究所", min(2, labs)),
            ("科技研究所", labs),
            ("水厂", 3 + (3 * lines + 1) // 2),
            ("制气所", 1), ("液态富集厂", 1), ("炸药厂", 1),
            ("制气所", lines), ("液态富集厂", lines),
            ("合金厂", 1), ("工厂", factories), ("浓缩铀工厂", 1),
        )
        # Expand concrete capacity only when water remains for gas production.
        water = self.building_count(owner, "水厂") * self.water_output(owner)
        if len(owned) >= 12 and water >= 12 + 3 * lines:
            targets += (("水泥厂", 4), ("混凝土厂", 2))
        if self.water_level[owner] >= 4:
            targets += (("水厂", len(owned)),)
        # Protect scarce inputs for the first unfinished project while allowing
        # independent projects to proceed with surplus resources.
        water_sites = (i for i in owned if not self.site_error(owner, i, "水厂"))
        reserved = [0] * len(stock)
        for building, goal in targets:
            needed = goal - self.building_count(owner, building)
            watts = RECIPES[building][2] if building in RECIPES else 0
            cost = BUILDING_COSTS[building]
            for _ in range(needed):
                site = next(water_sites, None) if building == "水厂" else None
                if building == "水厂" and site is None:
                    break
                if any(have < keep + use for have, keep, use in zip(stock, reserved, cost) if use):
                    for i, use in enumerate(cost):
                        reserved[i] = max(reserved[i], use)
                    break
                if not provide_power(watts):
                    return
                if self.build(owner, site, building):
                    break
                demand += watts

        if self.water_level[owner] == 3 and self.building_count(owner, "水厂") < 5:
            inland = next((i for i in owned if not self.by_water(i) and not self.lands[i].has_water_plant), None)
            if inland is not None and all(have >= a + b for have, a, b in
                                          zip(stock, BUILDING_COSTS["运河"], BUILDING_COSTS["水厂"])):
                if not self.build(owner, inland, "运河"):
                    self.build(owner, inland, "水厂")

        if not self.building_count(owner, REACTOR) and stock[MINERAL_INDEX["浓缩铀"]] >= 5:
            self.build(owner, owned[0], REACTOR)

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
        weights = [weight * (2 if stock[i] < 8 else 1)
                   for i, weight in enumerate(RESOURCE_WEIGHTS)]
        # Missing local deposits matter more than an extra copy of a common ore.
        available = {m for land in self.lands if land.owner == self.side for m in land.minerals}
        for name in ("铁", "铜", "铝", "煤", "石油", "硅"):
            i = MINERAL_INDEX[name]
            if i not in available:
                weights[i] += 60 if name in ("铁", "铜", "铝", "煤") else 35
        return weights

    def reinforce_front(self, fronts):
        owner = self.side
        # Neighbors with large armies or several attack routes need a garrison.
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

            # Combine armies only when no individual neighbor can win.
            for target in sorted(targets, key=lambda i: self.lands[i].troops):
                sources = self.attack_sources(target)
                if len(sources) < 2:
                    continue
                minimum = self.minimum_attackers(self.lands[target])
                troops = [self.lands[i].ready for i in sources]
                if max(troops) < minimum <= sum(troops):
                    self.joint_attack(target)
            weights = self.resource_priorities()
            need_water = self.water_level[owner] < 4 and sum(self.by_water(i) for i in owned) < 5
            for i in sorted(owned, key=lambda i: -self.lands[i].ready):
                if self.lands[i].ready:
                    self.expand_from(i, distance, weights, need_water)
        # Newly captured territories can receive a mine before ending the turn.
        self.develop_economy()
        self.develop_technology()

    def develop_technology(self):
        owner = self.side
        factories = self.building_count(owner, "工厂")
        # Save for the first power and mining upgrades instead of spending
        # every point on the cheapest available branch.
        for building in ("电厂", "采矿场", "冶炼厂", "水厂", "制气所", "合金厂", "炸药厂", REACTOR):
            step = self.tech_levels[building][owner]
            if step >= len(TECH_LINES[building]) or not self.building_count(owner, building):
                continue
            if building == "采矿场" and factories < mining_factories(step + 1):
                continue
            if step == 0 and building in ("电厂", "采矿场") and factories:
                if self.research[owner] < TECH_LINES[building][step].cost:
                    break
            self.research_next(owner, building)
        # Spend surplus explosives on research while protecting fuel stocks.
        enabled = self.boost_enabled[owner]
        stock = self.mineral_totals[owner]
        level = self.explosive_level[owner]
        if level >= 2 and stock[MINERAL_INDEX["炸药"]] >= 5 and (
                level < 5 or stock[MINERAL_INDEX["铀"]] >= 6):
            enabled.add("科技研究所")
        else:
            enabled.discard("科技研究所")

    def expand_from(self, index, distance, weights, need_water=False):
        land = self.lands[index]
        candidates = [i for i in land.neighbors if self.lands[i].owner != self.side and self.lands[i].radiation_until <= self.round]
        def priority(i):
            target = self.lands[i]
            resources = sum(weights[m] for m in target.minerals)
            if need_water and self.by_water(i):
                resources += 50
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
def chinese_font_faces():
    # Font collections differ across macOS releases. Select SC faces by name and weight.
    if sys.platform != "darwin":
        return None
    paths = [Path("/System/Library/Fonts/Supplemental/Kaiti.ttc")]
    paths.extend(Path("/System/Library/AssetsV2").glob("com_apple_MobileAsset_Font*/*/AssetData/Kaiti.ttc"))
    paths.append(Path("/System/Library/Fonts/PingFang.ttc"))
    paths.extend(Path("/System/Library/AssetsV2").glob("com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc"))
    for path in paths:
        if not path.is_file():
            continue
        faces = []
        for index in range(32):
            try:
                face = pygame.freetype.Font(str(path), 24, font_index=index)
                if face.name in ("Kaiti SC", "PingFang SC"):
                    faces.append((sum(face.render_raw("世界地图")[0]), index))
            except (OSError, ValueError, RuntimeError, pygame.error):
                break
        if faces:
            faces.sort()
            return str(path), faces[max(0, len(faces) - 3)][1], faces[-1][1]
    return None


class ChineseFont:
    def __init__(self, path, index, size):
        self.face = pygame.freetype.Font(path, size, font_index=index)
        self.face.kerning = True
        self.face.pad = True

    @lru_cache(maxsize=1024)
    def size(self, text):
        return self.face.get_rect(text).size

    def render(self, text, antialias, color):
        return self.face.render(text, color)[0]


def font_paths():
    for regular, bold in (
        (r"C:\Windows\Fonts\simkai.ttf", None),
        ("/usr/share/fonts/truetype/arphic/ukai.ttc", None),
        ("/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"),
        (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
         "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    ):
        if os.path.isfile(regular):
            return regular, bold if bold and os.path.isfile(bold) else None
    families = ("pingfangsc", "hiraginosansgb", "notosanscjk",
                "microsoftyahei", "wenquanyizenhei", "arialunicode")
    return pygame.font.match_font(families), None


@lru_cache(maxsize=256)
def render_text(font, text, color):
    return font.render(text, True, color).convert_alpha()


@lru_cache(maxsize=4096)
def population_digits(font, count, color, width):
    # Use only decimal digits; the unit is shown once in the population header.
    image = font.render(str(count), True, color).convert_alpha()
    if image.get_width() > width:
        image = pygame.transform.smoothscale(image, (width, image.get_height()))
    return image


class Game:
    def __init__(self, *, save_path=SAVE_FILE):
        pygame.init()
        desktop_w, desktop_h = pygame.display.get_desktop_sizes()[0]
        flags = pygame.SCALED if desktop_w <= WIDTH or desktop_h <= HEIGHT + 60 else 0
        self.window = pygame.display.set_mode((WIDTH, HEIGHT), flags)
        # Cocoa can expose an ARGB window. Converting to its format retains
        # alpha bytes even when blending is disabled, so use RGB for all bases.
        self.screen = pygame.Surface((WIDTH, HEIGHT), depth=32)
        self.display = self.screen.copy() if self.window.get_masks()[3] else self.window
        self.direct_map_frame = False
        self.map_screen = self.screen.subsurface(MAP_VIEW)
        self.zoom_badge_width = None
        self.climate_open = False
        self.map_mode = "行政"
        self.map_cache = None
        self.map_cache_key = None
        self.zoom_cache = {}
        self.overview_tiles = None
        self.scene_dirty = True
        self.hovered_button = None
        self.zoom_deadline = None
        self.zoom_changed = False
        self.visible_buttons = []
        self.enemy_count = 1
        self.difficulty = "困难"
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
        self.chinese_faces = chinese_font_faces()
        self.regular_font, self.bold_font = font_paths()
        din = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
        self.number_font = din if os.path.isfile(din) else pygame.font.match_font(
            ("dejavusansmono", "consolas", "arial"), bold=True)
        self.fonts = {}
        self.admin_label = lru_cache(maxsize=1024)(self._admin_label)
        self.troop_glyphs = lru_cache(maxsize=512)(self._troop_glyphs)
        self.running = True
        self.match = None
        self.loading = None
        self.transition_image = self.loading_map = None
        self.shown_view = None
        self.transition_source = None
        self.stock_cache = None
        self.building_cards = {}
        self.building_update = None
        self.fade_from = self.fade_start_ms = None
        self.fade_at = None
        self.camera = MAP_VIEW.copy()
        self.pan_keys = set()
        self.pan_at = None
        self.map_drag = None
        self.camera_dirty = False
        self.zoom_step = 0
        self.minimap_drag = None
        self.hover_land = None
        self.hover_dirty = False
        self.hover_backing = None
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
        self.research_branch = "采矿场"
        self.technology_section = "矿物与建筑"
        self.building_scroll = 0.0
        self.building_notice = ""
        self.technology_quantity = ""
        self.panel_building = None
        self.marked = set()
        self.per_site = 1
        self.placing = None
        self.reset_tree()
        self.split_target = None
        self.split_amount = ""
        self.amount_dirty = False
        self.joint_mode = False

        self.save_path = save_path
        self.resume_data = None
        self.resume_prompt = False
        self.read_progress()

    def read_progress(self):
        try:
            data = json.loads(self.save_path.read_text(encoding="utf-8"))
            if (data["version"] != 1 or data["difficulty"] not in DIFFICULTIES
                    or data["mode"] not in self.map_modes or not isinstance(data["match"]["round"], int)
                    or not MIN_ZOOM_STEP <= data["zoom"] <= MAX_ZOOM_STEP):
                raise ValueError("不支持的存档")
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self.result = "存档读取失败，可重新开始"
            return
        self.resume_data = data
        self.resume_prompt = True

    def save_progress(self):
        if not self.match or self.loading is not None or not self.started or self.spectating:
            return True
        data = dict(version=1, match=self.match.snapshot(), difficulty=self.difficulty,
                    mode=self.map_mode, zoom=self.zoom_step, position=self.camera.topleft,
                    selected=self.selected, nickname=self.nickname)
        temporary = self.save_path.with_suffix(".tmp")
        try:
            with temporary.open("w", encoding="utf-8") as output:
                json.dump(data, output, ensure_ascii=False, default=sorted, separators=(",", ":"))
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(self.save_path)
        except OSError as error:
            self.notice = "存档失败，请检查磁盘空间和写入权限。"
            print(self.notice, error)
            return False
        return True

    def continue_game(self):
        data = self.resume_data
        self.resume_prompt = False
        self.resume_data = None
        self.scene_dirty = True
        try:
            match = Match.restore(data["match"])
            selected = data["selected"]
            if selected is not None and not 0 <= selected < len(match.lands):
                raise ValueError("无效领地")
            self.enemy_count = match.enemy_count
            self.difficulty = data["difficulty"]
            self.spectating = False
            self.nickname = data["nickname"]
            for _ in self.prepare_match(match):
                pass
            self.started = True
            self.map_mode = data["mode"]
            self.selected = selected
            self.zoom_map(MAP_VIEW.center, data["zoom"])
            self.set_camera(data["position"])
            self.zoom_changed = False
            self.zoom_deadline = None
            self.notice = f"已继续第 {match.round} 回合 · {self.faction_name(match.side)}行动"
            if match.side != PLAYER:
                self.enemy_at = pygame.time.get_ticks() + 450
        except (KeyError, ValueError, IndexError, TypeError, AttributeError, ArithmeticError, pygame.error):
            self.return_to_menu("存档内容无效，可重新开始")

    restart_button = pygame.Rect(700, 578, 244, 56)
    continue_button = pygame.Rect(976, 578, 244, 56)

    def draw_resume_prompt(self):
        self.screen.blit(self.technology_background, (0, 0))
        self.draw_menu_title()
        self.interface_panel(pygame.Rect(645, 383, 630, 300))
        self.screen.fill(UI_ACCENT, (914, 383, 92, 3))
        self.label("发现未完成的遭遇战", (960, 447), 32, UI_TEXT, True, style="bold")
        data = self.resume_data
        self.label(f'{data["difficulty"]}   ·   第 {data["match"]["round"]} 回合',
                   (960, 507), 22, UI_ACCENT, True)
        self.interface_button(self.restart_button, "重新开始")
        self.interface_button(self.continue_button, "继续游戏", primary=True)

    def font(self, size, style):
        key = (size, style)
        if key not in self.fonts:
            if self.chinese_faces and style != "number":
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

    def _troop_glyphs(self, troops, color, scale):
        number = f"{troops / 10000:.1f}" if troops >= 10000 else str(troops)
        size = round(15 * scale)
        unit = render_text(self.font(round(10 * scale), "regular"), "万" if troops >= 10000 else "", color)
        gap = round(scale)
        while size > round(9 * scale) and self.font(size, "number").size(number)[0] + unit.get_width() > 37 * scale:
            size -= 1
        value = render_text(self.font(size, "number"), number, color)
        # Font padding and baselines vary across platforms. Fit only visible ink.
        def fit(image, width, height):
            ink = image.get_bounding_rect()
            if not ink:
                return image
            image = image.subsurface(ink)
            target = min(ink.w, max(1, width)), min(ink.h, max(1, height))
            return image if target == ink.size else pygame.transform.smoothscale(image, target)

        unit = fit(unit, round(10 * scale), round(8 * scale))
        if not unit.get_width():
            gap = 0
        value = fit(value, round(34 * scale) - unit.get_width() - gap, round(12 * scale))
        width = value.get_width() + unit.get_width() + gap
        return value, unit, width, gap

    def draw_troop_count(self, surface, troops, center, color, scale=1):
        x, y = center
        value, unit, width, gap = self.troop_glyphs(troops, color, scale)
        left = x - width // 2
        surface.blit(value, value.get_rect(midleft=(left, y)))
        if unit.get_width():
            surface.blit(unit, unit.get_rect(midleft=(left + value.get_width() + gap, y + round(2 * scale))))

    def button(self, rect, label, primary=True):
        self.interface_button(rect, label, primary=primary, size=19)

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
    fewer_enemies_button = pygame.Rect(1572, 529, 50, 48)
    more_enemies_button = pygame.Rect(1712, 529, 50, 48)
    difficulty_buttons = {name: pygame.Rect(1450 + i * 106, 591, 100, 42)
                          for i, name in enumerate(DIFFICULTIES)}
    start_button = pygame.Rect(1370, 692, 392, 62)
    quit_button = pygame.Rect(1370, 768, 392, 48)
    building_tab = pygame.Rect(88, 135, 298, 48)
    power_tab = pygame.Rect(400, 135, 142, 48)
    troops_tab = pygame.Rect(556, 135, 142, 48)
    research_tabs = {name: pygame.Rect(861 + 89*i, 135, 85, 48)
                     for i, name in enumerate(TECH_LINES)}
    mining_button = large_mine_button = drill_button = pygame.Rect(1580, 135, 252, 48)
    research_tab = pygame.Rect(712, 135, 142, 48)
    technology_tabs = ((building_tab, "矿物与建筑"), (power_tab, "电力"),
                       (troops_tab, "兵力"), (research_tab, "科技树"))
    recruit_button = pygame.Rect(1420, 838, 180, 50)
    deploy_button = pygame.Rect(1620, 838, 180, 50)
    technology_back_button = pygame.Rect(1656, 54, 176, 48)

    @property
    def building_view(self):
        top = 368 + 30 * len(self.match.reserves)
        return pygame.Rect(88, top, TECH_TABLE_WIDTH, BUILDING_LIST_BOTTOM - top)

    @property
    def building_rows(self):
        return self.building_view.height // 110

    @property
    def building_limit(self):
        return len(BUILDINGS) - self.building_rows

    @property
    def building_names(self):
        # Scroll in rows so wheel notches stay aligned and trackpads can move
        # by fractional rows. Drawing and hit testing share these rectangles.
        view = self.building_view
        step = view.height / self.building_rows
        top = view.y + 14 + round((step - 112) / 2)
        return tuple(pygame.Rect(view.x + 22, top + round((i - self.building_scroll) * step), 196, 45)
                     for i in range(len(BUILDINGS)))

    panel_boost = pygame.Rect(804, 345, 554, 54)
    panel_confirm = pygame.Rect(968, 610, 260, 54)
    panel_cancel = pygame.Rect(700, 610, 226, 54)
    watch_stats_button = pygame.Rect(1510, 1025, 160, 42)
    watch_factions = tuple(pygame.Rect(906 + i * 133, 135, 121, 48) for i in range(MAX_ENEMIES + 1))
    technology_button = pygame.Rect(30, 1025, 108, 42)
    end_match_button = pygame.Rect(150, 1025, 112, 42)
    confirm_button = pygame.Rect(1618, 1025, 113, 42)
    cancel_button = pygame.Rect(1745, 1025, 129, 42)
    joint_button = pygame.Rect(1202, 1025, 125, 42)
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
        for x in range(0, WIDTH, 48):
            pygame.draw.line(background, (15, 37, 49), (x, 0), (x, HEIGHT))
        for y in range(0, HEIGHT, 48):
            pygame.draw.line(background, (15, 37, 49), (0, y), (WIDTH, y))
        for radius in range(320, 1100, 120):
            pygame.draw.circle(background, (18, 53, 64), (670, 632), radius, 1)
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

        lands, crossings = map_layout(relief=False)
        self.menu_land_count = len(lands)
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
        self.radar_rect = pygame.Rect(0, 0, 490, 490)
        self.radar_rect.center = map_field.center
        self.radar_at = 0
        self.radar_beam = pygame.Surface(self.radar_rect.size, pygame.SRCALPHA)
        center = pygame.Vector2(map_field.center)
        for angle in range(0, 360, 15):
            direction = pygame.Vector2(1, 0).rotate(angle)
            pygame.draw.aaline(background, (39, 104, 112), center, center + direction * 230)
        for radius in (46, 92, 138, 184, 230, 243):
            pygame.draw.circle(background, (61, 151, 151), center, radius, 1)
        for angle in range(360):
            direction = pygame.Vector2(1, 0).rotate(angle)
            length = 11 if angle % 15 == 0 else 6 if angle % 5 == 0 else 2
            pygame.draw.aaline(background, (100, 213, 195), center + direction * (242 - length),
                               center + direction * 242)
        for offset in (-1, 1):
            for y in range(-200, 201, 10):
                x = center.x + offset * 538
                pygame.draw.line(background, (70, 152, 157), (x, center.y + y),
                                 (x - offset * (16 if y % 50 == 0 else 5), center.y + y))
        background.set_clip(previous_clip)
        pygame.draw.line(background, UI_BORDER, (88, 269), (1804, 269))
        pygame.draw.line(background, UI_ACCENT, (88, 269), (238, 269), 3)
        pygame.draw.line(background, UI_BORDER, (1370, 677), (1762, 677))
        return background

    def draw_radar(self, now):
        rect = self.radar_rect
        self.screen.blit(self.menu_background, rect, rect)
        beam = self.radar_beam
        beam.fill((0, 0, 0, 0))
        center = pygame.Vector2(245, 245)
        angle = now * 0.06 % 360
        tip = pygame.Vector2(230, 0).rotate(angle)
        for step in range(60):
            edge = tip.rotate(-step)
            pygame.draw.polygon(beam, (45, 255, 184, round(100 * (1 - step / 60) ** 2)),
                                (center, center + edge, center + edge.rotate(-1.4)))
        pygame.draw.line(beam, (128, 255, 215), center, center + tip, 2)
        for bearing, distance in ((21, 146), (97, 79), (153, 195), (219, 124), (303, 175), (317, 91)):
            point = center + pygame.Vector2(distance, 0).rotate(bearing)
            age = (angle - bearing) % 360
            pygame.draw.circle(beam, (100, 255, 192, max(70, int(255 - age))), point, 4)
            if age < 65:
                pygame.draw.circle(beam, (100, 255, 192, int(220 - age * 3)), point, 6 + int(age / 4), 1)
        pygame.draw.circle(beam, (172, 255, 231), center, 4)
        self.screen.blit(beam, rect)
        self.radar_at = now + 33

    def draw_menu(self):
        self.screen.blit(self.menu_background, (0, 0))
        self.draw_radar(pygame.time.get_ticks())
        self.draw_menu_title()
        self.label("战区雷达", (118, 327), 27, UI_TEXT, style="bold")
        self.label(f"{self.menu_land_count:,} 块领地", (1176, 347), 19, UI_MUTED, True)
        self.interface_button(self.skirmish_button, "遭遇战", primary=not self.spectating, size=24)
        self.interface_button(self.watch_button, "观战", primary=self.spectating, size=24)
        if self.spectating:
            self.label("所有阵营由电脑控制，自动轮流行动。", (1370, 423), 21, UI_TEXT)
            self.label("拖动小地图切换视角，滚轮缩放。", (1370, 467), 20, UI_MUTED)
        else:
            self.label("游戏昵称", (1370, 407), 21, UI_MUTED)
            self.draw_nickname()
        self.label("电脑阵营" if self.spectating else "敌军数量", (1370, 540), 23, UI_MUTED)
        self.interface_button(self.fewer_enemies_button, "−", enabled=self.enemy_count > 1, size=28)
        self.label(str(self.enemy_count + int(self.spectating)), (1667, 553), 35, UI_TEXT, True, style="number")
        self.interface_button(self.more_enemies_button, "+", enabled=self.enemy_count < MAX_ENEMIES, size=26)
        if not self.spectating:
            self.label("难度", (1370, 598), 22, UI_MUTED)
            for name, rect in self.difficulty_buttons.items():
                self.interface_button(rect, name, primary=name == self.difficulty, size=20)
            self.label(DIFFICULTIES[self.difficulty], (1566, 654), 18, UI_ACCENT, True)
        self.interface_button(self.start_button, "开始观战" if self.spectating else "开始游戏", primary=True, size=26)
        self.interface_button(self.quit_button, "退出游戏")
        if self.result:
            self.interface_panel(pygame.Rect(1370, 832, 392, 50), fill=UI_FIELD)
            self.label(self.result, (1566, 857), 23, UI_ACCENT, True, style="bold", max_width=360)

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
            self.label(f"{self.match.date_label} · 第 {self.match.round} 回合    {self.faction_name(self.match.side)} 行动中",
                       (290, 70), 22, UI_MUTED)
            if self.technology_section == "科技树":
                for owner, rect in zip(self.match.reserves, self.watch_factions):
                    self.interface_button(rect, self.faction_name(owner), primary=self.watch_owner == owner)
                owner = self.watch_owner
                levels = self.match.tech_levels
                self.label(f"技术推进 {self.match.research[owner]:.1f}    采矿 {levels['采矿场'][owner]} 级    电力 {levels['电厂'][owner]} 级    冶炼 {levels['冶炼厂'][owner]} 级    蓄水 {levels['水厂'][owner]} 级",
                           (895, 70), 20, UI_ACCENT)
        elif self.technology_section == "科技树":
            self.draw_research_controls()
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
        # Stock changes on settlement and purchases, not on scrolling or typing.
        key = (self.spectating, self.nickname,
               tuple((owner, tuple(values)) for owner, values in self.match.mineral_totals.items()))
        area = pygame.Rect(88, 215, TECH_TABLE_WIDTH, 79 + 30 * len(key[2]))
        if self.stock_cache is not None and self.stock_cache[0] == key:
            self.screen.blit(self.stock_cache[1], area)
            return
        self.screen.blit(self.technology_background, area, area)
        self.draw_stock_table()
        self.stock_cache = key, self.screen.subsurface(area).copy()

    def draw_stock_table(self):
        self.label("阵营", (112, 257), 21, UI_MUTED, style="bold")
        columns = []
        x = 352
        cell_width = 43
        for group in MINERAL_GROUPS:
            span = len(group.minerals) * cell_width
            self.label(group.name, (x + span // 2, 233), 18, group.panel_color, True, style="bold")
            pygame.draw.line(self.screen, group.panel_color, (x + 6, 249), (x + span - 6, 249))
            for column, name in enumerate(group.minerals):
                mineral = MINERAL_INDEX[name]
                center = x + column * cell_width + cell_width // 2
                draw_mineral(self.screen, mineral, (center, 261), size=16, on_dark=True)
                self.label(name, (center, 281), 16, group.panel_color, True, max_width=41)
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

        self.label("供电顺序为采矿场、冶炼厂、制气所、液态富集厂、合金厂、科技研究所、浓缩铀工厂，余电不储存。", (110, 804), 21, UI_MUTED)
        self.label("每座采矿场和冶炼厂各需 1 电，每座制气所和液态富集厂各需 2 电。持续超负荷两回合后，用电建筑全部停工。", (110, 847), 21, UI_MUTED)

        if not self.spectating:
            m = self.match
            river_count = sum(m.lands[i].plants for i in m.rivers if m.lands[i].owner == PLAYER)
            self.label(f"普通电厂 {m.power_plants[PLAYER]} 座，其中沿河 {river_count} 座。每座发电 {m.plant_output(PLAYER)}，沿河每座发电 {m.plant_output(PLAYER, True)}。核电另计。",
                       (110, 894), 21, UI_ACCENT)

    def draw_reserves(self):
        columns = (112, 380, 620, 850, 1050, 1250, 1450, 1640)
        labels = ("阵营", "常住人口", "适龄人口", "服役上限", "现役", "预备役", "已服役合计", "还可征召")
        for x, label in zip(columns, labels):
            self.label(label, (x, 235), 21, UI_MUTED, style="bold")
        for owner, reserves in self.match.reserves.items():
            y = TECH_TABLE_TOP + (owner - PLAYER) * TECH_TABLE_STEP
            self.draw_technology_row(y)
            active = self.match.active_troops(owner)
            eligible = self.match.eligible_population(owner)
            limit = eligible // 5
            counts = (self.match.population_total(owner), eligible, limit, active, reserves,
                      active + reserves, max(0, limit - active - reserves))
            self.label(self.faction_name(owner), (112, y + 14), 23, FACTION_COLORS[owner - 1][1], max_width=250)
            for x, count in zip(columns[1:], counts):
                self.label(f"{count:,}", (x, y + 14), 22, UI_ACCENT if x == columns[-1] else UI_TEXT,
                           style="number", max_width=173)
        self.label("单位为人。18～45 岁为服役适龄人口，现役与预备役合计最多占 20%。第 4 回合起每块领地每月补充最多 5 万预备役，滤水法使有水厂的领地提高至 10 万。",
                   (112, 770), 20, UI_MUTED)
        if self.spectating:
            return
        self.interface_panel(pygame.Rect(88, 810, TECH_TABLE_WIDTH, 108))
        target = f"部署至领地 {self.selected + 1}" if self.selected is not None else "部署前请在地图上选中己方领地"
        self.label("征召至预备役，或将预备役部署为现役", (112, 828), 23, UI_TEXT, style="bold")
        self.label(target, (112, 868), 20, UI_MUTED)
        self.label("键盘输入人数", (825, 851), 20, UI_MUTED)
        self.interface_panel(pygame.Rect(1000, 838, 400, 50), fill=UI_FIELD)
        self.label(self.technology_quantity or "0", (1020, 846), 28, UI_TEXT, style="number")
        self.interface_button(self.recruit_button, "征召")
        self.interface_button(self.deploy_button, "部署", primary=True)
        self.label(self.building_notice, (112, 936), 21, UI_ACCENT)

    def reset_tree(self):
        self.tree_page = 0
        self.tree_nodes = {}
        self.tree_detail = None
        self.tree_scale = 1.0
        self.tree_offset = pygame.Vector2(TREE_VIEW.center)
        self.tree_drag = None

    def pan_tree(self, offset):
        # Keep a building or upgrade node visible even at the corners.
        scale = self.tree_scale
        inset = TREE_VIEW.inflate(-120, -90)
        self.tree_offset.update(
            max(inset.left - (len(TECH_BRANCHES) - 3) * TREE_PITCH * scale, min(inset.right + 2 * TREE_PITCH * scale, offset.x)),
            max(inset.top - 75 * scale, min(inset.bottom + 112 * scale, offset.y)))
        self.scene_dirty = True

    def zoom_tree(self, pos, steps):
        anchor = pygame.Vector2(pos)
        previous = self.tree_scale
        self.tree_scale = max(.55, min(3, previous * 1.15 ** max(-20, min(20, steps))))
        self.pan_tree(anchor + (self.tree_offset - anchor) * (self.tree_scale / previous))

    def draw_research_controls(self):
        m = self.match
        branch = self.research_branch
        line = TECH_LINES[branch]
        step = m.tech_levels[branch][PLAYER]
        done = step == len(line)
        tech = line[-1 if done else step]
        for key, rect in self.research_tabs.items():
            title = {"采矿场": "采矿", "电厂": "电力", "冶炼厂": "冶炼", "水厂": "蓄水", "制气所": "制气", "炸药厂": "炸药", "合金厂": "合金", REACTOR: "核电"}[key]
            self.interface_button(rect, f"{title} {m.tech_levels[key][PLAYER]}/{len(TECH_LINES[key])}",
                                  primary=branch == key, size=18)
        requirement, effect = self.tech_description(branch, min(step, len(line)-1), PLAYER)
        self.label(f"技术推进 {m.research[PLAYER]:.1f}    {tech.name}    {requirement}",
                   (285, 34), 21, UI_ACCENT, max_width=1280)
        self.label(effect, (285, 78), 20, UI_TEXT, max_width=780)
        self.label(self.building_notice, (1080, 78), 19, UI_WARNING, max_width=535)
        self.interface_button(self.mining_button, "已全部研发" if done else "研发" + tech.name,
                              enabled=not done, primary=not done)

    def tech_description(self, branch, step, owner):
        m = self.match
        tech = TECH_LINES[branch][step]
        factories = m.building_count(owner, "工厂")
        labs = m.building_count(owner, "科技研究所")
        requirement = f"研发需 {tech.cost:g} 技术推进"
        if branch == "采矿场":
            requirement += f"    维持工厂 {factories}/{mining_factories(step+1)}"
            effect = f"矿井与通电采矿场各 +{tech.bonus}，本级需 {tech.factories} 座工厂维持。"
        else:
            if tech.plants:
                requirement += f"    电厂 {m.power_plants[owner]}/{tech.plants}"
            if tech.factories:
                requirement += f"    工厂 {factories}/{tech.factories}"
            if tech.labs:
                requirement += f"    科技研究所 {labs}/{tech.labs}"
            if branch == REACTOR:
                requirement += "    消耗 " + "、".join(f"{amount}{name}" for name, amount in tech.materials)
                effect = f"每座正常运转的反应堆每回合基础发电量提升至 {tech.output} 电。"
            elif branch == "电厂":
                effect = ("沿河电厂每座发电 10，其他地块每座 5。" if tech == POWER_TECH[-1]
                          else f"每座普通电厂每回合发电 {tech.output}。")
            elif branch == "合金厂":
                effect = ("解锁分层式研究。", "铝合金和不锈钢每批各 +1。", "铝合金和不锈钢每批再 +2。",
                          "建造需要合金的建筑产量 +1，包括浓缩铀工厂和核电站反应堆。",
                          "合金厂缺料时自动用其他金属等量补足，优先使用原配方。")[step]
            elif branch == "炸药厂":
                effect = ("解锁无烟火药研究。" if step == 0 else
                          boost_text(step + 1) + "。在建筑详情中按类型开启，库存不足时正常生产。")
            elif branch == "制气所":
                gases = "氢、氮" if step == 0 else "所有气体"
                effect = f"每座制气所每批{gases}产量各 +{tech.output}。"
            elif branch == "水厂":
                effect = (f"每座水厂每回合产水 {tech.output}。" if step < 3 else
                          "所有己方地块均可建造水厂。" if step == 3 else
                          "有水厂的领地每回合征召最多 10 万人，受适龄人口 20% 上限约束。")
                if step == 2:
                    effect += "可花费 1 钢和 10 混凝土开挖一块运河。"
                if step >= 4:
                    total = sum(l.owner == owner for l in m.lands)
                    requirement += f"    水厂覆盖 {m.building_count(owner, '水厂')}/{total} 块"
            else:
                effect = f"冶炼厂与合金厂每批产量 +{tech.output}。"
                if tech == SMELTING_TECH[-1]:
                    effect += "不锈钢每批额外消耗 1 镍。"
        return requirement, effect

    def tree_info(self, name, owner):
        m = self.match
        if name == "科技":
            return ("科技树总览", "每座正常运转的科技研究所每回合提供 0.2 技术推进，消耗 5 电。",
                    "建造对应建筑后，按顺序研发各级科技。", "点击节点查看详情，拖动平移，滚轮缩放。")
        if name in TECH_BRANCHES:
            return (f"已建造 {m.building_count(owner, name)} 座", "建造消耗  " + format_minerals(BUILDING_COSTS[name]),
                    "关联科技  " + "、".join(TECH_BRANCHES[name]), "在矿物与建筑页面选择地块建造。")
        branch = next(key for key, names in TECH_BRANCHES.items() if name in names)
        if branch not in TECH_LINES:
            return ("已解锁" if m.building_count(owner, branch) else "未解锁",
                    f"解锁建筑  {branch}", "每回合可将氢、氧、氮、氦各液化 1 份，消耗 2 电。",
                    "该节点暂无独立研发项目。")
        step = TECH_BRANCHES[branch].index(name)
        level = m.tech_levels[branch][owner]
        status = "已研发" if level > step else "下一项" if level == step else "未解锁"
        prior = TECH_BRANCHES[branch][step-1] if step else "无"
        req, effect = self.tech_description(branch, step, owner)
        return (f"第 {step+1} 级  ·  {status}    技术推进 {m.research[owner]:.1f}",
                f"关联建筑  {branch}    前置科技  {prior}", req, effect)

    tree_views = (pygame.Rect(1344, 954, 216, 54), pygame.Rect(1580, 954, 226, 54))

    def draw_tree_detail(self, owner):
        name = self.tree_detail or "科技"
        card = TREE_DETAILS
        x = card.left + 26
        self.interface_panel(card, fill=UI_PANEL)
        self.label("科技详解", (x, 245), 22, UI_MUTED, style="bold")
        self.label(name, (x, 287), 34, UI_ACCENT, style="bold")
        headings = ("当前状态", "解锁条件", "研发需求", "研发效果")
        if name == "科技":
            headings = ("概览", "技术推进", "研发顺序", "操作提示")
        elif name in TECH_BRANCHES:
            headings = ("建筑数量", "建造资源", "科技分支", "建造方式")
        elif not any(name in TECH_BRANCHES[key] for key in TECH_LINES):
            headings = ("当前状态", "解锁条件", "相关功能", "研发说明")
        y = 344
        for title, text in zip(headings, self.tree_info(name, owner)):
            pygame.draw.line(self.screen, UI_BORDER, (x, y), (card.right-26, y))
            self.label(title, (x, y+15), 19, UI_MUTED, style="bold")
            y += 43
            for part in text.split("    "):
                line = ""
                for char in part:
                    if self.font(22, "regular").size(line + char)[0] > card.width-56:
                        self.label(line, (x, y), 22, UI_TEXT)
                        y += 33
                        line = ""
                    line += char
                self.label(line, (x, y), 22, UI_TEXT)
                y += 33
            y += 12
        for rect, title in zip(self.tree_views, ("基础工业", "生产与能源")):
            self.interface_button(rect, title, size=20)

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

        nodes = [("科技", (0, -345), True)]
        # Draw unlocked paths last so shared lines stay highlighted.
        branches = sorted(enumerate(TECH_BRANCHES.items()), key=lambda item: item[1][1][0] in unlocked)
        for column, (building, names) in branches:
            x = (column - 2) * TREE_PITCH
            active = names[0] in unlocked
            branch((0, -345), (x, -232), active)
            first = (x, -116)
            branch((x, -232), first, active)
            nodes.extend([(building, (x, -232), active), (names[0], first, active)])
            for i, name in enumerate(names[1:]):
                origin = (x, first[1] + i * 116)
                target = (x, origin[1] + 116)
                branch(origin, target, name in unlocked)
                nodes.append((name, target, name in unlocked))
        owner = self.watch_owner if self.spectating else PLAYER
        completed = {tech.name for key, line in TECH_LINES.items()
                     for tech in line[:self.match.tech_levels[key][owner]]}
        self.tree_nodes.clear()
        for name, pos, active in nodes:
            rect = pygame.Rect(0, 0, round(164 * scale), round(66 * scale))
            rect.center = point(*pos)
            self.tree_nodes[name] = rect
            self.interface_panel(rect, fill=(21, 78, 80) if name in completed else UI_PANEL,
                                 border=UI_WARNING if name == self.tree_detail else UI_ACCENT if active else UI_BORDER)
            self.label(name, rect.center, round((21 if len(name) > 6 else 23) * scale),
                       UI_ACCENT if active else UI_MUTED, True, style="bold", max_width=rect.width-10)
        self.screen.set_clip(None)
        self.draw_tree_detail(owner)

    def draw_building_comparison(self):
        self.label("各阵营建筑数量", (112, 533), 23, UI_TEXT, style="bold")
        columns = [(name, 340 + i * 81) for i, name in enumerate(BUILDINGS)]
        for name, x in columns:
            self.label(name, (x, 601), 17, UI_MUTED, True, max_width=82)
        self.label("蓄水上限", (1731, 601), 19, UI_MUTED, True)
        for owner in self.match.reserves:
            y = 626 + (owner - PLAYER) * 55
            self.draw_technology_row(y, 49)
            self.label(self.faction_name(owner), (112, y + 10), 21, FACTION_COLORS[owner - 1][1])
            for name, x in columns:
                count = self.match.building_count(owner, name)
                self.label(str(count), (x, y + 24), 23, UI_TEXT if count else UI_DIM, True, style="number")
            self.label(str(self.match.water_capacity(owner)), (1731, y + 24), 23, UI_ACCENT, True, style="number")

    @property
    def alloy_button(self):
        return pygame.Rect(552, self.building_view.top - 55, 540, 40)

    @property
    def reactor_button(self):
        return pygame.Rect(1110, self.building_view.top - 55, 720, 40)

    def building_info(self, name):
        """One site's ordinary turn output, before optional explosive boosts."""
        m = self.match
        bonus = m.smelting_bonus(PLAYER)
        level = m.alloy_level[PLAYER]
        watts = 0
        note = ""
        if name == "矿井":
            recipe = f"本地矿藏  →  每种天然矿物 × {m.mining_output(PLAYER)}"
            note = "每块己方领地限一座，可与同地采矿场叠加"
        elif name == "采矿场":
            watts = 1
            recipe = f"同地矿井供矿  →  每种天然矿物额外 × {m.mining_output(PLAYER)}"
            note = "每块限一座，须与矿井同地且供电充足才有额外产出"
        elif name == "电厂":
            recipe = f"普通地块发电 × {m.plant_output(PLAYER)}    /    沿河地块发电 × {m.plant_output(PLAYER, True)}"
            note = "同一地块可建多座，电力由全阵营共享"
        elif name == "水厂":
            recipe = f"水 × {m.water_output(PLAYER)}    /    储水上限 +50    /    当前蓄水 {m.mineral_totals[PLAYER][MINERAL_INDEX['水']]} / {m.water_capacity(PLAYER)}"
            note = ("任意己方地块" if m.water_level[PLAYER] >= 4 else "沿海、沿河或有运河的地块") + "，每块限一座"
        elif name == REACTOR:
            recipe = f"浓缩铀 × 5 + 水 × 12  →  电力 × {m.reactor_output(PLAYER)}"
            note = "缺料时强制运行会熔毁，清空邻地并造成 3 回合辐射"
        elif name == "运河":
            recipe = "开挖后允许在该地块建造水厂，不作为天然河流加成"
            note = "需研发引渠发，每块己方领地限一次"
        elif name == "工厂":
            recipe = "支持科技研发并维持采矿科技运转"
            note = "五级采矿科技依次占用 1、1、1、3、10 座工厂，全部启用共需 16 座"
        elif name == "兵营":
            recipe = "兵力驻训设施，不消耗生产原料"
            note = "无独立资源产出"
        elif name == "科技研究所":
            watts = RECIPES[name][2]
            recipe = f"技术推进 +0.2    /    当前累计 {m.research[PLAYER]:.1f}"
            note = "多座研究所的技术推进可叠加"
        else:
            inputs, outputs, watts = RECIPES[name]
            def ratio(source, result, extra=0):
                used = " + ".join(f"{k} × {v}" for k, v in source.items())
                made = " + ".join(f"{k} × {v + extra}" for k, v in result.items())
                return f"{used}  →  {made}"

            extra = alloy_bonus(level, name)
            if name in ("冶炼厂", "合金厂"):
                extra += bonus
            if name == "制气所":
                outputs = gas_outputs(m.gas_level[PLAYER])
            recipe = ratio(inputs, outputs, extra)
            note = "每座每回合最多加工一批，原料不足时不加工"
            if name == "合金厂":
                steel_in, steel_out, _ = stainless_recipe(bonus)
                recipe += "     或     " + ratio(steel_in, steel_out, alloy_bonus(level, name))
                steel = m.stainless[PLAYER]
                note = f"分配：铝合金 {m.building_count(PLAYER, name)-steel} 座，不锈钢 {steel} 座"
                if level >= 5:
                    note += "，缺料时可用其他金属补足"
            elif name == "液态富集厂":
                recipe = "    /    ".join(f"{gas} × 1 → {liquid} × 1" for gas, liquid in zip(GASES, LIQUIDS))
                note = "四条配方独立加工，共用电力，缺少某种气体不影响其他气体"
        if name in TECH_BRANCHES:
            note += "    ·    解锁 " + TECH_BRANCHES[name][0]
        return recipe, watts, note

    def draw_buildings(self):
        self.draw_mineral_stock()
        if self.spectating:
            self.draw_building_comparison()
            return
        self.draw_building_list()
        self.label(self.building_notice or "点击建筑名称查看详情并建造。配比按当前科技计算，增产效果另计。",
                   (100, 1037), 19, UI_ACCENT if self.building_notice else UI_MUTED, max_width=1700)
        name = self.panel_building
        if not name:
            return
        self.visible_buttons.clear()
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((3, 10, 22, 180))
        self.screen.blit(shade, (0, 0))
        self.interface_panel(pygame.Rect(340, 322, 1240, 420), border=UI_ACCENT)
        self.label(name, (390, 357), 36, UI_TEXT, style="bold")
        level = self.match.explosive_level[PLAYER]
        if name in BOOSTABLE and level >= 2:
            active = name in self.match.boost_enabled[PLAYER]
            self.interface_button(self.panel_boost, ("增产已开  " if active else "增产已关  ") + boost_text(level),
                                  primary=active, size=18)
        recipe, watts, note = self.building_info(name)
        self.label(recipe, (390, 409), 20, UI_ACCENT, max_width=1140)
        self.label(f"耗电 {watts} / 回合    {note}", (390, 437), 17, UI_MUTED, max_width=1140)
        self.draw_building_quantity(name)
        self.interface_button(self.panel_cancel, "取消")
        self.interface_button(self.panel_confirm, "前往地图选址" if name in PLACED_BUILDINGS else "确认", primary=True)
        self.label(self.building_notice, (390, 684), 19, UI_WARNING)

    def draw_building_quantity(self, name):
        local = name in PLACED_BUILDINGS
        quantity = 1 if local and name != "电厂" else int(self.technology_quantity or "1")
        total = [n * quantity for n in BUILDING_COSTS[name]]
        stock = self.match.mineral_totals[PLAYER]
        missing = format_minerals([max(0, n - have) for n, have in zip(total, stock)])
        unit = "每块所需" if local else "合计所需"
        self.label(f"{unit}  {format_minerals(total) or '免费'}", (390, 467), 21, UI_TEXT, max_width=1140)
        if missing:
            self.label("还缺  " + missing, (390, 501), 19, UI_WARNING, max_width=1140)
        hint = "在地图上点选多块己方领地，再确认建造" if local else f"数量  {self.technology_quantity or '1'}    键盘输入数量，默认 1 座"
        if name == "电厂":
            hint = f"每块建造 {self.technology_quantity or 1} 座，键盘输入数量，地图可多选。"
        self.label(hint, (390, 538), 21, UI_ACCENT)

    def draw_building_list(self):
        view = self.building_view
        step = view.h / self.building_rows
        first = math.floor(self.building_scroll)
        last = math.ceil(self.building_scroll) + self.building_rows
        self.label("建筑目录", (90, view.y-50), 25, UI_TEXT, style="bold")
        self.label(f"{first+1}–{last} / {len(BUILDINGS)}    滚轮上下浏览", (222, view.y-47), 19, UI_MUTED)
        steel = self.match.stainless[PLAYER]
        aluminum = self.match.building_count(PLAYER, "合金厂") - steel
        self.interface_button(self.alloy_button, f"铝合金 ×{aluminum}    不锈钢 ×{steel}    点击调整分配", size=18)
        policy = "强制运行（缺料将熔毁）" if self.match.force_run[PLAYER] else "缺料自动停运"
        self.interface_button(self.reactor_button, f"反应堆策略：{policy}    点击切换", size=18)
        clip = self.screen.get_clip()
        self.screen.set_clip(view.clip(clip))
        buttons = self.building_names
        for index in range(first, last):
            name, button = BUILDINGS[index], buttons[index]
            y = button.y - 14
            top = y - round((step - 112) / 2)
            recipe, watts, note = self.building_info(name)
            level = self.match.explosive_level[PLAYER]
            if level >= 2 and name in self.match.boost_enabled[PLAYER]:
                note += "    ·    增产已开，" + boost_text(level)
            self.interface_panel(pygame.Rect(view.x, top, view.w-24, round(step)-8))
            self.interface_button(button, name, size=21)
            self.visible_buttons[-1] = button.clip(view)
            count = self.match.building_count(PLAYER, name)
            self.label(f"{index+1:02d}    已建 {count}", (button.centerx, y+80), 17, UI_MUTED, True)
            # Keep one opaque text strip per building. A partly visible row
            # can reuse it, but must never replace it with a clipped snapshot.
            strip = pygame.Rect(332, y+6, 1460, 92)
            signature = (recipe, watts, note)
            cached = self.building_cards.get(name)
            if cached and cached[0] == signature:
                self.screen.blit(cached[1], strip)
                continue
            pygame.draw.line(self.screen, UI_BORDER, (332, y+14), (332, y+90))
            cost = format_minerals(BUILDING_COSTS[name]) or "免费"
            self.label("建造成本", (360, y+11), 18, UI_MUTED)
            self.label(cost, (472, y+10), 20, UI_TEXT, max_width=1080)
            self.label(f"耗电 {watts} / 回合" if watts else "无需供电", (1590, y+12), 18, UI_WARNING if watts else UI_MUTED)
            label = "建筑用途" if name in ("工厂", "运河", "兵营") else "每座每回合"
            self.label(label, (360, y+41), 18, UI_MUTED)
            self.label(recipe, (472, y+39), 21, UI_ACCENT, max_width=1310)
            self.label("说明", (360, y+72), 17, UI_MUTED)
            self.label(note, (472, y+72), 17, UI_MUTED, max_width=1310)
            if self.screen.get_clip().contains(strip):
                self.building_cards[name] = signature, self.screen.subsurface(strip).copy()
        self.screen.set_clip(clip)
        track = pygame.Rect(view.right-10, view.top, 8, view.h)
        pygame.draw.rect(self.screen, UI_BORDER, track, border_radius=4)
        h = round(view.h * self.building_rows / len(BUILDINGS))
        offset = round((view.h-h) * self.building_scroll / self.building_limit)
        pygame.draw.rect(self.screen, UI_ACCENT, (track.x, track.y+offset, track.w, h), border_radius=4)

    def refresh_building_region(self):
        if self.building_update == "quantity":
            area = pygame.Rect(380, 463, 1160, 112)
            self.screen.fill(UI_PANEL, area)
            self.draw_building_quantity(self.panel_building)
        else:
            area = self.building_view
            area.y -= 56
            area.height += 56
            self.screen.blit(self.technology_background, area, area)
            self.visible_buttons = [r for r in self.visible_buttons if not r.colliderect(area)]
            self.draw_building_list()
            pointer = pygame.mouse.get_pos()
            self.hovered_button = next((r for r in self.visible_buttons if r.collidepoint(pointer)), None)
        self.building_update = None
        self.fps_frames += 1
        self.present_regions([area])

    def faction_name(self, owner):
        if self.spectating:
            return f"电脑 {owner}"
        return self.nickname if owner == PLAYER else f"敌军 {owner - 1}"

    def draw_faction_totals(self):
        self.label("总兵力", (32, 89), 16, UI_MUTED, style="bold")
        self.label("地块 / 人口", (14, 109), 15, UI_MUTED, style="bold")
        land_totals = dict.fromkeys(self.match.reserves, 0)
        population = dict.fromkeys(self.match.reserves, 0)
        troop_totals = self.match.reserves.copy()
        for land in self.match.lands:
            if land.owner:
                land_totals[land.owner] += 1
                population[land.owner] += land.population
                troop_totals[land.owner] += land.troops
        for owner, troops in troop_totals.items():
            name = self.faction_name(owner) + ("（己方）" if owner == PLAYER and not self.spectating else "")
            color = FACTION_COLORS[owner - 1][1]
            x = 112 + (owner - PLAYER) * 208
            self.label(f"{name}  {population_label(troops)}", (x, 89), 18, color, style="bold", max_width=196)
            self.label(f"{land_totals[owner]} 块 · {population_label(population[owner])}", (x, 109), 16, color, max_width=197)

    def terrain_point(self, point):
        x, y = point
        return round(x - self.match.bounds.left), round(y - self.match.bounds.top)

    def minimap_local_point(self, point):
        x, y = self.minimap_point(point)
        return x - self.minimap_rect.left, y - self.minimap_rect.top

    def map_color(self, land, owner, *, mini=False):
        if self.map_mode == "人口":
            return population_color(land.population)
        if mini and owner:
            return FACTION_COLORS[owner - 1][0]
        if self.map_mode == "地形":
            return relief_color(elevation_band(land.elevation), owner)
        return FACTION_COLORS[owner - 1][1] if owner else WHITE

    def refresh_map_surfaces(self):
        match = self.match
        # Wind arrows are overlays on the administrative base.
        style = "行政" if self.map_mode == "盛行风" else self.map_mode
        if style != self.surface_style:
            self.map_bases[self.surface_style] = self.terrain_surface, self.minimap_surface, self.map_owners
            if style in self.map_bases:
                self.terrain_surface, self.minimap_surface, self.map_owners = self.map_bases.pop(style)
            else:
                self.terrain_surface = pygame.Surface(match.bounds.size, depth=self.screen)
                self.minimap_surface = pygame.Surface(self.minimap_rect.size, depth=self.screen)
                self.map_owners = None
            self.surface_style = style
        owners = tuple(land.owner for land in match.lands)
        if self.map_mode == "人口" and getattr(self, "population_round", None) != match.round:
            self.population_round = match.round
            self.map_owners = self.map_cache_key = None
            self.zoom_cache.clear()
        if owners == self.map_owners:
            return
        previous = self.map_owners
        self.map_owners = owners
        if previous is None:
            self.terrain_surface.fill(SEA)
            self.minimap_surface.fill(SEA)
            for a, b in match.crossings:
                start, end = match.lands[a].center, match.lands[b].center
                draw_sea_route(self.terrain_surface, (78, 122, 162),
                               self.terrain_point(start), self.terrain_point(end), 3)
                draw_sea_route(self.minimap_surface, (78, 122, 162),
                               self.minimap_local_point(start), self.minimap_local_point(end), 1, dash=3, gap=2)

        for i, (land, mini_points) in enumerate(zip(match.lands, self.minimap_polygons)):
            if previous is not None and previous[i] == land.owner:
                continue
            owner = land.owner
            color = self.map_color(land, owner, mini=True)
            fill = self.map_color(land, owner)
            pygame.draw.polygon(self.terrain_surface, fill, self.terrain_polygons[i])
            pygame.draw.polygon(self.minimap_surface, color, mini_points)
            pygame.draw.polygon(self.minimap_surface, (113, 136, 156), mini_points, 1)
        for i, points in enumerate(self.terrain_polygons):
            if previous is None or previous[i] != owners[i]:
                pygame.draw.aalines(self.terrain_surface, LAND_BORDER, True, points)

    def draw_magnified_terrain(self, surface, polygons, project, scale):
        lands = self.match.lands
        surface.fill(SEA)
        for a, b in self.match.crossings:
            draw_sea_route(surface, (78, 122, 162), project(lands[a].center), project(lands[b].center),
                           round(3 * scale), dash=round(8 * scale), gap=round(6 * scale))
        for i, points in polygons.items():
            fill = self.map_color(lands[i], lands[i].owner)
            pygame.draw.polygon(surface, fill, points)
        for points in polygons.values():
            pygame.draw.aalines(surface, LAND_BORDER, True, points)

    def update_advances(self):
        now = self.paused_at if self.paused_at is not None else pygame.time.get_ticks()
        duration = 420 / (self.watch_speed if self.spectating else 1)
        self.unclaimed = {}
        for i, (owner, origins, start) in list(self.match.advances.items()):
            if start is None:
                start = now
                self.match.advances[i] = owner, origins, start
            progress = (now - start) / duration
            if progress >= 1:
                del self.match.advances[i]
                continue
            land = self.match.lands[i]
            points = remaining_land(land.polygon, land.center, origins, progress)
            if len(points) >= 3:
                self.unclaimed[i] = owner, points

    def map_render_key(self):
        match = self.match
        lands = match.lands
        camera = self.camera
        # Keep overlays in the cache only while their game state is unchanged.
        state = tuple((land.troops, land.has_mine, land.has_mining_site, land.has_reactor, land.has_water_plant, land.has_canal, land.plants,
                       land.ready if self.joint_mode else 0, land.minerals) for land in lands)
        return (camera.size, match.month if self.map_mode != "行政" else None, self.map_mode, self.placing, self.map_owners, tuple(i for i, l in enumerate(lands) if l.radiation_until > match.round), state, self.selected, frozenset(self.marked), self.started, self.joint_mode, match.side if self.joint_mode else None, self.selected in self.unclaimed)

    def render_overview(self, area, size):
        # Each tile has fixed source and destination edges, also on partial
        # refreshes. Include nearby labels that can cross a tile boundary.
        lands = self.match.lands
        geometry = (tuple(area), size)
        if self.overview_tiles is None or self.overview_tiles[0] != geometry:
            surface = pygame.Surface(size, depth=self.screen)
            tiles = []
            bounds = [land.bounds.inflate(96, 96) for land in lands]
            for y in range(0, area.h, 384):
                for x in range(0, area.w, 384):
                    src = pygame.Rect(area.x+x, area.y+y, min(384, area.w-x), min(384, area.h-y))
                    left, top = round(x*size[0]/area.w), round(y*size[1]/area.h)
                    right = round((x+src.w)*size[0]/area.w)
                    bottom = round((y+src.h)*size[1]/area.h)
                    dst = pygame.Rect(left, top, right-left, bottom-top)
                    if dst.w and dst.h:
                        tiles.append((src, dst, src.collidelistall(bounds)))
            self.overview_tiles = geometry, surface, tiles, {}
        _, surface, tiles, previous = self.overview_tiles
        state = [(l.owner, l.troops, l.has_mine, l.has_mining_site, l.plants,
                  l.has_canal, l.has_reactor, l.has_water_plant, l.minerals,
                  l.radiation_until > self.match.round) for l in lands]
        for src, dst, indices in tiles:
            signature = tuple(state[i] for i in indices)
            if previous.get(dst.topleft) == signature:
                continue
            visible = [(i, lands[i]) for i in indices]
            image = self.render_map_area(src, dst.size, 1, 1, visible=visible, tile=(area, size, dst))
            surface.blit(image, dst)
            previous[dst.topleft] = signature
        return surface

    def draw_map_terrain(self, *, camera_only=False):
        self.unclaimed = {}
        if self.match.advances:
            self.update_advances()
        match = self.match
        lands = match.lands
        camera = self.camera
        sx, sy = MAP_VIEW.w / camera.w, MAP_VIEW.h / camera.h
        # Camera-only frames cannot change land state. The selected boundary
        # can still finish animating and change the cached selection outline.
        key = self.map_cache_key
        if not camera_only or key is None or key[-1] != (self.selected in self.unclaimed):
            key = self.map_render_key()
        elif key[0] != camera.size:
            key = (camera.size, *key[1:])
        if self.map_cache_key != key or not self.cache_area.contains(camera):
            # Allow for rounding when reversing a wheel gesture. Only build
            # the larger pan margin once the camera moves at a fixed scale.
            zooming = self.map_cache_key is not None and self.map_cache_key[0] != camera.size
            if zooming:
                area = camera.inflate(8, 8) if sx >= 1 else camera.copy()
            else:
                area = camera.inflate(camera.w // 2, camera.h // 2)
            area.size = min(area.w, match.bounds.w), min(area.h, match.bounds.h)
            area.clamp_ip(match.bounds)
            size = round(area.w * sx), round(area.h * sy)
            if sx > 1:
                size = (round(area.right * sx) - round(area.left * sx),
                        round(area.bottom * sy) - round(area.top * sy))
            # Reuse only native frames of the same game state. Overview tiles
            # are updated in place and must never be stored as snapshots.
            same_state = self.map_cache_key is not None and key[1:] == self.map_cache_key[1:]
            if not same_state:
                self.zoom_cache.clear()
            saved = self.zoom_cache.pop(camera.size, None)
            if zooming and same_state and self.map_cache_key[0][0] <= MAP_VIEW.w:
                self.zoom_cache[self.map_cache_key[0]] = self.cache_area, self.map_cache
                while sum(frame.get_pitch() * frame.get_height()
                          for _, frame in self.zoom_cache.values()) > ZOOM_CACHE_BYTES:
                    self.zoom_cache.pop(next(iter(self.zoom_cache)))
            if saved and saved[0].contains(camera):
                area, self.map_cache = saved
            elif (sx < 1 and self.map_mode == "行政" and self.selected is None
                  and not self.placing and not self.joint_mode and not self.marked):
                self.map_cache = self.render_overview(area, size)
            else:
                self.map_cache = self.render_map_area(area, size, sx, sy)
            self.cache_area = area
            self.advance_layers = {}
            self.map_cache_key = key
        x = round((camera.x - self.cache_area.x) * sx)
        y = round((camera.y - self.cache_area.y) * sy)
        if sx > 1:
            x = round(camera.x * sx) - round(self.cache_area.x * sx)
            y = round(camera.y * sy) - round(self.cache_area.y * sy)
        # Start each camera frame from opaque terrain. The previous viewport
        # can still contain a tooltip, minimap, or an unfinished capture.
        viewport = pygame.Rect(x, y, MAP_VIEW.w, MAP_VIEW.h)
        if not self.map_cache.get_rect().contains(viewport):
            self.map_screen.fill(SEA)
        self.map_screen.blit(self.map_cache, (0, 0), viewport)

        # Repaint the moving boundary without rebuilding terrain or labels.
        def cache_point(px, py):
            if sx > 1:
                return (round(px * sx) - round(self.cache_area.x * sx),
                        round(py * sy) - round(self.cache_area.y * sy))
            return round((px - self.cache_area.x) * sx), round((py - self.cache_area.y) * sy)

        for i, (owner, points) in self.unclaimed.items():
            land = lands[i]
            if not camera.colliderect(land.bounds):
                continue
            if i not in self.advance_layers:
                bounds = land.bounds.inflate(6, 6)
                rect = pygame.Rect(cache_point(bounds.x, bounds.y),
                                   (round(bounds.w * sx), round(bounds.h * sy))).clip(self.map_cache.get_rect())
                layer = self.map_cache.subsurface(rect).copy()
                layer.set_colorkey(self.map_color(land, land.owner))
                self.advance_layers[i] = rect, layer
            rect, layer = self.advance_layers[i]
            polygon = [(px - x, py - y) for px, py in (cache_point(*p) for p in points)]
            pygame.draw.polygon(self.map_screen, self.map_color(land, owner), polygon)
            self.map_screen.blit(layer, (rect.x - x, rect.y - y))

        if self.map_mode == "人口":
            self.draw_population_labels()

    def render_map_area(self, camera, size_px, sx, sy, *, visible=None, tile=None):
        match = self.match
        lands = match.lands
        magnified = sx > 1
        if visible is None:
            intersects = camera.inflate(14, 12).colliderect
            visible = [(i, land) for i, land in enumerate(lands) if intersects(land.bounds)]
        surface = pygame.Surface(size_px if magnified else camera.size, depth=self.screen)
        if not magnified:
            sx = sy = 1

        # Anchor rounding to the world, independent of the cached pan margin.
        origin_x, origin_y = round(camera.left * sx), round(camera.top * sy)

        def project(point):
            x, y = point
            return round(x * sx) - origin_x, round(y * sy) - origin_y

        polygons = {}
        if magnified:
            # Neighbours share most vertices. Project each shared point only once.
            vertex = lru_cache(maxsize=None)(project)
            polygons = {i: tuple(map(vertex, land.polygon)) for i, land in visible}
            self.draw_magnified_terrain(surface, polygons, project, sx)
        else:
            area = camera.move(-match.bounds.left, -match.bounds.top)
            surface.blit(self.terrain_surface, (0, 0), area)

        if self.map_mode == "盛行风":
            # World-anchored arrows move with the sea when the camera pans.
            spacing = max(36, round(150 / sx))
            for y in range(camera.top // spacing * spacing, camera.bottom + spacing, spacing):
                wind = match.wind_at(y)
                for x in range(camera.left // spacing * spacing, camera.right + spacing, spacing):
                    px, py = project((x, y))
                    if (18 <= px < surface.get_width() - 18 and 12 <= py < surface.get_height() - 12
                            and all(surface.get_at((px + dx, py + dy))[:3] == SEA
                                    for dx, dy in ((0, 0), (-16, -9), (16, 9), (16, -9), (-16, 9)))):
                        draw_wind_arrow(surface, (px, py), wind, 30, (106, 154, 177))

        highlights = {}
        if self.selected is not None and self.selected not in self.unclaimed:
            land = lands[self.selected]
            points = polygons.get(self.selected) or tuple(map(project, land.polygon))
            pygame.draw.polygon(surface, (255, 226, 153), points)
            highlights[self.selected] = BLUE
            if self.started:
                for neighbor in land.neighbors:
                    highlights[neighbor] = (44, 128, 92)
        if self.joint_mode:
            for i, land in visible:
                eligible = (len(self.marked) >= 2 and self.marked <= land.neighbors
                            if self.marked else len(match.attack_sources(i)) >= 2)
                if land.owner not in (0, PLAYER) and eligible:
                    highlights.setdefault(i, (178, 104, 24))
        if self.placing == "电厂":
            for i, land in visible:
                if land.owner == PLAYER and i in match.rivers:
                    highlights[i] = (0, 168, 180)
        if self.placing in ("水厂", "运河"):
            for i, land in visible:
                if land.owner == PLAYER and not match.site_error(PLAYER, i, self.placing):
                    highlights[i] = (0, 150, 122)
        for i in self.marked:
            highlights[i] = BLUE
        for i, color in highlights.items():
            points = polygons.get(i) or tuple(map(project, lands[i].polygon))
            pygame.draw.polygon(surface, color, points, round(3 * sx))

        if self.map_mode == "人口":
            # Leave the base free of digits and icons, including during wheel previews.
            return surface if surface.get_size() == size_px else pygame.transform.smoothscale(surface, size_px)
        if self.map_mode == "地形":
            draw_rivers(surface, match.rivers, project, match.month, sx)
        watch = self.spectating and self.map_mode == "地形"
        if (watch or self.map_mode == "行政") and not magnified:
            # Downsample terrain only. Use one projection across tile seams.
            if surface.get_size() != size_px:
                surface = pygame.transform.smoothscale(surface, size_px)
            world, pixels, dest = tile or (camera, size_px, surface.get_rect())
            sx, sy = pixels[0] / world.w, pixels[1] / world.h

            def project(point):
                return (round((point[0] - world.x) * sx) - dest.x,
                        round((point[1] - world.y) * sy) - dest.y)

        admin = self.map_mode == "行政"
        symbol_scale = min(sx, sy)
        for i, land in visible:
            layout = map_label_box(land.polygon, land.center)
            if not layout:
                continue
            x, y, side = layout
            cx, cy = project((x, y))
            if admin and not land.owner and land.radiation_until <= match.round and not (
                    land.has_mine or land.has_mining_site or land.has_reactor or land.has_water_plant
                    or land.has_canal or land.plants):
                # Neutral land has only mineral symbols. Use the compact cached
                # cluster directly instead of allocating a second padded image.
                side_px = int(side * symbol_scale)
                if land.minerals and side_px >= 3:
                    cluster = admin_minerals(tuple(land.minerals), side_px, side_px)
                    if cluster is not None:
                        surface.blit(cluster, cluster.get_rect(center=(cx, cy)))
                continue
            scale = side * symbol_scale / 38
            sites = [name for name, flag in SITE_FLAGS.items() if getattr(land, flag)]
            if land.plants:
                sites.append("电厂")
            if self.map_mode == "行政":
                side_px = int(side * min(sx, sy))
                if side_px >= 3:
                    label = self.admin_label(side_px, land.owner, land.troops if land.owner else 0,
                                             tuple(land.minerals), tuple(sites),
                                             land.radiation_until > match.round)
                    surface.blit(label, label.get_rect(center=(cx, cy)))
                continue
            if watch:
                self.draw_watch_land(surface, land, cx, cy, max(1, round(side * min(sx, sy))), sites)
                continue
            # Divide the inscribed box into disjoint rows in screen pixels.
            top = cy - round(19 * scale)
            bottom = cy + round(19 * scale)
            middle_top = top + round(14 * scale) if land.owner else top
            middle_bottom = bottom - round(11 * scale) if sites else bottom
            middle = (middle_top + middle_bottom) // 2
            height = max(1, middle_bottom - middle_top - 1)
            radioactive = land.radiation_until > match.round
            if self.map_mode == "盛行风":
                draw_wind_arrow(surface, (cx, middle), match.wind_at(land.center[1]),
                                max(1, min(20 * scale, height - 1)), (27, 86, 105))
            if radioactive:
                pygame.draw.rect(surface, RED, (cx - round(19 * scale), top,
                                 round(38 * scale), bottom - top), max(1, round(scale)))
            if land.owner:
                color = FACTION_COLORS[land.owner - 1][0]
                self.draw_troop_count(surface, land.troops, (cx, top + round(6 * scale)), color, scale)
            if sites:
                draw_site_row(surface, sites, (cx, bottom - round(5 * scale)), scale)
        if surface.get_size() != size_px:
            return pygame.transform.smoothscale(surface, size_px)
        return surface

    def _admin_label(self, side, owner, troops, minerals, sites, radioactive):
        image = pygame.Surface((side, side), pygame.SRCALPHA)
        box = image.get_rect()
        if radioactive:
            stroke = max(1, side // 38)
            pygame.draw.rect(image, RED, box, stroke)
            box = box.inflate(-2 * (stroke + 1), -2 * (stroke + 1))
        if box.w < 3:
            return image

        # Reserve separate pixel rows before drawing. Keep tiny text off the map.
        top, bottom = box.top, box.bottom
        if owner and box.w >= 12 and (not (sites and minerals) or box.w >= 14):
            height = max(6, box.h // 3)
            color = FACTION_COLORS[owner - 1][0]
            number = str(troops)
            if len(number) * 4 > box.w and troops >= 1000:
                for unit, suffix in ((10**9, "B"), (10**6, "M"), (1000, "K")):
                    if troops >= unit:
                        number = f"{troops / unit:.0f}{suffix}"
                        break
            glyph = render_text(self.font(max(9, round(height * 1.3)), "number"), number, color)
            ink = glyph.get_bounding_rect()
            if ink:
                glyph = glyph.subsurface(ink)
                size = min(ink.w, box.w), min(ink.h, height)
                if size != ink.size:
                    glyph = pygame.transform.smoothscale(glyph, size)
                image.blit(glyph, glyph.get_rect(center=(box.centerx, top + height // 2)))
            top += height + 1
        if sites and bottom - top >= 3:
            pitch = min(box.w // len(sites), max(3, box.h // 3), bottom - top)
            if pitch >= 3:
                left = box.centerx - pitch * len(sites) // 2
                for index, site in enumerate(sites):
                    cell = image.subsurface((left + index * pitch, bottom - pitch, pitch, pitch))
                    draw_site_row(cell, [site], (pitch // 2, pitch // 2), (pitch - 2) / 10)
                bottom -= pitch + 1
        if minerals and bottom - top >= 2:
            cluster = admin_minerals(minerals, box.w, bottom - top)
            if cluster is not None:
                image.blit(cluster, cluster.get_rect(center=(box.centerx, (top + bottom) // 2)),
                           special_flags=pygame.BLEND_PREMULTIPLIED)
        return image

    def draw_watch_land(self, surface, land, cx, cy, side, sites):
        box = pygame.Rect(0, 0, side, side)
        box.center = cx, cy
        top, bottom = box.top, box.bottom
        if land.owner:
            color = FACTION_COLORS[land.owner - 1][0]
            height = min(side // 2, max(8, round(side * .28)))
            badge = pygame.Rect(box.left, top, height, height)
            if side < 36 and not sites:
                badge.centerx = cx
            pygame.draw.rect(surface, color, badge, border_radius=max(1, height // 4))
            digit = render_text(self.font(max(7, height), "number"), str(land.owner), WHITE)
            ink = digit.get_bounding_rect()
            surface.blit(digit, (badge.centerx - ink.w // 2, badge.centery - ink.h // 2), ink)
            if side >= 36:
                self.draw_troop_count(surface, land.troops, (cx + height // 2, badge.centery),
                                      color, (side - height - 2) / 34)
            elif sites:
                draw_site_row(surface, sites, ((badge.right + box.right) // 2, badge.centery),
                              min(height / 10, (side - height - 1) / 36))
                sites = []
        if sites:
            scale = side / 40
            draw_site_row(surface, sites, (cx, bottom - round(5 * scale)), scale)
        if land.radiation_until > self.match.round:
            pygame.draw.rect(surface, RED, box, max(1, side // 38))

    def draw_population_labels(self):
        camera = self.camera
        sx, sy = MAP_VIEW.w / camera.w, MAP_VIEW.h / camera.h
        # Adjacent centers are roughly one tile apart. Reserve space for borders.
        width = round((TILE_WIDTH - 9) * sx)
        size = max(10, min(26, round(12 * sx)))
        labels = []
        for i, land in enumerate(self.match.lands):
            if not camera.collidepoint(land.center):
                continue
            x, y = land.center
            center = round((x - camera.x) * sx), round((y - camera.y) * sy)
            selected = i == self.selected and i not in self.unclaimed
            color = WHITE if land.population >= 2000000 and not selected else BLACK
            image = population_digits(self.font(size, "number"), land.population, color, width)
            labels.append((image, image.get_rect(center=center)))
        self.map_screen.blits(labels, doreturn=False)

    def minimap_viewport(self):
        left, top = self.minimap_point(self.camera.topleft)
        right, bottom = self.minimap_point(self.camera.bottomright)
        return pygame.Rect(left, top, right - left, bottom - top)

    def draw_minimap(self):
        rect = self.minimap_rect
        self.interface_panel(rect.inflate(10, 10), fill=UI_FIELD, border=UI_ACCENT)
        # The terrain and wind overlays are static during camera motion.
        overlay = self.map_mode in ("地形", "盛行风")
        cacheable = overlay and not self.unclaimed
        key = (self.map_mode, self.match.month, self.map_owners)
        if cacheable and self.minimap_overlay is not None and self.minimap_overlay[0] == key:
            self.screen.blit(self.minimap_overlay[1], rect)
            pygame.draw.rect(self.screen, VIEWPORT_PURPLE, self.minimap_viewport(), 3)
            return
        self.screen.blit(self.minimap_surface, rect)
        for i, (owner, points) in self.unclaimed.items():
            color = self.map_color(self.match.lands[i], owner, mini=True)
            pygame.draw.polygon(self.screen, color, tuple(map(self.minimap_point, points)))
            pygame.draw.polygon(self.screen, (113, 136, 156), self.minimap_outlines[i], 1)
        if self.map_mode == "盛行风":
            for y in range(rect.top + 10, rect.bottom, 20):
                world_y = self.match.bounds.top + (y - rect.top) / self.minimap_scale
                wind = self.match.wind_at(world_y)
                for x in range(rect.left + 18, rect.right - 8, 40):
                    draw_wind_arrow(self.screen, (x, y), wind, 12, (27, 86, 105))
        if self.map_mode == "地形":
            draw_rivers(self.screen, self.match.rivers, self.minimap_point, self.match.month,
                        self.minimap_scale, overview=True)
        if cacheable:
            self.minimap_overlay = key, self.screen.subsurface(rect).copy()
        pygame.draw.rect(self.screen, VIEWPORT_PURPLE, self.minimap_viewport(), 3)

    def draw_land_info(self, index):
        land = self.match.lands[index]
        owner = land.owner
        affiliation = "中立" if not owner else self.faction_name(owner) if self.spectating or owner != PLAYER else "己方"
        mode = self.map_mode
        details = [f"归属  {affiliation}"]
        if self.spectating and mode != "行政":
            if mode != "地形":
                details.append("矿物  " + ("、".join(MINERALS[m] for m in land.minerals) or "无"))
            details.extend(("建筑  " + self.land_building_summary(index), f"驻军  {land.troops:,}"))
        if mode == "行政":
            details.extend((f"领地编号  {index + 1}", f"驻军  {land.troops:,}",
                            f"建筑  {self.land_building_summary(index)}"))
            if not land.minerals:
                details.append("矿物  此地无矿物")
            for mineral in land.minerals:
                faction = owner or self.match.side
                uses = mineral_uses(mineral, self.match.smelting_bonus(faction),
                                    self.match.gas_level[faction], self.match.alloy_level[faction])
                main_uses = []
                for use in uses:
                    building = next((name for name in BUILDINGS if name in use), None)
                    if building and building not in main_uses:
                        main_uses.append(building)
                details.append(f"{MINERALS[mineral]}  主要用于：{'、'.join(main_uses[:3]) or '采集储备'}")
        elif mode == "地形":
            river = self.match.rivers.get(index)
            details.extend((f"海拔  {land.elevation} 米", f"地形  {elevation_band(land.elevation)}"))
            if river:
                details.append(river.description(self.match.month))
        elif mode == "盛行风":
            wind = self.match.wind_at(land.center[1])
            latitude = self.match.latitude(land.center[1])
            details.extend((f"纬度  {'北纬' if latitude >= 0 else '南纬'} {abs(latitude):.1f}°",
                            f"风带  {wind.belt}", f"风向  {wind.direction}"))
        else:
            change = land.births - land.deaths + land.migration
            details.extend((f"常住人口  {land.population:,} 人", f"上月变化  {change:+,} 人",
                            f"人口上限  {land.population_limit:,} 人", f"服役适龄  {land.service_age:,} 人"))
        # Grow width to the available space, then wrap lines and size the card.
        font_size = 15
        font = self.font(font_size, "regular")
        screen_limit = WIDTH - 24
        widths = [font.size(detail)[0] for detail in details]
        panel_width = min(screen_limit, max(370, max(widths) + 36))
        inner_width = panel_width - 32
        wrapped = []
        for detail, width in zip(details, widths):
            if width <= inner_width:
                wrapped.append(detail)
                continue
            line = ""
            for char in detail:
                if line and font.size(line + char)[0] > inner_width:
                    wrapped.append(line)
                    line = ""
                line += char
            wrapped.append(line)
        line_height = max(22, max(font.size(line)[1] for line in wrapped) + 2)
        max_height = MAP_VIEW.h - 16
        panel_height = min(max_height, 54 + line_height * len(wrapped))
        sx = MAP_VIEW.w / self.camera.w
        sy = MAP_VIEW.h / self.camera.h
        x = round((land.center[0] - self.camera.left) * sx)
        y = round((land.center[1] - self.camera.top) * sy) + MAP_VIEW.top
        panel = pygame.Rect(x + 32, y - panel_height // 2, panel_width, panel_height)
        if panel.right > WIDTH - 8 and x >= panel_width + 40:
            panel.right = x - 32
        panel.clamp_ip(pygame.Rect(8, MAP_VIEW.top + 8, WIDTH - 16, MAP_VIEW.h - 16))
        if mode != "行政":
            self.hover_backing = panel, self.screen.subsurface(panel).copy()
        # Map symbols must never show through the detail text.
        pygame.draw.rect(self.screen, UI_PANEL, panel, border_radius=10)
        pygame.draw.rect(self.screen, UI_BORDER, panel, width=1, border_radius=10)
        self.screen.fill(UI_ACCENT, (panel.x + 16, panel.y, 58, 3))
        self.label({"行政": "行政详解", "地形": "地形详解", "盛行风": "风况详解", "人口": "人口详解"}[mode],
                   (panel.x + 16, panel.y + 10), 20, UI_ACCENT, style="bold", max_width=inner_width)
        clip = self.screen.get_clip()
        self.screen.set_clip(panel.inflate(-12, -12))
        for row, detail in enumerate(wrapped):
            text_y = panel.y + 43 + row * line_height
            if text_y + line_height <= panel.bottom - 6:
                self.label(detail, (panel.x + 16, text_y), font_size, UI_TEXT, max_width=inner_width)
        self.screen.set_clip(clip)

    def land_building_summary(self, index):
        land = self.match.lands[index]
        buildings = [name for name, flag in SITE_FLAGS.items() if getattr(land, flag)]
        if land.plants:
            buildings.append(f"电厂×{land.plants}")
        return "、".join(buildings) or "无"

    climate_button = pygame.Rect(615, 14, 148, 40)
    climate_months = tuple(pygame.Rect(58 + i * 112, 144, 100, 44) for i in range(12))
    climate_today = pygame.Rect(1430, 144, 170, 44)

    def open_climate(self):
        self.climate_open = True
        self.minimap_drag = None
        self.climate_month = self.match.month
        self.climate_index = self.selected
        if self.climate_index is None:
            self.climate_index = next((i for i, land in enumerate(self.match.lands)
                                       if land.owner == self.match.side), None)
        if self.climate_index is None:
            data = self.match.climate_normals()
            self.climate_index = max(range(len(data)), key=lambda i: data[i][self.climate_month-1].rain)
        self.scene_dirty = True

    def climate_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.climate_open = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.technology_back_button.collidepoint(event.pos):
                self.climate_open = False
            elif self.climate_today.collidepoint(event.pos):
                self.climate_month = self.match.month
            else:
                for month, rect in enumerate(self.climate_months, 1):
                    if rect.collidepoint(event.pos):
                        self.climate_month = month
                        break
                else:
                    for i, poly in enumerate(self.climate_shapes):
                        if contains(poly, event.pos):
                            self.climate_index = i
                            break
        elif event.type not in (pygame.WINDOWEXPOSED, pygame.WINDOWRESTORED, pygame.WINDOWSHOWN):
            return
        self.scene_dirty = True

    def draw_climate(self):
        self.screen.blit(self.technology_background, (0, 0))
        m = self.match
        month = self.climate_month
        data = m.climate_normals()
        self.label("季风与降水", (56, 42), 48, UI_TEXT, style="bold")
        self.label(f"游戏时间  {m.date_label}     /     正在查看 {month} 月模拟气候",
                   (390, 66), 23, UI_ACCENT)
        self.interface_button(self.technology_back_button, "‹  返回地图")
        for n, rect in enumerate(self.climate_months, 1):
            self.interface_button(rect, f"{n} 月", primary=n == month)
        self.interface_button(self.climate_today, "回到当月")
        # Only the outline and detail panel change when selecting another land.
        field = pygame.Rect(56, 216, 1340, 690)
        layer = self.climate_layers.pop(month, None)
        if layer is None:
            self.interface_panel(field, fill=(30, 56, 77))
            for poly, record in zip(self.climate_shapes, data):
                pygame.draw.polygon(self.screen, rain_color(record[month-1].rain), poly)
                pygame.draw.lines(self.screen, (95, 129, 139), True, poly)
            draw_rivers(self.screen, m.rivers, self.climate_project, month, .53)
            for point, record in zip(self.climate_centers, data):
                entry = record[month-1]
                draw_wind_arrow(self.screen, point, entry.wind, 10, WHITE if entry.rain >= 150 else (29, 67, 78))
            if len(self.climate_layers) >= 3:
                layer = self.climate_layers.pop(next(iter(self.climate_layers)))
                layer.blit(self.screen, (0, 0), field)
            else:
                layer = self.screen.subsurface(field).copy()
        else:
            self.screen.blit(layer, field)
        self.climate_layers[month] = layer
        idx = self.climate_index
        pygame.draw.polygon(self.screen, (255, 94, 62), self.climate_shapes[idx], 3)
        self.label("月降水量（毫米）", (60, 939), 21, UI_TEXT, style="bold")
        for i, (value, color) in enumerate(RAIN_BANDS):
            x = 270 + i * 156
            pygame.draw.rect(self.screen, color, (x, 945, 52, 17), border_radius=3)
            self.label(f"{value}+", (x + 62, 939), 20, UI_TEXT)
        self.label("蓝线表示河流，线宽随来水量变化。箭头表示风吹去的方向，空心圆表示弱风。点击领地查看全年数据。",
                   (60, 999), 20, UI_MUTED)
        self.interface_panel(pygame.Rect(1426, 216, 437, 802))
        series = data[idx]
        entry = series[month-1]
        land = m.lands[idx]
        lat = m.latitude(land.center[1])
        self.label(f"领地 {idx+1}   ·   {'北纬' if lat >= 0 else '南纬'} {abs(lat):.1f}°",
                   (1454, 245), 25, UI_TEXT, style="bold")
        self.label(f"海拔 {land.elevation} 米   /   {entry.slope}", (1454, 295), 20, UI_MUTED)
        self.label(f"{month} 月降水量", (1454, 365), 21, UI_MUTED)
        self.label(f"{entry.rain} 毫米", (1454, 397), 44, UI_ACCENT, style="bold")
        self.label(f"{entry.wind.belt}  ·  {entry.wind.direction}", (1454, 482), 23, UI_TEXT)
        draw_wind_arrow(self.screen, (1810, 498), entry.wind, 33, UI_ACCENT)
        if idx in m.rivers:
            self.label(m.rivers[idx].description(month), (1454, 529), 19, UI_ACCENT)
        self.label("全年降水分布", (1454, 578), 23, UI_TEXT, style="bold")
        peak = max(series, key=lambda item: item.rain)
        for n, item in enumerate(series):
            x = 1456 + n * 32
            h = max(1, round(165 * item.rain / max(1, peak.rain)))
            rect = pygame.Rect(x, 810-h, 23, h)
            pygame.draw.rect(self.screen, rain_color(item.rain), rect)
            if n+1 == month:
                pygame.draw.rect(self.screen, WHITE, rect.inflate(4, 4), 2)
            self.label(str(n+1), (x+11, 832), 16, UI_TEXT, True)
        self.label(f"年降水量   {sum(item.rain for item in series)} 毫米", (1454, 883), 22, UI_TEXT)
        self.label(f"最湿月   {series.index(peak)+1} 月   ·   {peak.rain} 毫米", (1454, 935), 20, UI_MUTED)

    map_modes = {name: pygame.Rect(167 + i * 112, 14, 104, 40)
                 for i, name in enumerate(("行政", "地形", "盛行风", "人口"))}

    def draw_map_header(self):
        self.screen.fill(UI_FIELD, (0, 0, WIDTH, MAP_VIEW.top))
        self.screen.fill(UI_PANEL, (0, 86, WIDTH, 46))
        self.screen.fill(UI_ACCENT, (0, 130, WIDTH, 2))
        for i, h in enumerate((12, 23, 32)):
            self.screen.fill(UI_ACCENT, (20 + i * 7, 49 - h, 4, h))
        self.label("观战" if self.spectating else "世界地图", (50, 18), 24, UI_TEXT, style="bold")
        tabs = [*self.map_modes.items(), ("季风与降水", self.climate_button)]
        for n, (title, rect) in enumerate(tabs, 1):
            self.visible_buttons.append(rect)
            active = self.map_mode == title
            color = UI_ACCENT if active else UI_BORDER
            fill = (23, 62, 76) if active or rect.collidepoint(pygame.mouse.get_pos()) else UI_PANEL
            pygame.draw.rect(self.screen, fill, rect, border_radius=5)
            pygame.draw.rect(self.screen, color, rect, 1, border_radius=5)
            self.label(str(n), (rect.x + 16, rect.centery), 16, UI_ACCENT, True, style="number")
            self.label(title, (rect.centerx + 10, rect.centery), 18, UI_TEXT, True, style="bold")
            if active:
                self.screen.fill(UI_ACCENT, (rect.x + 15, rect.bottom - 3, rect.w - 30, 3))
        if self.map_mode == "地形":
            self.label("海拔（米）", (790, 23), 16, UI_MUTED)
            for i, (level, color) in enumerate(ELEVATION_BANDS):
                x = 880 + i * 62
                self.screen.fill(color, (x, 17, 59, 8))
                self.label(str(level) + ("+" if i == 5 else ""), (x, 30), 15, UI_TEXT, style="number")
        self.label("右键 / WASD 平移    滚轮缩放    F1 快捷键", (1280, 25), 17, UI_MUTED)
        self.draw_zoom_level()

    def draw_zoom_level(self):
        self.zoom_badge_width = self.camera.w
        area = pygame.Rect(1642, 20, 112, 36)
        self.interface_panel(area)
        self.label(f"{MAP_VIEW.w / self.camera.w:.0%}", area.center, 20, UI_ACCENT, True, style="number")

    def draw_map(self):
        self.draw_map_header()
        match = self.match
        lands = match.lands
        self.refresh_map_surfaces()
        self.draw_map_terrain()
        self.draw_minimap()
        if self.hover_land is not None and self.minimap_drag is None and self.map_drag is None and self.paused_at is None:
            self.draw_land_info(self.hover_land)

        if self.started:
            side = self.faction_name(match.side)
            self.label(f"{match.date_label} · 第 {match.round} 回合 · {side}行动", (24, 59), 18, UI_ACCENT, max_width=398)
            self.draw_faction_totals()
        else:
            self.label("选择一块土地作为起点", (24, 59), 18, UI_ACCENT)
        hints = {"行政": "颜色表示阵营归属    悬停查看兵力、建筑和矿物",
                 "地形": "底色表示海拔与阵营    蓝线表示河流    悬停查看地形详情",
                 "盛行风": "箭头表示风向    悬停查看风带与风力",
                 "人口": "数字表示常住人口（人）    颜色越深人口越多"}
        self.label(hints[self.map_mode], (445, 60), 16, UI_MUTED)
        self.screen.fill(UI_FIELD, (0, MAP_VIEW.bottom, WIDTH, HEIGHT - MAP_VIEW.bottom))
        self.screen.fill(UI_ACCENT, (0, MAP_VIEW.bottom, WIDTH, 2))
        if not self.started:
            self.label("选择起点后按 Enter 确认", (24, 97), 17, UI_MUTED)
        if self.placing:
            self.button(self.technology_button, "取消选址", False)
            count = len(self.marked) * self.per_site
            cost = format_minerals([n * count for n in BUILDING_COSTS[self.placing]]) or "免费"
            self.label(f"{self.placing} × {count}  合计 {cost}", (165, 1031), 21, UI_ACCENT, max_width=650)
            self.label(self.notice, (830, 1031), 20, UI_TEXT, max_width=765)
            self.button(self.confirm_button, "确认建造")
            return
        if self.spectating:
            self.button(self.technology_button, f"{self.watch_speed}× 倍速", False)
            self.button(self.end_match_button, "退出观战", False)
            self.button(self.watch_stats_button, "战况")
            self.label(self.notice, (278, 1031), 21, UI_TEXT)
            return
        self.button(self.technology_button, "科技", False)
        self.button(self.end_match_button, "保存并返回" if self.started else "返回菜单", False)
        self.label(self.notice, (278, 1031), 21, UI_TEXT, max_width=904)
        if self.started and match.side == PLAYER:
            self.button(self.cancel_button, "结束回合")
            self.button(self.joint_button, "取消合攻" if self.joint_mode else "合攻", False)
            if self.selected is not None and lands[self.selected].ready:
                self.button(self.split_button, "取消分兵" if self.split_target == -1 else "分兵", False)
        elif not self.started and self.selected is not None:
            self.button(self.confirm_button, "确定")
            self.button(self.cancel_button, "取消", False)

        if self.split_target is not None and self.split_target >= 0:
            self.draw_split()

    def draw_split(self):
        self.visible_buttons.clear()
        # Keep the map and its mineral colors untouched outside the dialog.
        dialog = pygame.Rect(665, 390, 590, 310)
        pygame.draw.rect(self.screen, WHITE, dialog, border_radius=14)
        pygame.draw.rect(self.screen, BLUE, dialog, 3, border_radius=14)
        source = self.match.lands[self.selected]
        target = self.match.lands[self.split_target]
        self.label("向相邻领地分兵", (700, 425), 34, style="bold")
        detail = f"可派 1–{source.ready} 人"
        if target.owner not in (0, PLAYER):
            detail += f" · 敌方守军 {target.troops} 人"
        self.label(detail, (700, 484))
        self.draw_split_amount()
        self.button(self.send_button, "确定派兵")
        self.button(self.back_button, "取消", False)
        self.label(self.notice, (700, 670), 17)

    def draw_split_amount(self):
        self.screen.fill(WHITE, self.amount_box)
        pygame.draw.rect(self.screen, BLUE, self.amount_box, 2, border_radius=8)
        if self.split_amount:
            self.label(f"{self.split_amount}", (717, 537), 32, style="number")
        else:
            self.label("输入派兵人数", (717, 543), 25, (89, 105, 126))

    def close_split(self):
        self.split_target = None
        self.split_amount = ""
        pygame.key.stop_text_input()

    def confirm_split(self):
        if not self.split_amount:
            self.notice = "请输入派兵人数。"
            return
        error = self.match.move(self.selected, self.split_target, int(self.split_amount))
        if error:
            self.notice = error
            return
        remaining = self.match.lands[self.selected].ready
        self.close_split()
        if remaining:
            self.split_target = -1
            self.notice = f"剩余 {remaining} 人 可移动。点击另一块相邻领地继续分兵。"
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
        if not self.spectating:
            for name, rect in self.difficulty_buttons.items():
                if rect.collidepoint(position):
                    self.difficulty = name
                    self.scene_dirty = True
                    return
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
            self.transition_image = self.display.copy()
            self.scene_dirty = True
        elif self.quit_button.collidepoint(position):
            self.running = False

    def prepare_match(self, restored=None):
        self.climate_open = False
        self.map_mode = "行政"
        self.reset_tree()
        self.hover_land = None
        self.minimap_overlay = None
        self.match = restored if restored is not None else Match(self.enemy_count)
        yield 25, "绘制大陆边界"
        self.zoom_step = 0
        self.camera.size = MAP_VIEW.size
        self.camera.topleft = self.match.bounds.topleft
        self.minimap_drag = None
        self.minimap_rect, self.minimap_scale, self.minimap_point = fit_map(self.match.bounds, MINIMAP_AREA)
        self.minimap_outlines = [tuple(map(self.minimap_point, land.polygon)) for land in self.match.lands]
        self.minimap_polygons = [tuple((x-self.minimap_rect.x, y-self.minimap_rect.y) for x, y in outline)
                                 for outline in self.minimap_outlines]
        self.terrain_polygons = [tuple(map(self.terrain_point, land.polygon)) for land in self.match.lands]
        self.minimap_surface = pygame.Surface(self.minimap_rect.size, depth=self.screen)
        self.terrain_surface = pygame.Surface(self.match.bounds.size, depth=self.screen)
        self.surface_style = "行政"
        self.map_bases = {}
        self.map_owners = None
        self.map_cache_key = None
        self.zoom_cache = {}
        self.overview_tiles = None
        yield 45, "分配阵营与起点" if self.spectating else "准备起点选择"
        self.research_branch = "采矿场"
        self.technology_section = "矿物与建筑"
        self.building_scroll = 0.0
        self.started = False
        self.selected = None
        self.marked.clear()
        self.joint_mode = False
        if self.spectating:
            self.watch_speed = 1
            self.watch_owner = PLAYER
            home = self.match.start()
            self.started = True
            self.camera.center = self.match.lands[home].center
            self.camera.clamp_ip(self.match.bounds)
            self.zoom_map(MAP_VIEW.center, MIN_ZOOM_STEP)
            self.notice = "观战中 · 点击倍速切换速度，按 Esc 暂停。"
        else:
            self.notice = ("点击任一块土地，再确认。" if self.difficulty == "困难" else
                           f"{self.difficulty}模式 · 选择起点后将获得所在大陆，建筑集中在起点。")
        self.scene_dirty = True
        yield 55, "布置矿物标记"
        lands = self.match.lands
        for offset in range(0, len(lands), 50):
            for land in lands[offset:offset + 50]:
                map_label_box(land.polygon, land.center)
            yield 55 + 30 * min(offset + 50, len(lands)) // len(lands), "布置矿物标记"
        _, _, project = fit_map(self.match.bounds, pygame.Rect(70, 226, 1310, 660))
        self.climate_layers = {}
        self.climate_project = project
        self.climate_shapes = [tuple(map(project, land.polygon)) for land in self.match.lands]
        self.climate_centers = [project(land.center) for land in self.match.lands]
        yield 86, "准备气候地图"
        for percent, mode in ((88, "地形"), (91, "人口"), (94, "行政")):
            self.map_mode = mode
            self.refresh_map_surfaces()
            yield percent, "绘制" + mode + "地图"
        # Warm the stock table and recipe text on the offscreen loading frame.
        self.draw_technology()
        self.visible_buttons.clear()
        yield 97, "准备科技界面"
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
            self.transition_image = self.loading_map = None
            if self.spectating:
                self.enemy_at = now + 450
        self.scene_dirty = True

    def draw_loading(self, now):
        elapsed = now - self.loading_start
        if self.loading_progress == 100 and now >= self.fade_start:
            if self.transition_image is None:
                self.transition_image = self.display.copy()
            if self.loading_map is None:
                self.draw_map()
                self.loading_map = self.screen.copy()
            else:
                self.screen.blit(self.loading_map, (0, 0))
            t = min(1, (now - self.fade_start) / 300)
            alpha = round(255 * (1 - t * t * (3 - 2 * t)))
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
            t = elapsed / 160
            self.transition_image.set_alpha(round(255 * (1 - t * t * (3 - 2 * t))))
            self.screen.blit(self.transition_image, (0, 0))
        else:
            self.transition_image = self.loading_map = None

    def return_to_menu(self, result=""):
        if not result and not self.save_progress():
            if self.paused_at is not None:
                self.toggle_pause()
            self.scene_dirty = True
            return
        self.climate_open = False
        self.climate_layers = {}
        self.climate_shapes = self.climate_centers = ()
        self.map_drag = None
        self.loading = self.transition_image = self.loading_map = None
        self.hover_land = self.hover_backing = self.zoom_deadline = None
        self.hover_dirty = self.camera_dirty = self.zoom_changed = False
        self.advance_layers = {}
        self.unclaimed = {}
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
        self.map_bases = {}
        self.terrain_polygons = ()
        self.map_cache = None
        self.map_cache_key = None
        self.zoom_cache = {}
        self.overview_tiles = None
        self.minimap_surface = None
        self.minimap_overlay = None
        self.minimap_outlines = self.minimap_polygons = ()
        self.map_owners = None
        self.hovered_button = None
        self.scene_dirty = True

    def finish_if_won(self):
        winner = self.match.winner()
        if winner:
            name = self.faction_name(winner)
            if not self.spectating:
                try:
                    self.save_path.unlink(missing_ok=True)
                except OSError as error:
                    print("无法清理已结束的存档", error)
            self.return_to_menu(f"{name}获胜！")
        return winner

    def set_camera(self, position):
        previous = self.camera.topleft
        self.camera.topleft = position
        self.camera.clamp_ip(self.match.bounds)
        if self.camera.topleft != previous:
            self.camera_dirty = True
            # A reveal captured at another position would leave a second coastline.
            if self.fade_from is not None and self.shown_view and self.shown_view[0] == "map":
                self.fade_from = self.fade_start_ms = self.fade_at = None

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
        self.camera_dirty = True
        self.zoom_changed = self.loading is None
        # Only the population cache is free of text and symbols. Other modes
        # must rasterize their overlays at the new scale on every wheel frame.
        self.zoom_deadline = (pygame.time.get_ticks() + 50
                              if self.zoom_changed and self.map_mode == "人口" else None)

    def preview_zoom(self):
        if (self.map_mode != "人口" or self.map_cache_key is None
                or self.map_cache_key[2] != self.map_mode
                or not self.cache_area.contains(self.camera) or self.match.advances):
            return False
        sx = self.map_cache.get_width() / self.cache_area.w
        sy = self.map_cache.get_height() / self.cache_area.h
        region = pygame.Rect(round((self.camera.x - self.cache_area.x) * sx),
                             round((self.camera.y - self.cache_area.y) * sy),
                             round(self.camera.w * sx), round(self.camera.h * sy))
        region.clamp_ip(self.map_cache.get_rect())
        pygame.transform.scale(self.map_cache.subsurface(region), MAP_VIEW.size, self.map_screen)
        self.draw_population_labels()
        self.draw_zoom_level()
        self.draw_minimap()
        self.hover_backing = None
        self.hover_dirty = self.camera_dirty = False
        self.present_map_frame()
        self.fps_frames += 1
        return True

    def handle_map_navigation(self, event):
        if self.map_drag is not None:
            if event.type == pygame.MOUSEMOTION or (event.type == pygame.MOUSEBUTTONUP and event.button == 3):
                if event.type == pygame.MOUSEMOTION and not event.buttons[2]:
                    self.map_drag = None
                    return False
                (x, y), (left, top) = self.map_drag
                self.set_camera((left + round((x - event.pos[0]) * self.camera.w / MAP_VIEW.w),
                                 top + round((y - event.pos[1]) * self.camera.h / MAP_VIEW.h)))
                if event.type == pygame.MOUSEBUTTONUP:
                    self.map_drag = None
                return True
            if event.type == pygame.MOUSEWHEEL:
                return True
            if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWLEAVE, pygame.KEYDOWN,
                              pygame.MOUSEBUTTONDOWN):
                self.map_drag = None
        if (not self.match or self.paused_at is not None or self.technology_open
                or self.minimap_drag is not None or (self.split_target is not None and self.split_target >= 0)):
            return False
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 3
                and MAP_VIEW.collidepoint(event.pos) and not self.minimap_rect.inflate(8, 8).collidepoint(event.pos)):
            self.map_drag = event.pos, self.camera.topleft
            return True
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_0, pygame.K_KP0):
            self.hover_dirty |= self.hover_land is not None
            self.hover_land = None
            self.zoom_map(MAP_VIEW.center, -self.zoom_step)
            return True
        return False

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
        cell = int(point[0]) // TILE_WIDTH, int(point[1]) // TILE_HEIGHT
        for index in self.match.land_cells.get(cell, ()):
            land = self.match.lands[index]
            if land.bounds.collidepoint(point) and contains(land.polygon, point):
                return index
        return None

    def finish_placement(self, confirm=False):
        if confirm:
            error = self.match.build(PLAYER, self.marked, self.placing, self.per_site)
            if error:
                self.notice = error
                return
            self.selected = min(self.marked)
            self.building_notice = f"已建造 {len(self.marked) * self.per_site} 座{self.placing}。"
        self.marked.clear()
        self.placing = None
        self.minimap_drag = None
        self.technology_open = True
        self.notice = ""

    def map_click(self, position, shift=False):
        if self.split_target is None or self.split_target < 0:
            if self.climate_button.collidepoint(position):
                self.open_climate()
                return
            for mode, button in self.map_modes.items():
                if button.collidepoint(position):
                    if mode != self.map_mode:
                        self.map_mode = mode
                        self.scene_dirty = True
                    return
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
            elif self.confirm_button.collidepoint(position):
                self.finish_placement(confirm=True)
            elif MAP_VIEW.collidepoint(position):
                index = self.land_at(position)
                error = self.match.site_error(PLAYER, index, self.placing)
                if error:
                    self.notice = error
                else:
                    self.marked.symmetric_difference_update({index})
                    self.notice = "继续点选或再次点击取消，确认后统一扣费。"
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
                self.notice = "点击相邻领地，输入派兵人数。"
            return
        if self.started and self.joint_button.collidepoint(position):
            self.close_split()
            self.selected = None
            self.marked.clear()
            self.joint_mode = not self.joint_mode
            self.notice = ("点击橙色边框的敌方领地，调动相邻己方可移动兵力。"
                           if self.joint_mode else "已取消合攻。")
            return
        if (self.started and self.selected is not None and self.match.lands[self.selected].ready
                and self.split_button.collidepoint(position)):
            self.split_target = -1 if self.split_target is None else None
            if self.split_target == -1:
                self.notice = "点击相邻领地，输入派兵人数。"
            else:
                self.notice = "点击相邻领地，移动全部可用兵力。"
            return
        if not self.started and self.selected is not None:
            if self.confirm_button.collidepoint(position):
                self.match.start(self.selected, difficulty=self.difficulty)
                self.selected = None
                self.started = True
                self.notice = "点击己方领地移动兵力，按住 Shift 多选领地合攻。"
                return
            if self.cancel_button.collidepoint(position):
                self.selected = None
                return
        if self.started and self.cancel_button.collidepoint(position):
            self.close_split()
            self.marked.clear()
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
        if self.match.lands[index].radiation_until > self.match.round:
            self.notice = "辐射区域暂时无法操作。"
            return
        land = self.match.lands[index]
        if shift and land.owner == PLAYER:
            if not land.ready:
                self.notice = "这块领地没有可移动兵力。"
                return
            self.close_split()
            if self.selected is not None and self.match.lands[self.selected].ready:
                self.marked.add(self.selected)
            self.selected = None
            self.marked.symmetric_difference_update({index})
            self.joint_mode = bool(self.marked)
            total = sum(self.match.lands[i].ready for i in self.marked)
            self.notice = f"已选 {len(self.marked)} 块，共 {total} 人。Shift 点选增减兵源，点击共同相邻的敌地合攻。"
            return
        if self.joint_mode:
            error = self.match.joint_attack(index, self.marked or None)
            self.notice = error or "合攻成功。调入的兵力下次己方回合可再次移动。"
            if not error:
                self.joint_mode = False
                self.marked.clear()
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
            self.notice = (f"可移动 {ready} 人。点击相邻领地移动全部兵力，或按 F 分兵。"
                           if ready else "此地暂无可移动兵力。")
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
        self.screen.blit(self.fps_badge, FPS_BADGE)

    def toggle_pause(self):
        now = pygame.time.get_ticks()
        if self.paused_at is None:
            self.paused_at = now
            pygame.key.stop_text_input()
        else:
            if self.enemy_at is not None:
                self.enemy_at += now - self.paused_at
            for i, (owner, origins, start) in self.match.advances.items():
                if start is not None:
                    self.match.advances[i] = owner, origins, start + now - self.paused_at
            self.paused_at = None
            if self.split_target is not None and self.split_target >= 0:
                pygame.key.set_text_input_rect(self.amount_box)
                pygame.key.start_text_input()

    def draw_pause(self):
        self.visible_buttons.clear()
        if not hasattr(self, "pause_shade"):
            self.pause_shade = pygame.Surface((WIDTH, HEIGHT), depth=self.screen)
            self.pause_shade.fill((6, 18, 32))
            self.pause_shade.set_alpha(168)
        self.screen.blit(self.pause_shade, (0, 0))
        self.interface_panel(pygame.Rect(741, 364, 438, 318))
        pygame.draw.rect(self.screen, UI_ACCENT, (928, 384, 64, 4), border_radius=2)
        self.label("游戏已暂停", (960, 428), 34, UI_TEXT, True, style="bold")
        self.label("按 Esc 继续", (960, 464), 16, UI_MUTED, True)
        self.interface_button(self.resume_button, "继续游戏", primary=True)
        self.interface_button(self.exit_button, "保存并返回" if self.started and not self.spectating else "返回菜单")
        rows = [
            ("W A S D  /  方向键", "移动地图"),
            ("+  /  -  /  0", "放大 / 缩小 / 恢复"),
            ("1  2  3  4", "行政 / 地形 / 盛行风 / 人口"),
            ("5", "季风与降水"),
            ("F1  /  Space", "暂停或继续"),
        ]
        if self.spectating:
            rows += [("T", "查看战况"), ("V", "切换观战倍速")]
        else:
            rows += [("T", "查看科技"), ("F  /  J", "分兵 / 合攻"),
                     ("Enter", "确认起点、建造或分兵"), ("Shift + Enter", "结束己方回合")]
        panel = pygame.Rect(1198, 523 - (76 + 41 * len(rows)) // 2, 496, 76 + 41 * len(rows))
        self.interface_panel(panel)
        self.label("地图快捷键", (panel.x + 24, panel.y + 17), 23, UI_ACCENT, style="bold")
        for i, (keys, action) in enumerate(rows):
            y = panel.y + 62 + 41 * i
            self.label(keys, (panel.x + 24, y), 18, UI_ACCENT)
            self.label(action, (panel.x + 218, y), 18, UI_TEXT, max_width=254)

    pan_directions = {
        pygame.K_w: (0, -1), pygame.K_UP: (0, -1),
        pygame.K_s: (0, 1), pygame.K_DOWN: (0, 1),
        pygame.K_a: (-1, 0), pygame.K_LEFT: (-1, 0),
        pygame.K_d: (1, 0), pygame.K_RIGHT: (1, 0),
    }

    def pan_keyboard(self, now):
        if not self.pan_keys:
            self.pan_at = None
            return
        if (self.view_id()[0] != "map" or self.minimap_drag or self.map_drag
                or (self.split_target is not None and self.split_target >= 0)):
            self.pan_keys.clear()
            self.pan_at = None
            return
        if self.pan_at is not None and now < self.pan_at:
            return
        directions = {self.pan_directions[k] for k in self.pan_keys}
        dx, dy = map(sum, zip(*directions))
        # Use elapsed time, with a small initial step for quick taps.
        elapsed = 32 if self.pan_at is None else min(50, now - self.pan_at + 16)
        self.pan_at = now + 16
        if dx or dy:
            step = elapsed * .85 * self.camera.w / MAP_VIEW.w / math.hypot(dx, dy)
            self.set_camera((self.camera.x + round(dx * step), self.camera.y + round(dy * step)))

    def map_shortcut(self, event):
        key, mod = event.key, getattr(event, "mod", 0)
        if (mod & (pygame.KMOD_CTRL | pygame.KMOD_GUI | pygame.KMOD_ALT)
                or self.minimap_drag or self.map_drag
                or (self.split_target is not None and self.split_target >= 0)):
            return False
        if getattr(event, "repeat", False):
            return True
        if key in (pygame.K_F1, pygame.K_SPACE):
            self.toggle_pause()
            self.scene_dirty = True
        elif self.paused_at is not None:
            return False
        elif key in self.pan_directions:
            self.pan_keys.add(key)
            self.pan_keyboard(pygame.time.get_ticks())
        elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_MINUS, pygame.K_KP_MINUS):
            self.zoom_map(MAP_VIEW.center, -1 if key in (pygame.K_MINUS, pygame.K_KP_MINUS) else 1)
        else:
            buttons = dict(zip((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4), self.map_modes.values()))
            buttons[pygame.K_5] = self.climate_button
            enter = key in (pygame.K_RETURN, pygame.K_KP_ENTER)
            if self.spectating:
                buttons.update({pygame.K_v: self.technology_button, pygame.K_t: self.watch_stats_button})
            elif self.placing:
                if enter and not mod & pygame.KMOD_SHIFT:
                    buttons[key] = self.confirm_button
            else:
                buttons[pygame.K_t] = self.technology_button
                if self.match.side == PLAYER:
                    if self.started:
                        buttons[pygame.K_j] = self.joint_button
                        if self.selected is not None and self.match.lands[self.selected].ready:
                            buttons[pygame.K_f] = self.split_button
                        if enter and mod & pygame.KMOD_SHIFT:
                            buttons[key] = self.cancel_button
                    elif enter and self.selected is not None and not mod & pygame.KMOD_SHIFT:
                        buttons[key] = self.confirm_button
            if key not in buttons:
                return False
            self.map_click(buttons[key].center)
            self.scene_dirty = True
        self.hover_dirty |= self.hover_land is not None
        self.hover_land = None
        return True

    def handle_event(self, event):
        if self.resume_prompt:
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.continue_button.collidepoint(event.pos):
                    self.continue_game()
                elif self.restart_button.collidepoint(event.pos):
                    self.resume_prompt = False
                    self.resume_data = None
                    self.scene_dirty = True
            elif event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.continue_game()
            elif event.type == pygame.MOUSEMOTION:
                hovered = next((rect for rect in self.visible_buttons if rect.collidepoint(event.pos)), None)
                self.scene_dirty |= hovered != self.hovered_button
                self.hovered_button = hovered
            elif event.type in (pygame.WINDOWEXPOSED, pygame.WINDOWRESTORED):
                self.scene_dirty = True
            return
        if event.type == pygame.KEYUP:
            self.pan_keys.discard(event.key)
            if not self.pan_keys:
                self.pan_at = None
        elif event.type in (pygame.WINDOWFOCUSLOST, pygame.MOUSEBUTTONDOWN):
            self.pan_keys.clear()
            self.pan_at = None
        if self.climate_open:
            self.climate_event(event)
            return
        if self.loading is not None:
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.return_to_menu()
            return
        if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWLEAVE, pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL):
            if self.hover_land is not None:
                self.hover_land = None
                self.hover_dirty = True
        if self.handle_map_navigation(event):
            return
        if event.type == pygame.WINDOWFOCUSLOST:
            self.tree_drag = self.tree_press = None
        if (event.type == pygame.MOUSEWHEEL and self.technology_open
                and self.technology_section == "矿物与建筑" and not self.spectating):
            if not self.panel_building:
                steps = getattr(event, "precise_y", 0) or event.y
                offset = max(0, min(self.building_limit, self.building_scroll - steps))
                if offset != self.building_scroll:
                    self.building_scroll = offset
                    self.building_update = "scroll"
            return
        if self.technology_open and self.technology_section == "科技树":
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and self.tree_detail:
                self.scene_dirty = True
                self.tree_detail = None
                self.tree_drag = None
                return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and TREE_DETAILS.collidepoint(event.pos):
                for index, rect in enumerate(self.tree_views):
                    if rect.collidepoint(event.pos):
                        self.reset_tree()
                        self.tree_page = index
                        self.tree_offset.x -= index * (len(TECH_BRANCHES) - 5) * TREE_PITCH
                        self.scene_dirty = True
                return
            if event.type == pygame.MOUSEWHEEL:
                pos = getattr(event, "pos", None) or pygame.mouse.get_pos()
                if TREE_VIEW.collidepoint(pos):
                    self.tree_drag = None
                    self.zoom_tree(pos, getattr(event, "precise_y", 0) or event.y)
                return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and TREE_VIEW.collidepoint(event.pos):
                self.tree_press = pygame.Vector2(event.pos)
                self.tree_drag = self.tree_offset - self.tree_press
                return
            if self.tree_drag is not None:
                if event.type == pygame.MOUSEMOTION or (event.type == pygame.MOUSEBUTTONUP and event.button == 1):
                    if self.tree_press is None or self.tree_press.distance_to(event.pos) > 5:
                        self.tree_press = None
                        self.pan_tree(self.tree_drag + pygame.Vector2(event.pos))
                    elif event.type == pygame.MOUSEBUTTONUP:
                        self.scene_dirty = True
                        self.tree_detail = next((n for n, r in self.tree_nodes.items()
                                                 if r.collidepoint(event.pos)), None)
                        for key in TECH_LINES:
                            if self.tree_detail == key or self.tree_detail in TECH_BRANCHES[key]:
                                self.research_branch = key
                                self.building_notice = ""
                                break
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
            self.hover_dirty |= self.hover_land != index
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
        if (self.split_target is not None and self.split_target >= 0
                and self.paused_at is None and not self.technology_open
                and event.type in (pygame.KEYDOWN, pygame.TEXTINPUT, pygame.TEXTEDITING)
                and not (event.type == pygame.KEYDOWN and event.key in
                         (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER))):
            before = self.split_amount
            if event.type == pygame.TEXTINPUT:
                digits = "".join(c for c in event.text if c in "0123456789")
                self.split_amount = (before + digits)[:12]
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_BACKSPACE:
                self.split_amount = before[:-1]
            self.amount_dirty |= before != self.split_amount
            return
        if (self.technology_open and self.panel_building and not self.spectating
                and event.type in (pygame.KEYDOWN, pygame.TEXTINPUT, pygame.TEXTEDITING)
                and not (event.type == pygame.KEYDOWN and event.key in
                         (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER))):
            before = self.technology_quantity
            self.handle_technology_event(event)
            if before != self.technology_quantity:
                self.building_update = "quantity"
            return
        if (event.type == pygame.KEYDOWN and self.match is not None and not self.technology_open
                and self.map_shortcut(event)):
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
            self.map_click(event.pos, bool(getattr(event, "mod", pygame.key.get_mods()) & pygame.KMOD_SHIFT))
        elif (self.split_target is not None and self.split_target >= 0
              and event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)):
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
        if name == "运河" and self.match.water_level[PLAYER] < 3:
            self.building_notice = "请先在科技树的蓄水分支研发引渠发。"
            return
        if name in PLACED_BUILDINGS:
            self.per_site = int(self.technology_quantity or "1") if name == "电厂" else 1
            if self.per_site < 1:
                self.building_notice = "请输入有效的建造数量。"
                return
            if any(have < need * self.per_site for have, need in zip(self.match.mineral_totals[PLAYER], BUILDING_COSTS[name])):
                self.building_notice = "矿物库存不足。"
                return
            self.marked.clear()
            self.selected = None
            self.placing = name
            self.close_panel()
            self.close_split()
            self.joint_mode = False
            self.technology_open = False
            self.notice = (f"每块建 {self.per_site} 座电厂，青色边框表示河流地块。" if name == "电厂" else
                           f"绿色边框为可建造{self.placing}的己方领地，可多选。" if name in ("水厂", "运河")
                           else "点选多块己方领地，确认建造或按 Esc 取消。")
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
            if (self.panel_building in BOOSTABLE and self.match.explosive_level[PLAYER] >= 2
                    and self.panel_boost.collidepoint(position)):
                self.match.boost_enabled[PLAYER].symmetric_difference_update({self.panel_building})
            elif self.panel_cancel.collidepoint(position):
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
                self.tree_detail = None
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
        if self.technology_section == "科技树":
            for branch, rect in self.research_tabs.items():
                if rect.collidepoint(position):
                    self.research_branch = branch
                    self.building_notice = ""
                    return
            if self.mining_button.collidepoint(position):
                branch = self.research_branch
                step = self.match.tech_levels[branch][PLAYER]
                if not self.started:
                    self.building_notice = "请先选择起始领地。"
                elif step < len(TECH_LINES[branch]):
                    error = self.match.research_next(PLAYER, branch)
                    self.building_notice = error or f"{TECH_LINES[branch][step].name}研发完成。"
            return
        if self.technology_section == "兵力" and self.recruit_button.collidepoint(position):
            amount = int(self.technology_quantity or "0")
            error = self.match.recruit(PLAYER, amount)
            self.building_notice = error or f"已征召 {amount:,} 人加入预备役。"
            if not error:
                self.technology_quantity = ""
        elif self.technology_section == "兵力" and self.deploy_button.collidepoint(position):
            amount = int(self.technology_quantity or "0")
            error = self.match.deploy(PLAYER, self.selected, amount)
            self.building_notice = error or f"已部署 {amount} 人 预备役。"
            if not error:
                self.technology_quantity = ""
        elif self.technology_section == "矿物与建筑":
            if self.started and self.match.side == PLAYER:
                if self.alloy_button.collidepoint(position):
                    count = self.match.building_count(PLAYER, "合金厂")
                    self.match.stainless[PLAYER] = (self.match.stainless[PLAYER] + 1) % (count + 1)
                    self.building_notice = "下回合开始按此分配生产。" if count else "请先建造合金厂。"
                    return
                if self.reactor_button.collidepoint(position):
                    self.match.force_run[PLAYER] = not self.match.force_run[PLAYER]
                    self.building_notice = "警告：强制运行时缺料会熔毁！" if self.match.force_run[PLAYER] else "缺料时自动停运。"
                    return
            if not self.building_view.collidepoint(position):
                return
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
        if self.finish_if_won():
            return
        if self.spectating:
            self.enemy_at = now + 450 // self.watch_speed
        elif self.match.side == PLAYER:
            self.notice = self.match.reactor_notice or "轮到你了。点击自己的领地选择兵力。"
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

    def view_id(self):
        # Navigation changes only. Hover, typing, panning and spectator turns stay live.
        if self.loading is not None:
            return ("loading",)
        if self.match is None:
            return "menu", self.spectating, self.enemy_count, self.result
        if self.paused_at is not None:
            return ("pause",)
        if self.climate_open:
            return "climate", self.climate_month, self.climate_index
        if self.technology_open:
            return ("tech", self.technology_section, self.panel_building,
                    self.watch_owner, self.tree_page, self.tree_detail, self.research_branch)
        return ("map", self.map_mode, self.started, self.placing, self.joint_mode,
                self.split_target, self.watch_speed,
                self.selected, frozenset(self.marked),
                self.match.side if self.started and not self.spectating else None)

    def begin_transition(self):
        view = self.view_id()
        old = self.shown_view
        self.shown_view = view
        if view == old:
            return
        interrupted = self.fade_from is not None
        self.fade_from = self.fade_start_ms = self.fade_at = None
        # Loading already owns its entrance and exit fades.
        if old is None or view[0] == "loading" or (old[0] == "loading" and view[0] == "map"):
            return
        # On rapid navigation start from the actual composite, never queue pages.
        if self.direct_map_frame:
            # A transition needs the last complete map even at elapsed time zero.
            self.display.blit(self.screen, (0, 0))
            self.direct_map_frame = False
        if self.transition_source is None:
            self.transition_source = self.display.copy()
        else:
            self.transition_source.set_alpha(None)
            self.transition_source.blit(self.display, (0, 0))
        self.fade_from = self.transition_source
        page = view[0]
        self.tech_slide = None
        self.reveal_area = None
        self.reveal_reverse = False
        self.fade_duration = 200
        if "pause" in (old[0], page):
            self.fade_duration = 180
        elif page == "tech" and old[0] != page:
            self.tech_slide = "up"
            self.fade_duration = 360
        elif page == old[0] == "tech" and old[1] != view[1]:
            sections = [name for _, name in self.technology_tabs]
            self.tech_slide = "left" if sections.index(view[1]) > sections.index(old[1]) else "right"
            self.fade_duration = 300
        elif old[0] != page:
            self.reveal_area = self.display.get_rect()
            self.reveal_reverse = page == "menu" or page == "map"
            self.fade_duration = 280
        elif old[1] != view[1]:
            # Modes, months and menu sections share a directional reveal.
            self.reveal_area = MAP_VIEW if page == "map" else self.display.get_rect()
            self.fade_duration = 420 if page == "map" else 240
            if page == "map":
                modes = list(self.map_modes)
                self.reveal_reverse = modes.index(view[1]) < modes.index(old[1])
            else:
                self.reveal_reverse = view[1] < old[1]
        elif page == "map" and old[:7] == view[:7]:
            self.fade_duration = 120
        elif page == "menu":
            self.fade_duration = 120
        if interrupted:
            # Rapid navigation should settle quickly even after a costly redraw.
            self.fade_duration = min(self.fade_duration, 100)
        self.scene_dirty = True

    def blend_reveal(self, t):
        # Keep labels and landmarks stationary while the new view fades in.
        source = self.fade_from
        area = self.reveal_area
        source.set_alpha(round(255 * (1 - t)))
        if area.top:
            self.display.blit(source, (0, 0), (0, 0, WIDTH, area.top))
        if area.bottom < HEIGHT:
            self.display.blit(source, (0, area.bottom), (0, area.bottom, WIDTH, HEIGHT - area.bottom))
        # Copy the opaque portion in one pass. Only the soft edge needs blending.
        feather = 192
        front = round((area.width + feather) * t)
        opaque = max(0, area.width - front)
        if opaque:
            source.set_alpha(None)
            x = area.left if self.reveal_reverse else area.right - opaque
            rect = pygame.Rect(x, area.top, opaque, area.height)
            self.display.blit(source, rect, rect)
        for offset in range(max(0, front - feather), min(front, area.width), 6):
            width = min(6, front - offset, area.width - offset)
            x = area.right - offset - width if self.reveal_reverse else area.left + offset
            progress = (front - offset - width / 2) / feather
            source.set_alpha(round(255 * (1 - progress * progress * (3 - 2 * progress))))
            strip = pygame.Rect(x, area.top, width, area.height)
            self.display.blit(source, strip, strip)

    def slide_technology(self, t):
        # The two opaque pages share one rounded edge, even on interrupted slides.
        source = self.fade_from
        if self.tech_slide == "up":
            edge = round(HEIGHT * (1 - t))
            self.display.blit(source, (0, 0), (0, 0, WIDTH, edge))
            self.display.blit(self.screen, (0, edge))
            return
        # Keep the navigation bar in place while the content changes columns.
        top = 202
        header = (0, 0, WIDTH, top)
        self.display.blit(self.screen, (0, 0), header)
        source.set_alpha(round(255 * (1 - t)))
        self.display.blit(source, (0, 0), header)
        source.set_alpha(None)
        distance = round(WIDTH * t)
        direction = -1 if self.tech_slide == "left" else 1
        body = (0, top, WIDTH, HEIGHT - top)
        self.display.blit(source, (direction * distance, top), body)
        self.display.blit(self.screen, (direction * (distance - WIDTH), top), body)

    def composite_transition(self, now):
        elapsed = max(0, now - self.fade_start_ms)
        if elapsed == 0:
            # The window already contains the exact starting frame.
            self.fade_at = self.fade_start_ms + FRAME_MS
            return
        if elapsed >= self.fade_duration:
            self.display.blit(self.screen, (0, 0))
            self.fade_from = self.fade_start_ms = self.fade_at = None
            return
        t = elapsed / self.fade_duration
        eased = t ** 3 * (10 + t * (6 * t - 15))
        if self.tech_slide:
            self.slide_technology(eased)
        else:
            self.display.blit(self.screen, (0, 0))
        if self.reveal_area is not None:
            self.blend_reveal(eased)
        elif not self.tech_slide:
            self.fade_from.set_alpha(round(255 * (1 - eased)))
            self.display.blit(self.fade_from, (0, 0))
        # Anchor frame deadlines to the start, avoiding drift after slow frames.
        frame = elapsed // FRAME_MS + 1
        self.fade_at = self.fade_start_ms + min(self.fade_duration, frame * FRAME_MS)

    def publish_frame(self):
        self.direct_map_frame = False
        if self.window is not self.display:
            # RGB -> ARGB sets alpha to 255 in the same pass as the copy.
            # A second full-window blend costs more than drawing the map.
            self.window.blit(self.display, (0, 0))
        pygame.display.flip()

    def present_map_frame(self):
        # SDL window pixels outside a dirty rectangle may not survive a swap.
        # Keep expensive terrain rendering cached, but publish one complete frame.
        self.direct_map_frame = self.window is not self.display
        self.window.blit(self.screen, (0, 0))
        pygame.display.flip()

    def present_regions(self, areas):
        if self.direct_map_frame or (self.view_id()[0] == "map" and self.split_target is None):
            self.present_map_frame()
            return
        for area in areas:
            self.display.blit(self.screen, area, area)
        if self.window is not self.display:
            self.publish_frame()
        else:
            pygame.display.update(areas)

    def present_frame(self, now):
        zooming = self.zoom_changed
        self.zoom_changed = False
        # A reveal contains the previous map, including its labels and tooltip.
        # Finish it before presenting a live viewport or a new detail panel.
        interacting = (self.fade_from is not None and self.map_mode == "行政" and self.shown_view == self.view_id()
                       and self.shown_view[0] == "map"
                       and (self.camera_dirty or self.hover_dirty or self.map_drag is not None
                            or self.minimap_drag is not None))
        interrupted = self.fade_from is not None and (zooming or interacting)
        if interrupted:
            self.fade_from = self.fade_start_ms = self.fade_at = None
        if self.zoom_deadline is not None:
            if now >= self.zoom_deadline or self.scene_dirty or self.view_id() != self.shown_view:
                self.zoom_deadline = None
                self.scene_dirty = True
            elif zooming:
                if self.preview_zoom():
                    return
                # A cache miss already triggers a native redraw.
                self.zoom_deadline = None
        if interrupted:
            self.scene_dirty = True
        # Recompose administrative hover frames from the opaque terrain cache.
        # A saved panel rectangle cannot repair stale pixels elsewhere in the view.
        if (self.hover_dirty and self.map_mode == "行政" and self.view_id()[0] == "map"
                and (self.split_target is None or self.split_target < 0)):
            self.camera_dirty = True
        if self.hover_dirty and not (self.scene_dirty or self.camera_dirty):
            self.hover_dirty = False
            areas = []
            if self.hover_backing is not None:
                rect, pixels = self.hover_backing
                self.screen.blit(pixels, rect)
                self.hover_backing = None
                areas.append(rect)
            if self.hover_land is not None:
                self.draw_land_info(self.hover_land)
                if self.hover_backing is not None:
                    areas.append(self.hover_backing[0])
            if areas and self.fade_from is None:
                self.present_regions(areas)
                self.fps_frames += 1
        if self.building_update:
            if (not self.scene_dirty and not self.camera_dirty and self.fade_from is None
                    and self.shown_view == self.view_id()):
                self.refresh_building_region()
                return
            self.scene_dirty = True
        if self.scene_dirty or self.camera_dirty:
            self.begin_transition()
        if zooming and self.fade_from is not None and self.shown_view[0] == "map":
            # A crossfade between different camera scales produces double contours.
            self.fade_from = self.fade_start_ms = self.fade_at = None
            self.zoom_deadline = None
            self.scene_dirty = True
        if self.fade_from is not None and (self.camera_dirty or self.amount_dirty or self.nickname_dirty):
            # Partial draws must never sample a blended frame as map content.
            self.scene_dirty = True
        if self.scene_dirty or self.camera_dirty:
            self.present_scene()
            if self.shown_view == ("loading",) and self.loading is None:
                self.shown_view = self.view_id()
        elif self.fade_at is None:
            self.present_updates()
        elif now >= self.fade_at:
            self.composite_transition(now)
            self.publish_frame()
            self.fps_frames += 1

    def present_scene(self):
        self.hover_dirty = False
        self.hover_backing = None
        self.building_update = None
        self.amount_dirty = False
        pan_only = self.camera_dirty and not self.scene_dirty
        self.camera_dirty = False
        if (pan_only and self.match and not self.climate_open and not self.technology_open and self.paused_at is None
                and self.loading is None and (self.hover_land is None or self.map_mode == "行政")
                and self.split_target is None):
            if self.zoom_badge_width != self.camera.w:
                self.draw_zoom_level()
            self.draw_map_terrain(camera_only=True)
            self.draw_minimap()
            if self.hover_land is not None and self.minimap_drag is None and self.map_drag is None:
                self.draw_land_info(self.hover_land)
            if self.fps_badge_value != self.fps:
                self.draw_fps()
            self.present_map_frame()
            self.fps_frames += 1
            return
        self.visible_buttons.clear()
        if self.loading is not None:
            now = pygame.time.get_ticks()
            self.advance_loading(now)
        if self.loading is not None:
            self.draw_loading(now)
        elif self.resume_prompt:
            self.draw_resume_prompt()
        elif self.match is None:
            self.draw_menu()
        elif self.climate_open:
            self.draw_climate()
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
        if self.loading is None and not self.technology_open and not self.climate_open:
            self.draw_fps()
        if self.fade_from is not None:
            if self.fade_start_ms is None:
                self.fade_start_ms = pygame.time.get_ticks()
            self.composite_transition(pygame.time.get_ticks())
        else:
            self.display.blit(self.screen, (0, 0))
        self.publish_frame()
        self.fps_frames += 1

    def present_updates(self):
        if self.loading is not None:
            return
        areas = []
        if self.amount_dirty:
            self.draw_split_amount()
            self.amount_dirty = False
            areas.append(self.amount_box)
        now = pygame.time.get_ticks()
        if not self.resume_prompt and self.match is None and self.paused_at is None and now >= self.radar_at:
            self.draw_radar(now)
            areas.append(self.radar_rect)
        if self.match is None and not self.spectating and self.nickname_dirty:
            area = self.nickname_area
            self.screen.blit(self.menu_background, area, area)
            self.draw_nickname()
            self.nickname_dirty = False
            areas.append(area)
        if not self.technology_open and not self.climate_open and self.fps != self.fps_badge_value:
            self.draw_fps()
            areas.append(FPS_BADGE)
        if areas:
            self.present_regions(areas)
            if areas != [FPS_BADGE]:
                self.fps_frames += 1

    def handle_pending_events(self, events):
        for index, event in enumerate(events):
            # Collapse only absolute motion. Preserve the first threshold crossing
            # in a technology-tree drag, and all clicks, wheel and key events.
            if (event.type == pygame.MOUSEMOTION and index + 1 < len(events)
                    and events[index + 1].type == pygame.MOUSEMOTION
                    and event.buttons == events[index + 1].buttons
                    and not (self.tree_drag is not None and self.tree_press is not None)):
                continue
            self.handle_event(event)
            if not self.running:
                break

    def recover_late_transition(self, now):
        if self.fade_at is not None and now - self.fade_at >= 5 * FRAME_MS:
            # Skip missed animation frames and finish within five more ticks.
            self.fade_start_ms = min(self.fade_start_ms, now + 5 * FRAME_MS - self.fade_duration)

    def run(self):
        try:
            self.start_background_music()
            pygame.key.stop_text_input()
            self.fps_sample_at = pygame.time.get_ticks()
            animation_at = None
            loading_at = None
            while self.running:
                wake_event = None
                if loading_at is not None or not (
                        self.scene_dirty or self.camera_dirty or self.hover_dirty or self.amount_dirty or self.building_update or
                        (self.match is None and not self.spectating and self.nickname_dirty)):
                    now = pygame.time.get_ticks()
                    deadline = self.fps_sample_at + 1000
                    if self.pan_at is not None:
                        deadline = min(deadline, self.pan_at)
                    if self.fade_at is not None:
                        deadline = min(deadline, self.fade_at)
                    if self.zoom_deadline is not None:
                        deadline = min(deadline, self.zoom_deadline)
                    if animation_at is not None:
                        deadline = min(deadline, animation_at)
                    if loading_at is not None:
                        deadline = min(deadline, loading_at)
                    elif self.paused_at is None:
                        if not self.resume_prompt and self.match is None and self.fade_at is None:
                            deadline = min(deadline, self.radar_at)
                        elif self.enemy_at is not None:
                            deadline = min(deadline, self.enemy_at)
                    if deadline > now:
                        event = pygame.event.wait(deadline - now)
                        if event.type != pygame.NOEVENT:
                            wake_event = event
                events = pygame.event.get()
                if wake_event is not None:
                    events.insert(0, wake_event)
                self.handle_pending_events(events)
                if not self.running:
                    break
                self.advance_enemy(pygame.time.get_ticks())
                now = pygame.time.get_ticks()
                if self.pan_keys:
                    self.pan_keyboard(now)
                self.count_frame(now)
                if animation_at is not None and now >= animation_at:
                    self.camera_dirty = True
                    animation_at = None
                self.recover_late_transition(now)
                self.present_frame(now)
                # Pace the loading sweep without delaying clicks or Escape.
                loading_at = now + 16 if self.loading is not None else None
                if (self.match and self.match.advances and self.paused_at is None
                        and not self.technology_open and not self.climate_open):
                    # Pace autonomous animation only. Input wakes event.wait immediately.
                    if animation_at is None:
                        animation_at = now + FRAME_MS
                else:
                    animation_at = None
        finally:
            self.save_progress()
            self.save_nickname()
            pygame.quit()


if __name__ == "__main__":
    Game().run()
