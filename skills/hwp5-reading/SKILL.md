---
name: hwp5-reading
description: >-
  Read legacy .hwp (HWP 5.0, OLE binary) files directly with Python + olefile —
  text, embedded images, tables of contents, and document structure — without
  한글(Hancom Office), without COM automation, and without converting to .hwpx
  first. Use this whenever a task hands you a `.hwp` file (signature D0CF11E0):
  extracting body text, pulling out the pictures that are baked into the
  document (족보/기출 캡처, 스캔 페이지, 사진), counting or locating figures,
  splitting a long document into sections, or auditing what is actually inside
  a 한글 file you cannot open. Also trigger when someone says a .hwp is "too big"
  (100MB+), when 한글 COM automation is unavailable or blocked, or when the
  hwpx-editing skill has told the user to convert a .hwp and they cannot.
  Read-only — this skill does not edit or write .hwp files.
license: MIT
---

# Reading legacy .hwp (HWP 5.0)

`.hwp` is an **OLE compound document**, not a zip. `hwpx-editing` handles `.hwpx`
(zip + XML) and correctly refuses `.hwp`. This skill covers the other half:
**getting data out of a `.hwp` with nothing but `olefile` + `zlib` + `PIL`.**

It is **read-only.** To *edit* a 한글 file, convert to `.hwpx` in 한글 and use
`hwpx-editing`. But you do not need 한글 to *read* one.

> **Why this matters:** converting via 한글 COM is slow on large files, pops
> license/permission dialogs, and is unavailable headless. Direct reading takes
> seconds — 100 MB × 3 files in a few seconds, measured.

---

## Start here

```bash
python scripts/hwp5_inspect.py FILE.hwp          # 무엇이 들어 있나
python scripts/hwp5_text.py   FILE.hwp -o out.txt
python scripts/hwp5_images.py FILE.hwp -o outdir/
```

`scripts/hwp5lib.py` is the library the three CLIs share. Import it when you
need something they don't cover — section-aware extraction, custom record
walking, per-figure attribution.

