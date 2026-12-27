"""Run with: python3 test_poke_herdr.py"""
import json, tempfile
import poke_herdr as p

def row(role, **block):
    return json.dumps({"type": role, "message": {"content": [block]}}).encode() + b"\n"

def use(i, name, **args):
    return row("assistant", type="tool_use", id=i, name=name, input=args)

def result(i, error=False):
    return row("user", type="tool_result", tool_use_id=i, is_error=error)

t = p.Trainer("seed")
t.status = "working"
with tempfile.NamedTemporaryFile(suffix=".jsonl") as f:
    t.path = f.name
    # history: one finished call, one still running, one half-written line
    late = result("b", True)
    f.write(use("a", "Edit", file_path="/x/app.py") + result("a") + use("b", "Bash", command="pytest") + late[:20])
    f.flush()
    t.tail()
    assert [e.work for e in t.queue] == ["pytest"] and t.score["catch"] == 1 and len(t.log) == 1
    f.write(late[20:])
    f.flush()
    t.tail()
    assert t.queue[0].ok is False and t.score["battle"] == 0 and len(t.log) == 2

# every kind of encounter plays to the end and draws at the requested size
now = 0.0
for i, tool in enumerate(["Edit", "Bash", "Read", "Agent", "WebSearch"] * 2):
    t.feed(use(str(i), tool, description="x"))
    t.feed(result(str(i), error=i > 4))
    while t.queue or t.current:
        now += .125
        assert now < 500, "encounter never finished"
        t.update(.125, now)
        assert len(p.lane(t, 90, 20, now)) == 20

# an interrupted call must not strand the trainer
t.feed(use("z", "Bash", command="sleep 999"))
t.status = "idle"
for _ in range(200):
    now += .125
    t.update(.125, now)
assert t.current is None and not t.open

for junk in (b"nope", b"[]", b'{"type":"user","message":null}', b'{"type":"user","message":{"content":[1]}}'):
    t.feed(junk)
assert p.clean("\x1b[31mred\x1b]0;x\x07") == "red ]0;x"
assert p.Trainer("seed").sprite == t.sprite
for key in p.species():
    assert len(p.frames(key)) >= 6, key
    p.frames(key, True)
for key in p.trainers():
    assert len(p.frames(key)) == 9, key
print("ok:", len(p.species()), "species,", len(p.trainers()), "trainers")
