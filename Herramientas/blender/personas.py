"""Vecinos ficticios para las calles, hechos con MPFB (MakeHuman para Blender) y sus recursos CC0. Todos adultos; ninguno es una persona real.

Uso:  blender -b --python Herramientas/blender/personas.py -- [nombres...] [--ver]      (con BLENDER_USER_RESOURCES en Datos/procesados/blender)

Cada uno sale en Datos/procesados/personas/<nombre>.fbx, con el esqueleto "game_engine" de MPFB, y personas.json dice que textura lleva
cada material. --ver hace ademas una foto de prueba. Los mete en Unreal Herramientas/unreal/personas.py.
"""
import json
import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = RAIZ / "Datos/procesados/personas"
from bl_ext.blender_org.mpfb.services.humanservice import HumanService                    # noqa: E402
from bl_ext.blender_org.mpfb.services.locationservice import LocationService              # noqa: E402
from bl_ext.blender_org.mpfb.services.targetservice import TargetService                  # noqa: E402

DATOS = Path(LocationService.get_user_data())
EUR, AFR, ASI, LAT, MAG = (1, 0, 0), (0, 1, 0), (0, 0, 1), (.55, .1, .35), (.7, .3, 0)      # europea, africana, asiatica; mezclas latina y magrebi
# nombre: hombre (1) o mujer (0), edad (0,5 = 25 anios; 1 = 90), peso, musculo, estatura, origen, piel, pelo, ropa.  "p" es el protagonista
GENTE = {
    "p01": (1, .59, .50, .62, .54, EUR, "young_caucasian_male", "short02", ["male_casualsuit05", "shoes03"]),
    "h01": (1, .57, .50, .55, .52, EUR, "young_caucasian_male2", "short02", ["male_casualsuit01", "shoes04"]),
    "h02": (1, .74, .68, .45, .47, EUR, "middleage_caucasian_male", "short04", ["male_casualsuit04", "shoes01"]),
    "h03": (1, .54, .48, .60, .46, AFR, "young_african_male", "afro01", ["male_casualsuit03", "shoes05"]),
    "h04": (1, .82, .55, .40, .47, EUR, "old_caucasian_male", "short01", ["male_elegantsuit01", "shoes04"]),
    "h05": (1, .62, .60, .60, .50, LAT, "middleage_caucasian_male", "short04", ["male_worksuit01", "shoes04"]),
    "h06": (1, .56, .45, .50, .52, LAT, "young_caucasian_male", "short03", ["male_casualsuit03", "shoes03"]),
    "h07": (1, .66, .62, .50, .50, MAG, "middleage_caucasian_male", "short02", ["male_casualsuit06", "shoes01", "wdg_scruffy_beard"]),
    "h08": (1, .86, .52, .35, .45, EUR, "old_caucasian_male", None, ["male_casualsuit02", "shoes01", "jujube_newsboy_cap"]),
    "m01": (0, .56, .45, .50, .52, EUR, "young_caucasian_female", "ponytail01", ["female_casualsuit01", "shoes03"]),
    "m02": (0, .64, .55, .45, .50, LAT, "middleage_caucasian_female", "bob01", ["toigo_basic_tucked_t-shirt", "toigo_wool_pants", "shoes04"]),
    "m03": (0, .72, .55, .45, .52, EUR, "middleage_caucasian_female", "toigo_blunt_bob", ["female_elegantsuit01", "toigo_ballet_flats"]),
    "m04": (0, .53, .42, .62, .55, EUR, "young_caucasian_female2", "braid01", ["female_casualsuit01", "shoes05"]),
    "m05": (0, .82, .60, .40, .48, EUR, "old_caucasian_female", "toigo_curled_under_bob", ["toigo_shift_dress", "toigo_ballet_flats"]),
    "m06": (0, .55, .48, .50, .50, AFR, "young_african_female", "afro01", ["toigo_basic_tucked_t-shirt", "toigo_wool_pants", "toigo_ballet_flats"]),
    "m07": (0, .60, .50, .45, .54, ASI, "middleage_asian_female", "bob01", ["toigo_fisherman_sweater", "toigo_wool_pants", "shoes04"]),
    "m08": (0, .76, .62, .40, .48, LAT, "middleage_caucasian_female", "toigo_inverted_bob", ["toigo_basic_tucked_t-shirt", "toigo_long_full_skirt", "toigo_ballet_flats"]),
}


def fichero(carpeta: str, nombre: str, ext: str) -> str:
    r = sorted((DATOS / carpeta / nombre).glob(f"*{ext}"))
    if not r:
        raise FileNotFoundError(f"{carpeta}/{nombre}{ext}")
    return str(r[0])


def limpia() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="bl_ext.blender_org.mpfb")


