"""トンネル越しのアクセスに鍵を求める ComfyUI 拡張（colab/launcher.py が custom_nodes に置く）。

ComfyUI には認証が無く、URL を知った人は誰でも操作できる。cloudflared を通った要求
（Cloudflare が必ず Cf-Ray を付ける）は、鍵が合うときだけ通す。
鍵は ヘッダ X-Comfy-Token・URL の ?token=・Cookie のどれかで渡す。
Colab の公式の窓口と VM の中からの要求には Cf-Ray が無く、そのまま通る。
"""
import hmac
import os

from aiohttp import web
from server import PromptServer

NODE_CLASS_MAPPINGS = {}
COOKIE = "comfy_token"
TOKEN = os.environ["COMFY_TUNNEL_TOKEN"]


def _matches(value):
    return bool(value) and hmac.compare_digest(value.encode(errors="surrogateescape"), TOKEN.encode())


@web.middleware
async def gate(request, handler):
    if "Cf-Ray" not in request.headers and not request.host.endswith(".trycloudflare.com"):
        return await handler(request)
    if _matches(request.query.get("token")) and request.path == "/":
        response = web.HTTPFound("/")
        response.set_cookie(COOKIE, TOKEN, httponly=True, secure=True, samesite="Lax")
        return response
    if _matches(request.headers.get("X-Comfy-Token")) or _matches(request.cookies.get(COOKIE)):
        return await handler(request)
    return web.Response(status=403, text="token required")


PromptServer.instance.app.middlewares.insert(0, gate)
