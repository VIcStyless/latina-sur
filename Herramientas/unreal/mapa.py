"""Importa celdas del mapa en Unreal y las incrusta en el mapa grande, L_LatinaSur.

Uso (editor abierto, entorno conda "latinasur"; antes, Herramientas/mapa/paquetes.py):
  python mapa.py importa E01_S00 [O02_S02 ...]   rehace esas celdas (todas las que tengan paquete, con "todas")
  python mapa.py modelos                         rehace los modelos que se repiten
  python mapa.py horizonte                       rehace el Madrid que se ve mas alla del mapa (antes, Herramientas/mapa/horizonte.py)
  python mapa.py todo                            modelos, horizonte, todas las celdas y colocarlas: unos 15 minutos
  python mapa.py coloca                          crea el mapa si no existe, le pone luz y le incrusta las celdas que falten
  python mapa.py pisa E01_S00 [...]              como importa, pero pierde lo que se haya tocado a mano en esas celdas

Lo generado vive en Content/LatinaSur/Generado. El mapa grande es trabajo manual: aqui solo se crea si falta, y nunca se le quita nada.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from unreal_mcp import ErrorMCP, UnrealMCP, espera_editor

TOOLSET = "LatinaSurEditor.LatinaSurMapaToolset"
NIVEL = "EditorToolset.LevelToolset"
MAPA = "/Game/LatinaSur/Mapas/L_LatinaSur"
VACIO = "/Engine/Maps/Entry"
PROYECTO = Path(__file__).resolve().parents[2]

# Sol de Madrid: 40,39 N, 3,76 O. Fecha y hora de partida del juego, provisionales
LUZ = r'''
import unreal
import math

actores = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
hechos = unreal.WorldPartitionBlueprintLibrary.get_actor_descs()       # tambien los que World Partition no ha cargado
hechos = hechos[1] if isinstance(hechos, tuple) else hechos
hay = {str(a.label) for a in hechos} | {a.get_actor_label() for a in actores.get_all_level_actors()}


def pon(clase, nombre):
    if nombre in hay:
        return None
    a = actores.spawn_actor_from_class(clase, unreal.Vector(0, 0, 10000))
    a.set_actor_label(nombre)
    a.set_folder_path("Ambiente")
    a.set_editor_property("is_spatially_loaded", False)
    return a


sol = pon(unreal.DirectionalLight, "Sol")
if sol:
    p = unreal.SunPositionFunctionLibrary.get_sun_position(40.39, -3.76, 1.0, True, 2023, 9, 12, 17, 0, 0)
    el, az = math.radians(p.elevation - 180), math.radians(p.azimuth)                       # la da como giro del foco, con 180 de mas
    x, y, z = math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)   # hacia el sol: X este, -Y norte
    sol.set_actor_rotation(unreal.MathLibrary.make_rot_from_x(unreal.Vector(-x, -y, -z)), False)
    c = sol.light_component
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_editor_property("intensity", 100000.0)
    c.set_editor_property("atmosphere_sun_light", True)
    c.set_editor_property("light_source_angle", 0.53)
aire = pon(unreal.SkyAtmosphere, "Atmosfera")
if aire:                                         # la calima de Madrid en verano: sin ella, el horizonte sale de un azul de costa
    c = aire.get_component_by_class(unreal.SkyAtmosphereComponent)
    for k, v in (("mie_scattering_scale", 0.02), ("mie_absorption_scale", 0.0022), ("mie_anisotropy", 0.75)):
        c.set_editor_property(k, v)
cielo = pon(unreal.SkyLight, "Cielo")
if cielo:
    c = cielo.light_component
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_editor_property("real_time_capture", True)
niebla = pon(unreal.ExponentialHeightFog, "Bruma")
if niebla:
    niebla.component.set_editor_property("fog_density", 0.0)      # con densidad tine el cielo de azul oscuro a ras de suelo; queda para la lluvia
camara = pon(unreal.PostProcessVolume, "Exposicion")
if camara:
    camara.set_editor_property("unbound", True)
    s = camara.get_editor_property("settings")
    # luminosidad en EV100: a pleno sol hay unos 15 y en una calle en sombra, unos 11
    for k, v in (("auto_exposure_min_brightness", 7.0), ("auto_exposure_max_brightness", 14.5), ("auto_exposure_bias", 0.35),
                 ("auto_exposure_speed_up", 5.0), ("auto_exposure_speed_down", 3.5)):         # al entrar en un edificio, la vista se hace en un par de segundos
        s.set_editor_property("override_" + k, True)
        s.set_editor_property(k, v)
    for k, v in (("motion_blur_amount", .22), ("motion_blur_max", 2.5)):
        s.set_editor_property("override_" + k, True)
        s.set_editor_property(k, v)
    camara.set_editor_property("settings", s)
# El Madrid de fuera del mapa. Solo el terreno de al lado se puede pisar; lo demas es fondo: ni choca, ni da sombra, ni cuenta para la luz
de_antes = {a.get_actor_label(): a for a in actores.get_all_level_actors()}
for ruta in unreal.EditorAssetLibrary.list_assets("/Game/LatinaSur/Generado/Horizonte", False):
    malla = unreal.EditorAssetLibrary.load_asset(ruta)
    nombre = malla.get_name().replace("SM_", "")
    fondo = de_antes.get(nombre) or pon(unreal.StaticMeshActor, nombre)
    if not fondo:
        continue
    fondo.set_actor_location(unreal.Vector(0, 0, 0), False, False)
    q = fondo.static_mesh_component
    fondo.modify()
    q.set_editor_property("static_mesh", malla)       # set_static_mesh no marca el actor como cambiado y no se guardaria
    q.set_collision_profile_name("BlockAll" if nombre == "Horizonte" else "NoCollision")
    if nombre != "Horizonte":
        for k in ("cast_shadow", "affect_distance_field_lighting", "affect_dynamic_indirect_lighting", "visible_in_ray_tracing"):
            q.set_editor_property(k, False)
    fondo.tags = ["LS_Generado", "horizonte"]
salida = pon(unreal.PlayerStart, "Salida")
if salida:                                       # en la acera, frente al intercambiador: E 435366, N 4470794
    salida.set_actor_location(unreal.Vector(36600, 20600, 6080), False, False)
    salida.set_actor_rotation(unreal.Rotator(roll=0, pitch=0, yaw=-24.3), False)
', '.join(sorted(a.get_actor_label() for a in actores.get_all_level_actors())[:20])
'''


def abre(ue: UnrealMCP, nivel: str) -> None:
    if ue.llama(NIVEL, "GetCurrentLevel")["returnValue"] != nivel:
        ue.llama(NIVEL, "LoadLevel", {"LevelPath": nivel}, espera=300)


def carga(ue: UnrealMCP) -> None:
    """Carga en el editor todas las celdas del mapa abierto: World Partition lo abre vacio."""
    ue.python("import unreal\nb = unreal.WorldPartitionBlueprintLibrary\nd = b.get_actor_descs()\nd = d[1] if isinstance(d, tuple) else d\nb.load_actors([a.guid for a in d])\nlen(d)")


def importa(ue: UnrealMCP, celdas: list[str], pisa: bool) -> int:
    abre(ue, VACIO)                              # una celda no se puede rehacer con el mapa delante
    fallos, t0 = 0, time.monotonic()
    for k, celda in enumerate(celdas, 1):
        try:
            r = ue.llama(TOOLSET, "ImportaCelda", {"Celda": celda, "bPisaCambios": pisa}, espera=600)["returnValue"]
            print(f"{k}/{len(celdas)} {celda}: {r['mallas']} mallas, {r['triangulos']} triangulos, {r['actores']} actores, {r['copias']} copias, {r['segundos']:.1f} s", flush=True)
            for a in r["avisos"]:
                print("   aviso:", a)
        except ErrorMCP as e:
            fallos += 1
            print(f"{k}/{len(celdas)} {celda} [FALLO] {str(e)[:400]}", flush=True)
    print(f"{len(celdas) - fallos} celdas en {time.monotonic() - t0:.0f} s, {fallos} fallos")
    return fallos


# Todo el mapa cargado siempre: son 0,6 GB de mallas Nanite, y asi se ve el barrio entero sin tirones al cruzar de una celda a otra.
# La particion 0 es la principal; las otras son las de HLOD, que no hacen falta.
CARGA = f"""import unreal
fuera = ""
for g in unreal.ObjectIterator(unreal.RuntimePartitionLHGrid):
    if g.get_path_name().startswith("{MAPA}.") and g.get_name().endswith("_0"):
        g.set_editor_property("cell_size", 25600)
        g.set_editor_property("loading_range", 800000)
        fuera = str(g.get_editor_property("cell_size")) + " " + str(g.get_editor_property("loading_range"))
