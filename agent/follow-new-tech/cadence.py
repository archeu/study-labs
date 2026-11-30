"""这门课用到的包，最近 90 天在 PyPI 上各发了多少个版本。只读 PyPI 的公开 JSON。

    python3 agent/follow-new-tech/cadence.py
"""
import json, urllib.request, datetime as dt
END = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
for pkg in ["mcp", "anthropic", "langgraph", "langchain-core", "trl", "transformers", "vllm", "fastapi", "pydantic"]:
    try:
        d = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=20))
    except Exception as e:
        print(pkg, "ERR", e); continue
    times = []
    for ver, files in d["releases"].items():
        if files:
            t = min(dt.datetime.fromisoformat(f["upload_time_iso_8601"].replace("Z", "+00:00")) for f in files)
            times.append((t, ver))
    n90 = sum(1 for t, _ in times if (END - t).days <= 90 and t <= END)
    last = max(times)
    print(f"{pkg:15} 最新 {d['info']['version']:12} 90天内 {n90:3} 个版本  最近一次 {last[0].date()}")
