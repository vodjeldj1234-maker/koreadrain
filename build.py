# -*- coding: utf-8 -*-
"""
koreadrain.kr 정적 사이트 빌더
사용법: 이 폴더에서  python build.py   →  dist/ 폴더 생성 → Netlify 에 드래그&드롭

지역 격리 원칙:
  어떤 페이지에서도 다른 지역 이름이 고객 눈에 보이지 않는다.
  지역명은 JSON-LD(검색엔진용)와 해당 지역 페이지 본문에만 존재한다.

서비스 격리 원칙:
  우수관 페이지와 트렌치 페이지는 서로를 노출하지 않는다.
  서비스 간 링크도, 타 서비스 문구도 넣지 않는다. 각 서비스는 독립 사이트처럼 동작한다.
"""
import os, sys, shutil, html
from data import SITE, REGIONS, SERVICES
import lexan                     # 렉산 · 캐노피(/lexan/) — SERVICES 에 네 서비스를 보탠다 (40째방). data.py 32째방 블록과 따로 둔다
from style import CSS
import info                      # 정보글(/info/) 빌더 — 2026-09-16 워드프레스 방에서 이관
import cases                     # 시공 사례(/trench/case/) 빌더 — 2026-09-17 31째방
import cities                    # 도시별 페이지 · 종목 메뉴 — 2026-10-15 48째방 (팔도처럼 개조 · 서비스 격리 해제)
import bld                       # 건물·현장 유형별 페이지 — 2026-10-16 48째방 (실제 사례가 있는 유형만)
import contact                   # 견적 문의 페이지 /contact.html — 2026-10-17 49째방 (팔도의 문의 접수 페이지 자리)
import area as area_pages        # 도시 안내 /area/{도시}.html 98장 + 출장 지역 목록 — 2026-10-17 49째방
import place                     # 장소별 안내 /place/ 30장 + 종목×장소 페이지 글 — 2026-10-17 49째방
import home                      # 메인 / — 회사 소개 (51째방 · 우수관은 /usugwan/ 으로 옮김)

def is_city(region):
    return bool(region) and region.get("kind") == "city"

def is_bld(region):
    return bool(region) and region.get("kind") == "bld"

DIST = "dist"
IMG  = "img"

# ─────────────────────────────────────────────────────────── 사진 헬퍼
def pick(basename, slug=None):
    """지역 전용 사진이 있으면 그걸, 없으면 공통 사진을 쓴다."""
    if slug:
        cand = "%s-%s.jpg" % (basename, slug)
        if os.path.exists(os.path.join(IMG, cand)):
            return "/img/" + cand
    common = basename + ".jpg"
    if os.path.exists(os.path.join(IMG, common)):
        return "/img/" + common
    return None

def rimg(svc, region, name):
    """지역 페이지 사진을 직접 지정한 경우 그 경로 (32째방, 2026-09-18).
    svc["rimg"][slug] = {"hero": "/img/..", 1: "/img/..", ..., 6: "/img/.."}
    같은 현장 사진을 다른 서비스 지역 페이지에 다시 쓸 때 파일을 복사하지 않고 경로만 가리킨다."""
    if not region:
        return None
    return (svc.get("rimg", {}).get(region["slug"]) or {}).get(name)

_SIZE = {}
def imgsize(src):
    """/img/xx.jpg → (width, height). JPEG SOF 마커를 직접 읽는다 (Pillow 불필요).
    2026-09-15 (29째방) — 검색 썸네일 조건. 크롤러가 미리 크기를 알아야 썸네일 후보가 된다."""
    if src in _SIZE:
        return _SIZE[src]
    wh = None
    # /img/info/xx.jpg 처럼 하위 폴더가 있는 경로도 찾는다 (31째방 — 정보글 사진)
    path = src.lstrip("/").replace("/", os.sep)
    if not os.path.exists(path):
        path = os.path.join(IMG, os.path.basename(src))
    try:
        with open(path, "rb") as f:
            b = f.read()
        i = 2
        while i < len(b) - 9:
            if b[i] != 0xFF:
                i += 1; continue
            m = b[i + 1]
            if m in (0xC0, 0xC1, 0xC2):          # SOF0/1/2
                h = int.from_bytes(b[i + 5:i + 7], "big")
                w = int.from_bytes(b[i + 7:i + 9], "big")
                wh = (w, h); break
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2; continue
            i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    except OSError:
        pass
    _SIZE[src] = wh
    return wh

def imgtag(src, alt, cls="ph", lazy=True):
    if not src:
        return '<div class="%s" aria-hidden="true"></div>' % cls
    # 첫 화면(히어로) 사진만 즉시 로딩, 나머지는 스크롤해서 보일 때 로딩한다.
    # → 방문자 대부분이 아래까지 안 내려가므로 Netlify 대역폭(크레딧)이 크게 절약된다.
    extra = ' loading="lazy" decoding="async"' if lazy else ' fetchpriority="high" decoding="async"'
    wh = imgsize(src)
    size = (' width="%d" height="%d"' % wh) if wh else ""
    img = '<img class="%s" src="%s" alt="%s"%s%s>' % (cls, src, html.escape(alt), size, extra)
    # 작은 WebP 가 있으면 <picture> 로 먼저 내보낸다 (34째방 — 사진 용량). jpg 는 그대로 남아 옛 브라우저·og:image 가 쓴다.
    #   xx-640.webp 는 전부, xx-1080.webp 는 히어로·정보글 사진만 있다. 변환은 로컬 webp34.py (Actions 에는 Pillow 가 없다).
    #   picture{display:contents} 라서 배치는 그대로다.
    base = src.lstrip("/")[:-4]
    if src.endswith(".jpg") and os.path.exists((base + "-640.webp").replace("/", os.sep)):
        if os.path.exists((base + "-1080.webp").replace("/", os.sep)):
            ss = '/%s-640.webp 640w, /%s-1080.webp 1080w" sizes="100vw' % (base, base)
        else:
            ss = '/%s-640.webp' % base
        return '<picture><source type="image/webp" srcset="%s">%s</picture>' % (ss, img)
    return img

# ── 연락 요소 (2026-09-05 추가)
#   ⚠ 전화 링크 하나뿐이면 PC 로 보는 손님은 연락할 방법이 없다. 문자·번호복사를 같이 낸다.
def trust_items(region=None):
    """첫 화면 신뢰 3줄. 3번째는 그 페이지에 맞는 출장 범위."""
    where = ("%s 전 지역 출장" % region["name"]) if is_city(region) \
            else ("%s 인근까지 출장" % region["name"]) if region and not is_bld(region) \
            else "서울 · 인천 · 경기 전역, 충청 전 시군 출장"
    return list(SITE["trust"]) + [where]

def trust(region=None):
    return '<div class="trust">%s</div>' % "".join(
        '<div><i>✓</i><span>%s</span></div>' % html.escape(t) for t in trust_items(region))

