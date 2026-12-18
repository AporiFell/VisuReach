"""Fail closed on mismatched ordered projections, proof or a partial worker.

Run in a checkout with Python 3.12. Only sanitized worker receipts are accepted.
"""
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
COUNTS = {"298":1156, "381":8112, "644":76185}
NAMES = {"298":"4ZK-m01XSQ8","381":"GWNzRtKzIRA","644":"EVBCLAaflaw"}
PINS = json.loads((HERE.parent/"uro-03/academic/videomme_media_hashes.json").read_bytes())["sha256"]
FIELDS = ("wall","cpu","rss","pss","disk","decoded")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def lines(path):
    return [json.loads(row) for row in path.read_bytes().splitlines()]


def rounds(run):
    return [e for e in run["events"] if e["kind"]=="round"]


def summarize(run):
    e = run["events"]
    prep, proof, done = e[0],e[2],e[-1]
    n = len(e)-3
    case,lane = run["case"],run["lane"]
    require(run["status"]=="complete" and done["kind"]=="done" and
            n == (12 if case=="298" or lane in "DE" else 10), "censored/missing rounds")
    require(prep["frames"]==COUNTS[case] and prep["source"]["sha256"]==PINS[NAMES[case]]
            and prep["bindings"]["ew"]=="323df669bb806984e18c25b3a75756504d646491"
            and prep["bindings"]["cv_threads"]==1, "binding")
    require(proof["kind"]=="proof" and proof["proof"]["observations"]==2 and
            len(set(proof["proof"]["seals"]))==2, "missing proof")
    rows = rounds(run)
    require([x["k"] for x in rows]==list(range(1,n+1)) and
            all(x["receipt"]["outside"]=="NOT_COMPUTED" and
                x["receipt"]["evidence"]=="NOT_OBSERVED" for x in rows), "scope")
    require(rows[6]["findings"]==COUNTS[case]-1 and rows[6]["query"][0]=="dacf",
            "incomplete adjacent scan")
    require(done["analysis"]["decoder_log_missing"]==0 and
            sum(x["decode"]["decoded_confirmed"] for x in [prep]+rows)==
            done["analysis"]["decoded_confirmed"], "missing decoder logs")
    # Primary end point is common across all four policies. For the short
    # source only, all five also perform the same two extra queries.
    stop = 12 if case=="298" else 10
    usage = run["sampled"] if stop==n else run["prefix_sample"]
    end = rows[stop-1]["cumulative"]
    first = rows[0]["cumulative"]["wall"]
    counters = prep["counters"]
    if lane=="A":
        require(counters["matches_frozen"] and counters["full_verified"],"A baseline mismatch")
        # The outer directory walk counts both paths to the same retained inode
        # while the inner supervisor is alive. Report its unique-file meter.
        usage = dict(usage,disk=counters["disk_peak_bytes"])
    decoded = counters.get("analysis_ffmpeg_decoded",0)+sum(
        x["decode"]["decoded_confirmed"] for x in [prep]+rows[:stop])
    measurements = [x["cost"]["wall"] for x in rows]
    elapsed = [proof["cumulative"]["wall"]]+[x["cumulative"]["wall"] for x in rows[1:]]
    require(all(a<b for a,b in zip(elapsed,elapsed[1:])) and first<elapsed[0],"invalid timing")
    return dict(prepare=prep["cost"]["wall"],first_result=first,
                first_pixel_proof=elapsed[0],first_semantic_proof=None,
                proof_decoded=proof["proof"].get("decoded_total"),
                first_nonempty_relation=next((x["k"] for x in rows
                    if x["query"][0] in ("R0","R1","R3","R4","E") and x["findings"]),None),
                through=stop,wall=end["wall"],cpu=end["cpu"],
                rss=usage["rss"],pss=usage["pss"],disk=usage["disk"],decoded=decoded,
                cumulative=elapsed,latency=measurements,median_2_10=median(measurements[1:10]),
                roots_reused=sum(x["receipt"]["accounting"].get("reused",0) for x in rows[:stop]),
                counters=rows[stop-1]["counters"])


