"""Command line entry point for the Zhihu skill and legacy scripts."""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from utils.zhihu_utils import trans_cookies
from zhihu_search import Searcher, VERTICALS, write_md


def read_cookie(path):
    path = path or os.environ.get("ZHIHU_COOKIE_FILE") or ROOT / "cookie.txt"
    try:
        cookie = Path(path).expanduser().read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        raise ValueError("无法读取 Cookie，请配置 ZHIHU_COOKIE_FILE 或使用 --cookie-file") from None
    if "\n" in cookie or "\r" in cookie or not trans_cookies(cookie).get("d_c0"):
        raise ValueError("需要包含 d_c0 的单行知乎 Cookie，请检查本地文件")
    return cookie


def parse_target(target, kind=None):
    if re.fullmatch(r"[0-9]+", target):
        return kind or "answer", target
    url = urlsplit(target)
    if url.scheme in ("http", "https") and url.hostname in ("www.zhihu.com", "zhihu.com",
                                                           "zhuanlan.zhihu.com"):
        match = re.fullmatch(r"/(?:question/[0-9]+/)?(answer|p)/([0-9]+)/?", url.path)
        if match:
            actual = "article" if match[1] == "p" else "answer"
            if kind and kind != actual:
                raise ValueError("--type 与链接类型不一致")
            return actual, match[2]
    raise ValueError("请提供知乎回答链接、文章链接或纯数字 ID。问题链接请先用 search 查找回答")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("必须为正整数")
    return number


def parser():
    ap = argparse.ArgumentParser(description="知乎搜索、单篇阅读、评论和离线导出")
    sub = ap.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="验证登录状态")
    search = sub.add_parser("search", help="搜索并保存 JSON")
    fetch = sub.add_parser("fetch", help="保存正文，可选评论")
    render = sub.add_parser("render", help="离线将搜索 JSON 转为 Markdown")
    for cmd in (check, search, fetch):
        cmd.add_argument("--cookie-file", help="本地 Cookie 文件路径")
    for cmd in (search, fetch):
        cmd.add_argument("--sleep", type=float, default=0.9 if cmd is search else 0.6)
    for cmd in (search, render):
        cmd.add_argument("--md", nargs="?", const="", help="生成 Markdown，可指定路径")
        cmd.add_argument("--min-chars", type=int, default=1000, help="Markdown 收录正文的字数下限")
    search.add_argument("query", help="关键词")
    search.add_argument("--type", choices=VERTICALS, default="general")
    search.add_argument("--pages", type=positive, default=1)
    search.add_argument("--limit", type=positive, default=20, help="每页条数")
    search.add_argument("--out", type=Path, help="JSON 文件路径")
    fetch.add_argument("target", help="回答或文章 URL，纯数字默认按回答处理")
    fetch.add_argument("--type", choices=("answer", "article"))
    fetch.add_argument("--comments", action="store_true", help="另存评论 JSON（含楼中楼）")
    fetch.add_argument("--limit-pages", type=positive, help="每个来源、排序的根评论页数上限")
    fetch.add_argument("--out", help="文件名前缀，无需扩展名")
    render.add_argument("source", type=Path, help="已有的搜索 JSON")
    return ap


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def render_results(data, path, md, min_chars):
    output = Path(md) if md else path.with_suffix(".md")
    if output.resolve() == path.resolve():
        raise ValueError("Markdown 路径不能与 JSON 相同")
    output.parent.mkdir(parents=True, exist_ok=True)
    count, total = write_md(data.get("query") or "搜索结果", data["results"], output, min_chars)
    print(f"收录正文 {count} 篇，搜索结果合计 {total} 字 → {output}")


def search(args):
    stem = re.sub(r"[^\w]+", "_", args.query)[:40]
    output = args.out or Path(f"zhihu_search_{stem}.json")
    client = Searcher(read_cookie(args.cookie_file), sleep=args.sleep)
    rows = client.search(args.query, args.type, args.pages, args.limit)
    data = {"query": args.query, "type": args.type, "count": len(rows), "results": rows}
    save_json(output, data)
    for row in rows:
        print(f"[{row['type']}] {row['title'][:80]}  {row['url']}")
    print(f"共 {len(rows)} 条 → {output}")
    if args.md is not None:
        render_results(data, output, args.md, args.min_chars)


def fetch(args):
    kind, cid = parse_target(args.target, args.type)
    from zhihu_fetch import Zhihu, to_text
    client = Zhihu(read_cookie(args.cookie_file), sleep=args.sleep)
    if kind == "answer":
        meta = client.answer(cid)
        title = (meta.get("question") or {}).get("title")
        link = f"https://www.zhihu.com/answer/{cid}"
    else:
        meta = client.article(cid)
        title = meta.get("title")
        link = f"https://zhuanlan.zhihu.com/p/{cid}"
    body = to_text(meta.get("content"))
    if not body:
        raise ValueError("未取得可读正文，请检查原文访问权限")
    author = (meta.get("author") or {}).get("name")
    prefix = args.out or f"zhihu_{kind}_{cid}"
    output = Path(f"{prefix}.md")
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {title or link}", "", f"- 作者：{author or '未知'}",
             f"- 赞同：{meta.get('voteup_count')}　评论：{meta.get('comment_count')}",
             f"- 原链接：{link}", "", "---", "", body]
    output.write_text("\n".join(lines), encoding="utf-8")
    print(f"正文 {len(body)} 字 → {output}")
    if args.comments:
        comments, totals = client.comments(kind + "s", cid, args.limit_pages)
        kids = sum(len(c.get("child_comments") or []) for c in comments)
        path = Path(f"{prefix}_comments.json")
        save_json(path, {
            "meta": {k: meta.get(k) for k in ("voteup_count", "comment_count", "created_time")},
            "title": title, "author": author, "url": link,
            "stats": {"root": len(comments), "child": kids, "total": len(comments) + kids,
                      "api_comment_count": meta.get("comment_count"), "api_totals": totals},
            "comments": comments,
        })
        print(f"根评论 {len(comments)} 条，回复 {kids} 条 → {path}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = parser()
    args = ap.parse_args(argv)
    if getattr(args, "sleep", 0) < 0 or getattr(args, "min_chars", 0) < 0:
        ap.error("间隔和字数下限不能为负数")
    try:
        if args.command == "render":
            data = json.loads(args.source.read_text(encoding="utf-8-sig"))
            render_results(data, args.source, args.md, args.min_chars)
        elif args.command == "check":
            from zhihu_fetch import Zhihu
            Zhihu(read_cookie(args.cookie_file)).check()
            print("知乎登录有效")
        elif args.command == "search":
            search(args)
        else:
            fetch(args)
    except ImportError:
        print("缺少 Python 依赖，请在项目目录安装 requirements.txt", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except OSError:
        print("读写文件或连接失败，请检查输入、输出路径和网络", file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError):
        print("数据格式异常，请检查搜索 JSON 或知乎响应", file=sys.stderr)
        return 1
    except Exception:
        # JavaScript exceptions can contain request arguments.
        print("执行失败，请检查 Node.js 和项目的 npm 依赖", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