def kakao_btn(cls="btn kakao"):
    """카카오톡 상담 (48째방) — SITE["kakao"] 에 채널 채팅 주소(https://pf.kakao.com/_xxxx/chat)를 넣으면 전 페이지에 붙는다. 비어 있으면 안 그린다."""
    k = SITE.get("kakao")
    return ('<a class="%s" href="%s" target="_blank" rel="noopener">💛 카카오톡 상담</a>' % (cls, k)) if k else ""

# 53째방(11/22) — 조수가 쓴 지역·종목별 추가 글. extra/*.json = {"/경로": {"story": [제목, [문단…]], "faq": [[질문, 답]…]}}
#   지역마다 다른 사실(행정구역·공식 자료)로 채워 같은 틀 페이지를 벗어난다. 주인님 「빼지 말고 채워」.
def _load_extra():
    import json, glob
    d = {}
    for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra", "*.json"))):
        d.update(json.load(open(f, encoding="utf-8")))
    return d
EXTRA = _load_extra()

def ctabtns():
    """전화 + 문자 두 버튼 (+ 카카오톡). sms: 는 본문 없이 번호만 넣어야 안드로이드·아이폰 둘 다 열린다."""
    return ('<div class="btns">'
            '<a class="btn call" href="tel:%s">📞 전화 걸기</a>'
            '<a class="btn sms" href="sms:%s">💬 사진 문자 보내기</a>%s</div>'
            '<p class="smsnote">현장 작업 중엔 전화를 못 받을 때가 있습니다. 사진과 지역을 문자로 주시면 확인 후 순서대로 연락드립니다.</p>'
            % (SITE["phone_raw"], SITE["phone_raw"], kakao_btn()))

# ─────────────────────────────────────────────────────────── 페이지 조각
def head(title, desc, canonical, jsonld, is_index, og_img=None):
    verify = ""
    if is_index:
        verify = ('<meta name="naver-site-verification" content="%s">\n'
                  '<meta name="google-site-verification" content="%s">\n'
                  % (SITE["naver_verify"], SITE["google_verify"]))
    og = ""
    if og_img:
        abs_img = SITE["domain"] + og_img
        wh = imgsize(og_img)
        ogwh = ('<meta property="og:image:width" content="%d">\n'
                '<meta property="og:image:height" content="%d">\n' % wh) if wh else ""
        og = ('<meta property="og:image" content="%s">\n' % abs_img + ogwh +
              '<meta name="twitter:card" content="summary_large_image">\n'
              '<meta name="twitter:image" content="%s">\n' % abs_img)
    return """<!DOCTYPE html><html lang="ko"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
%s<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
%s<meta property="og:type" content="website">
<meta property="og:title" content="%s">
<meta property="og:description" content="%s">
<meta property="og:url" content="%s">
<meta property="og:site_name" content="%s">
%s<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;700;900&family=IBM+Plex+Mono:wght@600&display=swap" rel="stylesheet">
<style>%s</style>
<script type="application/ld+json">%s</script>
</head><body>
""" % (ga4_head(), html.escape(title), html.escape(desc), canonical, verify,
       html.escape(title), html.escape(desc), canonical, SITE["name"], og, CSS, jsonld)

# ── 내부 링크 (2026-09-05 추가, 27째방)
#   "서비스 격리" 는 서비스끼리의 얘기다. 같은 서비스 안에서는 이어도 된다.
#   - 우수관: 지역 페이지 → 메인 "/" 만. 지역끼리는 잇지 않는다 (지역 격리).
#             메인 → 지역도 잇지 않는다 (메인에 타 지역명 노출 금지).
#   - 트렌치: /trench/ ↔ musoeum·gongsa·parking 서로.
#   - 보도블록·카스토퍼: 혼자인 페이지라 링크 없음.
#   ⚠ 서비스 간 링크는 여전히 절대 금지.
def home_of(svc, region=None):
    """이 페이지의 '첫 페이지' 서비스. 자기 자신이 첫 페이지면 None."""
    if region:
        return svc
    return svc.get("parent")

def crumb(svc, region=None):
    home = home_of(svc, region)
    if not home:
        return ""
    here = region["name"] if region else svc["label"]
    return ('<div class="crumb"><div class="wrap"><a href="%s">%s</a><span>&rsaquo;</span>%s</div></div>\n'
            % (url_of(home), home["home_label"], here))

def _link(svc):
    return '<a href="%s">%s<i>&rsaquo;</i></a>' % (url_of(svc), svc["label"])

def navlinks(svc, region=None):
    home = home_of(svc, region)
    kids = svc.get("children")
    if is_city(region):
        return cities.city_nav(sys.modules[__name__], svc, region)
    if is_bld(region):
        return bld.links(sys.modules[__name__], svc, current=region, title="다른 현장별 안내")
    if region:
        # 지역 페이지 — 우수관 첫 페이지 하나만
        return ('<section class="nav"><div class="wrap">\n'
                '  <h2>%s</h2>\n'
                '  <div class="links"><a href="%s">%s<i>&rsaquo;</i></a></div>\n'
                '</div></section>\n' % (svc.get("nav_r_title", "우수관 교체 안내 전체 보기"),
                                        url_of(home), home["home_label"]))
    if kids:
        # 첫 페이지 — 하위 페이지 목록
        return ('<section class="nav"><div class="wrap">\n'
                '  <h2>%s 자세히 보기</h2><p>상황별 안내 페이지로 이동합니다.</p>\n'
                '  <div class="links">%s</div>\n'
                '</div></section>\n' % (svc["nav_title"], "".join(_link(k) for k in kids)))
    if home:
        # 하위 페이지 — 형제 + 첫 페이지 (지금 페이지는 검게)
        rows = ""
        for k in home["children"]:
            if k is svc:
                rows += '<a class="me" aria-current="page">%s<i>지금 보는 페이지</i></a>' % k["label"]
            else:
                rows += _link(k)
        rows += '<a href="%s">%s<i>&rsaquo;</i></a>' % (url_of(home), home["home_label"])
        return ('<section class="nav"><div class="wrap">\n'
                '  <h2>다른 %s 안내</h2>\n'
                '  <div class="links">%s</div>\n'
                '</div></section>\n' % (home["nav_title"], rows))
    return ""

LOGO_IMG = '<img src="/img/logo-fo-w.png" alt="" width="43" height="32">'   # 51째방 — 명함의 「FO 포스원」 로고(흰색)

def header(svc=None, region=None, is_home=False):
    # 51째방(11/1) — / 가 회사 소개가 됐다 → 로고는 어느 페이지에서나 / 로 간다 (메인에서는 링크 없음)
    if is_home:
        logo = '<div class="logo">%s<span>%s</span></div>' % (LOGO_IMG, SITE["name"])
    else:
        logo = '<a class="logo" href="/">%s<span>%s</span></a>' % (LOGO_IMG, SITE["name"])
    h = """<header><div class="wrap">%s<a class="hcall" href="tel:%s">%s</a></div></header>
""" % (logo, SITE["phone_raw"], SITE["phone"])
    # ★ 48째방(2026-10-15) 서비스 격리 해제 — 주인님 「팔도처럼 개조해 · 1. 이어」.
    #   헤더 아래 종목 메뉴로 종목 첫 페이지끼리 잇는다. (지역 격리는 그대로 — 메뉴에는 지역 이름이 없다)
    return h + cities.menu(sys.modules[__name__], svc, home=is_home) + (crumb(svc, region) if svc else "")

