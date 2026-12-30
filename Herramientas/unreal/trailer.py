"""Rueda y monta el trailer: un dia en el barrio, del amanecer a la noche, con escenas propias y la musica propia (Herramientas/audio/sonidos.py, "trailer").

Uso:  python trailer.py ensayo [toma...]     una foto al principio y otra al final de cada toma, para encuadrar (Saved/Capturas/ensayo)
      python trailer.py rueda [toma...]      graba los rollos en Saved/Rodaje: 24 fotogramas por segundo, ocho muestras en cada uno y la imagen a la maxima calidad
      python trailer.py revela [toma...]     acabado de pelicula con revelado.py, en el entorno latinasur-video (Saved/Rodaje/revelado)
      python trailer.py monta                une las tomas, los rotulos, el sonido ambiente y la musica en Saved/Trailer, y deja la copia de la pagina web

La musica va a 118 pulsos por minuto y las tomas se miden en compases, asi que cada corte cae en su golpe.
Lo que se ve no es el juego en marcha: va mas lento que el tiempo real y lleva un retoque. La ultima cartela lo dice.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FPS, ANCHO, ALTO = 24, 1920, 800
COMPAS = 4 * 60 / 118
COLA = .65                                       # lo que se rueda de mas en cada toma, en segundos
RODAJE, SALIDA = RAIZ / "Saved" / "Rodaje", RAIZ / "Saved" / "Trailer"
REVELADO = RODAJE / "revelado"
SONIDO = RAIZ / "Datos" / "procesados" / "sonido"
LETRA = RAIZ / "Content" / "LatinaSur" / "Interfaz" / "Fuentes"
ROTULO = RAIZ / "Datos" / "procesados" / "interfaz" / "T_Rotulo.png"
VIDEO = Path(os.environ.get("LS_VIDEO", Path.home() / "miniforge3" / "envs" / "latinasur-video" / "python.exe"))
FFMPEG = shutil.which("ffmpeg") or str(next(iter(sorted(Path(os.environ["LOCALAPPDATA"], "Microsoft/WinGet/Packages").glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"))), "ffmpeg"))

# Lo que en el juego se recorta para ir a 60 fotogramas y aqui no hace falta
CALIDAD = ("r.ScreenPercentage 100", "r.MotionBlurQuality 4", "r.DepthOfFieldQuality 4", "r.BloomQuality 5", "r.Lumen.ScreenProbeGather.DownsampleFactor 8",
           "r.Lumen.ScreenProbeGather.TracingOctahedronResolution 12", "r.Lumen.Reflections.DownsampleFactor 1", "r.Shadow.Virtual.ResolutionLodBiasDirectional -1.5",
           "r.Shadow.Virtual.SMRT.RayCountDirectional 16", "r.Nanite.MaxPixelsPerEdge 0.5", "r.ViewDistanceScale 3", "r.SkeletalMeshLODBias -1", "ls.Hierba 60")


@dataclass
class Toma:
    compases: float
    antes: list                                  # (espera, orden) antes de rodar
    como: str                                    # plano | pegada | vigila
    de: str                                      # x y z giro cabeceo angulo, en cm del juego
    a: str
    que: str                                     # lo que se ve, para el revelado
    rotulo: tuple | None = None
    lente: tuple = ()                            # foco al empezar, foco al acabar, diafragma, pasos de luz de mas
    pulso: float = .4                            # cuanto se mueve quien lleva la camara
    fuerza: float | None = None                  # cuanto retoca el revelado, de 0 a 1; nada, lo normal
    suena: tuple = field(default_factory=tuple)  # sonidos de la escena, su volumen y, si se repiten a golpes, cada cuantos segundos
    muestras: int = 8                            # imagenes que se suman en cada fotograma; mas donde algo pasa deprisa junto a la camara


DIA, NOCHE = ("ambiente_dia", .5), ("ambiente_noche", .5)
TOMAS: dict[str, Toma] = {
    # manana: el barrio se despierta
    "alba": Toma(2, [(0, "hora 8.05"), (0, "camara -50500 105800 12500 -16 -14 58"), (10, "cuenta")], "plano", "-50500 105800 12500 -16 -14 58", "-45500 104600 12050 -11 -12 58",
                 "aerial helicopter shot at sunrise over a working class neighbourhood of brick apartment blocks in Madrid, long shadows, hazy golden light, city skyline on the horizon",
                 ("08:05", "Las Águilas"), pulso=.25, suena=(DIA,)),
    "lago": Toma(2, [(0, "hora 8.7"), (0, "camara 51700 104600 6590 -6 -2 60"), (6, "figura m04 52040 105440 6530 -84 330"), (.9, "cuenta")], "plano", "51700 104600 6590 -6 -2 60", "51750 103900 6600 2 -2 60",
                 "a woman jogging on the grass beside a park lake in the early morning, a tall thin fountain water jet spraying straight up in the middle of the lake, trees, soft golden backlight, calm water reflections",
                 ("08:40", "El lago"), (900, 700, 2.8), suena=(DIA, ("pisada", .32, .34))),
    "mercado": Toma(2, [(0, "hora 9.2"), (0, "camara -22900 102670 7330 -19.5 -3 84"), (7, "cuenta")], "plano", "-22900 102670 7330 -19.5 -3 84", "-22330 102470 7322 -23 -3 78",
                    "inside a traditional Spanish neighbourhood food market, fruit and fish stalls, shoppers and vendors, fluorescent and daylight mix", ("09:10", "El mercado"), (600, 500, 2.8), .5, suena=(("ambiente_dia", .3),)),
    "hangar": Toma(2, [(0, "hora 10.2"), (0, "camara -152200 138900 8750 -122 -1 58"), (6, "figura h08 -152700 138050 8614 -120")], "plano", "-152200 138900 8750 -122 -1 58", "-152420 138560 8762 -122 1 50",
                   "an older man seen from behind looking at small propeller planes parked on the apron of an old aerodrome, morning sun", ("10:15", "Cuatro Vientos"), (980, 600, 2.4), suena=(DIA, ("motor_avion", .1))),
    # dia: todo en marcha
    "finat": Toma(2, [(0, "hora 12.5"), (0, "camara -9545 55193 6880 -54 1 58"), (5, "figura h02 -9330 55005 6680 -54 120"), (0, "figura m03 -9255 55050 6680 -54 120"), (.6, "cuenta")], "plano", "-9545 55193 6880 -54 1 58", "-9440 55048 6880 -53 1 56",
                  "a neighbourhood shopping street in Madrid at midday, brick apartment buildings with green awnings, plain unbranded parked cars with no badges or emblems, plane trees, pedestrians", ("12:30", "Rafael Finat"), (1800, 1800, 4), suena=(DIA,)),
    "taller": Toma(1, [(0, "hora 10.3"), (0, "orden LS.Gente 0"), (0, "camara -61345 124360 7446 -152 -1 64"), (7, "figura m01 -61950 124018 7316 27 125"), (.2, "cuenta")], "plano", "-61345 124360 7446 -152 -1 64", "-61375 124390 7444 -150 -1 60",
                   "a young woman walking out of a small car repair shop towards the camera, brick building, midday light", lente=(560, 250, 2.4), suena=(DIA, ("pisada", .32, .52))),
    "pump": Toma(1, [(0, "orden LS.Gente 64"), (0, "hora 14"), (0, "bici 23519 152106 7233 -25"), (.5, "sigue pump_norte 620"), (3.5, "cuenta")], "vigila", "27100 152900 7325 -135 0 58", "26700 152800 7328 -112 0 58",
                 "a BMX rider going over the dirt humps of a pump track in a city park, trees and apartment blocks behind", lente=(1200, 700, 2.8), suena=(DIA, ("ruedas", .3)), muestras=16),
    "tren": Toma(1, [(0, "hora 14.5"), (0, "camara 44319 16708 6714 -122 -1 70"), (5, "figura m02 43940 16210 6561 -34"), (0, "figura h06 43700 15945 6561 -50"), (0, "figura m06 43560 15650 6561 -20"), (2, "tren 1 -150"), (4.2, "cuenta")], "plano", "44319 16708 6714 -122 -1 70", "44250 16600 6716 -122 -1 66",
                 "a metro train arriving at an elevated open air station platform, passengers waiting, bright daylight", suena=(("tren", .8), ("ambiente_dia", .2)), muestras=16),
    "boveda": Toma(1, [(0, "hora 15"), (0, "camara 14268 13612 6895 -16 4 76"), (7, "figura m05 15470 12970 6735 170 150"), (0, "figura h04 15870 13300 6735 164 160"), (0, "figura m07 15070 13350 6735 -12 140"), (.6, "cuenta")],
                   "plano", "14268 13612 6895 -16 4 76", "14618 13512 6905 -15 4.5 74",
                   "inside a 1980s shopping centre gallery with a long barrel vault glass skylight, shoppers walking, polished floor reflections", lente=(1100, 900, 3.2), suena=(("ambiente_dia", .3),)),
    "taxi": Toma(1, [(0, "hora 16"), (0, "lleva taxi"), (3, "coche taxi 38025 19025 5938 0 carril"), (1, "ruta plaza_coche 1300"), (3.5, "cuenta")], "pegada", "520 -260 60 152 -2 62", "430 -330 75 142 -3 62",
                 "car to car tracking shot of a plain unbranded white taxi with no badges or emblems driving through a Madrid neighbourhood, afternoon sun flares, motion blur on the wheels and road", lente=(560, 520, 2.8), pulso=.6, suena=(("motor", .5), DIA)),
    "colegio": Toma(1, [(0, "hora 11"), (0, "camara -66810 94250 8090 137.5 6 68"), (7, "cuenta")], "plano", "-66810 94250 8090 137.5 6 68", "-66860 94195 8090 137 6 67",
                    "exterior of a large brick school building in Madrid on a sunny morning, nobody around", suena=(DIA,)),
    # el silencio
    "lluvia": Toma(2, [(0, "hora 22.6 1"), (0, "orden LS.Trafico 12"), (0, "camara -10155 54770 6791 -56 2 52"), (11, "figura h02 -9390 54050 6671 -129 135"), (1.5, "cuenta")], "plano", "-10155 54770 6791 -56 2 52", "-10110 54705 6789 -58 2 50",
                   "a man crossing a wet neighbourhood street alone at night in the rain, street lamps and shop windows reflected on the asphalt, plain unbranded parked cars",
                   ("22:35", "Aquí se conoce todo el mundo"), (900, 1100, 2), suena=(("lluvia", .8), ("pisada", .32, .56))),
    # noche y dia, deprisa
    "moto": Toma(1, [(0, "hora 18.6 0"), (0, "orden LS.Trafico 22"), (0, "lleva plaza_coche"), (3, "moto 14575 18675 6664 0 carril"), (.8, "ruta intercambiador 1350"), (4.2, "cuenta")], "pegada", "-430 60 70 -4 -3 80", "-330 90 55 -8 -2 84",
                 "chasing a motorcycle down a city avenue at golden hour, low camera behind the rider, strong motion blur", pulso=.8, suena=(("motor_moto", .7),), muestras=16),
    "persecucion": Toma(1, [(0, "hora 21.3 .55"), (0, "orden LS.Gotas 0"), (0, "orden LS.Trafico 0"), (0, "lleva plaza_coche"), (8, "coche berlina 14575 18675 6664 0 carril"), (.5, "ruta intercambiador 1500"), (5.6, "avisa 3"), (.2, "patrulla tras 1650 30 1600"), (0, "patrulla tras 2500 -320 1600"), (.4, "cuenta")], "pegada", "620 60 95 184 -3 62", "520 -80 85 176 -3 66",
                        "plain unbranded police cars with flashing blue lights chasing an unbranded sedan with no emblems on a wet street at night, seen from the front, headlights glare, reflections on the asphalt", lente=(620, 620, 2.8, .2), pulso=.8, suena=(("sirena", .5), ("motor", .5)), muestras=16),
    "despegue": Toma(1, [(0, "hora 19.4 0"), (0, "orden LS.Gotas 1"), (0, "avisa 0"), (0, "orden LS.Trafico 38"), (0, "avion 0 -196000 178020 8960 4.4 3300"), (.1, "vuela 1 4.4 6"), (1.4, "cuenta")], "vigila", "-180500 177900 8790 200 4 62", "-180300 177950 8790 200 6 62",
                     "a small propeller plane taking off low over the runway at sunset, telephoto, heat haze", pulso=.6, suena=(("motor_avion", .7),)),
    "rasante": Toma(1, [(0, "avion 1 -78000 131000 13200 -34 6200"), (.1, "vuela 1 -34 -6"), (2.2, "cuenta")], "pegada", "-1350 260 330 -8 -10 74", "-1050 -240 260 10 -8 74",
                    "air to air shot of a small propeller plane flying low over the rooftops of brick apartment blocks at golden hour, a dense inland city of brick housing estates spreading to a long line of dry brown hills in the haze", pulso=.5, suena=(("motor_avion", .6),), muestras=16),
    "tres": Toma(2, [(0, "lleva taller"), (0, "hora 20.2"), (0, "camara 12650 15900 6830 -14 1 46"), (7, "figura m01 13950 15440 6735 166 150"), (0, "figura p01 13980 15560 6735 166 150"), (0, "figura h08 13920 15320 6735 166 150"), (.8, "cuenta")],
                 "plano", "12650 15900 6830 -14 1 46", "12250 16000 6838 -14 1 46",
                 "three friends, a young woman, a young man and an older man, walking side by side towards the camera across a plaza at dusk, telephoto compression", lente=(1250, 1150, 2), pulso=.5, suena=(NOCHE, ("pisada", .32, .5))),
    "nave": Toma(1, [(0, "hora 21.15 .35"), (0, "orden LS.Gotas 0"), (0, "lleva nave_fuera"), (4, "aparca furgoneta -107850 145575 8299 180"), (0, "figura h03 -108230 145395 8300 180"), (0, "figura h05 -108190 145715 8300 180"), (6, "cuenta")],
                 "pegada", "-230 85 60 -5 -4 62", "-200 95 58 -6 -4 56",
                 "a young woman seen from behind facing two men standing in front of a plain unmarked white van with its headlights on, vacant lot at night, wet ground, light haze, tense", lente=(1300, 1300, 2.4, .3), pulso=.5, suena=(NOCHE, ("motor", .3))),
    "cruces": Toma(1, [(0, "orden LS.Gotas 1"), (0, "avisa 0"), (0, "hora 19.8 0"), (0, "orden LS.Gente 0"), (0, "bici 45475 105313 6725 -36"), (.5, "sigue bajada 900"), (4, "cuenta")], "pegada", "340 130 70 201 -3 74", "300 -160 80 152 -5 74",
                   "a young woman riding a bicycle fast through a park at sunset, camera tracking in front of her, sun flare through the trees", lente=(330, 320, 2.4), pulso=.7, suena=(("ruedas", .4), DIA)),
    "sirenas": Toma(1, [(0, "hora 21.6 .4"), (0, "va -86400 56150 7440 -14"), (0, "orden LS.Gente 64"), (0, "camara -85700 55400 7486 -14 1 50"), (4, "patrulla -84750 55050 7384 28"), (0, "patrulla -84280 55290 7382 -72"), (0, "patrulla -83500 54640 7378 166"), (3.5, "cuenta")],
                    "plano", "-85700 55400 7486 -14 1 50", "-85560 55365 7480 -14 1 50",
                    "plain unbranded police cars with blue flashing lights stopped on a residential street at night, brick apartment buildings, wet ground", lente=(1000, 900, 2.4, .2), pulso=.8, suena=(("sirena", .5), NOCHE)),
    "salto": Toma(1, [(0, "avisa 0"), (0, "hora 19 0"), (0, "avion 0 -40000 60000 42000 -20 5200"), (.3, "vuela .8 -20 0"), (1, "usa"), (1.6, "cuenta")], "pegada", "-1100 260 690 -13 -17 84", "-1000 -220 640 12 -18 80",
                  "a skydiver under an open parachute canopy seen from behind, gliding high above a dense inland city of brick housing estates, patchwork of streets and parks far below, dry brown plains and low hills fading into the haze at the horizon, late afternoon", pulso=.9, suena=(("tela", .5), ("motor_avion", .2))),
    "viaducto": Toma(1, [(0, "hora 18"), (0, "camara 49391 19394 7347 -149 -6 62"), (7, "tren 1 -60"), (4, "cuenta")], "plano", "49391 19394 7347 -149 -6 62", "48700 18980 7380 -147 -7 60",
                     "a metro train arriving at an elevated station on a concrete viaduct above a square with trees, late afternoon light, drone shot", pulso=.25, suena=(("tren", .7),)),
    "alcotan": Toma(1, [(0, "hora 19.6"), (0, "camara 55680 98790 6640 60 5 50"), (6, "avion 1 68128 118534 8100 -120.3 6500"), (.1, "vuela .49 -120.3 -13"), (.6, "cuenta")], "plano", "55680 98790 6640 60 5 50", "55690 98810 6640 59 6.5 50",
                    "a small propeller plane flying very low over a park lake straight towards the camera, seen from the shore, a tall thin fountain water jet spraying straight up in the middle of the lake, trees, sunset sky reflected on the water", lente=(5200, 3000, 4), pulso=.8, suena=(("motor_avion", .8),), muestras=16),
    "biblioteca": Toma(.5, [(0, "hora 20.6"), (0, "lleva taller"), (0, "camara -33300 87300 7570 -31.3 9 66"), (6, "cuenta")], "plano", "-33300 87300 7570 -31.3 9 66", "-33150 87210 7570 -30 9 66",
                       "a modern public library building glowing at blue hour", lente=(0, 0, 0, .5), suena=(NOCHE,)),
    "gradas": Toma(.5, [(0, "hora 20.5"), (0, "camara 55680 98790 6640 66 0 60"), (6, "cuenta")], "plano", "55680 98790 6640 66 0 60", "55600 98826 6640 66 0 60",
                   "a park lake at blue hour, a tall thin fountain water jet spraying straight up in the middle of the lake, street lamps reflected on the water, silhouettes of trees", lente=(0, 0, 0, .5), suena=(NOCHE,)),
    "coche_noche": Toma(.5, [(0, "hora 22.3 .3"), (0, "lleva mercado_carga"), (2, "coche todocamino -34475 84075 7407 0 carril"), (.5, "ruta taller 1500"), (5, "cuenta")], "pegada", "-640 40 160 -2 -5 66", "-600 -20 150 0 -5 66",
                        "following a plain unbranded SUV with no badges or emblems through narrow neighbourhood streets at night, red tail lights, wet asphalt", lente=(700, 700, 2.8, .2), pulso=.8, suena=(("motor", .5),), muestras=16),
    "azotea": Toma(.5, [(0, "hora 20.7 0"), (0, "camara 30500 7000 12400 158 -14 60"), (7, "cuenta")], "plano", "30500 7000 12400 158 -14 60", "30200 7100 12380 158 -14 60",
                   "aerial view of an inland city neighbourhood at blue hour, thousands of lit windows, streets with headlights, rows of apartment blocks stretching away to a dark dry plain and low brown hills under the haze", lente=(0, 0, 0, .7), pulso=.25, suena=(NOCHE,)),
    # el final del dia
    "ocaso": Toma(1, [(0, "hora 20.05"), (0, "camara -149650 142050 8700 -150 0 50"), (6, "figura m01 -150480 141420 8543 -150"), (0, "figura p01 -150420 141570 8543 -146"), (0, "figura h08 -150560 141290 8543 -152")],
                  "plano", "-149650 142050 8700 -150 0 50", "-149560 142100 8712 -150 1 50",
                  "three friends seen from behind watching the sunset over an old aerodrome, silhouettes, small planes parked", lente=(1050, 1100, 2.4), pulso=.3, suena=(DIA,)),
}


def dura(k: str) -> float:
    return TOMAS[k].compases * COMPAS + COLA


CARTEL = ("salto", 1.4)                        # toma y segundo de la imagen que se ve antes de darle al video en la pagina


def cuadros(k: str) -> int:
    """Fotogramas del rollo. El modelo de video trabaja con 4n + 1."""
    return int(dura(k) * FPS) // 4 * 4 + 1


def guion(claves, ensaya: bool) -> list[str]:
    """Las ordenes de LatinaSurGuion.cpp para rodar esas tomas seguidas."""
    r = [f"Trailer: {'ensayo' if ensaya else 'rodaje'} de {len(claves)} tomas.", "0.5 interfaz 0", *(f"0 orden {x}" for x in CALIDAD)]
    for k in claves:
        t = TOMAS[k]
        seg = cuadros(k) / FPS + .1
        sube = any(o.split()[0] in ("coche", "avion", "bici", "moto") for _, o in t.antes)
        r += [f"0 lente {' '.join(map(str, t.lente))}".rstrip(), f"0 pulso {t.pulso}"]
        for n, (espera, orden) in enumerate(t.antes):
            if n == len(t.antes) - 1 and t.como != "plano":                 # la camara llega antes, para que la luz se asiente
                r.append(f"0.05 {t.como} 0.05 {t.de} {t.de}")
            if orden != "cuenta":
                r.append(f"{espera} {orden}")
        r.append(f"{t.antes[-1][0] if t.antes[-1][1] == 'cuenta' else 1.5} " + (f"foto {k}_a" if ensaya else f"graba {k} {FPS} {t.muestras} .5"))
        r.append(f"0 {t.como} {seg:.3f} {t.de} {t.a}")
        r.append(f"{seg:.3f} " + (f"foto {k}_b" if ensaya else "graba no"))
        r.append("0.4 corta")
        if "bici" in " ".join(o for _, o in t.antes):
            r.append("0.1 suelta")
        if sube:
            r += ["0.1 usa 1"] * (" ".join(o for _, o in t.antes).count("usa") == 0) + ["0.3 lleva plaza"]
    return r + ["1 cuenta"]


def juega(claves, ensaya: bool) -> int:
    f = SALIDA / f"{'ensayo' if ensaya else 'rodaje'}.txt"
    SALIDA.mkdir(parents=True, exist_ok=True)
    f.write_text("\n".join(guion(claves, ensaya)) + "\n", encoding="utf-8", newline="\n")
    if not ensaya:
        for k in claves:
            (RODAJE / f"{k}.rgb48").unlink(missing_ok=True)
    return subprocess.call([sys.executable, str(Path(__file__).with_name("prueba_guion.py")), str(f), "--ancho", str(ANCHO), "--alto", str(ALTO), "--espera", "3000"])


def revela(claves) -> int:
    """Pasa los rollos por el modelo de video y les da el acabado de pelicula."""
    REVELADO.mkdir(parents=True, exist_ok=True)
    lista = [{"clave": k, "que": TOMAS[k].que, "fuerza": TOMAS[k].fuerza, "cuadros": cuadros(k)} for k in claves if (RODAJE / f"{k}.rgb48").exists()]
    (RODAJE / "tomas.json").write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    for paso in ("rotulos.py", "revelado.py"):       # primero, donde hay letreros: el modelo no sabe escribir. Lo ya hecho no se repite
        r = subprocess.call([str(VIDEO), str(Path(__file__).with_name(paso)), str(RODAJE / "tomas.json")])
        if r:
            return r
    return 0


def placa(hora: str, sitio: str) -> Path:
    """Rotulo de hora y lugar, como una placa de calle."""
    from PIL import Image, ImageDraw, ImageFont
    E = 2
    f = lambda n, s: ImageFont.truetype(str(LETRA / f"BarlowCondensed-{n}.ttf"), s * E)
    a, b = f("SemiBold", 34), f("ExtraBold", 44)
    im = Image.new("RGBA", (ANCHO * E, ALTO * E))
    d = ImageDraw.Draw(im)
    la, lb = d.textlength(hora, a), d.textlength(sitio.upper(), b)
    x, y, alto = 84 * E, 664 * E, 72 * E
    ancho = la + lb + 80 * E
    d.rounded_rectangle((x, y, x + ancho, y + alto), 12 * E, fill=(16, 44, 92, 235))
    d.rounded_rectangle((x + 6 * E, y + 6 * E, x + ancho - 6 * E, y + alto - 6 * E), 8 * E, outline=(244, 240, 228, 255), width=2 * E)
    d.text((x + 24 * E, y + alto / 2), hora, font=a, fill=(246, 188, 74, 255), anchor="lm")
    d.text((x + la + 52 * E, y + alto / 2), sitio.upper(), font=b, fill=(246, 242, 230, 255), anchor="lm")
    p = SALIDA / f"placa_{hora.replace(':', '')}.png"
    im.resize((ANCHO, ALTO), Image.LANCZOS).save(p)
    return p


def cartela() -> Path:
    """La ultima imagen: el titulo, la frase, que es lo que se ha visto y de donde sale el mapa."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (ANCHO, ALTO), (14, 22, 30, 255))
    t = Image.open(ROTULO).convert("RGBA")
    im.alpha_composite(t.resize((938, 400), Image.LANCZOS), ((ANCHO - 938) // 2, 92))
    d = ImageDraw.Draw(im)
    f = lambda n, s: ImageFont.truetype(str(LETRA / f"BarlowCondensed-{n}.ttf"), s)
    d.text((960, 556), "Un barrio de verdad. Una historia inventada.", font=f("Medium", 54), fill=(246, 242, 230, 255), anchor="mm")
    d.text((960, 690), "Escenas creadas con el motor del juego y retocadas: no muestran el juego en marcha.", font=f("Medium", 25), fill=(176, 184, 190, 255), anchor="mm")
    d.text((960, 726), "Mapa hecho con datos del Ayuntamiento de Madrid, el IGN y © los colaboradores de OpenStreetMap", font=f("Medium", 25), fill=(150, 160, 168, 255), anchor="mm")
    p = SALIDA / "cartela.png"
    im.save(p)
    return p


def golpes(sonido: str, cada: float, seg: float, toma: str) -> Path:
    """Pasos o disparos: el mismo sonido repetido con su ritmo, y ninguno igual al anterior."""
    import wave

    import numpy as np
    with wave.open(str(SONIDO / f"{sonido}.wav")) as w:
        ritmo, canales = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, canales).mean(axis=1) / 32768
    azar, y = np.random.default_rng(len(toma) * 7 + len(sonido)), np.zeros((int((seg + 2) * ritmo), 2))
    for n, t in enumerate(np.arange(.05, seg + .2, cada)):
        tono = azar.uniform(.92, 1.08)
        z = np.interp(np.arange(0, len(x) - 1, tono), np.arange(len(x)), x) * azar.uniform(.7, 1)
        de, lado = int((t + azar.uniform(-.03, .03) * cada) * ritmo), .5 + (.12 if n % 2 else -.12)
        z = z[: len(y) - de]
        y[de:de + len(z)] += z[:, None] * [1 - lado, lado]
    p = SALIDA / f"son_{toma}_{sonido}.wav"
    with wave.open(str(p), "wb") as w:
        w.setparams((2, 2, ritmo, 0, "NONE", ""))
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return p


def subtitulos(ruta: Path) -> None:
    """Lo que se lee y lo que se oye, para quien no puede ver u oir el video."""
    h = lambda s: f"00:{int(s) // 60:02d}:{s % 60:06.3f}"
    fichas, t = [(0, 4, "[Suena una guitarra sola]")], 0.0
    for k, x in TOMAS.items():
        if x.rotulo and k != "alba":
            fichas.append((t + .3, t + x.compases * COMPAS - .1, f"{x.rotulo[0]} · {x.rotulo[1]}"))
        elif k == "taller":
            fichas.append((t, t + 4, "[Entran las palmas y el cajón]"))
        elif k == "moto":
            fichas.append((t, t + 4, "[La música arranca del todo]"))
        t += x.compases * COMPAS
    fichas.append((t + .3, 74, "Latina Sur. Un barrio de verdad. Una historia inventada."))
    ruta.write_text("WEBVTT\n\n" + "\n".join(f"{h(a)} --> {h(b)}\n{x}\n" for a, b, x in fichas), encoding="utf-8", newline="\n")


def monta() -> int:
    SALIDA.mkdir(parents=True, exist_ok=True)
    tomas = {k: next((r for r in (REVELADO / f"{k}.mkv", RODAJE / f"{k}.rgb48") if r.exists()), None) for k in TOMAS}
    faltan = [k for k, r in tomas.items() if r is None]
    if faltan:
        print("faltan por rodar:", ", ".join(faltan))
        return 1
    fin = 74.6
    entradas, filtros, piezas, placas, sonidos, t = [], [], [], [], [], 0.0
    for n, (k, x) in enumerate(TOMAS.items()):
        de, a = round(t * FPS), round((t + x.compases * COMPAS) * FPS)
        if tomas[k].suffix == ".rgb48":
            entradas += ["-f", "rawvideo", "-pix_fmt", "rgb48le", "-video_size", f"{ANCHO}x{ALTO}", "-framerate", str(FPS)]
        entradas += ["-i", str(tomas[k])]
        filtros.append(f"[{n}:v]trim=start_frame=3:end_frame={3 + a - de},setpts=PTS-STARTPTS,scale={ANCHO}:{ALTO}:flags=lanczos,setsar=1,fps={FPS},format=yuv420p10le[v{n}]")
        piezas.append(f"[v{n}]")
        if x.rotulo:
            placas.append((placa(*x.rotulo), de / FPS + .5, a / FPS - .35))
        if k == CARTEL[0]:
            cartel = de / FPS + CARTEL[1]
        sonidos += [(golpes(s, *cada, (a - de) / FPS, k) if cada else SONIDO / f"{s}.wav", v, de / FPS, (a - de) / FPS) for s, v, *cada in x.suena]
        t += x.compases * COMPAS
    n = len(piezas)
    resto = fin - round(t * FPS) / FPS
    entradas += ["-loop", "1", "-framerate", str(FPS), "-t", f"{resto:.3f}", "-i", str(cartela())]
    filtros.append(f"[{n}:v]scale=7680:-1,zoompan=z='1+0.00022*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={ANCHO}x{ALTO}:fps={FPS},fade=t=out:st={resto - 1.6:.2f}:d=1.5,setsar=1,format=yuv420p10le[v{n}]")
    filtros.append("".join(piezas) + f"[v{n}]concat=n={n + 1}:v=1:a=0[todo]")
    va, j = "todo", n + 1
    for p, de, a in placas:
        entradas += ["-loop", "1", "-framerate", str(FPS), "-t", f"{a - de:.3f}", "-i", str(p)]
        filtros.append(f"[{j}:v]format=rgba,fade=t=in:st=0:d=0.35:alpha=1,fade=t=out:st={a - de - .35:.2f}:d=0.35:alpha=1,setpts=PTS+{de:.3f}/TB[p{j}]")
        filtros.append(f"[{va}][p{j}]overlay=eof_action=pass:format=yuv420p10[c{j}]")
        va, j = f"c{j}", j + 1
    filtros.append(f"[{va}]fade=t=in:st=0:d=1.2,split[f1][f2];[f1]format=yuv420p[fin];[f2]scale=1600:-2:flags=lanczos,format=yuv420p[red]")
    # la musica manda; debajo, lo que se oiria alli
    entradas += ["-i", str(SONIDO / "trailer.wav")]
    pistas = [f"[{j}:a]aresample=48000,volume=0.92[m0]"]
    j += 1
    for q, (s, v, de, seg) in enumerate(sonidos, 1):
        entradas += ["-stream_loop", "-1", "-t", f"{seg + .25:.3f}", "-i", str(s)]
        filtros.append(f"[{j}:a]aresample=48000,aformat=channel_layouts=stereo,volume={v * .55:.3f},afade=t=in:d=0.12,afade=t=out:st={seg:.3f}:d=0.25,adelay={round(max(0, de - .06) * 1000)}:all=1[m{q}]")
        j += 1
    filtros += pistas
    filtros.append("".join(f"[m{q}]" for q in range(len(sonidos) + 1)) + f"amix=inputs={len(sonidos) + 1}:normalize=0:duration=first,alimiter=limit=0.95,volume=0.75,asplit[s1][s2]")
    sale, web = SALIDA / "LatinaSur_trailer.mp4", RAIZ / "Web" / "video" / "latina-sur.mp4"
    web.parent.mkdir(parents=True, exist_ok=True)
    orden = SALIDA / "filtros.txt"
    orden.write_text(";\n".join(filtros), encoding="utf-8")
    x264 = ["-c:v", "libx264", "-preset", "slow", "-r", str(FPS), "-t", f"{fin}", "-movflags", "+faststart", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-map_metadata", "-1"]
    if subprocess.call([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *entradas, "-/filter_complex", str(orden),
                        "-map", "[fin]", "-map", "[s1]", *x264, "-crf", "17", "-c:a", "aac", "-b:a", "256k", str(sale),
                        "-map", "[red]", "-map", "[s2]", *x264, "-crf", "24", "-maxrate", "7M", "-bufsize", "14M", "-c:a", "aac", "-b:a", "160k", str(web)]):
        return 1
    subtitulos(web.with_suffix(".vtt"))
    subprocess.call([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{cartel:.3f}", "-i", str(sale), "-frames:v", "1", "-vf", "scale=1600:-2:flags=lanczos", "-quality", "86", str(RAIZ / "Web" / "img" / "trailer.webp")])
    print(f"{sale}: {fin} s, {n} tomas, {sale.stat().st_size / 1e6:.0f} MB; para la web, {web.stat().st_size / 1e6:.0f} MB")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    que, *claves = sys.argv[1:] or ["ayuda"]
    malas = [k for k in claves if k not in TOMAS]
    if que not in ("ensayo", "rueda", "revela", "monta") or malas:
        print(__doc__, "\nTomas:", " ".join(TOMAS), "\nNo existen:" if malas else "", *malas)
        return 2
    claves = claves or list(TOMAS)
    return monta() if que == "monta" else revela(claves) if que == "revela" else juega(claves, que == "ensayo")


if __name__ == "__main__":
    raise SystemExit(main())
