# /// script
# requires-python = ">=3.12"
# dependencies = ["google-colab-cli==0.8.1"]
# ///
"""クラウドの Claude などから、Colab の GPU を起動・確認・切断する。Linux / macOS で動く。

使い方:
    uv run colab/remote.py start wan22|minimax_h3 [--gpu G4 --gpu A100] [--lora 名前.safetensors::https://…]
    uv run colab/remote.py status    （start が途中で切れたときは、これで接続先を受け取れる）
    uv run colab/remote.py stop

start は GPU を G4、A100 の順に試し、ノートブックと同じ手順で準備して、接続先を
~/.config/comfy-colab/connection.json に書いて終わる（モデルの取得で10分以上かかることがある）。
生成は colab/client.py で送る。Drive には繋がないので、生成物は --out で受け取る。
使い終わったら stop。忘れても、30分 生成が無いときとユニットの残りが1時間を切ったときは、
ランタイムが自分で切断する。始めから終わりまでに失敗したときも切断する。

認証は環境変数 COLAB_REFRESH_TOKEN（colab/auth_setup.ipynb で作る）。使える範囲は Colab の操作と
メールアドレスの確認だけ。CIVITAI_API_KEY・HF_TOKEN もあれば Colab に渡す。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from importlib import resources
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path.home() / ".config/comfy-colab"
CONNECTION = STATE / "connection.json"
LOG = STATE / "job.log"
SESSION = "comfy"
GPUS = ("G4", "A100")
SCOPES = ["https://www.googleapis.com/auth/userinfo.email", "https://www.googleapis.com/auth/colaboratory"]
# 起動の直後は使用量が 0 と出ることがある。そのときは多めに見積もる（残り時間を長く読み違えないため）
RATE_IF_UNKNOWN = 15.0
START_TIMEOUT, GRACE = 60 * 60, 20 * 60


def write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(text)


def sign_in():
    """公式の CLI が読む場所に認証を置く。CLI 自身のログインは範囲が広い（Google Cloud 全体など）ので使わない。"""
    token = os.environ.get("COLAB_REFRESH_TOKEN", "").strip()
    if not token:
        sys.exit("環境変数 COLAB_REFRESH_TOKEN がありません。colab/auth_setup.ipynb で作って、環境の設定に登録してください")
    config = json.loads((resources.files("colab_cli") / "oauth_config.json").read_text())["installed"]
    write_private(Path.home() / ".config/colab-cli/token.json", json.dumps({
        "refresh_token": token, "client_id": config["client_id"], "client_secret": config["client_secret"],
        "token_uri": config["token_uri"], "scopes": SCOPES}))


def redact(text):
    """CLI の失敗の出力には、ランタイムを操作できる鍵が URL ごと出ることがある。"""
    return re.sub(r"(token(?:=|%3D|['\"]?\s*:\s*['\"]?))[^&\s'\"]+", r"\1***", text, flags=re.I)


def command(*args):
    return [sys.executable, "-m", "colab_cli.cli", *args]


def environment():
    # 鍵束を使わせない（使えると上のファイルが鍵束へ移され、環境変数を替えても古い認証が残る）
    return {**os.environ, "PYTHON_KEYRING_BACKEND": "keyring.backends.fail.Keyring", "COLAB_CLI_REQUEST_TIMEOUT": "300",
            "COLAB_CLI_ASSIGN_RETRIES": "0"}  # 空きが無ければ、待たずに次の GPU へ


def colab(*args, check=True):
    result = subprocess.run(command(*args), env=environment(), stdin=subprocess.DEVNULL, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and "To authorize colab-cli" in result.stderr:
        sys.exit("Google の認証が使えません（取り消しか期限切れ）。colab/auth_setup.ipynb で作り直してください")
    if check and result.returncode:
        raise RuntimeError(f"colab {args[0]} に失敗\n{redact(result.stdout + result.stderr)[-2000:]}")
    return result


def sessions():
    """[(名前, 場所, GPU)]。名前が ? の物は、ここで起動した物ではない（ブラウザで開いた物など）。"""
    return re.findall(r"^\[(.+?)\] (\S+) \| Hardware: (\S+)", colab("sessions").stdout, re.M)


def running():
    return any(name == SESSION for name, _, _ in sessions())


def usage():
    out = colab("usage").stdout
    return [float(re.search(rf"{label}: ([-\d.]+)", out).group(1)) for label in ("Current balance", "Usage rate")]


def push_units():
    """残高をランタイムに知らせる（launcher.UnitsFile が読む）。"""
    balance, rate = usage()
    path = STATE / "units.json"
    write_private(path, json.dumps({"balance": balance, "rate": rate or RATE_IF_UNKNOWN, "read_at": time.time()}))
    colab("upload", "-s", SESSION, str(path), "content/units.json")


def allocate(gpus):
    known = {endpoint for _, endpoint, _ in sessions()}
    for gpu in gpus:
        result = colab("new", "-s", SESSION, "--gpu", gpu, check=False)
        if result.returncode == 0:
            print(f"GPU: {gpu}")
            return
        print(f"{gpu} は使えませんでした: {redact(result.stdout + result.stderr).strip()[-500:]}")
        # 返事が遅れただけで割り当てられていることがある。残すと課金が続く
        for _, endpoint, _ in sessions():
            if endpoint not in known:
                colab("stop", "-s", endpoint)
    sys.exit("使える GPU がありませんでした")


def push_env(loras):
    """鍵などを渡す。job に書くと、CLI が手元に残す実行の履歴に平文で残る。"""
    env = {"COMFY_HEADLESS": "1", "COMFY_LORAS": "\n".join(loras)}
    env |= {name: os.environ[name] for name in ("CIVITAI_API_KEY", "HF_TOKEN") if os.environ.get(name)}
    path = STATE / "env.json"
    write_private(path, json.dumps(env))
    try:
        colab("upload", "-s", SESSION, str(path), "content/env.json")
    finally:
        path.unlink()


def job(notebook):
    """ノートブックのコードを1つにまとめる。送り終えれば、こちらが落ちても Colab 側だけで最後まで進む。"""
    cells = json.loads((HERE / f"{notebook}.ipynb").read_text(encoding="utf-8"))["cells"]
    source = "\n\n".join("".join(cell["source"]) for cell in cells if cell["cell_type"] == "code")
    return f"""import json, os
