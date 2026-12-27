#!/usr/bin/env python3
"""Herdr pane that shows each agent as a monster trainer whose encounters are its real tool calls."""
import glob, json, math, os, random, re, select, shutil, signal, sqlite3, subprocess, sys
import termios, time, tty, unicodedata
from collections import deque
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

import fakemon

# Sprites come from the user's PNG folder, then an optional local sprite bank, then fakemon.py.
CONFIG = Path(os.environ.get("HERDR_PLUGIN_CONFIG_DIR", "/nonexistent"))
SPRITES, BANK = CONFIG / "sprites", CONFIG / "bank"
HAS_BANK = (BANK / "bank.db").exists()
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
HERDR = os.environ.get("HERDR_BIN_PATH", "herdr")
FPS = 8
MIN_SCENE = 14  # text rows; two pixels each

# ---------- sprites ----------

SIZES = {"species": (6, 32, 32), "trainers": (9, 16, 32), "berries": (1, 16, 32),  # frames, width, height
         "ball.png": (1, 16, 16), "sign.png": (1, 16, 16)}
PROPS = {"objgfx/misc/item-ball": "ball.png", "objgfx/misc/wooden-sign": "sign.png"}
skipped = []  # custom files that can't be used, reported at the bottom of the pane

def strip(path, count, w, h):
    im = Image.open(path).convert("RGBA")
    if im.size != (count * w, h):
        raise ValueError(f"is {im.width}x{im.height}, needs {count * w}x{h}")
    cut = [im.crop((x, 0, x + w, h)) for x in range(0, im.width, w)]
    if not all(f.getbbox() for f in cut):
        raise ValueError("has an empty frame")
    return cut

@lru_cache(None)
def custom(kind):
    """Usable PNGs of one kind from the user's folder. An empty result means: use the built-in ones."""
    good = []
    for path in [SPRITES / kind] if kind.endswith(".png") else sorted((SPRITES / kind).glob("*.png")):
        if path.exists():
            try:
                strip(path, *SIZES[kind])
                good.append(str(path))
            except (OSError, ValueError, Image.DecompressionBombError) as e:
                skipped.append(clean(f"{path.name} {e}", 80))
    return good

@lru_cache(None)
def db():
    return sqlite3.connect(f"file:{BANK}/bank.db?mode=ro", uri=True)

@lru_cache(None)
def keys(pattern, layout, h):
    return [r[0] for r in db().execute(
        "SELECT DISTINCT key FROM asset WHERE key GLOB ? AND layout=? AND h=? AND w<=32 "
        "AND family='gen3' AND permission='granted' AND variant_json='{}' ORDER BY key",
        (pattern, layout, h))]

@lru_cache(256)
def frames(key, shiny=False):
    """Every frame of a sprite, transparent, facing the way the sheet draws it (left, for side views)."""
    if key in PROPS and custom(PROPS[key]):
        key = custom(PROPS[key])[0]
    if key.endswith(".png"):
        path = Path(key)
        cut = strip(path, *SIZES[path.name if path.name in SIZES and path.parent == SPRITES else path.parent.name])
        if shiny:  # rotate the colour channels
            cut = [Image.merge("RGBA", (b, r, g, a)) for r, g, b, a in (f.split() for f in cut)]
        return cut * 6 if path.parent.name == "berries" else cut
    row = HAS_BANK and not key.startswith("fakemon/") and db().execute(
        "SELECT id, w FROM asset WHERE key=? AND family='gen3' AND permission='granted' "
        "AND variant_json='{}' ORDER BY layout IN ('npc-9', 'sheet-6') DESC, id LIMIT 1", (key,)).fetchone()
    if not row:
        return fakemon.frames(key, shiny)
    import tomllib  # Python 3.11+, only needed to read a bank
    ident, w = row
    blobs = tomllib.loads((BANK / "assets" / ident / "asset.toml").read_text())["blobs"]
    blob = lambda name: BANK / "blobs" / blobs[name][:2] / blobs[name]
    sheet = Image.open(blob("sheet"))
    if shiny and "pal_shiny" in blobs:
        colours = blob("pal_shiny").read_text().split()[3:]  # JASC-PAL, 0100, count, then r g b...
        sheet.putpalette([int(c) for c in colours])
    # Palette index 0 is the background in every gen 3 sheet, whether or not the PNG says so.
    alpha = sheet.point([0] + [255] * 255, "L")
    rgba = sheet.convert("RGB").convert("RGBA")
    rgba.putalpha(alpha)
    return [rgba.crop((x, 0, x + w, sheet.height)) for x in range(0, sheet.width, w)]

