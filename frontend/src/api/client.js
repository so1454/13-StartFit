import axios from "axios";

const options = {
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api/v1",
  timeout: 15000,
};

// 가입·로그인·갱신의 401은 보호된 API의 토큰 만료와 구분한다.
export const accountApi = axios.create(options);
export const api = axios.create(options);
// 페이지가 이동해도 이미 시작한 토큰 폐기 요청을 이어간다.
export const logoutApi = axios.create({
  ...options,
  adapter: ["fetch", "xhr"],
  fetchOptions: { keepalive: true },
});

export function apiError(error) {
  if (!error.response)
    return "서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.";
  const data = error.response.data;
  const details = data?.error?.details ?? data;
  if (details && typeof details === "object") {
    const messages = Object.values(details)
      .flat()
      .filter((value) => typeof value === "string");
    if (messages.length) return messages.join(" ");
  }
  return (
    data?.error?.message ||
    "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요."
  );
}
