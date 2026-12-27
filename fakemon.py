"""Original sprites, drawn from a seed. Frame order and facing match poke_herdr.frames()."""
import colorsys, random, sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

INK = (36, 32, 48)

def _names():
    rng = random.Random("fakemon")
    start = "bram fluv gorb kest lumb mosk nib plon quor rusk snev tarn vusk wimb yort zell drim fenn hask jolb".split()
    end = "alop ekin ibbet odon umble arrow itch osk une ygo erra ift".split()
    return sorted({rng.choice(start) + rng.choice(end) for _ in range(150)})

SPECIES = [f"fakemon/species/{n}" for n in _names()]
TRAINERS = [f"fakemon/trainer/{n}" for n in (
    "ranger hiker scout botanist angler courier stargazer mechanic baker gardener surveyor drummer "
    "librarian skater beekeeper cartographer potter archivist climber sailor astronomer tinkerer").split()]
BERRIES = [f"fakemon/berry/{n}" for n in ("ruby", "amber", "plum", "sky")]

def _hsv(h, s, v):
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))

def _outlined(im):
    alpha = im.getchannel("A")
    edge = alpha
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        moved = Image.new("L", im.size)
        moved.paste(alpha, (dx, dy))
        edge = ImageChops.lighter(edge, moved)
    out = Image.new("RGBA", im.size, INK + (0,))
    out.putalpha(edge)
    out.alpha_composite(im)
    return out

def _canvas(w, h):
    im = Image.new("RGBA", (w, h))
    return im, ImageDraw.Draw(im)

