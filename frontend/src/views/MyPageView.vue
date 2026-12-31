<script setup>
import { useAuthStore } from "../stores/auth";
import { usePreview } from "../composables/usePreview";
import { useWorkspaceStore } from "../stores/workspace";
import AppIcon from "../components/common/AppIcon.vue";
import MyActivity from "../components/MyActivity.vue";
import ProfilePanel from "../components/ProfilePanel.vue";
const auth = useAuthStore();
const workspace = useWorkspaceStore();
const { isPreview } = usePreview();
</script>
<template>
  <section class="container inner-page">
    <div class="page-heading">
      <span class="eyebrow">MY PAGE</span>
      <h1>
        {{
          isPreview ? "검수자" : auth.user?.nickname || auth.user?.username
        }}님의 공간
      </h1>
      <p>아이디어와 기록을 이어서 확인해보세요.</p>
    </div>
    <div class="shortcut-grid">
      <RouterLink to="/ideas" class="shortcut-card"
        ><span class="icon-tile"><AppIcon name="idea" :size="28" /></span>
        <div>
          <h2>내 아이디어</h2>
          <p>
            {{
              isPreview
                ? workspace.ideas.length + "개의 검수용 아이디어"
                : "내가 등록한 아이디어 확인"
            }}
          </p>
        </div>
        <AppIcon class="card-arrow" :size="20" /></RouterLink
      ><RouterLink to="/community" class="shortcut-card"
        ><span class="icon-tile"><AppIcon name="chat" :size="28" /></span>
        <div>
          <h2>커뮤니티</h2>
          <p>창업의 질문과 경험 나누기</p>
        </div>
        <AppIcon class="card-arrow" :size="20"
      /></RouterLink>
    </div>
    <template v-if="!isPreview && auth.user">
      <ProfilePanel :key="auth.user.id" />
      <MyActivity :key="'activity-' + auth.user.id" />
    </template>
    <div v-else class="notice-panel">
      <p>검수 모드에서는 실제 프로필을 조회하거나 수정하지 않아요.</p>
    </div>
  </section>
</template>

<style scoped>
.page-heading h1 {
  overflow-wrap: anywhere;
}
</style>
