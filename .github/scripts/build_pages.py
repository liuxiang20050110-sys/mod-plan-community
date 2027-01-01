#!/usr/bin/env python3
"""从 index.json 生成 GitHub Pages 静态目录 site/：
- site/index.html：社区目录页
- site/mods/<remoteId>/index.html：mod 详情页 + giscus 评论（由 GitHub Discussions 托管）
- site/.nojekyll

配置见同目录 giscus.json（repoId / categoryId）。
"""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
GISCUS_CFG = Path(__file__).resolve().parent / "giscus.json"

STYLE = """
:root{--bg:#FBFAF6;--card:#fff;--ink:#17241F;--muted:#5B6B64;--green:#007A5E;--line:#E6ECE8;--tint:#E7F6F0}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:28px 20px 64px}a{color:var(--green);text-decoration:none}
.hero{background:linear-gradient(135deg,#0E4A3F,#073029);color:#fff;border-radius:24px;padding:26px 28px;margin-bottom:20px}
.hero h1{margin:0 0 6px;font-size:26px;letter-spacing:-.3px}.hero p{margin:0;color:#B9E6D4;font-size:13px}
.badge{display:inline-block;background:var(--tint);color:var(--green);border-radius:50px;padding:2px 10px;font-size:12px;font-weight:600;margin:0 6px 6px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:20px 22px;margin-bottom:14px}
.card h2{margin:0 0 4px;font-size:19px}.meta{color:var(--muted);font-size:12.5px;margin-bottom:10px}
.desc{color:#35463F;margin:0 0 12px}.btn{display:inline-block;background:var(--green);color:#fff;border-radius:50px;padding:8px 16px;font-weight:600;font-size:13px}
.foot{color:var(--muted);font-size:12px;margin-top:24px;text-align:center}
pre,code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}
"""


def esc(v):
    return html.escape(str(v or ""), quote=True)


def giscus_widget(cfg):
    rid = cfg.get("repoId", "")
    cid = cfg.get("categoryId", "")
    if not rid or not cid:
        return '<div class="card"><h2>评论区</h2><p class="meta">等待维护者开启 GitHub Discussions 并填入 giscus 分类 ID 后启用。</p></div>'
    return f"""<div class="card"><h2>评论与讨论</h2>
<p class="meta">由 GitHub Discussions 托管 · 登录 GitHub 后可留言与点赞</p>
<script src="https://giscus.app/client.js"
  data-repo="liuxiang20050110-sys/mod-plan-community"
  data-repo-id="{esc(rid)}"
  data-category="{esc(cfg.get('category', 'General'))}"
  data-category-id="{esc(cid)}"
  data-mapping="pathname"
  data-strict="0"
  data-reactions-enabled="1"
  data-emit-metadata="0"
  data-input-position="bottom"
  data-theme="light"
  data-lang="zh-CN"
  crossorigin="anonymous" async></script></div>"""


def main(doc=None):
    doc = doc if doc is not None else json.loads(Path("index.json").read_text(encoding="utf-8"))
    cfg = json.loads(GISCUS_CFG.read_text(encoding="utf-8")) if GISCUS_CFG.is_file() else {}
    mods = [m for m in doc.get("mods", []) if not m.get("withdrawn")]
    site = Path("site")
    site.mkdir(exist_ok=True)
    (site / ".nojekyll").write_text("", encoding="utf-8")
    (site / "index.html").write_text(f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>mod plan 社区</title><style>{STYLE}</style></head><body>
<div class="wrap"><div class="hero"><h1>mod plan 社区</h1><p>官方精选与创作者共享的 .mod 内容 · {len(mods)} 个模块</p></div>
{''.join(f'<div class="card"><h2><a href="mods/{esc(m["remoteId"])}/">{esc(m["name"])}</a></h2><div class="meta">作者：{esc(m.get("author"))} · v{esc(m.get("version"))} · {esc(m.get("publishedAt"))}</div><p class="desc">{esc(m.get("description"))}</p></div>' for m in mods)}
<div class="foot">在 mod plan App「模块 → 社区」中可直接浏览、下载与分享</div></div></body></html>""", encoding="utf-8")

    for m in mods:
        d = site / "mods" / str(m["remoteId"])
        d.mkdir(parents=True, exist_ok=True)
        tags = "".join(f'<span class="badge">{esc(t)}</span>' for t in m.get("tags", []))
        (d / "index.html").write_text(f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(m["name"])} · mod plan 社区</title><style>{STYLE}</style></head><body>
<div class="wrap"><div class="hero"><h1>{esc(m["name"])}</h1><p>作者：{esc(m.get("author"))} · v{esc(m.get("version"))} · 发布于 {esc(m.get("publishedAt"))}</p></div>
<div class="card"><p class="desc">{esc(m.get("description"))}</p>
<div>{tags}</div>
<p class="meta">modId：<code>{esc(m.get("modId"))}</code> · SHA-256：<code>{esc(m.get("checksumSha256"))}</code></p>
<a class="btn" href="{esc(m.get('detailUrl') or '')}">在 App 内安装</a></div>
{giscus_widget(cfg)}
<div class="foot">在 mod plan App「模块 → 社区」中下载安装，自动校验完整性</div></div></body></html>""", encoding="utf-8")
    print(f"生成 Pages：{len(mods)} 个详情页 + 目录页")


if __name__ == "__main__":
    main()
