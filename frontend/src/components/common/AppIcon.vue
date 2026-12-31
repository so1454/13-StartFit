<script setup>
defineProps({
  name: { type: String, default: "arrow" },
  size: { type: [Number, String], default: 22 },
});
</script>
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.6"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="name === 'idea'">
      <path
        d="M7 3h7l4 4v14H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z"
        fill="currentColor"
        opacity=".12"
        stroke="none"
      />
      <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12V7Z" />
      <path d="M14 3v5h4M8 12h6M8 16h7" />
    </template>
    <template v-else-if="name === 'chart'">
      <rect
        x="4"
        y="13"
        width="3"
        height="7"
        rx="1"
        fill="currentColor"
        stroke="none"
        opacity=".55"
      />
      <rect
        x="10.5"
        y="8"
        width="3"
        height="12"
        rx="1"
        fill="currentColor"
        stroke="none"
        opacity=".8"
      />
      <rect
        x="17"
        y="3"
        width="3"
        height="17"
        rx="1"
        fill="currentColor"
        stroke="none"
      />
    </template>
    <template v-else-if="name === 'chat'">
      <path
        d="M16 9h1a5 5 0 0 1 3 9v3l-4-2h-2a5 5 0 0 1-4.6-3"
        fill="currentColor"
        fill-opacity=".18"
      />
      <path
        d="M7 4h4a5 5 0 0 1 0 10H9l-5 3v-4a5 5 0 0 1 3-9Z"
        fill="currentColor"
        fill-opacity=".12"
      />
    </template>
    <template v-else-if="name === 'search'">
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m16 16 4 4" />
    </template>
    <template v-else-if="name === 'edit'">
      <path d="m15 5 4 4M4 20l4-1L20 7a2.8 2.8 0 0 0-4-4L4 15Z" />
    </template>
    <template v-else-if="name === 'send'">
      <path d="M12 20V4m-6 6 6-6 6 6" />
    </template>
    <template v-else-if="name === 'plus'">
      <path d="M12 5v14M5 12h14" />
    </template>
    <template v-else-if="name === 'check'">
      <path d="m5 12 4 4L19 6" />
    </template>
    <template v-else-if="name === 'lock'">
      <rect x="5" y="10" width="14" height="11" rx="3" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3" />
    </template>
    <template v-else-if="name === 'back'">
      <path d="M19 12H5m6-6-6 6 6 6" />
    </template>
    <template v-else><path d="M4 12h16m-6-6 6 6-6 6" /></template>
  </svg>
</template>
