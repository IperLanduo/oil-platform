"""
cursor_fx.py：滑鼠霓虹粒子特效。

Streamlit 本身不能直接跑 JavaScript，所以用一個「看不見的小框框」（components.html，高度 0）
裡面的程式，去主畫面加一張透明的畫布（canvas），蓋在整個網頁上面：
- 滑鼠移動時，從游標位置噴出青色、紫色、粉紅色的小光點，慢慢飄走、變淡、消失。
- 畫布設定 pointer-events: none：滑鼠點擊會「穿過」它，不影響按按鈕、選檔案。
- 只會加一次（有檢查 id），切換分頁或重新整理資料不會越加越多。
- 電腦有開「減少動態效果」的話就不播，對容易頭暈的人比較友善。
"""
import streamlit.components.v1 as components

_JS = """
<script>
(function () {
  const doc = window.parent.document;
  if (doc.getElementById("scentiq-cursor-fx")) return;            // 已經加過了
  if (window.parent.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const cv = doc.createElement("canvas");
  cv.id = "scentiq-cursor-fx";
  Object.assign(cv.style, {position: "fixed", inset: "0", width: "100vw", height: "100vh",
                           pointerEvents: "none", zIndex: "999999"});
  doc.body.appendChild(cv);
  const ctx = cv.getContext("2d");
  const win = window.parent;
  function resize() { cv.width = win.innerWidth * win.devicePixelRatio; cv.height = win.innerHeight * win.devicePixelRatio;
                      ctx.setTransform(win.devicePixelRatio, 0, 0, win.devicePixelRatio, 0, 0); }
  resize(); win.addEventListener("resize", resize);
  const COLORS = ["#22d3ee", "#a78bfa", "#ff4fd8", "#67e8f9"];
  const parts = [];
  const MAX = 160;                                                    // 粒子上限，避免電腦變慢
  win.addEventListener("mousemove", function (e) {
    for (let i = 0; i < 3; i++) {
      if (parts.length >= MAX) parts.shift();
      parts.push({x: e.clientX, y: e.clientY,
                  vx: (Math.random() - 0.5) * 1.6, vy: (Math.random() - 0.5) * 1.6 - 0.4,
                  r: 1.2 + Math.random() * 2.2, life: 1,
                  c: COLORS[Math.floor(Math.random() * COLORS.length)]});
    }
  });
  win.addEventListener("click", function (e) {                       // 點一下：炸開一圈
    for (let i = 0; i < 24; i++) {
      const a = (Math.PI * 2 * i) / 24;
      parts.push({x: e.clientX, y: e.clientY, vx: Math.cos(a) * 3, vy: Math.sin(a) * 3,
                  r: 1.8, life: 1, c: COLORS[i % COLORS.length]});
    }
  });
  function tick() {
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.globalCompositeOperation = "lighter";                         // 重疊的光會更亮，像霓虹
    for (let i = parts.length - 1; i >= 0; i--) {
      const p = parts[i];
      p.x += p.vx; p.y += p.vy; p.vx *= 0.96; p.vy *= 0.96; p.life -= 0.022;
      if (p.life <= 0) { parts.splice(i, 1); continue; }
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r * (0.6 + p.life), 0, Math.PI * 2);
      ctx.fillStyle = p.c; ctx.globalAlpha = p.life;
      ctx.shadowBlur = 12; ctx.shadowColor = p.c;
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    win.requestAnimationFrame(tick);
  }
  win.requestAnimationFrame(tick);
})();
</script>
"""


def enable():
    """在網頁上打開滑鼠粒子特效。"""
    components.html(_JS, height=0)
