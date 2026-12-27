import uvicorn
from apis.zhihu_apis import ZhiHu_Apis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

apis = ZhiHu_Apis()
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _comments(data, key, method):
    if key not in data or "cookies_str" not in data:
        return {"code": 400, "message": f"请提供 {key} 和 cookies_str", "data": None}
    try:
        success, message, comments = method(data[key], data["cookies_str"])
    except Exception:
        return {"code": 400, "message": "处理评论失败", "data": None}
    return {"code": 200 if success else 400, "message": message,
            "data": comments if success else None}


@app.post("/get_article_all_comment")
def get_article_all_comment(data: dict):
    """读取专栏文章评论及回复。"""
    return _comments(data, "article_id", apis.get_article_all_comment)


@app.post("/get_answer_all_comment")
def get_answer_all_comment(data: dict):
    """读取回答评论及回复。"""
    return _comments(data, "answer_id", apis.get_answer_all_comment)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=5007)
