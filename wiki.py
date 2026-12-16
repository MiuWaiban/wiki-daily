#!/usr/bin/env python3
"""维基每日精选：抓取中文维基百科当日特色条目，存档并更新 README。

数据来源：中文维基百科 REST feed/featured 接口（tfa = 今日特色条目）；
接口失败时用随机条目兜底并注明。条目文字遵循 CC BY-SA 4.0，图片多为 CC 许可，
本仓库仅做摘要存档与链接，版权归原作者。
"""
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))
UA = {"User-Agent": "MiuWaiban-wiki-daily/1.0 (GitHub daily automation; https://github.com/MiuWaiban/wiki-daily)"}
API = "https://zh.wikipedia.org/w/api.php"


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean_img_url(u):
    if not u:
        return None
    return u.split("?")[0]


def fetch_featured(date):
    url = f"https://zh.wikipedia.org/api/rest_v1/feed/featured/{date:%Y}/{date:%m}/{date:%d}"
    data = json.loads(http_get(url).decode("utf-8"))
    tfa = data.get("tfa")
    if not tfa:
        return None
    title = tfa.get("normalizedtitle") or tfa.get("title") or ""
    extract = (tfa.get("extract") or "").strip()
    page_url = ((tfa.get("content_urls") or {}).get("desktop") or {}).get("page") or (
        "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(title))
    img = clean_img_url((tfa.get("thumbnail") or {}).get("source"))
    return {"title": title, "extract": extract, "url": page_url, "img": img, "kind": "今日特色条目"}


def fetch_random():
    params = {
        "action": "query", "format": "json", "generator": "random",
        "grnnamespace": "0", "grnlimit": "1",
        "prop": "extracts|pageimages|info", "exintro": "1", "explaintext": "1",
        "pithumbsize": "640", "inprop": "url",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    data = json.loads(http_get(url).decode("utf-8"))
    pages = (data.get("query") or {}).get("pages") or {}
    for p in pages.values():
        title = p.get("title") or ""
        if not title:
            continue
        return {
            "title": title,
            "extract": (p.get("extract") or "").strip(),
            "url": p.get("fullurl") or ("https://zh.wikipedia.org/wiki/" + urllib.parse.quote(title)),
            "img": clean_img_url((p.get("thumbnail") or {}).get("source")),
            "kind": "随机条目（精选接口兜底）",
        }
    return None


def download_img(img_url, date):
    if not img_url:
        return None
    ext = os.path.splitext(urllib.parse.urlparse(img_url).path)[1].lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        ext = ".jpg"
    rel = f"images/{date:%Y}/{date:%m}/{date.isoformat()}{ext}"
    try:
        blob = http_get(img_url)
        if len(blob) < 2000:
            return None
        os.makedirs(os.path.dirname(rel), exist_ok=True)
        with open(rel, "wb") as f:
            f.write(blob)
        return rel
    except Exception:
        return None


def main():
    date = datetime.now(CST).date()
    item = None
    try:
        item = fetch_featured(date)
    except Exception as e:
        print("featured feed failed:", e)
    if not item:
        item = fetch_random()
    if not item:
        raise SystemExit("no article fetched")

    img_rel = download_img(item["img"], date)
    extract = item["extract"][:800]

    entry_rel = f"entries/{date:%Y}/{date:%m}/{date.isoformat()}.md"
    os.makedirs(os.path.dirname(entry_rel), exist_ok=True)
    lines = [
        f"# {date.isoformat()} · {item['title']}",
        "",
        f"- 类型：{item['kind']}",
        f"- 条目：[{item['title']}]({item['url']})",
        "",
    ]
    if img_rel:
        lines += [f"![{item['title']}](../../{img_rel})", ""]
    elif item["img"]:
        lines += [f"![{item['title']}]({item['img']})", ""]
    lines += [
        "## 摘要",
        "",
        extract,
        "",
        "---",
        "",
        "条目文字遵循 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh)；配图版权见条目页面标注（多为 CC 许可）。",
    ]
    with open(entry_rel, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # 更新 README：今日精选 + 归档索引
    readme = open("README.md", encoding="utf-8").read()
    today_block = (
        f"## 今日精选 · {date.isoformat()}\n\n"
        f"**[{item['title']}]({item['url']})**（{item['kind']}）\n\n"
        + (f"![{item['title']}]({img_rel})\n\n" if img_rel else "")
        + extract[:300] + ("……" if len(extract) > 300 else "")
        + f"\n\n[阅读存档]({entry_rel})"
    )
    readme = re.sub(r"<!-- TODAY:START -->.*?<!-- TODAY:END -->",
                    f"<!-- TODAY:START -->\n{today_block}\n<!-- TODAY:END -->", readme, flags=re.S)

    entries = []
    for root, _, files in os.walk("entries"):
        for fn in files:
            if fn.endswith(".md"):
                entries.append(os.path.join(root, fn).replace(os.sep, "/"))
    entries.sort(reverse=True)
    arch = "\n".join(f"- [{p.split('/')[-1][:-3]}]({p})" for p in entries)
    readme = re.sub(r"<!-- ARCHIVE:START -->.*?<!-- ARCHIVE:END -->",
                    f"<!-- ARCHIVE:START -->\n{arch}\n<!-- ARCHIVE:END -->", readme, flags=re.S)
    open("README.md", "w", encoding="utf-8").write(readme)
    print(f"{date}: {item['title']} ({item['kind']}), img={img_rel}")


if __name__ == "__main__":
    main()
