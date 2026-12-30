"""Versiones ligeras de los vecinos para la web y Android: menos triangulos, una sola imagen por persona y un esqueleto de 21 huesos.

Uso:  blender -b --python Herramientas/blender/personas_web.py -- [nombres...]

Lee Datos/procesados/personas/<nombre>.fbx y personas.json (recursos CC0 de MakeHuman) y deja <nombre>_web.npz y <nombre>_web.png en la misma
carpeta. Herramientas/web/exporta.py los empaqueta. No lleva ninguna animacion: el paso lo calcula el juego web, que asi no usa nada de Epic.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

RAIZ = Path(__file__).resolve().parents[2] / "Datos/procesados/personas"
HUESOS = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l", "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
          "thigh_l", "calf_l", "foot_l", "ball_l", "thigh_r", "calf_r", "foot_r", "ball_r"]
LADO, TESELA = 1536, 512


def dueno(h):
    """El hueso de la lista que manda sobre este: los dedos van con la mano."""
    while h and h.name not in HUESOS:
        h = h.parent
    return HUESOS.index(h.name) if h else 0


def hace(nombre: str) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(RAIZ / f"{nombre}.fbx"))
    esq = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mallas = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for m in mallas:
        m.select_set(True)
    bpy.context.view_layer.objects.active = mallas[0]
    if len(mallas) > 1:
        bpy.ops.object.join()
    m = bpy.context.view_layer.objects.active
    ficha = json.loads((RAIZ / "personas.json").read_text(encoding="utf-8"))[nombre]
    juego = ficha["juegos"][0]
    # --- una sola imagen con una casilla por material ---
    hoja = np.zeros((LADO, LADO, 4), np.float32)
    casilla = {}
    for k, s in enumerate(m.material_slots):
        n = s.material.name.split(".")[0]
        d = juego.get(n) or next((v for q, v in juego.items() if q in n or n in q), None)
        if d is None:
            print("sin textura", nombre, n)
            continue
        im = bpy.data.images.load(str(RAIZ / "tex" / d["color"]), check_existing=True) if d.get("color") else None
        if im is None:
            continue
        im.scale(TESELA, TESELA)
        a = np.empty(TESELA * TESELA * 4, np.float32)
        im.pixels.foreach_get(a)
        a = a.reshape(TESELA, TESELA, 4)
        if not d.get("calado"):
            a[..., 3] = 1
        x, y = k % 3, k // 3
        hoja[y * TESELA:(y + 1) * TESELA, x * TESELA:(x + 1) * TESELA] = a
        casilla[k] = (x, y)
    im = bpy.data.images.new("hoja", LADO, LADO, alpha=True)
    im.pixels.foreach_set(hoja.ravel())
    im.filepath_raw, im.file_format = str(RAIZ / f"{nombre}_web.png"), "PNG"
    im.save()
    # --- pestanas fuera: a esta escala solo ensucian ---
    uv = m.data.uv_layers.active.data
    for p in m.data.polygons:
        x, y = casilla.get(p.material_index, (0, 0))
        for i in p.loop_indices:
            u, v = uv[i].uv
            u, v = u - np.floor(u) if not 0 <= u <= 1 else u, v - np.floor(v) if not 0 <= v <= 1 else v
            uv[i].uv = ((x + .004 + u * .992) / 3, (y + .004 + v * .992) / 3)
    fuera = [k for k, s in enumerate(m.material_slots) if "pestanas" in s.material.name]
    import bmesh
    b = bmesh.new()
    b.from_mesh(m.data)
    bmesh.ops.delete(b, geom=[f for f in b.faces if f.material_index in fuera], context="FACES")
    bmesh.ops.triangulate(b, faces=b.faces)
    b.to_mesh(m.data)
    b.free()
    base = m.data.copy()
    esc = ficha["alto"] / max(1e-6, max((m.matrix_world @ v.co).z for v in m.data.vertices) - min((m.matrix_world @ v.co).z for v in m.data.vertices))
    hue = [esq.data.bones.get(h) for h in HUESOS]
    if any(h is None for h in hue):
        print("huesos que hay:", [h.name for h in esq.data.bones])
    cab = np.array([(esq.matrix_world @ h.head_local)[:] if h else (0, 0, 0) for h in hue]) * esc
    cola = np.array([(esq.matrix_world @ h.tail_local)[:] if h else (0, 0, 0) for h in hue]) * esc
    aweb = lambda q: np.column_stack([q[:, 0], q[:, 2], -q[:, 1]])
    sale = {"cabeza": aweb(cab), "cola": aweb(cola), "padre": np.array([next((HUESOS.index(q.name) for q in (h.parent_recursive if h else []) if q.name in HUESOS), -1) for h in hue])}
    mapa = {g.index: dueno(esq.data.bones.get(g.name)) for g in m.vertex_groups}
    for k, quiere in enumerate((7000, 1500)):
        m.data = base.copy()
        m.modifiers.clear()
        d = m.modifiers.new("d", "DECIMATE")
        d.ratio = min(1, quiere / len(m.data.polygons))
        dg = bpy.context.evaluated_depsgraph_get()
        e = m.evaluated_get(dg)
        me = e.to_mesh()
        me.calc_loop_triangles()
        nv = len(me.vertices)
        co = np.empty(nv * 3)
        me.vertices.foreach_get("co", co)
        w4 = np.c_[co.reshape(-1, 3), np.ones(nv)] @ np.array(m.matrix_world).T
        pos = aweb(w4[:, :3] * esc)
        pes, ind = np.zeros((nv, 4)), np.zeros((nv, 4), int)
        for i, v in enumerate(me.vertices):
            suma = {}
            for g in v.groups:
                suma[mapa.get(g.group, 0)] = suma.get(mapa.get(g.group, 0), 0) + g.weight
            for j, (h, w) in enumerate(sorted(suma.items(), key=lambda q: -q[1])[:4]):
                ind[i, j], pes[i, j] = h, w
        pes /= np.maximum(pes.sum(1, keepdims=True), 1e-6)
        lt = me.loop_triangles
        li, vi = np.empty(len(lt) * 3, int), np.empty(len(lt) * 3, int)
        lt.foreach_get("loops", li)
        lt.foreach_get("vertices", vi)
        u = np.empty(len(me.loops) * 2)
        me.uv_layers.active.data.foreach_get("uv", u)
        no = np.empty(len(me.loops) * 3)
        me.corner_normals.foreach_get("vector", no)
        rot = np.array(m.matrix_world)[:3, :3]
        rot = rot / np.linalg.norm(rot, axis=0)
        nor = aweb(no.reshape(-1, 3)[li] @ rot.T)
        sale |= {f"p{k}": pos[vi], f"n{k}": nor, f"u{k}": u.reshape(-1, 2)[li], f"w{k}": pes[vi], f"j{k}": ind[vi]}
        e.to_mesh_clear()
    np.savez_compressed(RAIZ / f"{nombre}_web.npz", **sale)
    print("WEB", nombre, "triangulos", len(sale["p0"]) // 3, len(sale["p1"]) // 3, "alto", round(float(np.ptp(sale["p0"][:, 1])), 3), "casillas", len(casilla), "pies", round(float(sale["p0"][:, 1].min()), 3), flush=True)


for n in sys.argv[sys.argv.index("--") + 1:]:
    try:
        hace(n)
    except Exception:
        import traceback
        print("FALLA", n, traceback.format_exc()[-1500:], flush=True)
