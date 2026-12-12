# -*- coding: utf-8 -*-
"""박혀 있는 그림을 꺼낸다. 원본 BMP를 그대로 두지 않고 적당한 크기·형식으로 저장.

    python hwp5_images.py FILE.hwp -o outdir/
    python hwp5_images.py FILE.hwp -o outdir/ --headers titles.txt

--headers 를 주면 «제목 한 줄 = 한 폴더»로 나눈다. 정리본·교재에서
그림이 어느 장의 것인지 붙일 때 쓴다. 제목과 안 붙은 그림은 _미상 으로 간다.
"""
import sys, re, csv, argparse, unicodedata
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwp5lib import HWP5, N   # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
SAFE = re.compile(r'[\/:*?"<>|]')


def safe(s, n=40):
    return SAFE.sub("", unicodedata.normalize("NFC", s)).strip()[:n] or "무제"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--headers", help="한 줄에 제목 하나. 이 제목으로 폴더를 나눈다")
    ap.add_argument("--max-edge", type=int, default=1600)
    a = ap.parse_args()

    heads = []
    if a.headers:
        heads = [l.strip() for l in Path(a.headers).read_text(encoding="utf-8").split("\n")
                 if l.strip()]

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, seq = [], defaultdict(int)

    with HWP5(a.src) as doc:
        off = doc.find_picture_id_offset()
        if off is None:
            print("그림 id 오프셋을 찾지 못했습니다 — 그림이 없거나 형식이 다릅니다")
            return
        pics = doc.pictures(headers=heads, offset=off)
        print(f"=== 그림 배치 {len(pics)}회 · offset {off}")
        for sec, bid in pics:
            sub = out / (safe(sec) if sec else "_미상")
            sub.mkdir(parents=True, exist_ok=True)
            seq[str(sub)] += 1
            saved = doc.save_image(bid, sub / f"p{seq[str(sub)]:03d}", max_edge=a.max_edge)
            if not saved:
                continue
            p = Path(saved)
            rows.append([N(sec or ""), p.parent.name, p.name, bid, p.stat().st_size])

    with (out / "_index.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["섹션", "폴더", "파일", "BinData id", "바이트"])
        w.writerows(rows)
    mb = sum(r[4] for r in rows) / 1e6
    unk = sum(1 for r in rows if r[1] == "_미상")
    print(f"=== 저장 {len(rows)}장 ({mb:.0f} MB) · 섹션 미상 {unk}장")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