def _species(name, shiny, view, step):
    rng = random.Random(name)
    hue = rng.random() + (.45 if shiny else 0)
    body, shade = _hsv(hue, .58, .92), _hsv(hue + .03, .68, .66)
    belly, accent = _hsv(hue + .06, .2, .98), _hsv(hue + rng.uniform(.3, .6), .7, .92)
    shape = rng.choice(["beast", "biped", "bird", "serpent", "blob"])
    crest, tail = rng.choice(["ears", "horn", "leaf", "round"]), rng.choice(["flame", "leaf", "curl"])
    marks = rng.random() < .6
    im, d = _canvas(32, 32)

    if view == "side":  # facing left
        head = {"beast": (3, 9, 15, 20), "biped": (6, 6, 19, 18), "bird": (6, 7, 17, 17),
                "serpent": (5, 6, 17, 17), "blob": (6, 11, 25, 28)}[shape]
        trunk = {"beast": (8, 15, 25, 26), "biped": (10, 15, 22, 28), "bird": (9, 13, 24, 26),
                 "serpent": (7, 21, 26, 29), "blob": (6, 11, 25, 28)}[shape]
        tx, ty = trunk[2] - 2, trunk[1] + 4
        if tail == "flame":
            d.polygon([(tx, ty + 3), (tx + 5, ty - 7 - step), (tx + 6, ty + 1)], fill=accent)
        elif tail == "leaf":
            d.ellipse((tx, ty - 5 + step, tx + 6, ty + 2 + step), fill=accent)
        else:
            d.arc((tx - 3, ty - 6 + step, tx + 5, ty + 4 + step), 200, 90, fill=shade, width=2)
        if shape == "beast":
            for i, x in enumerate((10, 14, 19, 22)):
                d.rectangle((x - (step and i % 2), 24, x + 2 - (step and i % 2), 29 - (step and i % 2)), fill=shade if i % 2 else body)
        elif shape == "biped":
            d.ellipse((9 - step, 26, 15 - step, 30), fill=shade)
            d.ellipse((16 + step, 26, 22 + step, 30), fill=shade)
        elif shape == "bird":
            for x in (14, 18):
                d.line((x, 25, x - step, 29), fill=accent, width=2)
        elif shape == "serpent":
            d.ellipse((10, 15, 22, 25), fill=shade)
            d.rectangle((9, 13, 15, 22), fill=body)
        d.ellipse(trunk, fill=body)
        d.ellipse((trunk[0] + 3, trunk[1] + 6, trunk[2] - 6, trunk[3]), fill=belly)
        if marks:
            for x in range(trunk[0] + 7, trunk[2] - 2, 4):
                d.line((x, trunk[1] + 1, x + 1, trunk[1] + 4), fill=accent, width=2)
        if shape == "bird":
            d.polygon([(14, 17), (25, 15 - step * 5), (22, 22)], fill=shade)
        if shape == "biped":
            d.line((12, 20, 8, 22 - step), fill=shade, width=2)
        crests = (head[0] + 6, head[2] - 3)
    else:  # facing the viewer
        head = (8, 7 + step, 23, 20 + step) if shape != "blob" else (6, 11 + step, 25, 28)
        if shape == "bird":
            d.polygon([(10, 18), (3, 23 - step * 3), (11, 26)], fill=shade)
            d.polygon([(21, 18), (28, 23 - step * 3), (20, 26)], fill=shade)
        d.ellipse((10, 25, 15, 30), fill=shade)
        d.ellipse((16, 25, 21, 30), fill=shade)
        d.ellipse((9, 16, 22, 28), fill=body)
        d.ellipse((12, 19, 19, 28), fill=belly)
        crests = (head[0] + 3, head[2] - 3)

    top = head[1]
    for i, x in enumerate(crests):
        if crest == "ears":
            d.polygon([(x - 3, top + 4), (x + (2 if i else -2), top - 5), (x + 3, top + 4)], fill=shade)
        elif crest == "round":
            d.ellipse((x - 3, top - 2, x + 3, top + 4), fill=shade)
        elif crest == "horn" and i == 0:
            mid = (crests[0] + crests[1]) // 2 if view == "front" else x
            d.polygon([(mid - 2, top + 2), (mid - 1, top - 6), (mid + 2, top + 2)], fill=belly)
        elif crest == "leaf" and i == 0:
            mid = (crests[0] + crests[1]) // 2
            d.ellipse((mid - 5, top - 4, mid, top + 1), fill=accent)
            d.ellipse((mid, top - 5, mid + 5, top + 1), fill=accent)
    d.ellipse(head, fill=body)
    ey = (head[1] + head[3]) // 2 - 1
    if view == "side":
        if shape == "bird":
            d.polygon([(head[0] - 4, ey + 3), (head[0] + 1, ey), (head[0] + 1, ey + 5)], fill=accent)
        else:
            d.line((head[0] + 1, ey + 5, head[0] + 4, ey + 5), fill=INK)
        eyes = (head[0] + 4,)
    else:
        d.line((14, ey + 5, 17, ey + 5), fill=accent if shape == "bird" else INK, width=2 if shape == "bird" else 1)
        eyes = (head[0] + 4, head[2] - 5)
    for x in eyes:
        d.rectangle((x, ey, x + 1, ey + 3), fill=INK)
        d.point((x, ey), fill=(255, 255, 255))
    return _outlined(im)

def _trainer(name, view, step):
    rng = random.Random(name)
    skin = rng.choice([(255, 220, 184), (236, 188, 144), (196, 140, 100), (140, 92, 68)])
    hair = rng.choice([(72, 48, 40), (40, 40, 56), (208, 152, 72), (176, 72, 48), (216, 216, 224), (96, 136, 184)])
    hue = rng.random()
    shirt, sleeve, trousers = _hsv(hue, .65, .88), _hsv(hue, .7, .66), _hsv(hue + rng.uniform(.3, .7), .45, .5)
    cap, pack = _hsv(hue + rng.choice([0, .5]), .6, .8), _hsv(hue + .4, .55, .7)
    style = rng.choice(["cap", "brim", "bare", "long", "beanie"])
    im, d = _canvas(16, 32)
    stride = {0: 0, 1: 1, 2: -1}[step]
    bob = abs(stride)
    side = view == "side"
    if side:
        d.rectangle((6 + stride * 2, 26, 8 + stride * 2, 30), fill=trousers)
        d.rectangle((8 - stride * 2, 26, 10 - stride * 2, 30 - bob), fill=trousers)
        d.rectangle((10, 20 + bob, 13, 25 + bob), fill=pack)
    else:
        d.rectangle((5, 26, 7, 30 - (stride > 0)), fill=trousers)
        d.rectangle((9, 26, 11, 30 - (stride < 0)), fill=trousers)
    d.rectangle((5, 20 + bob, 11 if not side else 10, 26), fill=shirt)
    if side:
        d.rectangle((7 + stride, 21 + bob, 8 + stride, 25), fill=sleeve)
    else:
        d.rectangle((3, 21 + bob, 4, 25), fill=sleeve)
        d.rectangle((12, 21 + bob, 13, 25), fill=sleeve)
    d.ellipse((2, 9 + bob, 13, 20 + bob), fill=hair)
    if style == "long":
        d.rectangle((9 if side else 2, 14 + bob, 13, 22 + bob), fill=hair)
    if view != "back":
        d.rectangle((3 if side else 4, 14 + bob, 8 if side else 11, 18 + bob), fill=skin)
        for x in ((4,) if side else (5, 10)):
            d.rectangle((x, 15 + bob, x, 16 + bob), fill=INK)
    if style in ("cap", "brim", "beanie"):
        d.pieslice((2, 7 + bob, 13, 19 + bob), 180, 360, fill=cap)
        if style == "brim":
            d.rectangle((1, 12 + bob, 14, 13 + bob), fill=cap)
        elif style == "cap" and side:
            d.rectangle((1, 12 + bob, 5, 13 + bob), fill=cap)
        elif style == "beanie":
            d.rectangle((3, 12 + bob, 12, 13 + bob), fill=(248, 248, 248))
            d.ellipse((6, 5 + bob, 9, 8 + bob), fill=(248, 248, 248))
    return _outlined(im)

