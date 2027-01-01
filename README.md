# mod plan 社区内容仓库

mod plan 的官方精选 .mod 内容源。应用内「模块 → 社区」页读取本仓库的 index.json 浏览与下载。

## 结构
- `index.json` — 内容索引（remoteId / modId / 名称 / 作者 / 简介 / SHA-256 / 文件路径）
- `mods/` — .mod 文件（ZIP 格式，manifest.json + assets）

## 贡献
欢迎提交 PR 分享你制作的 mod：
1. 把 .mod 文件放入 mods/（文件名建议与 modId 一致）
2. 在 index.json 的 mods 数组添加一条记录（含 SHA-256 校验值）
3. 提交 PR，维护者审核后合并

## 校验
应用下载后会校验 SHA-256 并走标准导入管线（manifest 校验、路径安全、原子提交）。

## 审核流程（自动化）

1. 用户在应用内「模块 → 社区 → 分享我的 mod」生成预填提交单（经典模板 `share-mod.md` 字段全预填），拖入 .mod 附件提交 Issue。
2. 维护者审核：下载附件试装、核对内容。
3. 审核通过 → 给 Issue 打上 **approved** 标签 → 机器人自动：下载附件、校验 SHA-256 与 manifest、更新 `index.json`、提交上架、关闭 Issue 并评论结果。
4. 有问题时机器人会评论原因并打 `needs-changes` 标签；贡献者修改后重新打标签即可重试。

## 标签

- `mod-share` — 分享提交
- `approved` — 审核通过，触发自动上架
- `needs-changes` — 需要修改
