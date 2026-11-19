/*
 * 한 장 보고서 png (설계_기능명세.md F7, FE-003).
 * 규칙: 화면에 이미 보인 result 값만 그린다. 숫자를 새로 계산하지 않는다(막대 길이 비례만).
 *       월별 매출·원본 행·파일 이름은 그리지 않는다. png만 만든다(D4).
 */
(function () {
  "use strict";

  const W = 1240, H = 1754, M = 90;           // A4 세로 150dpi 비율
  // 화면과 같은 동봉 글꼴(checkup.css @font-face). 못 불러오면 맑은 고딕으로 그린다
  const FONT = '"IBM Plex Sans KR", "Malgun Gothic", "맑은 고딕", sans-serif';
  const HEAD = '"Hahmlet", "Malgun Gothic", "맑은 고딕", serif';
  const STATUS = {
    comparable: { label: "비교 가능", bg: "#e4efdc", fg: "#355a2a", bar: "#c2560a" },
    reference_only: { label: "참고로만", bg: "#fcefc4", fg: "#6b4e00", bar: "#c2560a" },
  };

  const ym = (s) => String(s).replace(/(\d{4})(\d{2})(?!\d)/g, "$1-$2");  // 202103 → 2021-03 (글자 모양만)

  // 저장해도 되는 결과인지 (F7 규칙 3)
  function canSave(result) {
    return !!result && result.status !== "hold" && !!result.export_check && result.export_check.passed === true;
  }

  function font(ctx, size, bold) { ctx.font = `${bold ? "600 " : ""}${size}px ${FONT}`; }
  function head(ctx, size) { ctx.font = `700 ${size}px ${HEAD}`; }  // 제목·큰 숫자

  // 글자 단위 줄바꿈 (F7 규칙 7). 그린 뒤 다음 y를 돌려준다.
  function wrap(ctx, text, x, y, maxW, lineH) {
    let line = "";
    for (const ch of String(text)) {
      if (ctx.measureText(line + ch).width > maxW && line) {
        ctx.fillText(line, x, y); y += lineH; line = ch.trim() ? ch : "";
      } else line += ch;
    }
    if (line) { ctx.fillText(line, x, y); y += lineH; }
    return y;
  }

  // 몬딱가게 라벨 도장 (시안 C, 화면 섬 그림 아래 도장과 같은 모양). cx·cy가 가운데
  function stamp(ctx, cx, cy) {
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(-4 * Math.PI / 180);
    ctx.fillStyle = "#f5eedc"; ctx.strokeStyle = "#3a3f3c";
    ctx.lineWidth = 4; ctx.beginPath(); ctx.ellipse(0, 0, 150, 50, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.lineWidth = 1.5; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.ellipse(0, 0, 137, 39, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillStyle = "#3a3f3c"; head(ctx, 30); ctx.fillText("몬딱가게", 0, -10);
    ctx.fillStyle = "#c8323c"; ctx.beginPath();
    ctx.moveTo(-118, 6); ctx.lineTo(118, 6); ctx.lineTo(105, 19); ctx.lineTo(118, 32); ctx.lineTo(-118, 32); ctx.lineTo(-105, 19); ctx.closePath(); ctx.fill();
    ctx.fillStyle = "#f5eedc"; font(ctx, 15); ctx.fillText("제주 가게의 흐름을 살피다", 0, 20);
    ctx.restore();
  }

  function signed(v, unit) {
    if (v === null || v === undefined) return "-";
    return (Number(v) > 0 ? "+" : "") + Number(v).toFixed(1) + unit;  // 계산 없이 소수 첫째 자리 표기와 부호만
  }

  // 내용 길이를 알 수 없어 큰 임시 캔버스에 먼저 그려 끝 y를 얻고, 그 높이에 맞춰 다시 그린다
  function draw(d) {
    const end = paint(d, 4000).end;
    return paint(d, Math.max(H, end + 40 + 68 + M)).canvas;
  }

  function paint(d, height) {
    const r = d.result, s = STATUS[r.status];
    const canvas = document.createElement("canvas");
    canvas.width = W; canvas.height = height;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, W, height);
    ctx.textBaseline = "top"; ctx.fillStyle = "#3a3f3c";
    let y = M;

    // 1. 제목·날짜, 오른쪽 위 라벨 도장
    head(ctx, 56); ctx.fillText("몬딱가게 결과", M, y);
    font(ctx, 26); ctx.fillStyle = "#5c5f58"; ctx.fillText(d.date, M, y + 76); ctx.fillStyle = "#3a3f3c";
    stamp(ctx, W - M - 150, y + 50);
    ctx.textAlign = "left"; ctx.textBaseline = "top";
    y += 130;

    // 2. 샘플 띠
    if (d.isSample) {
      ctx.fillStyle = "#fcefc4"; ctx.fillRect(M, y, W - 2 * M, 56);
      ctx.fillStyle = "#3a3f3c"; font(ctx, 30, true);
      ctx.fillText("샘플 기능 검증 — 실제 가게 자료가 아닙니다", M + 24, y + 12);
      y += 86;
    }

    // 3. 상태  4. 비교 대상
    font(ctx, 34, true);
    const pw = ctx.measureText(s.label).width + 56;
    ctx.fillStyle = s.bg; ctx.beginPath(); ctx.roundRect(M, y, pw, 64, 32); ctx.fill();
    ctx.fillStyle = s.fg; ctx.fillText(s.label, M + 28, y + 13);
    ctx.fillStyle = "#3a3f3c"; font(ctx, 30);
    ctx.fillText(`비교 대상: ${d.areaLabel} · ${d.bizLabel}`, M + pw + 30, y + 15);
    y += 104;
    const inner = W - 2 * M - 56;

    // 5. 비교 기준 확인 (AI 역할이 보이게, 숫자 없음)
    if (d.agentLines && d.agentLines.length) {
      const top = y;
      let yy = top + 26;
      const drawLines = () => {
        ctx.fillStyle = "#3a3f3c"; font(ctx, 28, true); ctx.fillText("비교 기준 확인", M + 28, yy); yy += 48;
        font(ctx, 26); for (const t of d.agentLines) yy = wrap(ctx, "· " + t, M + 28, yy, inner, 40);
      };
      drawLines(); const h = yy - top + 18;
      ctx.fillStyle = "#faf6ec"; ctx.fillRect(M, top, W - 2 * M, h);  // 배경 칠한 뒤 글자를 다시 그린다
      yy = top + 26; drawLines();
      y = top + h + 30;
    }

    // 6. 근거·비교 기간·한계 (숫자보다 먼저, D3)
    const boxTop = y;
    y += 28; font(ctx, 26);
    if (r.sources && r.sources.length) y = wrap(ctx, "근거: " + r.sources.map((x) => `${x.name} ${ym(x.period)}`).join(", "), M + 28, y, inner, 40);
    if (r.period) y = wrap(ctx, `비교 기간: 최근 ${ym(r.period.recent[0])}~${ym(r.period.recent[1])} / 직전 ${ym(r.period.prior[0])}~${ym(r.period.prior[1])}`, M + 28, y, inner, 40);
    if (r.limits && r.limits.length) {
      font(ctx, 26, true); ctx.fillText("한계", M + 28, y + 6); y += 46; font(ctx, 26);
      for (const t of r.limits) y = wrap(ctx, "· " + t, M + 28, y, inner, 40);
    }
    y += 20;
    ctx.strokeStyle = "#dee2e6"; ctx.lineWidth = 2; ctx.strokeRect(M, boxTop, W - 2 * M, y - boxTop);
    y += 50;

    // 6. 숫자 3개
    const nums = [["내 가게", signed(r.my_change_pct, "%")], ["동네·업종", signed(r.area_change_pct, "%")], ["차이", signed(r.gap_pp, "%p")]];
    const colW = (W - 2 * M) / 3;
    ctx.textAlign = "center";
    nums.forEach(([label, v], i) => {
      const cx = M + colW * i + colW / 2;
      head(ctx, 64); ctx.fillText(v, cx, y);
      font(ctx, 28); ctx.fillStyle = "#5c5f58"; ctx.fillText(label, cx, y + 84); ctx.fillStyle = "#3a3f3c";
    });
    y += 160;

    // 7. 증감률 막대 2개 (0 기준선 위아래, 길이는 값에 비례만)
    const vals = [Number(r.my_change_pct) || 0, Number(r.area_change_pct) || 0];  // 값이 없으면(동네 흐름만) 0 막대
    const maxAbs = Math.max(...vals.map(Math.abs), 1);
    const half = 150, base = y + half;
    ctx.strokeStyle = "#adb5bd"; ctx.beginPath(); ctx.moveTo(M, base); ctx.lineTo(W - M, base); ctx.stroke();
    font(ctx, 24); ctx.fillStyle = "#5c5f58"; ctx.textAlign = "left"; ctx.fillText("0", M, base - 30);
    ["내 가게", "동네·업종"].forEach((label, i) => {
      const cx = M + (W - 2 * M) * (i === 0 ? 0.33 : 0.67), h = (vals[i] / maxAbs) * half;
      ctx.fillStyle = i === 0 ? s.bar : "#5c5f58";
      ctx.fillRect(cx - 60, h >= 0 ? base - h : base, 120, Math.abs(h));
      ctx.fillStyle = "#3a3f3c"; ctx.textAlign = "center"; font(ctx, 26);
      ctx.fillText(label, cx, base + half + 16);
    });
    ctx.textAlign = "left";
    y = base + half + 80;

    // 8. 결과 문장
    font(ctx, 30);
    for (const t of d.sentences) y = wrap(ctx, t, M, y, W - 2 * M, 46) + 8;
    const end = y;

    // 9. 바닥글
    font(ctx, 22); ctx.fillStyle = "#5c5f58";
    const foot = ["이 보고서는 증감률을 같은 기준으로 비교한 것이며, 매출 변화의 원인을 단정하지 않습니다.",
                  "만든 곳: 몬딱가게 (제주 AI·빅데이터 활용 AI Agent)"];
    foot.forEach((t, i) => ctx.fillText(t, M, Math.max(end + 40, height - M - 60) + i * 34));
    return { canvas, end };
  }

  function today() {
    const n = new Date(), p = (x) => String(x).padStart(2, "0");
    return { dot: `${n.getFullYear()}.${p(n.getMonth() + 1)}.${p(n.getDate())}`, compact: `${n.getFullYear()}${p(n.getMonth() + 1)}${p(n.getDate())}` };
  }

  // png 1장 저장. 파일 이름에 동네·업종·원래 파일 이름을 넣지 않는다.
  // canvas는 글꼴을 스스로 불러오지 않으므로 그리기 전에 불러 둔다. 실패해도 대체 글꼴로 그린다
  function loadFonts() {
    if (!document.fonts || !document.fonts.load) return Promise.resolve();
    return Promise.all([`700 56px ${HEAD}`, `30px ${FONT}`, `600 30px ${FONT}`].map((f) => document.fonts.load(f, "몬딱가게 결과 0%"))).catch(() => {});
  }

  async function save(d) {
    if (!canSave(d.result)) throw new Error("not allowed");
    const t = today();
    await loadFonts();
    const canvas = draw(Object.assign({ date: t.dot }, d));
    return new Promise((resolve, reject) => canvas.toBlob((blob) => {
      if (!blob) return reject(new Error("toBlob failed"));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `몬딱가게_보고서_${t.compact}.png`;
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      resolve();
    }, "image/png"));
  }

  window.REPORT = { canSave, draw, save };
})();
