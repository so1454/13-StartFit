import { onMounted, onBeforeUnmount, ref, watch, nextTick } from "vue";
const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
export function useLandingMotion(root, journey) {
  const activeStep = ref(0),
    showMascot = ref(false),
    reduced = ref(false),
    phase = ref(0),
    walking = ref(0),
    look = ref(1),
    position = ref(0),
    progress = ref(0);
  let frame = 0,
    target = 0,
    lastTime = 0,
    top = 0,
    height = 0,
    actorHeight = 0,
    revealLead = 420,
    anchors = [],
    features = [],
    resizeObserver,
    revealObserver,
    media,
    visible = false,
    settled = 0;
  function measure() {
    if (!journey.value || !root.value) return;
    const header = document.querySelector(".site-header"),
      review = document.querySelector(".review-bar");
    root.value.style.setProperty(
      "--landing-header-height",
      (header?.getBoundingClientRect().height || 0) +
        (review?.getBoundingClientRect().height || 0) +
        "px",
    );
    top = journey.value.getBoundingClientRect().top + window.scrollY;
    height = journey.value.offsetHeight;
    revealLead = clamp(window.innerHeight * 0.55, 280, 480);
    actorHeight =
      journey.value.querySelector(".journey-guide")?.offsetHeight || 300;
    features = [...journey.value.querySelectorAll(".landing-feature")];
    anchors = features.map(
      (s) =>
        s.getBoundingClientRect().top +
        window.scrollY -
        top +
        s.offsetHeight * 0.46 -
        actorHeight * 0.5,
    );
    update();
  }
  function revealArrivals() {
    for (let index = 0; index < features.length; index++) {
      if (reduced.value || position.value >= anchors[index] - revealLead) {
        features[index].classList.add("is-revealed");
      }
    }
  }
  function revealFocused(event) {
    event.target.closest(".landing-feature")?.classList.add("is-revealed");
  }
  function update() {
    if (!journey.value) return;
    const screen = window.innerHeight;
    visible = window.scrollY + screen > top && window.scrollY < top + height;
    if (window.scrollY + screen + 150 > top) showMascot.value = true;
    const raw = clamp(
      window.scrollY + screen * 0.49 - top - actorHeight * 0.5,
      0,
      Math.max(0, height - actorHeight - 15),
    );
    const nearest = anchors.reduce(
      (best, v, i) =>
        Math.abs(raw - v) < Math.abs(raw - anchors[best]) ? i : best,
      0,
    );
    activeStep.value = nearest;
    target = reduced.value
      ? 30
      : Math.abs(raw - anchors[nearest]) < 85
        ? anchors[nearest]
        : raw;
    target = clamp(target, 0, Math.max(0, height - actorHeight - 15));
    if (reduced.value) revealArrivals();
    progress.value = clamp(raw / Math.max(1, height - actorHeight - 15), 0, 1);
    root.value?.style.setProperty(
      "--hero-fade",
      String(clamp(1 - window.scrollY / Math.max(1, screen * 0.7), 0, 1)),
    );
    settled = 0;
    if (!frame && visible && !document.hidden) {
      lastTime = 0;
      frame = requestAnimationFrame(animate);
    }
  }
  function animate(time) {
    frame = 0;
    if (!visible || document.hidden) return;
    const dt = Math.min((time - (lastTime || time)) / 16.67, 3);
    lastTime = time;
    const diff = target - position.value,
      move = reduced.value ? diff : diff * (1 - Math.pow(0.83, dt || 1));
    position.value += Math.abs(diff) < 0.12 ? diff : move;
    revealArrivals();
    const speed = reduced.value ? 0 : clamp(Math.abs(move) / 1.1, 0, 1);
    walking.value += (speed - walking.value) * 0.2;
    if (Math.abs(move) > 0.02) {
      phase.value +=
        Math.sign(move) * Math.min(dt || 1, 2) * (0.09 + walking.value * 0.11);
    }
    const wantedLook =
      reduced.value || (Math.abs(diff) < 1 && walking.value < 0.12) ? 1 : 0;
    look.value += (wantedLook - look.value) * 0.13;
    settled =
      Math.abs(diff) < 0.12 &&
      walking.value < 0.005 &&
      Math.abs(look.value - wantedLook) < 0.005
        ? settled + 1
        : 0;
    if (settled < 4) frame = requestAnimationFrame(animate);
    else {
      walking.value = 0;
      phase.value = 0;
      look.value = wantedLook;
    }
  }
  watch(showMascot, () => nextTick(measure));
  function preference() {
    reduced.value = media.matches;
    measure();
  }
  function visibility() {
    if (document.hidden) {
      cancelAnimationFrame(frame);
      frame = 0;
    } else update();
  }
  onMounted(() => {
    media = window.matchMedia("(prefers-reduced-motion: reduce)");
    reduced.value = media.matches;
    media.addEventListener("change", preference);
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", measure, { passive: true });
    document.addEventListener("visibilitychange", visibility);
    root.value.addEventListener("focusin", revealFocused);
    resizeObserver = new ResizeObserver(measure);
    resizeObserver.observe(journey.value);
    const header = document.querySelector(".site-header");
    if (header) resizeObserver.observe(header);
    revealObserver = new IntersectionObserver(
      (entries) => {
        for (const e of entries)
          if (e.isIntersecting) {
            e.target.classList.add("is-revealed");
            revealObserver.unobserve(e.target);
          }
      },
      { threshold: 0.06, rootMargin: "0px 0px -25px 0px" },
    );
    root.value
      .querySelectorAll(".landing-reveal")
      .forEach((s) => revealObserver.observe(s));
    measure();
  });
  onBeforeUnmount(() => {
    cancelAnimationFrame(frame);
    resizeObserver?.disconnect();
    revealObserver?.disconnect();
    media?.removeEventListener("change", preference);
    window.removeEventListener("scroll", update);
    window.removeEventListener("resize", measure);
    document.removeEventListener("visibilitychange", visibility);
    root.value?.removeEventListener("focusin", revealFocused);
  });
  return {
    activeStep,
    showMascot,
    reduced,
    phase,
    walking,
    look,
    position,
    progress,
  };
}