def compare(case,root):
    runs = lines(root/(case+".jsonl"))
    items={r["lane"]:r for r in runs}
    require(len(items)==len(runs) and set(items)==set("ABCDE" if case=="298" else "BCDE"),
            "missing or duplicate arm")
    ref=items["B"]
    def proofs(run):
        p=run["events"][2]["proof"]
        return [p[k] for k in ("seals","verdicts","fraction_channel_delta_at_least_20","answer_scope")]
    def key(row):
        return row["query"],row["result"],row["findings"]
    checks={}
    for lane,r in items.items():
        require(r["case"]==case and r["events"][0]["clock"]==ref["events"][0]["clock"]
                and proofs(r)==proofs(ref), "wrong clock or original proof")
        data = summarize(r)
        require([key(x) for x in rounds(r)[:data["through"]]]==[key(x) for x in rounds(ref)],
                "ordered projection mismatch "+case+lane)
        checks[lane]=data
    if case!="298":
        extra=lines(root/("ref"+case+".jsonl"))
        require(len(extra)==2, "missing independent follow-up")
        for lane in "DE":
            for u,v in zip(rounds(items[lane])[10:],extra,strict=True):
                require(u["k"]==v["k"] and v["case"]==case and u["query"]==v["query"] and
                        u["result"]==v["result"],"follow-up mismatch")
    # A includes the full host contract and additional verification. Never
    # rank it as if it produced only the scoped protocol.
    def dominates(x,y,fields):
        return all(x[k]<=y[k] for k in fields) and any(x[k]<y[k] for k in fields)
    def front(fields):
        return [k for k in "BCDE" if not any(dominates(checks[o],checks[k],fields)
                                              for o in "BCDE" if o!=k)]
    def crossing(a,b):
        p,q=checks[a],checks[b]
        n=p["through"]
        delta=[y-x for x,y in zip(p["cumulative"][:n],q["cumulative"][:n],strict=True)]
        return dict(preparation_premium=p["prepare"]-q["prepare"],net_s=delta,
                    first_ahead=next((i+1 for i,x in enumerate(delta) if x>0),None),
                    sustained_through_end=next((i+1 for i in range(n) if min(delta[i:])>0),None))
    return dict(lanes=checks,wall_pss=front(("wall","pss")),all_resources=front(FIELDS),
                savings={a+"-vs-"+b:crossing(a,b) for a,b in ("CB","DB","DC","EB","EC","ED")})


def chart(data):
    colors=dict(B="#637487",C="#2563bd",D="#097760",E="#bb5427")
    pieces=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 450" role="img">',
            '<title>Measured cumulative wall seconds by round including first proof</title>',
            '<rect width="1080" height="450" fill="white"/>',
            '<g font-family="DejaVu Sans,sans-serif" fill="#142a40">',
            '<text x="30" y="36" font-size="21" font-weight="bold">Cumulative wall time (s)</text>']
    for i,(k,v) in enumerate(colors.items()):
        x=535+132*i
        pieces.append(f'<path d="M{x} 30h23" stroke="{v}" stroke-width="3"/>')
        label={"B":"B scoped","C":"C handoff","D":"D basic","E":"E extended"}[k]
        pieces.append(f'<text x="{x+29}" y="35" font-size="13">{label}</text>')
    for j,(case,scale) in enumerate(zip(COUNTS,(80,50,270))):
        x0=53+355*j
        lanes=data[case]["lanes"]
        n=lanes["B"]["through"]
        scale=max(scale,10*(1+int(max(lanes[k]["wall"] for k in colors)/10)))
        def xy(i,y):
            return x0+i*273/(n-1),357-247*y/scale
        pieces.append(f'<text x="{x0}" y="83" font-size="17" font-weight="bold">Video-MME #{case}</text>')
        for y in range(5):
            _,py=xy(0,y*scale/4)
            pieces += [f'<path d="M{x0} {py}h273" stroke="#dfe6ef"/>',
                       f'<text x="{x0-7}" y="{py+4}" text-anchor="end" font-size="11">{y*scale/4:g}</text>']
        for i in range(n):
            x,_=xy(i,0)
            pieces.append(f'<text x="{x}" y="377" text-anchor="middle" font-size="11">{i+1}</text>')
        for k,c in colors.items():
            points=[xy(i,t) for i,t in enumerate(lanes[k]["cumulative"][:n])]
            line=" ".join(f"{x:.2f},{y:.2f}" for x,y in points)
            pieces.append(f'<polyline fill="none" stroke="{c}" stroke-width="2.4" points="{line}"/>')
            pieces.extend(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{c}"/>' for x,y in points)
    pieces += ['<text x="30" y="419" font-size="13">Round 1 includes independent original verification. Round 7 requests a full DACF scan. Different vertical scales. One run per policy.</text>','</g></svg>']
    return "\n".join(pieces)+"\n"


def main(root,write):
    data={case:compare(case,root) for case in COUNTS}
    for file,value in (("summary.json",json.dumps(data,indent=2,allow_nan=False)+"\n"),
                       ("cumulative.svg",chart(data))):
        path=root/file
        if write:
            path.write_text(value)
        else:
            require(path.read_text()==value,"derived result changed")
    print("All scoped results, clock and fixed original proofs matched.")


if __name__=="__main__":
    main(HERE/"results","--write" in sys.argv)
