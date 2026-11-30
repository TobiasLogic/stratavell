import collections
import json
import os
import random
import re
import statistics
import sys
from fractions import Fraction
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("SCHEDULE_PREFIX", "v3")
os.environ.setdefault("SCHEDULE_PRIOR", "")
import analyze
import summarize

ROOT = os.environ["LOCA_ROOT"]
A = "trim_files"
S = "stratavell_reasoning"
LANES = ("a", "b")
LIST_STATES = ("SetConfCrDdlS2LEnv", "CourseAssistantS2LEnv")
V2_RUNS = os.environ.get("ANALYZE_V2_RUNS", os.path.join(HERE, "..", "results", "2026-11-29", "loca-v2", "runs.jsonl"))
BOOT = 10000
SEED = 0
RUN_PATH = re.compile(r"work/(runs|exports|offload)(?:/([^/\s\"'\\]+))?")


def lane_files(lane):
    db = os.environ.get(f"V3_DB_{lane.upper()}", os.path.join(ROOT, "work", f"v3-{lane}-stratavell.db"))
    log = os.environ.get(f"V3_LOG_{lane.upper()}", os.path.join(ROOT, "logs", f"nvproxy-v3-{lane}.jsonl"))
    return db, log


def slots():
    out = []
    for lane in LANES:
        for item in json.load(open(os.path.join(HERE, f"order-v3-{lane}.json"))):
            out.append((lane, item["state"], item["strategy"], item["rep"]))
    return out


def cross_run_paths(a):
    sd = analyze.state_dir(a["dir"])
    p = os.path.join(sd, "trajectory.json") if sd else None
    if not p or not os.path.exists(p):
        return []
    t = json.load(open(p))
    hist = (t.get("conversation") or {}).get("full_messages_history") or t.get("messages", [])
    out = set()
    for m in hist:
        for c in m.get("tool_calls") or []:
            for kind, name in RUN_PATH.findall(str(c["function"].get("arguments", ""))):
                if name != a["run"]:
                    out.add(f"{kind}/{name}" if name else kind)
    return sorted(out)


def hypergeom(total, good, draws):
    den = comb(total, draws)
    return {x: Fraction(comb(good, x) * comb(total - good, draws - x), den) for x in range(max(0, draws - (total - good)), min(good, draws) + 1)}


def convolve(p, q):
    out = collections.defaultdict(Fraction)
    for a, pa in p.items():
        for b, qb in q.items():
            out[a + b] += pa * qb
    return out


def per_state(rows, key):
    out = {}
    for st in sorted({r["state"] for r in rows}):
        s = [r[key] for r in rows if r["state"] == st and r["strategy"] == S]
        a = [r[key] for r in rows if r["state"] == st and r["strategy"] == A]
        out[st] = {"stratavell": s, "trim_files": a}
    return out


def stratified_exact(table):
    dist = {0: Fraction(1)}
    expected = Fraction(0)
    observed = 0
    for st, v in table.items():
        ns, na = len(v["stratavell"]), len(v["trim_files"])
        if not ns or not na:
            continue
        ks, ka = sum(v["stratavell"]), sum(v["trim_files"])
        dist = convolve(dist, hypergeom(ns + na, ks + ka, ns))
        expected += Fraction((ks + ka) * ns, ns + na)
        observed += ks
    far = abs(observed - expected)
    p = sum(pr for t, pr in dist.items() if abs(t - expected) >= far)
    return {"observed_stratavell_successes": observed, "expected_under_null": float(expected), "p_two_sided": round(float(p), 6)}


def rate_boot(table):
    states = [st for st, v in table.items() if v["stratavell"] and v["trim_files"]]
    rng = random.Random(SEED)
    diffs = []
    for _ in range(BOOT):
        pick = [states[rng.randrange(len(states))] for _ in states]
        ks = sum(sum(table[s]["stratavell"]) for s in pick)
        ns = sum(len(table[s]["stratavell"]) for s in pick)
        ka = sum(sum(table[s]["trim_files"]) for s in pick)
        na = sum(len(table[s]["trim_files"]) for s in pick)
        diffs.append(ks / ns - ka / na)
    diffs.sort()
    return [round(diffs[int(0.025 * BOOT)], 4), round(diffs[-(int(0.025 * BOOT)) - 1], 4)]