def mhmat(ruta: str) -> dict:
    """Lo que dice un material de MakeHuman: texturas, color y si es transparente."""
    r = {"dir": str(Path(ruta).parent)}
    for linea in Path(ruta).read_text(encoding="utf-8", errors="replace").splitlines():
        t = linea.split()
        if len(t) >= 2 and not t[0].startswith(("#", "//")):
            r[t[0]] = " ".join(t[1:])
    return r


def textura(m: dict, clave: str):
    v = m.get(clave)
    if not v:
        return None
    p = Path(m["dir"]) / v
    return str(p) if p.exists() else None


def ahueca(prenda, cuerpo, cuanto: float) -> None:
    m = cuerpo.data
    a = BVHTree.FromPolygons([v.co.copy() for v in m.vertices], [tuple(p.vertices) for p in m.polygons])
    for v in prenda.data.vertices:
        n = a.find_nearest(v.co, .2)
        if n[0] is not None:
            v.co += n[1] * cuanto


def quita_tapado(cuerpo, ropa, orla=2) -> None:
    """Borra la piel que queda debajo de la ropa o que la atraviesa, para que no asome al moverse."""
    arboles = []
    for o in ropa:
        m = o.data
        arboles.append(BVHTree.FromPolygons([v.co.copy() for v in m.vertices], [tuple(p.vertices) for p in m.polygons]))
    b = bmesh.new()
    b.from_mesh(cuerpo.data)
    b.normal_update()
    tapado = set()
    for v in b.verts:
        for a in arboles:
            # tela por encima, o justo por debajo: entonces la atraviesa
            if a.ray_cast(v.co + v.normal * .0005, v.normal, .05)[0] is not None or a.ray_cast(v.co - v.normal * .0005, -v.normal, .022)[0] is not None:
                tapado.add(v.index)
                break
    # se guarda una orla junto a cuellos, punios y bajos
    for _ in range(orla):
        tapado = {v.index for v in b.verts if v.index in tapado and all(e.other_vert(v).index in tapado for e in v.link_edges)}
    b.verts.ensure_lookup_table()
    bmesh.ops.delete(b, geom=[b.verts[i] for i in tapado], context="VERTS")
    b.to_mesh(cuerpo.data)
    b.free()


def crea(nombre: str) -> dict:
    hombre, edad, peso, musculo, alto, (eur, afr, asi), piel, pelo, ropa = GENTE[nombre]
    limpia()
    macro = TargetService.get_default_macro_info_dict()
    macro.update(gender=float(hombre), age=edad, weight=peso, muscle=musculo, height=alto, proportions=.62)
    macro["race"] = {"caucasian": float(eur), "african": float(afr), "asian": float(asi)}
    cuerpo = HumanService.create_human(macro_detail_dict=macro)
    esqueleto = HumanService.add_builtin_rig(cuerpo, "game_engine")
    HumanService.set_character_skin(fichero("skins", piel, ".mhmat"), cuerpo, skin_type="MAKESKIN")
    piezas = [("piel", cuerpo, mhmat(fichero("skins", piel, ".mhmat")))]

    def pone(tipo, carpeta, n, clase, material=None):
        o = HumanService.add_mhclo_asset(fichero(carpeta, n, ".mhclo"), cuerpo, asset_type=clase, subdiv_levels=0, material_type="MAKESKIN")
        piezas.append((tipo, o, mhmat(material or fichero(carpeta, n, ".mhmat"))))

    pone("ojos", "eyes", "low-poly", "Eyes", str(DATOS / "eyes/materials/brown.mhmat"))
    pone("cejas", "eyebrows", "eyebrow006" if hombre else "eyebrow010", "Eyebrows")
    pone("pestanas", "eyelashes", "eyelashes01", "Eyelashes")
    if pelo:
        pone("pelo", "hair", pelo, "Hair")
    for r in ropa:
        pone("ropa", "clothes", r, "Clothes")
    # todo en una sola malla, sin lo que tapa la ropa ni las piezas de ayuda, y con un material por pieza
    info = {}
    for i, (tipo, o, m) in enumerate(piezas):
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        if o.data.shape_keys:
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        for mod in list(o.modifiers):
            if mod.type != "ARMATURE":
                if mod.type == "SUBSURF" or not mod.show_viewport:
                    o.modifiers.remove(mod)
                else:
                    bpy.ops.object.modifier_apply(modifier=mod.name)
        mat = bpy.data.materials.new(f"{nombre}_{i}_{tipo}")
        o.data.materials.clear()
        o.data.materials.append(mat)
        for p in o.data.polygons:
            p.material_index = 0
        for uv in list(o.data.uv_layers)[1:]:
            o.data.uv_layers.remove(uv)
        if o.data.uv_layers:
            o.data.uv_layers[0].name = "UVMap"
        info[mat.name] = {"tipo": tipo, "color": textura(m, "diffuseTexture"), "normal": textura(m, "normalmapTexture"), "tono": m.get("diffuseColor"), "transparente": m.get("transparent", "False") == "True"}
    prendas = {Path(m["dir"]).name: o for t, o, m in piezas if t == "ropa"}
    zapatos = [o for n, o in prendas.items() if "shoes" in n or "flats" in n]
    for n in ("toigo_fisherman_sweater", "toigo_basic_tucked_t-shirt"):
        if n in prendas:                         # la prenda de fuera, un poco mas ancha que la de dentro
            ahueca(prendas[n], cuerpo, .009 if "sweater" in n else .004)
    quita_tapado(cuerpo, list(prendas.values()))
    for z in zapatos:
        quita_tapado(z, [o for o in prendas.values() if o not in zapatos], 1)
    bpy.ops.object.select_all(action="DESELECT")
    for _, o, _ in piezas:
        o.select_set(True)
    bpy.context.view_layer.objects.active = cuerpo
    bpy.ops.object.join()
    cuerpo.name = cuerpo.data.name = f"SK_{nombre}"
    for g in list(cuerpo.vertex_groups):         # solo los grupos que son huesos
        if g.name not in esqueleto.data.bones:
            cuerpo.vertex_groups.remove(g)
    cuerpo.data.shade_smooth()
    alto_m = max(v.co.z for v in cuerpo.data.vertices) - min(v.co.z for v in cuerpo.data.vertices)
    return {"malla": cuerpo, "esqueleto": esqueleto, "materiales": info, "vertices": len(cuerpo.data.vertices), "alto": round(alto_m, 3)}


