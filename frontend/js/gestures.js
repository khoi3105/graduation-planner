// Overscroll / drag gestures that move between phases. They only *request* a switch via
// `onSwitch(phase)`; the controller decides what that means.
import { GESTURE, Phase } from "./config.js";

/** Elastic pull along one axis: the canvas follows the gesture and snaps back on release. */
class Pull {
  constructor(canvas, axis, signFor) {
    this.canvas = canvas;
    this.axis = axis.toUpperCase();
    this.signFor = signFor;
    this.value = 0;
    this.timer = 0;
  }

  get active() {
    return this.value > 0;
  }

  render() {
    const ratio = Math.min(this.value / GESTURE.pullThreshold, 1);
    const { style } = this.canvas;
    style.transition = this.value > 0 ? "none" : "transform .45s cubic-bezier(.2,.8,.2,1)";
    style.transform = this.value > 0
      ? `translate${this.axis}(${ratio * GESTURE.maxOffsetPx * this.signFor()}px) scale(${1 - ratio * GESTURE.maxShrink})`
      : "";
  }

  /** Returns true (and resets) once the threshold is crossed. */
  set(value) {
    this.value = value;
    if (this.value >= GESTURE.pullThreshold) {
      this.reset();
      return true;
    }
    this.render();
    return false;
  }

  add(amount) {
    return this.set(this.value + amount);
  }

  reset() {
    clearTimeout(this.timer);
    this.value = 0;
    this.render();
  }

  releaseSoon() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.reset(), GESTURE.releaseDelayMs);
  }
}

const INTERACTIVE = "button, input, label, a, #graphGroups";

export function installGestures({ canvas, getPhase, isLocked, onSwitch }) {
  const vertical = new Pull(canvas, "y", () => (getPhase() === Phase.TERMS ? -1 : 1));
  const horizontal = new Pull(canvas, "x", () => -1);
  let startX = null;
  let startY = null;

  const verticalTarget = () => (getPhase() === Phase.TERMS ? Phase.CATEGORIES : Phase.TERMS);

  // direction -1: pulling up at the top of categories; +1: pushing down at the bottom of terms
  function atVerticalEdge(direction) {
    const max = document.documentElement.scrollHeight - window.innerHeight;
    return getPhase() === Phase.TERMS
      ? direction > 0 && window.scrollY >= max - GESTURE.edgeTolerancePx
      : direction < 0 && window.scrollY <= 0;
  }

  function dragHorizontal(dx) {
    if (isLocked() || getPhase() === Phase.GRAPH) return;
    if (dx > 0) { // dragged left = move right, towards the graph
      if (horizontal.set(dx * GESTURE.touchGain)) {
        startX = null;
        onSwitch(Phase.GRAPH);
      }
    } else if (horizontal.active) {
      horizontal.reset();
    }
  }

  function onWheel(event) {
    if (getPhase() === Phase.GRAPH) return;

    if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
      if (isLocked()) return;
      if (Math.sign(event.deltaX) > 0) {
        horizontal.releaseSoon();
        if (horizontal.add(Math.abs(event.deltaX))) onSwitch(Phase.GRAPH);
      } else if (horizontal.active) {
        horizontal.reset();
      }
      return;
    }

    const direction = Math.sign(event.deltaY);
    if (direction !== 0 && atVerticalEdge(direction)) {
      vertical.releaseSoon();
      const target = verticalTarget();
      if (!isLocked() && vertical.add(Math.abs(event.deltaY))) onSwitch(target);
    } else if (vertical.active) {
      vertical.reset();
    }
  }

  function onTouchStart(event) {
    startX = event.touches[0].clientX;
    startY = event.touches[0].clientY;
  }

  function onTouchMove(event) {
    if (getPhase() === Phase.GRAPH) return;
    const touch = event.touches[0];

    if (startX !== null) {
      const dx = startX - touch.clientX; // >0: finger moving left
      const dy = (startY ?? 0) - touch.clientY;
      if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > GESTURE.dragStartPx) {
        dragHorizontal(dx);
        return;
      }
    }
    if (startY === null || isLocked()) return;

    const dy = touch.clientY - startY; // >0: finger moving down = scrolling up
    if (atVerticalEdge(dy > 0 ? -1 : 1)) {
      const target = verticalTarget();
      if (vertical.set(Math.abs(dy) * GESTURE.touchGain)) {
        startY = null;
        onSwitch(target);
      }
    } else if (vertical.active) {
      vertical.reset();
    }
  }

  function onTouchEnd() {
    startX = startY = null;
    vertical.reset();
    horizontal.reset();
  }

  function onMouseDown(event) {
    if (event.button === 0 && !event.target.closest(INTERACTIVE)) startX = event.clientX;
  }

  function onMouseMove(event) {
    if (startX === null || !(event.buttons & 1)) return;
    const dx = startX - event.clientX;
    if (Math.abs(dx) > GESTURE.dragStartPx) dragHorizontal(dx);
  }

  function onMouseUp() {
    startX = null;
    horizontal.reset();
  }

  const listeners = [
    ["wheel", onWheel], ["touchstart", onTouchStart], ["touchmove", onTouchMove], ["touchend", onTouchEnd],
    ["mousedown", onMouseDown], ["mousemove", onMouseMove], ["mouseup", onMouseUp],
  ];
  listeners.forEach(([type, handler]) => window.addEventListener(type, handler, { passive: true }));

  return () => listeners.forEach(([type, handler]) => window.removeEventListener(type, handler));
}
