// Three.js prerequisite graph with 2D and depth-layered 3D views.
import {GRAPH, REDUCED_MOTION, STATUS_LABELS} from "../config.js";
import {el} from "../dom.js";
import {describeGroups, shortName} from "../model.js";
import {palette} from "../theme.js";
import {loadGraphRenderer, warmGraph} from "./warmup.js";

// Start downloading three.js, compiling shaders and loading the label font as soon as the app loads,
// so the first click on "Prerequisite graph" finds everything hot.
warmGraph();

export class GraphView {
    constructor(root, {onBack, getPrefs, onPin, onExclude}) {
        this.root = root;
        this.onBack = onBack;
        this.getPrefs = getPrefs;
        this.onPin = onPin;
        this.onExclude = onExclude;
        this.mode = "2d";
        this.token = 0;
        this.renderer = null;
        this.host = null;
        this.actions = null;
        this.modeButtons = new Map();
        this.zoomReadout = null;
        this.selected = null;
        root.addEventListener("wheel", (event) => this.#onWheel(event), {
            capture: true,
            passive: false,
        });
    }

    open(data) {
        const token = ++this.token;
        const groups = describeGroups(data.courses);
        this.#mountChrome();

        return this.#boot(token, data, groups);
    }

    async #boot(token, data, groups) {
        const frame = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
        try {
            const [{ThreeGraphRenderer}] = await Promise.all([loadGraphRenderer(), frame()]);
            if (token !== this.token) return;
            const renderer = await ThreeGraphRenderer.create(this.host, data, groups, {
                mode: this.mode,
                getPrefs: this.getPrefs,
                onSelect: (id) => {
                    this.renderer?.select(id);
                    this.selected = this.renderer?.activeId ?? id;
                    this.#renderActions();
                },
                onClear: () => {
                    this.renderer?.clearSelection();
                    this.selected = this.renderer?.activeId ?? null;
                    this.#renderActions();
                },
            });
            if (token !== this.token) {
                renderer.destroy();
                return;
            }   // closed while the GPU was starting
            this.renderer = renderer;
        } catch (error) {
            if (token !== this.token) return;
            console.error("Could not initialize the Three.js graph renderer.", error);
            this.host.textContent = "The prerequisite graph needs a browser with WebGL 2 support.";
            this.host.classList.remove("booting");
            return;
        }
        this.host.classList.remove("booting");
        if (!REDUCED_MOTION) {
            this.host.classList.add("revealing");
            this.host.addEventListener("animationend", () => this.host?.classList.remove("revealing"), {once: true});
        }
        this.#updateModeButtons();
        await new Promise((done) => requestAnimationFrame(done));
    }

    close() {
        this.token++;
        this.renderer?.destroy();
        this.renderer = null;
        this.host = null;
        this.actions = null;
        this.selected = null;
        this.modeButtons.clear();
        this.root.replaceChildren();
    }

    update(data) {
        this.renderer?.update(data);
        this.selected = this.renderer?.activeId ?? null;
        this.#renderActions();
    }

    #mountChrome() {
        const back = el("button", {
            attrs: {id: "graphBack", type: "button"},
            text: "← Back to categories",
        });
        back.addEventListener("click", () => this.onBack());

        this.host = el("div", {class: "booting", attrs: {id: "graphRenderer"}});
        this.selected = null;
        this.root.replaceChildren(
            back,
            this.#buildModeControls(),
            this.host,
            this.#buildHud(),
            this.#buildActions(),
        );
    }

    #buildModeControls() {
        const controls = el("div", {
            attrs: {id: "graphModes", role: "group", "aria-label": "Graph dimension"},
        });
        for (const [mode, label] of [["2d", "2D"], ["3d", "3D"]]) {
            const button = el("button", {
                attrs: {
                    type: "button",
                    "data-mode": mode,
                    "aria-pressed": String(mode === this.mode),
                },
                text: label,
            });
            button.addEventListener("click", () => {
                if (!this.renderer || this.mode === mode) return;
                this.mode = mode;
                this.renderer.setMode(mode);
                this.#updateModeButtons();
            });
            controls.append(button);
            this.modeButtons.set(mode, button);
        }
        return controls;
    }

    #updateModeButtons() {
        for (const [mode, button] of this.modeButtons) {
            button.setAttribute("aria-pressed", String(mode === this.mode));
            button.classList.toggle("active", mode === this.mode);
        }
    }

    #buildHud() {
        const button = (label, text, attrs) => el("button", {
            attrs: {type: "button", "aria-label": label, ...attrs},
            text,
        });
        this.zoomReadout = el("span", {attrs: {id: "mapZoom"}});
        const hud = el("div", {attrs: {id: "mapHud"}}, [
            button("Zoom in", "+", {"data-z": GRAPH.zoomInFactor}),
            this.zoomReadout,
            button("Zoom out", "−", {"data-z": GRAPH.zoomOutFactor}),
            button("Fit all", palette().fitLabel, {"data-fit": "1"}),
        ]);
        hud.addEventListener("click", (event) => {
            const target = event.target;
            if (!(target instanceof Element)) return;
            const btn = target.closest("button");
            if (!btn || !this.renderer) return;
            if (btn.dataset.fit) this.renderer.fit();
            else this.renderer.zoomBy(Number(btn.dataset.z));
        });
        this.host.addEventListener("graphzoom", (event) => {
            this.zoomReadout.textContent = `${event.detail.zoom}%`;
        });
        return hud;
    }

    #buildActions() {
        const bar = el("div", {
            attrs: {id: "graphActions", role: "group", "aria-label": "Course actions"},
        });
        bar.hidden = true;
        bar.addEventListener("click", (event) => {
            const target = event.target;
            if (!(target instanceof Element)) return;
            const btn = target.closest("button[data-graph-act]");
            if (!btn || !this.selected) return;
            if (btn.dataset.graphAct === "pin") this.onPin(bar);
            else this.onExclude(bar);
        });
        this.actions = bar;
        return bar;
    }

    #renderActions() {
        const bar = this.actions;
        const course = this.renderer?.getCourse(this.selected);
        if (!bar || !course) {
            if (bar) bar.hidden = true;
            return;
        }
        const {pins, excludes} = this.getPrefs();
        const pinned = course.id in pins;
        const excluded = excludes.has(course.id);
        bar.dataset.id = course.id;
        bar.dataset.term = course.term || "";

        const name = shortName(course.name);
        const info = el("div", {class: "graph-actions-info"}, [
            el("strong", {text: course.display_id || course.id}),
            el("span", {
                text: [name, course.term ? `Term ${course.term}` : STATUS_LABELS[course.status]].filter(Boolean).join(" · "),
            }),
        ]);
        const button = (act, text, active) => el("button", {
            class: ["graph-act", active && "active"],
            attrs: {
                type: "button",
                "data-graph-act": act,
                "aria-pressed": String(active),
            },
            text,
        });

        const buttons = [];
        if (course.status !== "passed" && course.status !== "failed" && course.status !== "unavailable") {
            buttons.push(button("pin", pinned ? "Unpin" : "Pin", pinned));
        }
        if (course.status !== "passed" && course.status !== "failed") {
            buttons.push(button("exclude", excluded ? "Allow" : "Exclude", excluded));
        }
        bar.replaceChildren(info, ...buttons);
        bar.hidden = false;
    }

    #onWheel(event) {
        if (!this.renderer) return;
        event.preventDefault();
        const mouseWheel = event.deltaMode === 1 ||
            (event.deltaX === 0 && Number.isInteger(event.deltaY) && Math.abs(event.deltaY) >= 100);
        const trackpad = !event.ctrlKey && !mouseWheel;
        if (!trackpad) return;
        event.stopPropagation();
        this.renderer.panByPixels(event.deltaX, event.deltaY);
    }
}
