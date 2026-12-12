# -*- coding: utf-8 -*-
"""본문 텍스트를 뽑는다.

    python hwp5_text.py FILE.hwp                 # 화면으로
    python hwp5_text.py FILE.hwp -o out.txt
    python hwp5_text.py DIR -o outdir --all      # 폴더 안 .hwp 전부
"""
import sys, os, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwp5lib import HWP5, N   # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("-o", "--out")
    ap.add_argument("--all", action="store_true", help="src 를 폴더로 보고 전부 처리")
    a = ap.parse_args()

    # NFD 파일명 함정 — listdir 로 실제 엔트리를 받는다
    if a.all:
        d = Path(a.src)
        files = [d / n for n in os.listdir(d) if n.lower().endswith(".hwp")]
    else:
        files = [Path(a.src)]

    outdir = Path(a.out) if (a.all and a.out) else None
    if outdir:
        outdir.mkdir(parents=True, exist_ok=True)

    for f in sorted(files):
        with HWP5(str(f)) as doc:
            t = doc.text()
        if outdir:
            p = outdir / (N(f.stem) + ".txt")
            p.write_text(t, encoding="utf-8")
            print(f"   {N(f.name)[:44]:46s} {len(t):>8,}자 → {p.name}")
        elif a.out:
            Path(a.out).write_text(t, encoding="utf-8")
            print(f"   {len(t):,}자 → {a.out}")
        else:
            print(t)


if __name__ == "__main__":
    main()
