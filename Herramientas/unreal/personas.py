"""Mete en Unreal a los vecinos y al protagonista: mallas, texturas, materiales y animaciones.

Uso (editor abierto):  python Herramientas/unreal/personas.py [texturas] [materiales] [mallas] [animaciones]      (sin nada, todo)
Antes, Herramientas/blender/personas.py y texturas_personas.py.

Todos comparten el esqueleto del protagonista. Las animaciones son las de las plantillas de Unreal, pasadas a ese esqueleto.
"""
from __future__ import annotations

import sys
import time

from unreal_mcp import espera_editor

COMUN = r'''
import json
import os
import unreal
CASA = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()) + "Datos/procesados/personas/"
R = "/Game/LatinaSur/Generado/Personas"
lib, tools, ed = unreal.EditorAssetLibrary, unreal.AssetToolsHelpers.get_asset_tools(), unreal.MaterialEditingLibrary
D = json.load(open(CASA + "personas.json", encoding="utf-8"))


def importa(tareas):
    tools.import_asset_tasks(tareas)


def tarea(fichero, destino, nombre, opciones=None):
    t = unreal.AssetImportTask()
    for k, v in dict(filename=fichero, destination_path=destino, destination_name=nombre, automated=True, replace_existing=True, save=True, options=opciones).items():
        t.set_editor_property(k, v)
    return t


def crea(nombre, carpeta, clase, fabrica):
    ruta = carpeta + "/" + nombre
    return lib.load_asset(ruta) if lib.does_asset_exist(ruta) else tools.create_asset(nombre, carpeta, clase, fabrica)
'''

TEXTURAS = COMUN + r'''
hay = sorted(f for f in os.listdir(CASA + "tex") if f.endswith(".png"))
importa([tarea(CASA + "tex/" + f, R + "/Texturas", f[:-4]) for f in hay])
for f in hay:
    t = lib.load_asset(R + "/Texturas/" + f[:-4])
    if f.endswith("_N.png"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("srgb", False)
        t.set_editor_property("flip_green_channel", True)
        t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER_NORMAL_MAP)
    else:
        t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
    lib.save_loaded_asset(t, False)
"%d texturas" % len(hay)
'''