# 52째방(11/11) — 종목 첫 화면 사진. 주인님 「메인사진 문구랑 사진을 각 시공관련사진으로만 바꿔주면」
#   예전 공통 첫 사진(hero-{key}.jpg)은 작업 중간에 찍은 것이라 볼품없다 → 사례의 완료 컷으로 바꾼다.
#   종목 첫 페이지와, 지금 공통 사진을 쓰던 권역 페이지에 쓴다. 권역 전용 사진이 있는 권역(32째방 「공통사진」 규칙)은 그대로.
#   alt 는 사진에 실제로 찍힌 것만 — 지역 이름을 넣지 않는다(그 지역에서 찍은 사진이 아니다).
HERO_PICK = {
    "usugwan":      ("/img/case/six-storey-stainless-pipes-double-wall-08.jpg", "6층 건물 외벽에 새로 낸 스테인리스 우수관"),
    "trench":       ("/img/case/sidewalk-gutter-rebuild-06.jpg", "측벽을 다시 쌓고 그레이팅을 얹은 인도 옆 측구"),
    "musoeum":      ("/img/case/outdoor-stone-noiseless-05.jpg", "석재 바닥 사이에 새로 깐 무소음 트렌치 덮개"),
    "gongsa":       ("/img/case/shop-tile-floor-trench-14.jpg", "매장 타일 바닥에 벽 따라 새로 낸 실내 트렌치"),
    "parking":      ("/img/case/parking-entrance-grating-repair-07.jpg", "주차장 진입로 배수로에 새로 얹은 그레이팅"),
    "block":        ("/img/case/tree-walk-curb-block-fix-05.jpg", "나무 둘레 경계석과 보도블록을 다시 맞춘 인도"),
    "carstop":      ("/img/case/wide-outdoor-lot-carstop-10.jpg", "야외 주차장에 줄지어 설치한 카스토퍼"),
    "aircon":       ("/img/aircon-5-gimpo-bucheon.jpg", "새 보온재로 감싸 벽으로 들어가는 에어컨 배관"),
    "lexan":        ("/img/case/house-deck-canopy-lexan-roof-06.jpg", "주택 데크 위 복층렉산 캐노피"),
    "lexan-bosu":   ("/img/case/apt-bike-shelter-lexan-partial-replace-06.jpg", "구멍 난 한 칸만 새 복층렉산으로 바꾼 지붕"),
    "lexan-gyoche": ("/img/case/apt-walkway-canopy-lexan-full-replace-11.jpg", "렉산 지붕을 전부 새 판으로 바꾼 통로 캐노피"),
    "lexan-canopy": ("/img/case/house-eaves-bracket-canopy-install-05.jpg", "주택 처마 아래에 단 브라켓 캐노피"),
}

def hero_photo(svc, region=None):
    """첫 화면 사진과 alt. 화면 · og:image · 구조화 데이터가 모두 이걸 쓴다 (52째방)."""
    import hero_fix                          # 52째방 — 작업 중간 사진을 쓰던 지역·유형 페이지 53장의 바꿈표
    if region and "%s/%s" % (svc["key"], region["slug"]) in hero_fix.FIX:
        return hero_fix.FIX["%s/%s" % (svc["key"], region["slug"])] or HERO_PICK[svc["key"]]
    if is_bld(region):                       # 건물 유형 페이지 — 그 유형 실제 사례의 대표 사진, alt 는 사례 제목
        if region["hero_src"] == "/img/hero-%s.jpg" % svc["key"] and svc["key"] in HERO_PICK:
            return HERO_PICK[svc["key"]]     # 사례 사진이 없어 공통 사진을 쓰던 유형 페이지 → 고른 완료 컷
        return region["hero_src"], region["hero_alt"]
    slug = region["slug"] if region else None
    own = rimg(svc, region, "hero") or (pick("hero-" + svc["key"], slug) if region else None)
    if own and own != "/img/hero-%s.jpg" % svc["key"]:      # 권역 전용 사진 — 예전 그대로
        top = (region["name"] + " ") if region else ""
        # 도시 페이지는 종목 공통 사진이다 → alt 에 도시 이름을 넣지 않는다 (그 도시에서 찍은 사진이 아니다 · 48째방)
        return own, "%s%s 시공 현장" % ("" if is_city(region) else top, svc["label"])
    if svc["key"] in HERO_PICK:
        return HERO_PICK[svc["key"]]
    return pick("hero-" + svc["key"], slug), "%s 시공 현장" % svc["label"]

def hero(svc, region=None):
    # 52째방 — 메인(/) 첫 화면과 같은 틀: 흰 바탕 · 로고 · 문구 · 오른쪽 사진 + 아래 3칸. 문구와 사진만 종목 것.
    src, alt = hero_photo(svc, region)
    top  = (region["name"] + " ") if region else ""
    lis  = "".join("<li>%s</li>" % html.escape(t) for t in trust_items(region))   # 신뢰 3줄(마지막 = 이 페이지 출장 범위)
    tri  = "".join('<div><b>%s</b><span>%s</span></div>' % (a, b) for a, b in svc["tri"])
    # 큰 로고는 머리글에 이미 있어 종목 페이지엔 안 넣는다 · 전화 걸기 · 사진 문자 버튼은 꼭 (주인님 「당연히 있어야지」)
    return """<div class="hm sv"><div class="wrap"><div class="tx">
<h1><span>%s%s</span>%s %s</h1><div class="sl">%s</div>
<ul>%s</ul>
<a class="tel" href="tel:%s">%s</a>
%s</div>
<div class="pic">%s</div>
</div></div>
<div class="hm-trust"><div class="wrap">%s</div></div>
""" % (top, svc["h1_top"], svc["h1_bottom"], svc["h1_tail"], svc["sub"], lis,
       SITE["phone_raw"], SITE["phone"], ctabtns(), imgtag(src, alt, cls="hp", lazy=False), tri)

def gal_alt(svc, slug, i, default):
    """갤러리 i번째 사진의 alt. svc["alt"][slug or ""] 에 검색어 문구가 있으면 그걸, 없으면 캡션 title (2026-09-15, 30째방)."""
    lst = svc.get("alt", {}).get(slug or "", [])
    return lst[i - 1] if i <= len(lst) and lst[i - 1] else default

