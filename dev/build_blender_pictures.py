#!/usr/bin/env python3
"""Build the 3D visual exporter page's pictures (docs/wiki/blender.md) from the exporter's own files.

Every picture is a file the exporter wrote for ernie's L_Insula simulation (GSN-HydroCel-185, pairs
E034-E020 and E095-E070, TI), rendered headless by Blender in the site's look: the head light glass,
the electrodes the exporter placed (10 mm across, 6 mm tall) in the site's blue and yellow, a quiet
dark ground, one camera language and one size. Run it with SimNIBS's Python, which runs the
exporters (``tit.blender``); Blender runs this same file for the renders::

    simnibs_python dev/build_blender_pictures.py \\
        --ernie  <project>/derivatives/SimNIBS/sub-ernie \\
        --aseg   <project>/derivatives/fastsurfer/sub-ernie/mri/aparc.DKTatlas+aseg.deep.nii.gz \\
        --blender /Applications/Blender.app/Contents/MacOS/Blender \\
        --work /tmp/blender-pictures  [export] [render]

``--ernie`` holds ``m2m_ernie`` and ``Simulations/L_Insula``; it is only read: the script builds a
project in ``--work`` whose folders link to its files, and the exporters write there. ``--aseg`` is
the FastSurfer segmentation the sub-cortical export meshes. The exporters need ``trimesh`` and
``numpy-stl``, which SimNIBS's Python lacks: put them on ``PYTHONPATH`` (``pip install --target <dir>
trimesh numpy-stl``). Then ``save`` (the renders as WebP) and ``posters`` (the two
GLBs' posters, drawn by the page's model-viewer) need Pillow and Playwright instead: ``uv run --no-project
--with pillow --with playwright python dev/build_blender_pictures.py <same arguments> save posters``. The site's
set was built with SimNIBS 4.6 and Blender 5.1. Not wired into CI: the pictures are committed.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/assets/imgs/blender"
SID, SIM = "ernie", "L_Insula"
PAIRS = (("E034", "E020"), ("E095", "E070"))
#: FreeSurfer's left and right ids of each structure, exported one structure at a time so each has its colour.
SUBCORTICAL = {"thalamus": ((10, 49), (0.86, 0.45, 0.42)), "caudate": ((11, 50), (0.47, 0.66, 0.86)),
               "putamen": ((12, 51), (0.56, 0.76, 0.56)), "hippocampus": ((17, 53), (0.90, 0.76, 0.46))}
APART = "lh.insula"  # the region the picture lifts out: L_Insula's target
SIZE = (1200, 900)  # the guide's picture size (build_site_pictures.GUIDE_SIZE)
PAGE_BG = (0x16, 0x18, 0x1C)
GLASS_RGB = (0.90, 0.88, 0.86)
CORTEX_RGB = (0.80, 0.79, 0.77)
PAIR_RGB = ((0x5B / 255, 0x8F / 255, 0xF9 / 255), (0xF2 / 255, 0xB8 / 255, 0x07 / 255))
NET_RGB = (0.62, 0.64, 0.68)


# ---------------------------------------------------------------------------
# 1. Export (SimNIBS's Python)
# ---------------------------------------------------------------------------
def mirror(src: Path, dest: Path) -> None:
    """``dest`` with ``src``'s folders and a link to each of its files, so writes stay in ``dest``."""
    for folder, _, files in os.walk(src):
        here = dest / Path(folder).relative_to(src)
        here.mkdir(parents=True, exist_ok=True)
        for f in files:
            if not (here / f).exists() and f != ".DS_Store":
                (here / f).symlink_to(Path(folder) / f)


