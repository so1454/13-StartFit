import { computed } from "vue";
import { useRoute } from "vue-router";

export function usePreview() {
  const route = useRoute();
  // 배포 빌드에서는 URL을 조작해도 인증 가드를 우회할 수 없습니다.
  const isPreview = computed(
    () => import.meta.env.DEV && route.query.preview === "1",
  );
  return { isPreview };
}