def gallery(svc, region=None):
    slug = region["slug"] if region else None
    # ⚠ 사진과 문구를 반드시 같이 본다.
    #   지역 페이지는 지역 사진(usugwan-N-{slug}.jpg)을 쓰므로
    #   문구도 그 지역 전용 문구(gallery_by_region)를 써야 어긋나지 않는다.
    rows = svc["gallery"]
    if slug:
        rows = svc.get("gallery_by_region", {}).get(slug, rows)
    items = []
    if is_bld(region):                       # 건물 유형 페이지 — 사례 3곳의 시공 전 · 완료 사진 (캡션은 사례 데이터 그대로)
        for src, lb, title, desc in region["gal"]:
            items.append('<div class="item">%s<span class="lb">%s</span><div class="cp">%s<span>%s</span></div></div>'
                         % (imgtag(src, title), html.escape(lb), html.escape(title), html.escape(desc)))
        return """<section><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>%s</h2>
  <p>%s</p></div>
  <div class="gal">%s</div>
  <div class="more"><a href="sms:%s">현장 사진을 문자로 보내주시면 확인 후 순서대로 견적 드립니다</a></div>
</div></section>
""" % (region.get("gal_h2") or (html.escape(region["name"]) + " <em>현장 사진</em>입니다"),
       region.get("gal_p") or ("실제로 공사한 %s 현장의 시공 전과 마친 뒤입니다." % html.escape(region["name"])),
       "".join(items), SITE["phone_raw"])
    for i, row in enumerate(rows, start=1):
        lb, title, desc = row[0], row[1], row[2]
        loc = row[3] if len(row) > 3 and not region else None   # 촬영지역 — 지역 페이지에선 안 보인다 (지역 격리)
        src = rimg(svc, region, i) or pick("%s-%d" % (svc["key"], i), slug)
        loctag = ('<span class="loc">%s</span>' % html.escape(loc)) if loc else ""
        items.append(
            '<div class="item">%s<span class="lb">%s</span>'
            '<div class="cp">%s%s<span>%s</span></div></div>'
            % (imgtag(src, gal_alt(svc, slug, i, (loc + " " + title) if loc else title)), lb, title, loctag, desc))
    # 서비스가 자기 문구를 갖고 있으면 그걸 쓴다 (없으면 기본 문구)
    if svc.get("gal_h2"):
        h2, p = svc["gal_h2"], svc["gal_p"]
        if region:   # 공통 문구에 다른 지역명이 있으므로 지역 페이지는 따로 (그 지역 사진이면 그 지역 문구)
            p = region.get("gal_p") or svc.get("gal_p_r", p)
            h2 = svc.get("gal_h2_r", h2)   # 지역 페이지 사진이 첫 페이지와 다른 구성일 때 (32째방)
    else:
        where = (region["name"] + " ") if region else ""
        h2 = "다녀온 현장 <em>%d곳</em>에서 고른 사진입니다" % SITE["sites_done"]
        p = "업체 고르실 때 결국 사진 보시잖아요. %s저희가 시공한 현장 그대로 올렸습니다." % where
        if region and region.get("gal_p"):   # 사진이 다른 지역 현장이면 "○○ 저희가 시공한" 이라고 쓰지 않는다 (31째방)
            p = region["gal_p"]
    return """<section><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>%s</h2>
  <p>%s</p></div>
  <div class="gal">%s</div>
  <div class="more"><a href="sms:%s">현장 사진을 문자로 보내주시면 확인 후 순서대로 견적 드립니다</a></div>
</div></section>
""" % (h2, p, "".join(items), SITE["phone_raw"])


def area(svc, region=None):
    """출장 지역 섹션.
    - 지역 페이지: region 자체에 "area" 가 있으면 그 권역만 보여준다 (지역 격리 유지)
    - 메인/서비스 페이지: svc["area"] 를 쓴다 (트렌치처럼 격리 안 쓰는 서비스)
    """
    a = region.get("area") if region is not None else svc.get("area")
    if not a:
        return ""
    rows = "".join('<div class="ar"><b>%s</b><span>%s</span></div>' % (t, v)
                   for t, v in a["groups"])
    return """<section class="area"><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>%s</h2>
  <p>%s</p></div>
  <div class="arlist">%s</div>
  <p class="artail">%s</p>
</div></section>
""" % (a["h2"], a["sub"], rows, a["tail"])

def focus(svc, region=None):
    slug = region["slug"] if region else None
    f = svc["focus"]
    shots = "".join(imgtag(pick("%s-%d" % (f["img"], i), slug),
                           "%s %d" % (f["alt"], i)) for i in (1, 2))
    rows = "".join('<div><div class="ck">✓</div><div><b>%s</b><span>%s</span></div></div>' % (a, b)
                   for a, b in f["items"])
    return """<section class="sil"><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>%s</h2>
  <p>%s</p></div>
  <div class="silbig">%s</div>
  <div class="silrow">%s</div>
</div></section>
""" % (f["h2"], f["sub"], shots, rows)

def faq_items(svc, region=None):
    """이 페이지에 나갈 FAQ 목록을 (질문, 답변) 으로 돌려준다.
       지역 격리 — {region} 은 그 페이지 지역명으로만 치환된다."""
    out = []
    more = [tuple(x) for x in EXTRA.get(url_of(svc, region), {}).get("faq", [])]   # 53째방 extra
    extra = list(region.get("faq_r", [])) if is_bld(region) else []   # 49째방 종목×장소 전용 질문
    if is_bld(region):                       # 건물 유형 페이지는 첫 페이지와 같은 질문을 쓴다 (지역 질문 아님)
        region = None
    for scope, q, a in svc.get("faq", []):
        if scope == "region" and region is None:
            continue
        if scope == "main" and region is not None:
            continue
        name = region["name"] if region else ""
        out.append((q.format(region=name), a.format(region=name)))
    # 지역 전용 FAQ (2026-09-05) — 그 지역 페이지에만 붙는다
    if region:
        out += list(region.get("faq_r", []))
    return extra + out + more

def story(svc, region=None):
    """지역 페이지 살붙이기 — REGIONS[i]["story"] 가 있을 때만 그린다 (2026-09-05).
       지역 격리: 이 지역에서 한 일만. 없는 사실은 쓰지 않는다."""
    out = ""
    for st in ((region or {}).get("story"), EXTRA.get(url_of(svc, region), {}).get("story")):   # 53째방 extra 도 같은 모양으로
        if not st:
            continue
        title, paras = st
        body = "".join("<p>%s</p>" % html.escape(p) for p in paras)
        out += """<section class="story"><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>%s</h2></div>
  <div class="stext">%s</div>
</div></section>
""" % (html.escape(title), body)
    return out

def case_cards(svc, region=None):
    """시공 사례 카드 (2026-09-17, 31째방). svc["cases"] 가 있는 서비스의 첫 페이지와 지역 페이지에 붙는다.
       사례에는 지역명이 없으므로 어느 지역 페이지에나 똑같이 보여도 지역 격리가 깨지지 않는다.
       지역마다 앞에 오는 사례만 돌려서 페이지끼리 덜 똑같게 한다."""
    if not svc.get("cases"):
        return ""
    if is_bld(region) and not region["cases"]:   # 49째방 종목×장소(실제 사례 없음) — 그 종목 사례 전체
        return cases.section(sys.modules[__name__], svc["cases"], svc["case_cfg"], 0)
    if is_bld(region):                       # 그 유형 사례만
        return cases.section(sys.modules[__name__], region["cases"], svc["case_cfg"], 0, total=len(svc["cases"]))
    regs = svc.get("region_list") or (REGIONS if svc.get("regions", True) else [])
    offset = region["idx"] if is_city(region) else (regs.index(region) if region in regs else 0)
    return cases.section(sys.modules[__name__], svc["cases"], svc["case_cfg"], offset)

