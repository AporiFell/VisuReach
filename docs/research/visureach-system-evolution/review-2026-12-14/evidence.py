"""Strict research node codec and conservative replay of attested legacy bytes."""
from fractions import Fraction
import json
import unicodedata
from jsonschema import Draft202012Validator
from lab import HERE, digest, require

schema = json.loads((HERE/'evidence.schema.json').read_bytes())
Draft202012Validator.check_schema(schema)
validator = Draft202012Validator(schema)


def unique(items):
    require(len(dict(items)) == len(items), 'duplicate_key')
    return dict(items)


def canonical(x):
    def check(v):
        if isinstance(v, dict):
            for k, val in v.items():
                check(k)
                check(val)
        elif isinstance(v, list):
            for child in v:
                check(child)
        elif isinstance(v, str):
            require(unicodedata.is_normalized('NFC', v) and
                    all(c.isprintable() for c in v), 'text')
        else:
            require(v is None or type(v) is int, 'integer_only')
    check(x)
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def identity(node):
    data = canonical(node)
    require(validator.is_valid(node), 'schema')
    t = Fraction(node['base'])
    require(node['base'] == f'{t.numerator}/{t.denominator}', 'base')
    return digest(b'mie.node.v2\0'+data)


def roots(graph):
    done = {}
    active = set()

    def visit(k):
        require(k in graph, 'orphan')
        require(k not in active, 'cycle')
        if k in done:
            return done[k]
        active.add(k)
        n = graph[k]
        kind = n['operation']
        parents = [p['node'] for p in n['parents']]
        require(len(parents) == {'original': 0, 'pair': 2}.get(kind, 1), 'arity')
        result = set()
        for p in parents:
            result.update(visit(p))
            require(all(graph[p][f] == n[f] for f in ('source','revision','domain')), 'scope')
            if kind != 'pair':
                require(all(graph[p][f] == n[f] for f in
                            ('stream','segment','sequence','pts','base','duration','mapping')), 'frame')
        require(n['inputs'] == ([graph[p]['output'] for p in parents] or [n['revision']]), 'inputs')
        require(identity(n) == k, 'identity')
        if not parents:
            result.add(tuple(n[f] for f in ('source','revision','stream','segment','sequence','pts','base')))
        done[k] = result
        active.remove(k)
        return result
    return set().union(*(visit(k) for k in graph))


def counts(graph, clusters, deliveries):
    known = {clusters.get(n['revision']) for n in graph.values()}
    require(all(k in graph for k in deliveries), 'delivery')
    return dict(objects=len(graph), visual=len(roots(graph)),
                clusters='UNKNOWN' if None in known else len(known), deliveries=len(deliveries))


def bind_import(raw, node, clock, validated, graph):
    """Bind a trusted synthetic legacy envelope to its exact original and OCR sidecars."""
    row = json.loads(raw, object_pairs_hook=unique)
    require(validated["schema"]=="phase2.v1" and row in validated["observations"], "legacy_row")
    roots(graph)
    require(identity(node) in graph, "graph")
    a = row["anchor"]
    require(node["source"]==node["revision"]==row["asset"]==validated["source"] and
            node["base"]==a["time_base"] and all(node[k]==a[k] for k in
            ("stream","pts","duration")), "anchor")
    if row["channel"]=="visual":
        require(node["operation"]=="original" and row["raw"]["source_frame"]==node["sequence"]
                and node["output"]==row["payload"]["png_sha256"], "visual")
    elif row["channel"]=="ocr":
        require(node["operation"]=="ocr", "ocr")
        visuals=[r for r in validated["observations"] if r["id"]==row["parent"] and r["channel"]=="visual"]
        require(len(visuals)==1 and visuals[0]["anchor"]==a and visuals[0]["asset"]==row["asset"] and
                visuals[0]["payload"]["png_sha256"]==row["raw"]["png_sha256"] and
                visuals[0]["raw"]["source_frame"]==row["raw"]["frame"], "legacy_parent")
        parent = graph[node["parents"][0]["node"]]
        require(node["operation"]=="ocr" and node["output"]==digest(canonical(row["payload"]["items"]))
                and row["raw"]["frame"]==node["sequence"] and parent["operation"]=="original"
                and row["raw"]["png_sha256"]==parent["output"], "ocr")
    else:
        raise ValueError("unsupported_channel")
    return identity(node),digest(raw),digest(canonical(clock))


def project(raw, binding, node, clock):
    """Only restore an unchanged validated legacy import. No constructive down-conversion."""
    row = json.loads(raw, object_pairs_hook=unique)
    original_node_id, row_sha, clock_sha = binding
    require(digest(raw) == row_sha, "legacy_bytes")
    meta = dict(version='phase2.v1', row_id=row['id'], row_sha=digest(raw),
                imported=original_node_id, candidate=identity(node))
    reason = None
    if len(node['parents'])>1:
        reason = 'multiple_parents'
    elif node['duration'] is None:
        reason = 'unknown_duration'
    elif len({p['segment'] for p in clock})!=1 or node['segment']!=0:
        reason = 'segments'
    elif len(set(p['pts'] for p in clock))!=len(clock):
        reason = 'duplicate_pts'
    elif any(p['pts']>=q['pts'] for p,q in zip(clock,clock[1:])):
        reason = 'nonmonotonic'
    elif node['mapping']!='source.v1' or node['sequence']>=len(clock) or (
            clock[node['sequence']] != dict(segment=0,pts=node['pts'])):
        reason = 'clock'
    elif meta['candidate']!=original_node_id or digest(canonical(clock))!=clock_sha:
        reason = 'changed'
    meta.update(representable=reason is None, reason=reason)
    return meta, raw if reason is None else None
