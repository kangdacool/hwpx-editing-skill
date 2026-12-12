# -*- coding: utf-8 -*-
"""
##################################################
#####  hwp5lib — 레거시 .hwp 읽기 (읽기 전용)   #####
##################################################

한글(HWP 5.0)은 OLE 복합문서다. olefile + zlib 만으로 본문 텍스트와
박혀 있는 그림을 꺼낼 수 있다. 한글(Hancom)도 COM도 필요 없다.

    from hwp5lib import HWP5, open_hwp
    doc = open_hwp("정리본.hwp")          # NFD 파일명도 알아서 찾는다
    print(doc.text()[:200])
    for sec, bin_id in doc.pictures(headers=titles):
        ...

함정은 SKILL.md 에 정리되어 있다. 요약하면 넷이다.
  · 제어문자 폭이 3종이고 «탭(9)이 16바이트»다        → decode_para_text
  · BinData 번호가 16진수다                          → bindata_ids
  · 그림 id 오프셋은 파일로 확인해야 한다              → find_picture_id_offset
  · 표·글상자 안 글자는 안 나온다                     → looks_truncated
"""
import io
import os
import re
import struct
import unicodedata
import zlib

import olefile

__all__ = ["HWP5", "open_hwp", "decode_para_text", "looks_truncated",
           "TAG_PARA_TEXT", "TAG_PICTURE", "TAG_SHAPE"]

TAG_PARA_TEXT = 67          # HWPTAG_PARA_TEXT
TAG_SHAPE = 76              # HWPTAG_SHAPE_COMPONENT
TAG_PICTURE = 85            # HWPTAG_SHAPE_COMPONENT_PICTURE

# 제어문자 폭 — 이 표가 틀리면 스트림이 밀려 텍스트가 통째로 깨진다
EXTENDED_CTRL = {1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23}   # 16바이트
INLINE_CTRL = {4, 5, 6, 7, 8, 9, 19, 20}                             # 16바이트 (9=탭)
CHAR_CTRL = {0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31}              # 2바이트

_JOSA = ("을", "를", "이", "가", "은", "는", "에", "의", "로", "와", "과",
         "및", "하여", "하고", "에서", "으로")
_END_OK = ("?", ".", "!", "다", "까", "요", "음", "함", "됨", "것")


def N(s):
    return unicodedata.normalize("NFC", str(s))


def open_hwp(path_or_dir, contains=None):
    """NFD 파일명 함정을 피해 연다.

    파일 경로를 그대로 주거나, (폴더, 이름조각) 으로 찾게 할 수 있다.
    Google Drive·macOS 를 거친 한글 파일명은 NFD라 리터럴 경로로 안 열린다.
    """
    if contains is None and os.path.isfile(path_or_dir):
        return HWP5(path_or_dir)
    d = path_or_dir
    key = N(contains or "")
    for n in os.listdir(d):
        if n.lower().endswith(".hwp") and key in N(n):
            return HWP5(os.path.join(d, n))
    raise FileNotFoundError(f"{d} 안에서 '{contains}' 를 가진 .hwp 를 찾지 못했습니다")


def decode_para_text(buf):
    """PARA_TEXT payload → 문자열. 제어문자 폭을 반드시 지키다.

    ⚠ 코드 유닛을 모아 UTF-16LE 로 «한 번에» 디코드한다.
    chr(code) 로 하나씩 바꾸면 BMP 밖 문자의 서로게이트 «쌍»이 깨져
    lone surrogate 가 남고, 출력할 때 UnicodeEncodeError 로 «문서 전체가» 죽는다.
    ⚠⚠ 그러면 «표가 안 나온다»로 오진하기 쉬우니, 텍스트가 빈므로 보이면
       먼저 traceback 을 읽어라. (2026-09-09 원광대 초빙공고 .hwp 에서 실측 —
       우회 파서를 새로 짜는 데 한 시간을 썼고, 원인은 이 한 줄이었다.)
    """
    units, i, n = [], 0, len(buf)
    while i + 1 < n:
        code = buf[i] | (buf[i + 1] << 8)
        if code in EXTENDED_CTRL or code in INLINE_CTRL:
            units.append(9 if code == 9 else 32)      # \t 또는 공백
            i += 16
        elif code in CHAR_CTRL:
            if code in (10, 13):
                units.append(10)                       # \n
            i += 2
        else:
            units.append(code)
            i += 2
    if not units:
        return ""
    raw = struct.pack("<%dH" % len(units), *units)
    return raw.decode("utf-16-le", errors="replace")


def looks_truncated(s):
    """표·글상자 때문에 문장이 잘렸는지. 확실하지 않으니 «의심»으로만 쓴다."""
    s = (s or "").strip()
    if not s:
        return True
    if s.endswith(_END_OK):
        return False
    if s.endswith(_JOSA):
        return True
    return bool(re.search(r"[A-Za-z0-9]$", s))


