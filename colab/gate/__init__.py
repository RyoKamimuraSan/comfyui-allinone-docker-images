"""トンネル越しのアクセスに鍵を求め、終了の前に受付を止める ComfyUI 拡張（colab/launcher.py が custom_nodes に置く）。

ComfyUI には認証が無く、URL を知った人は誰でも操作できる。cloudflared を通った要求
（Cloudflare が必ず Cf-Ray を付ける）は、鍵が合うときだけ通す。
鍵は ヘッダ X-Comfy-Token・URL の ?token=・Cookie のどれかで渡す。
Colab の公式の窓口と VM の中からの要求には Cf-Ray が無く、そのまま通る。

ユニットの残りが少なくなると launcher.watch が CLOSING_FILE を置く。その間は新しい生成を断る。
"""
import functools
import hmac
import json
import os

from aiohttp import web
from server import PromptServer

NODE_CLASS_MAPPINGS = {}
COOKIE = "comfy_token"
TOKEN = os.environ["COMFY_TUNNEL_TOKEN"]
CLOSING_FILE = os.environ["COMFY_CLOSING_FILE"]


def _matches(value):
    return bool(value) and hmac.compare_digest(value.encode(errors="surrogateescape"), TOKEN.encode())


async def _pass(request, handler):
    if request.method == "POST" and request.path in ("/prompt", "/api/prompt") and os.path.exists(CLOSING_FILE):
        message = "コンピューティング ユニットの残りが少ないので、新しい生成は受け付けません"
        return web.json_response({"error": {"type": "closing", "message": message}, "node_errors": {}}, status=503,
                                 dumps=functools.partial(json.dumps, ensure_ascii=False))
    return await handler(request)


@web.middleware
async def gate(request, handler):
    host = request.host.lower().split(":")[0]
    if "Cf-Ray" not in request.headers and not host.endswith(".trycloudflare.com"):
        return await _pass(request, handler)
    if _matches(request.query.get("token")) and request.path == "/":
        response = web.HTTPFound("/")
        response.set_cookie(COOKIE, TOKEN, httponly=True, secure=True, samesite="Lax")
        return response
    if _matches(request.headers.get("X-Comfy-Token")) or _matches(request.cookies.get(COOKIE)):
        return await _pass(request, handler)
    return web.Response(status=403, text="token required")


PromptServer.instance.app.middlewares.insert(0, gate)
