<div align="center">
    <a href="https://www.python.org/">
        <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
    </a>
    <a href="https://nodejs.org/zh-cn/">
        <img src="https://img.shields.io/badge/nodejs-20%2B-green" alt="NodeJS 20+">
    </a>
    <a href="https://fastapi.tiangolo.com/">
        <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688" alt="FastAPI">
    </a>
</div>

# ZhihuApis · 知乎 Skill 与评论 API

在 Codex 里输入 `$zhihu` 即可搜索知乎、读取回答和专栏文章、整理评论与楼中楼，或导出 JSON 和 Markdown。Skill 直接调用本地脚本，无需启动 FastAPI。原有 HTTP 接口仍可单独使用。

| 使用场景 | 入口 | 运行环境 |
| --- | --- | --- |
| 在 Codex 中搜索、读文章和整理评论 | `$zhihu` | 本机 Python 和 Node.js |
| 在终端或脚本中导出文件 | `python scripts/zhihu.py` | 在线查询需要 Python 和 Node.js，离线渲染只需 Python |
| 在其他应用里读取评论 | FastAPI 的两个 POST 接口 | 本机启动，或用 Docker 部署 |

## 安装到 Codex

安装 Python 3.10+、Node.js 20+ 和 Git，在用户的 Skills 目录下克隆 [main 分支](https://github.com/guohuiyuan/ZhihuApis/tree/main)。如果配置过 `CODEX_HOME`，请把下面的 `~/.codex` 换成对应目录。

```sh
git clone --branch main https://github.com/guohuiyuan/ZhihuApis.git "$HOME/.codex/skills/zhihu"
cd ~/.codex/skills/zhihu
python -m pip install -r requirements.txt
npm ci
```

把自己的知乎登录 Cookie 保存为本地单行 UTF-8 文件。可以设置 `ZHIHU_COOKIE_FILE` 指向文件绝对路径，或在仓库根目录放置 `cookie.txt`。命令行的 `--cookie-file` 优先级最高。请勿把 Cookie 发到聊天或提交到仓库。

运行 `python scripts/zhihu.py check` 验证登录，然后在 Codex 新会话中试用。

```text
$zhihu 搜索 Python 入门，选 5 条有代表性的回答，归纳分歧并附原文链接。
$zhihu 读取 https://www.zhihu.com/question/19591218/answer/2286480449 ，整理成 Markdown。
$zhihu 分析 https://zhuanlan.zhihu.com/p/685931722 的评论和楼中楼，区分作者与读者观点。
```

## 命令行

在仓库根目录可直接运行以下命令。从其他目录调用时把脚本改成绝对路径，结果会保存在当前工作目录。

```sh
python scripts/zhihu.py search "Python 入门" --pages 2 --out results.json --md results.md
python scripts/zhihu.py search "Python 入门" --type question --limit 10
python scripts/zhihu.py fetch 2286480449 --out post
python scripts/zhihu.py fetch 685931722 --type article --comments --limit-pages 1 --out article
python scripts/zhihu.py render results.json --md digest.md --min-chars 500
```

- `search` 支持综合、问题、用户、专栏和话题。综合结果中用 `type` 筛选回答和文章。每页实际条数由接口、去重和卡片过滤共同决定。
- `fetch` 接受回答链接、文章链接或数字 ID。示例会生成 `post.md`、`article.md` 和 `article_comments.json`。根评论页数按每个来源和排序分别限制，回复单独分页。实际去重数量与平台标注可能不同，详见 JSON 的 `stats`。
- `render` 离线读取已有搜索 JSON，无需登录。输出包括索引及达到字数下限的正文。
- 每个子命令均可加 `--help` 查看参数。旧入口 `zhihu_search.py` 和 `zhihu_fetch.py` 仍可用。

仅处理有权访问的内容，尊重用户隐私和平台规则。

### 兼容旧脚本

```sh
python zhihu_search.py --check
python zhihu_search.py "Python" --type question --pages 2 --out questions.json
python zhihu_search.py --from-json questions.json --md questions.md
python zhihu_fetch.py 2286480449 --comments --limit-pages 1
```

## FastAPI 评论服务

需要通过 HTTP 读取评论时，任选一种方式启动服务。服务没有应用层身份验证，下面的命令只向本机开放端口。启动后可访问 [接口文档](http://127.0.0.1:5007/docs)。

### 本机启动

在仓库根目录安装依赖。已安装 Skill 的用户可直接运行最后一行。

```sh
python -m pip install -r requirements.txt
npm ci
python -m uvicorn App:app --host 127.0.0.1 --port 5007
```

### Docker 部署（可选）

Docker 镜像包含 Python、Node.js 和项目依赖。构建时由 `.dockerignore` 限定文件范围，排除本机 Cookie、环境文件和调研结果。

```sh
docker build -t zhihu-apis .
docker run --rm -p 127.0.0.1:5007:5007 zhihu-apis
```

### 请求与返回值

两个 POST 接口都接收 JSON。需要传入纯数字 ID 和当前请求使用的 `cookies_str`，其中应包含 `d_c0`。服务不会读取服务器上的个人 Cookie 文件。

| 路径 | ID 字段 | 示例 |
| --- | --- | --- |
| `/get_article_all_comment` | `article_id` | `685931722` |
| `/get_answer_all_comment` | `answer_id` | `2286480449` |

在本机读取登录文件并请求文章评论，避免把 Cookie 放进命令历史。

```python
from pathlib import Path
import requests

response = requests.post(
    "http://127.0.0.1:5007/get_article_all_comment",
    json={
        "article_id": "685931722",
        "cookies_str": Path("cookie.txt").read_text(encoding="utf-8-sig").strip(),
    },
    timeout=120,
)
response.raise_for_status()
result = response.json()
if result["code"] != 200:
    raise RuntimeError(result["message"])
print(len(result["data"]))
```

成功响应的 `data` 是根评论列表，`child_comments` 包含回复。服务保留原始评论字段。业务错误沿用 `{"code": 400, "message": "...", "data": null}`，客户端应检查响应体里的 `code`。CLI 为便于分析会整理字段，并为回答合并多个来源，因此计数可能与 API 不同。

## 开发与验证

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

测试使用模拟的知乎响应，无需 Cookie。改动在线查询逻辑后，可用 `python scripts/zhihu.py check` 检查本机登录状态，再用小样本验证输出。

| 位置 | 职责 |
| --- | --- |
| [SKILL.md](SKILL.md)、[agents/openai.yaml](agents/openai.yaml) | Codex 调用说明和界面信息 |
| [scripts/zhihu.py](scripts/zhihu.py) | CLI 参数、Cookie 文件选择和导出 |
| [zhihu_search.py](zhihu_search.py)、[zhihu_fetch.py](zhihu_fetch.py) | 搜索、正文、评论和共用网络请求 |
| [App.py](App.py)、[apis/zhihu_apis.py](apis/zhihu_apis.py) | HTTP 路由和原始评论分页 |
| [utils/zhihu_utils.py](utils/zhihu_utils.py)、[static/](static/) | Node.js 运行环境及配套资源 |

## 致谢

本项目基于 [cv-cat/ZhihuApis](https://github.com/cv-cat/ZhihuApis) 扩展。
