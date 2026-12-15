"""Fixed research traces. Deliberately no answer labels, adaptive policy or agent."""
from json import dumps

BIG = 4 << 20
TINY = 64 << 10


def cue(name, grid=16, text="change in the image"):
    return dict(algorithm=name, query=dumps(dict(text=text, grid=grid), sort_keys=True),
                limit=4, gap="candidate locations", expect="independent proposals")


def wave(*calls, parallel=False):
    return dict(calls=list(calls), parallel=parallel)


def repeated(name, grid=16, other=16):
    return [wave(cue(name, grid)), wave(cue(name, other, "change in the scene"))]


def joint(grid=16, parallel=False):
    return [wave(cue("prediloom")), wave(cue("delta", grid), cue("ew", grid), parallel=parallel),
            wave(cue("amr", grid)), wave(cue("delta", grid, "a new transition"))]


def case(source, actions, capacity=BIG, suite="core"):
    return dict(source=source, actions=actions, capacity=capacity, suite=suite)


CASES = {
    "single": case("short", [wave(cue("delta"))]),
    "repeat": case("short", repeated("delta")),
    "rebin": case("short", repeated("delta", 16, 17)),
    "joint": case("short", joint()),
    "parallel": case("short", joint(parallel=True)),
    "tiny": case("short", joint(), TINY),
    "intra": case("intra", joint()),
    "dense": case("short", joint(48)),
    "minute": case("minute", joint()),
    "hour": case("hour", repeated("delta"), suite="scale"),
    "source": case("short", [wave(cue("overview")), *joint(),
                     dict(inspect=[dict(call_id="c1", id="0")],
                          gap="nominations are not evidence", expect="original frame"),
                     dict(disclose=dict(images=[dict(call_id="c1", id="0")]))], suite="mcp"),
}


def queries(name, texts, grid=16):
    return dict(algorithm=name, query=dumps(dict(texts=texts, grid=grid), sort_keys=True),
                limit=4*len(texts), gap="visual search", expect="semantic nominations only")


# The generated patterns contain no semantic oracle. These prompts stress actual
# text/image computation, not the factual presence or meaning of any target.
PAIR = ["a red geometric object", "a blue moving shape"]
CASES.update({
    "semantic": dict(case("short", [wave(queries("qcsf", PAIR)),
                                wave(queries("qcsf", [PAIR[0], "a green rectangle"]))], suite="clip"),
                     text_policy="expire_on_group_change"),
    "all": case("short", [wave(cue("overview")),
                 dict(inspect=[dict(call_id="c1", id="0")],
                      gap="nominations are not evidence", expect="original frame"),
                 *joint(), wave(queries("qcsf", PAIR)), wave(queries("events", PAIR)),
                 wave(queries("aks", PAIR)),
                 dict(disclose=dict(images=[dict(call_id="c1", id="0")]))], suite="full"),
})
