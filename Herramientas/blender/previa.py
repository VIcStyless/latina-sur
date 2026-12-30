"""Vista rapida de celdas ya empaquetadas, sin abrir Unreal: sirve para repasar la geometria mientras el editor o el juego estan ocupados.
Los colores son aproximados. Las caras que miran al reves no se dibujan, igual que en el juego.

  blender.exe -b --python Herramientas/blender/previa.py -- <carpeta de celdas> <carpeta de salida> <radio en m> <celdas,con,comas> nombre:x,y,z,giro,cabeceo,campo ...

x, y, z en cm del juego (el ojo de la camara); giro y cabeceo en grados del juego; campo, en grados.
"""
import json
import math
import os
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

A = sys.argv[sys.argv.index("--") + 1:]
CELDAS, SALE, RADIO, NOMBRES, VISTAS = Path(A[0]), Path(A[1]), float(A[2]), A[3].split(","), A[4:]
SALE.mkdir(parents=True, exist_ok=True)
ojos = np.array([[float(x) for x in v.split(":")[1].split(",")] for v in VISTAS])

bpy.ops.wm.read_factory_settings(use_empty=True)
esc = bpy.context.scene
col = esc.collection


def lee(f):
    b = f.read_bytes()
    n = struct.unpack("<I", b[4:8])[0]
    d = json.loads(b[8:8 + n].decode("utf-8"))
    return d, b, (8 + n + 15) // 16 * 16


MAT = {}
LISOS = {"fachada": (200, 176, 150), "cubierta": (150, 120, 104)}


def material(nombre):
    if nombre in MAT:
        return MAT[nombre]
    m = MAT[nombre] = bpy.data.materials.new(nombre)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    sal, mez, tr, geo = (t.nodes.new(x) for x in ("ShaderNodeOutputMaterial", "ShaderNodeMixShader", "ShaderNodeBsdfTransparent", "ShaderNodeNewGeometry"))
    base = "".join(nombre.split("suelo_")[-1:]) if nombre.startswith("suelo_") else nombre
    if nombre in ("luz", "luz_suave"):
        s = t.nodes.new("ShaderNodeEmission")
        s.inputs["Strength"].default_value = 6 if nombre == "luz" else 1.5
        entra = s.inputs["Color"]
    else:
        s = t.nodes.new("ShaderNodeBsdfPrincipled")
        s.inputs["Roughness"].default_value = .12 if nombre in ("vidrio", "vidrio_claro", "cristal", "suelo_agua") else .3 if nombre in ("acero", "azulejo") else .75
        s.inputs["Metallic"].default_value = .8 if nombre in ("acero", "galvanizado") else 0
        entra = s.inputs["Base Color"]
    if nombre in LISOS:
        entra.default_value = (*[(x / 255) ** 2.2 for x in LISOS[nombre]], 1)
    else:
        a = t.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Col"
        t.links.new(a.outputs["Color"], entra)
        if nombre == "cristal":
            s.inputs["Alpha"].default_value = .22
    t.links.new(geo.outputs["Backfacing"], mez.inputs[0])
    t.links.new(s.outputs[0], mez.inputs[1])
    t.links.new(tr.outputs[0], mez.inputs[2])
    t.links.new(mez.outputs[0], sal.inputs[0])
    return m


def malla(x, b, i0):
    nv, nt, p = x["vertices"], x["triangulos"], i0 + x["inicio"]
    v = np.frombuffer(b, "<f4", nv * 3, p).reshape(-1, 3) / 100 * (1, -1, 1)
    p += nv * 24 + nv * 8 * x["uvs"]
    c = np.frombuffer(b, "u1", nv * 4, p).reshape(-1, 4) / 255
    p += nv * 4
    f = np.frombuffer(b, "<i4", nt * 3, p).reshape(-1, 3)
    p += nt * 12
    k = np.frombuffer(b, "u1", nt, p)
    m = bpy.data.meshes.new(x["nombre"])
    m.vertices.add(nv)
    m.vertices.foreach_set("co", v.astype("f4").ravel())
    m.loops.add(nt * 3)
    m.loops.foreach_set("vertex_index", f.astype("i4").ravel())
    m.polygons.add(nt)
    m.polygons.foreach_set("loop_start", np.arange(0, nt * 3, 3, "i4"))
    m.polygons.foreach_set("material_index", k.astype("i4"))
    m.update(calc_edges=True)
    a = m.color_attributes.new("Col", "BYTE_COLOR", "POINT")
    a.data.foreach_set("color_srgb", c.astype("f4").ravel())
    for n in x["materiales"]:
        m.materials.append(material(n))
    return m


