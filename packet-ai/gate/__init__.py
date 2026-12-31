"""公開したポートからのアクセスに鍵を求める ComfyUI 拡張（packet-ai/setup.sh が custom_nodes に置く）。

ComfyUI には認証が無く、packet.ai の Expose Port の URL は誰でも開ける。
GPU の中からの要求（127.0.0.1。SSH で引いたポートもここに入る）はそのまま通し、
それ以外は鍵が合うときだけ通す。
鍵は ヘッダ X-Comfy-Token・URL の /?token=…（Cookie に移して / へ戻す）・Cookie のどれかで渡す
（colab/ の gate・client.py と同じ渡し方）。
"""
import hmac
import ipaddress
import os

from aiohttp import web
from server import PromptServer

NODE_CLASS_MAPPINGS = {}
COOKIE = "comfy_token"
with open(os.environ["COMFY_TOKEN_FILE"], encoding="utf-8") as _f:
    TOKEN = _f.read().strip()
if len(TOKEN) < 16:
    raise RuntimeError("COMFY_TOKEN_FILE の鍵が短すぎる（16 文字以上）")


def _matches(value):
    return bool(value) and hmac.compare_digest(value.encode(errors="surrogateescape"), TOKEN.encode())


def _local(request):
    try:
        return ipaddress.ip_address((request.remote or "").split("%")[0]).is_loopback
    except ValueError:
        return False


@web.middleware
async def gate(request, handler):
    if _local(request):
        return await handler(request)
    if _matches(request.query.get("token")) and request.path == "/":
        response = web.HTTPFound("/")
        response.set_cookie(COOKIE, TOKEN, httponly=True, secure=request.secure, samesite="Lax")
        return response
    if _matches(request.headers.get("X-Comfy-Token")) or _matches(request.cookies.get(COOKIE)):
        return await handler(request)
    return web.Response(status=403, text="token required")


PromptServer.instance.app.middlewares.insert(0, gate)