MATERIALES = COMUN + r'''
import hashlib
P, T = unreal.MaterialProperty, unreal.CustomMaterialOutputType
VERSION, VALEN = 1, []
RUIDO = "/Game/LatinaSur/Generado/Texturas/T_LS_Superficies"
# Poros y brillo desigual: la frente y la nariz brillan mas que las mejillas. El ruido sale de la serie de superficies
PIEL = """
float4 g = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV * 26, 7), DX * 26, DY * 26);
float4 s = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV * 5, 17), DX * 5, DY * 5);
Nor = normalize(float3((g.ba * 2 - 1) * .34, 1));
Rug = saturate(Aspereza + (s.r - .5) * .55 + (g.g - .5) * .25);
Den = float3(.62, .16, .09) * (.35 + Color);
return Color * (1 + (s.r - .5) * .16);
"""
# La trama del tejido, que solo se ve de cerca, y un poco de pelusa que recoge la luz de lado
TELA = """
float2 h = UV * 420;
float cerca = saturate(1.4 - max(length(DX), length(DY)) * 420 * 1.6);
float2 o = sin(h * 6.2832) * cerca;
float4 s = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV * 7, 17), DX * 7, DY * 7);
Nor = normalize(float3(Normal.xy * 1.15 + float2(o.x, o.y) * .16 + (s.ba * 2 - 1) * .22, max(Normal.z, .2)));
Rug = saturate(Aspereza + (s.r - .5) * .3);
Den = Color * .45 + .02;
return Color * (1 + o.x * o.y * .10 + (s.r - .5) * .22);
"""
PELO = """
float veta = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV.x * 34, UV.y * 2, 17), float2(DX.x * 34, DX.y * 2), float2(DY.x * 34, DY.y * 2)).r;
Nor = normalize(float3((veta - .5) * 1.8, 0, 1));
Rug = saturate(Aspereza + (veta - .5) * .5);
Den = Color;
return Color * (.72 + veta * .56);
"""


def maestro(nombre, calado, piel):
    # El juego carga a la gente nada mas arrancar y Unreal ya no deja vaciar esos materiales (se cae): cada version lleva su propio nombre
    nombre += "_" + hashlib.md5((PELO if calado else PIEL if piel else TELA).encode() + str((calado, piel, VERSION)).encode()).hexdigest()[:6]
    VALEN.append(nombre)
    if lib.does_asset_exist(R + "/Materiales/" + nombre):
        return lib.load_asset(R + "/Materiales/" + nombre)
    m = crea(nombre, R + "/Materiales", unreal.Material, unreal.MaterialFactoryNew())
    pon = lambda c, x, y, **k: (lambda e: [e.set_editor_property(a, b) for a, b in k.items()] and e or e)(ed.create_material_expression(m, getattr(unreal, "MaterialExpression" + c), x, y))
    color = pon("TextureSampleParameter2D", -900, 0, parameter_name="Color", texture=lib.load_asset("/Engine/EngineResources/WhiteSquareTexture"))
    tinte = pon("VectorParameter", -900, 300, parameter_name="Tinte", default_value=unreal.LinearColor(1, 1, 1, 1))
    por = pon("Multiply", -650, 0)
    ed.connect_material_expressions(color, "RGB", por, "A")
    ed.connect_material_expressions(tinte, "", por, "B")
    uv, dx, dy = pon("TextureCoordinate", -900, 500), pon("DDX", -650, 500), pon("DDY", -650, 600)
    ed.connect_material_expressions(uv, "", dx, "")
    ed.connect_material_expressions(uv, "", dy, "")
    serie = pon("TextureObject", -900, 700, texture=lib.load_asset(RUIDO))
    serie.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    entra = {"Color": por, "UV": uv, "DX": dx, "DY": dy, "Tex": serie, "Aspereza": pon("ScalarParameter", -900, 850, parameter_name="Aspereza", default_value=.8)}
    if not calado and not piel:
        n = pon("TextureSampleParameter2D", -900, 1000, parameter_name="Normal", texture=lib.load_asset("/Engine/EngineMaterials/DefaultNormal"))
        n.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        entra["Normal"] = n
    c = pon("Custom", -300, 200, code=PELO if calado else PIEL if piel else TELA, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description=nombre)
    lista = []
    for k in entra:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", k)
        lista.append(i)
    c.set_editor_property("inputs", lista)
    lista = []
    for k, t in (("Nor", T.CMOT_FLOAT3), ("Rug", T.CMOT_FLOAT1), ("Den", T.CMOT_FLOAT3)):
        i = unreal.CustomOutput()
        i.set_editor_property("output_name", k)
        i.set_editor_property("output_type", t)
        lista.append(i)
    c.set_editor_property("additional_outputs", lista)
    for k, e in entra.items():
        ed.connect_material_expressions(e, "RGB" if k == "Normal" else "", c, k)
    ed.connect_material_property(c, "return", P.MP_BASE_COLOR)
    ed.connect_material_property(c, "Nor", P.MP_NORMAL)
    ed.connect_material_property(c, "Rug", P.MP_ROUGHNESS)
    ed.connect_material_property(pon("ScalarParameter", -350, 600, parameter_name="Brillo", default_value=.3), "", P.MP_SPECULAR)
    if calado:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("opacity_mask_clip_value", .33)
        m.set_editor_property("dithered_lod_transition", False)
        m.set_editor_property("dither_opacity_mask", True)           # puntas finas en vez de recortadas
        ed.connect_material_property(color, "A", P.MP_OPACITY_MASK)
    elif piel:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_PREINTEGRATED_SKIN)
        ed.connect_material_property(c, "Den", P.MP_SUBSURFACE_COLOR)
        ed.connect_material_property(pon("ScalarParameter", -350, 700, parameter_name="Espesor", default_value=.42), "", P.MP_OPACITY)
    else:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLOTH)
        ed.connect_material_property(c, "Den", P.MP_SUBSURFACE_COLOR)
        ed.connect_material_property(pon("ScalarParameter", -350, 800, parameter_name="Pelusa", default_value=.45), "", getattr(P, "MP_CUSTOM_DATA0", None) or getattr(P, "MP_CUSTOM_DATA_0"))
    m.set_editor_property("two_sided", calado)
    for uso in (unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH, unreal.MaterialUsage.MATUSAGE_NANITE):
        ed.set_base_material_usage(m, uso)
    ed.recompile_material(m)
    lib.save_loaded_asset(m, False)
    return m


ropa, calada, piel = maestro("M_LS_persona", False, False), maestro("M_LS_persona_calada", True, False), maestro("M_LS_persona_piel", False, True)
n = 0
for quien, d in D.items():
    for k, juego in enumerate(d["juegos"]):
        for m, x in juego.items():
            i = crea("MI_%s%s_%s" % (quien, "ab"[k], "_".join(m.split("_")[1:])), R + "/Materiales", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            ed.set_material_instance_parent(i, calada if x.get("calado") else piel if x["tipo"] in ("piel", "ojos") else ropa)
            if x["color"]:
                ed.set_material_instance_texture_parameter_value(i, "Color", lib.load_asset(R + "/Texturas/" + x["color"][:-4]))
            if x.get("normal"):
                ed.set_material_instance_texture_parameter_value(i, "Normal", lib.load_asset(R + "/Texturas/" + x["normal"][:-4]))
            ed.set_material_instance_scalar_parameter_value(i, "Aspereza", {"piel": .47, "ojos": .10, "pelo": .46}.get(x["tipo"], .84))
            ed.set_material_instance_scalar_parameter_value(i, "Brillo", {"piel": .4, "ojos": .7, "pelo": .35}.get(x["tipo"], .25))
            ed.update_material_instance(i)
            lib.save_loaded_asset(i, False)
            n += 1
for ruta in lib.list_assets(R + "/Materiales", False):         # fuera las versiones viejas que ya nadie tiene cargadas
    q = ruta.split("/")[-1].split(".")[0]
    if q.startswith("M_LS_") and q not in VALEN and not unreal.find_object(None, ruta):
        lib.delete_asset(ruta)
"%d materiales; instrucciones: %s" % (n, [ed.get_statistics(m).num_pixel_shader_instructions for m in (ropa, calada, piel)])
'''