def success(rows, key):
    table = per_state(rows, key)
    ks = sum(sum(v["stratavell"]) for v in table.values())
    ns = sum(len(v["stratavell"]) for v in table.values())
    ka = sum(sum(v["trim_files"]) for v in table.values())
    na = sum(len(v["trim_files"]) for v in table.values())
    higher = lower = tied = 0
    for v in table.values():
        if not v["stratavell"] or not v["trim_files"]:
            continue
        d = statistics.mean(v["stratavell"]) - statistics.mean(v["trim_files"])
        higher += d > 0
        lower += d < 0
        tied += d == 0
    return {
        "stratavell": {"successes": ks, "runs": ns},
        "trim_files": {"successes": ka, "runs": na},
        "difference_runs": ks - ka,
        "rate_difference": round(ks / ns - ka / na, 4) if ns and na else None,
        "rate_difference_bootstrap_95": rate_boot(table),
        "stratified_exact": stratified_exact(table),
        "states": {"stratavell_higher": higher, "stratavell_lower": lower, "tied": tied, "sign_test_p": round(analyze.mcnemar(higher, lower), 6)},
        "per_state": {st: {"stratavell": f"{sum(v['stratavell'])}/{len(v['stratavell'])}", "trim_files": f"{sum(v['trim_files'])}/{len(v['trim_files'])}"} for st, v in table.items()},
        "mixed_states": {name: sorted(st for st, v in table.items() if 0 < sum(v[name]) < len(v[name])) for name in ("stratavell", "trim_files")},
    }


def tokens(rows, key):
    table = per_state(rows, key)
    diffs, by = [], {}
    for st, v in table.items():
        if v["stratavell"] and v["trim_files"]:
            d = statistics.mean(v["stratavell"]) - statistics.mean(v["trim_files"])
            diffs.append(d)
            by[st] = round(d, 1)
    lo, hi = analyze.boot_ci(diffs)
    return {
        "median_difference": round(statistics.median(diffs), 1),
        "mean_difference": round(statistics.mean(diffs), 1),
        "mean_difference_bootstrap_95": [round(lo, 1), round(hi, 1)],
        "differences": by,
        "sign_test": analyze.sign_test(diffs),
    }


def strategy_summary(rs):
    return {
        "runs": len(rs),
        "success_raw": sum(1 for r in rs if r["success"] == 1.0),
        "success_primary": sum(r["success_primary"] for r in rs),
        "success_narrow": sum(r["success_narrow"] for r in rs),
        "ended": dict(collections.Counter(r["ended"] for r in rs)),
        "tool_cap_runs": sum(1 for r in rs if r["ended"] == "tool_cap"),
        "agent_requests": sum(r["agent_requests"] for r in rs),
        "tool_calls": sum(r["tool_calls"] for r in rs),
        "tool_calls_per_agent_request": round(sum(r["tool_calls"] for r in rs) / max(1, sum(r["agent_requests"] for r in rs)), 2),
        "memory_calls": sum(r["memory_calls"] or 0 for r in rs),
        "stratavell_summary_requests": sum(r["stratavell_summary_requests"] for r in rs),
        "median_prompt_tokens_per_run": statistics.median(r["prompt_tokens"] for r in rs),
        "median_agent_prompt_mean": statistics.median(r["agent_prompt_mean"] for r in rs),
        "prompt_tokens": sum(r["prompt_tokens"] for r in rs),
        "completion_tokens": sum(r["completion_tokens"] for r in rs),
        "cached_tokens": sum(r["cached_tokens"] for r in rs),
        "max_agent_prompt": max(r["agent_prompt_max"] for r in rs),
        "max_summary_prompt": max(max(r["stratavell_summary_prompt_max"], r["loca_summary_prompt_max"]) for r in rs),
        "over_target_runs": sum(1 for r in rs if r["agent_prompt_max"] > analyze.TARGET),
        "over_budget_runs": sum(1 for r in rs if max(r["agent_prompt_max"], r["stratavell_summary_prompt_max"], r["loca_summary_prompt_max"]) > analyze.TARGET * analyze.OVER),
        "capped_replies": sum(r["capped_agent_replies"] + r["capped_summary_replies"] for r in rs),
        "failed_requests": sum(sum(r["failed_requests"].values()) for r in rs),
        "minutes": round(sum(r["minutes"] or 0 for r in rs), 1),
        "cost_estimate_usd": analyze.cost(sum(r["prompt_tokens"] for r in rs), sum(r["completion_tokens"] for r in rs), sum(r["cached_tokens"] for r in rs))[0],
    }


