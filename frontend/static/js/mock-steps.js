/*
 * 질문·선택지·계획·보류 안내는 서버 Agent(/api/agent/*)가 준다.
 * 이 파일은 화면 표시용(왼쪽 질문 목록의 짧은 이름, '왜 묻나요?', 진행 표시 조건, 비교 방식 이름)만 둔다.
 */
window.MOCK = {
  questions: [
    { question_id: "q_area",
      why: "고른 동네의 카드 이용액 흐름을 가져와 내 가게와 견줘요. 목록에 없는 동네는 다른 동네로 대신 비교하지 않아요.", short: "가게 동네",
      ask_if: () => true },
    { question_id: "q_biz",
      why: "같은 업종끼리 비교해야 동네 흐름과 내 가게를 같은 눈높이로 볼 수 있어요.", short: "업종",
      ask_if: () => true },
    { question_id: "q_purpose",
      why: "고른 답에 따라 다음 질문이 달라져요. 흐름만 보기를 고르면 매출 파일 없이 끝나요.", short: "궁금한 것",
      ask_if: () => true },
    { question_id: "q_span",
      why: "최근 기간이 그 전 같은 길이 기간보다 얼마나 늘었는지(줄었는지)를 내 가게와 같은 동네·업종에서 각각 구해 견줘요. 그래서 고른 기간의 두 배만큼 매출이 필요해요. 짧은 기간은 최근 변화를, 긴 기간은 계절을 덜 타는 흐름을 봐요.", short: "비교 기간",
      ask_if: (a) => !!a.q_purpose },
    { question_id: "q_amount_kind",
      why: "동네 자료는 카드 이용액이라서, 카드 매출이면 같은 기준으로 비교하고 전체 매출이면 '참고로만' 보여 드려요.", short: "매출 자료",
      ask_if: (a) => a.q_purpose && a.q_purpose.value === "area_vs_me" },
    { question_id: "q_changes",
      why: "새로 열었거나 문을 닫았던 기간이 있으면 비교 기간이 맞지 않아요. 그럴 때는 동네 흐름만 보기를 권해요.", short: "가게 변화",
      ask_if: (a) => a.q_amount_kind && ["card", "total"].includes(a.q_amount_kind.value) },
  ],
  // 진단서 미리보기의 '비교 방식' 칸 (q_amount_kind 값별). 숫자 없음
  plan_label: { card: "같은 기준 비교", total: "참고로만 비교", none: "동네 흐름만" },
};
