#!/usr/bin/env python3
"""生成 buyili 最近 30 天更新仓库的静态快照。

- 数据来源：Gitee API v5（主）+ GitHub API（可用时）/ GitHub 仓库页 HTML（兜底）。
- 输出：data/repos.json（规范快照），并把快照内联进 index.html 的
  <script id="repos-data" type="application/json"> 块，使首页离线/双击打开也能渲染。

用法：python3 scripts/gen_repos.py
"""
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = "buyili"
DAYS = 30
ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "repos.json"
MANUAL_FILE = ROOT / "data" / "manual.json"
INDEX_FILE = ROOT / "index.html"
HEADERS = {"User-Agent": "osshub-web-static-gen", "Accept": "application/json"}
HTML_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "text/html"}
GITEE_MAX_PAGES = 5
GITHUB_MAX_PAGES = 10


def fetch_json(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers=headers or HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def fetch_text(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers=headers or HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def parse_iso(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def strip_tags(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text)).strip()


# ---------- Gitee ----------

def fetch_gitee():
    repos = []
    for page in range(1, GITEE_MAX_PAGES + 1):
        url = (
            f"https://gitee.com/api/v5/users/{USER}/repos"
            f"?per_page=100&page={page}&type=owner&sort=pushed"
        )
        try:
            batch = fetch_json(url)
        except Exception as exc:  # noqa: BLE001
            print(f"[gitee] 第 {page} 页失败：{exc}", file=sys.stderr)
            break
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
    return repos


def normalize_gitee(repo):
    full_name = repo.get("full_name") or f"{USER}/{repo.get('path', '')}"
    return {
        "name": repo.get("name") or repo.get("path", ""),
        "url": f"https://gitee.com/{full_name}",
        "description": repo.get("description") or "",
        "stars": repo.get("stargazers_count", 0),
        "forks": repo.get("forks_count", 0),
        "language": repo.get("language") or "",
        "pushedAt": repo.get("pushed_at") or repo.get("updated_at") or "",
    }


# ---------- GitHub ----------

def fetch_github_api():
    url = f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed"
    repos = fetch_json(url)
    if not isinstance(repos, list):
        raise ValueError("GitHub API 返回了非列表数据")
    return repos


def parse_github_html(html):
    items = []
    for match in re.finditer(r"<li[^>]*itemprop[^>]*>(.*?)</li>", html, re.S):
        block = match.group(1)
        name_match = re.search(
            r'<a[^>]*href="/([^/"]+)/([^"/]+)"[^>]*itemprop="name codeRepository"[^>]*>(.*?)</a>',
            block,
            re.S,
        )
        if not name_match:
            continue
        owner, name, name_html = name_match.groups()
        if owner != USER:
            continue
        desc_match = re.search(
            r'<p[^>]*itemprop="description"[^>]*>(.*?)</p>', block, re.S
        )
        lang_match = re.search(
            r'<span[^>]*itemprop="programmingLanguage"[^>]*>(.*?)</span>', block, re.S
        )
        time_match = re.search(r'<relative-time[^>]*datetime="([^"]+)"', block)
        forks_match = re.search(
            rf'<a[^>]*href="/{re.escape(USER)}/[^"]+/forks"[^>]*>(.*?)</a>', block, re.S
        )
        forks = 0
        if forks_match:
            digits = re.sub(r"[^\d]", "", strip_tags(forks_match.group(1)))
            forks = int(digits) if digits else 0
        items.append(
            {
                "name": strip_tags(name_html) or name,
                "url": f"https://github.com/{USER}/{name}",
                "description": strip_tags(desc_match.group(1)) if desc_match else "",
                "stars": 0,  # HTML 仓库列表不含 star 数，置 0
                "forks": forks,
                "language": strip_tags(lang_match.group(1)) if lang_match else "",
                "pushedAt": time_match.group(1) if time_match else "",
            }
        )
    return items


def fetch_github():
    """优先 GitHub API，失败则用仓库页 HTML 兜底。返回 (repos, source)。"""
    try:
        return fetch_github_api(), "api"
    except Exception as exc:  # noqa: BLE001
        print(f"[github] API 不可用（{exc}），改用 HTML 仓库页兜底", file=sys.stderr)
    repos = []
    for page in range(1, GITHUB_MAX_PAGES + 1):
        url = f"https://github.com/{USER}?tab=repositories&page={page}"
        try:
            html = fetch_text(url, headers=HTML_HEADERS)
        except Exception as exc:  # noqa: BLE001
            print(f"[github] 第 {page} 页失败：{exc}", file=sys.stderr)
            break
        items = parse_github_html(html)
        if not items:
            break
        repos.extend(items)
        if len(items) < 30:
            break
    return repos, "html"


# ---------- 汇总 ----------

def load_manual():
    """读取手动收录列表（data/manual.json）。

    支持两种格式：
      [{"name": "...", "url": "...", "description": "...", "source": "github"}, ...]
      {"items": [...]}
    name 可省略（缺省从 url 推导）；source 可省略（缺省从 url 域名推导）。
    """
    if not MANUAL_FILE.exists():
        return []
    try:
        data = json.loads(MANUAL_FILE.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"[manual] 读取失败：{exc}", file=sys.stderr)
        return []
    entries = data.get("items") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        print("[manual] 格式不对：期望数组或 {\"items\": [...]}", file=sys.stderr)
        return []
    out = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        name = (item.get("name") or "").strip()
        if not url and not name:
            continue
        if not name and url:
            name = url.rstrip("/").removesuffix(".git").rstrip("/").split("/")[-1]
        source = (item.get("source") or "").strip().lower()
        if not source:
            if "gitee.com" in url:
                source = "gitee"
            elif "github.com" in url:
                source = "github"
            else:
                source = "other"
        out.append({
            "name": name or url,
            "url": url,
            "description": (item.get("description") or "").strip(),
            "source": source,
            "pushedAt": item.get("pushedAt") or "",
            "stars": item.get("stars") or 0,
            "forks": item.get("forks") or 0,
            "language": (item.get("language") or "").strip(),
            "manual": True,
        })
    return out


def main():
    cutoff = datetime.now(timezone.utc) - timedelta(days=DAYS)

    def is_recent(repo):
        pushed = parse_iso(repo.get("pushedAt"))
        return pushed is not None and pushed >= cutoff

    gitee_raw = fetch_gitee()
    gitee = [normalize_gitee(r) for r in gitee_raw if is_recent(normalize_gitee(r))]

    github_raw, github_source = fetch_github()
    github = [r for r in github_raw if is_recent(r)]

    gitee.sort(key=lambda r: r["pushedAt"], reverse=True)
    github.sort(key=lambda r: r["pushedAt"], reverse=True)

    manual = load_manual()
    snapshot = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "days": DAYS,
        "sources": {"github": github, "gitee": gitee},
        "manual": manual,
    }

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 内联进 index.html，保证双击打开（file://）也能渲染
    if INDEX_FILE.exists():
        payload = json.dumps(snapshot, ensure_ascii=False).replace("</", "<\\/")
        text = INDEX_FILE.read_text(encoding="utf-8")
        pattern = re.compile(
            r'(<script id="repos-data" type="application/json">).*?(</script>)', re.S
        )
        if pattern.search(text):
            text = pattern.sub(lambda m: m.group(1) + payload + m.group(2), text, count=1)
            INDEX_FILE.write_text(text, encoding="utf-8")
            print("[index] 已内联快照数据")
        else:
            print("[index] 未找到 repos-data 占位块，跳过快照内联", file=sys.stderr)

    print(
        f"完成：GitHub {len(github)} 个（来源 {github_source}），"
        f"Gitee {len(gitee)} 个，手动 {len(manual)} 个，写入 {DATA_FILE}"
    )


if __name__ == "__main__":
    main()
