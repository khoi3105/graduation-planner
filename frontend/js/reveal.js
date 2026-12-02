import { REVEAL } from "./config.js";

/** Fades cards in as they scroll into view. */
export class Revealer {
  constructor() {
    this.observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.classList.add("visible");
          this.observer.unobserve(entry.target);
        }
      },
      { threshold: REVEAL.threshold, rootMargin: REVEAL.rootMargin },
    );
  }

  watch(cards) {
    cards.forEach((card, index) => {
      card.style.transitionDelay = `${(index % REVEAL.staggerSlots) * REVEAL.staggerMs}ms`;
      this.observer.observe(card);
    });
  }

  /** Hide every card in `container` again and let them animate back in. */
  replay(container) {
    const cards = [...container.querySelectorAll(".course-card")];
    cards.forEach((card) => card.classList.remove("visible"));
    this.watch(cards);
  }
}