def expectations(rows, succ, tok):
    mine = [r for r in rows if r["strategy"] == S]
    listed = [r for r in rows if r["state"] in LIST_STATES]
    exp = {
        "E1": {"met": succ["success_primary"]["difference_runs"] >= 0, "difference_runs": succ["success_primary"]["difference_runs"], "p_two_sided": succ["success_primary"]["stratified_exact"]["p_two_sided"]},
        "E2": {
            "stratavell": sum(r["success_primary"] for r in listed if r["strategy"] == S),
            "trim_files": sum(r["success_primary"] for r in listed if r["strategy"] == A),
            "runs_each": [sum(1 for r in listed if r["strategy"] == S), sum(1 for r in listed if r["strategy"] == A)],
        },
        "E3": {"met": tok["prompt_tokens"]["median_difference"] < 0, "median_difference": tok["prompt_tokens"]["median_difference"]},
        "E4": {"met": all(max(r["agent_prompt_max"], r["stratavell_summary_prompt_max"], r["loca_summary_prompt_max"]) <= analyze.TARGET * analyze.OVER for r in mine), "largest": max((max(r["agent_prompt_max"], r["stratavell_summary_prompt_max"]) for r in mine), default=0)},
    }
    exp["E2"]["met"] = exp["E2"]["stratavell"] >= exp["E2"]["trim_files"]
    if os.path.exists(V2_RUNS):
        old = [r for r in analyze.load_jsonl(V2_RUNS) if r.get("strategy") == "stratavell_export"]
        v2 = statistics.mean(r["stratavell_summary_requests"] for r in old)
        v3 = statistics.mean(r["stratavell_summary_requests"] for r in mine) if mine else None
        oldby = {r["state"]: r["stratavell_summary_requests"] for r in old}
        newby = {st: statistics.mean(r["stratavell_summary_requests"] for r in mine if r["state"] == st) for st in {r["state"] for r in mine}}
        exp["E5"] = {
            "met": v3 is not None and v3 < v2,
            "v3_mean_per_run": round(v3, 2) if v3 is not None else None,
            "v2_mean_per_run": round(v2, 2),
            "states_fewer": sum(1 for st in newby if st in oldby and newby[st] < oldby[st]),
            "states_more": sum(1 for st in newby if st in oldby and newby[st] > oldby[st]),
            "states_same": sum(1 for st in newby if st in oldby and newby[st] == oldby[st]),
        }
    return exp


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    rows, tries, excluded, checks, outside = [], [], [], {}, {}
    for lane in LANES:
        db, log = lane_files(lane)
        analyze.DB, analyze.PROXY_LOG = db, log
        analyze._db.clear()
        lane_tries, chosen = [], []
        for ln, state, strat, rep in slots():
            if ln != lane:
                continue
            a = analyze.attempts(state, strat, rep)
            for x in a:
                x["rep"], x["lane"] = rep, lane
            lane_tries.extend(a)
            valid = [x for x in a if x["void"] is None]
            chosen.append(valid[0] if valid else None)
            if not valid:
                excluded.append(f"{state} {strat} n{rep}")
        if not lane_tries:
            continue
        jobs = analyze.stratavell_jobs() if os.path.exists(db) else []
        owner, summary_log, how = analyze.attribute(lane_tries, jobs)
        lane_rows = []
        for a in chosen:
            if not a:
                continue
            r = analyze.run_metrics(a, owner, summary_log, lane_tries)
            r["lane"], r["rep"] = lane, a["rep"]
            r["cross_run_paths"] = cross_run_paths(a)
            r["success_primary"] = 1 if r["success"] == 1.0 and not r["flagged_registered"] and not r["cross_run_paths"] else 0
            r["success_narrow"] = 1 if r["success"] == 1.0 and not r["flagged_narrow"] and not r["cross_run_paths"] else 0
            lane_rows.append(r)
        first = min(summarize.ts(a["start"]) for a in lane_tries)
        summary_requests = [r for r in summary_log if r["t"] >= first]
        checks[lane] = {
            "stratavell_jobs": len(jobs),
            "jobs_without_run": sum(1 for j in jobs if j["run"] is None),
            "summary_shaped_requests_since_first_run": len(summary_requests),
            "matched_by": dict(how),
            "ambiguous": sum(1 for r in summary_requests if owner.get(round(r["t"], 4)) == "ambiguous"),
            "unmatched": sum(1 for r in summary_requests if owner.get(round(r["t"], 4)) is None),
        }
        outside[lane] = analyze.outside_usage(lane_rows, lane_tries, first) if lane_rows else {}
        with open(os.path.join(out, f"stratavell-jobs-{lane}.jsonl"), "w") as f:
            for j in sorted(jobs, key=lambda j: j["start"]):
                f.write(json.dumps(j) + "\n")
        with open(os.path.join(out, f"proxy-log-{lane}.jsonl"), "w") as f:
            for r in analyze.load_jsonl(log):
                if r["t"] >= first - 600:
                    f.write(json.dumps(r) + "\n")
        rows.extend(lane_rows)
        tries.extend(lane_tries)
    succ = {k: success(rows, k) for k in ("success_primary", "success_narrow")}
    tok = {k: tokens(rows, k) for k in ("prompt_tokens", "agent_prompt_mean")}
    voids = [a for a in tries if a["void"]]
    iso = [r["memory_isolation"] for r in rows if r["memory_isolation"]]
    res = {
        "protocol": "bench/review/protocol-agent-loca-v3.md",
        "difference_sign": "stratavell_reasoning minus trim_files",
        "bootstrap": {"resamples": BOOT, "seed": SEED, "method": "percentile, states resampled with replacement"},
        "target": analyze.TARGET,
        "over_budget_threshold": analyze.TARGET * analyze.OVER,
        "scored_runs": len(rows),
        "excluded_slots": excluded,
        "per_strategy": {s: strategy_summary([r for r in rows if r["strategy"] == s]) for s in (S, A) if any(r["strategy"] == s for r in rows)},
        "success": succ,
        "tokens": tok,
        "expectations": expectations(rows, succ, tok),
        "voids": {
            "total": len(voids),
            "counted": sum(1 for a in voids if a["counted"]),
            "no_model_reply": sum(1 for a in voids if not a["counted"]),
            "by_reason": dict(collections.Counter(a["void"] for a in voids)),
            "counted_runs": [{"run": a["run"], "void": a["void"], "model_replies": a["model_replies"]} for a in voids if a["counted"]],
        },
        "flagged_registered": [{"run": r["run"], "tools": r["flagged_registered"], "success": r["success"]} for r in rows if r["flagged_registered"]],
        "flagged_narrow": [{"run": r["run"], "tools": r["flagged_narrow"], "success": r["success"]} for r in rows if r["flagged_narrow"]],
        "cross_run_paths": [{"run": r["run"], "paths": r["cross_run_paths"], "success": r["success"]} for r in rows if r["cross_run_paths"]],
        "isolation_check": {
            "runs_checked": len(iso),
            "ids_own_session": sum(x["own_session"] for x in iso),
            "ids_other_session": sum(x["other_session"] for x in iso),
            "ids_not_in_database": sum(x["not_in_database"] for x in iso),
        },
        "attribution_check": checks,
        "outside_scored_runs": outside,
        "tokens_total": sum(r["prompt_tokens"] + r["completion_tokens"] for r in rows),
        "first_start": min((r["start"] for r in rows), default=None),
        "last_end": max((r["end"] for r in rows), default=None),
    }
    with open(os.path.join(out, "runs.jsonl"), "w") as f:
        for r in sorted(rows, key=lambda r: r["start"]):
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(out, "attempts.jsonl"), "w") as f:
        for a in sorted(tries, key=lambda a: a["start"]):
            f.write(json.dumps({k: v for k, v in a.items() if k != "dir"}) + "\n")
    json.dump(res, open(os.path.join(out, "analysis.json"), "w"), indent=1)
    analyze.copy_raw(rows, out)
    print(json.dumps({"scored_runs": len(rows), "excluded": len(excluded), "attribution": checks}))


if __name__ == "__main__":
    main()