@lru_cache(1024)
def frame(key, i, flip=False, shiny=False):
    im = frames(key, shiny)[i]
    return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if flip else im

SKIP = re.compile(r"unused|bike|mauville|receptionist|tv-host|swimm|cycling|-item|old-woman")

def trainers():
    return custom("trainers") or HAS_BANK and [k for k in keys("objgfx/npc/*", "npc-9", 32) if not SKIP.search(k)] or fakemon.TRAINERS

def species():
    return custom("species") or HAS_BANK and keys("objgfx/species/*", "sheet-6", 32) or fakemon.SPECIES

def berries():
    return custom("berries") or HAS_BANK and keys("objgfx/berry-trees/*", "sheet-6", 32) or fakemon.BERRIES

def title_case(key):
    return clean(key.split("/")[-1].removesuffix(".png").replace("-", " ").upper(), 24)

# ---------- procedural route ----------

# name, ground, ground speckle, path, path edge, foliage dark, foliage light, scenery
BIOMES = [
    ("Meadow", (128, 208, 104), (104, 188, 88), (232, 208, 144), (200, 172, 108), (40, 112, 56), (88, 176, 80), "round"),
    ("Pine Woods", (88, 164, 88), (72, 144, 76), (192, 168, 120), (152, 128, 88), (24, 80, 64), (48, 124, 84), "pine"),
    ("Autumn Grove", (200, 184, 96), (184, 160, 80), (216, 184, 136), (176, 140, 96), (160, 64, 32), (232, 128, 48), "round"),
    ("Coast", (240, 224, 160), (228, 208, 140), (248, 240, 200), (216, 196, 136), (112, 104, 96), (160, 152, 140), "rock"),
    ("Snowfield", (232, 240, 248), (208, 224, 240), (200, 208, 228), (168, 180, 208), (56, 96, 120), (200, 228, 240), "pine"),
    ("Cavern", (112, 92, 88), (100, 80, 78), (148, 124, 108), (92, 72, 68), (64, 52, 60), (124, 104, 108), "rock"),
]
CHUNK, BIOME_CHUNKS = 64, 8

def biome(seed, chunk):
    region = chunk // BIOME_CHUNKS
    return BIOMES[(seed + random.Random(f"{seed}:{region}").randrange(len(BIOMES))) % len(BIOMES)]

def draw_scenery(d, kind, x, base, dark, light, rng):
    if kind == "round":
        d.rectangle((x + 6, base - 4, x + 9, base), fill=(112, 76, 48))
        d.ellipse((x, base - 18, x + 15, base - 3), fill=dark)
        d.ellipse((x + 2, base - 17, x + 11, base - 8), fill=light)
    elif kind == "pine":
        d.rectangle((x + 7, base - 3, x + 8, base), fill=(96, 64, 44))
        for i, w in enumerate((7, 5, 3)):
            y = base - 3 - i * 5
            d.polygon([(x + 7 - w, y), (x + 8 + w, y), (x + 8, y - 8), (x + 7, y - 8)], fill=dark)
            d.line((x + 7 - w + 2, y - 1, x + 7, y - 6), fill=light)
    else:
        h = rng.randint(7, 13)
        d.polygon([(x, base), (x + 3, base - h + 2), (x + 8, base - h), (x + 13, base - h + 4), (x + 15, base)], fill=dark)
        d.polygon([(x + 3, base - 3), (x + 5, base - h + 3), (x + 8, base - h + 1), (x + 9, base - 4)], fill=light)

