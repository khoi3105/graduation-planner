// Front-end warm-up for the 3D/2D graph. The first open of the graph used to pay for, in one go:
// downloading + parsing three.js, compiling shaders, loading the label fonts and the first layout.
// Call warmGraph() once at app start (before the first plan arrives); it runs in idle time, never
// blocks input, and every step is optional. openGraph() then finds everything hot.
//
//   import { warmGraph, loadGraphRenderer } from "./graph/warmup.js";
//   warmGraph();                                   // at start-up
//   const { ThreeGraphRenderer } = await loadGraphRenderer();   // instead of a bare import()

let modulesPromise = null;
let warmed = false;

/** One shared dynamic import, so warm-up and the real open never fetch twice. */
export function loadGraphRenderer() {
    const imports = /** @type {Promise<unknown>[]} */ ([
        import("../../vendor/three/three.module.js"),
        import("./three-renderer.js"),
        import("./layout.js"),
        import("./gpu.js").then((gpu) =>
            gpu
                .loadWebGPU()
                .catch(() => null)
                .then(() => gpu),
        ),
    ]);
    modulesPromise ||= Promise.all(imports).then(([three, renderer, layout, gpu]) => ({
        THREE: /** @type {typeof import("../../vendor/three/three.module.js")} */ (three),
        .../** @type {typeof import("./three-renderer.js")} */ (renderer),
        .../** @type {typeof import("./layout.js")} */ (layout),
        .../** @type {typeof import("./gpu.js")} */ (gpu),
    }));
    return modulesPromise;
}

const idle = (fn) =>
    window.requestIdleCallback
        ? window.requestIdleCallback(fn, {timeout: 1500})
        : setTimeout(fn, 60);

/** Compile every material/geometry kind the renderer uses on a throw-away 1x1 context. */
async function precompile({THREE, createGpuRenderer}) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const {renderer: gl} = await createGpuRenderer({canvas}); // same backend the graph will use
    try {
        const scene = new THREE.Scene();
        const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 10);
        cam.position.z = 5;
        const swatch = document.createElement("canvas");
        swatch.width = swatch.height = 4;
        const ctx = swatch.getContext("2d");
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, 4, 4);
        const tex = new THREE.CanvasTexture(swatch);
        tex.colorSpace = THREE.SRGBColorSpace; // same as makeLabel / makeNameBlock
        tex.anisotropy = 8;
        const mats = [
            new THREE.MeshBasicMaterial({color: 0x111111, side: THREE.BackSide}),
            new THREE.MeshBasicMaterial({
                color: 0xffffff,
                transparent: true,
                opacity: 0.5,
                depthWrite: false,
            }),
            new THREE.LineBasicMaterial({
                color: 0x111111,
                transparent: true,
                opacity: 0.5,
            }),
            new THREE.SpriteMaterial({
                map: tex,
                transparent: true,
                depthTest: false,
            }),
            new THREE.SpriteMaterial({
                map: tex,
                transparent: true,
                depthTest: true,
            }),
        ];
        const shape = new THREE.Shape().moveTo(0, 0).lineTo(1, 0).lineTo(0, 1);
        const geos = [
            new THREE.SphereGeometry(0.1, 8, 6),
            new THREE.BoxGeometry(0.1, 0.1, 0.1),
            new THREE.ExtrudeGeometry(shape),
            new THREE.TubeGeometry(
                new THREE.QuadraticBezierCurve3(
                    new THREE.Vector3(),
                    new THREE.Vector3(0.5, 0.5, 0),
                    new THREE.Vector3(1, 0, 0),
                ),
                4,
                0.01,
                4,
            ),
            new THREE.ConeGeometry(0.05, 0.1, 6),
        ];
        for (const m of mats.slice(0, 3))
            for (const g of geos) scene.add(new THREE.Mesh(g, m));
        scene.add(
            new THREE.Line(
                new THREE.BufferGeometry().setFromPoints([
                    new THREE.Vector3(),
                    new THREE.Vector3(1, 1, 0),
                ]),
                mats[2],
            ),
        );
        scene.add(new THREE.Sprite(mats[3]), new THREE.Sprite(mats[4]));
        await (gl.compileAsync
            ? gl.compileAsync(scene, cam)
            : gl.compile(scene, cam));
        gl.render(scene, cam); // also uploads the texture and warms the driver's pipeline cache
        scene.traverse((o) => o.geometry?.dispose());
        mats.forEach((m) => m.dispose());
        tex.dispose();
    } finally {
        gl.dispose();
        gl.forceContextLoss?.();
    }
}

export function warmGraph() {
    if (warmed) return;
    warmed = true;
    // 1. network + parse, as early as possible
    const loading = loadGraphRenderer().catch(() => null);
    // 2. label fonts (the name blocks are rasterised once, so a late font means a re-draw)
    document.fonts?.load(
        "800 38px " + (getComputedStyle(document.body).fontFamily || "sans-serif"),
    );
    // 3. shaders, geometry, GPU pipeline - in idle time so it never delays the first paint
    loading.then(
        (mods) =>
            mods &&
            idle(() =>
                precompile(mods).catch(() => {
                    /* no GPU: ignore */
                }),
            ),
    );
}
