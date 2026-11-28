import collections
import glob
import json
import os
import sys

MEMORY_FAILED = ("not found", "memory tool error", "unknown memory tool", "invalid arguments")


def manifest(path):
    out = {}
    for line in open(path):
        if "=" in line:
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def summarize(run_dir, cap=16384):
    m = manifest(os.path.join(run_dir, "RUN"))
    reqs = [json.loads(l) for l in open(os.path.join(run_dir, "requests.jsonl"))]
    ok = [r for r in reqs if r.get("status") == 200]
    agent = [r for r in ok if (r.get("tools") or 0) > 0]
    states = sorted(glob.glob(os.path.join(run_dir, "loca", "tasks", "*", "state*")))
    t = json.load(open(os.path.join(states[0], "trajectory.json")))
    ev_path = os.path.join(states[0], "eval.json")
    ev = json.load(open(ev_path)) if os.path.exists(ev_path) else {}
    hist = (t.get("conversation") or {}).get("full_messages_history") or t.get("messages", [])
    results = {x.get("tool_call_id"): str(x.get("content", "")) for x in hist if x.get("role") == "tool"}
    calls = [c for x in hist for c in (x.get("tool_calls") or [])]
    names = collections.Counter(c["function"]["name"] for c in calls)
    failed = collections.Counter(c["function"]["name"] for c in calls if c["function"]["name"].startswith("memory_") and any(k in results.get(c.get("id"), "") for k in MEMORY_FAILED))
    last = calls[-1]["function"]["name"] if calls else ""
    start, end = m.get("start", ""), m.get("end", "")
    return {
        "run": os.path.basename(run_dir),
        "state": os.path.basename(os.path.dirname(states[0])),
        "export_dir_set": bool(m.get("stratavell_export_dir")) or os.path.basename(run_dir).startswith("v02export-"),
        "export_file_read": any("work/exports" in (c["function"].get("arguments") or "") for c in calls),
        "success": ev.get("accuracy"),
        "ended": "tool_cap" if len(calls) >= 100 else ("claim_done" if last.startswith("claim_done") else "other"),
        "tool_calls": len(calls),
        "memory_calls": sum(v for k, v in names.items() if k.startswith("memory_")),
        "memory_calls_by_tool": dict(sorted((k, v) for k, v in names.items() if k.startswith("memory_"))),
        "memory_calls_failed": dict(sorted(failed.items())),
        "agent_requests": len(agent),
        "agent_replies_at_output_cap": sum(1 for r in agent if (r.get("completion_tokens") or 0) >= cap),
        "failed_requests": len(reqs) - len(ok),
        "agent_prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in agent),
        "agent_prompt_max": max((r.get("prompt_tokens") or 0 for r in agent), default=0),
        "start": start,
        "end": end,
    }


def main():
    root = os.environ["LOCA_ROOT"]
    for pattern in sys.argv[1:]:
        for d in sorted(glob.glob(os.path.join(root, "work", "runs", pattern))):
            if os.path.exists(os.path.join(d, "requests.jsonl")):
                print(json.dumps(summarize(d)))


if __name__ == "__main__":
    main()
