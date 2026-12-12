# -*- coding: utf-8 -*-
"""무엇이 들어 있나 — 스트림·레코드·그림 개요.

    python hwp5_inspect.py FILE.hwp [FILE2.hwp ...]
"""
import sys, os
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwp5lib import HWP5, N, TAG_PARA_TEXT, TAG_PICTURE   # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
NAMES = {66: "PARA_HEADER", 67: "PARA_TEXT", 68: "CHAR_SHAPE", 69: "LINE_SEG",
         70: "PARA_RANGE_TAG", 71: "CTRL_HEADER", 72: "LIST_HEADER",
         76: "SHAPE_COMPONENT", 85: "SHAPE_COMPONENT_PICTURE"}


def one(path):
    p = Path(path)
    with HWP5(str(p)) as doc:
        print(f"\n=== {N(p.name)}  ({p.stat().st_size/1e6:.1f} MB)")
        print(f"    본문 압축: {'예' if doc.compressed else '아니오'}")
        bins = doc.bindata_ids()
        ext = Counter(v.rsplit('.', 1)[-1].lower() for v in bins.values())
        print(f"    BinData {len(bins)}개  {dict(ext) if ext else ''}")
        tc = doc.tag_counts()
        print(f"    레코드 {sum(tc.values()):,}개")
        for tag, n in tc.most_common(8):
            print(f"        tag {tag:3d} {NAMES.get(tag, ''):24s} {n:7,}")
        if tc.get(TAG_PICTURE):
            off = doc.find_picture_id_offset(verbose=True)
            print(f"    그림 id offset: {off}")
            if off is not None:
                pics = doc.pictures(offset=off)
                print(f"    그림 배치 {len(pics)}회 · 서로 다른 이미지 "
                      f"{len({b for _, b in pics})}종 · 미사용 "
                      f"{len(set(bins) - {b for _, b in pics})}개")
        txt = doc.text()
        print(f"    본문 {len(txt):,}자 · {txt.count(chr(10))+1:,}줄")
        if len(txt) < 40 * max(1, tc.get(TAG_PARA_TEXT, 1)) / 10:
            print("    ⚠️ 글자가 거의 없습니다 — 스캔 문서일 수 있습니다")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print(__doc__); sys.exit(1)
    for a in args:
        one(a)
