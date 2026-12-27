# osshub-web

单文件网页项目（现扩展为多页面静态站）：无构建、无依赖，直接用浏览器打开或起静态服务。

## 页面结构

| 文件 | 说明 |
| --- | --- |
| `index.html` | 首页：展示 buyili 最近 30 天更新仓库的**静态快照**（数据内联，离线可看） |
| `repos.html` | 二级页：实时拉取 GitHub + Gitee API 的**动态仓库列表** |
| `scripts/gen_repos.py` | 生成静态快照脚本 |
| `data/repos.json` | 静态快照数据（由脚本生成） |
| `data/manual.json` | 手动收录列表（手动维护，快照合入，脚本生成时读取） |

## 静态快照

首页数据来自 `scripts/gen_repos.py`，会把最近 30 天有更新的仓库固化进 `data/repos.json`，并内联进 `index.html`，因此双击打开首页也能正常显示。

```bash
python3 scripts/gen_repos.py
```

数据来源：Gitee API v5（主）+ GitHub API（可用时）/ GitHub 仓库页 HTML（限流兜底）。GitHub 走 HTML 兜底时 star 数记为 0。

## 手动收录

首页「手动收录」区是手动收录的入口，支持两种来源：

- **浏览器本地表单**：首页表单粘贴仓库链接（+可选备注）即可收录，保存在浏览器 localStorage，只在本机浏览器有效，支持删除。收录时自动获取仓库基本信息（GitHub 用单仓库端点 `api.github.com/repos/{owner}/{repo}`；Gitee 先试单仓库端点，失败则降级到用户仓库列表端点），成功后卡片内展示 star/fork/语言/更新时间；获取失败也不阻断收录，保留 URL 条目并在表单下方提示。
- **data/manual.json**：手动维护，适合收录不在 30 天自动范围内的仓库或统一管理。格式：

```json
[
  {"name": "adb-tools", "url": "https://github.com/buyili/adb-tools", "description": "备注", "source": "github"}
]
```

`name` 可省略（缺省从 url 推导）；`source` 可省略（缺省从域名推导，gitee.com→gitee，github.com→github，其余→other）；`description` 可省略。可选字段：`stars` / `forks` / `language` / `pushedAt`（用于静态展示 star、fork、语言、更新时间）。
修改后重新运行 `python3 scripts/gen_repos.py` 合入快照；只改首页表单（localStorage）不需要重新生成。

收录的条目**显示在首页 GitHub / Gitee 分类下**（带「手动」标签，分类计数也包含这些条目）：
- `source` 为 github 的条目 → GitHub 分类
- `source` 为 gitee 的条目 → Gitee 分类
- 其它 `source` 的条目不显示（面板下方有提示条，仅显示条数，不含内容）


## 使用

```bash
python3 -m http.server 8080
```

访问 http://localhost:8080，或直接双击 `index.html` / `repos.html`。
