#!/usr/bin/env python3
"""定时聚合：从 serverless Worker 拉取匿名收藏计数，写回 index.json 的 favoriteCount。

由 GitHub Actions 每小时触发；无 Worker 配置时静默跳过（保持纯 GitHub 模式可用）。
写回前后均执行索引护栏校验，计数变化才提交（避免无意义 commit）。
"""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_index  # noqa: E402
import build_pages  # noqa: E402


def main():
    worker_url = os.environ.get("FAVORITE_WORKER_URL", "").rstrip("/")
    token = os.environ.get("FAVORITE_COUNT_TOKEN", "")
    if not worker_url or not token:
        print("未配置 FAVORITE_WORKER_URL / FAVORITE_COUNT_TOKEN，跳过聚合")
        return 0
    req = urllib.request.Request(
        f"{worker_url}/counts",
        headers={"X-Count-Token": token, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        counts = json.loads(r.read().decode("utf-8"))
    if not isinstance(counts, dict):
        print("聚合响应格式非法，跳过")
        return 0

    p = Path("index.json")
    doc = json.loads(p.read_text(encoding="utf-8"))
    changed = False
    for m in doc.get("mods", []):
        rid = m.get("remoteId")
        new = max(0, int(counts.get(rid, m.get("favoriteCount", 0))))
        if m.get("favoriteCount") != new:
            m["favoriteCount"] = new
            changed = True
    if not changed:
        print("收藏计数无变化，跳过提交")
        return 0
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if validate_index.check() != 0:
        print("聚合后索引校验失败，回滚")
        subprocess.run(["git", "checkout", "--", "index.json"], check=True)
        return 1
    build_pages.main()
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "github-actions[bot]@users.noreply.github.com"], check=True)
    subprocess.run(["git", "add", "index.json", "site"], check=True)
    commit = subprocess.run(["git", "commit", "-m", "chore: refresh community favorite counts"], capture_output=True, text=True)
    if commit.returncode != 0:
        print("无提交内容")
        return 0
    push = subprocess.run(["git", "push", "origin", "HEAD:main"], capture_output=True, text=True)
    if push.returncode != 0:
        print("推送失败：", push.stderr[-300:])
        return 1
    print("已刷新收藏计数并推送")
    return 0


if __name__ == "__main__":
    sys.exit(main())