def info_list(svc, region=None):
    """정보글 목록 (32째방, 2026-09-18). svc["info"] = info.SERVICES 의 이름.
    ⚠ 서비스 격리 — 그 서비스 정보글만. 지역 페이지에는 붙이지 않는다 (지역 페이지 링크는 첫 페이지 하나로 둔다)."""
    name = svc.get("info")
    if region or not name:
        return ""
    posts = [p for p in info.load_posts() if p["서비스"] == name]
    if not posts:
        return ""
    rows = "".join('<a href="%s">%s<i>&rsaquo;</i></a>' % (info.url_of(p), html.escape(p["제목"])) for p in posts[:6])
    return ('<section class="nav"><div class="wrap">\n'
            '  <h2>%s</h2><p>현장에서 실제로 겪은 것만 정리했습니다.</p>\n'
            '  <div class="links">%s<a href="%s">정보글 전체 %d편 보기<i>&rsaquo;</i></a></div>\n'
            '</div></section>\n' % (info.SERVICES[name]["list_h1"], rows, info.url_of(svc=name), len(posts)))

def faq(svc, region=None):
    items = faq_items(svc, region)
    if not items:
        return ""
    rows = "".join(
        '<div class="fq"><b><i>Q</i>%s</b><p>%s</p></div>'
        % (html.escape(q), html.escape(a)) for q, a in items)
    return """<section class="faq"><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>자주 묻는 <em>질문</em></h2>
  <p>전화 주시기 전에 궁금하신 것들, 먼저 정리해뒀습니다.</p></div>
  <div class="fqlist">%s</div>
</div></section>
""" % rows

def quote(svc, region=None):
    slug = region["slug"] if region else None
    cells = []
    for i, (t, d) in enumerate(svc["guide"], start=1):
        src = pick("%s-%d" % (svc["guide_img"], i), slug)
        # ⚠ 2026-09-03 수정 — 사진이 없을 때 imgtag 가 빈 회색 박스를 내보내
        #    새 서비스 페이지에 정체불명의 빈 칸이 그대로 배포된 사고가 있었다.
        #    사진이 없으면 이미지 자리를 아예 만들지 않고 글자 카드만 낸다.
        img = imgtag(src, "견적 사진 예시 " + t) if src else ""
        cells.append('<div class="cell">%s<div class="t"><b>%s</b><span>%s</span></div></div>'
                     % (img, t, d))
    return """<section class="q"><div class="wrap">
  <div class="big-t"><div class="hr"></div><h2>견적 문의</h2></div>
  <div class="warn"><b>사진을 꼭 보내주세요</b><span>사진 없이는 정확한 금액을 드릴 수 없습니다. 4장이면 충분합니다.</span></div>
  <div class="qg">%s</div>
  <div class="qcta">
    <span class="n">%s</span>
    %s
    <button class="copy" type="button" data-num="%s">%s<span>PC 에서 쓰는 버튼</span></button>
    <p class="qnote">문자로 사진 4장만 보내주시면 확인 후 금액 회신드립니다.</p>
  </div>
</div></section>
""" % ("".join(cells), SITE["phone"], ctabtns(), SITE["phone"], "번호 복사")

# ── 네이버 검색광고 전환추적 (2026-08-26 자가설치 · 2026-08-28 전환이벤트 추가)
#
#   [1] 공통 스크립트 — 네이버 설치안내메일의 "2. 공통 스크립트" 원문 그대로. 임의로 고치지 말 것.
#   [2] 전환 스크립트 — 전화 링크 클릭을 "신청완료(lead)" 전환으로 보낸다.
#
#   ★ 전환유형을 lead 로 고른 근거 (naver.github.io/conversion-tracking 공식 가이드)
#     - 우리 사이트는 가이드의 "2. 비커머스"(병원·제품소개·창업문의 사이트) 유형이다.
#     - 신청완료의 코드명이 lead 다. 한글명을 넣으면 안 되고 반드시 코드명을 넣어야 한다.
#     - 구매·장바구니·회원가입은 우리 사이트에 존재하지 않으므로 쓰면 안 된다.
#   ★ 구 방식(wcs.cnv 숫자코드)과 신 방식(wcs.trans)을 섞지 말 것.
#     같은 유형이 두 방식으로 들어오면 구 방식 전환이 영구 필터링된다. 우리는 trans 만 쓴다.
#   ★ value(금액)는 lead 에서 선택항목이다. 견적 금액을 모르므로 넣지 않는다.
#   ★ 한 페이지에서 여러 번 눌러도 전환은 1회만 보낸다 (중복 집계 방지).
#   ★ 전화 링크는 헤더 전화번호·갤러리 하단·견적문의 버튼·하단 고정버튼 4곳 모두 잡힌다.
#   ⚠ 인증키는 data.py SITE["naver_wa"] 한 곳에서만 관리한다.
#   ⚠ 설치 후 네이버에 "데이터 검수요청"(전환유형 = 신청 완료)을 해야 수집이 시작된다.
NAVER_WCS = """<script type="text/javascript" src="//wcs.naver.net/wcslog.js"></script>
<script type="text/javascript">
if(!wcs_add) var wcs_add={};
wcs_add["wa"] = "%s";
if(!_nasa) var _nasa={};
if(window.wcs){
wcs.inflow();
wcs_do();
}
(function(){
  var sent = false;
  document.addEventListener("click", function(e){
    if (sent) return;
    var n = e.target;
    while (n && n.nodeType === 1) {
      if (n.tagName === "A" && /^(tel:|sms:)/.test(n.getAttribute("href") || "")) break;
      if (n.tagName === "BUTTON" && n.className.indexOf("copy") >= 0) break;
      n = n.parentNode;
    }
    if (!n || n.nodeType !== 1) return;
    sent = true;
    try {
      if (window.wcs && wcs.trans) {
        wcs_add["wa"] = "%s";   // 아래 애널리틱스 블록이 wa 를 바꿔 두므로 광고 키로 되돌린 뒤 보낸다
        var _conv = {};
        _conv.type = "lead";
        wcs.trans(_conv);
      }
    } catch (err) {}
  }, true);
})();
</script>
""" % (SITE["naver_wa"], SITE["naver_wa"])
# 네이버 애널리틱스 (52째방) — 공식 안내(naver.github.io/conversion-tracking 07): 광고 전환 스크립트가 있어도 따로 설치,
#   페이지뷰 로그가 s_ 키 1개 + 애널리틱스 키 1개 = 2개 나가는 게 정상. wcslog.js 는 위에서 이미 불렀다.
if SITE.get("naver_analytics"):
    NAVER_WCS += """<script type="text/javascript">
if(!wcs_add) var wcs_add = {};
wcs_add["wa"] = "%s";
if(window.wcs) { wcs_do(); }
</script>
""" % SITE["naver_analytics"]

