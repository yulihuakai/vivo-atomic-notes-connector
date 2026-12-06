# vivo-atomic-notes-connector

让 AI 助手把文字直接写进你手机上的 **vivo 原子笔记**。

原理：vivo 办公套件网页版（pc.vivo.com）里的"笔记"就是原子笔记的云端。
用无头浏览器扫码登录一次，之后直接在云端新建笔记，手机自动同步出现——
**手机上不用装任何东西、不用开 Shizuku、不耗电**。

> 登录只用扫码，不索要密码或短信验证码；脚本只新建笔记，绝不打开、修改或删除已有笔记。

## 快速开始

```bash
# 1. 安装依赖（另需本机有 Chromium）
pip install -r requirements.txt

# 2. 生成扫码登录二维码，用手机 设置 → vivo账号 → 扫一扫 扫描
python3 vivo_notes.py qr

# 3. 确认已登录，并保存会话（之后换环境用 restore 恢复）
python3 vivo_notes.py check
python3 vivo_notes.py save-session

# 4. 写入一条笔记，手机上会自动出现
python3 vivo_notes.py write --title "标题" --text "正文"
```

## 目录结构

```
vivo_notes.py            写入器本体（子命令 qr / check / dump / write / save-session / restore）
skill/SKILL.md           给 AI 软件装的技能说明（放进 AI 软件的技能目录即可）
docs/使用说明.md         使用说明
examples/调用示例.md     命令与脚本调用示例
requirements.txt         Python 依赖
.gitignore               排除登录会话、二维码等本地产物
README.md
```

## 命令说明

所有命令都在项目根目录执行。

| 命令 | 作用 |
| --- | --- |
| `python3 vivo_notes.py qr` | 生成扫码登录二维码（`login_qr.png`） |
| `python3 vivo_notes.py check` | 查看登录状态，输出"已登录"即可继续 |
| `python3 vivo_notes.py dump [--url URL] [--shot PNG]` | 导出笔记页结构与截图（调试用） |
| `python3 vivo_notes.py write --title 标题 --text 正文` | 新建一条笔记并写入，正文支持多行 |
| `python3 vivo_notes.py save-session` | 把登录会话保存到本地 `session.json` |
| `python3 vivo_notes.py restore` | 用本地 `session.json` 恢复登录，免扫码 |

`write` 的流程：打开原子笔记 → 点"+"新建 → 确认编辑器是空的（防止误改已有笔记）→
写标题和正文 → 等"已完成数据同步" → 回读核对标题与正文。
只有输出 `成功：已新建笔记并写入…` 才算成功；其他输出都按失败处理。

## 依赖与环境

- Python 3
- `websocket-client`（见 `requirements.txt`）
- Chromium（默认 `/usr/bin/chromium`，可用环境变量 `AW_CHROME` 指定路径）

可选环境变量：`AW_PORT`（调试端口，默认 `9377`）、`AW_PROFILE`（浏览器 profile 目录，默认脚本同级 `profile/`）。

## 作为 AI 技能使用

把 `skill/SKILL.md` 放进你的 AI 软件的技能目录，它就能在用户说"写进原子笔记"时
调用 `python3 vivo_notes.py write` 完成写入。技能里写死了硬规则，见下。

## 硬规则

- 只允许新建笔记，绝不打开、修改或删除已有笔记。
- 新建后如果编辑器不是空的（可能误开了已有笔记），脚本立即停止，什么都不写。
- 写完必须以脚本回读结果为准，不凭"应该成功了"下结论。
- 不索要密码或短信验证码，登录只用扫码。
- 登录会话只保存在本地 `session.json`，不上传、不提交仓库（已在 `.gitignore` 中排除）。

## 常见问题

**Q：手机上没看到新笔记？**
A：确认手机上原子笔记的"云同步"是开着的；云端写入需要同步到手机才显示。

**Q：`restore` 报"未登录"？**
A：登录会话过期了，重新走一次 `qr` 扫码流程，再 `save-session`。

**Q：提示"已停止：新建后编辑器里不是空的"？**
A：脚本怀疑误开了一条已有笔记，为避免改动它已中止，什么都没写。重试即可。

**Q：必须一直开着电脑吗？**
A：写入是在跑脚本的机器上完成云端操作；手机端不需要任何安装或常驻。

**Q：会上传我的账号信息吗？**
A：不会。`session.json`、`state.json`、`profile/`、二维码等登录产物都被 `.gitignore` 排除，
仓库里只有脚本与文档。

## 许可证

暂未选择许可证。
