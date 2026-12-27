# Third-party notices

Each component retains its own license. Preserve the accompanying texts and notices when redistributing these components. Their licenses do not cover unrelated project code.

## Franka Emika Panda

The [model description](../assets/panda/README.md) records the derivation from [franka_description](https://github.com/frankaemika/franka_ros/tree/develop/franka_description). The bundled MJCF and meshes include the [Apache License 2.0](../assets/panda/LICENSE). EmbodiedSim builds the tabletop and additional cameras in memory in `src/physics/panda_scene.py`.

## Web interface

- [Three.js](https://threejs.org/) and OrbitControls in the orbit camera bundle: [MIT license](../src/web/LICENSE.three).
- [Lucide](https://lucide.dev/) icons in the camera controls and inline SVG from lucide-static 0.468.0: [ISC license and Feather attribution](../src/web/LICENSE.lucide). Portions derived from Feather are identified as MIT.

The CLI separately obtains uv, Python and [runtime dependencies](../requirements.lock), including MuJoCo, NumPy, OpenCV, Pillow and MCP. Their installed distributions are not bundled in the npm archive. Review their licenses before redistributing an installed runtime.
