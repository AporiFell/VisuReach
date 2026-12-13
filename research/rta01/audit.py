"""Offline ECR-03 B audit. Python 3.14+. No provider access."""
import hashlib
import json
import re
import sys
from compression import zstd
from pathlib import Path

RUN = "T09_real_bottle_flip__B__R1"


def check(ok, what):
    if not ok:
        raise ValueError(what)


def digest(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    body = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    check(not re.search(r'(?i)Bearer\s+\S+|\bsk-[\w-]{16,}|authorization|api[_-]?key|github_pat_', body), "unsafe export")
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(body)


def expand(record):
    parts = record.get("texts", record.get("args"))
    check(len(parts) == len(record["dt"]) + 1, "broken delta run")
    t = record["time0"]
    for dt, part in zip([0, *record["dt"]], parts):
        check(dt >= 0, "clock regression")
        t += dt
        yield [t, part]


def receipts(path):
    for line in path.read_bytes().splitlines():
        item = json.loads(line)
        n = item["notification"]
        if n["method"] == "session.event":
            yield round(item["elapsed_seconds"] * 1000), n["params"]["event"]


def replay(root, archive, private, public):
    private = private.resolve()
    check(not any((p / ".git").exists() for p in [private, *private.parents]), "private output inside repository")
    folder = root / "runs" / RUN
    session, = folder.rglob("session.v4.jsonl.zstd")
    raw = session.read_bytes()
    check(digest(raw) == "ea1453e03e70d8f64ed866de99d45e0e59035e383cb2caf16f8eb87931b9cb7b", "wrong B session")
    header, *events = map(json.loads, zstd.decompress(raw).splitlines())
    result = json.loads((folder / "result.json").read_bytes())
    check(header["id"] == result["session_id"] and result["run_id"] == RUN, "session")
    journal = folder / "sdk-receipts.jsonl"
    check(digest(journal.read_bytes()) == "971e7b3ca288ca2bed8548c4f0589698b868bfca8add30b4d15e020d8df956d9", "wrong journal")
    sdk = list(receipts(journal))
    published = list(receipts(archive / "runs" / RUN / journal.name))
    private.mkdir(mode=0o700, exist_ok=False)
    public.mkdir(parents=True, exist_ok=True)
    index, times, usage, history = [], [], [], []
    prompt_hash = hashlib.sha256(result["prompt_text"].encode()).hexdigest()
    check(prompt_hash == result["prompt_sha256"], "prompt")
    pending = {}
    last_result = None
    for seq, (event, (ms, saved), (other_ms, other)) in enumerate(zip(events, sdk, published, strict=True)):
        kind, data = event["type"], event["data"]
        check(seq == event["seq"] and kind == saved["type"] == other["type"] and ms == other_ms, "journal alignment")
        if kind in ("step/start", "request/header"):
            start, host_start = ms, event["time"]
        if kind == "request/header":
            check(data["header"]["config"] == result["route"], "route")
            data_route = data["header"]["config"]
            schema = digest(data["header"]["tools"])
        if kind in ("system/message", "user/message", "developer/message", "tool/result", "assistant/message"):
            history.append(seq)
        if kind == "assistant/message":
            i = data["step"]
            msg = data["message"]
            blocks = msg["content"]
            stream = data["stream"]
            check(i == len(index)+1 and not pending, "step order")
            check(saved["seq"] == seq and saved["data"]["message"]["id"] == msg["id"], "message")
            for row in (saved, other):
                check(row["data"]["usage"] == data["usage"] and row["data"]["message"]["content"][0] == {"type":"reasoning"} and "stream" not in row["data"], "projection")
            replay_state = msg["source"]["replayState"]
            check(replay_state["response"]["kind"] == "deepseek-messages" and replay_state["blocks"][0]["signature"], "replay")
            deltas = {j: [] for j in range(len(blocks))}
            for c in stream:
                if c["type"] != "chunk":
                    deltas[c["index"]].extend(expand(c))
            for j, block in enumerate(blocks):
                merged = "".join(v for _, v in deltas[j])
                if block["type"] == "tool-call":
                    check(json.loads(merged) == json.loads(block["arguments"]), "tool delta")
                else:
                    check(merged == block["text"], "text delta")
            reasoning = blocks[0]["text"]
            check(blocks[0]["type"] == "reasoning" and reasoning and all(b["type"] != "reasoning" for b in blocks[1:]), "layout")
            reason = stream[-1]["chunk"]["reason"]["kind"]
            check(reason == ("stop" if i == 25 else "tool-calls"), "completion")
            first, last = deltas[0][0][0], deltas[0][-1][0]
            out, end = deltas[1][0][0], deltas[len(blocks)-1][-1][0]
            stamps = [host_start, stream[0]["time"], first, last, out, end, stream[-1]["time"], event["time"]]
            check(stamps == sorted(stamps), "stream order")
            timing = dict(step=i, sdk_start_ms=start, sdk_message_ms=ms, wait_ms=ms-start,
                          after_tools_to_start_ms=None if last_result is None else start-last_result,
                          host_start_epoch_ms=host_start, first_block_ms=stamps[1]-host_start,
                          first_reasoning_ms=first-host_start, last_reasoning_ms=last-host_start,
                          reasoning_span_ms=last-first, transition_ms=out-last,
                          output_kind=blocks[1]["type"], first_output_ms=out-host_start,
                          last_output_ms=end-host_start, output_span_ms=end-out,
                          finish_ms=stamps[-2]-host_start, host_message_ms=stamps[-1]-host_start, tools=[])
            times.append(timing)
            usage.append(dict(step=i, **data["usage"], reasoning_tokens=None, final_text_tokens=None))
            entry = dict(step=i, seq=seq, history_seq_end=seq-1, tool_schema_sha256=schema,
                         reasoning_sha256=digest(reasoning.encode()), codepoints=len(reasoning),
                         reasoning_deltas=len(deltas[0]), output_sha256=digest(blocks[1:]),
                         finish=reason, tools=[])
            index.append(entry)
            detail = dict(run_id=RUN, step=i, history_message_seqs=history[:-1],
                          prompt_sha256=result["prompt_sha256"], blocks=blocks, deltas=deltas,
                          usage=usage[-1], timing=timing, finish=reason, tool_results=[])
        elif kind == "tool/call":
            j = len(entry["tools"])+1
            check(data["callId"] == blocks[j]["id"] and data["step"] == i, "tool order")
            pending[data["callId"]] = (ms, seq, data["name"])
            entry["tools"].append(dict(name=data["name"], call_seq=seq))
        elif kind == "tool/result":
            m = data["message"]
            begin, call, name = pending.pop(m["toolCallId"])
            timing["tools"].append(dict(name=name, start_ms=begin, end_ms=ms, duration_ms=ms-begin))
            ref = next(t for t in entry["tools"] if t["call_seq"] == call)
            ref.update(result_seq=seq, result_sha256=digest(m["content"]), failed=m["isError"])
            detail["tool_results"].append(dict(seq=seq, id=m["toolCallId"], name=name,
                                               blocks=[b["type"] for b in m["content"]], failed=m["isError"]))
            last_result = ms
        elif kind == "step/end":
            check(not pending and len(entry["tools"]) == sum(b["type"]=="tool-call" for b in blocks), "unclosed tool")
            write(private / f"step-{i:02}.json", detail)
    check(len(index)==25 and result["answer"] == blocks[-1]["text"], "final")
    totals = {key: sum(u[key] for u in usage) for key in result["usage"]}
    check(totals == result["usage"], "usage")
    sums = {k:sum(t[k] for t in times) for k in ("wait_ms","first_block_ms","first_reasoning_ms","reasoning_span_ms","transition_ms","output_span_ms","host_message_ms")}
    tools = [t for row in times for t in row["tools"]]
    check(all(a["end_ms"] <= b["start_ms"] for a,b in zip(tools,tools[1:])), "overlap")
    sums["tool_ms"] = sum(t["duration_ms"] for t in tools)
    check(sums["wait_ms"] == round(result["model_wait_seconds"]*1000) and len(tools)==31, "receipt totals")
    sums["wall_ms"] = round(result["wall_seconds"]*1000)
    sums["other_ms"] = sums["wall_ms"]-sums["tool_ms"]-sums["wait_ms"]
    write(public/"REASONING_TRACE_MANIFEST.json", dict(run_id=RUN, route=data_route,
          session_zstd_sha256=digest(raw), journal_sha256=digest(journal.read_bytes()),
          prompt_sha256=prompt_hash, events=len(events), steps=index))
    write(public/"PERFORMANCE_TIMELINE.json", dict(totals=sums, steps=times))
    write(public/"TOKEN_BREAKDOWN.json", dict(totals=totals, steps=usage,
          unavailable={k:None for k in ("reasoning_tokens","mean_reasoning_tokens","reasoning_tokens_per_wall_second",
          "before_tool_tokens","after_tool_tokens","reconfirmation_tokens","claim_formulation_tokens",
          "integration_tokens","local_token_comparison","final_text_tokens")}))
    print(sums, totals)


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