# 구글 애널리틱스 GA4 (52째방) — <head> 맨 위. 전화·문자·카톡·번호복사 누름을 이벤트로 보낸다(어느 페이지에서 눌렀는지는 GA 가 page_location 으로 붙인다).
#   보고서: GA → 보고서 → 참여도 → 이벤트 (call_click · sms_click · kakao_click · copy_click). 주요 이벤트로 표시하면 전환으로 셈.
def ga4_head():
    gid = SITE.get("ga4")
    if not gid:
        return ""
    return """<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>
<script>
window.dataLayer = window.dataLayer || [];
function gtag(){dataLayer.push(arguments);}
gtag("js", new Date());
gtag("config", "%s");
document.addEventListener("click", function (e) {
  var n = e.target, ev = "";
  while (n && n.nodeType === 1) {
    var h = n.tagName === "A" ? (n.getAttribute("href") || "") : "";
    if (/^tel:/.test(h)) { ev = "call_click"; break; }
    if (/^sms:/.test(h)) { ev = "sms_click"; break; }
    if (/pf\\.kakao\\.com/.test(h)) { ev = "kakao_click"; break; }
    if (n.tagName === "BUTTON" && n.className.indexOf("copy") >= 0) { ev = "copy_click"; break; }
    n = n.parentNode;
  }
  if (ev) gtag("event", ev, {link_text: (n.textContent || "").trim().slice(0, 40)});
}, true);
</script>
""" % (gid, gid)

# 번호 복사 버튼 — PC 손님이 전화번호를 옮겨 적을 수 있게 한다.
# https 사이트라 clipboard API 가 되지만, 안 되는 브라우저를 위해 옛 방식도 남겨둔다.
COPY_JS = """<script>
document.addEventListener("click", function (e) {
  var b = e.target;
  while (b && b.nodeType === 1 && !(b.tagName === "BUTTON" && b.className.indexOf("copy") >= 0)) b = b.parentNode;
  if (!b || b.nodeType !== 1) return;
  var num = b.getAttribute("data-num");
  function done() { b.className = "copy done"; b.firstChild.nodeValue = "복사했습니다 " + num; }
  function old() {
    var t = document.createElement("textarea");
    t.value = num; t.style.position = "fixed"; t.style.opacity = "0";
    document.body.appendChild(t); t.select();
    try { document.execCommand("copy"); done(); } catch (x) {}
    document.body.removeChild(t);
  }
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(num).then(done, old);
  else old();
});
/* 53째방(11/22) 주인님 「일할 땐 전화 못 받으니 문자로 사진·문의」 — 문자 버튼을 누르면 양식이 미리 적힌 문자창이 열린다.
   html 의 href 는 번호만(본문 없이) 그대로 두고, 화면에서만 기기에 맞춰 본문을 붙인다: 아이폰 sms:번호&body= · 안드로이드 sms:번호?body= */
(function () {
  var body = encodeURIComponent("[견적 문의]\\n① 현장 사진 2~3장 첨부 (전체 1장 + 가까이 1장)\\n② 지역(시·동): \\n③ 원하시는 작업: ");
  var ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  var a = document.querySelectorAll('a[href^="sms:"]');
  for (var i = 0; i < a.length; i++) {
    var n = a[i].getAttribute("href").slice(4).split(/[?&]/)[0];
    a[i].setAttribute("href", "sms:" + n + (ios ? "&" : "?") + "body=" + body);
  }
})();
</script>
"""
# 전화 버튼 안내창 (12/09 54째방) — 처음 누르면 「사진 보내 주시면 견적이 쉽다」 한 번 뜨고 전화 걸기
from call_note import CALL_NOTE
COPY_JS += CALL_NOTE
# AI 상담 채팅창 (53째방) — SITE["ai_chat"] 에 Worker 주소가 있을 때만. COPY_JS 는 모든 꼬리말(정보글 포함)에 붙으므로 여기 얹는다.
if SITE.get("ai_chat"):
    COPY_JS += ('<script src="/ai-chat.js" data-site="koreadrain" data-name="%s" data-phone="%s" data-endpoint="%s" defer></script>\n'
                % (SITE["name"], SITE["phone_raw"], SITE["ai_chat"]))

def footer(svc, region=None):
    line = svc["foot"]
    if region:
        line = "%s %s" % (region["name"], svc.get("foot_r", line))
    home = home_of(svc, region)
    homeln = ('<br><a class="fhome" href="%s">%s</a>' % (url_of(home), home["home_label"])) if home else ""
    homeln += ('<br><a class="fhome" href="/contact.html">견적 문의 · 사진 보내는 법</a>'     # 49째방 — 모든 페이지에서 문의 페이지로
               ' &middot; <a class="fhome" href="/area/">출장 지역</a> &middot; <a class="fhome" href="/place/">장소별 안내</a>')
    return """<footer>%s · %s<br>%s%s
<span class="biz">상호 %s &middot; 대표 %s &middot; 사업자등록번호 %s<br>%s</span></footer>
<div class="fixed%s"><a class="f-call" href="tel:%s">📞 전화 걸기</a><a class="f-sms" href="sms:%s">💬 사진 문자</a>%s</div>
%s%s</body></html>""" % (SITE["name"], SITE["phone"], line, homeln,
                     SITE["name"], SITE["biz_owner"], SITE["biz_no"], SITE["biz_addr"],
                     " k3" if SITE.get("kakao") else "", SITE["phone_raw"], SITE["phone_raw"],
                     kakao_btn("f-kakao"), COPY_JS, NAVER_WCS)

# ────────────────────────────────────────────────────────── JSON-LD
def jsonld_images(svc, region=None):
    """히어로 1 + 갤러리 6 을 ImageObject 로. 2026-09-15 (29째방) 검색 썸네일 조건.
    화면에 실제로 보이는 사진·같은 설명만 넣는다 (gallery() 와 같은 목록)."""
    slug = region["slug"] if region else None
    rows = svc["gallery"]
    if slug:
        rows = svc.get("gallery_by_region", {}).get(slug, rows)
    out = []
    def add(src, cap):
        if not src:
            return
        o = {"@type": "ImageObject", "contentUrl": SITE["domain"] + src, "name": cap}
        wh = imgsize(src)
        if wh:
            o["width"], o["height"] = wh
        out.append(o)
    if is_bld(region):                       # 화면과 같은 사진 · 같은 설명
        add(region["hero_src"], region["hero_alt"])
        for src, lb, title, desc in region["gal"]:
            add(src, title)
        return out
    add(*hero_photo(svc, region))            # hero() 와 같은 사진 · 같은 alt (52째방)
    for i, row in enumerate(rows, start=1):
        title = row[1]
        loc = row[3] if len(row) > 3 and not region else None
        add(rimg(svc, region, i) or pick("%s-%d" % (svc["key"], i), slug), gal_alt(svc, slug, i, (loc + " " + title) if loc else title))
    return out

