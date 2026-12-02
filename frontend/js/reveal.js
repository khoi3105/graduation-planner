import { REVEAL } from "./config.js";

/** Fades cards in as they scroll into view. */
export class Revealer {
  constructor() {
    this.held = null; // while set, cards are collected instead of observed (see hold / release)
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
      if (this.held) this.held.push(card);
      else this.observer.observe(card);
    });
  }

  /** Keep new cards closed until release(), e.g. while a dialog covers the page. */
  hold() {
    this.held = [];
  }

  release() {
    const cards = this.held;
    this.held = null;
    cards?.forEach((card) => card.isConnected && this.observer.observe(card));
  }

  /** Hide every card in `container` again and let them animate back in. */
  replay(container) {
    const cards = [...container.querySelectorAll(".course-card")];
    cards.forEach((card) => card.classList.remove("visible"));
    this.watch(cards);
  }
}
