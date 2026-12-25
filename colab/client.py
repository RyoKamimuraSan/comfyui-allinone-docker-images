"""クラウドの Claude などから、Colab の ComfyUI で生成する。標準ライブラリだけで動く。

使い方:
    python client.py <connection.json> run <API形式のワークフロー.json> [--image 絵.png ...]
    python client.py <connection.json> status

connection.json は launcher.start が Drive に書く。--image の絵は同じ名前で input に入る。
生成物は Colab が Drive の output に保存するので、ここではファイル名だけを出す。
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


class Comfy:
    def __init__(self, connection):
        self.url = connection["url"].rstrip("/")
        # Cloudflare は Python 既定の User-Agent を拒むことがある
        self.headers = {"X-Comfy-Token": connection["token"], "User-Agent": "comfy-client"}

    def request(self, path, data=None, content_type="application/json"):
        headers = {**self.headers, **({"Content-Type": content_type} if data is not None else {})}
        with urllib.request.urlopen(urllib.request.Request(f"{self.url}/api{path}", data, headers), timeout=90) as response:
            return json.load(response)

    def upload(self, path):
        boundary = uuid.uuid4().hex
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{path.name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        return self.request("/upload/image", body, f"multipart/form-data; boundary={boundary}")["name"]

    def run(self, workflow, poll=5, timeout=3600):
        """投入して終わるまで待ち、出力のファイル名を返す。"""
        deadline = time.time() + timeout
        prompt_id = self.request("/prompt", json.dumps({"prompt": workflow}).encode())["prompt_id"]
        errors = missing = 0
        while time.time() < deadline:
            try:
                queue = self.request("/queue")  # 先に見る。逆だと、間に終わった物を「無い」と取り違える
                history = self.request(f"/history/{prompt_id}")
                errors = 0
                queued = any(item[1] == prompt_id for item in queue["queue_running"] + queue["queue_pending"])
                missing = 0 if queued or history else missing + 1
                if missing >= 3:
                    raise RuntimeError("投入した生成が無くなりました（ComfyUI の再起動か、待ちの取り消し）")
            except OSError:  # トンネルの一時的な切れ。生成は Colab で続いている
                errors += 1
                if errors > 12:
                    raise
                history = {}
            if entry := history.get(prompt_id):
                if entry["status"]["status_str"] != "success":
                    raise RuntimeError(json.dumps(entry["status"]["messages"][-1], ensure_ascii=False)[:3000])
                return ["/".join(filter(None, (f.get("subfolder"), f["filename"])))
                        for node in entry["outputs"].values() for files in node.values() if isinstance(files, list)
                        for f in files if isinstance(f, dict) and f.get("type") == "output"]
            time.sleep(poll)
        raise RuntimeError(f"{timeout}秒待っても終わりませんでした（生成は Colab で続いているかもしれません）")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("connection", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    run = sub.add_parser("run")
    run.add_argument("workflow", type=Path)
    run.add_argument("--image", type=Path, action="append", default=[])
    args = parser.parse_args()

    comfy = Comfy(json.loads(args.connection.read_text()))
    try:
        if args.command == "status":
            stats, queue = comfy.request("/system_stats"), comfy.request("/queue")
            for device in stats["devices"]:
                print(device["name"], f"VRAM 空き {device['vram_free'] / 1e9:.0f}/{device['vram_total'] / 1e9:.0f}GB")
            print("実行中", len(queue["queue_running"]), "待ち", len(queue["queue_pending"]))
            return
        for image in args.image:
            print("入力:", comfy.upload(image))
        started = time.time()
        for name in comfy.run(json.loads(args.workflow.read_text(encoding="utf-8"))):
            print("出力:", name)
        print(f"{time.time() - started:.0f}秒")
    except RuntimeError as e:
        sys.exit(str(e))
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:3000]}")


if __name__ == "__main__":
    main()