**Got the file via `WebFetch` instead of a local path?** A government/institutional
site serving a `.hwp` will make `WebFetch` return something like "severely
damaged" or raw binary noise, and it saves the raw bytes to a `tool-results/...bin`
path regardless. Don't retry the fetch — check that saved file's first bytes for
the `D0CF11E0` OLE signature (`xxd file.bin | head -1`), and if it matches, run
`hwp5_text.py`/`hwp5_inspect.py` **directly on that `.bin` path** (no rename
needed — the scripts don't care about the extension). This resolved a real case
where a 보건복지부 고시 PDF-looking download was actually a `.hwp` and WebFetch's
text extraction was silently garbling a government fee-schedule notice that
turned out to directly confirm/refute a claim under review.

---

## The format, only as much as you need

```
FILE.hwp  (OLE compound document)
├── FileHeader            byte 36, bit 0 = «본문이 zlib 압축되어 있다»
├── BodyText/Section0..N  레코드 스트림. 압축이면 zlib.decompress(raw, -15)
├── BinData/BIN####.ext   그림 원본. **#### 는 16진수다** (BIN003C = 60)
├── DocInfo               서식·글꼴 정의
└── PrvText / PrvImage    미리보기
```

**Record header is 4 bytes:** `tag = bits 0-9`, `level = 10-19`, `size = 20-31`.
If `size == 0xFFF` the real size is the **next 4 bytes**. Miss that and the whole
stream desynchronizes.

| tag | 이름 | 쓰임 |
|---:|---|---|
| 67 | `HWPTAG_PARA_TEXT` | 본문 글자 (UTF-16LE) |
| 85 | `HWPTAG_SHAPE_COMPONENT_PICTURE` | 그림 배치. BinData id를 담고 있다 |
| 76 | `HWPTAG_SHAPE_COMPONENT` | 그림·도형 공통 속성 |
| 66/68/69 | PARA_HEADER / CHAR_SHAPE / LINE_SEG | 문단 골격 |

---

## Trap 1 — 제어문자 폭이 세 종류다 (텍스트가 깨지는 유일한 원인)

문단 텍스트는 UTF-16LE인데 중간에 제어문자가 섞인다. **폭이 다르고, 하나라도
틀리면 이후 스트림이 통째로 밀려** 표 사이사이에 `ϨĀ` 같은 글자가 박힌다.

| 종류 | 코드 | 폭 |
|---|---|---|
| 확장(extended) | 1,2,3,11,12,14,15,16,17,18,21,22,23 | **16바이트** |
| 인라인(inline) | 4,5,6,7,8,**9(탭)**,19,20 | **16바이트** |
| 문자(char) | 0,10,13,24~31 | 2바이트 |

**탭(9)이 인라인이라 16바이트다.** 2바이트로 읽으면 표가 있는 문서가 전부 깨진다.
이 한 줄 때문에 첫 시도가 실패했다.

---

## Trap 2 — BinData 번호는 16진수다

`BIN0001.bmp` 는 1번이지만 `BIN003C.bmp` 는 **60번**이다. `int(name[3:7])` 로
읽으면 `ValueError: invalid literal for int() with base 10: '003C'` 가 난다.
`int(name[3:7], 16)` 이 맞다.

---

## Trap 3 — 그림 id의 위치는 «찾아서» 확인한다

그림 레코드(tag 85) payload에서 BinData id는 **offset 71의 UINT16**이었다.
스펙 문서를 믿지 말고 **파일로 검증하라** — `hwp5lib.find_picture_id_offset()`
가 전 오프셋을 훑어 «BinData에 실재하는 id 비율»과 «서로 다른 값의 수»로 고른다.

실측 예: 근골격 정리본에서 offset 71이 유효비율 100%, 381종 → BinData 스트림
381개와 정확히 일치, 미사용 0개. 우연일 수 없는 수치라 그때 확정했다.

**그림 «배치 횟수»와 «이미지 파일 수»는 다르다.** 같은 그림을 두 번 넣으면
레코드는 2개, BinData는 1개다 (그 파일: 배치 421 / 파일 381).

---

## Trap 4 — «텍스트가 비었다»면 표 때문이 아니라 **크래시**다 (2026-09-09 정정)

⚠⚠ **이 자리에 원래 「표·글상자 안의 글자는 안 나온다」가 적혀 있었는데, 실측으로 틀렸다.**
원광대 초빙공고 .hwp 에서 `hwp5_text.py` 는 표 셈 내용을 **정상으로** 낙람한다
(「초빙분야」표의 「예방의학」 행과 「▸예방의학 또는 직업환경의학전문의우대」 필수자격 셈까지).

**진짜 원인은 이것이다:**

```
UnicodeEncodeError: 'utf-8' codec can't encode characters ...: surrogates not allowed
```

HWP 는 BMP 밖 문자를 UTF-16 서로게이트 **쌍**(2 유닛)으로 저장한다.
`chr(code)` 로 유닛을 하나씩 문자로 바꾸면 쌍이 깨져 lone surrogate 가 남고,
출력하는 순간 **문서 전체가** 죽는다. → 사람 눈에는 «아무것도 안 나왔다»로 보이고,
마침 그 문서가 표 문서면 **「표라서 안 나온다」로 오진하기가 쉬워진다.**

✅ **`hwp5lib.decode_para_text()` 가 이제 코드 유닛을 모아 UTF-16LE 로 한 번에
디코드한다** (2026-09-09 수정). CLI 세 개도 `errors="replace"` 를 붙였다.

⭐⭐ **교훈: 추출 결과가 비었으면 새 파서를 짜기 전에 traceback 을 읽어라.**
2026-09-09 에 나는 이 예외를 안 보고 «표 전용 우회 파서»를 새로 짠다.
원인은 한 줄이었고, 그 우회 파서는 세션과 함께 사라졌다.

⚠ **단, «끊김» 자체는 여전히 생길 수 있다.** 글상자·개체 안의 일부 텍스트는
다른 레코드에 들어 있을 수 있다. `looks_truncated()` 로 **의심 플래그를 세워 개수를
보고하라** — 감추지 말것. 조사(을·를·이·가·은·는·에·의·로)로 끝나거나
영문/숫자로 끝나면 끝김을 의심한다.


## Trap 5 — 파일명이 NFD일 수 있다

Google Drive·macOS를 거친 한글 파일명은 **NFD 정규화** 상태로 온다.
`open(r"D:\...\근골격.hwp")` 가 `FileNotFoundError` 를 낸다. 파일이 눈에 보이는데도.

```python
import os, unicodedata
p = next(os.path.join(d, n) for n in os.listdir(d) if "근골격" in unicodedata.normalize("NFC", n))
```

**리터럴 경로로 열거나 지우지 말 것.** 삭제도 조용히 실패한다.

---

## 섹션(강의·장)별로 나누기

정리본·교재는 «제목 → 내용 → 제목» 구조다. 본문을 순서대로 걸으며
`PARA_TEXT`가 알려진 제목과 일치하면 현재 섹션을 갈아끼우고, 그 사이의
`PICTURE` 레코드를 그 섹션에 귀속시키면 **그림이 어느 장의 것인지** 붙는다.

```python
from hwp5lib import HWP5
doc = HWP5("정리본.hwp")
for kind, payload, section in doc.walk(headers=known_titles):
    ...
```

`scripts/hwp5_images.py --headers headers.txt` 가 이 방식으로 폴더를 나눈다.

---

## 이미지 저장 — 원본 그대로 두지 마라

BinData는 대개 **BMP**다. 손대지 않으면 100장에 수십~수백 MB가 된다.
정리본에는 화면 캡처와 **핸드폰으로 찍은 사진**(4032×3024)이 섞여 있다.

- 긴 변 **1600px**로 제한 — 글자는 그대로 읽힌다
- 색이 **8,000종 초과** = 사진 → **JPEG q88**
- 그 이하 = 화면 캡처 → **PNG optimize**

실측: 836장 244 MB → **67 MB**, 문항 글자 판독에 지장 없음.

---

## 무엇을 못 하나

- **쓰기·편집** — 이 스킬은 읽기 전용이다. 편집은 `.hwpx` 변환 후 `hwpx-editing`.
- **표 구조** — 셀 **내용은 나온다**(Trap 4 정정). 다만 셀 병합·행열 «관계»는 복원하지 않는다 — 순서대로 나열될 뿐이라 어느 열인지는 사람이 읽어야 한다.
- **수식·차트** — 별도 레코드다. 다루지 않는다.
- **스캔 문서** — 글자 레이어가 없으면 당연히 아무것도 안 나온다. 이미지로 뽑아 판독하라.
- **글자 색·형광펜** — 텍스트만 나온다. **정답을 빨간 글씨나 형광펜으로 표시한 답안지**는 선택지가 전부 같은 글자로
  나와 어느 것이 정답인지 사라진다(2026-10-08 기말 답안 EtD 정답, 2026-08-03 형광펜 정답). 답안지·채점 키라면
  `agent/tools/hwp_render.py` 로 PDF 렌더해서 «눈으로» 읽는다.
