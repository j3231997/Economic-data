#!/usr/bin/env python3
"""Save the live hub page that read_artifact just returned, so build_hub.py --current can use it.

For sessions without the Artifact tool's download: call mcp__claude-artifacts__read_artifact on the
hub first, then run this. It takes the newest copy found in this machine's Claude Code transcripts.

Usage: python3 live_from_transcript.py OUT.html [--max-age-min 60]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

DOC = re.compile(r"<(untrusted-document-\w+)>(.*?)</\1>", re.S)


def texts(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from texts(v)
    elif isinstance(o, list):
        for v in o:
            yield from texts(v)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--max-age-min", type=int, default=60)
    a = ap.parse_args()
    best = ("", "")
    for f in (Path.home() / ".claude" / "projects").rglob("*"):
        if f.suffix not in (".jsonl", ".txt", ".json") or not f.is_file():
            continue
        for line in f.open(encoding="utf-8", errors="replace"):
            if "const HUB = " not in line or "untrusted-document-" not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = rec.get("timestamp", "") if isinstance(rec, dict) else ""
            for t in texts(rec):
                for _, doc in DOC.findall(t):
                    if 'const HUB = {"groups"' in doc and "</html>" in doc and ts > best[0]:
                        best = (ts, doc)
    if not best[0]:
        raise SystemExit("No hub page found in the transcripts; call read_artifact on the hub first")
    age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(best[0].replace("Z", "+00:00"))).total_seconds() / 60
    if age > a.max_age_min:
        raise SystemExit(f"Newest copy is {age:.0f} minutes old; call read_artifact on the hub again")
    Path(a.out).write_text(best[1], encoding="utf-8")
    print(f"Wrote {a.out} (read {age:.0f} min ago)")


if __name__ == "__main__":
    main()