def cerca(q, r=0.0):
    return (np.linalg.norm(ojos[:, None, :2] - np.atleast_2d(q)[None, :, :2], axis=2) < (RADIO + r) * 100).any(0)


modelos, bm, im = lee(CELDAS / "modelos.lsc")
MODELOS, HECHOS = {x["nombre"].removeprefix("SM_"): x for x in modelos["mallas"]}, {}
faltan, copias = set(), 0
for n in NOMBRES:
    d, b, i0 = lee(CELDAS / f"{n}.lsc")
    for x in d["mallas"]:
        nv = x["vertices"]
        v = np.frombuffer(b, "<f4", nv * 3, i0 + x["inicio"]).reshape(-1, 3) + np.array(x["origen"])
        if not cerca(np.array([(v.min(0) + v.max(0)) / 2]), float(np.linalg.norm(v.max(0) - v.min(0))) / 200)[0]:
            continue
        o = bpy.data.objects.new(x["nombre"], malla(x, b, i0))
        o.location = np.array(x["origen"]) / 100 * (1, -1, 1)
        col.objects.link(o)
    for g in d["instancias"]:
        m = np.frombuffer(b, "<f4", g["copias"] * 10, i0 + g["inicio"]).reshape(-1, 10)
        m = m[cerca(m[:, :3])]
        if not len(m):
            continue
        clave = g["modelo"].removeprefix("SM_")
        if clave not in MODELOS:
            faltan.add(clave)
            continue
        if clave not in HECHOS:
            HECHOS[clave] = malla(MODELOS[clave], bm, im)
        for q in m:
            o = bpy.data.objects.new(clave, HECHOS[clave])
            o.matrix_world = Matrix.LocRotScale(Vector((q[0] / 100, -q[1] / 100, q[2] / 100)), Euler((0, -math.radians(q[4]), -math.radians(q[3]))), Vector(q[5:8]))
            col.objects.link(o)
            copias += 1
    for q in d.get("luces", []):
        if cerca(np.array([q[:3]]))[0]:
            l = bpy.data.lights.new("luz", "AREA")
            l.shape, l.size, l.size_y, l.energy = "RECTANGLE", q[5] / 100, q[6] / 100, q[7] / 60
            o = bpy.data.objects.new("luz", l)
            o.location = (q[0] / 100, -q[1] / 100, q[2] / 100)
            o.rotation_euler = Euler((0, 0, -math.radians(q[3])))
            col.objects.link(o)
print("copias", copias, "faltan", sorted(faltan))

sol = bpy.data.objects.new("sol", bpy.data.lights.new("sol", "SUN"))
sol.data.energy, sol.data.angle, sol.rotation_euler = 3.4, .01, Euler((math.radians(48), 0, math.radians(35)))
col.objects.link(sol)
esc.world = bpy.data.worlds.new("cielo")
esc.world.use_nodes = True
esc.world.node_tree.nodes["Background"].inputs[0].default_value = (.52, .68, .95, 1)
esc.world.node_tree.nodes["Background"].inputs[1].default_value = .8
esc.render.engine = "CYCLES"
esc.cycles.device, esc.cycles.samples, esc.cycles.use_denoising, esc.cycles.max_bounces, esc.cycles.transparent_max_bounces = "CPU", 10, True, 4, 12
esc.render.threads_mode, esc.render.threads = "FIXED", int(os.environ.get("HILOS", 4))
esc.render.resolution_x, esc.render.resolution_y = 960, 540
esc.view_settings.view_transform = "Standard"
esc.render.image_settings.file_format = "JPEG"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_end = 2000
col.objects.link(cam)
esc.camera = cam
for v, o in zip(VISTAS, ojos):
    cam.location = (o[0] / 100, -o[1] / 100, o[2] / 100)
    g, k = math.radians(o[3]), math.radians(o[4])
    cam.rotation_euler = Vector((math.cos(k) * math.cos(g), -math.cos(k) * math.sin(g), math.sin(k))).to_track_quat("-Z", "Y").to_euler()
    cam.data.angle = math.radians(o[5] if len(o) > 5 else 80)
    esc.render.filepath = str(SALE / f"{v.split(':')[0]}.jpg")
    bpy.ops.render.render(write_still=True)
    print("vista", v.split(":")[0])