def exporta(nombre: str, r: dict) -> None:
    """En centimetros, para que el hueso raiz no llegue a Unreal con escala 100."""
    s, m = r["esqueleto"], r["malla"]
    bpy.context.scene.unit_settings.scale_length = .01
    bpy.ops.object.select_all(action="DESELECT")
    s.scale = (100, 100, 100)
    s.select_set(True)
    m.select_set(True)
    bpy.context.view_layer.objects.active = s
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    s.name = "Armature"
    bpy.ops.export_scene.fbx(filepath=str(SALIDA / f"{nombre}.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE",
                             use_armature_deform_only=False, path_mode="STRIP", use_tspace=False)


def foto(nombre: str, r: dict) -> None:
    import math
    e = bpy.context.scene
    for m, d in r["materiales"].items():
        mat = bpy.data.materials[m]
        mat.use_nodes = True
        nt = mat.node_tree
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Roughness"].default_value = .7
        if d["color"]:
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(d["color"], check_existing=True)
            nt.links.new(t.outputs[0], b.inputs["Base Color"])
            if d["tipo"] in ("pelo", "cejas", "pestanas") or d["transparente"]:
                nt.links.new(t.outputs[1], b.inputs["Alpha"])
        elif d["tono"]:
            b.inputs["Base Color"].default_value = (*[float(x) for x in d["tono"].split()[:3]], 1)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    e.collection.objects.link(cam)
    cam.location, cam.rotation_euler = (1.4, -3.6, 1.15), (math.radians(87), 0, math.radians(21))
    cam.data.lens = 58
    e.camera = cam
    sol = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN"))
    sol.data.energy, sol.rotation_euler = 3, (.8, .3, .5)
    e.collection.objects.link(sol)
    e.world = bpy.data.worlds.new("w")
    e.world.use_nodes = True
    e.world.node_tree.nodes["Background"].inputs[0].default_value = (.7, .8, 1, 1)
    e.world.node_tree.nodes["Background"].inputs[1].default_value = .7
    e.render.engine, e.cycles.samples, e.cycles.device = "CYCLES", 12, "CPU"
    e.cycles.use_denoising = False
    e.render.resolution_x, e.render.resolution_y = 260, 520
    e.render.filepath = str(SALIDA / f"{nombre}.png")
    bpy.ops.render.render(write_still=True)


def main() -> None:
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ver, nombres = "--ver" in a, [x for x in a if not x.startswith("--")] or list(GENTE)
    SALIDA.mkdir(parents=True, exist_ok=True)
    for n in nombres:
        try:
            r = crea(n)
            if ver:
                foto(n, r)
            (SALIDA / f"{n}.json").write_text(json.dumps({"alto": r["alto"], "vertices": r["vertices"], "materiales": r["materiales"]}, ensure_ascii=False, indent=1), encoding="utf-8")
            exporta(n, r)
            print("PERSONA", n, r["alto"], "m", r["vertices"], "vertices", len(r["materiales"]), "materiales", flush=True)
        except Exception:
            print("FALLA", n, traceback.format_exc()[-900:], flush=True)


main()
