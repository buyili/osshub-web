# osshub-web

单文件网页项目（现扩展为多页面静态站）：无构建、无依赖，直接用浏览器打开或起静态服务。

## 页面结构

| 文件 | 说明 |
| --- | --- |
| `index.html` | 首页：展示 buyili 最近 30 天更新仓库的**静态快照**（数据内联，离线可看） |
| `repos.html` | 二级页：实时拉取 GitHub + Gitee API 的**动态仓库列表** |
| `scripts/gen_repos.py` | 生成静态快照脚本 |
| `data/repos.json` | 静态快照数据（由脚本生成） |

## 静态快照

首页数据来自 `scripts/gen_repos.py`，会把最近 30 天有更新的仓库固化进 `data/repos.json`，并内联进 `index.html`，因此双击打开首页也能正常显示。

```bash
python3 scripts/gen_repos.py
```

数据来源：Gitee API v5（主）+ GitHub API（可用时）/ GitHub 仓库页 HTML（限流兜底）。GitHub 走 HTML 兜底时 star 数记为 0。

## 使用

```bash
python3 -m http.server 8080
```

访问 http://localhost:8080，或直接双击 `index.html` / `repos.html`。
