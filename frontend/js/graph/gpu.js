// Renderer factory: WebGPU when the browser has it, otherwise three's own WebGL 2 backend
// (WebGPURenderer falls back by itself), otherwise the classic WebGLRenderer.
// Add ?gl to the page URL to force the classic WebGLRenderer, ?webgl2 to force WebGPURenderer's
// WebGL 2 backend (handy for comparing the three paths).
import * as THREE from "../../vendor/three/three.module.js";

let webgpuModule = null;

export function loadWebGPU() {
    webgpuModule ||= import("../../vendor/three/three.webgpu.js");
    return webgpuModule;
}

/**
 * @param {{canvas?: HTMLCanvasElement}} [options]
 * @returns {Promise<{renderer: object, backend: "webgpu"|"webgl2"|"webgl"}>}
 */
export async function createGpuRenderer({canvas} = {}) {
    const flags = new URLSearchParams(location.search);
    const options = {antialias: true, alpha: true, ...(canvas ? {canvas} : {})};
    if (!flags.has("gl")) {
        try {
            const {WebGPURenderer} = await loadWebGPU();
            const renderer = new WebGPURenderer({...options, forceWebGL: flags.has("webgl2")});
            await renderer.init();
            return {
                renderer,
                backend: Reflect.get(renderer.backend ?? {}, "isWebGPUBackend") ? "webgpu" : "webgl2",
            };
        } catch (error) {
            console.warn("WebGPURenderer unavailable, using WebGLRenderer.", error);
        }
    }
    return {renderer: new THREE.WebGLRenderer(/** @type {any} */ (options)), backend: "webgl"};
}