def jsonld(svc, region=None):
    import json
    hero = hero_photo(svc, region)[0]
    if region:
        area = [{"@type": "City", "name": c} for c in region["cities"]]
    elif svc.get("cities"):                      # 지역 격리를 안 쓰는 서비스는 자기 목록을 쓴다
        area = [{"@type": "City", "name": c} for c in svc["cities"]]
    else:
        area = [{"@type": "City", "name": c} for r in REGIONS for c in r["cities"]]
    name = SITE["name"] + ((" " + region["name"]) if region and not is_bld(region) else "")
    d = {
        "@context": "https://schema.org",
        "@type": "HomeAndConstructionBusiness",
        "name": name,
        "telephone": "+82-" + SITE["phone"][1:],      # 국제 형식 (+82-10-…) — 34째방
        "url": SITE["domain"] + url_of(svc, region),
        "areaServed": area,
        "image": jsonld_images(svc, region),
        "makesOffer": [{"@type": "Offer", "itemOffered": {
            "@type": "Service", "name": svc["offer"]}}],
    }
    graph = [d]
    # 이동경로(BreadcrumbList) — 12/08 54째방. 화면 위 crumb() 줄과 똑같은 두 칸만 (종목 첫 페이지는 줄이 없으니 안 넣음).
    home = home_of(svc, region)
    if home:
        import re as _re
        graph.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": _re.sub(r"\s*\(?첫 페이지\)?$", "", home["home_label"]),
             "item": SITE["domain"] + url_of(home)},
            {"@type": "ListItem", "position": 2, "name": region["name"] if region else svc["label"],
             "item": SITE["domain"] + url_of(svc, region)}]})
    # FAQPage — AI 검색·구글 스니펫이 질문-답변 쌍을 그대로 가져간다.
    # 화면에 안 보이는 질문을 넣으면 규정 위반이므로, 반드시 faq() 가 출력하는 것과 같은 목록을 쓴다.
    qas = faq_items(svc, region)
    if qas:
        graph.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [{
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            } for q, a in qas],
        })
    return json.dumps(graph, ensure_ascii=False)

# ─────────────────────────────────────────────────────────── URL / 출력
def url_of(svc, region=None):
    if region:
        # rdir — 한 폴더에 서비스가 여럿인 경우 지역 페이지 폴더를 따로 쓴다 (32째방: /trench/musoeum/{지역}.html)
        return "/%s/%s.html" % (svc.get("rdir", svc["dir"]), region["slug"])
    # "file" 이 있으면 그 서비스는 /{dir}/{file} 한 장으로 나간다 (하위 페이지).
    if svc.get("file"):
        return "/%s/%s" % (svc["dir"], svc["file"])
    return "/" if svc["at_root"] else "/%s/" % svc["dir"]

def path_of(svc, region=None):
    if region:
        return os.path.join(DIST, *(svc.get("rdir", svc["dir"]).split("/") + [region["slug"] + ".html"]))
    if svc.get("file"):
        return os.path.join(DIST, svc["dir"], svc["file"])
    return os.path.join(DIST, "index.html") if svc["at_root"] \
        else os.path.join(DIST, svc["dir"], "index.html")

def page(svc, region=None):
    if is_city(region) or is_bld(region):
        title, desc = region["title"], region["desc"]
    elif region:
        title = svc["title_r"].format(region=region["name"], site=SITE["name"])
        desc  = svc["desc_r"].format(region=region["name"], phone=SITE["phone"])
    else:
        title = svc["title_m"].format(site=SITE["name"])
        desc  = svc["desc_m"].format(phone=SITE["phone"])
    canonical = SITE["domain"] + url_of(svc, region)
    og_img = hero_photo(svc, region)[0]
    return (head(title, desc, canonical, jsonld(svc, region), region is None, og_img)
            + header(svc, region) + hero(svc, region) + gallery(svc, region)
            + area(svc, region) + story(svc, region) + case_cards(svc, region) + focus(svc, region) + faq(svc, region)
            + info_list(svc, region)
            # 48째방 — 권역 페이지엔 그 권역 도시 목록, 종목 첫 페이지엔 도시 전체 목록 + 건물·현장별 안내, 도시 페이지엔 건물·현장별 안내
            + (cities.hub_links(sys.modules[__name__], svc, region) if region and not is_city(region) and not is_bld(region)
               else (bld.links(sys.modules[__name__], svc) + cities.directory(sys.modules[__name__], svc)) if not region
               else bld.links(sys.modules[__name__], svc) if is_city(region) else "")
            + navlinks(svc, region) + quote(svc, region) + footer(svc, region))

_HASH = {}
def write(path, text):
    # 페이지마다 내용 지문을 남긴다 → sitemap lastmod 를 "실제로 바뀐 날"로 쓴다 (34째방). CSS 만 바뀐 건 치지 않는다.
    if path.endswith(".html"):
        import hashlib, re as _re
        _HASH[path.replace(os.sep, "/")] = hashlib.sha1(
            _re.sub(r"<style>.*?</style>", "", text, flags=_re.S).encode("utf-8")).hexdigest()[:16]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

# ─────────────────────────────────────────────────────────── IndexNow (자동 색인 요청)
# 네이버·Bing 등에 "이 주소들 바뀌었다"고 사이트가 직접 알린다.
# 사람이 검색엔진에 들어가서 주소를 하나씩 넣던 일을 대신한다.
# 구글은 IndexNow 에 참여하지 않는다. 구글은 sitemap.xml 이 담당한다.
INDEXNOW_KEY = "23b09e70317a160a2a7caeaf1d88ae66"