class HWP5:
    """읽기 전용 핸들. with 문으로 쓰거나 close() 를 부른다."""

    def __init__(self, path):
        self.path = path
        self.ole = olefile.OleFileIO(path)
        head = self.ole.openstream("FileHeader").read(37)
        self.compressed = bool(head[36] & 1)

    # ------------------------------------------------ 기본
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def close(self):
        try:
            self.ole.close()
        except Exception:
            pass

    def streams(self):
        return self.ole.listdir()

    def _body_entries(self):
        return sorted(e for e in self.ole.listdir() if e and e[0] == "BodyText")

    def _raw(self, entry):
        raw = self.ole.openstream(entry).read()
        if self.compressed:
            raw = zlib.decompress(raw, -15)
        return raw

    # ------------------------------------------------ 레코드
    @staticmethod
    def records(raw):
        """(tag, payload) 를 문서 순서대로. size==0xFFF 면 확장 4바이트를 읽는다."""
        i, n = 0, len(raw)
        while i + 4 <= n:
            h, = struct.unpack_from("<I", raw, i)
            i += 4
            tag, size = h & 0x3FF, (h >> 20) & 0xFFF
            if size == 0xFFF:
                size, = struct.unpack_from("<I", raw, i)
                i += 4
            yield tag, raw[i:i + size]
            i += size

    def walk(self, headers=None):
        """(tag, payload, 현재섹션) 을 문서 순서대로.

        headers 를 주면 그 제목이 나올 때마다 «현재 섹션»이 바뀐다.
        그림이 어느 장의 것인지 붙일 때 쓴다.
        """
        hset = {h.strip() for h in (headers or [])}
        cur = None
        for entry in self._body_entries():
            for tag, payload in self.records(self._raw(entry)):
                if tag == TAG_PARA_TEXT and hset:
                    for line in decode_para_text(payload).split("\n"):
                        if line.strip() in hset:
                            cur = line.strip()
                yield tag, payload, cur

    # ------------------------------------------------ 텍스트
    def text(self):
        out = []
        for entry in self._body_entries():
            for tag, payload in self.records(self._raw(entry)):
                if tag == TAG_PARA_TEXT:
                    out.append(decode_para_text(payload))
        return "\n".join(out)

    def tag_counts(self):
        from collections import Counter
        c = Counter()
        for entry in self._body_entries():
            for tag, _ in self.records(self._raw(entry)):
                c[tag] += 1
        return c

    # ------------------------------------------------ 그림
    def bindata_ids(self):
        """{id: 스트림이름}. 번호는 16진수다 — BIN003C 는 60번."""
        out = {}
        for e in self.ole.listdir():
            if e and e[0] == "BinData":
                out[int(e[1][3:7], 16)] = e[1]
        return out

    def find_picture_id_offset(self, verbose=False):
        """그림 레코드에서 BinData id가 어느 오프셋에 있는지 «파일로» 찾는다.

        스펙을 믿지 말고 여기서 확인하라. 유효비율(=BinData에 실재하는 id 비율)이
        가장 높고 값이 다양한 오프셋을 고른다. 실측된 값은 71이었다.
        """
        valid = set(self.bindata_ids())
        pics = [p for tag, p, _ in self.walk() if tag == TAG_PICTURE]
        if not pics or not valid:
            return None
        L = min(len(p) for p in pics)
        best = []
        for off in range(L - 1):
            v = [struct.unpack_from("<H", p, off)[0] for p in pics]
            best.append((sum(1 for x in v if x in valid) / len(v), len(set(v)), off))
        best.sort(reverse=True)
        if verbose:
            for r, d, o in best[:5]:
                print(f"   유효 {r:6.1%} · {d:4d}종 · offset {o}")
        ratio, _, off = best[0]
        return off if ratio > 0.95 else None

    def pictures(self, headers=None, offset=None):
        """[(섹션, BinData id), ...] 를 문서 순서대로.

        같은 그림을 두 번 넣으면 두 번 나온다 — «배치»를 센다.
        """
        off = offset if offset is not None else self.find_picture_id_offset()
        if off is None:
            return []
        out = []
        for tag, payload, sec in self.walk(headers=headers):
            if tag == TAG_PICTURE and len(payload) >= off + 2:
                out.append((sec, struct.unpack_from("<H", payload, off)[0]))
        return out

    def read_image(self, bin_id):
        """(bytes, 확장자). 본문이 압축이면 BinData도 압축되어 있다."""
        name = self.bindata_ids().get(bin_id)
        if not name:
            return None, None
        raw = self.ole.openstream(["BinData", name]).read()
        if self.compressed:
            try:
                raw = zlib.decompress(raw, -15)
            except zlib.error:
                pass
        return raw, name.rsplit(".", 1)[-1].lower()

    def save_image(self, bin_id, path, max_edge=1600, photo_colors=8000,
                   jpeg_quality=88, min_pixels=1600):
        """BMP 원본을 적당한 크기·형식으로 저장. 실제 저장 경로를 돌려준다.

        화면 캡처는 PNG, 사진은 JPEG가 훨씬 작다. 원본 그대로 두면
        100장에 수백 MB가 된다.
        """
        from PIL import Image
        raw, _ = self.read_image(bin_id)
        if raw is None:
            return None
        try:
            im = Image.open(io.BytesIO(raw))
            im.load()
        except Exception:
            return None
        if im.width * im.height < min_pixels:      # 아이콘·구분선
            return None
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        if max_edge and max(im.size) > max_edge:
            im.thumbnail((max_edge, max_edge), Image.LANCZOS)
        photo = im.convert("RGB").getcolors(maxcolors=photo_colors) is None
        path = str(path)
        if photo:
            path = re.sub(r"\.\w+$", "", path) + ".jpg"
            im.convert("RGB").save(path, "JPEG", quality=jpeg_quality, optimize=True)
        else:
            path = re.sub(r"\.\w+$", "", path) + ".png"
            im.save(path, "PNG", optimize=True)
        return path