MALLAS = COMUN + r'''
unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")
esqueleto, salida = None, []
for quien in sorted(D, key=lambda q: q != "p01"):
    o = unreal.FbxImportUI()
    for k, v in dict(automated_import_should_detect_type=False, mesh_type_to_import=unreal.FBXImportType.FBXIT_SKELETAL_MESH, original_import_type=unreal.FBXImportType.FBXIT_SKELETAL_MESH, import_as_skeletal=True, import_mesh=True,
                     import_animations=False, import_materials=False, import_textures=False, create_physics_asset=False, skeleton=esqueleto).items():
        o.set_editor_property(k, v)
    s = o.get_editor_property("skeletal_mesh_import_data")
    for k, v in dict(normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS, import_morph_targets=False, use_t0_as_ref_pose=False, convert_scene=True, force_front_x_axis=False, convert_scene_unit=False, update_skeleton_reference_pose=False).items():
        s.set_editor_property(k, v)
    importa([tarea(CASA + quien + ".fbx", R + "/Mallas", "SK_" + quien, o)])
    m = lib.load_asset(R + "/Mallas/SK_" + quien)
    if not m:
        salida.append("NO " + quien)
        continue
    esqueleto = esqueleto or m.get_editor_property("skeleton")
    mats = m.get_editor_property("materials")
    for k in range(len(mats)):
        x = mats[k]
        x.set_editor_property("material_interface", lib.load_asset(R + "/Materiales/MI_%sa_%s" % (quien, "_".join(str(x.get_editor_property("material_slot_name")).split("_")[1:]))))
        mats[k] = x
    m.set_editor_property("materials", mats)
    lib.save_loaded_asset(m, False)
    b = m.get_bounds()
    salida.append("%s alto %.0f materiales %d %s" % (quien, b.box_extent.z * 2, len(mats), "" if all(x.get_editor_property("material_interface") for x in mats) else "FALTAN"))
lib.save_loaded_asset(esqueleto, False)
"\n".join(salida + [esqueleto.get_path_name()])
'''

