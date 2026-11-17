/*
 * 가짜 Agent 데이터 (docs/02 5절 형식).
 * shortcut: B의 Agent 주소(R13)가 생기기 전까지 화면 확인용으로 브라우저 안에서 질문을 흉내 낸다.
 *           Agent 주소가 생기면 이 파일을 지우고 checkup.js의 nextStep()을 fetch로 바꾼다.
 * 질문·선택지는 backend/agent/fallback/questions.json 초안을 옮겨 왔다. 지금은 샘플 동네·업종만 고를 수 있다
 * (실제 동네 자료 hub_area_series.csv는 BE-002 결정 후 생김).
 */
window.MOCK = {
  made_by: "rule",
  questions: [
    { question_id: "q_area",
      why: "고른 동네의 카드 이용액 흐름을 가져와 내 가게와 견줘요. 목록에 없는 동네는 다른 동네로 대신 비교하지 않아요.", short: "가게 동네", text: "가게가 어느 동네에 있나요?",
      choices: [{ label: "샘플동", value: "샘플동", description: "기능 검증을 위해 준비한 예시 지역이에요." }], allow_other: false,
      extra_choice: { label: "목록에 없어요", value: "__not_listed__" }, help: null,
      ask_if: () => true },
    { question_id: "q_biz",
      why: "같은 업종끼리 비교해야 동네 흐름과 내 가게를 같은 눈높이로 볼 수 있어요.", short: "업종", text: "어떤 업종인가요?",
      choices: [{ label: "샘플업종", value: "S00000", description: "샘플 지역 자료와 함께 비교할 예시 업종이에요." }], allow_other: false,
      extra_choice: { label: "고르기 어려워요", value: "__hard_to_pick__" }, help: null,
      ask_if: () => true },
    { question_id: "q_purpose",
      why: "고른 답에 따라 다음 질문이 달라져요. 흐름만 보기를 고르면 매출 파일 없이 끝나요.", short: "궁금한 것", text: "무엇이 가장 궁금하세요?",
      choices: [
        { label: "내 가게와 동네 흐름 비교", value: "area_vs_me", description: "매출 변화가 동네의 카드 이용액 흐름과 어떻게 다른지 살펴봐요." },
        { label: "동네·업종 흐름 살펴보기", value: "trend_only", description: "내 가게 매출 자료 없이 지역 자료의 흐름을 확인해요." }],
      allow_other: false, extra_choice: null, help: null,
      ask_if: () => true },
    { question_id: "q_amount_kind",
      why: "동네 자료는 카드 이용액이라서, 카드 매출이면 같은 기준으로 비교하고 전체 매출이면 '참고로만' 보여 드려요.", short: "매출 자료", text: "가져오신 매출 자료는 어떤 건가요?",
      choices: [
        { label: "카드 매출만", value: "card", description: "동네 카드 이용액과 같은 기준으로 비교해요." },
        { label: "현금·배달 포함 전체 매출", value: "total", description: "자료의 기준이 달라 결과를 참고용으로 살펴봐요." },
        { label: "자료가 없어요", value: "none", description: "내 가게와 비교하는 대신 동네의 흐름을 살펴봐요." }],
      allow_other: false, extra_choice: null,
      help: "카드 매출이면 동네 카드 이용액과 같은 기준으로 비교하고, 전체 매출이면 '참고로만' 비교해요",
      ask_if: (a) => a.q_purpose && a.q_purpose.value === "area_vs_me" },
    { question_id: "q_changes",
      why: "새로 열었거나 문을 닫았던 기간이 있으면 비교 기간이 맞지 않아요. 그럴 때는 동네 흐름만 보기를 권해요.", short: "가게 변화", text: "최근 6개월 동안 가게에 이런 변화가 있었나요?",
      choices: [
        { label: "특별한 변화 없음", value: "none" },
        { label: "6개월 안에 새로 열었어요", value: "opened" },
        { label: "한동안 문을 닫은 적이 있어요", value: "closed_temp" },
        { label: "배달·포장을 새로 시작하거나 그만뒀어요", value: "channel_change" },
        { label: "잘 모르겠어요", value: "unknown" }],
      allow_other: false, extra_choice: null, help: null,
      ask_if: (a) => a.q_amount_kind && ["card", "total"].includes(a.q_amount_kind.value) },
  ],
  // 진단서 미리보기의 '비교 방식' 칸 (q_amount_kind 값별). 숫자 없음
  plan_label: { card: "같은 기준 비교", total: "참고로만 비교", none: "동네 흐름만" },
  // R11 기본안: 고치면 그 질문과 딸린 질문을 다시 묻는다
  dependents: { q_purpose: ["q_amount_kind", "q_changes"], q_amount_kind: ["q_changes"] },
  // 계획을 고른 이유 (backend/agent/fallback/plans.json의 why). 숫자 없음
  plan_why: {
    card: "카드 매출 자료가 있어 동네 카드 이용액과 같은 기준으로 비교할 수 있음",
    total: "전체 매출과 카드 이용액은 기준이 달라 참고로만 비교함",
  },
  plan_summary: {
    card: ["답을 다시 확인합니다.", "내 가게 카드 매출과 동네 카드 이용액을 같은 기준으로 비교합니다."],
    total: ["답을 다시 확인합니다.", "내 가게 전체 매출과 동네 카드 이용액을 비교합니다. 기준이 달라 '참고로만' 보여 드려요."],
  },
  // 보류 사유별 다시 할 일 (questions.json의 rerun과 같음). shortcut: 서버가 Step(kind=hold)을 주면 지운다
  rerun: {
    INSUFFICIENT_COMMON_MONTHS: { action: "reupload" },
    TOTAL_UNCERTAIN: { action: "reupload" },
    BASE_AMOUNT_NONPOSITIVE: { action: "reupload" },
    DUPLICATE_OR_CONFLICT: { action: "reupload" },
    MULTIPLE_BIZ_MAPPING: { action: "reask", question_id: "q_biz" },
    AREA_BOUNDARY_MISMATCH: { action: "reask", question_id: "q_area" },
    STATUS_OR_CHANNEL_CHANGE: { action: "suggest_trend_only" },
  },
};
