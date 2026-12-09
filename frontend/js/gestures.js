// Overscroll gestures that move between the category and term pages. They only *request* a switch
// via `onSwitch(phase)`; the controller decides what that means. Vertical only: pulling past the
// top of the categories opens the terms, pushing past the bottom of the terms returns.
import {GESTURE, Phase} from "./config.js";

/** Elastic pull along the vertical axis: the canvas follows the gesture and snaps back on release. */
class Pull {
    constructor(canvas, signFor) {
        this.canvas = canvas;
        this.signFor = signFor;
        this.value = 0;
        this.timer = 0;
    }

    get active() {
        return this.value > 0;
    }

    // CSS draws the pull (see settings.css): script only reports how far (0..1) and which way.
    render() {
        const {classList, style} = this.canvas;
        classList.toggle("pulling", this.value > 0);
        if (this.value > 0) {
            style.setProperty("--pull", String(Math.min(this.value / GESTURE.pullThreshold, 1)));
            style.setProperty("--pull-dir", String(this.signFor()));
        }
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

export function installGestures({canvas, getPhase, isLocked, onSwitch}) {
    const vertical = new Pull(canvas, () => (getPhase() === Phase.TERMS ? -1 : 1));
    let startY = null;

    const verticalTarget = () => (getPhase() === Phase.TERMS ? Phase.CATEGORIES : Phase.TERMS);

    // direction -1: pulling up at the top of categories; +1: pushing down at the bottom of terms
    function atVerticalEdge(direction) {
        const max = document.documentElement.scrollHeight - window.innerHeight;
        return getPhase() === Phase.TERMS
            ? direction > 0 && window.scrollY >= max - GESTURE.edgeTolerancePx
            : direction < 0 && window.scrollY <= 0;
    }

    function onWheel(event) {
        if (getPhase() === Phase.GRAPH) return;
        if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) return; // sideways is not a page switch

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
        startY = event.touches[0].clientY;
    }

    function onTouchMove(event) {
        if (getPhase() === Phase.GRAPH || startY === null || isLocked()) return;
        const dy = event.touches[0].clientY - startY; // >0: finger moving down = scrolling up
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
        startY = null;
        vertical.reset();
    }

    const listeners = [["wheel", onWheel], ["touchstart", onTouchStart], ["touchmove", onTouchMove], ["touchend", onTouchEnd]];
    listeners.forEach(([type, handler]) => window.addEventListener(type, handler, {passive: true}));

    return () => listeners.forEach(([type, handler]) => window.removeEventListener(type, handler));
}