def indexnow(urls):
    """Netlify 실서비스 배포일 때만 보낸다. 실패해도 배포는 절대 안 깨진다."""
    # Netlify 는 CONTEXT, Cloudflare Pages 는 CF_PAGES 로 실서비스 배포인지 알려준다.
    # 둘 다 알아듣게 해두면 호스팅을 옮겨도 이 부분을 다시 고칠 필요가 없다.
    on_netlify = os.environ.get("CONTEXT") == "production"
    on_cloudflare = (os.environ.get("CF_PAGES") == "1"
                     and os.environ.get("CF_PAGES_BRANCH") == "main")
    on_github = (os.environ.get("GITHUB_ACTIONS") == "true"
                 and os.environ.get("GITHUB_REF_NAME") == "main")
    if not (on_netlify or on_cloudflare or on_github):
        print("IndexNow 건너뜀 (실서비스 배포가 아님)")
        return
    import json, urllib.request
    body = json.dumps({
        "host": SITE["domain"].split("//", 1)[1],
        "key": INDEXNOW_KEY,
        "keyLocation": "%s/%s.txt" % (SITE["domain"], INDEXNOW_KEY),
        "urlList": [SITE["domain"] + u for u in urls],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow", data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print("IndexNow 제출 완료 - 주소 %d개 (응답코드 %d)" % (len(urls), r.status))
    except Exception as e:
        print("IndexNow 제출 실패 - 무시하고 배포는 계속한다: %s" % e)

# ─────────────────────────────────────────────────────────── 빌드
def main():
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)

    urls = []
    for svc in SERVICES:
        write(path_of(svc), page(svc));            urls.append(url_of(svc))
        # regions=False 인 서비스는 지역 페이지를 만들지 않는다 (한 페이지 + 출장지역 공개 방식)
        # region_list 가 있으면 그 서비스 전용 지역 목록으로 만든다 (트렌치 — 2026-09-17, 31째방)
        # 51째방 — 같은 틀 페이지 줄이기: 우수관·트렌치 계열은 전부, 나머지 종목은 그 권역 현장 이야기가 있는 곳만 (cities.region_pages)
        regs = cities.region_pages(svc, REGIONS)
        for r in regs:
            write(path_of(svc, r), page(svc, r));  urls.append(url_of(svc, r))
        # 도시별 페이지 (48째방) — 우수관 · 트렌치 · 보도블록 × 98곳
        for c in cities.pages(svc, REGIONS, SITE):
            write(path_of(svc, c), page(svc, c));  urls.append(url_of(svc, c))
        # 건물·현장 유형별 페이지 (48째방) — 실제 사례가 있는 유형만
        for p in bld.pages(svc):
            p = bld.setup(sys.modules[__name__], svc, p)
            write(path_of(svc, p), page(svc, p));  urls.append(url_of(svc, p))

    # 사진 복사
    if os.path.isdir(IMG):
        shutil.copytree(IMG, os.path.join(DIST, "img"))

    # 정보글 /info/ — posts/*.txt 가 있을 때만 만든다 (글 0편이면 빈 목록을 올리지 않는다)
    urls += info.build(sys.modules[__name__])

    # 견적 문의 페이지 (49째방)
    write(os.path.join(DIST, "contact.html"), contact.page(sys.modules[__name__]));  urls.append(contact.URL)
    # 도시 안내 98장 + 출장 지역 목록 (49째방)
    urls += area_pages.build(sys.modules[__name__])
    # 장소별 안내 30장 + 목록 (49째방)
    urls += place.build(sys.modules[__name__])
    # 메인 / — 회사 소개 (51째방). 정보글·종목 페이지가 다 만들어진 뒤에 (공개된 글로만 잇는다)
    urls += home.build(sys.modules[__name__])

    # 시공 사례 — svc["cases"] 가 있는 서비스 (지금은 트렌치)
    for svc in SERVICES:
        if svc.get("cases") and svc.get("cases_build", True):   # 같은 사례를 여러 서비스가 나눠 쓰면 한 번만 만든다 (40째방 렉산)
            urls += cases.build(sys.modules[__name__], svc["cases"], svc["case_cfg"])

    # 파비콘 — 없으면 네이버 서치어드바이저가 favicon.ico 를 400 으로 잡아
    # "접근 불가한 페이지(수집제한)" 로 기록한다. (2026-08-28 실제로 1건 발생)
    for f in ("favicon.ico", "apple-touch-icon.png", "ai-chat.js"):   # ai-chat.js — 53째방 AI 상담 채팅창
        if os.path.exists(f):
            shutil.copy2(f, os.path.join(DIST, f))

    # sitemap.xml  — lastmod 를 넣어야 검색엔진이 "바뀌었다"를 스스로 알다
    import datetime
    today = datetime.date.today().isoformat()
    # lastmod = 그 페이지 내용이 실제로 바뀐 날 (34째방). lastmod.json {주소: [지문, 날짜]} 을 저장소에 같이 둔다.
    #   로컬에서 빌드하면 갱신된다 → 같이 커밋한다. Actions 에서는 읽기만 하고, 지문이 다르면 오늘 날짜를 쓴다.
    import json
    try:
        with open("lastmod.json", encoding="utf-8") as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    mod = {}
    for u in urls:
        h = _HASH.get(DIST + u + ("index.html" if u.endswith("/") else ""))
        old = seen.get(u)
        mod[u] = old if (old and old[0] == h) else [h, today]
    if mod != seen and not os.environ.get("GITHUB_ACTIONS"):
        with open("lastmod.json", "w", encoding="utf-8", newline="\n") as f:
            json.dump(mod, f, ensure_ascii=False, indent=0, sort_keys=True)
    items = "".join('<url><loc>%s%s</loc><lastmod>%s</lastmod>'
                    '<changefreq>monthly</changefreq></url>'
                    % (SITE["domain"], u, mod[u][1]) for u in urls)
    write(os.path.join(DIST, "sitemap.xml"),
          '<?xml version="1.0" encoding="UTF-8"?>'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>' % items)

    # robots.txt
    write(os.path.join(DIST, "robots.txt"),
          "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % SITE["domain"])

    # 404.html — GitHub Pages 가 없는 주소에 이 파일을 보여준다 (34째방). 검색엔진에는 안 넣는다(noindex · sitemap 제외).
    #   서비스 격리 때문에 서비스 목록은 안 보여준다. 연락 수단과 첫 페이지 링크만.
    nf = head("페이지를 찾을 수 없습니다 | " + SITE["name"], "주소가 바뀌었거나 없는 페이지입니다.",
              SITE["domain"] + "/", "{}", False).replace(
              '<meta name="viewport"', '<meta name="robots" content="noindex">\n<meta name="viewport"', 1)
    nf += header() + """<section class="hero"><div class="wrap"><h1>페이지를 찾을 수 없습니다</h1>
<p class="sub">주소가 바뀌었거나 없는 페이지입니다. 사진을 문자로 보내주시면 당일 견적 회신드립니다.</p>
%s<div class="links" style="margin:18px auto 0"><a href="/">첫 페이지로<i>&rsaquo;</i></a></div>
</div></section>
<div class="fixed"><a class="f-call" href="tel:%s">📞 전화 걸기</a><a class="f-sms" href="sms:%s">💬 사진 문자</a></div>
%s</body></html>""" % (ctabtns(), SITE["phone_raw"], SITE["phone_raw"], CALL_NOTE)
    write(os.path.join(DIST, "404.html"), nf)
    # (_redirects 는 Netlify 전용이라 34째방에서 뺐다 — GitHub Pages 는 읽지 않는다. https 강제는 Pages 설정이 한다)

    # IndexNow 인증키 파일 - 사이트 루트에 있어야 검색엔진이 우리를 믿는다
    write(os.path.join(DIST, INDEXNOW_KEY + ".txt"), INDEXNOW_KEY)

    # GitHub Pages 용
    #  CNAME    : 이게 없으면 배포할 때마다 koreadrain.kr 연결이 풀린다
    #  .nojekyll: GitHub 이 밑줄(_)로 시작하는 파일을 지워버리는 걸 막는다
    write(os.path.join(DIST, "CNAME"), SITE["domain"].split("//", 1)[1] + "\n")
    write(os.path.join(DIST, ".nojekyll"), "")

    print("빌드 완료 → %s/  (%d 페이지)" % (DIST, len(urls)))
    for u in urls:
        print("   ", u)

    # ★ 49째방: 매일 예약 빌드(schedule)일 때는 전체가 아니라 오늘 공개된 정보글만 알린다 (안 바뀐 주소를 매일 보내지 않게)
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        t = info.today_kst()
        urls = [info.url_of(p) for p in info.load_posts() if p["날짜"] == t]
        if not urls:
            print("IndexNow 건너뜀 (오늘 공개된 정보글 없음)")
            return
    indexnow(urls)

if __name__ == "__main__":
    main()