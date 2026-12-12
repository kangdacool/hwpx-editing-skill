# -*- coding: utf-8 -*-
"""hwp5lib 핵심 파서를 합성 바이트로 시험한다 (실제 .hwp 없이 — 공개 CI 용).

    python selftest.py

본다: 레코드 머리(태그·크기, 확장 크기 0xFFF) · PARA_TEXT 의 제어문자 폭(확장 16바이트·문자 2바이트) ·
BMP 밖 문자(서로게이트 쌍)가 깨지지 않는지 · raw deflate(zlib -15) 왕복.
"""
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwp5lib import HWP5, decode_para_text  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def rec(tag, payload):
    size = len(payload)
    if size >= 0xFFF:
        return struct.pack("<I", tag | (0xFFF << 20)) + struct.pack("<I", size) + payload
    return struct.pack("<I", tag | (size << 20)) + payload


def utf16(s):
    return s.encode("utf-16-le")


def main():
    cases = []
    # 1) 레코드: 짧은 것 둘 + 확장 크기 하나
    big = b"x" * 5000
    raw = rec(66, b"ab") + rec(67, utf16("한")) + rec(68, big)
    got = list(HWP5.records(raw))
    cases.append(("레코드 셋 · 태그 순서", [t for t, _ in got] == [66, 67, 68]))
    cases.append(("확장 크기(≥0xFFF) 읽기", len(got[2][1]) == 5000))

    # 2) PARA_TEXT: 글자 + 확장 제어(코드 11, 16바이트) + 줄바꿈(13) + 탭(9, 16바이트)
    ext = struct.pack("<H", 11) + b"\x00" * 14
    tab = struct.pack("<H", 9) + b"\x00" * 14
    buf = utf16("가나") + ext + utf16("다") + struct.pack("<H", 13) + tab + utf16("라")
    cases.append(("제어문자 폭", decode_para_text(buf) == "가나 다\n\t라"))

    # 3) BMP 밖 문자(𠀀, 서로게이트 쌍) — 한 글자씩 chr() 하면 깨지는 자리
    s = decode_para_text(utf16("한\U00020000글"))
    cases.append(("서로게이트 쌍 보존", s == "한\U00020000글"))
    try:
        s.encode("utf-8")
        cases.append(("UTF-8 로 출력 가능", True))
    except UnicodeEncodeError:
        cases.append(("UTF-8 로 출력 가능", False))

    # 4) 본문 스트림 압축 형식(raw deflate) 왕복
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = c.compress(raw) + c.flush()
    cases.append(("raw deflate 왕복", zlib.decompress(packed, -15) == raw))

    ok = all(v for _, v in cases)
    for name, v in cases:
        print(("  ok  " if v else "  FAIL") + "  " + name)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
