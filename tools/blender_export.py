"""Export a Blender file as a GLB that blood-3d reads whole.

Without a window, once:
    blender -b art/robot.blend -P tools/blender_export.py -- art/robot.glb [--collection NAME]
In an open Blender, after every save (run it from the Text Editor or with -P on start):
    blender art/robot.blend -P tools/blender_export.py
The GLB then sits beside the .blend, and `blood-3d view` or `blood-3d watch` shows it at once.
"""
import os
import sys

import bpy


def export(path, collection="", images="AUTO"):
    path = os.path.abspath(path)
    # Write beside the target and rename, so that a watching program never sees half a file.
    stem, ext = os.path.splitext(path)
    part = (stem if ext.lower() == ".glb" else path) + ".part.glb"
    bpy.ops.export_scene.gltf(
        filepath=part, export_format="GLB", export_yup=True, export_apply=True,
        export_animations=True, export_animation_mode="ACTIONS", export_force_sampling=True,
        export_skins=True, export_morph=False, export_image_format=images, export_image_quality=90,
        export_draco_mesh_compression_enable=False, export_cameras=False, export_lights=False,
        **({"collection": collection} if collection else {}),
    )
    os.replace(part, path)
    print(f"exported {path}")


@bpy.app.handlers.persistent
def after_save(*_):
    export(os.path.splitext(bpy.data.filepath)[0] + ".glb")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if args:
        out, collection, i = "", "", 0
        while i < len(args):
            if args[i] == "--collection":
                if i + 1 >= len(args):
                    sys.exit("--collection needs a name")
                collection, i = args[i + 1], i + 2
            elif not out:
                out, i = args[i], i + 1
            else:
                sys.exit(f"unexpected argument: {args[i]}")
        if not out:
            sys.exit("name the .glb to write after --")
        export(out, collection)
    elif bpy.app.background:
        sys.exit("name the .glb to write after --")
    else:
        bpy.app.handlers.save_post.append(after_save)
