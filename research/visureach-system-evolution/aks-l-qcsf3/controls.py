"""Hand-constructed judgments testing the contract, NOT model inference or video accuracy."""
from scope import Point, Vote, Binding, HostScope, admit, select, encode, digest, counterfactual


def fixture():
    # Two similar marked objects. The first recurs across cuts; a single-tick transfer
    # at 6 coexists with longer visibility. A run can contain motion of different objects.
    runs = [0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 3, 3]
    points = tuple(Point(i, i*100, group, i == 6, .1 if i == 6 else .3, None)
                   for i, group in enumerate(runs))
    b = Binding(digest("fixture"), 0, (1, 1000), (0, 1200), digest("transfer"),
                digest("injected"), digest(runs), digest([(p.ordinal, p.pts) for p in points]),
                "marked-object-at-transfer", 3)
    return admit(b, points, HostScope(b, b.span))


def run():
    panel = fixture()
    b = panel.binding
    # Independent raw queues from two hypothetical detectors. 5 and 6 are adjacent
    # with the same visual run but cannot be collapsed to a single event.
    appearance, transfer = {0, 1, 2, 6, 10, 11}, {4, 5, 6, 8}
    a = Vote(b, "appearance", (5, 1, 10), frozenset({5, 6}), "shape_uncertain",
             encode(dict(visible=sorted(appearance))))
    y = Vote(b, "motion", (8, 5, 4), frozenset({1}), "below_motion_threshold",
             encode(dict(changes=sorted(transfer))))
    p = panel.add(a).add(y)
    shared = sorted(appearance & transfer)
    # This is a new *positive* dimension, not a global AND filter on the pool.
    joint = Vote(b, "conjunction", tuple(shared), frozenset(), "no_exclusions",
                 encode(dict(parents=[a.role, y.role], cooccur=shared)))
    extension = p.add(joint)
    return dict(type="constructed_judgments_only", candidate_support=len(panel.support),
                simple=select(p, "union"), scoped=select(p, "local"),
                global_A=counterfactual(p, "appearance"), global_B=counterfactual(p, "motion"),
                a_raw=select(p, a.role), b_raw=select(p, y.role),
                address_5=p.inspect(5)["by_role"], address_6=extension.inspect(6)["by_role"],
                new_dimension=select(extension, "local"), still_available=extension.inspect(9)["by_role"],
                before_unchanged=select(p, "local"))


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
