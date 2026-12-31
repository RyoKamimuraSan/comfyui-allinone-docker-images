#!/usr/bin/env python3
"""Dockerfile の ENV（<種類>_URLS と COMFYUI_EXTRA_ARGS）を「名前<TAB>値」で出す。

packet.ai 用の setup.sh が、モデルの一覧を Dockerfile と二重に持たないために使う。
値の中の行継ぎ（バックスラッシュ + 改行）と余分な空白は、空白1つにまとめる。
"""
import re
import sys

ENV_RE = re.compile(r'^ENV\s+(\w+)="((?:[^"\\]|\\.)*)"\s*$', re.MULTILINE | re.DOTALL)


def parse(text: str) -> dict[str, str]:
    result = {}
    for name, raw in ENV_RE.findall(text):
        if name.endswith("_URLS") or name == "COMFYUI_EXTRA_ARGS":
            result[name] = " ".join(raw.replace("\\\n", " ").split())
    return result


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        for key, value in parse(f.read()).items():
            print(f"{key}\t{value}")