def _orb():
    im, d = _canvas(16, 16)
    d.ellipse((3, 5, 12, 14), fill=(64, 176, 184))
    d.chord((3, 5, 12, 14), 0, 180, fill=(248, 232, 176))
    d.polygon([(7, 7), (10, 10), (7, 13), (5, 10)], fill=(248, 160, 56))
    d.point((5, 7), fill=(255, 255, 255))
    return _outlined(im)

def _sign():
    im, d = _canvas(16, 16)
    d.rectangle((7, 10, 8, 14), fill=(112, 76, 48))
    d.polygon([(2, 2), (11, 2), (14, 6), (11, 10), (2, 10)], fill=(200, 152, 92))
    d.line((4, 5, 9, 5), fill=(112, 76, 48))
    d.line((4, 7, 8, 7), fill=(112, 76, 48))
    return _outlined(im)

def _berry(name):
    im, d = _canvas(16, 32)
    colour = _hsv(random.Random(name).random(), .7, .92)
    d.rectangle((7, 22, 8, 30), fill=(112, 76, 48))
    d.ellipse((2, 12, 13, 25), fill=(56, 136, 72))
    d.ellipse((3, 13, 9, 19), fill=(104, 184, 96))
    for x, y in ((4, 19), (9, 15), (9, 21)):
        d.ellipse((x, y, x + 2, y + 2), fill=colour)
    return _outlined(im)

def frames(key, shiny=False):
    if key in SPECIES:
        return [_species(key, shiny, view, step) for view in ("front", "front", "side") for step in (0, 1)]
    if key in TRAINERS:
        return [_trainer(key, view, 0) for view in ("front", "back", "side")] + [
            _trainer(key, view, step) for view in ("front", "back", "side") for step in (1, 2)]
    if key in BERRIES:
        return [_berry(key)] * 6
    return [{"objgfx/misc/item-ball": _orb, "objgfx/misc/wooden-sign": _sign}[key]()]

def export(folder):
    """Write every built-in sprite as PNG strips, in the layout the plugin's sprites folder uses."""
    def save(cut, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            sys.exit(f"{path} already exists; choose an empty folder")
        strip = Image.new("RGBA", (sum(f.width for f in cut), cut[0].height))
        for i, f in enumerate(cut):
            strip.paste(f, (i * f.width, 0))
        strip.save(path)
    for kind, keys in (("species", SPECIES), ("trainers", TRAINERS)):
        for key in keys:
            save(frames(key), Path(folder) / kind / f"{key.split('/')[-1]}.png")
    for key in BERRIES:
        save([_berry(key)], Path(folder) / "berries" / f"{key.split('/')[-1]}.png")
    save([_orb()], Path(folder) / "ball.png")
    save([_sign()], Path(folder) / "sign.png")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: fakemon.py FOLDER")
    export(sys.argv[1])