def export(args) -> None:
    os.environ["TIT_NO_TELEMETRY"] = "1"
    os.environ["TIT_BLENDER_BIN"] = str(args.blender)
    project = args.work / "project"
    subject = project / "derivatives/SimNIBS/sub-ernie"
    mirror(args.ernie / "m2m_ernie", subject / "m2m_ernie")
    mirror(args.ernie / "Simulations" / SIM, subject / "Simulations" / SIM)
    sys.path.insert(0, str(ROOT))
    from tit.blender import (MontageConfig, RegionConfig, SubcorticalConfig, VectorConfig, run_montage,
                             run_regions, run_subcortical, run_vectors)
    from tit.paths import get_path_manager

    get_path_manager(str(project))
    exports = project / "derivatives/ti-toolbox/visual_exports/sub-ernie"
    # Both formats with the intermediate meshes, as the app runs them; every region, so one can be lifted out.
    # An export already in --work is kept: the PLY and vector exports take minutes each.
    for fmt in ("stl", "ply"):
        if not (exports / SIM / fmt / f"cortical_{fmt}s/whole_gm.{fmt}").is_file():
            run_regions(RegionConfig(subject_id=SID, simulation_name=SIM, format=fmt, keep_meshes=True))
    if not (exports / SIM / "vectors/TI.ply").is_file():
        # Longer, wider arrows than the app's defaults (1 and 1), so that they show on a whole cortex.
        run_vectors(VectorConfig(subject_id=SID, simulation_name=SIM, count=10_000, length_scale=8, vector_width=4))
    for full in (False, True):
        folder = exports / ("montage_net" if full else "montage_only")
        if (folder / "ernie_electrodes_GSN-HydroCel-185.blend").is_file():
            continue
        try:
            run_montage(MontageConfig(subject_id=SID, simulation_name=SIM, show_full_net=full, output_dir=str(folder)))
        except subprocess.CalledProcessError:
            # shortcut: the publication scene's last step sets Blender 4.4's EEVEE name (the image ships 4.4),
            # which Blender 5 refuses; the pictures need only the placement before it, so they go on with it.
            if not (folder / "ernie_electrodes_GSN-HydroCel-185.blend").is_file():
                raise
    for labels, _ in SUBCORTICAL.values():  # geometry only: each structure wears its own colour
        run_subcortical(SubcorticalConfig(subject_id=SID, nifti_path=str(args.aseg), labels=list(labels)))


# ---------------------------------------------------------------------------
# 2. Render (Blender runs this file: blender -b --python <this> -- <shots.json>)
# ---------------------------------------------------------------------------
def shots(work: Path) -> list[dict]:
    """Each picture: its meshes with a look each, and a camera (azimuth 0 from the front, 90 from the
    left, raised ``el`` degrees; ``zoom`` above 1 comes closer to ``target``, else the meshes' middle)."""
    ex = work / "project/derivatives/ti-toolbox/visual_exports/sub-ernie"
    stl, ply = ex / SIM / "stl/cortical_stls", ex / SIM / "ply/cortical_plys"
    structures = [str(ex / "sub-cortical" / f"subcortical_labels_{a}_{b}_raw.stl") for (a, b), _ in SUBCORTICAL.values()]
    side = {"az": 90, "el": 8}
    hero = {"az": 38, "el": 14, "zoom": 0.9}

    def montage(folder):
        return [{"blend": str(ex / folder / "ernie_electrodes_GSN-HydroCel-185.blend")},
                {"file": str(ex / folder / "gm.stl"), "look": "cortex"}]

    insula = {"file": str(ply / "regions" / f"{APART}.ply"), "look": "field", "move": [-20, 0, -62]}
    return [
        {"name": "regions-stl", "meshes": [{"file": str(stl / "whole_gm.stl"), "look": "cortex"}], "camera": side},
        {"name": "regions-ply", "meshes": [{"file": str(ply / "whole_gm.ply"), "look": "field"}], "camera": side},
        {"name": "regions-apart", "camera": side,
         "meshes": [{"file": str(p), "look": "cortex"} for p in sorted((stl / "regions").glob("*.stl"))
                    if p.stem != APART] + [insula]},
        {"name": "vectors", "camera": side, "meshes": [{"file": str(stl / "whole_gm.stl"), "look": "cortex"},
                                                     {"file": str(ex / SIM / "vectors/TI.ply"), "look": "field"}]},
        {"name": "vectors-close", "camera": {**side, "zoom": 2.4, "target": [str(ply / "regions" / f"{APART}.ply")]},
         "meshes": [{"file": str(stl / "whole_gm.stl"), "look": "cortex"},
                    {"file": str(ex / SIM / "vectors/TI.ply"), "look": "field"}]},
        {"name": "montage-only", "camera": hero, "meshes": montage("montage_only")},
        {"name": "montage-net", "camera": hero, "meshes": montage("montage_net")},
        {"name": "subcortical", "camera": {"az": 20, "el": 50, "zoom": 1.5, "target": structures},
         "meshes": [{"blend": str(ex / "montage_only/ernie_electrodes_GSN-HydroCel-185.blend")}]
         + [{"file": f, "look": name} for f, name in zip(structures, SUBCORTICAL)]},
    ]


