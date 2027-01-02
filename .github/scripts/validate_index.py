#!/usr/bin/env python3
"""社区索引护栏：校验 index.json 完整性、唯一性、分类与最小条目数。

被审核工作流与定时聚合工作流在提交前调用；任一项失败即 exit(1)，
保证坏索引/空索引绝不覆盖线上正常索引（借鉴 dsh-discover-index near-empty guard）。
"""
import json
import re
import sys
from pathlib import Path

MIN_MODS = 3
VALID_CATEGORIES = {"writing", "fitness", "study", "productivity", "starter", "sample", "other"}
HEX64 = re.compile(r"^[0-9a-f]{64}$", re.I)
MOD_ID = re.compile(r"^[a-z0-9-]{3,64}$")


def check(path: str = "index.json") -> int:
    p = Path(path)
    if not p.is_file():
        print("FAIL: index.json 不存在")
        return 1
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"FAIL: index.json 非法 JSON: {e}")
        return 1
    errors = []
    if doc.get("schemaVersion") != 2:
        errors.append("schemaVersion 必须为 2")
    mods = doc.get("mods")
    if not isinstance(mods, list):
        errors.append("mods 必须为数组")
        mods = []
    if len(mods) < MIN_MODS:
        errors.append(f"条目数 {len(mods)} < 下限 {MIN_MODS}（拒绝空索引覆盖）")
    seen = set()
    for i, m in enumerate(mods):
        tag = f"mods[{i}]"
        rid = str(m.get("remoteId", ""))
        if not rid or rid in seen:
            errors.append(f"{tag}: remoteId 缺失或重复 ({rid})")
        seen.add(rid)
        mid = str(m.get("modId", ""))
        if not MOD_ID.match(mid):
            errors.append(f"{tag}: modId 不合法 ({mid})")
        for key in ("name", "author", "file", "publishedAt"):
            if not str(m.get(key, "")).strip():
                errors.append(f"{tag}: 缺少 {key}")
        sha = str(m.get("checksumSha256", ""))
        if not HEX64.match(sha):
            errors.append(f"{tag}: checksumSha256 非法")
        if not isinstance(m.get("sizeBytes"), int) or m["sizeBytes"] <= 0:
            errors.append(f"{tag}: sizeBytes 非法")
        cat = str(m.get("category", ""))
        if cat and cat not in VALID_CATEGORIES:
            errors.append(f"{tag}: category 不在允许集合 ({cat})")
        if not isinstance(m.get("tags", []), list) or len(m.get("tags", [])) > 5:
            errors.append(f"{tag}: tags 必须是 ≤5 项的数组")
        rel = Path(str(m.get("file", "")))
        if rel.is_absolute() or ".." in rel.parts:
            errors.append(f"{tag}: file 路径非法")
        elif not rel.is_file():
            errors.append(f"{tag}: 文件不存在 ({rel})")
        cov = m.get("cover")
        if cov is not None:
            if not isinstance(cov, str) or not cov.strip():
                errors.append(f"{tag}: cover 必须是非空字符串")
            else:
                crel = Path(cov.strip())
                if crel.is_absolute() or ".." in crel.parts:
                    errors.append(f"{tag}: cover 路径非法")
                elif not crel.is_file():
                    errors.append(f"{tag}: cover 文件不存在 ({crel})")
        # v1.13.3：截图数组（1-6 个相对路径，文件需存在）与更新日志（非空字符串数组）
        shots = m.get("screenshots")
        if shots is not None:
            if not isinstance(shots, list) or not shots or len(shots) > 6:
                errors.append(f"{tag}: screenshots 必须是 1-6 项的数组")
            else:
                for s in shots:
                    if not isinstance(s, str) or not s.strip():
                        errors.append(f"{tag}: screenshots 项必须是非空字符串")
                        continue
                    srel = Path(s.strip())
                    if srel.is_absolute() or ".." in srel.parts:
                        errors.append(f"{tag}: screenshots 路径非法 ({s})")
                    elif not srel.is_file():
                        errors.append(f"{tag}: screenshot 文件不存在 ({srel})")
        cl = m.get("changelog")
        if cl is not None:
            if not isinstance(cl, list) or not cl:
                errors.append(f"{tag}: changelog 必须是非空数组")
            elif any(not isinstance(x, str) or not x.strip() for x in cl):
                errors.append(f"{tag}: changelog 每项必须是非空字符串")
    if errors:
        print("索引校验失败：")
        for e in errors[:20]:
            print("  -", e)
        return 1
    print(f"索引校验通过：{len(mods)} 个条目，schemaVersion=2")
    return 0


if __name__ == "__main__":
    sys.exit(check(sys.argv[1] if len(sys.argv) > 1 else "index.json"))