fuera"""


CUANTAS = """import unreal
d = unreal.WorldPartitionBlueprintLibrary.get_actor_descs()
d = d[1] if isinstance(d, tuple) else d
str(len([a for a in d if str(a.label).startswith("Celda_")]))"""


def coloca(ue: UnrealMCP) -> None:
    if ue.python(f"import unreal\nstr(unreal.EditorAssetLibrary.does_asset_exist('{MAPA}'))").strip() != "True":
        ue.llama(NIVEL, "CreateLevel", {"LevelPath": MAPA, "bWorldPartition": True}, espera=300)
        print("mapa creado")
    abre(ue, MAPA)
    print("ambiente:", ue.python(LUZ))
    print("tamano de celda y distancia de carga, en cm:", ue.python(CARGA))
    nuevas = ue.llama(TOOLSET, "ColocaCeldas", espera=600)["returnValue"]
    print(f"celdas nuevas en el mapa: {nuevas}; en total: {ue.python(CUANTAS)}")
    ue.llama(NIVEL, "SaveCurrentLevel", espera=600)


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not args or args[0] not in ("importa", "pisa", "modelos", "horizonte", "coloca", "todo"):
        print(__doc__)
        return 2
    try:
        ue = espera_editor(espera=300, conexion=90)
        fallos = 0
        if args[0] in ("modelos", "todo"):
            abre(ue, VACIO)
            print(ue.llama(TOOLSET, "ImportaModelos", espera=600)["returnValue"], flush=True)
        if args[0] in ("horizonte", "todo"):
            abre(ue, VACIO)
            print(ue.llama(TOOLSET, "ImportaHorizonte", espera=600)["returnValue"], flush=True)
        if args[0] in ("importa", "pisa", "todo"):
            celdas = args[1:] or ["todas"]
            if celdas == ["todas"]:
                celdas = sorted(p.stem for p in (PROYECTO / "Datos" / "procesados" / "celdas").glob("[EO]??_[NS]??.lsc"))
            fallos = importa(ue, celdas, args[0] == "pisa")
        if args[0] in ("coloca", "horizonte", "todo"):
            coloca(ue)
        return 1 if fallos else 0
    except ErrorMCP as e:
        print(f"[FALLO] {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
