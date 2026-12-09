# -*- coding: utf-8 -*-
"""전화 버튼 안내창 — 12/09 홈페이지제작 54째방, 주인님 「전화로 문의하는 버튼 눌렀을 때 사진을 보내주시면 이해가 쉬워
견적내기 좋고 사진이 없다면 좀 어려울 수 있다… 간단한 안내문이 한번 뜨면서 전화 걸렸으면」.

- tel: 링크를 처음 누르면 안내창 → 「전화 걸기」 한 번 누르면 바로 걸림. 같은 방문(세션) 안에서는 한 번만 뜬다.
- 창 안 버튼은 <button> 이라 GA call_click 이 두 번 세지지 않는다(처음 누른 tel: 링크에서 이미 셈).
- koreadrain(src-pack/call_note.py → build.py COPY_JS) 과 윤슬(윤슬/src/call_note.py → make.py) 에 같은 파일 두 벌. 고치면 둘 다.
"""

CALL_NOTE = """<style>
.cn-bg{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:99999;display:flex;align-items:center;justify-content:center;padding:20px}
.cn{background:#fff;color:#1b2530;border-radius:14px;max-width:360px;width:100%;padding:24px 20px 14px;text-align:center;box-shadow:0 10px 40px rgba(0,0,0,.3);font-family:inherit}
.cn b{display:block;font-size:19px;margin-bottom:10px}
.cn p{font-size:15.5px;line-height:1.65;margin:0 0 18px;color:#3a4652;word-break:keep-all}
.cn-go{display:block;width:100%;padding:15px;border:0;border-radius:10px;background:#1f7a3a;color:#fff;font-size:18px;font-weight:700;cursor:pointer;font-family:inherit}
.cn-x{margin-top:6px;background:none;border:0;color:#7a8692;font-size:14px;padding:8px 14px;cursor:pointer;font-family:inherit}
</style>
<script>
(function () {
  var K = "callnote";
  document.addEventListener("click", function (e) {
    var n = e.target;
    while (n && n.nodeType === 1 && !(n.tagName === "A" && /^tel:/.test(n.getAttribute("href") || ""))) n = n.parentNode;
    if (!n || n.nodeType !== 1) return;
    try { if (sessionStorage.getItem(K)) return; sessionStorage.setItem(K, "1"); } catch (x) { return; }
    e.preventDefault();
    var tel = n.getAttribute("href");
    var d = document.createElement("div");
    d.className = "cn-bg";
    d.innerHTML = '<div class="cn" role="dialog" aria-modal="true">'
      + '<b>📷 사진이 있으면 견적이 쉽습니다</b>'
      + '<p>현장 사진을 문자로 보내 주시면 상태를 한눈에 보고 바로 견적을 드릴 수 있습니다.<br>사진 없이 전화로만 설명하시면 견적이 어려울 수 있습니다.</p>'
      + '<button type="button" class="cn-go">📞 전화 걸기</button>'
      + '<button type="button" class="cn-x">닫기</button></div>';
    document.body.appendChild(d);
    function close() { if (d.parentNode) d.parentNode.removeChild(d); }
    d.querySelector(".cn-go").onclick = function () { close(); location.href = tel; };
    d.querySelector(".cn-x").onclick = close;
    d.onclick = function (ev) { if (ev.target === d) close(); };
  });
})();
</script>
"""