with open("/content/env.json") as f:
    os.environ.update(json.load(f))
os.remove("/content/env.json")
if not get_ipython().run_cell({source!r}).success:
    from google.colab import runtime
    print("失敗したので切断します", flush=True)
    runtime.unassign()
    raise SystemExit(1)
"""


def receive_connection():
    """準備が済んでいれば、接続先を受け取って True。"""
    tmp = STATE / f"connection.{os.getpid()}.tmp"  # start の待ちと status が重なってもよいよう分ける
    write_private(tmp, "")
    if colab("download", "-s", SESSION, "content/connection.json", str(tmp), check=False).returncode:
        tmp.unlink(missing_ok=True)
        return False
    tmp.chmod(0o600)
    tmp.replace(CONNECTION)
    return True


def start(notebook, gpus, loras):
    if running():
        sys.exit("もう起動しています。status で確かめるか、stop で切断してください")
    CONNECTION.unlink(missing_ok=True)
    try:
        allocate(gpus)
        push_units()
        push_env(loras)
        script = STATE / "job.py"
        write_private(script, job(notebook))
        write_private(LOG, "")
        with LOG.open("a") as log:
            process = subprocess.Popen(command("exec", "-s", SESSION, "-f", str(script), "--timeout", "0"), env=environment(),
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        print("準備中…（記録:", LOG, "）", flush=True)
        deadline = time.time() + START_TIMEOUT
        lost = False
        while True:
            if process.poll() is not None and not lost:
                # 失敗ならランタイムは自分で切断している。残っていれば、通信が切れただけで準備は続いている
                lost = True
                deadline = min(deadline, time.time() + GRACE)
            if time.time() > deadline or lost and not running():
                raise RuntimeError(f"起動できませんでした\n{redact(LOG.read_text())[-4000:]}")
            if receive_connection():
                break
            time.sleep(15)
    except BaseException:
        stop()  # 課金を残さない
        raise
    print("起動しました。接続先:", CONNECTION)
    try:
        push_units()  # 使用量が出そろった後の値に直す
    except RuntimeError as e:
        print(f"注意: 残高を送れませんでした。始めの見積もりで続けます\n{e}")


def status():
    found = sessions()
    for name, endpoint, gpu in found:
        print(f"{'この道具で起動' if name == SESSION else 'ほかで起動'}: {gpu} {endpoint}")
    if not found:
        print("動いているランタイムはありません")
    balance, rate = usage()
    print(f"ユニット: 残り {balance:.1f}、1時間に {rate:.1f}" + (f"（約{balance / rate:.1f}時間）" if rate else ""))
    if any(name == SESSION for name, _, _ in found):
        push_units()
        if CONNECTION.exists() or receive_connection():  # start が途中で切れていても、ここで受け取れる
            print("接続先:", CONNECTION)
        else:
            print("まだ準備中です")
        if LOG.exists():
            print("--- 記録の終わり\n" + redact(LOG.read_text())[-1500:])


def stop(endpoint=None):
    target = endpoint or SESSION
    if target == SESSION:
        CONNECTION.unlink(missing_ok=True)
    if any(target in (name, place) for name, place, _ in sessions()):
        colab("stop", "-s", target)
    left = sessions()
    if any(target in (name, place) for name, place, _ in left):
        sys.exit("切断できていません。もう一度 stop するか、https://colab.research.google.com の「セッションの管理」で終えてください")
    print("切断しました" + (f"（ほかで起動した物が {len(left)} つ動いています。status で確かめてください）" if left else "。動いているランタイムはありません"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("start")
    s.add_argument("notebook", choices=["wan22", "minimax_h3"])
    s.add_argument("--gpu", action="append", choices=["G4", "A100", "L4", "H100"], help="試す順に書く。省くと G4、A100")
    s.add_argument("--lora", action="append", default=[], help="ファイル名.safetensors::https://…")
    sub.add_parser("status")
    s = sub.add_parser("stop")
    s.add_argument("endpoint", nargs="?", help="status に出る場所。省くと、この道具で起動した物")
    args = parser.parse_args()

    sign_in()
    try:
        if args.command == "start":
            start(args.notebook, args.gpu or GPUS, args.lora)
        elif args.command == "status":
            status()
        else:
            stop(args.endpoint)
    except RuntimeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
