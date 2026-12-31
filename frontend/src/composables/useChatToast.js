import { customRef, reactive } from "vue";

export function useChatToast(getAnchor = () => null) {
  const toast = reactive({ message: "", sequence: 0, bottom: 24 });
  function feedbackRef() {
    let value = "";
    return customRef((track, trigger) => ({
      get() {
        track();
        return value;
      },
      set(next) {
        value = next;
        if (next) {
          const anchor = getAnchor();
          toast.bottom = anchor
            ? Math.max(
                24,
                Math.min(
                  window.innerHeight - 140,
                  window.innerHeight - anchor.top + 12,
                ),
              )
            : 24;
          toast.message = next;
          toast.sequence++;
        }
        trigger();
      },
    }));
  }
  return {
    toast,
    feedbackRef,
    dismissToast: () => {
      toast.message = "";
    },
  };
}