def render(shot_path: str, out: str) -> None:
    import bpy
    from mathutils import Vector

    pair_of = {e: i for i, pair in enumerate(PAIRS) for e in pair}

    def material(name, rgb=None, glass=False, field=False):
        mat = bpy.data.materials.new(name)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value = 0.55
        if rgb:
            bsdf.inputs["Base Color"].default_value = (*rgb, 1)
        if field:  # the PLY's own colours, as the page's tutorial wires them
            attr = nodes.new("ShaderNodeVertexColor")
            attr.layer_name = "Col"
            links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
        if glass:  # clear where the skin faces the camera, milky at its edge
            facing = nodes.new("ShaderNodeLayerWeight")
            ramp = nodes.new("ShaderNodeMapRange")
            ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.04, 0.5
            links.new(facing.outputs["Facing"], ramp.inputs["Value"])
            links.new(ramp.outputs["Result"], bsdf.inputs["Alpha"])
            bsdf.inputs["Roughness"].default_value = 0.35
            bsdf.inputs["Emission Color"].default_value = (*rgb, 1)
            bsdf.inputs["Emission Strength"].default_value = 0.25
        return mat

    looks = {"cortex": material("cortex", CORTEX_RGB), "field": material("field", field=True),
             "glass": material("glass", GLASS_RGB, glass=True), "net": material("net", NET_RGB),
             **{f"pair{i}": material(f"pair{i}", rgb) for i, rgb in enumerate(PAIR_RGB)},
             **{name: material(name, rgb) for name, (_, rgb) in SUBCORTICAL.items()}}

    def outer_shell(obj):
        """Only the skin seen from outside: a face stays when a ray from it, along or against its normal
        or a little off it, leaves the head without meeting the skin again. The airways, sinuses and
        orbits are skin too, inside the head, and in glass they read as loose sheets."""
        import bmesh
        from mathutils.bvhtree import BVHTree

        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        tree = BVHTree.FromBMesh(bm)
        tilt = [Vector(t) for t in ((0, 0, 0), (0.3, 0, 0), (-0.3, 0, 0), (0, 0.3, 0), (0, -0.3, 0))]

        def escapes(face):
            c = face.calc_center_median()
            for n in (face.normal, -face.normal):
                for t in tilt:
                    d = (n + t).normalized()
                    if tree.ray_cast(c + d * 0.05, d)[0] is None:
                        return True
            return False

        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not escapes(f)], context="FACES")
        bm.to_mesh(obj.data)
        bm.free()
        return obj

    def dress(obj, look):
        obj.data.materials.clear()
        obj.data.materials.append(looks[look])

    for shot in json.loads(Path(shot_path).read_text()):
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        meshes = []
        for m in shot["meshes"]:
            if "blend" in m:  # the exporter's scalp and electrodes; its labels stay out of the picture
                with bpy.data.libraries.load(m["blend"], link=False) as (src, dst):
                    dst.objects = list(src.objects)
                for o in dst.objects:
                    if o is None or o.type != "MESH":
                        continue
                    bpy.context.scene.collection.objects.link(o)
                    if o.name == "Scalp":
                        o = outer_shell(o)
                    dress(o, "glass" if o.name.startswith("Scalp") else f"pair{pair_of[o.name]}" if o.name in pair_of
                          else "net")
                    meshes.append(o)
                continue
            importer = bpy.ops.wm.ply_import if m["file"].endswith(".ply") else bpy.ops.wm.stl_import
            importer(filepath=m["file"])
            o = bpy.context.selected_objects[0]
            o.location = Vector(m.get("move", (0, 0, 0)))
            dress(o, m["look"])
            meshes.append(o)
        bpy.context.view_layer.update()
        points = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        lo = Vector([min(p[i] for p in points) for i in range(3)])
        hi = Vector([max(p[i] for p in points) for i in range(3)])
        center, radius = (lo + hi) / 2, (hi - lo).length / 2
        cam = shot["camera"]
        if "target" in cam:  # the middle of these files' meshes
            corners = []
            for f in cam["target"]:
                (bpy.ops.wm.ply_import if f.endswith(".ply") else bpy.ops.wm.stl_import)(filepath=f)
                t = bpy.context.selected_objects[0]
                corners += [t.matrix_world @ Vector(c) for c in t.bound_box]
                bpy.data.objects.remove(t, do_unlink=True)
            center = sum(corners, Vector()) / len(corners)
        az, el = math.radians(cam["az"]), math.radians(cam["el"])
        view = Vector((-math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
        camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
        bpy.context.scene.collection.objects.link(camera)
        camera.data.lens = 85
        camera.data.clip_end = 5000
        fov = 2 * math.atan(camera.data.sensor_width / 2 / camera.data.lens) * SIZE[1] / SIZE[0]
        camera.location = center + view * (radius * 0.62 / math.sin(fov / 2) / cam.get("zoom", 1))
        camera.rotation_euler = (-view).to_track_quat("-Z", "Y").to_euler()
        scene = bpy.context.scene
        scene.camera = camera
        for name, energy, size, turn in (("key", 1.6e6, 300, (0.5, 0.0)), ("fill", 0.6e6, 500, (-0.9, -0.2)),
                                         ("rim", 1.0e6, 400, (3.0, 0.4))):
            light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
            light.data.energy, light.data.size = energy, size
            a = az + turn[0]
            d = Vector((-math.sin(a), math.cos(a), math.sin(el) + 0.6 + turn[1])).normalized()
            light.location = center + d * radius * 4
            light.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            scene.collection.objects.link(light)
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 96
        scene.cycles.use_denoising = True
        scene.render.film_transparent = True
        scene.render.resolution_x, scene.render.resolution_y = SIZE
        scene.view_settings.view_transform = "Standard"
        scene.world = scene.world or bpy.data.worlds.new("world")
        scene.world.color = (0.55, 0.55, 0.56)
        scene.render.filepath = str(Path(out) / f"{shot['name']}.png")
        bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# 3. Save, and the posters of the page's two 3D models (any Python with pillow and playwright)
# ---------------------------------------------------------------------------
def save(renders: Path, names: list[str]) -> None:
    """Each render on the page's ground, as WebP: the ground is the site's dark one, so a light glass head
    keeps its edge on the light theme too."""
    from PIL import Image

    for name in names:
        im = Image.open(renders / f"{name}.png").convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, (*PAGE_BG, 255)), im).convert("RGB")
        dest = OUT / f"{name}.webp"
        im.save(dest, "WEBP", quality=82, method=6)
        print(f"  -> {dest.name} {im.size[0]}x{im.size[1]} {dest.stat().st_size // 1024} KB")


