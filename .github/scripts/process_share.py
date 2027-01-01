#!/usr/bin/env python3
"""approved 标签触发的自动上架：下载附件 → 校验 → 更新 index.json → 提交 → 关闭 Issue。"""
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

REPO = os.environ.get("GITHUB_REPOSITORY", "liuxiang20050110-sys/mod-plan-community")
TOKEN = os.environ["GH_TOKEN"]
ISSUE = int(os.environ["ISSUE_NUMBER"])
API = f"https://api.github.com/repos/{REPO}"
HDRS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "User-Agent": "mod-plan-community-bot",
}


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


issue = api_json(f"/issues/{ISSUE}")
body = issue.get("body") or ""
title = issue.get("title") or ""


def field(label_name):
    m = re.search(rf"\|\s*{re.escape(label_name)}\s*\|\s*`?([^`|\n]+)`?\s*\|", body)
    return m.group(1).strip() if m else ""


mod_id = field("modId")
name = field("名称") or re.sub(r"^\[分享\]\s*", "", title).strip()
version = field("版本") or "1.0.0"
author = field("作者") or ""
expected_sha = field("SHA-256").strip().lower()
if author.startswith("（请填写"):
    author = ""
m = re.search(r"### 简介\s*\n+(.*?)(?=\n### |\Z)", body, re.S)
description = m.group(1).strip() if m else ""

if not mod_id or not re.fullmatch(r"[a-z0-9][a-z0-9\-_]{1,63}", mod_id, re.I):
    fail("无法从提交单解析出有效的 modId（mod 信息表格首行）。请补充后重新打 approved 标签。")

# 1. 找附件（支持 assets/files 两种 user-attachments 形态；优先 .mod 后缀）
links = re.findall(r"https://github\.com/user-attachments/(?:assets|files)/[^\s\)\"\>]+", body)
if not links:
    fail("未在提交单中找到 .mod 附件。请把导出的 .mod 文件拖入 Issue 附件区后，重新打 approved 标签。")
attach = next((u for u in links if u.lower().endswith(".mod")), links[0])

# 2. 下载
try:
    req = urllib.request.Request(attach, headers=HDRS)
    with urllib.request.urlopen(req) as resp:
        data = resp.read()
except urllib.error.HTTPError as e:
    fail(f"附件下载失败（HTTP {e.code}）。请确认附件上传成功后重新打 approved 标签。")
if len(data) < 4 or data[:2] != b"PK":
    fail("附件不是有效的 .mod 包（应为 ZIP 格式）。")

# 3. SHA-256 校验
sha = hashlib.sha256(data).hexdigest()
if expected_sha and expected_sha != sha:
    fail(f"SHA-256 校验不匹配：提交单声明 `{expected_sha}`，附件实际 `{sha}`。请确认附件与提交单对应。")

# 4. manifest 校验（modId 一致性）
try:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
except Exception:
    fail("包内缺少可解析的 manifest.json，无法确认 modId。请用标准样板重新打包。")
pkg_mod_id = str(manifest.get("modId", "")).strip()
if pkg_mod_id != mod_id:
    fail(f"modId 不一致：提交单为 `{mod_id}`，包内 manifest 为 `{pkg_mod_id}`。请修正后重新提交。")

# 5. 更新 index.json 与 mods/
with open("index.json", encoding="utf-8") as f:
    index = json.load(f)
mods_list = index.get("mods", [])
entry = {
    "remoteId": mod_id,
    "modId": mod_id,
    "name": name or mod_id,
    "author": author,
    "version": version,
    "description": description,
    "file": f"mods/{mod_id}.mod",
    "sourceKind": "COMMUNITY",
    "checksumSha256": sha,
    "sizeBytes": len(data),
    "minAppVersion": manifest.get("minAppVersion", "1.0.0"),
    "schemaVersion": manifest.get("schemaVersion", 1),
}
pos = next((i for i, it in enumerate(mods_list) if it.get("remoteId") == mod_id), None)
if pos is not None and mods_list[pos].get("checksumSha256") == sha:
    comment(f"内容与现有条目相同（SHA-256 一致：`{sha}`），无需重复上架：`{mod_id}`")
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
with open(f"mods/{mod_id}.mod", "wb") as f:
    f.write(data)

# 6. 提交并推送
subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
subprocess.run(["git", "config", "user.email", "github-actions[bot]@users.noreply.github.com"], check=True)
subprocess.run(["git", "add", "index.json", f"mods/{mod_id}.mod"], check=True)
commit_msg = f"community: publish {mod_id} v{version} (from issue #{ISSUE})"
subprocess.run(["git", "commit", "-m", commit_msg], check=True)
push = subprocess.run(
    ["git", "push", f"https://x-access-token:{TOKEN}@github.com/{REPO}.git", "HEAD:main"],
    capture_output=True, text=True,
)
if push.returncode != 0:
    fail("自动上架推送失败：`" + push.stderr[-400:] + "`")

comment(
    f"✅ 已自动上架 **{name or mod_id}**（modId `{mod_id}`，v{version}，SHA-256 `{sha}`）。\n\n"
    f"提交：`{commit_msg}`\n\n"
    "稍后应用的「模块 → 社区」精选列表即可看到（jsDelivr CDN 缓存可能有几分钟延迟）。"
)
close("completed")
print(f"published {mod_id} from issue #{ISSUE}")