# Va aparte: hasta que no acaba una llamada, Unreal no suelta del todo lo borrado y no deja repetir el nombre
LIMPIA = COMUN + r'''
quita = [R + "/Anim/" + n for n in ("RTG_Vecino", "IKR_Manny", "IKR_Vecino") if lib.does_asset_exist(R + "/Anim/" + n)]
hecho = [lib.delete_asset(q) for q in quita]
unreal.SystemLibrary.collect_garbage()
"quitados %d de %d" % (sum(hecho), len(quita))
'''

ANIMACIONES = COMUN + r'''
manny, nuestro = lib.load_asset("/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"), lib.load_asset(R + "/Mallas/SK_p01")
A = R + "/Anim"
a = tools.create_asset("IKR_Manny", A, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory())
b = tools.create_asset("IKR_Vecino", A, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory())
r = tools.create_asset("RTG_Vecino", A, unreal.IKRetargeter, unreal.IKRetargetFactory())
g = unreal.IKRetargetBatchOperation.auto_generate_retarget_assets(manny, nuestro, a, b, r)
e = unreal.IKRetargetBatchOperationInputs()
U = "/Game/Characters/Mannequins/Anims/Unarmed/"
e.set_editor_property("assets_to_retarget", [lib.find_asset_data((U + n).replace("Unarmed/../", "")) for n in ("ABP_Unarmed", "BS_Idle_Walk_Run", "MM_Idle", "Walk/MF_Unarmed_Walk_Fwd", "Jog/MF_Unarmed_Jog_Fwd", "Jump/MM_Jump", "Jump/MM_Fall_Loop", "Jump/MM_Land",
     "Attack/MM_Attack_01", "Attack/MM_Attack_02", "Attack/MM_Attack_03", "../Death/MM_Death_Front_01", "../Death/MM_Death_Front_02", "../Death/MM_Death_Front_03", "../Death/MM_Death_Back_01", "../Death/MM_Death_Left_01", "../Death/MM_Death_Right_01")])
for k, v in dict(source_mesh=manny, target_mesh=nuestro, ik_retarget_asset=r, suffix="_LS", target_path=A, include_referenced_assets=True, overwrite_existing_files=True).items():
    e.set_editor_property(k, v)
q = unreal.IKRetargetBatchOperation.run_batch_retarget_with_results(e)
for x in (a, b, r):
    lib.save_loaded_asset(x, False)
lib.save_directory(A, False, True)
"%s -> %s\n" % (g.get_editor_property("source_template_name"), g.get_editor_property("target_template_name")) + "\n".join("%s %s %s" % (x.get_editor_property("source_asset").asset_name, x.get_editor_property("status"), x.get_editor_property("reason")) for x in q)
'''

PASOS = {"texturas": (TEXTURAS,), "materiales": (MATERIALES,), "mallas": (MALLAS,), "animaciones": (LIMPIA, ANIMACIONES)}


def main() -> int:
    u = espera_editor(120)
    for p in sys.argv[1:] or list(PASOS):
        t = time.monotonic()
        print(f"== {p}")
        for codigo in PASOS[p]:
            print(u.python(codigo, 900), f"  {time.monotonic() - t:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