#: The page's model-viewer (docs/wiki/blender.md), at the size its frame shows it (docs/_sass/_prose.scss).
VIEWER = """<!doctype html><body style="margin:0;background:none">
<script type="module" src="https://unpkg.com/@google/model-viewer@4.3.1/dist/model-viewer.min.js"
 integrity="sha384-cprcVQt7wbUl0xngF3PGP6yBB7n4/t+4AoAMG9biiMCGFiWOdzUH10Ie2COTqFNW" crossorigin="anonymous"></script>
<model-viewer src="/model.glb" interaction-prompt="none" style="width:800px;height:420px;background:transparent">
</model-viewer>"""


def posters() -> None:
    """What each model shows before anyone turns it, drawn by the page's own viewer, transparent."""
    import io

    from PIL import Image
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for glb in sorted(OUT.glob("*.glb")):
            page = browser.new_page(viewport={"width": 800, "height": 420}, device_scale_factor=2)
            page.route("http://poster.test/", lambda r: r.fulfill(body=VIEWER, content_type="text/html"))
            model = glb.read_bytes()  # one page per model, each done before the next starts
            page.route("http://poster.test/model.glb", lambda r: r.fulfill(body=model, content_type="model/gltf-binary"))
            page.goto("http://poster.test/")
            page.wait_for_function("document.querySelector('model-viewer')?.modelIsVisible", polling=500, timeout=120_000)
            page.wait_for_timeout(1500)
            png = page.locator("model-viewer").screenshot(omit_background=True)
            dest = OUT / f"{glb.stem}_poster.webp"
            Image.open(io.BytesIO(png)).save(dest, "WEBP", quality=82, method=6)
            print(f"  -> {dest.name} {dest.stat().st_size // 1024} KB")
        browser.close()


def main() -> None:
    if "bpy" in sys.modules:  # inside Blender
        render(*sys.argv[sys.argv.index("--") + 1:])
        return
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ernie", type=Path, required=True)
    ap.add_argument("--aseg", type=Path, required=True)
    ap.add_argument("--blender", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--only", nargs="*", default=[], help="pictures to render and save (default: all)")
    ap.add_argument("steps", nargs="*", help="export, render, save, posters (default: export render)")
    args = ap.parse_args()
    args.work = args.work.resolve()
    steps = set(args.steps) or {"export", "render"}
    if "export" in steps:
        export(args)
    renders = args.work / "renders"
    if "render" in steps:
        renders.mkdir(parents=True, exist_ok=True)
        todo = [s for s in shots(args.work) if not args.only or s["name"] in args.only]
        (args.work / "shots.json").write_text(json.dumps(todo, indent=1))
        subprocess.run([str(args.blender), "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                        __file__, "--", str(args.work / "shots.json"), str(renders)], check=True)
    if "save" in steps:
        save(renders, [s["name"] for s in shots(args.work) if not args.only or s["name"] in args.only])
    if "posters" in steps:
        posters()


if __name__ == "__main__":
    main()
