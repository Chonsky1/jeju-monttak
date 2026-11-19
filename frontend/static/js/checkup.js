/*
 * 몬딱가게 화면.
 * 규칙: 서버·Agent에서 온 글자는 textContent로만 넣는다(R08). 화면에서 숫자를 계산하지 않는다.
 */
(function () {
  "use strict";

  const M = window.MOCK;
  const screen = document.getElementById("screen");

  const ym = (s) => String(s).replace(/(\d{4})(\d{2})(?!\d)/g, "$1-$2");  // 202103 → 2021-03 (글자 모양만)

  // ── 상태 ──
  let st;
  function reset() {
    st = { isSample: false, sample: null, runId: null, answers: {}, history: [], file: null, unsavedReport: false, aiUsed: false };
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
    screen.classList.remove("welcome", "question");
    document.getElementById("end-btn").hidden = false;
    st.unsavedReport = false;  // 결과 화면을 떠나면 저장 안 한 보고서도 없다
    screen.replaceChildren(el("h1", { id: "screen-title", tabindex: "-1" }, title), ...body.filter((b) => b !== null && b !== undefined));
    screen.querySelector("h1").focus();  // 화면이 바뀌면 제목으로 포커스(화면낭독기)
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
    if (madeBy === "llm") st.aiUsed = true;  // AI가 만든 질문이 한 번이라도 오면 이 진단은 AI를 쓰는 중(업종 확인·계획은 규칙이어도 안내하지 않음)
    document.getElementById("sample-badge").hidden = !st.isSample;
    document.getElementById("ai-notice").hidden = madeBy !== "rule" || st.aiUsed;
  }
  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "X-CSRFToken": csrfToken() }, body, credentials: "same-origin" });
  }
  // Agent 주소 호출: 네트워크·JSON 오류는 예외로 던진다(호출하는 쪽이 NETWORK 오류 화면으로)
  async function api(path, fields) {
    const fd = new FormData();
    for (const [k, v] of Object.entries(fields || {})) fd.append(k, v);
    const res = await post(path, fd);
    return res.json();
  }

  // ── 1. 시작 ──
  function startScreen() {
    reset();
    setStep(null);
    show("우리 가게 매출,\n동네와 같이 볼까요?",
      el("p", { class: "welcome-description" }, "내 가게 매출과 동네 흐름을 함께 살펴보세요.", el("br"), "몇 가지 질문으로 기준을 확인하고, 결과를 한 장으로 정리해 드려요."),
      el("div", { class: "welcome-actions" },
        btn("내 가게 확인하기", () => startAgent(), "btn-primary"),
        btn("샘플로 진행하기", sampleScreen)),
      el("p", { class: "welcome-preparation" }, "월별 매출 CSV 파일 · 3개월 비교면 6개월 치, 6개월이면 12개월 치, 12개월이면 24개월 치"),
      el("p", { class: "small text-secondary" }, "※ 올린 파일은 끝내기를 누르거나 프로그램을 다시 켜면 지워집니다."),
      // F10: 시작 화면에만 둔다. 로그인이 필요한 Django 관리자 화면
      el("p", { class: "small text-end mt-5 mb-0" },
        el("a", { href: "/admin/", class: "link-secondary" }, "운영자 설정")));
    // 시안 C: 왼쪽 글·버튼·3단계 안내, 오른쪽 섬 그림(index.html의 template)
    screen.classList.add("welcome");
    document.getElementById("end-btn").hidden = true;  // 시작 화면엔 지울 것이 없다
    const copy = el("div", { class: "welcome-copy" });
    while (screen.firstChild) copy.append(screen.firstChild);
    const guide = el("div", { class: "welcome-guide" },
      el("div", {}, guideIcon("search"), el("p", {}, "동네·업종·매출 기준을 확인해요")),
      el("div", {}, guideIcon("compare"), el("p", {}, "같은 기준인지 비교해요")),
      el("div", {}, guideIcon("report"), el("p", {}, "근거와 한계를 한 장에 정리해요")));
    copy.querySelector(".welcome-preparation").after(guide);
    const art = el("div", { class: "welcome-art" });
    const tpl = document.getElementById("island-art");
    if (tpl) art.append(tpl.content.cloneNode(true));
    screen.append(copy, art);
    copy.querySelector("h1").focus();  // 제목을 새 배치로 옮긴 뒤 포커스를 복원한다
  }
  // 시작 화면 안내 칸 아이콘(직접 그린 선 아이콘, 장식이라 화면낭독기에서 숨김)
  function guideIcon(kind) {
    const paths = {
      search: '<circle cx="14" cy="14" r="8"/><path d="M20 20l7 7"/>',
      compare: '<rect x="4" y="5" width="13" height="17" rx="2"/><rect x="15" y="10" width="13" height="17" rx="2"/><path d="M8 11h5M8 15h3M19 16h5M19 20h5"/>',
      report: '<rect x="7" y="5" width="18" height="23" rx="2"/><path d="M12 5V3h8v2"/><path d="M11 14l2 2 3-3M18 14h3M11 21l2 2 3-3M18 21h3"/>',
    };
    const span = el("span", { class: "guide-icon", "aria-hidden": "true" });
    span.innerHTML = `<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">${paths[kind]}</svg>`;
    return span;
  }
  // 샘플 안내 화면. 시작 화면에서만 들어오므로 상태 초기화는 startScreen()이 이미 했다
  function sampleScreen() {
    setStep(null);
    showChrome(null);
    const pick = (sample, label) => {
      const b = btn("이 예시로 해 보기", () => { st.isSample = true; st.sample = sample; startAgent(); }, "btn-primary");
      b.setAttribute("aria-label", label);
      return b;
    };
    show("샘플로 진행하기",
      el("p", {}, "가짜 매출 자료로 진단이 어떻게 흘러가는지 미리 볼 수 있어요. 두 경우 중 하나를 골라 보세요."),
      el("p", { class: "small text-secondary" }, "샘플은 동네 '샘플동', 업종 '샘플업종', 비교 기간 3개월로 정해져 있어 그 질문은 건너뛰어요."),
      el("div", { class: "card card-body my-3" },
        el("p", { class: "fw-bold mb-1" }, "정상적으로 비교될 때"),
        el("p", { class: "mb-2" }, "6개월 매출이 모두 있는 예시예요. 내 가게와 동네 흐름을 비교한 결과까지 볼 수 있어요."),
        el("div", {}, pick("normal", "정상 예시로 해 보기"))),
      el("div", { class: "card card-body my-3" },
        el("p", { class: "fw-bold mb-1" }, "자료가 부족해 보류될 때"),
        el("p", { class: "mb-2" }, "4월 매출이 빠진 예시예요. 비교를 멈추고 고칠 방법을 알려 준 뒤, 고친 자료로 다시 진단하는 과정까지 볼 수 있어요."),
        el("div", {}, pick("missing_apr", "보류 예시로 해 보기"))),
      btn("처음으로", startScreen, "btn-outline-secondary"));
  }

  // ── 서버 Agent 연결 (/api/agent/*) ──
  async function startAgent() {
    screen.querySelectorAll("button").forEach((b) => { b.disabled = true; });  // 응답을 기다리는 몇 초 동안 다시 눌러 시작이 두 번 나가지 않게
    let data;
    try {
      data = await api("/api/agent/start", st.isSample ? { sample: "1" } : {});
    } catch (e) {
      return errorScreen("NETWORK");
    }
    if (data.error) return errorScreen(data.error.code, data.error.line);
    st.runId = data.run_id;
    showStep(data.step);
  }

  // 매출 파일이 필요한 흐름인가(동네 흐름만 보기·자료 없음이면 파일 없이 진단)
  function needsFile() {
    const a = st.answers;
    return !((a.q_purpose && a.q_purpose.value === "trend_only") || (a.q_amount_kind && a.q_amount_kind.value === "none"));
  }

  // 서버가 준 step의 kind에 따라 화면을 고른다
  function showStep(step) {
    if (step.kind === "question" || step.kind === "confirm") return questionScreen(step);  // confirm: 업종 '기타' 확인 질문
    if (step.kind === "ready") {
      if (step.hold_now) return holdNow(step);  // 보류가 이미 정해졌으면 파일 없이 바로 안내
      if (needsFile() && !st.isSample && !st.file) return uploadScreen(() => confirmScreen(step));
      return confirmScreen(step);
    }
    setStep(null);
    show("지금은 도와드리기 어려운 고민이에요.", el("p", {}, step.text || ""), btn("처음으로", startScreen, "btn-outline-secondary"));
  }

  // 고친 질문을 다시 묻는다. 이어서 무엇을 물을지는 서버가 정한다
  async function fix(questionId) {
    st.prevAnswer = { id: questionId, value: (st.answers[questionId] || {}).value };  // 다시 물을 때 전에 고른 답을 미리 표시
    delete st.answers[questionId];
    st.history = st.history.filter((id) => id !== questionId);
    let data;
    try {
      data = await api("/api/agent/rerun", { run_id: st.runId, kind: "reask", question_id: questionId });
    } catch (e) {
      return errorScreen("NETWORK");
    }
    if (data.error) return errorScreen(data.error.code, data.error.line);
    showStep(data.step);
  }

  // ── 2. 되물음 (kind=question) ──
  const skipped = (x) => st.isSample && ["q_area", "q_biz", "q_span"].includes(x.question_id);  // 샘플은 동네·업종·기간을 묻지 않는다
  function questionScreen(step) {
    showChrome(step.made_by);
    setStep(0);
    const total = M.questions.filter((x) => x.ask_if(st.answers) && !skipped(x)).length;
    const done = st.history.length;
    const meta = M.questions.find((x) => x.question_id === step.question_id) || {};
    const why = step.why || meta.why;
    const answer = async (value, label, isOther) => {
      const fields = { run_id: st.runId, question_id: step.question_id };
      fields[isOther ? "other_text" : "value"] = value;
      let data;
      try {
        data = await api("/api/agent/answer", fields);
      } catch (e) {
        return errorScreen("NETWORK");
      }
      if (data.error) return errorScreen(data.error.code, data.error.line);
      // 서버가 답을 못 알아듣고 같은 질문을 다시 물으면 답을 저장하지 않고 안내한다
      if (data.step.kind === "question" && data.step.question_id === step.question_id) {
        st.retryNotice = data.step.help || "입력하신 답을 목록에서 찾지 못했어요. 목록에서 고르거나 '목록에 없어요'를 눌러 주세요.";
        return showStep(data.step);
      }
      if (meta.ask_if) {  // q_biz_confirm·q_biz_pick은 진단서 칸이 없어 저장하지 않는다
        st.answers[step.question_id] = { value, label };
        if (!st.history.includes(step.question_id)) st.history.push(step.question_id);
      }
      showStep(data.step);
    };
    const body = [
      el("div", { class: "progress mb-3", role: "progressbar", "aria-label": "질문 진행",
                  "aria-valuenow": done, "aria-valuemin": 0, "aria-valuemax": total },
        el("div", { class: "progress-bar", style: `width:${Math.round((done / total) * 100)}%` })),
    ];
    body.push(el("p", { class: "question-help", id: "choice-help" },
      (why ? null : step.help) || "가게에 맞는 항목 하나를 고르고 다음으로 넘어가세요."));  // 이유는 '왜 묻나요?' 칸이 맡는다
    let selected = null;
    const continueBtn = btn("다음", () => {
      if (selected) answer(selected.value, selected.label);
    }, "btn-primary");
    continueBtn.disabled = true;
    const choices = el("fieldset", { class: "choice-list", "aria-describedby": "choice-help" },
      el("legend", { class: "visually-hidden" }, step.text));
    // 선택지에 group이 있으면 큰 묶음(시·큰 분류)을 먼저 고르고, 그 묶음의 선택지만 보여 준다
    const given = st.answers[step.question_id];
    const wanted = (given && given.value) ||
      (st.prevAnswer && st.prevAnswer.id === step.question_id ? st.prevAnswer.value : undefined);
    const groups = [...new Set(step.choices.map((c) => c.group).filter(Boolean))];
    const renderChoices = (group, keepWanted) => {
      choices.querySelectorAll(".choice-option").forEach((n) => n.remove());
      selected = null; continueBtn.disabled = true;
      for (const [index, choice] of step.choices.entries()) {
        if (groups.length && choice.group !== group) continue;
        const input = el("input", { type: "radio", name: "question-choice", value: choice.value,
          id: "choice-" + index, class: "choice-radio" });
        input.addEventListener("change", () => { selected = choice; continueBtn.disabled = false; });
        if (keepWanted && wanted === choice.value) { input.checked = true; selected = choice; continueBtn.disabled = false; }
        choices.append(el("label", { class: "choice-option", for: "choice-" + index }, input,
          el("span", { class: "choice-copy" }, el("span", { class: "choice-title" }, choice.label),
            choice.description ? el("span", { class: "choice-description" }, choice.description) : null)));
      }
    };
    if (groups.length) {
      choices.classList.add("grouped");
      const hint = el("p", { class: "group-hint", role: "status" },
        step.question_id === "q_area" ? "먼저 시를 골라 주세요." : "먼저 큰 분류를 골라 주세요.");
      const tabs = el("div", { class: "group-tabs", role: "group", "aria-label": "묶음 고르기" });
      const open = (group, keepWanted) => {
        tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.group === group)));
        hint.hidden = true; choices.hidden = false;
        renderChoices(group, keepWanted);
      };
      for (const group of groups) {
        const b = btn(group, () => open(group, false), "btn-outline-secondary group-tab");
        b.dataset.group = group; b.setAttribute("aria-pressed", "false");
        tabs.append(b);
      }
      body.push(tabs, hint);
      choices.hidden = true;
      const found = step.choices.find((c) => c.value === wanted);
      if (found) open(found.group, true);
    } else {
      renderChoices(null, true);
    }
    body.push(choices);
    if (step.allow_other) {
      const input = el("input", { class: "form-control", id: "other", maxlength: 30, placeholder: "목록에 없으면 직접 적어 주세요" });
      body.push(el("div", { class: "input-group mt-3" },
        el("label", { class: "input-group-text", for: "other" }, "기타"), input,
        btn("확인", () => input.value.trim() && answer(input.value.trim(), input.value.trim(), true), "btn-primary")));
    }
    if (step.extra_choice) {
      body.push(el("div", { class: "choice-alternative" },
        el("span", {}, "맞는 항목이 없나요?"),
        btn(step.extra_choice.label, () => answer(step.extra_choice.value, step.extra_choice.label), "btn-link")));
    }
    body.push(el("div", { class: "question-actions" },
      st.history.length ? btn("이전 질문", () => fix(st.history[st.history.length - 1]), "btn-outline-secondary") : null,
      continueBtn));
    show(step.text, ...body);
    screen.classList.add("question");
    layoutQuestion(step, why);
  }

  // 질문 화면 세 칸: 왼쪽 진행 단계·처음 안내, 가운데 질문(+왜 묻나요), 오른쪽 내 가게 진단서
  function layoutQuestion(step, why) {
    const main = el("section", { class: "q-main" });
    while (screen.firstChild) main.append(screen.firstChild);
    if (why) main.querySelector("h1").after(el("div", { class: "why" }, el("b", {}, "왜 묻나요?"), el("span", {}, why)));
    if (st.retryNotice) {  // 같은 질문이 다시 온 안내: 제목 바로 아래, '왜 묻나요?' 위
      main.querySelector("h1").after(el("p", { class: "alert alert-warning py-2", role: "status" }, st.retryNotice));
      st.retryNotice = null;
    }

    const asked = M.questions.filter((x) => x.question_id === step.question_id || (!skipped(x) && (st.answers[x.question_id] || x.ask_if(st.answers))));
    const qList = el("li", { class: "q-list", "aria-label": "질문 진행" }, ...asked.map((x) =>
      el("span", { class: x.question_id === step.question_id ? "now" : st.answers[x.question_id] ? "done" : "" }, x.short)));
    // 1~4 단계는 위쪽 가로 막대(#steps) 하나로만 보여 주고, 여기에는 질문 안의 진행만 둔다
    const rail = el("aside", { class: "q-rail", "aria-label": "질문 진행과 사용 안내" },
      el("p", { class: "q-label" }, "질문 진행"),
      el("ol", { class: "q-steps" }, qList),
      el("div", { class: "q-first" }, el("p", { class: "q-label" }, "처음이세요?"),
        el("ul", {},
          el("li", {}, "고른 답은 \"이전 질문\"이나 확인 화면의 \"고칠래요\"로 언제든 바꿀 수 있어요."),
          el("li", {}, "딱 맞는 답이 없으면 \"목록에 없어요\", \"잘 모르겠어요\"처럼 따로 있는 답을 골라도 돼요."),
          el("li", {}, "끝내기를 누르면 올린 파일과 결과가 지워져요."))));

    const a = st.answers, kind = a.q_amount_kind && M.plan_label[a.q_amount_kind.value];
    const rows = [["동네", a.q_area && a.q_area.label], ["업종", a.q_biz && a.q_biz.label], ["궁금한 것", a.q_purpose && a.q_purpose.label],
                  ["비교 방식", kind], ["가게 변화", a.q_changes && a.q_changes.label]];
    const preview = el("aside", { class: "q-preview", "aria-label": "내 가게 진단서 미리보기" },
      stampArt(), el("h3", {}, "내 가게 진단서"), el("p", { class: "sub" }, "답할 때마다 채워져요"),
      el("dl", {}, ...rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", { class: v ? "" : "todo" }, v || "—")])),
      el("div", { class: "pv-nums" }, ...["내 가게", "동네·업종", "차이"].map((l) => el("div", {}, el("b", {}, "?"), el("small", {}, l)))),
      el("p", { class: "note" }, "숫자는 매출 파일을 올리고 진단을 시작하면 채워져요."));

    screen.append(rail, main, preview);
    main.querySelector("h1").focus();
  }

  // 섬 그림(index.html template) 속 몬딱가게 도장만 떼어 작은 그림으로
  function stampArt() {
    const tpl = document.getElementById("island-art");
    const g = tpl && tpl.content.querySelector('g[transform="translate(300 448)"]');
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "-122 -42 244 84"); svg.setAttribute("class", "stamp"); svg.setAttribute("aria-hidden", "true");
    if (g) { const c = g.cloneNode(true); c.setAttribute("transform", "translate(0 0)"); svg.append(c); }
    return svg;
  }

  // ── 3. 파일 올리기 ──
  function uploadScreen(afterPick) {
    const input = el("input", { type: "file", class: "form-control form-control-lg", id: "owner-file", accept: ".csv" });
    const msg = el("p", { class: "text-danger", role: "alert" });
    setStep(1);
    show("매출 파일을 올려 주세요.",
      el("label", { class: "form-label", for: "owner-file" }, "CSV 파일 고르기"), input,
      el("figure", { class: "upload-example" },
        el("figcaption", {}, "파일은 이렇게 생겨야 해요 (첫 줄은 칸 이름 그대로)"),
        el("table", {},
          el("thead", {}, el("tr", {}, el("th", {}, "ym"), el("th", {}, "amount"))),
          el("tbody", {},
            el("tr", {}, el("td", {}, "202604"), el("td", {}, "10000000")),
            el("tr", {}, el("td", {}, "202605"), el("td", {}, "9700000")))),
        el("p", { class: "upload-example-note" }, "ym은 연월 여섯 자리, amount는 그달 매출액(원, 쉼표 없이)이에요.")),
      msg,
      el("div", { class: "mt-3" }, btn("다음", () => {
        if (!input.files.length) { msg.textContent = "파일을 골라 주세요."; return; }
        st.file = input.files[0];
        afterPick();
      }, "btn-primary btn-lg")));
  }

  // ── 4. 확인 (kind=ready) ──
  function confirmScreen(step) {
    showChrome(step.made_by);
    st.agent = { answers: step.answers, plan_why: step.why, made_by: step.made_by };  // 결과·보고서의 "어떻게 비교했나요?"
    setStep(2);
    show("이렇게 이해했어요.",
      el("div", { class: "mb-4" }, ...step.answers.map((a) => el("div", { class: "answer-row" },
        el("span", { class: "name" }, (M.questions.find((x) => x.question_id === a.question_id) || {}).short || a.question),
        el("span", { class: "value" }, a.label),
        btn("고칠래요", () => fix(a.question_id), "btn-sm btn-outline-secondary")))),
      // 잘못 올린 파일을 진단 전에 바꾼다(답은 그대로, 파일만 다시 고른 뒤 이 화면으로)
      !st.isSample && st.file ? el("div", { class: "answer-row" },
        el("span", { class: "name" }, "올린 파일"),
        el("span", { class: "value" }, st.file.name),
        btn("다른 파일 고르기", () => uploadScreen(() => confirmScreen(step)), "btn-sm btn-outline-secondary")) : null,
      el("p", { class: "fw-bold" }, "이 순서로 진단할게요."),
      el("ol", {}, ...step.plan_summary.map((s) => el("li", {}, s))),
      btn("진단 시작", diagnose, "btn-primary btn-lg"));
  }

  // 보류가 정해진 답을 고른 즉시: 확인 화면·파일 올리기 없이 바로 보류 안내를 받는다
  async function holdNow(step) {
    st.agent = { answers: step.answers, plan_why: step.why, made_by: step.made_by };
    setStep(3);
    show("진단하고 있어요", el("div", { class: "spinner-border", role: "status" }, el("span", { class: "visually-hidden" }, "진단 중")));
    let data;
    try {
      data = await api("/api/agent/run", { run_id: st.runId });
    } catch (e) {
      return errorScreen("NETWORK");
    }
    showResult(data);
  }

  // ── 5. 진단 ──
  async function diagnose() {
    setStep(3);
    show("진단하고 있어요", el("div", { class: "spinner-border", role: "status" }, el("span", { class: "visually-hidden" }, "진단 중")));
    const fields = { run_id: st.runId };
    if (st.isSample) fields.sample = st.sample;  // 샘플은 파일 없이 서버가 동봉 샘플로 진단
    else if (needsFile()) fields.owner_file = st.file;
    let data;
    try {
      data = await api("/api/agent/run", fields);
    } catch (e) {
      return errorScreen("NETWORK");
    }
    showResult(data);
  }

  // run·rerun(reupload) 응답을 결과·보류·오류 화면으로
  function showResult(data) {
    if (data.error) return errorScreen(data.error.code, data.error.line);
    const r = data.result;
    if (r.kind === "result") return resultScreen({ made_by: r.plan_made_by, result: r.comparison, sentences: r.sentences || [] });
    if (r.kind === "hold") return holdScreen(r);
    errorScreen(r.error_code, r.error_line);
  }

  function evidence(r) {
    const rows = [];
    if (r.sources && r.sources.length) {
      rows.push(el("dt", {}, "근거"), el("dd", {}, r.sources.map((s) => `${s.name} ${ym(s.period)}`).join(", ")));
    }
    if (r.period) {
      rows.push(el("dt", {}, "비교 기간"),
        el("dd", {}, `최근 ${ym(r.period.recent[0])}~${ym(r.period.recent[1])} / 직전 ${ym(r.period.prior[0])}~${ym(r.period.prior[1])}`));
    }
    if (r.limits && r.limits.length) {
      rows.push(el("dt", {}, "한계"), el("dd", {}, el("ul", {}, ...r.limits.map((t) => el("li", {}, t)))));
    }
    return el("section", { class: "evidence", "aria-label": "근거와 한계" }, el("dl", {}, ...rows));
  }

  // "어떻게 비교했나요?" 줄 목록 (F7 5번 칸). 화면과 png가 같은 글을 쓴다
  function agentLines(agent) {
    if (!agent) return [];
    const lines = agent.answers.filter((a) => !["q_area", "q_biz"].includes(a.question_id))
      .map((a) => `${a.question}: ${a.label}`);
    if (agent.plan_why) lines.push(`비교 방법: ${agent.plan_why}`);
    lines.push(agent.made_by === "llm" ? "진행: AI가 질문과 비교 방법을 골랐어요"
      : st.aiUsed ? "진행: AI가 질문을 골랐고, 비교 방법은 기본 규칙으로 정했어요"
      : "진행: AI 도움 없이 기본 질문으로 진행했어요");
    return lines;
  }

  const STATUS_LABEL = { comparable: "비교 가능", reference_only: "참고로만", hold: "보류" };
  // 상태 뜻 한 줄
  const STATUS_MEANING = {
    comparable: "내 가게와 동네를 같은 기준으로 비교한 결과예요.",
    reference_only: "결과를 참고용으로 확인해 주세요.",
  };
  function pct(v, unit) {
    if (v === null || v === undefined) return "-";
    return (Number(v) > 0 ? "+" : "") + Number(v).toFixed(1) + unit;  // 계산 없이 소수 첫째 자리 표기와 부호만
  }

  // ── 6. 결과 (kind=result) ──
  function resultScreen(step) {
    showChrome(step.made_by);
    const r = step.result;
    const allowed = window.REPORT.canSave(r);
    const note = el("p", { class: "small mt-3", role: "status" });
    const saveBtn = el("button", { type: "button", class: "btn btn-primary", disabled: !allowed }, "한 장 보고서 저장(PNG)");
    saveBtn.addEventListener("click", async () => {
      try {
        await window.REPORT.save({ result: r, sentences: step.sentences, isSample: st.isSample,
          areaLabel: (st.answers.q_area || {}).label || "샘플동", bizLabel: (st.answers.q_biz || {}).label || "샘플업종", agentLines: agentLines(st.agent) });
        st.unsavedReport = false;
        // F7 규칙 6 안 1(팀 확인 필요): 저장한 png는 프로그램이 지울 수 없어 안내한다
        note.textContent = "보고서를 다운로드 폴더에 저장했어요. 센터 밖으로 가져가려면 반출 신청이 필요해요. 다 쓰신 뒤에는 파일을 지워 주세요.";
      } catch (e) {
        note.textContent = "보고서를 저장하지 못했어요. 다시 눌러 주세요.";
      }
    });
    setStep(3);
    // 순서: 상태 → 근거·한계(D3) → 숫자 → 문장 → 저장 → 어떻게 비교했나요?(펼쳐 보기)
    show("진단 결과",
      el("div", { class: "verdict verdict-" + r.status },
        el("span", { class: "status status-" + r.status }, STATUS_LABEL[r.status]),
        el("p", {}, STATUS_MEANING[r.status] || "")),
      evidence(r),
      el("div", { class: "numbers" + (r.status === "reference_only" ? " numbers-ref" : "") },
        el("div", {}, el("div", { class: "num" }, pct(r.my_change_pct, "%")), el("div", { class: "label" }, "내 가게")),
        el("div", {}, el("div", { class: "num" }, pct(r.area_change_pct, "%")), el("div", { class: "label" }, "동네·업종")),
        el("div", { class: "gap" }, el("div", { class: "num" }, pct(r.gap_pp, "%p")), el("div", { class: "label" }, "차이"))),
      r.gap_pp !== null && r.gap_pp !== undefined
        ? el("p", { class: "small text-secondary mt-2" }, "차이는 내 가게 증감률에서 동네·업종 증감률을 뺀 값이에요. +이면 같은 기간 동네·업종보다 더 늘었다(덜 줄었다)는 뜻이고, 그 이유까지 알려 주지는 않아요.") : null,
      el("div", { class: "sentences" }, ...step.sentences.map((s) => el("p", {}, s))),
      el("div", { class: "d-flex flex-wrap gap-2 mt-4" },
        saveBtn),
      note,
      el("details", { class: "more" }, el("summary", {}, "어떻게 비교했나요?"),
        el("ul", {}, ...agentLines(st.agent).map((t) => el("li", {}, t)))));
    st.unsavedReport = allowed;
  }

  // ── 7. 보류 (kind=hold) ──
  const ACTION_LABEL = { reupload: "파일 다시 올리기", reask: "다시 고르기", suggest_trend_only: "동네 흐름만 보기" };
  // 보류 뒤 파일만 다시 보내 진단한다(샘플이면 {sample}, 아니면 {owner_file})
  async function rerunUpload(fields) {
    setStep(3);
    show("진단하고 있어요", el("div", { class: "spinner-border", role: "status" }, el("span", { class: "visually-hidden" }, "진단 중")));
    let data;
    try {
      data = await api("/api/agent/rerun", Object.assign({ run_id: st.runId, kind: "reupload" }, fields));
    } catch (e) {
      return errorScreen("NETWORK");
    }
    showResult(data);
  }
  // 보류 뒤 "동네 흐름만 보기": 목적 질문을 다시 열어 trend_only로 답하고 바로 진단한다
  async function trendNow(questionId) {
    setStep(3);
    show("진단하고 있어요", el("div", { class: "spinner-border", role: "status" }, el("span", { class: "visually-hidden" }, "진단 중")));
    let data;
    try {
      data = await api("/api/agent/rerun", { run_id: st.runId, kind: "reask", question_id: questionId || "q_purpose" });
      let step = data.step;
      if (!data.error && step.kind === "question" && step.question_id === "q_purpose") {
        const c = step.choices.find((x) => x.value === "trend_only");
        if (c) {
          st.answers.q_purpose = { value: c.value, label: c.label };
          data = await api("/api/agent/answer", { run_id: st.runId, question_id: "q_purpose", value: "trend_only" });
          step = data.step;
        }
      }
      if (data.error) return errorScreen(data.error.code, data.error.line);
      if (step.kind === "ready") {
        st.agent = { answers: step.answers, plan_why: step.why, made_by: step.made_by };
        return diagnose();
      }
      showStep(step);
    } catch (e) {
      errorScreen("NETWORK");
    }
  }
  function holdScreen(r) {
    showChrome(r.plan_made_by);
    setStep(3);
    const run = (g) => {
      if (g.action === "reupload" && st.isSample) { st.sample = "normal"; return rerunUpload({ sample: "normal" }); }  // 샘플은 고를 파일이 없다: 빠진 달을 채운 샘플로 재진단
      if (g.action === "reupload") { st.file = null; return uploadScreen(() => rerunUpload({ owner_file: st.file })); }
      if (g.action === "reask") return fix(g.question_id);
      trendNow(g.question_id);  // suggest_trend_only
    };
    const label = (g) => g.action === "reupload" && st.isSample ? "빠진 달 채운 샘플로 다시 진단" : ACTION_LABEL[g.action];
    const guides = r.hold_guide || [];
    show("지금 자료로는 비교하기 어려워요.",
      el("span", { class: "status status-hold" }, "보류"),
      guides.some((g) => g.action === "reupload" || g.action === "reask") && typeof r.reruns_left === "number"
        ? el("p", { class: "small text-secondary" }, `다시 시도할 수 있는 횟수: ${r.reruns_left}번`) : null,
      ...guides.map((g) => el("div", { class: "card card-body my-3" },
        el("p", {}, g.text),
        label(g) ? el("div", {}, btn(label(g), () => run(g), "btn-primary")) : null)),
      ...(guides.length ? [] : [...(r.sentences || []).map((s) => el("p", { class: "mt-3" }, s)),
        btn("처음으로", startScreen, "btn-outline-secondary")]),
      r.comparison ? evidence(r.comparison) : null);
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
    HEADER_MISMATCH: "첫 줄의 칸 이름이 맞지 않아요. 첫 줄은 ym(연월),amount(매출액) 이어야 해요.",
    EMPTY_FILE: "파일에 매출 내용이 없어요.",
    BAD_YM: "연월 칸의 형식이 달라요. 202604처럼 여섯 자리로 적어 주세요.",
    BAD_AMOUNT: "매출액 칸에 숫자가 아닌 값이 있어요.",
    DUPLICATE_MONTH: "같은 달이 두 번 들어 있어요. 한 달에 한 줄만 남겨 주세요.",
    NOT_YOUR_RUN: "진행 정보가 지워졌어요. 처음부터 다시 해 주세요.",
    NETWORK: "프로그램과 연결이 끊겼어요. 프로그램을 다시 켜 주세요.",
  };
  function errorScreen(code, line) {
    const text = ERROR_TEXT[code] || "문제가 생겼어요. 처음부터 다시 해 주세요.";
    const canReupload = st.file && !["BAD_CHOICE", "AREA_DATA_NOT_READY", "NOT_YOUR_RUN", "NETWORK"].includes(code);
    setStep(null);
    show("진행할 수 없어요",
      el("p", { role: "alert" }, text),
      line ? el("p", { class: "text-secondary" }, `파일의 ${line}번째 줄을 확인해 주세요.`) : null,
      el("div", { class: "d-flex gap-2" },
        canReupload ? btn("파일 다시 올리기", () => { st.file = null; uploadScreen(diagnose); }, "btn-primary") : null,
        btn("처음으로", startScreen, "btn-outline-secondary")));
  }

  // ── 끝내기: 이번 실행 데이터 삭제 ──
  // 브라우저 confirm 대신 화면 안 확인 상자
  const endBtn = document.getElementById("end-btn");
  function endDialog() {
    if (document.querySelector(".end-dialog")) return;
    const ask = st.unsavedReport
      ? "보고서를 저장하지 않았어요. 그래도 끝낼까요? (올린 파일과 결과가 지워집니다)"
      : "이번에 올린 파일과 결과를 지우고 처음으로 돌아갈까요?";
    const keep = btn("계속 쓰기", () => box.close(), "btn-primary");  // 지키는 쪽을 강조, 지우는 '끝내기'는 보조
    const box = el("dialog", { class: "end-dialog", "aria-labelledby": "end-dialog-text" },
      el("div", { class: "card" },
        el("p", { id: "end-dialog-text" }, ask),
        el("div", { class: "d-flex flex-wrap gap-2 justify-content-end" },
          btn("끝내기", async () => {
            box.close();
            try { await post("/api/end"); } catch (e) { /* 서버가 꺼져 있어도 화면은 처음으로 */ }
            startScreen();
          }, "btn-outline-secondary"),
          keep)));
    box.addEventListener("close", () => box.remove());  // Esc로 닫아도 지운다
    document.body.append(box);
    keep.setAttribute("autofocus", "");  // 열자마자 Enter로 데이터가 지워지지 않게
    box.showModal();
  }
  endBtn.addEventListener("click", endDialog);

  startScreen();
})();
