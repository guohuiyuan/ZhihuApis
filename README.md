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

# ZhihuApis · 知乎 Skill

在 Codex 里输入 `$zhihu` 即可搜索知乎、读取回答和专栏文章、整理评论与楼中楼，或导出 JSON 和 Markdown。Skill 直接调用本地脚本，无需启动 FastAPI。原有 HTTP 接口仍可单独使用。

## 安装到 Codex

安装 Python 3.10+、Node.js 20+ 和 Git，在用户的 Skills 目录下克隆 [main 分支](https://github.com/guohuiyuan/ZhihuApis/tree/main)。如果配置过 `CODEX_HOME`，请把下面的 `~/.codex` 换成对应目录。

```sh
git clone --branch main https://github.com/guohuiyuan/ZhihuApis.git ~/.codex/skills/zhihu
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
- 每个子命令均可加 `--help` 查看参数。运行 `python -m unittest discover -s tests -v` 可执行离线测试。

仅处理有权访问的内容，尊重用户隐私和平台规则。

## FastAPI 评论服务

### ⛳ 运行环境

- Python 3.10+
- Node.js 20+

### 🎯 本地安装

```bash
pip install -r requirements.txt
npm install
```

### 🚀 运行项目

```bash
python App.py
```

服务启动后访问 http://localhost:5007/docs 查看交互式 API 文档。

### 🎨 Cookie 配置

在浏览器中打开 [www.zhihu.com](https://www.zhihu.com)，**登录账号**后按 `F12` 打开开发者工具，点击「网络」→ 找任意一个 API 请求 → 复制请求头中的 `Cookie` 字段值。

> ⚠️ 注意：必须登录后获取的 Cookie 才有效，其中 `d_c0` 字段用于 x-zse-96 签名计算，缺失将导致请求失败。

将获取到的 Cookie 字符串作为 `cookies_str` 参数传入接口，格式如下：

```
_zap=xxx; d_c0=xxx; z_c0=xxx; ...
```

## 📡 接口说明

### POST `/get_article_all_comment`

获取知乎**专栏文章**的全部评论（含所有楼中楼子评论）。

**请求参数**

| 字段          | 类型  | 必填 | 说明               |
|-------------|-----|----|------------------|
| article_id  | str | 是  | 文章 ID（URL 中的数字部分）|
| cookies_str | str | 是  | 知乎登录 Cookie 字符串  |

**请求示例**

```bash
curl -X POST http://localhost:5007/get_article_all_comment \
  -H "Content-Type: application/json" \
  -d '{
    "article_id": "685931722",
    "cookies_str": "_zap=xxx; d_c0=xxx; z_c0=xxx"
  }'
```

**响应示例**

```json
{
  "code": 200,
  "message": "成功",
  "data": [
    {
      "id": 123456789,
      "author": {
        "name": "用户昵称",
        "avatar_url": "https://..."
      },
      "content": "评论内容",
      "like_count": 42,
      "child_comment_count": 3,
      "child_comments": [
        {
          "id": 987654321,
          "author": { "name": "回复用户" },
          "content": "子评论内容"
        }
      ]
    }
  ]
}
```

---

### POST `/get_answer_all_comment`

获取知乎**回答**的全部评论（含所有楼中楼子评论）。

**请求参数**

| 字段          | 类型  | 必填 | 说明               |
|-------------|-----|----|------------------|
| answer_id   | str | 是  | 回答 ID（URL 中的数字部分）|
| cookies_str | str | 是  | 知乎登录 Cookie 字符串  |

**请求示例**

```bash
curl -X POST http://localhost:5007/get_answer_all_comment \
  -H "Content-Type: application/json" \
  -d '{
    "answer_id": "3333952807",
    "cookies_str": "_zap=xxx; d_c0=xxx; z_c0=xxx"
  }'
```

**响应示例**

```json
{
  "code": 200,
  "message": "成功",
  "data": [
    {
      "id": 111222333,
      "author": {
        "name": "用户昵称"
      },
      "content": "评论内容",
      "child_comment_count": 2,
      "child_comments": [
        {
          "id": 444555666,
          "author": { "name": "回复用户" },
          "content": "子评论内容"
        }
      ]
    }
  ]
}
```

## 兼容原有搜索脚本（`zhihu_search.py`）

命令行脚本，直接吃 `cookie.txt` 里的登录 Cookie，走 `search_v3` 接口取搜索结果并落 JSON。

```bash
python zhihu_search.py --check                       # 只验 Cookie 登录态
python zhihu_search.py "主诊断选择 ICD" --pages 2     # 综合搜索，翻 2 页
python zhihu_search.py "ICD-10" --type question      # 只搜问题
python zhihu_search.py "病案编码" --type column       # 只搜专栏
```

| 参数 | 说明 |
|---|---|
| `--type` | `general`（综合，默认）/ `question` / `people` / `column` / `topic` |
| `--pages` | 翻页数，每页 20 条 |
| `--out` | 结果 JSON 路径，默认 `zhihu_search_<query>.json` |
| `--md` | 同时写 Markdown（索引表 + 长文全文），可跟路径 |
| `--min-chars` | Markdown 收录全文的字数门槛，默认 1000 |
| `--from-json` | 不重新搜索，把已有结果 JSON 渲染成 Markdown |

例：先搜后渲染，或直接拿旧结果重排

```bash
python zhihu_search.py "Python" --pages 2 --md --min-chars 1000
python zhihu_search.py --from-json zhihu_search_Python.json --md python.md
```

要点：

- **只有这 5 个 tab 能搜**。`answer`、`article`、`content`、`video` 不是知乎搜索页的标签页，接口会返回空数组；文章/回答需要从 `general` 结果里按 `object.type` 过滤。
- `general` 结果里的 `object.content` 就是**整篇正文 HTML**，脚本会转成纯文本存进 JSON 的 `content` 字段，可直接落库。
- `--check` 失败会返回非零退出码。登录过期时请在本机更新 Cookie 文件。

## 🐳 Docker 部署

```bash
docker build -t zhihu-platform .
docker run -d -p 5007:5007 zhihu-platform
```

## 🍥 日志

| 日期       | 说明                               |
|----------|------------------------------------|
| 26/04/10 | 项目初始化，完成文章与回答评论全量抓取 API 封装 |


## 🤝 欢迎贡献 PR

本项目欢迎任何形式的贡献！如果你有新功能想法、Bug 修复或文档改进，欢迎提交 PR。

- Fork 本仓库并在新分支上开发
- 保持代码风格与现有代码一致
- PR 描述中请简要说明改动内容和目的
- 也欢迎通过 [Issue](https://github.com/guohuiyuan/ZhihuApis/issues) 提出建议或报告问题

## 致谢

本项目基于 [cv-cat/ZhihuApis](https://github.com/cv-cat/ZhihuApis) 扩展。
