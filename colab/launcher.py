"""Google Colab で ComfyUI を動かす。colab/*.ipynb から使う。

ノートブックには設定とモデルの一覧だけを書き、手順はここに置く。
colab/remote.py から起動したとき（COMFY_HEADLESS=1）は、ブラウザの許可が要る物（シークレット・Drive・
残高の読み取り）を使わず、環境変数と remote.py が置くファイルで受け渡す。
カスタムノードの一覧（custom-nodes/common.txt）とワークフローは Docker イメージと同じ物を使う。
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
APP = Path("/content/ComfyUI")
DRIVE = Path("/content/drive/MyDrive")
LOG = Path("/content/comfyui.log")
TUNNEL_LOG = Path("/content/cloudflared.log")
PORT = 8188
RUN = Path("/tmp")
MARKS = {"comfyui": b"main.py", "cloudflared": b"cloudflared"}
UNRESPONSIVE_MINUTES = 30
CLOSING_FILE = RUN / "comfyui.closing"
# 残高が尽きると、Colab は出力の保存を待たずに切断しうる。残り時間（分）がこれを切ったら順に畳む
CU_CLOSE, CU_CLEAR, CU_FORCE = 60, 20, 5  # 新しい生成を断る → 待ちを取り消す → 生成中でも切断する
FETCH_GRACE = 10 * 60  # Drive に残らないとき、最後の生成物を client.py が受け取り終えるまで待つ秒数
CLOUDFLARED_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
HEADLESS = os.environ.get("COMFY_HEADLESS") == "1"
UNITS_FILE = Path("/content/units.json")  # remote.py が書く残高
CONNECTION_FILE = Path("/content/connection.json")  # remote.py が読む接続先
# Colab に入っている CUDA 版を使い続ける（ノードの依存で入れ替わると GPU が使えなくなる）
KEEP = ("torch", "torchvision", "torchaudio")

_comfy = None
_tunnel = None
_units = None  # Units か UnitsFile。残高を読めないときは None
_secrets = {}
_connection = None  # 接続先を書いたファイル


def _run(cmd, **kw):
    result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if result.returncode:
        raise RuntimeError(f"失敗: {' '.join(map(str, cmd))}\n{result.stdout[-3000:]}")
    return result.stdout


def _secret(name):
    """Colab の「シークレット」（左の鍵の印）から読む。無ければ空。"""
    if HEADLESS:
        return os.environ.get(name, "")
    from google.colab import userdata
    if name in _secrets:
        return _secrets[name]
    try:
        if value := userdata.get(name):
            _secrets[name] = value
        return value or ""
    except userdata.SecretNotFoundError:
        return ""
    except Exception as e:  # 許可していない・時間切れなど。登録済みかもしれないので知らせる
        print(f"注意: シークレット {name} を読めませんでした（{type(e).__name__}）。鍵の印で、このノートブックに許可してください")
        return ""


def check_gpu(min_vram_gb):
    """ダウンロードを始める前に GPU を確かめる。"""
    try:
        out = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    except (RuntimeError, FileNotFoundError):
        raise SystemExit("GPU がありません。「ランタイム」→「ランタイムのタイプを変更」で GPU を選んでください。") from None
    name, mib = out.splitlines()[0].rsplit(",", 1)
    gb = int(mib) / 1024
    print(f"GPU: {name.strip()} / VRAM {gb:.0f}GB")
    if gb < min_vram_gb:
        raise SystemExit(
            f"VRAM が足りません（目安 {min_vram_gb}GB 以上）。"
            "「ランタイム」→「ランタイムのタイプを変更」で大きい GPU を選んでください。")


# ---------- 許可とユニットの残高 ----------

class Units:
    """コンピューティング ユニットの残り時間。公式の colab CLI（colab usage）と同じ窓口から読む。"""

    URL = "https://colab.research.google.com/tun/m/ccu-info"

    def __init__(self):
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        credentials, _ = google.auth.default(scopes=["openid", "https://www.googleapis.com/auth/userinfo.email"])
        self.session = AuthorizedSession(credentials)
        self.read()

    def read(self):
        response = self.session.get(self.URL, params={"authuser": "0"}, timeout=30,
                                    headers={"Accept": "application/json", "X-Colab-Client-Agent": "colab-cli"})
        response.raise_for_status()
        info = json.loads(response.text.removeprefix(")]}'"))
        self.balance, self.rate = float(info["currentBalance"]), float(info["consumptionRateHourly"])
        self.read_at = time.time()

    def minutes(self):
        """残り時間（分）。読めない間は、最後に読んだ値から使った分を引いて見積もる。"""
        try:
            self.read()
        except Exception as e:
            print(f"注意: ユニットの残高を読めないので見積もりで続けます（{type(e).__name__}）")
        return self._left()

    def _left(self):
        if self.balance <= 0:
            return 0
        if self.rate <= 0:
            return float("inf")
        return self.balance / self.rate * 60 - (time.time() - self.read_at) / 60


class UnitsFile(Units):
    """remote.py が置いた残高から見積もる。Google の認証をこのランタイムに渡さないため。"""

    def __init__(self):
        self.read()

    def read(self):
        info = json.loads(UNITS_FILE.read_text())
        self.balance, self.rate, self.read_at = info["balance"], info["rate"], info["read_at"]


def sign_in(save_to_drive=True):
    """人の許可が要る物を先に全部済ませる（長いダウンロードの後で人を待たないため）。"""
    global _units
    if HEADLESS:
        _units = UnitsFile()
        _check_units()
        return
    _secrets.clear()
    for name in ("COMFY_DRIVE_FOLDER", "CIVITAI_API_KEY", "HF_TOKEN"):
        _secret(name)
    if save_to_drive:
        from google.colab import drive
        drive.mount("/content/drive")
    try:
        from google.colab import auth
        auth.authenticate_user()
        _units = Units()
    except Exception as e:
        _units = None
        print(f"注意: ユニットの残高を読めません（{type(e).__name__}: {e}）。残高による自動の終了は働きません")
        return
    _check_units()


def _check_units():
    minutes = _units.minutes()
    print(f"ユニット: 残り {_units.balance:.1f}、1時間に {_units.rate:.1f}" + (f"（約{minutes / 60:.1f}時間）" if _units.rate > 0 else ""))
    if minutes < CU_CLOSE:
        raise SystemExit(f"ユニットの残りが{CU_CLOSE}分を切っているので始めません。「5. 終了」で切断してください")


# ---------- 準備 ----------

def _node_urls():
    lines = (REPO / "custom-nodes/common.txt").read_text(encoding="utf-8").splitlines()
    return [url for line in lines if (url := line.split("#")[0].strip())]


def _clone(url, dest):
    if dest.exists():
        return
    tmp = dest.with_name(f".{dest.name}.tmp")  # 途中で失敗した物を「入っている」とみなさないため
    shutil.rmtree(tmp, ignore_errors=True)
    _run(["git", "clone", "-q", "--depth", "1", "--recurse-submodules", "--shallow-submodules", url, str(tmp)])
    tmp.rename(dest)


def _pip(requirements, constraints):
    return subprocess.run(
        ["uv", "pip", "install", "--python", sys.executable, "-q", "-c", str(constraints), "-r", str(requirements)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def _clean_requirements(src, dest):
    """KEEP と pathlib（標準ライブラリと衝突する古い移植版）を除いて写す。"""
    skip = re.compile(rf"^\s*({'|'.join(KEEP)}|pathlib)\s*([<>=!~\[;#].*)?$", re.I)
    lines = src.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    dest.write_text("\n".join(line for line in lines if not skip.match(line)) + "\n", encoding="utf-8")


def install():
    """ComfyUI とカスタムノードを入れる。2回目からは入っている物を飛ばす。"""
    from importlib.metadata import version

    started = time.time()
    if not shutil.which("aria2c"):
        _run(["apt-get", "-qq", "update"])
        _run(["apt-get", "-qq", "install", "-y", "aria2"])
    if not shutil.which("uv"):
        _run([sys.executable, "-m", "pip", "install", "-q", "uv"])

    print("ComfyUI とカスタムノードを取得中…")
    _clone("https://github.com/comfyanonymous/ComfyUI.git", APP)
    nodes = APP / "custom_nodes"
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda url: _clone(url, nodes / Path(url).stem), _node_urls()))
    shutil.copytree(REPO / "colab/gate", nodes / "colab_gate", dirs_exist_ok=True)

    print("依存パッケージを導入中…")
    constraints = Path("/tmp/constraints.txt")
    constraints.write_text("".join(f"{name}=={version(name)}\n" for name in KEEP))
    tmp = Path("/tmp/requirements.txt")
    _clean_requirements(APP / "requirements.txt", tmp)
    result = _pip(tmp, constraints)
    if result.returncode:
        raise RuntimeError(f"ComfyUI の依存を入れられませんでした\n{result.stdout[-3000:]}")
    for req in sorted(nodes.glob("*/requirements.txt")):
        _clean_requirements(req, tmp)
        result = _pip(tmp, constraints)
        if result.returncode:
            print(f"注意: {req.parent.name} の依存を入れられませんでした\n{result.stdout[-800:]}")
    print(f"準備完了（{time.time() - started:.0f}秒）")


# ---------- モデル ----------

def download(models):
    """{ComfyUI からの相対フォルダ: [URL または ファイル名::URL, ...]} を並列で取る。"""
    env = {**os.environ, "CIVITAI_API_KEY": _secret("CIVITAI_API_KEY"), "HF_TOKEN": _secret("HF_TOKEN")}
    keys = [k for k in (env["CIVITAI_API_KEY"], env["HF_TOKEN"]) if k]

    def fetch(job):
        folder, entry = job
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (entry.split("::", 1)[0] if "::" in entry else entry.rsplit("/", 1)[-1])
        partial = Path(f"{path}.aria2")
        if path.exists() and partial.exists():  # 途中で切れた物。download_model.sh は在るだけで飛ばす
            path.unlink()
            partial.unlink()
        out = subprocess.run(["bash", str(REPO / "scripts/download_model.sh"), str(folder), entry],
                             env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
        if path.exists() and not partial.exists():
            print(f"  OK {path.name} ({path.stat().st_size / 1e9:.1f}GB)")
            return None
        for key in keys:
            out = out.replace(key, "***")
        return f"{path.name}\n{out[-600:]}"

    jobs = [(APP / folder, entry) for folder, entries in models.items() for entry in entries]
    if not jobs:
        return
    started = time.time()
    print(f"モデルを取得中…（{len(jobs)}個）")
    with ThreadPoolExecutor(3) as pool:
        failed = [f for f in pool.map(fetch, jobs) if f]
    if failed:
        raise RuntimeError("取得できなかったモデルがあります。もう一度実行すると、残りだけ取ります。\n" + "\n".join(failed))
    print(f"モデル取得完了（{time.time() - started:.0f}秒）")


def add_loras(text):
    """LoRA を足す。text は 1行に1つ、ファイル名::URL。"""
    entries = [line.strip() for line in text.splitlines() if line.strip()]
    for entry in entries:
        if not re.fullmatch(r"[^/\\:]+\.safetensors::https://\S+", entry):
            raise SystemExit(f"「ファイル名.safetensors::https://…」の形で書いてください: {entry.split('?')[0]}")
    download({"models/loras": entries})


# ---------- 起動 ----------

def _link_to_drive(local, remote):
    """local を Drive のフォルダへのリンクにする。在ったファイルは remote/colab_<日時> に移す。"""
    remote.mkdir(parents=True, exist_ok=True)
    if local.is_symlink():
        local.unlink()
    elif local.exists():
        if any(p.is_file() for p in local.rglob("*")):
            shutil.copytree(local, remote / time.strftime("colab_%Y%m%d_%H%M%S"))
        shutil.rmtree(local)
    local.parent.mkdir(parents=True, exist_ok=True)
    local.symlink_to(remote)


def _status(path="/system_stats", headers=None):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/api{path}", headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


def _spawn(name, command, log_path, **kw):
    """裏で動かす。セルの停止ボタン（SIGINT）が届かないよう、別のセッションにする。"""
    with log_path.open("w") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, **kw)
    (RUN / f"{name}.pid").write_text(str(process.pid))
    return process


def _stop(name, process=None):
    """前に動かした物を止める。カーネルを再起動した後は process が無いので、PID のファイルで探す。"""
    pid_file = RUN / f"{name}.pid"
    if not pid_file.exists():
        return
    pid = int(pid_file.read_text())

    def alive():
        if process and process.poll() is not None:
            return False
        try:
            command = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return False
        return MARKS[name] in command  # 別のプロセスに使い回された PID は止めない

    for sig, seconds in ((signal.SIGTERM, 20), (signal.SIGKILL, 10)):
        if not alive():
            break
        os.kill(pid, sig)
        deadline = time.time() + seconds
        while alive() and time.time() < deadline:
            time.sleep(0.2)
    pid_file.unlink()


def _start_tunnel():
    global _tunnel
    binary = Path("/content/cloudflared")
    if not binary.exists():
        tmp = binary.with_suffix(".tmp")
        urllib.request.urlretrieve(CLOUDFLARED_URL, tmp)
        tmp.chmod(0o755)
        tmp.rename(binary)
    _tunnel = _spawn("cloudflared", [str(binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"], TUNNEL_LOG)
    for _ in range(60):
        if _tunnel.poll() is not None:
            break
        # 失敗の記録に出る api.trycloudflare.com は除く
        if match := re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", TUNNEL_LOG.read_text()):
            return match.group(0)
        time.sleep(1)
    raise RuntimeError(f"トンネルを作れませんでした\n{TUNNEL_LOG.read_text()[-2000:]}")


def start(workflows, save_to_drive=True, tunnel=False, extra_args=()):
    """ComfyUI を起動して入口を表示する。もう一度呼ぶと再起動する。

    保存先は、シークレット COMFY_DRIVE_FOLDER（マイドライブの中のパス）。無ければ ComfyUI。
    トンネルを使うときは、クラウドの Claude（colab/client.py）が読めるよう、接続先を
    保存先の connection.json に書く。鍵は起動のたびに変わり、終了で消す。
    remote.py からのときは、Drive に繋がず（生成物は client.py が受け取る）、必ずトンネルを使う。
    """
    global _comfy, _connection
    if HEADLESS:
        save_to_drive, tunnel = False, True
        add_loras(os.environ.get("COMFY_LORAS", ""))
    _stop("cloudflared", _tunnel)
    _stop("comfyui", _comfy)
    if _connection:
        _connection.unlink(missing_ok=True)
        _connection = None

    flows = APP / "user/default/workflows"
    if save_to_drive:
        from google.colab import drive
        folder = _secret("COMFY_DRIVE_FOLDER").strip().strip("/") or "ComfyUI"
        drive.mount("/content/drive")
        root = DRIVE / folder
        _link_to_drive(APP / "output", root / "output")
        _link_to_drive(flows, root / "workflows")
        _connection = root / "connection.json"
        _connection.unlink(missing_ok=True)
        print(f"保存先: マイドライブ/{folder}")
    else:
        for link in (APP / "output", flows):
            if link.is_symlink():
                link.unlink()
        if HEADLESS:
            _connection = CONNECTION_FILE
    flows.mkdir(parents=True, exist_ok=True)
    for folder in workflows:
        for src in (REPO / "workflows" / folder).glob("*.json"):
            if not (flows / src.name).exists():
                shutil.copy(src, flows / src.name)

    CLOSING_FILE.unlink(missing_ok=True)
    token = secrets.token_urlsafe(24)
    # --enable-cors-header は ComfyUI の Origin 照合を外すため。Colab の窓口は Host が localhost に
    # 書き換わって照合に落ちうる。外からの守りは colab_gate と Colab 自身のログインが受け持つ
    command = [sys.executable, "main.py", "--listen", "127.0.0.1", "--port", str(PORT),
               "--enable-cors-header", "https://colab.research.google.com", *extra_args]
    _comfy = _spawn("comfyui", command, LOG, cwd=APP, env={**os.environ, "COMFY_TUNNEL_TOKEN": token, "COMFY_CLOSING_FILE": str(CLOSING_FILE)})
    print("ComfyUI を起動中…")
    deadline = time.time() + 600
    while _status() != 200:
        if _comfy.poll() is not None or time.time() > deadline:
            raise RuntimeError(f"ComfyUI が起動しませんでした\n{LOG.read_text()[-4000:]}")
        time.sleep(2)
    failed = re.findall(r"\(IMPORT FAILED\):\s*(\S+)", LOG.read_text())
    if failed:
        print("注意: 読み込めなかったノード:", ", ".join(Path(f).name for f in failed), f"（詳細は {LOG}）")

    if tunnel:
        # 鍵の拡張が効いていなければ公開しない
        tunnel_header = {"Cf-Ray": "check"}
        if _status(headers=tunnel_header) != 403 or _status(headers={**tunnel_header, "X-Comfy-Token": token}) != 200:
            raise RuntimeError(f"鍵の確認が効いていないため、トンネルは作りません（{LOG} を見てください）")
        url = _start_tunnel()
        if not HEADLESS:  # remote.py の記録に鍵を残さない
            print(f"\nComfyUI（ブラウザ・relay.py 共通。鍵つきなので人に渡さない）:\n{url}/?token={token}\n")
        if _connection:
            tmp = _connection.with_suffix(".tmp")
            tmp.write_text(json.dumps({"url": url, "token": token, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
            tmp.replace(_connection)
    else:
        from google.colab import output
        print("\nComfyUI を開く:")
        output.serve_kernel_port_as_window(PORT)


# ---------- 見張り ----------

def _get(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api{path}", timeout=30) as response:
        return json.load(response)


def _clear_pending():
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/queue", b'{"clear": true}', {"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=30).close()


def _units_run_out(running, pending, known, idle_seconds=0):
    """ユニットの残り時間に合わせて畳む。もう切断してよければ True。

    known が偽なら件数は前に読めたときの物で、空とは決めつけない。
    """
    minutes = _units.minutes()
    if minutes >= CU_CLOSE:
        if CLOSING_FILE.exists():  # 途中で買い足した
            CLOSING_FILE.unlink()
            print("ユニットが増えたので、受付を再開します")
        return False
    if not CLOSING_FILE.exists():
        CLOSING_FILE.touch()
        print(f"ユニットの残りが約{minutes:.0f}分です。新しい生成を断り、今ある分（生成中 {running}・待ち {pending}）を終えたら切断します")
        return False  # 受付を閉じる直前に入った生成を見落とさないよう、次の回で判断する
    if minutes < CU_FORCE:
        print("ユニットが尽きる前に切断します" + (f"（生成中 {running}・待ち {pending} は中断）" if running or pending else ""))
        return True
    if minutes < CU_CLEAR and pending:
        _clear_pending()
        print(f"残り約{minutes:.0f}分なので、待ちの{pending}件を取り消しました。生成中の物を終えたら切断します")
        return False
    return known and not (running or pending) and (not HEADLESS or idle_seconds > FETCH_GRACE)


def watch(idle_minutes=30):
    """生成が idle_minutes 分なければランタイムを切断して、課金を止める。0 なら切断しない。

    ComfyUI が落ちたときも、同じ時間だけ待って切断する。
    ユニットの残りが1時間を切ったら、区切りのよい所で切断する（_units_run_out）。
    """
    print(f"見張り中（{idle_minutes}分 生成が無ければ自動で切断）" if idle_minutes else "見張り中（自動の切断なし）")
    print("ユニットの残りが1時間を切ったら、生成の区切りで切断します" if _units else "ユニットの残高は見張りません（読めないため）")
    last_busy = last_answer = time.time()
    next_units = 0
    running = pending = 0
    last_done = None
    crashed = False
    while True:
        known = True
        if _comfy.poll() is not None:
            if not crashed:
                crashed = True
                running = pending = 0
                print("ComfyUI が止まりました。このセルを止めて「2. 起動」からやり直してください\n" + LOG.read_text()[-3000:])
        else:
            try:
                queue = _get("/queue")
                done = list(_get("/history?max_items=1"))  # 見に行く間に終わった短い生成も数える
                last_answer = time.time()
                running, pending = len(queue["queue_running"]), len(queue["queue_pending"])
                if running or pending or done != last_done:
                    last_busy = time.time()
                last_done = done
            except OSError:  # モデルの読み込み中は返事が遅れることがある。しばらくは生成中とみなす
                known = False
                if time.time() - last_answer < UNRESPONSIVE_MINUTES * 60:
                    last_busy = time.time()
        # 畳んでいる間は毎回、ふだんは1分に1回見る
        if _units and (CLOSING_FILE.exists() or time.time() >= next_units):
            next_units = time.time() + 60
            try:
                run_out = _units_run_out(running, pending, known, time.time() - last_busy)
            except OSError:  # ComfyUI が返事をしない。次の回でやり直す
                run_out = False
            if run_out:
                shutdown()
                return
        if idle_minutes and time.time() - last_busy > idle_minutes * 60:
            print("生成が無いので切断します")
            shutdown()
            return
        time.sleep(15)


def shutdown():
    """Drive への書き込みを終えてから、ランタイムを切断・削除する。"""
    from google.colab import drive, runtime
    _stop("cloudflared", _tunnel)
    _stop("comfyui", _comfy)
    if _connection:
        _connection.unlink(missing_ok=True)
    if DRIVE.exists():
        try:
            drive.flush_and_unmount()
        except Exception as e:
            raise RuntimeError("Drive への保存を終えられなかったので、切断していません（課金は続きます）。Drive の空きを確かめ、"
                               "もう一度実行するか、「ランタイム」→「ランタイムを接続解除して削除」で終えてください") from e
    runtime.unassign()
