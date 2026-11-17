/*
 * 가게 건강검진 화면 (화면_설계.md, docs/02 5절).
 * 규칙: 서버·Agent에서 온 글자는 textContent로만 넣는다(R08). 화면에서 숫자를 계산하지 않는다.
 */
(function () {
  "use strict";

  const M = window.MOCK;
  const screen = document.getElementById("screen");

  // ── 상태 ──
  let st;
  function reset() {
    st = { isSample: false, answers: {}, history: [], file: null, unsavedReport: false };
    showChrome(null);
  }

  // ── 작은 도우미 ──
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "onclick") node.addEventListener("click", v);
      else if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children) {
      if (c === null || c === undefined) continue;
      node.append(typeof c === "string" ? document.createTextNode(c) : c);  // 문자열은 글자로만
    }
    return node;
  }
  function btn(label, onclick, cls) {
    return el("button", { type: "button", class: "btn " + (cls || "btn-outline-primary"), onclick }, label);
  }
  function show(title, ...body) {
    st.unsavedReport = false;  // 결과 화면을 떠나면 저장 안 한 보고서도 없다
    screen.replaceChildren(el("h2", { tabindex: "-1" }, title), ...body.filter((b) => b !== null && b !== undefined));
    screen.querySelector("h2").focus();  // 화면이 바뀌면 제목으로 포커스(화면낭독기)
  }
  // 단계 표시줄: 0 질문, 1 파일, 2 확인, 3 결과. null이면 숨김(시작·오류)
  function setStep(n) {
    const bar = document.getElementById("steps");
    bar.hidden = n === null;
    [...bar.children].forEach((li, i) => {
      li.classList.toggle("done", n !== null && i < n);
      if (i === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    });
  }
  function showChrome(madeBy) {
    document.getElementById("sample-badge").hidden = !st.isSample;
    document.getElementById("ai-notice").hidden = madeBy !== "rule";
  }
  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "X-CSRFToken": csrfToken() }, body, credentials: "same-origin" });
  }

  // ── 1. 시작 ──
  function startScreen() {
    reset();
    setStep(null);
    show("요즘 매출이 떨어져 걱정이세요?",
      el("p", {}, "동네 전체 흐름과 내 가게를 같은 기준으로 비교해 드려요."),
      el("div", { class: "choice-list my-4" },
        btn("샘플로 먼저 해 보기", () => { st.isSample = true; nextStep(); }, "btn-primary"),
        btn("내 매출 파일로 하기", () => nextStep())),
      el("p", { class: "small text-secondary" }, "※ 올린 파일은 끝내기를 누르거나 프로그램을 다시 켜면 지워집니다."),
      // F10(FE-007): 시작 화면에만 둔다. 로그인이 필요한 Django 관리자 화면
      el("p", { class: "small text-end mt-5 mb-0" },
        el("a", { href: "/admin/", class: "link-secondary" }, "운영자 설정")));
  }

  // ── 다음 단계 고르기 ──
  // shortcut: Agent 주소(R13)가 생기면 이 함수가 서버에서 Step을 받아 오게 바꾼다.
  function nextStep() {
    const q = M.questions.find((x) => !st.answers[x.question_id] && x.ask_if(st.answers));
    if (q) return questionScreen(Object.assign({ kind: "question", made_by: M.made_by }, q));
    const a = st.answers;
    if (a.q_purpose.value === "trend_only" || a.q_amount_kind.value === "none") return trendScreen();
    if (!st.file) return uploadScreen();
    confirmScreen({
      kind: "confirm", made_by: M.made_by,
      answers: M.questions.filter((x) => a[x.question_id])
        .map((x) => ({ question_id: x.question_id, question: x.short, label: a[x.question_id].label })),
      plan_summary: M.plan_summary[a.q_amount_kind.value],
      plan_why: M.plan_why[a.q_amount_kind.value],
    });
  }

  // R11 기본안: 고친 질문과 딸린 질문의 답만 지우고 다시 묻는다
  function fix(questionId) {
    for (const id of [questionId, ...(M.dependents[questionId] || [])]) delete st.answers[id];
    st.history = st.history.filter((id) => st.answers[id]);
    nextStep();
  }

  // ── 2. 되물음 (kind=question) ──
  function questionScreen(step) {
    showChrome(step.made_by);
    setStep(0);
    const total = M.questions.filter((x) => x.ask_if(st.answers)).length;
    const done = st.history.length;
    const answer = (value, label) => {
      if (step.extra_choice && value === step.extra_choice.value) return agentHold(step.question_id);
      st.answers[step.question_id] = { value, label };
      st.history.push(step.question_id);
      nextStep();
    };
    const body = [
      el("div", { class: "progress mb-3", role: "progressbar", "aria-label": "질문 진행",
                  "aria-valuenow": done, "aria-valuemin": 0, "aria-valuemax": total },
        el("div", { class: "progress-bar", style: `width:${Math.round((done / total) * 100)}%` })),
    ];
    if (step.help) body.push(el("p", { class: "text-secondary" }, step.help));
    body.push(el("div", { class: "choice-list" },
      ...step.choices.map((c) => btn(c.label, () => answer(c.value, c.label)))));
    if (step.allow_other) {
      const input = el("input", { class: "form-control", id: "other", maxlength: 30 });
      body.push(el("div", { class: "input-group mt-3" },
        el("label", { class: "input-group-text", for: "other" }, "기타"), input,
        btn("확인", () => input.value.trim() && answer(input.value.trim(), input.value.trim()), "btn-primary")));
    }
    if (step.extra_choice) {
      body.push(el("hr"), btn(step.extra_choice.label, () => answer(step.extra_choice.value), "btn-outline-secondary"));
    }
    if (st.history.length) {
      body.push(el("div", { class: "mt-4" }, btn("← 이전", () => fix(st.history[st.history.length - 1]), "btn-link")));
    }
    show(step.text, ...body);
  }

  // 되물음에서 바로 보류로 끝나는 경우("목록에 없어요"·"고르기 어려워요")
  function agentHold(questionId) {
    const code = questionId === "q_area" ? "AREA_BOUNDARY_MISMATCH" : "MULTIPLE_BIZ_MAPPING";
    const fixText = questionId === "q_area"
      ? "지금은 목록에 있는 동네만 비교할 수 있어요. 가까운 동네가 있으면 다시 골라 주세요."
      : "업종을 하나로 정해야 비교할 수 있어요. 가장 가까운 업종을 골라 주세요.";
    holdScreen({ kind: "hold", made_by: M.made_by, result: null,
      actions: [{ code, fix: fixText, action: "reask", question_id: questionId }] });
  }

  // ── 3. 파일 올리기 ──
  function uploadScreen(afterPick) {
    const input = el("input", { type: "file", class: "form-control form-control-lg", id: "owner-file", accept: ".csv" });
    const msg = el("p", { class: "text-danger", role: "alert" });
    setStep(1);
    show("매출 파일을 올려 주세요.",
      el("label", { class: "form-label", for: "owner-file" }, "CSV 파일 고르기"), input,
      el("ul", { class: "small text-secondary mt-2" },
        el("li", {}, "CSV 파일만 올릴 수 있어요. 엑셀은 \"다른 이름으로 저장 → CSV\"로 바꿔 주세요."),
        el("li", {}, "필요한 칸: ym(연월, 예: 202104), amount(매출액)"),
        st.isSample ? el("li", {}, "샘플: backend/data/sample_owner_normal.csv 를 골라 보세요.") : null),
      msg,
      el("div", { class: "mt-3" }, btn("다음", () => {
        if (!input.files.length) { msg.textContent = "파일을 골라 주세요."; return; }
        st.file = input.files[0];
        afterPick ? afterPick() : nextStep();
      }, "btn-primary btn-lg")));
  }

  // ── 4. 확인 (kind=confirm) ──
  function confirmScreen(step) {
    showChrome(step.made_by);
    st.agent = { answers: step.answers, plan_why: step.plan_why, made_by: step.made_by };  // 결과·보고서의 "Agent가 확인한 것"
    setStep(2);
    show("이렇게 이해했어요.",
      el("div", { class: "mb-4" }, ...step.answers.map((a) => el("div", { class: "answer-row" },
        el("span", { class: "name" }, a.question),
        el("span", { class: "value" }, a.label),
        btn("고칠래요", () => fix(a.question_id), "btn-sm btn-outline-secondary")))),
      el("p", { class: "fw-bold" }, "이 순서로 진단할게요."),
      el("ol", {}, ...step.plan_summary.map((s) => el("li", {}, s))),
      btn("진단 시작", diagnose, "btn-primary btn-lg"));
  }

  // ── 5. 진단 ──
  async function diagnose() {
    setStep(3);
    show("진단하고 있어요", el("div", { class: "spinner-border", role: "status" }, el("span", { class: "visually-hidden" }, "진단 중")));
    const fd = new FormData();
    fd.append("owner_file", st.file);
    fd.append("area", st.answers.q_area.value);
    fd.append("biz_cd", st.answers.q_biz.value);
    fd.append("owner_amount_kind", st.answers.q_amount_kind.value);
    let data;
    try {
      const res = await post("/api/diagnose", fd);
      data = await res.json();
    } catch (e) {
      return errorScreen("NETWORK");
    }
    if (data.error) return errorScreen(data.error.code, data.error.line);
    const r = data.result;
    if (r.status === "hold") {
      return holdScreen({ kind: "hold", made_by: M.made_by, result: r,
        actions: r.hold_reasons.map((h) => Object.assign({ code: h.code, fix: h.fix }, M.rerun[h.code] || { action: "reupload" })) });
    }
    resultScreen({ kind: "result", made_by: M.made_by, result: r, sentences: data.sentences || [] });
  }

  function evidence(r) {
    const rows = [];
    if (r.sources && r.sources.length) {
      rows.push(el("dt", {}, "근거"), el("dd", {}, r.sources.map((s) => `${s.name} ${s.period}`).join(", ")));
    }
    if (r.period) {
      rows.push(el("dt", {}, "비교 기간"),
        el("dd", {}, `최근 ${r.period.recent[0]}~${r.period.recent[1]} / 직전 ${r.period.prior[0]}~${r.period.prior[1]}`));
    }
    if (r.limits && r.limits.length) {
      rows.push(el("dt", {}, "한계"), el("dd", {}, el("ul", {}, ...r.limits.map((t) => el("li", {}, t)))));
    }
    return el("section", { class: "evidence", "aria-label": "근거와 한계" }, el("dl", {}, ...rows));
  }

  // "Agent가 확인한 것" 줄 목록 (F7 5번 칸). 화면과 png가 같은 글을 쓴다
  function agentLines(agent) {
    if (!agent) return [];
    const lines = agent.answers.filter((a) => !["q_area", "q_biz"].includes(a.question_id))
      .map((a) => `${a.question}: ${a.label}`);
    if (agent.plan_why) lines.push(`비교 방법: ${agent.plan_why}`);
    lines.push(agent.made_by === "llm" ? "진행: AI가 질문과 비교 방법을 골랐어요" : "진행: AI 도움 없이 기본 질문으로 진행했어요");
    return lines;
  }

  const STATUS_LABEL = { comparable: "비교 가능", reference_only: "참고로만", hold: "보류" };
  // 상태 뜻 한 줄 (docs/04 3상태 표)
  const STATUS_MEANING = {
    comparable: "내 가게와 동네를 같은 기준으로 비교한 결과예요.",
    reference_only: "내 가게와 동네의 기준이 달라 참고로만 보세요.",
  };
  function pct(v, unit) {
    if (v === null || v === undefined) return "-";
    return (Number(v) > 0 ? "+" : "") + v + unit;  // 값은 서버 그대로, 부호만 붙인다
  }

  // ── 6. 결과 (kind=result) ──
  function resultScreen(step) {
    showChrome(step.made_by);
    const r = step.result;
    const allowed = window.REPORT.canSave(r);
    const note = el("p", { class: "small mt-3", role: "status" });
    const saveBtn = el("button", { type: "button", class: "btn btn-primary", disabled: !allowed }, "보고서 그림으로 저장(png)");
    saveBtn.addEventListener("click", async () => {
      try {
        await window.REPORT.save({ result: r, sentences: step.sentences, isSample: st.isSample,
          areaLabel: st.answers.q_area.label, bizLabel: st.answers.q_biz.label, agentLines: agentLines(st.agent) });
        st.unsavedReport = false;
        // F7 규칙 6 안 1(팀 확인 필요): 저장한 png는 프로그램이 지울 수 없어 안내한다
        note.textContent = "보고서를 다운로드 폴더에 저장했어요. 센터 밖으로 가져가려면 반출 신청이 필요해요. 다 쓰신 뒤에는 파일을 지워 주세요.";
      } catch (e) {
        note.textContent = "보고서를 저장하지 못했어요. 다시 눌러 주세요.";
      }
    });
    setStep(3);
    // 순서: 상태 → 근거·한계(D3) → 숫자 → 문장 → 저장 → Agent가 확인한 것(펼쳐 보기)
    show("진단 결과",
      el("div", { class: "verdict verdict-" + r.status },
        el("span", { class: "status status-" + r.status }, STATUS_LABEL[r.status]),
        el("p", {}, STATUS_MEANING[r.status] || "")),
      evidence(r),
      el("div", { class: "numbers" },
        el("div", {}, el("div", { class: "num" }, pct(r.my_change_pct, "%")), el("div", { class: "label" }, "내 가게")),
        el("div", {}, el("div", { class: "num" }, pct(r.area_change_pct, "%")), el("div", { class: "label" }, "동네·업종")),
        el("div", { class: "gap" }, el("div", { class: "num" }, pct(r.gap_pp, "%p")), el("div", { class: "label" }, "차이"))),
      el("div", { class: "sentences" }, ...step.sentences.map((s) => el("p", {}, s))),
      el("div", { class: "d-flex flex-wrap gap-2 mt-4" },
        saveBtn,
        el("button", { type: "button", class: "btn btn-outline-secondary", disabled: true }, "동네 카드 보기 — 준비 중")),
      note,
      el("details", { class: "more" }, el("summary", {}, "Agent가 확인한 것"),
        el("ul", {}, ...agentLines(st.agent).map((t) => el("li", {}, t)))));
    st.unsavedReport = allowed;
  }

  // ── 7. 보류 (kind=hold) ──
  const ACTION_LABEL = { reupload: "파일 다시 올리기", reask: "다시 고르기", suggest_trend_only: "동네 흐름만 보기" };
  function holdScreen(step) {
    showChrome(step.made_by);
    setStep(3);
    const run = (a) => {
      if (a.action === "reupload") { st.file = null; return uploadScreen(diagnose); }  // R11: 답은 그대로, 진단부터
      if (a.action === "reask") return fix(a.question_id);
      st.answers.q_purpose = { value: "trend_only", label: "우리 동네·업종 흐름만 보고 싶어요" };
      trendScreen();
    };
    show("지금 자료로는 비교하기 어려워요.",
      el("span", { class: "status status-hold" }, "보류"),
      ...step.actions.map((a) => el("div", { class: "card card-body my-3" },
        el("p", {}, a.fix),
        el("div", {}, btn(ACTION_LABEL[a.action] || "다시 하기", () => run(a), "btn-primary")))),
      step.result ? evidence(step.result) : null);
  }

  // ── 8. 동네 흐름 (자리만, SH-012 뒤에 채움) ──
  function trendScreen() {
    showChrome(M.made_by);
    setStep(3);
    show("우리 동네·업종 흐름",
      el("span", { class: "status status-reference_only" }, "참고용"),
      el("p", { class: "mt-3" }, "동네 흐름 보기는 준비 중이에요."),
      btn("처음으로", startScreen, "btn-outline-secondary"));
  }

  // ── 9. 오류 ──
  // 코드별 사용자 문구. 코드는 backend/engine/errors.py, backend/web/views.py
  const ERROR_TEXT = {
    NO_FILE: "매출 파일을 올려 주세요.",
    NOT_CSV: "CSV 파일만 올릴 수 있어요. 엑셀은 \"다른 이름으로 저장 → CSV\"로 바꿔 주세요.",
    FILE_TOO_LARGE: "파일이 너무 커요. 월별 매출만 담긴 파일을 올려 주세요.",
    BAD_CHOICE: "고른 답에 문제가 있어요. 처음부터 다시 해 주세요.",
    AREA_DATA_NOT_READY: "이 동네·업종은 아직 비교 자료가 준비되지 않았어요.",
    ENCODING_UNKNOWN: "파일 글자를 읽지 못했어요. 엑셀에서 \"CSV UTF-8\"로 다시 저장해 주세요.",
    HEADER_MISMATCH: "필요한 칸(ym, amount)이 없어요. 첫 줄 칸 이름을 확인해 주세요.",
    EMPTY_FILE: "파일에 매출 내용이 없어요.",
    BAD_YM: "연월 칸의 형식이 달라요. 202104처럼 여섯 자리로 적어 주세요.",
    BAD_AMOUNT: "매출액 칸에 숫자가 아닌 값이 있어요.",
    DUPLICATE_MONTH: "같은 달이 두 번 들어 있어요. 한 달에 한 줄만 남겨 주세요.",
    NETWORK: "프로그램과 연결이 끊겼어요. 프로그램을 다시 켜 주세요.",
  };
  function errorScreen(code, line) {
    const text = ERROR_TEXT[code] || "문제가 생겼어요. 처음부터 다시 해 주세요.";
    const canReupload = st.file && !["BAD_CHOICE", "AREA_DATA_NOT_READY", "NETWORK"].includes(code);
    setStep(null);
    show("진행할 수 없어요",
      el("p", { role: "alert" }, text),
      line ? el("p", { class: "text-secondary" }, `파일의 ${line}번째 줄을 확인해 주세요.`) : null,
      el("div", { class: "d-flex gap-2" },
        canReupload ? btn("파일 다시 올리기", () => { st.file = null; uploadScreen(diagnose); }, "btn-primary") : null,
        btn("처음으로", startScreen, "btn-outline-secondary")));
  }

  // ── 끝내기: 이번 실행 데이터 삭제 ──
  document.getElementById("end-btn").addEventListener("click", async () => {
    const ask = st.unsavedReport
      ? "보고서를 저장하지 않았어요. 그래도 끝낼까요? (올린 파일과 결과가 지워집니다)"
      : "이번에 올린 파일과 결과를 지우고 처음으로 돌아갈까요?";
    if (!confirm(ask)) return;
    try { await post("/api/end"); } catch (e) { /* 서버가 꺼져 있어도 화면은 처음으로 */ }
    startScreen();
  });

  startScreen();
})();