@lru_cache(128)
def chunk_image(seed, n, h):
    rng = random.Random(f"{seed}/{n}")
    here, before = biome(seed, n), biome(seed, n - 1)
    im = Image.new("RGB", (CHUNK, h))
    px, top, bottom = im.load(), h - 18, h - 4
    for x in range(CHUNK):
        for y in range(h):
            b = before if rng.random() * 40 > x else here  # dither one biome into the next
            if top <= y < bottom:
                px[x, y] = b[4] if y in (top, bottom - 1) and rng.random() < .8 else b[3]
            else:
                px[x, y] = b[2] if rng.random() < .18 else b[1]
    d = ImageDraw.Draw(im)
    for base in range(top - 3 - (top - 3) // 11 * 11, top, 11):  # back rows first
        for x in range(0, CHUNK, 16):
            if rng.random() < .72:
                draw_scenery(d, here[7], x, base, here[5], here[6], rng)
    if h >= 40 and rng.random() < .3:  # shorter scenes would cut the tree's top off
        berry = rng.choice(berries())
        sprite = frame(berry, 4)
        im.paste(sprite, (rng.randrange(CHUNK - 16), top - 31), sprite)
    for _ in range(rng.randint(1, 5)):
        x, y = rng.randrange(CHUNK - 2), rng.choice((top - 1, h - 3))
        d.point([(x, y), (x + 2, y), (x + 1, y - 1)], fill=rng.choice([(248, 96, 96), (248, 248, 248), (248, 216, 72)]))
        d.point((x + 1, y), fill=here[5])
    return im

def grass_tuft(d, x, y, b, sway):
    for i in range(0, 24, 4):
        lean = sway * (1 if i % 8 else -1)
        d.polygon([(x + i, y), (x + i + 4, y), (x + i + 2 + lean, y - 9)], fill=b[5] if i % 8 else b[6])

# ---------- turning work into story ----------

# First match wins half of the time, so the Pokemon hint at the work without getting repetitive.
HINTS = [(re.compile(p, re.I), s) for p, s in [
    (r"\.py\b|python|pytest|\bpip\b", "ekans"), (r"\.rs\b|cargo|rust", "krabby"), (r"\.go\b|\bgo (test|build|run)", "diglett"),
    (r"\.(ts|js)x?\b|\bnode\b|npm|bun", "voltorb"), (r"\.(css|svg|png)\b|style|theme", "smeargle"),
    (r"\.(json|ya?ml|toml)\b|config", "porygon"), (r"\bgit\b|commit|branch", "octillery"), (r"docker|container", "wailmer"),
    (r"\bsql|database|migration", "snorlax"), (r"\btests?\b|lint|check", "hitmonlee"), (r"\.(sh|zsh)\b|shell", "shellder")]]
ITEMS = ["POTION", "RARE CANDY", "GREAT BALL", "ESCAPE ROPE", "NUGGET", "MOON STONE", "REVIVE", "TM", "LUCKY EGG",
         "OLD AMBER", "ORAN BERRY", "FIRE STONE", "REPEL", "EVERSTONE"]
KINDS = {"Edit": "catch", "Write": "catch", "NotebookEdit": "catch", "Bash": "battle", "Agent": "ally", "Task": "ally",
         "Read": "search", "Grep": "search", "Glob": "search", "LSP": "search", "ToolSearch": "search"}
STORY = {  # kind: (while it runs, success, failure)
    "catch": ("throws a ball at wild {who}!", "Gotcha! {who} was caught!", "Oh no! {who} broke free!"),
    "battle": ("battles wild {who}!", "Wild {who} was defeated!", "{who} hit back hard and got away!"),
    "search": ("searches the tall grass...", "Found {who} in the tall grass!", "Nothing but grass here."),
    "ally": ("calls {who} for backup!", "{who} joined the journey!", "{who} couldn't make it."),
    "scout": ("studies a signpost...", "The signpost pointed the way!", "The signpost was too faded to read."),
}

def clean(text, limit=300):
    """Transcript text reaches the terminal, so drop escape sequences and anything unprintable."""
    text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", str(text)[:limit * 4])
    return "".join(c if c.isprintable() else " " for c in text).strip()[:limit]

def describe(tool, args):
    if not isinstance(args, dict):
        args = {}
    path = args.get("file_path") or args.get("notebook_path")
    if path:
        verb = {"Read": "reading", "Write": "writing"}.get(tool, "editing")
        return clean(f"{verb} {os.path.basename(str(path))}")
    for field in ("description", "command", "pattern", "query", "url", "skill"):
        if args.get(field):
            prefix = {"pattern": "looking for ", "query": "researching ", "url": "visiting "}.get(field, "")
            return clean(prefix + str(args[field]))
    return clean(tool.split("__")[-1].replace("_", " "))

class Encounter:
    def __init__(self, ident, kind, work):
        rng = random.Random(ident)
        self.kind, self.work, self.ok = kind, work, None
        self.x = self.engaged = self.finished = None
        self.shiny, self.sprite = False, None
        if kind in ("catch", "battle"):
            hint = next((f"objgfx/species/{s}" for p, s in HINTS if p.search(work)), None)
            if hint not in species():  # a fixed stand-in, so the same work still meets the same species
                hint = hint and random.Random(hint).choice(species())
            self.sprite = hint if hint and rng.random() < .5 else rng.choice(species())
            self.shiny = rng.random() < 1 / 64
            self.who = ("SHINY " if self.shiny else "") + title_case(self.sprite)
        elif kind == "ally":
            self.sprite = rng.choice(trainers())
            self.who = title_case(self.sprite)
        else:
            self.who = rng.choice(ITEMS)

    def story(self, name="", done=False):
        text = STORY[self.kind][0 if not done else 1 if self.ok else 2].format(who=self.who)
        return text if done else f"{name} {text}"

STOP = {"catch": 58, "battle": 58, "search": 0, "ally": 24, "scout": 18}  # how far short of the target to halt

class Trainer:
    def __init__(self, key):
        rng = random.Random(key)
        self.seed = rng.randrange(1 << 30)
        self.sprite, self.partner = rng.choice(trainers()), rng.choice(species())
        self.route, self.pos = rng.randint(1, 230), float(rng.randrange(100_000))
        self.queue, self.current, self.open = deque(maxlen=3), None, {}
        self.log, self.score = deque(maxlen=40), {"catch": 0, "battle": 0, "search": 0}
        self.info, self.status, self.say = {}, "unknown", ""
        self.path, self.offset, self.moving, self.wander, self.quiet = None, None, False, 0, 0

    @property
    def name(self):
        return clean(self.info.get("name") or self.info.get("agent") or "agent", 32).capitalize()

    # --- live data ---

    def poll(self, info):
        self.info, self.status = info, info.get("agent_status", "unknown")
        session = info.get("agent_session") or {}
        if not self.path and info.get("agent") == "claude" and re.fullmatch(r"[0-9a-f-]{36}", str(session.get("value"))):
            found = glob.glob(f"{glob.escape(str(CLAUDE))}/projects/*/{session['value']}.jsonl")
            self.path = found[0] if found else None
        if self.path:
            self.tail()

    def tail(self):
        try:
            with open(self.path, "rb") as f:
                size = f.seek(0, 2)
                first = self.offset is None
                if first or size < self.offset:
                    self.offset = max(0, size - 400_000)
                f.seek(self.offset)
                data = f.read()
        except OSError:
            return
        end = data.rfind(b"\n") + 1  # the last line may still be being written
        self.offset += end
        for line in data[:end].splitlines():
            self.feed(line)
        if first:  # history belongs in the log; only a call still running is worth acting out
            running = [e for e in self.queue if e.ok is None]
            self.queue.clear()
            self.queue.extend(running[-1:])

    def feed(self, line):
        try:
            row = json.loads(line)
            blocks = row["message"]["content"] if row["type"] in ("assistant", "user") else []
        except (ValueError, KeyError, TypeError):
            return
        for b in blocks if isinstance(blocks, list) else []:
            kind = b.get("type") if isinstance(b, dict) else None
            if kind == "text" and row["type"] == "assistant":
                self.say = clean(b.get("text", "").strip().split("\n")[0])
            elif kind == "tool_use" and b.get("name") != "AskUserQuestion":
                tool = str(b.get("name"))
                e = Encounter(str(b.get("id")), KINDS.get(tool, "scout"), describe(tool, b.get("input")))
                self.open[b.get("id")] = e
                self.queue.append(e)
            elif kind == "tool_result" and b.get("tool_use_id") in self.open:
                self.settle(self.open.pop(b["tool_use_id"]), not b.get("is_error"))

    def settle(self, e, ok):
        e.ok = ok
        if ok and e.kind in self.score:
            self.score[e.kind] += 1
        self.log.append((ok, e.story(done=True), e.work))

    # --- the walk ---

    def update(self, dt, now):
        working = self.status == "working"
        self.quiet = 0 if working or self.status == "blocked" else self.quiet + dt
        if not self.path and working and not self.current and now > self.wander:
            # Agents without a readable transcript still get encounters, tied to their terminal title.
            e = Encounter(f"{self.seed}{now}", random.choice(["battle", "search", "scout"]), self.mission())
            self.queue.append(e)
        if not self.current and self.queue:
            self.current = self.queue.popleft()
            self.current.x = self.pos + STOP[self.current.kind] + 45
        e, self.moving = self.current, False
        if not e:
            if working:
                self.moving, self.pos = True, self.pos + 18 * dt
            return
        goal = e.x - STOP[e.kind]
        if self.pos < goal:
            self.moving, self.pos = True, min(goal, self.pos + 40 * dt)
        elif e.engaged is None:
            e.engaged = now
        elif e.finished is None:
            if e.ok is None and not self.path and now - e.engaged > 4:
                self.settle(e, True)
                self.wander = now + random.uniform(4, 10)
            if e.ok is None and self.quiet > 5:  # interrupted: no result is coming
                self.open = {k: v for k, v in self.open.items() if v is not e}
                self.settle(e, False)
            if e.ok is not None and now - e.engaged > 1.5:
                e.finished = now
        elif now - e.finished > 1.8:
            self.current = None

    def mission(self):
        return clean(self.info.get("terminal_title_stripped") or "exploring")

    def headline(self):
        e = self.current
        if self.status == "blocked":
            return "!", f"{self.name} needs you!", self.say or self.mission()
        if e and e.finished:
            return "*" if e.ok else "x", e.story(done=True), e.work
        if e and e.engaged:
            return ">", e.story(self.name), e.work
        if e or self.status == "working":
            return ">", f"{self.name} is on the road.", self.say or self.mission()
        return "z", f"{self.name} is resting at camp.", self.say or self.mission()

    # --- drawing ---

    def scene(self, w, h, now):
        im = Image.new("RGB", (w, h))
        tx = max(26, w // 4)  # trainer's fixed screen position; the world scrolls past
        left = int(self.pos) - tx
        for n in range(left // CHUNK, (left + w) // CHUNK + 1):
            im.paste(chunk_image(self.seed, n, h), (n * CHUNK - left, 0))
        d, feet, b = ImageDraw.Draw(im), h - 6, biome(self.seed, int(self.pos) // CHUNK)
        e, beat = self.current, int(now * 6)

        def put(sprite, x):
            d.ellipse((x + sprite.width // 2 - 6, feet - 2, x + sprite.width // 2 + 5, feet + 1), fill=b[4])
            im.paste(sprite, (int(x), feet - sprite.getbbox()[3]), sprite)  # sheets pad below the feet

        resting = not e and self.status not in ("working", "blocked")
        fighting = e and e.engaged and e.kind == "battle"
        ex = int(e.x) - left if e else 0

        if resting:
            fx = tx + 26
            d.line((fx - 4, feet, fx + 4, feet - 2), fill=(96, 60, 40), width=2)
            flick = beat % 3
            d.polygon([(fx - 4, feet - 2), (fx + 4, feet - 2), (fx + flick - 1, feet - 11 - flick)], fill=(240, 96, 40))
            d.polygon([(fx - 2, feet - 2), (fx + 2, feet - 2), (fx, feet - 7)], fill=(255, 224, 96))
        if e and e.kind == "scout":
            put(frame("objgfx/misc/wooden-sign", 0), ex)
        elif e and e.kind == "ally":
            put(frame(e.sprite, 2), ex)
        elif e and e.sprite:
            since = now - e.finished if e.finished else 0
            caught = e.finished and e.ok and e.kind == "catch"
            if caught:
                wobble = round(math.sin(now * 14)) if since < 1 else 0
                put(frame("objgfx/misc/item-ball", 0), ex + 8 + wobble)
            elif e.finished and not e.ok:
                put(frame(e.sprite, 4 + beat % 2, True, e.shiny), ex + since * 90)  # runs off
            elif not (e.finished and beat % 2):  # a beaten foe blinks out
                recoil = 3 if fighting and beat % 6 == 1 else 0
                put(frame(e.sprite, 4 + beat // 3 % 2, False, e.shiny), ex + recoil)

        lunge = 10 if fighting and not e.finished and beat % 6 < 2 else 0
        px = tx + 14 + lunge if fighting else tx - 27
        put(frame(self.partner, beat // 2 % 2) if resting else
            frame(self.partner, 4 + (beat // 2 % 2 if self.moving or fighting else 0), True), px)
        if lunge:
            hx, hy = ex + 6, feet - 12
            for dx, dy in ((4, 0), (0, 4), (3, 3), (3, -3)):
                d.line((hx - dx, hy - dy, hx + dx, hy + dy), fill=(255, 240, 120))
        side = (2, 7, 2, 8)[beat % 4] if self.moving else 2
        put(frame(self.sprite, 0) if resting or self.status == "blocked" else frame(self.sprite, side, True), tx)

        if e and e.kind == "catch" and e.engaged and not e.finished:
            t = (now - e.engaged) % 1.5 / .8
            if t < 1:
                ball = frame("objgfx/misc/item-ball", 0)
                im.paste(ball, (int(tx + 8 + (ex - tx) * t), int(feet - 18 - 12 * math.sin(math.pi * t))), ball)
        if e and e.kind == "search":
            grass_tuft(d, ex - 4, feet + 2, b, beat % 2 if e.engaged and not e.finished else 0)
            if e.finished and e.ok:
                ball = frame("objgfx/misc/item-ball", 0)
                im.paste(ball, (tx, max(0, feet - 38)), ball)
        if self.status == "blocked" and beat % 6 < 5:
            bx, by = tx + 17, max(0, feet - 30)
            d.rectangle((bx, by, bx + 8, by + 9), fill=(255, 255, 255), outline=(40, 40, 56))
            d.rectangle((bx + 4, by + 2, bx + 4, by + 5), fill=(224, 40, 40))
            d.point((bx + 4, by + 7), fill=(224, 40, 40))
        return im

# ---------- terminal ----------

def rgb(c, layer=38):
    return f"\x1b[{layer};2;{c[0]};{c[1]};{c[2]}m"

WHITE, DIM, GOLD, RED, GREEN, BLUE = (240, 240, 240), (140, 146, 160), (248, 208, 72), (240, 96, 88), (120, 208, 112), (120, 176, 248)

def fit(parts, width):
    """Join (colour, text) parts, clipped to the terminal width and counting wide characters as two."""
    out, used = "\x1b[0m", 0
    for colour, text in parts:
        out += rgb(colour)
        for c in text:
            size = 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1
            if used + size > width:
                return out + "\x1b[0m\x1b[K"
            out, used = out + c, used + size
    return out + "\x1b[0m\x1b[K"

def half_blocks(im):
    """Lower half blocks: Terminal.app's font leaves a gap above the upper one, which stripes the picture."""
    w, h = im.size
    raw = im.tobytes()
    rows = []
    for y in range(0, h - 1, 2):
        fg = bg = None
        out = []
        for x in range(w):
            i, j = (y * w + x) * 3, ((y + 1) * w + x) * 3
            top, low = raw[i:i + 3], raw[j:j + 3]
            if top != bg:
                out.append(rgb(top, 48)); bg = top
            if top == low:
                out.append(" ")
                continue
            if low != fg:
                out.append(rgb(low)); fg = low
            out.append("▄")
        rows.append("".join(out) + "\x1b[0m")
    return rows

def lane(t, w, rows, now):
    scene_rows = max(1, min(24, rows - 2 - min(3, max(0, rows - MIN_SCENE - 2))))
    h = max(scene_rows, MIN_SCENE) * 2
    im = t.scene(w, h, now).crop((0, h - scene_rows * 2, w, h))
    mark, story, work = t.headline()
    tint = {"!": RED, "x": RED, "*": GOLD, "z": BLUE}.get(mark, GREEN)
    place = os.path.basename(str(t.info.get("foreground_cwd") or t.info.get("cwd") or ""))
    out = [fit([(tint, "● "), (WHITE, f"{title_case(t.sprite)} {t.name}"),
                (DIM, f"  Route {t.route}, {biome(t.seed, int(t.pos) // CHUNK)[0]}"),
                (GOLD, f"  caught {t.score['catch']}  won {t.score['battle']}  items {t.score['search']}"),
                (DIM, f"  {clean(place)}: {t.mission()}")], w)]
    out += half_blocks(im)
    out.append(fit([(tint, f"{mark} {story} "), (DIM, work)], w))
    room = max(0, rows - len(out))
    for ok, text, work in list(t.log)[::-1][:room]:
        out.append(fit([(GREEN if ok else RED, "  + " if ok else "  - "), (DIM, f"{text} "), (WHITE, work)], w))
    return (out + ["\x1b[0m\x1b[K"] * rows)[:rows]

def agent_list():
    try:
        done = subprocess.run([HERDR, "agent", "list"], capture_output=True, text=True, timeout=3)
        return json.loads(done.stdout)["result"]["agents"]
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
        return None  # keep showing the last known party

def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    signal.signal(signal.SIGHUP, lambda *_: sys.exit())
    for kind in SIZES:
        custom(kind)  # find unusable files now, so they are reported from the first frame
    party, scroll, shown, size, next_poll, last = {}, 0, [], None, 0, time.monotonic()
    saved = termios.tcgetattr(0)
    try:
        tty.setcbreak(0)
        sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?7l")
        while True:
            now = time.monotonic()
            if now >= next_poll:
                next_poll = now + 1
                agents = agent_list()
                if agents is not None:
                    old, party = party, {}
                    for a in agents:
                        key = (a.get("agent_session") or {}).get("value") or a["pane_id"]
                        party[key] = old.get(key) or Trainer(key)
                        party[key].poll(a)
            for t in party.values():
                t.update(now - last, now)
            last = now
            if size != (size := shutil.get_terminal_size()):
                shown = []
                sys.stdout.write("\x1b[0m\x1b[2J")
            w, h = size
            fits = max(1, min(len(party), h // (MIN_SCENE + 2)))
            scroll = max(0, min(scroll, len(party) - fits))
            hidden = len(party) - fits
            footer = [f"{hidden} more on the road. Up/down to scroll, q to quit."] if hidden > 0 else []
            if skipped:
                footer.append(f"Skipped {len(skipped)} custom sprite(s): {'; '.join(skipped)}")
            body = h - len(footer)
            lines = []
            busy_first = sorted(party.values(), key=lambda t: {"blocked": 0, "working": 1}.get(t.status, 2))
            for i, t in enumerate(busy_first[scroll:scroll + fits]):
                lines += lane(t, w, body // fits + (i < body % fits), now)
            if not party:
                lines = [fit([(DIM, "No trainers on the road yet. Start an agent in Herdr.")], w)]
            lines += [fit([(DIM, text)], w) for text in footer]
            lines += ["\x1b[0m\x1b[K"] * (h - len(lines))
            changed = [f"\x1b[{i + 1};1H{l}" for i, l in enumerate(lines) if i >= len(shown) or shown[i] != l]
            sys.stdout.write("\x1b[?2026h" + "".join(changed) + "\x1b[?2026l")
            sys.stdout.flush()
            shown = lines
            if select.select([0], [], [], max(0, now + 1 / FPS - time.monotonic()))[0]:
                pressed = os.read(0, 32)
                if not pressed or pressed in (b"q", b"\x1b"):
                    return
                scroll += (pressed in (b"j", b"\x1b[B", b"\x1bOB")) - (pressed in (b"k", b"\x1b[A", b"\x1bOA"))
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()
        termios.tcsetattr(0, termios.TCSADRAIN, saved)

if __name__ == "__main__":
    main()
