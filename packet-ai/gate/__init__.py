"""公開したポートからのアクセスに鍵を求める ComfyUI 拡張（packet-ai/setup.sh が custom_nodes に置く）。

ComfyUI には認証が無く、packet.ai の Expose Port の URL は誰でも開ける。
GPU の中からの要求（127.0.0.1。SSH で引いたポートもここに入る）はそのまま通し、
それ以外は鍵が合うときだけ通す。
鍵は ヘッダ X-Comfy-Token・URL の /?token=…（Cookie に移して / へ戻す）・Cookie のどれかで渡す
（colab/ の gate・client.py と同じ渡し方）。

通す鍵は2つ。COMFY_TOKEN_FILE の鍵（GPU の中で作る。人がブラウザで開くとき用）と、
COMFY_TOKEN_SHA256 が在れば、sha256 がそれに一致する鍵（外の道具が、鍵そのものを GPU に渡さずに決めるとき用）。
"""
import hashlib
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


TOKEN_SHA256 = os.environ.get("COMFY_TOKEN_SHA256", "").lower()
if TOKEN_SHA256 and (len(TOKEN_SHA256) != 64 or any(c not in "0123456789abcdef" for c in TOKEN_SHA256)):
    raise RuntimeError("COMFY_TOKEN_SHA256 は 16 進 64 文字")


def _matches(value):
    if not value:
        return False
    raw = value.encode(errors="surrogateescape")
    if hmac.compare_digest(raw, TOKEN.encode()):
        return True
    return bool(TOKEN_SHA256) and hmac.compare_digest(hashlib.sha256(raw).hexdigest(), TOKEN_SHA256)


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
        response.set_cookie(COOKIE, request.query["token"], httponly=True, secure=request.secure, samesite="Lax")
        return response
    if _matches(request.headers.get("X-Comfy-Token")) or _matches(request.cookies.get(COOKIE)):
        return await handler(request)
    return web.Response(status=403, text="token required")


PromptServer.instance.app.middlewares.insert(0, gate)
