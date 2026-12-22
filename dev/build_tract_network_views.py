"""Draw the network pages' three steps and rotating video from one saved Networks scene::

    blender -b network.blend --python-exit-code 1 --python dev/build_tract_network_views.py -- steps OUT_DIR
    blender -b network.blend --python-exit-code 1 --python dev/build_tract_network_views.py -- video OUT_DIR [FIRST LAST]

``network.blend`` is a TI_max scene the 3D visual exporter saved (**Export .blend**). ``steps`` writes
``step-regions.png``, ``step-network.png`` and ``step-field.png``, all from above: the regions a network
joins, its streamlines colored by direction, and TI_max on the same streamlines with the electrodes.
``video`` writes frames ``0000.png`` to ``0239.png`` of one full turn: direction colors for the first
half, TI_max for the second, fading back so the loop has no seam. FIRST and LAST split it over processes.

The scalp is cut to a cap above the brow before anything is drawn: a turn would show the face's profile.
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

FRAMES, FADE = 240, 24
CENTRE = Vector((0.0, 28.0, 48.0))
#: As ``tit.blender.tract_scene.DIVERGING_STRENGTH``, the exporter's emission for direction colors.
DIRECTION_STRENGTH = 0.95


def cut_face() -> None:
    """Keep the scalp above a plane that rises from the nape, past the electrodes, to the hairline."""
    mesh = bpy.data.objects["Scalp"].data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.bisect_plane(
        bm,
        geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=(0, 40, 28),
        plane_no=Vector((0, -0.72, 1)).normalized(),
        clear_inner=True,
    )
    bm.to_mesh(mesh)
    bm.free()


def direction_mix():
    """The socket that turns the fibres from direction colors (0) to the scene's TI_max (1)."""
    tree = bpy.data.materials["Fibres"].node_tree
    new, link = tree.nodes.new, tree.links.new
    field = tree.nodes["Emission"].outputs[0]
    tangent = new("ShaderNodeAttribute")
    tangent.attribute_name = "tangent"
    absolute = new("ShaderNodeVectorMath")
    absolute.operation = "ABSOLUTE"
    square = new("ShaderNodeVectorMath")
    square.operation = "MULTIPLY"
    glow = new("ShaderNodeEmission")
    glow.inputs[1].default_value = DIRECTION_STRENGTH
    mix = new("ShaderNodeMixShader")
    link(tangent.outputs["Vector"], absolute.inputs[0])
    link(absolute.outputs[0], square.inputs[0])
    link(absolute.outputs[0], square.inputs[1])
    link(square.outputs[0], glow.inputs[0])
    link(glow.outputs[0], mix.inputs[1])
    link(field, mix.inputs[2])
    link(mix.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return mix.inputs[0]


def render(path: str, size: int, samples: int) -> None:
    scene = bpy.context.scene
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.eevee.taa_render_samples = samples
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def steps(out: str, mix) -> None:
    objects = bpy.data.objects
    camera = objects["Camera_superior"]
    camera.data.ortho_scale *= 0.84
    camera.location.y = 18.0  # the brain and cap, centred
    bpy.context.scene.camera = camera
    stimulation = ["TIShell", *(o.name for o in objects if o.name.startswith("Electrode_"))]
    for name, fibres, field in (("regions", False, False), ("network", True, False), ("field", True, True)):
        objects["Fibres"].hide_render = not fibres
        for other in stimulation:
            objects[other].hide_render = not field
        mix.default_value = float(field)
        render(os.path.join(out, f"step-{name}.png"), 1200, 32)


def video(out: str, mix, first: int, last: int) -> None:
    scene = bpy.context.scene
    pivot = bpy.data.objects.new("Pivot", None)
    camera = bpy.data.objects.new("Turn", bpy.data.cameras.new("Turn"))
    for thing in (pivot, camera):
        scene.collection.objects.link(thing)
    pivot.location = CENTRE
    camera.parent = pivot
    camera.data.lens, camera.data.clip_end = 60, 5000.0
    towards = Vector((0, -1, 0.32)).normalized()
    camera.location = towards * 400
    camera.rotation_euler = (-towards).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    half = FRAMES // 2
    for frame in range(first, last + 1):
        pivot.rotation_euler = (0, 0, 2 * math.pi * frame / FRAMES)
        into, back = (frame - (half - FADE)) / FADE, (FRAMES - frame) / FADE
        mix.default_value = max(0.0, min(1.0, into, back))
        render(os.path.join(out, f"{frame:04d}.png"), 800, 16)


def main(argv: list[str]) -> None:
    kind, out = argv[0], argv[1]
    cut_face()
    mix = direction_mix()
    if kind == "steps":
        steps(out, mix)
    else:
        first, last = (int(a) for a in argv[2:4]) if len(argv) > 2 else (0, FRAMES - 1)
        video(out, mix, first, last)


main(sys.argv[sys.argv.index("--") + 1 :])
