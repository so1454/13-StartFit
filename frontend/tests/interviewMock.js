export async function mockInterview(page) {
  await page.route("**/api/v1/ideas/interview-turn/", (route) => {
    const { utterance, field } = route.request().postDataJSON();
    if (field === "target_customer" && utterance === "몰라요")
      return route.fulfill({
        json: {
          intent: "UNCERTAIN",
          reply: "주변에 이 서비스가 필요했던 사람이 있나요?",
          candidate: null,
        },
      });
    if (field === "target_customer" && utterance === "있어요")
      return route.fulfill({
        json: {
          intent: "CLARIFY",
          reply: "그 사람의 직업이나 상황을 알려주실래요?",
          candidate: null,
        },
      });
    return route.fulfill({
      json: {
        intent: "ANSWER",
        reply: "",
        candidate: {
          value: utterance,
          quote: utterance,
          confirmation:
            field === "target_customer" && utterance === "카페 근처 주민",
        },
      },
    });
  });
}
