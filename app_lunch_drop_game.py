import streamlit as st
import textwrap
import streamlit.components.v1 as components

st.set_page_config(page_title="점심 타임어택 게임", page_icon="🎮", layout="centered")
st.title("🎮 점심메뉴 타임어택 도트게임 🍱")

st.caption("← → 방향키(또는 A/D)로 바구니를 움직여 **먹고 싶은 메뉴**만 받아 담으세요! 30초 후 담긴 후보 중 1개가 최종 추천됩니다.")

HTML = r"""
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8" />
<style>
  body { margin:0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans KR", Arial, sans-serif; background:#0d0f1a; color:#f3f5ff; }
  .wrap { display:flex; gap:16px; align-items:flex-start; justify-content:center; padding:10px; }
  #game { background:#111428; border:2px solid #2a2f55; image-rendering: pixelated; }
  .panel { width:220px; background:#111428; border:2px solid #2a2f55; border-radius:12px; padding:12px; }
  .panel h3 { margin:6px 0 10px; font-size:16px; color:#a8b2ff }
  .row { display:flex; gap:8px; align-items:center; margin:6px 0; }
  .chip { background:#1a1f3d; border:1px solid #313a78; border-radius:999px; padding:2px 8px; font-size:12px; }
  .btn { display:inline-block; background:#4453ff; color:white; border:none; padding:8px 12px; border-radius:10px; cursor:pointer; font-weight:600; }
  .btn:disabled { opacity:.5; cursor:not-allowed; }
  .ghost { opacity: .45; }
  .big { font-size:18px; }
  .meter-wrap { height:10px; background:#1a1f3d; border:1px solid #313a78; border-radius:20px; overflow:hidden; }
  .meter-bar { height:100%; background:#36d399; width:0%; transition:width .2s; }
  .list { max-height:300px; overflow:auto; padding-right:6px; }
  .mini { font-size:12px; color:#bfc6ff; }
  .footer { text-align:center; margin-top:6px; color:#9aa3ff; font-size:12px; }
  .modal {
    position:fixed; inset:0; background:rgba(0,0,0,.6);
    display:flex; align-items:center; justify-content:center; z-index:9999; 
    visibility:hidden; opacity:0; transition:.2s;
  }
  .modal.show { visibility:visible; opacity:1; }
  .card {
    width:min(520px, 92vw); background:#0f1230; border:2px solid #2a2f55; border-radius:16px; padding:16px;
  }
  .card h2 { margin:0 0 8px; color:#a8b2ff; }
  .grid { display:grid; grid-template-columns:repeat(2,1fr); gap:8px; }
  .item {
    background:#15193d; border:1px solid #313a78; border-radius:10px; padding:8px; display:flex; gap:8px; align-items:center;
  }
  .item span { font-size:18px; }
</style>
</head>
<body>
<div class="wrap">
  <canvas id="game" width="480" height="680"></canvas>
  <div class="panel">
    <h3>⏱️ 남은 시간: <span id="timer">30.0</span>s</h3>
    <div class="meter-wrap"><div id="meter" class="meter-bar"></div></div>
    <div class="row"><span class="chip">조작</span> <span class="mini">←/→ 또는 A/D</span></div>
    <div class="row"><span class="chip">목표</span> <span class="mini">먹고 싶은 메뉴만 바구니로 받기</span></div>
    <h3 style="margin-top:16px">🧺 담은 후보 (<span id="count">0</span>)</h3>
    <div id="picklist" class="list"></div>
    <div style="margin-top:10px">
      <button id="final" class="btn" disabled>최종 추천 보기</button>
    </div>
    <div class="footer">도트풍 점심게임 v1</div>
  </div>
</div>

<!-- 결과 모달 -->
<div id="modal" class="modal">
  <div class="card">
    <h2>🎉 오늘의 점심은...</h2>
    <div id="result" class="big" style="margin:10px 0 12px"></div>
    <div class="grid" id="pickedGrid"></div>
    <div style="margin-top:12px; text-align:right">
      <button id="again" class="btn">다시 하기</button>
    </div>
  </div>
</div>

<script>
const W = 480, H = 680;
const cvs = document.getElementById('game');
const ctx = cvs.getContext('2d');

const timerEl = document.getElementById('timer');
const meterEl = document.getElementById('meter');
const listEl = document.getElementById('picklist');
const countEl = document.getElementById('count');
const finalBtn = document.getElementById('final');
const modal = document.getElementById('modal');
const resultEl = document.getElementById('result');
const pickedGrid = document.getElementById('pickedGrid');
const againBtn = document.getElementById('again');

const MENUS = [
  {name:"🍛 카레"}, {name:"🍔 햄버거"}, {name:"🍣 초밥"}, {name:"🍜 라멘"},
  {name:"🍗 치킨"}, {name:"🍕 피자"}, {name:"🥗 샐러드"}, {name:"🥟 만두"},
  {name:"🥩 돈까스"}, {name:"🍜 칼국수"}, {name:"🍱 도시락"}, {name:"🥪 샌드위치"},
  {name:"🌯 부리또"}, {name:"🍙 주먹밥"}, {name:"🍤 텐동"}, {name:"🍜 우동"},
  {name:"🍲 부대찌개"}, {name:"🧆 분짜"}, {name:"🍝 파스타"}, {name:"🍜 쌀국수"},
  {name:"🍛 미하무 돈까스"}, // 요청 반영
];

let basket = { x: W/2 - 32, y: H-70, w: 64, h: 16, speed: 6 };
let keys = {};
let items = [];
let liked = [];
let running = true;
let tLeft = 30.0; // 초
let last = performance.now();
let spawnInterval = 900; // ms
let lastSpawn = 0;

function spawn() {
  const m = MENUS[Math.floor(Math.random()*MENUS.length)];
  const size = 24; // 폰트 크기
  const x = Math.random() * (W-40) + 20;
  const vy = 1.6 + Math.random()*1.4; // 속도
  items.push({ x, y: -30, vy, size, text: m.name });
}

function tick(dt) {
  // 난이도 점증: 시간이 지날수록 스폰 빨라지고 낙하속도 ↑
  spawnInterval = Math.max(350, 900 - (30 - tLeft) * 18);

  // 스폰
  if (performance.now() - lastSpawn > spawnInterval) {
    spawn(); lastSpawn = performance.now();
  }

  // 입력
  if (keys['ArrowLeft'] || keys['a']) basket.x -= basket.speed;
  if (keys['ArrowRight'] || keys['d']) basket.x += basket.speed;
  basket.x = Math.max(6, Math.min(W-6 - basket.w, basket.x));

  // 낙하
  items.forEach(it => { it.y += it.vy; it.vy += 0.002; });

  // 충돌(바구니에 담기)
  const bx = basket.x, by = basket.y, bw = basket.w, bh = basket.h;
  const kept = [];
  for (const it of items) {
    const tx = it.x, ty = it.y;
    if (ty > H + 40) continue; // 화면 아래로 사라짐
    // 충돌 체크(간단한 AABB)
    const hit = (tx > bx - 10) && (tx < bx + bw + 10) && (ty > by - 20) && (ty < by + bh + 10);
    if (hit) {
      addLiked(it.text);
      continue; // 잡으면 리스트에서 제거
    }
    kept.push(it);
  }
  items = kept;
}

function addLiked(text) {
  liked.push(text);
  renderLiked();
}

function renderLiked() {
  listEl.innerHTML = "";
  liked.slice(-50).forEach((t, i) => {
    const div = document.createElement('div');
    div.className = 'row';
    div.innerHTML = `<span>${t}</span>`;
    listEl.appendChild(div);
  });
  countEl.textContent = liked.length;
  finalBtn.disabled = liked.length === 0;
}

function draw() {
  // 배경
  ctx.fillStyle = "#0e1026"; ctx.fillRect(0,0,W,H);

  // 그리드(도트 느낌)
  ctx.strokeStyle="#161a3b"; ctx.lineWidth=1;
  for (let x=0;x<W;x+=24){ ctx.beginPath(); ctx.moveTo(x,0); ctx.lineTo(x,H); ctx.stroke(); }
  for (let y=0;y<H;y+=24){ ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(W,y); ctx.stroke(); }

  // 바닥
  ctx.fillStyle = "#1a1f3d"; ctx.fillRect(0,H-50,W,50);

  // 바구니
  ctx.fillStyle = "#36d399";
  ctx.fillRect(basket.x, basket.y, basket.w, basket.h);
  ctx.fillStyle = "#21a87d";
  ctx.fillRect(basket.x+4, basket.y-8, basket.w-8, 8);

  // 아이템
  items.forEach(it=>{
    ctx.font = `${it.size}px Apple Color Emoji, Noto Color Emoji, Segoe UI Emoji`;
    ctx.textAlign = "center";
    ctx.fillText(it.text, it.x, it.y);
  });
}

function loop(ts) {
  if (!running) return;
  const dt = (ts - last) / 1000; last = ts;
  tLeft -= dt;
  if (tLeft <= 0) { tLeft = 0; running = false; endGame(); return; }

  tick(dt);
  draw();

  // UI
  timerEl.textContent = tLeft.toFixed(1);
  meterEl.style.width = ( (30 - tLeft)/30 * 100 ).toFixed(0) + "%";

  requestAnimationFrame(loop);
}

function endGame() {
  draw();
  timerEl.textContent = "0.0";
  meterEl.style.width = "100%";
  // 후보가 없으면 종료 안내
  if (liked.length === 0) {
    resultEl.innerHTML = "😅 담은 후보가 없어요! 다시 도전해볼까요?";
    pickedGrid.innerHTML = "";
    modal.classList.add('show');
    return;
  }
  // 랜덤 최종 추천
  const pick = liked[Math.floor(Math.random()*liked.length)];
  resultEl.innerHTML = `**${pick}**`;
  // 후보 목록 표시
  pickedGrid.innerHTML = "";
  liked.forEach(t=>{
    const div = document.createElement('div');
    div.className = 'item';
    div.innerHTML = `<span>${t}</span>`;
    pickedGrid.appendChild(div);
  });
  modal.classList.add('show');
}

// 입력
window.addEventListener('keydown', (e)=>{
  if (["ArrowLeft", "ArrowRight"].includes(e.key)) e.preventDefault();
  keys[e.key] = true;
});
window.addEventListener('keyup', (e)=>{ keys[e.key] = false; });

// 시작
for (let i=0;i<4;i++) spawn(); // 시작 아이템 몇 개
last = performance.now();
requestAnimationFrame(loop);

// 버튼들
finalBtn.addEventListener('click', ()=>{
  running = false; endGame();
});

againBtn.addEventListener('click', ()=>{
  // 리셋
  liked = []; renderLiked();
  items = []; for (let i=0;i<4;i++) spawn();
  basket.x = W/2 - 32;
  running = true; tLeft = 30.0; last = performance.now(); lastSpawn = 0;
  modal.classList.remove('show');
  requestAnimationFrame(loop);
});
</script>
</body>
</html>
"""

components.html(HTML, height=720, scrolling=False)

