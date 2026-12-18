"""Read the existing delivery/verifier telemetry after the fixed native proof."""
import inspect
from adaptive import insert_once, seal
import experiment2
from planner import require


def instrument():
    require(seal(experiment2.__file__)=="77c687f44b52124070bd47af53093168079461d336f73b374de73fcdfbefd289",
            "unexpected proof source")
    body = inspect.getsource(experiment2.proof_natural)
    body = insert_once(body, "legs=len(cp.live.stats()[\"decoded\"])", """logs=cp.live.stats()["decoded"]
    legs=len(logs)
    require(legs>=4 and all(x["errors"]==0 and x["decoded"]>0 for x in logs),
            "missing independent decoder counters")""")
    body = insert_once(body, "decoded_legs=legs,", """decoded_legs=legs,
                decoded_total=sum(x['decoded'] for x in logs),""")
    scope = dict(vars(experiment2))
    exec(compile(body,"<fixed native proof with frame counters>","exec"),scope)
    return scope["proof_natural"]


proof_natural = instrument()
