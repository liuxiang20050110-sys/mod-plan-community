#!/usr/bin/env python3
"""approved / withdrawn 标签触发的社区自动上架与撤回脚本。

- approved：下载附件 → 校验 ZIP/SHA-256/manifest → 按作者命名空间生成 remoteId →
  更新 index.json（schemaVersion 2，含分类/标签/发布日期）→ 索引护栏校验 →
  生成 Pages 详情页 → 提交推送 → 评论并关闭 Issue。
- withdrawn：把对应条目标记 withdrawn=true（App 隐藏，不删除文件与已安装模块）。
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate_index  # noqa: E402
import build_pages  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY", "liuxiang20050110-sys/mod-plan-community")
OWNER, REPO_NAME = REPO.split("/")
TOKEN = os.environ["GH_TOKEN"]
ISSUE = int(os.environ["ISSUE_NUMBER"])
LABEL = os.environ.get("LABEL_NAME", "approved")
API = f"https://api.github.com/repos/{REPO}"
HDRS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "User-Agent": "mod-plan-community-bot",
}
VALID_CATEGORIES = {"writing", "fitness", "study", "productivity", "starter", "sample", "other"}


def api_json(path, payload=None, method="GET"):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, headers=HDRS, method=method)
    with urllib.request.urlopen(req) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def comment(text):
    api_json(f"/issues/{ISSUE}/comments", {"body": text}, "POST")


def add_label(name):
    try:
        api_json(f"/issues/{ISSUE}/labels", {"labels": [name]}, "POST")
    except Exception:
        pass


def close(state_reason):
    api_json(f"/issues/{ISSUE}", {"state": "closed", "state_reason": state_reason}, "PATCH")


def fail(text):
    comment(text + "\n\n修改后请重新打上 `approved` 标签，我会再次尝试自动上架。")
    add_label("needs-changes")
    sys.exit(1)


def commit_and_push(message, files):
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "github-actions[bot]@users.noreply.github.com"], check=True)
    subprocess.run(["git", "add", *files], check=True)
    subprocess.run(["git", "commit", "-m", message], check=True)
    push = subprocess.run(
        ["git", "push", f"https://x-access-token:{TOKEN}@github.com/{REPO}.git", "HEAD:main"],
        capture_output=True, text=True,
    )
    if push.returncode != 0:
        fail("自动上架推送失败：`" + push.stderr[-400:] + "`")


issue = api_json(f"/issues/{ISSUE}")
body = issue.get("body") or ""
title = issue.get("title") or ""


def field(label_name):
    m = re.search(rf"\|\s*{re.escape(label_name)}\s*\|\s*`?([^`|\n]+)`?\s*\|", body)
    return m.group(1).strip() if m else ""


def namespace_remote_id(mod_id: str, author: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", author.lower()).strip("-")[:24]
    if slug:
        candidate = f"{slug}-{mod_id}"
    else:
        digest = hashlib.sha256(author.encode("utf-8")).hexdigest()[:10]
        candidate = f"u{digest}-{mod_id}"
    return candidate[:64].strip("-")


# ── 撤回分支 ────────────────────────────────────────────────
if LABEL == "withdrawn":
    target = field("remoteId") or re.sub(r"^\[撤回\]\s*", "", title).strip()
    with open("index.json", encoding="utf-8") as f:
        index = json.load(f)
    hit = next((m for m in index.get("mods", []) if m.get("remoteId") == target or m.get("modId") == target), None)
    if hit is None:
        comment(f"未找到要撤回的条目：`{target}`。请在 Issue 表格中填写 `remoteId`。")
        sys.exit(0)
    hit["withdrawn"] = True
    index["updatedAt"] = date.today().isoformat()
    with open("index.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
        f.write("\n")
    if validate_index.check() != 0:
        subprocess.run(["git", "checkout", "--", "index.json"], check=True)
        comment("撤回后索引护栏校验失败，已回滚。")
        sys.exit(1)
    build_pages.main()
    commit_and_push(f"chore: withdraw {hit['remoteId']} (issue #{ISSUE})", ["index.json", "site"])
    comment(f"✅ 已撤回 **{hit['name']}**（`{hit['remoteId']}`）：社区列表不再展示，已安装用户不受影响。")
    close("completed")
    sys.exit(0)

# ── 上架分支 ────────────────────────────────────────────────
mod_id = field("modId")
name = field("名称") or re.sub(r"^\[分享\]\s*", "", title).strip()
version = field("版本") or "1.0.0"
author = field("作者") or ""
expected_sha = field("SHA-256").strip().lower()
category = field("分类").strip().lower()
if category not in VALID_CATEGORIES:
    category = "other"
if author.startswith("（请填写"):
    author = ""
m = re.search(r"### 简介\s*\n+(.*?)(?=\n### |\Z)", body, re.S)
description = m.group(1).strip() if m else ""
raw_tags = field("标签")
tags = [t.strip() for t in re.split(r"[,，、\s]+", raw_tags) if t.strip() and not t.startswith("（")]
tags = [t for t in tags if t != "可选，逗号分隔，如"][:5]

if not mod_id or not re.fullmatch(r"[a-z0-9][a-z0-9\-_]{1,63}", mod_id, re.I):
    fail("无法从提交单解析出有效的 modId（mod 信息表格首行）。请补充后重新打 approved 标签。")

links = re.findall(r"https://github\.com/user-attachments/(?:assets|files)/[^\s\)\"\>]+", body)
if not links:
    fail("未在提交单中找到 .mod 附件。请把导出的 .mod 文件拖入 Issue 附件区后，重新打 approved 标签。")
attach = next((u for u in links if u.lower().endswith(".mod")), links[0])

try:
    req = urllib.request.Request(attach, headers=HDRS)
    with urllib.request.urlopen(req) as resp:
        data = resp.read()
except urllib.error.HTTPError as e:
    fail(f"附件下载失败（HTTP {e.code}）。请确认附件上传成功后重新打 approved 标签。")
if len(data) < 4 or data[:2] != b"PK":
    fail("附件不是有效的 .mod 包（应为 ZIP 格式）。")

sha = hashlib.sha256(data).hexdigest()
if expected_sha and expected_sha != sha:
    fail(f"SHA-256 校验不匹配：提交单声明 `{expected_sha}`，附件实际 `{sha}`。请确认附件与提交单对应。")

try:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
except Exception:
    fail("包内缺少可解析的 manifest.json，无法确认 modId。请用标准样板重新打包。")
pkg_mod_id = str(manifest.get("modId", "")).strip()
if pkg_mod_id != mod_id:
    fail(f"modId 不一致：提交单为 `{mod_id}`，包内 manifest 为 `{pkg_mod_id}`。请修正后重新提交。")

remote_id = namespace_remote_id(mod_id, author)
with open("index.json", encoding="utf-8") as f:
    index = json.load(f)
index["schemaVersion"] = 2
mods_list = index.get("mods", [])
entry = {
    "remoteId": remote_id,
    "modId": mod_id,
    "name": name or mod_id,
    "author": author,
    "version": version,
    "description": description,
    "file": f"mods/{remote_id}.mod",
    "sourceKind": "COMMUNITY",
    "checksumSha256": sha,
    "sizeBytes": len(data),
    "minAppVersion": manifest.get("minAppVersion", "1.0.0"),
    "schemaVersion": manifest.get("schemaVersion", 1),
    "tags": tags,
    "publishedAt": date.today().isoformat(),
    "favoriteCount": 0,
    "category": category,
    "withdrawn": False,
    "detailUrl": f"https://{OWNER}.github.io/{REPO_NAME}/mods/{remote_id}/",
}
pos = next((i for i, it in enumerate(mods_list) if it.get("remoteId") == remote_id), None)
if pos is not None and mods_list[pos].get("checksumSha256") == sha:
    comment(f"内容与现有条目相同（SHA-256 一致：`{sha}`），无需重复上架：`{remote_id}`")
    close("not_planned")
    sys.exit(0)
if pos is not None:
    mods_list[pos] = entry
else:
    mods_list.append(entry)
index["mods"] = mods_list
index["updatedAt"] = date.today().isoformat()
with open("index.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(index, f, ensure_ascii=False, indent=2)
    f.write("\n")
os.makedirs("mods", exist_ok=True)
with open(f"mods/{remote_id}.mod", "wb") as f:
    f.write(data)

# 护栏：坏索引绝不覆盖线上正常索引
if validate_index.check() != 0:
    subprocess.run(["git", "checkout", "--", "index.json"], check=True)
    fail("上架后索引护栏校验失败，已回滚 index.json。")
build_pages.main()

commit_msg = f"community: publish {remote_id} v{version} (from issue #{ISSUE})"
commit_and_push(commit_msg, ["index.json", f"mods/{remote_id}.mod", "site"])
comment(
    f"✅ 已自动上架 **{name or mod_id}**（modId `{mod_id}` / remoteId `{remote_id}`，"
    f"分类 `{category}`，v{version}，SHA-256 `{sha}`）。\n\n"
    f"提交：`{commit_msg}`\n\n"
    "详情页与评论区已生成；稍后应用的「模块 → 社区」即可看到（CDN 缓存可能有几分钟延迟）。"
)
close("completed")
print(f"published {remote_id} from issue #{ISSUE}")
