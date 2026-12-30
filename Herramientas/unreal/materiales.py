"""Crea en Unreal las texturas y los materiales provisionales del mapa base, en Content/LatinaSur/Generado.

Uso (editor abierto, entorno conda "latinasur"):  python Herramientas/unreal/materiales.py
Antes hay que haber pasado Herramientas/mapa/texturas.py. Se puede repetir: pone al dia los que ya existen.

Los nombres (M_LS_fachada, MI_LS_suelo_acera...) son los que piden los paquetes de celda.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from unreal_mcp import ErrorMCP, espera_editor

TOOLSET = "LatinaSurEditor.LatinaSurMapaToolset"
# Capas de T_LS_Superficies, en el orden de Herramientas/mapa/texturas.py
CAPA = {n: i for i, n in enumerate(("asfalto", "baldosa", "losa", "granito", "cesped", "tierra", "balasto", "grano", "enfoscado", "ladrillo", "chapa", "teja", "grava", "agua", "hoja", "corteza", "madera",
                                         "mancha", "asfalto_roto", "hormigon", "ladrillo_fino", "cesped_seco", "corteza_pino", "corteza_oscura", "cemento", "persiana", "asfalto_viejo"))}
# clase de suelo: capa, metros por repeticion, color propio (lineal), cuanto manda el color de la ortofoto, su claridad y relieve
SUELOS = {
    "fuera": ("tierra", 2.5, (.24, .19, .13), .7, .7, 1.0),
    "calzada": ("asfalto", 2.0, (.078, .077, .077), .35, .50, 1.0),
    "acera": ("baldosa", 1.6, (.27, .26, .24), .35, .62, 1.0),
    "isleta": ("losa", 2.0, (.24, .23, .215), .35, .62, 1.0),
    "vado": ("losa", 2.0, (.22, .21, .20), .35, .62, 1.0),
    "bici": ("asfalto", 2.0, (.22, .07, .05), .5, .8, .7),
    "jardin": ("cesped", 2.0, (.052, .080, .022), .45, .55, 1.0),
    "tierra": ("tierra", 2.5, (.27, .21, .14), .7, .75, 1.0),
    "pavimento": ("losa", 2.0, (.23, .215, .19), .8, .60, 1.0),
    "asfalto": ("asfalto_viejo", 4.0, (.085, .084, .084), .5, .5, 1.0),
    "pista": ("grano", 1.0, (.2, .2, .2), 1.0, .8, .5),
    "juegos": ("grano", 1.0, (.2, .2, .2), 1.0, .8, .8),
    "huerto": ("tierra", 2.5, (.16, .12, .07), .7, .6, 1.3),
    "agua": ("agua", 6.0, (.018, .032, .028), .15, .3, .35),
    "balasto": ("balasto", 4.0, (.23, .21, .19), .4, .8, 1.0),
    "edificio": ("cemento", 3.0, (.25, .24, .22), 0, .8, 1.0),
    "bordillo": ("granito", 1.7, (.30, .295, .285), 0, .8, 1.0),
    "escalon": ("hormigon", 2.7, (.33, .31, .28), .2, .8, 1.0),
    "circuito": ("asfalto", 2.0, (.050, .045, .042), 0, .5, .8),
    "raya_roja": ("asfalto", 2.0, (.36, .060, .050), 0, .5, .5),
    "raya_blanca": ("asfalto", 2.0, (.50, .49, .47), 0, .5, .5),
}
# Lo que rompe la monotonia: otra superficie a rodales (capa, metros, color, cuanta), la misma foto girada entre medias y losas de distinto tono (lado en metros)
MEZCLAS = {
    "calzada": ("asfalto_viejo", 4.0, (.105, .102, .098), .55, 1.0, 0.0),
    "asfalto": ("asfalto_roto", 3.0, (.100, .097, .092), .42, 0.0, 0.0),
    "circuito": ("asfalto_viejo", 4.0, (.062, .058, .055), .40, 1.0, 0.0),
    "bici": ("asfalto_viejo", 4.0, (.20, .085, .065), .35, 1.0, 0.0),
    "acera": ("cemento", 3.0, (.22, .21, .195), .20, 0.0, .8),
    "isleta": ("cemento", 3.0, (.20, .19, .175), .30, 0.0, 1.0),
    "vado": ("cemento", 3.0, (.19, .18, .17), .35, 0.0, 1.0),
    "pavimento": ("cemento", 3.0, (.20, .185, .165), .34, 0.0, 1.0),
    "jardin": ("cesped_seco", 2.0, (.150, .118, .052), .50, 1.0, 0.0),
    "tierra": ("grava", 1.9, (.27, .225, .165), .45, 1.0, 0.0),
    "fuera": ("cesped_seco", 2.0, (.19, .150, .080), .58, 1.0, 0.0),
    "huerto": ("cesped", 2.0, (.060, .080, .026), .38, 1.0, 0.0),
    "escalon": ("cemento", 3.0, (.27, .255, .23), .40, 0.0, 0.0),
}

# Lo mismo para muros y modelos; el color sale del vertice. Detras del relieve, aspereza (multiplica la de la imagen) y metal
OTROS = {
    "muro_ladrillo": ("ladrillo", 1.4, (.3, .2, .15), 1.0, 1.0, 1.0, 1.0, 0.0),
    "muro_revoco": ("enfoscado", 2.0, (.33, .31, .28), 1.0, 1.0, 1.0, 1.0, 0.0),
    "muro_piedra": ("granito", 1.7, (.42, .40, .37), 0.0, 1.0, .6, 1.0, 0.0),
    "seto": ("hoja", 1.0, (.045, .075, .022), 1.0, 1.0, 1.0, 1.0, 0.0),
    "pintura": ("grano", 1.0, (.2, .2, .2), 1.0, 1.0, .15, .62, 0.0),
    "galvanizado": ("grano", 1.0, (.3, .3, .3), 1.0, 1.0, .15, .6, .85),
    "hormigon": ("hormigon", 2.7, (.36, .35, .33), 1.0, 1.0, 1.0, 1.0, 0.0),
    "corteza": ("corteza", 1.8, (.16, .13, .10), 1.0, 1.0, 1.0, 1.0, 0.0),
    "corteza_pino": ("corteza_pino", 1.6, (.20, .12, .08), 1.0, 1.0, 1.0, 1.0, 0.0),
    "corteza_oscura": ("corteza_oscura", 1.5, (.10, .08, .06), 1.0, 1.0, 1.0, 1.0, 0.0),
    "madera": ("madera", 1.0, (.25, .15, .08), 1.0, 1.0, 1.0, 1.0, 0.0),
    "plastico": ("grano", 1.0, (.2, .2, .2), 1.0, 1.0, .3, .75, 0.0),
    "vidrio": ("grano", 1.0, (.012, .014, .016), 1.0, .35, 0.0, .06, 0.0),
    # edificios hechos a mano
    "ladrillo_visto": ("ladrillo", 1.4, (.3, .2, .15), 1.0, 1.0, 1.0, 1.0, 0.0),
    "chapa": ("chapa", 2.0, (.2, .3, .4), 1.0, 1.0, 1.0, .6, 0.0),
    "aplacado": ("granito", 1.7, (.42, .40, .37), 1.0, 1.0, .5, .8, 0.0),
    "terrazo": ("losa", 2.0, (.4, .38, .34), 1.0, 1.0, .20, .38, 0.0),
    "azulejo": ("baldosa", .8, (.6, .6, .6), 1.0, 1.0, .4, .35, 0.0),
    "liso": ("cemento", 3.0, (.6, .6, .6), 1.0, 1.0, .25, 1.0, 0.0),
    "tela": ("grano", .6, (.3, .1, .1), 1.0, 1.0, .7, 1.25, 0.0),
    "acero": ("grano", 1.0, (.5, .5, .5), 1.0, 1.0, .08, .42, .9),
    "esmalte": ("grano", 1.0, (.6, .6, .6), 1.0, 1.0, .02, .22, 0.0),
}

HLSL_SUELO = """
#define FOTO(capa, q, a, b) Texture2DArraySampleGrad(Tex, TexSampler, float3(q, capa), a, b)
#define TINTA(capa, q, a, b) Texture2DArraySampleGrad(Tonos, TonosSampler, float3(q, capa), a, b)
float2 p = UV / Metros, px = DX / Metros, py = DY / Metros;
float4 t = FOTO(Capa, p, px, py), o = TINTA(Capa, p, px, py);
// manchas grandes y medianas para que la repeticion no se note de lejos
float g = FOTO(17, Mundo.xy / 5300, MDX.xy / 5300, MDY.xy / 5300).r;
float me = FOTO(17, Mundo.yx / 1430 + .31, MDX.yx / 1430, MDY.yx / 1430).r;
if (Suelta > 0.01)
{
    // la misma foto girada y a otra escala, a rodales: asi no se ve la cuadricula
    float2 r = float2(-p.y, p.x) * .77 + .37, rx = float2(-px.y, px.x) * .77, ry = float2(-py.y, py.x) * .77;
    float4 t2 = FOTO(Capa, r, rx, ry), o2 = TINTA(Capa, r, rx, ry);
    t2.ba = float2(t2.a, 1 - t2.b);
    float w = saturate((me - .5) * 14 + .5 + (o2.a - o.a) * 1.1) * Suelta;
    t = lerp(t, t2, w);
    o = lerp(o, o2, w);
}
float seg = 0;
if (Mezcla > 0.01)
{
    float2 r = UV / Metros2, rx = DX / Metros2, ry = DY / Metros2;
    float4 t3 = FOTO(Capa2, r, rx, ry), o3 = TINTA(Capa2, r, rx, ry);
    float k = FOTO(17, Mundo.xy / 2310 + .57, MDX.xy / 2310, MDY.xy / 2310).r * .6 + me * .4;
    seg = saturate((k - lerp(.60, .40, Mezcla) + (o3.a - o.a) * .035) * 26);
    t = lerp(t, t3, seg);
    o = lerp(o, o3, seg);
}
float pieza = 1;
if (Losa > 0.01)
{
    uint2 c = uint2(int2(floor(UV / Losa)) + 65536);
    uint h = (c.x * 73856093u) ^ (c.y * 19349663u);
    h = h * 1664525u + 1013904223u;
    h ^= h >> 15u;
    pieza = lerp(lerp(.86, 1.10, (h & 1023u) / 1023.0), 1, saturate((length(DX) + length(DY)) / Losa));
}
float3 tinte = select(Color.rgb <= 0.04045, Color.rgb / 12.92, pow((Color.rgb + 0.055) / 1.055, 2.4));
float2 n = (t.ba * 2 - 1) * Relieve;
Nor = float3(n, sqrt(saturate(1 - dot(n, n))));
Rug = saturate(t.g * Aspereza);
Met = Metal;
// lluvia: todo se oscurece y brilla, y en los bajos se hacen charcos
float moja = Lluvia * Moja;
if (moja > 0.01)
{
    float b = FOTO(17, Mundo.xy / 1170, MDX.xy / 1170, MDY.xy / 1170).r;
    float charco = smoothstep(0.50, 0.535, b * 0.72 + g * 0.28 + (moja - 1) * 0.12 - (o.a - 0.5) * 0.05) * moja;
    Rug = lerp(lerp(Rug, Rug * 0.42, moja), 0.03, charco);
    Nor = normalize(lerp(Nor, float3(0, 0, 1), charco * 0.97));
    Seca = lerp(1, 0.55, saturate(moja * 0.75 + charco * 0.4));
}
else Seca = 1;
return lerp(lerp(Base, Base2, seg), tinte * Claridad, Tinte * (1 - .5 * seg)) * (t.r * 2) * (o.rgb * 2) * pieza * lerp(0.84, 1.16, saturate((g - 0.42) * 6.2)) * lerp(0.75, 1.25, Tono) * Seca;
"""

HLSL_FACHADA = """
float est = floor(UV2.x);
float azar = (floor(frac(UV2.x) * 997) + 0.5) / 997;   // viene en 997 escalones: asi es el mismo en todo el edificio
float2 cel = floor(UV1);
float2 f = UV1 - cel;
// sorteo con enteros (pcg3d): Herramientas/mapa/relieve.py lo repite tal cual para poner los balcones donde tocan
uint3 h1 = uint3(uint(int(cel.x) + 64), 7u, uint(frac(UV2.x) * 997)), h2 = uint3(h1.x, uint(int(cel.y) + 64), h1.z);
#define SORTEA(v) v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
SORTEA(h1)
SORTEA(h2)
float col = (h1.x & 0xFFFFu) / 65536.0;
float sue = (h2.x & 0xFFFFu) / 65536.0;
float ed = frac(azar * 7.13);
float alto = UV2.y;
float k = 0;
if (est < 3.5)
{
    // vivienda de los 50 a los 80: columnas de terrazas y ventanas, cada vecino a su manera
    if (col < 0.34) k = sue < 0.20 ? 8 : sue < 0.34 ? 9 : sue < 0.38 ? 13 : sue < 0.62 ? 10 : sue < 0.80 ? 11 : 12;
    else if (col < 0.86) k = sue < 0.18 ? 1 : sue < 0.38 ? 2 : sue < 0.60 ? 3 : sue < 0.76 ? 4 : sue < 0.86 ? 5 : sue < 0.94 ? 6 : 7;
    else k = sue < 0.7 ? 14 : 15;
}
else if (est < 4.5) k = col < 0.38 ? 27 : col < 0.55 ? 26 : sue < 0.5 ? 28 : 29;
else if (est < 5.5) k = (cel.y + 2 > alto && col > 0.3) ? 24 : 0;
else k = ed < 0.5 ? 23 : 22;
if (cel.y < 0.5)
{
    if (est < 4.5 && alto >= 3.6 && ed > 0.45) k = col < 0.16 ? 16 : col < 0.42 ? 17 : col < 0.60 ? 18 : col < 0.76 ? 19 : col < 0.88 ? 31 : 0;
    else if (est < 4.5) k = col < 0.14 ? 16 : col < 0.70 ? 20 : col < 0.86 ? 14 : est > 3.5 ? 21 : 0;
    else if (est < 5.5) k = col < 0.22 ? 25 : col < 0.32 ? 16 : 0;
    else k = col < 0.12 ? 16 : k;
}
float cabe = (cel.y > -0.5 && cel.y + 0.96 < alto && Color.a > 0.5) ? 1 : 0;
float2 q = float2(f.x, 1 - f.y);
float4 c = Texture2DArraySampleGrad(Huecos, HuecosSampler, float3(q, k), DX1 * float2(1, -1), DY1 * float2(1, -1));
float4 d = Texture2DArraySampleGrad(HuecosN, HuecosNSampler, float3(q, k), DX1 * float2(1, -1), DY1 * float2(1, -1));
float m = c.a * cabe;

#define FOTO(capa, q, a, b) Texture2DArraySampleGrad(Muros, MurosSampler, float3(q, capa), a, b)
float muro = est < 0.5 ? 8 : est < 3.5 ? (frac(azar * 3.71) < 0.6 ? 9 : 20) : est < 4.5 ? (ed < 0.55 ? 20 : 8) : est < 5.5 ? 10 : (ed < 0.6 ? 9 : 8);
float lado = muro < 8.5 ? 2.0 : muro < 9.5 ? 1.4 : muro < 10.5 ? 2.0 : 2.7;
float4 w = FOTO(muro, UV0 / lado, DX0 / lado, DY0 / lado);
float3 w2 = Texture2DArraySampleGrad(Tonos, TonosSampler, float3(UV0 / lado, muro), DX0 / lado, DY0 / lado).rgb;
float3 tinte = select(Color.rgb <= 0.04045, Color.rgb / 12.92, pow((Color.rgb + 0.055) / 1.055, 2.4));
float3 base = tinte * (w.r * 2) * (w2 * 2);
// frente de forjado a la vista en parte de los bloques de ladrillo, y zocalo
float forjado = (est > 0.5 && est < 3.5 && ed > 0.62 && UV1.y > 0.9) ? 1 - smoothstep(0.075, 0.085, f.y) : 0;
base = lerp(base, float3(0.46, 0.43, 0.38) * (0.9 + 0.2 * w.g), forjado);
base = lerp(base, float3(0.26, 0.25, 0.23) * (w.r * 2), (est < 4.5 && UV0.y < 0.55) ? 0.75 : 0);
// suciedad: chorretones que bajan, mancha grande y la salpicadura de la acera
float s = FOTO(17, float2(UV0.x / 3.1, UV0.y / 27), float2(DX0.x / 3.1, DX0.y / 27), float2(DY0.x / 3.1, DY0.y / 27)).r;
float s2 = FOTO(17, UV0 / 13, DX0 / 13, DY0 / 13).r;
base *= 1 - .34 * saturate((s - 0.49) * 13) * lerp(1, .55, saturate(f.y * 2.6));
base *= lerp(0.88, 1.10, saturate((s2 - 0.42) * 6.2));
base *= lerp(0.74, 1, saturate(UV0.y / 1.3 + (s2 - .5) * 5));
float2 nw = (w.ba * 2 - 1) * (1 - forjado);
float2 nd = (d.rg * 2 - 1) * float2(1, -1);
float tapa = step(0.75, m);
Rug = lerp(w.g, d.b, tapa);
Vid = d.a * tapa;
base = lerp(base, c.rgb, m);
// de noche, unas ventanas si y otras no: cada piso con su luz, y alguna tele
uint3 h3 = uint3(h2.x ^ 0x5bd1e995u, h2.y + 77u, h2.z);
SORTEA(h3)
Emi = 0;
Bri = .35;
if (Vid > 0.05)
{
    float quien = (h3.x & 0xFFFFu) / 65536.0, luz = (h3.y & 0xFFFFu) / 65536.0;
    bool portal = abs(k - 16) < .5, tienda = abs(k - 18.5) < 1 || k > 30.5, calle = tienda || portal;      // los demas bajos son viviendas
    float prende = smoothstep(0.35, 0.75, Noche) * ((quien < (tienda ? 0.24 : portal ? 0.70 : 0.36)) ? 1 : 0);
    float3 tono = luz < 0.72 ? float3(1.0, 0.66, 0.34) : luz < 0.90 ? float3(1.0, 0.84, 0.62) : float3(0.42, 0.60, 1.0);
    // el cuarto que hay detras: una caja de 3 x 2,9 m en la que se busca donde da la vista
    float3 vi = normalize(Ojo);
    float3 r = float3(-vi.x / 3.0, -vi.y / 2.9, max(vi.z, 0.07) / (tienda ? 6.0 : 4.0));
    float3 inv = 1 / max(abs(r), 1e-4);
    float3 choca = float3(r.x > 0 ? 1 - f.x : f.x, r.y > 0 ? 1 - f.y : f.y, 1) * inv;
    float l = min(choca.x, min(choca.y, choca.z));
    float3 h = float3(f.x, f.y, 0) + r * l;
    float3 dentro = lerp(float3(.60, .54, .44), float3(.46, .52, .54), frac(luz * 7.3));
    if (choca.y <= l) dentro = r.y > 0 ? float3(.70, .68, .64) : float3(.27, .17, .10);
    if (portal)
    {
        // el portal: zocalo de marmol, buzones en la pared y el ascensor al fondo
        float veta = .85 + .3 * frac(sin(floor(h.x * 7 + h.z * 9) * 12.99 + floor(h.y * 5) * 78.23) * 437.585);
        if (choca.y > l) dentro = h.y < .40 ? float3(.40, .32, .24) * veta : float3(.66, .62, .54);
        else if (r.y < 0) dentro = float3(.46, .43, .38) * veta;
        if (choca.z <= l && abs(h.x - .66) < .16 && h.y < .74) dentro = abs(h.x - .66) < .006 || abs(h.x - .66) > .145 ? float3(.10, .10, .11) : float3(.46, .47, .49);
        if (choca.x <= l && abs(h.z - .42) < .20 && abs(h.y - .54) < .10) dentro = float3(.40, .33, .20) * (step(.10, frac(h.z * 20)) * step(.12, frac(h.y * 15)) * .75 + .25);
    }
    else if (tienda)
    {
        // que vende: relieve.py reparte los rotulos con este mismo sorteo, en el orden de ROTULOS (de panaderia a inmobiliaria)
        // GA: piezas a lo ancho, baldas, lo que llenan y cuanto varia. GB: color y forma (0 caja, 1 redonda por arriba, 2 rueda, 3 colgada). GC: segundo color y mezcla de vivos. GD: la pared
        const float4 GA[16] = {float4(8., 5., 0.46, 0.14), float4(5., 3.4, 0.66, 0.1), float4(30., 4.2, 0.6, 0.24), float4(26., 8., 0.62, 0.22), float4(3., 1.25, 0.8, 0.), float4(15., 6., 0.52, 0.38), float4(17., 5.5, 0.55, 0.36), float4(11., 6., 0.34, 0.1), float4(20., 3.2, 0.46, 0.22), float4(21., 5.5, 0.6, 0.26), float4(7., 6.5, 0.44, 0.12), float4(4., 2.3, 0.9, 0.), float4(11., 1.9, 0.74, 0.14), float4(34., 2.1, 0.7, 0.1), float4(5., 3.2, 0.9, 0.), float4(6., 3.2, 0.8, 0.)};
        const float4 GB[16] = {float4(0.5, 0.26, 0.09, 1.), float4(0.6, 0.07, 0.03, 0.), float4(0.04, 0.12, 0.05, 1.), float4(0.74, 0.78, 0.76, 0.), float4(0.5, 0.55, 0.58, 0.), float4(0.24, 0.25, 0.27, 0.), float4(0.5, 0.5, 0.5, 0.), float4(0.02, 0.02, 0.03, 1.), float4(0.4, 0.22, 0.1, 1.), float4(0.4, 0.4, 0.4, 0.), float4(0.26, 0.13, 0.06, 1.), float4(0.72, 0.74, 0.76, 2.), float4(0.34, 0.05, 0.035, 3.), float4(0.1, 0.1, 0.13, 3.), float4(0.02, 0.02, 0.022, 2.), float4(0.78, 0.78, 0.76, 0.)};
        const float4 GC[16] = {float4(0.66, 0.42, 0.18, 0.), float4(0.3, 0.48, 0.05, 0.25), float4(0.36, 0.16, 0.04, 0.1), float4(0.16, 0.5, 0.36, 0.12), float4(0.34, 0.38, 0.42, 0.), float4(0.62, 0.3, 0.04, 0.2), float4(0.5, 0.5, 0.5, 1.), float4(0.2, 0.09, 0.04, 0.1), float4(0.1, 0.06, 0.04, 0.1), float4(0.4, 0.4, 0.4, 1.), float4(0.05, 0.05, 0.06, 0.15), float4(0.66, 0.7, 0.74, 0.), float4(0.52, 0.2, 0.13, 0.), float4(0.52, 0.48, 0.42, 0.55), float4(0.035, 0.035, 0.038, 0.), float4(0.7, 0.74, 0.8, 0.25)};
        const float GD[16] = {0.2, 0.16, 0.07, 0.55, 0.3, 0.14, 0.11, 0.58, 0.12, 0.11, 0.26, 0.42, 0.58, 0.34, 0.24, 0.48};
        uint3 ht = uint3(uint(int(cel.x) + 64), uint(int(cel.y) + 200), uint(frac(UV2.x) * 997) + 1000u);
        SORTEA(ht)
        uint vende = (ht.y & 0xFFFFu) >> 12u;
        float4 ga = GA[vende], gb = GB[vende], gc = GC[vende];
        float2 e = (choca.x <= l ? float2(h.z * 2, h.y) : h.xy) * ga.xy, fe = frac(e);
        // de tres a cinco envases iguales seguidos, y cada uno algo mas claro o mas oscuro
        uint q = uint(int(floor(e.x / 4 + frac(floor(e.y) * .37))) + 40) * 7919u + uint(int(floor(e.y)) + 9) * 104729u + h3.z;
        q ^= q >> 13u; q *= 1274126177u; q ^= q >> 16u;
        float3 genero = float3(q & 255u, (q >> 8u) & 255u, (q >> 16u) & 255u) / 255.0;
        float uno = frac(sin(floor(e.x) * 12.99 + floor(e.y) * 78.23) * 43758.5);
        float lleno = saturate(ga.z + ga.w * (1.5 * genero.g + .5 * uno - 1)), hay, ra = length((fe - float2(.5, .47)) / .44);
        if (gb.w < .5) hay = step(fe.x, .88) * step(fe.y, lleno);
        else if (gb.w < 1.5) hay = step(length(float2((fe.x - .46) / .45, max(fe.y - lleno * .4, 0) / (lleno * .6))), 1);
        else if (gb.w < 2.5) hay = step(ra, 1) * (.30 + .70 * step(.52, ra));
        else hay = step(fe.x, .80) * step(1 - lleno, fe.y);
        float3 color = lerp(lerp(gb.rgb, gc.rgb, genero.r), lerp(dot(genero, .333), genero, .5) * .62 + .07, gc.w) * (.62 + .6 * uno);
        if (vende == 1u)
        {
            // la fruta, pieza a pieza y al tresbolillo, en su caja
            float2 pf = fe * float2(7, 6);
            pf.x += .5 * step(1, fmod(floor(pf.y), 2));
            float2 pz = frac(pf) - .5;
            float bola = dot(pz, pz) * 4, cual = frac(sin(dot(floor(pf), float2(12.99, 78.23)) + uno * 40) * 43758.5);
            color = fe.y < .26 ? float3(.30, .20, .10) : color * (.7 + .5 * cual) * (bola < 1 ? .55 + .55 * sqrt(1 - bola) + .5 * pz.y : .22);
        }
        if (choca.y > l && h.y < .84) dentro = gb.w < 1.5 && fe.y < .12 ? float3(.35, .34, .32) : lerp(GD[vende] * float3(1, .96, .90), color, hay);
    }
    else
    {
        float lm = .55 * inv.z;
        float2 hm = f + r.xy * lm;
        bool mueble = (abs(hm.x - lerp(.2, .8, frac(luz * 5.1))) < .13 && hm.y < .74) || (abs(hm.x - lerp(.3, .7, frac(quien * 9.7))) < .26 && hm.y < .33);
        if (mueble && lm < l) { dentro = lerp(float3(.16, .09, .05), float3(.20, .21, .24), frac(luz * 23.0)) * (.8 + .4 * hm.y); h = float3(hm, .55); }
    }
    float3 q2 = (h - float3(.5, .88, .5)) * float3(3, 2.9, tienda ? 6.0 : 4.0);
    float cae = calle ? .55 : 1 / (.35 + dot(q2, q2) * .42);
    // visillos: corridos del todo, a medias o quitados
    float corre = frac(quien * 17.3), abre = corre < .25 ? 0 : corre < .62 ? lerp(.05, .20, frac(luz * 11.0)) : 1;
    float visillo = calle ? 0 : smoothstep(abre, abre + .012, abs(f.x - .5 + .04 * (frac(luz * 31.0) - .5)));
    float pliegue = .74 + .26 * sin(f.x * 118 + 2.2 * sin(f.x * 41 + luz * 9));
    float3 tejido = lerp(float3(.50, .48, .43), float3(.42, .37, .30), frac(luz * 19.0)) * pliegue;
    float3 vista = lerp(dentro * (calle ? .16 : .055) * (1 - .6 * h.z), tejido * .62, visillo * .9);
    base = lerp(base, vista, Vid * .92);
    Emi = Vid * prende * tono * lerp(dentro * cae * 1.9, tejido * .85, visillo * .8) * lerp(16, 60, frac(luz * 13.7));
    // ningun cristal esta a plomo: cada hoja refleja un trozo de cielo distinto
    float2 ladea = (float2(h3.z & 255u, (h3.z >> 8u) & 255u) / 255.0 - .5) * .022 + (frac(f.x * 2) < .5 ? .006 : -.006);
    nd += ladea + (FOTO(17, UV0 / 1.7, DX0 / 1.7, DY0 / 1.7).ba * 2 - 1) * .05;
    Rug = lerp(Rug, .045, Vid);
    Bri = lerp(.35, .85, Vid);
}
float2 n = lerp(nw, nd, tapa) * 0.9;
Nor = float3(n, sqrt(saturate(1 - dot(n, n))));
return base;
"""

HLSL_CUBIERTA = """
bool teja = Color.a > 0.5;
// en los tejados inclinados la v del vertice baja por la pendiente, como las filas de la imagen
float lado = teja ? 2.2 : 1.9;
float4 t = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV / lado, teja ? 11 : 12), DX / lado, DY / lado);
float3 o = Texture2DArraySampleGrad(Tonos, TonosSampler, float3(UV / lado, teja ? 11 : 12), DX / lado, DY / lado).rgb;
float g = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV / 23, 17), DX / 23, DY / 23).r;
float g2 = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV.yx / 6.1, 17), DX.yx / 6.1, DY.yx / 6.1).r;
float3 tinte = select(Color.rgb <= 0.04045, Color.rgb / 12.92, pow((Color.rgb + 0.055) / 1.055, 2.4));
float2 n = (t.ba * 2 - 1) * (teja ? 1.0 : 0.6);
Nor = float3(n, sqrt(saturate(1 - dot(n, n))));
Rug = saturate(t.g);
return tinte * 0.72 * (t.r * 2) * (o * 2) * lerp(0.78, 1.18, saturate((g - 0.42) * 6.2)) * lerp(0.85, 1.1, saturate((g2 - 0.42) * 6.2));
"""

SRGB = "select({0} <= 0.04045, {0} / 12.92, pow(({0} + 0.055) / 1.055, 2.4))"

# Pintura vial gastada: el arido asoma por el desgaste y a trozos falta del todo
HLSL_MARCA = """
float4 a = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV / 1.7, 0), DX / 1.7, DY / 1.7);
float g = Texture2DArraySampleGrad(Tex, TexSampler, float3(UV / 9.3, 17), DX / 9.3, DY / 9.3).r;
float gasto = saturate((g - 0.44) * 7.5);
Mas = a.r * 1.1 + 0.42 - gasto * 0.55;
Rug = 0.72;
float3 c = @SRGB@;
return c * lerp(0.62, 0.92, saturate(1.15 - gasto * 0.7)) * lerp(0.88, 1.08, a.r);
""".replace("@SRGB@", SRGB.format("Color.rgb"))

# La lamina se acerca a la camara por el rayo de vision: no se mueve en pantalla y no se pelea con el suelo
HLSL_ACERCA = "float l = length(D); return D / max(l, 1.0) * min(l * 0.006, 90.0);"

HLSL_HOJA = """
float3 c = @SRGB@;
// de cerca: el nervio, las venas y el borde algo mas claro. La u va del rabo a la punta y la v, a lo ancho
float2 q = UV * 10;
float fino = saturate(1.4 - (length(DX) + length(DY)) * 140);
float nervio = 1 - smoothstep(.010, .030, abs(q.y));
float vena = smoothstep(.82, .97, abs(frac(q.x * 6.5 - abs(q.y) * 3.4) * 2 - 1)) * step(.02, abs(q.y));
c = lerp(c, c * float3(1.5, 1.42, 1.25), fino * saturate(nervio + vena * .35));
Rug = lerp(0.55, 0.42, fino * (1 - nervio));
Sub = c * float3(0.95, 1.02, 0.30) * lerp(0.8, 1.2, Tono) * (1 - .45 * fino * nervio);
return c * lerp(float3(0.80, 0.86, 0.85), float3(1.22, 1.12, 1.0), Tono);
""".replace("@SRGB@", SRGB.format("Color.rgb"))

# Blanco, grises, negro y plata mandan; los demas, uno de cada
HLSL_COCHE = """
static const float3 Carta[12] = {float3(.80, .80, .78), float3(.72, .73, .73), float3(.42, .43, .45), float3(.14, .145, .155), float3(.050, .052, .056), float3(.012, .012, .014),
                                 float3(.32, .33, .34), float3(.022, .055, .16), float3(.30, .014, .016), float3(.10, .16, .24), float3(.055, .085, .070), float3(.36, .30, .22)};
int k = clamp((int)round(Cual), 0, 11);
bool metalizado = k >= 2 && k != 5 && k != 8;
// debajo va la pintura, con su purpurina si es metalizada, y encima el barniz, que es el que hace de espejo
Met = metalizado ? 0.75 : 0.0;
float polvo = saturate((Tono - 0.35) / 0.3);
Rug = metalizado ? 0.34 : 0.50;
Barniz = lerp(1.0, 0.72, polvo);
Mate = lerp(0.025, 0.16, polvo * polvo);
return lerp(Carta[k] * (metalizado ? 1.25 : 1.0), float3(.30, .27, .23), 0.12 * polvo);
"""

HLSL_LUZ = """
float3 c = @SRGB@;
float vivo = max(Color.r, max(Color.g, Color.b)) - min(Color.r, min(Color.g, Color.b));
// el blanco calido es de farola y se enciende al anochecer; el frio, de faro, y ese lo enciende el juego
float farola = (Color.r - Color.b > 0.01 && vivo < 0.2) ? smoothstep(0.4, 0.6, Noche) : 0;
float faro = (Color.b - Color.r > 0.09 && Color.r > 0.8) ? 1 : 0;
Emi = c * (smoothstep(0.52, 0.62, vivo) * Brillo + farola * float3(1.0, 0.72, 0.42) * 900 + faro * 2600);
Rug = 0.12;
return c * 0.85;
""".replace("@SRGB@", SRGB.format("Color.rgb"))

# Agua del estanque: tres ondas que se cruzan y, alrededor del surtidor, los circulos y la espuma que levanta
HLSL_AGUA = """
float2 p = Mundo.xy / 100;
#define ONDA(esc, vel) (Texture2DArraySampleGrad(Tex, TexSampler, float3(p / esc + Reloj * vel, 13), MDX.xy / (100 * esc), MDY.xy / (100 * esc)).ba * 2 - 1)
float2 n = ONDA(7.3, float2(.012, .007)) * .30 + ONDA(3.1, float2(-.021, .015)) * .26 + ONDA(1.27, float2(.030, -.040)) * .14;
float2 d = p - Centro.xy / 100;
float r = max(length(d), .01);
n += d / r * sin(r * 5.0 - Reloj * 6.5) * exp(-r / 7.0) * .20;
float g = Texture2DArraySampleGrad(Tex, TexSampler, float3(p / 1.9 + d / r * Reloj * -.25, 17), MDX.xy / 190, MDY.xy / 190).r;
float espuma = saturate((exp(-r / 2.1) * 1.9 - .12) * (g * 2.2 - .35));
Nor = normalize(float3(n * .55, 1));
Rug = lerp(.03, .6, espuma);
return lerp(float3(.010, .019, .014), float3(.62, .66, .66), espuma);
"""

# Agua en el aire: canal rojo, velocidad; alfa, lo tupida que es. Se deshace en puntos y el suavizado temporal la vuelve niebla
HLSL_CHORRO = """
float2 e1 = float2(.9, 2.6), e2 = float2(.31, 1.1);
float sube = Reloj * (Color.r * 8.5 + .6);
float a = Texture2DArraySampleGrad(Tex, TexSampler, float3((UV + float2(0, sube)) / e1, 17), DX / e1, DY / e1).r;
float b = Texture2DArraySampleGrad(Tex, TexSampler, float3((UV + float2(.4, sube * 1.15)) / e2, 7), DX / e2, DY / e2).r;
float cara = saturate(abs(dot(normalize(N), normalize(V))));
float h = Color.a * saturate((a * .55 + b * .45 - .42) * 3.2 + .35) * smoothstep(0, .75, cara);
float r = frac(52.9829189 * frac(dot(Parameters.SvPosition.xy + 5.588238 * float(View.StateFrameIndexMod8), float2(.06711056, .00583715))));
Mas = h > r ? 1 : 0;
Rug = .35;
Sub = float3(.80, .84, .86);
return float3(.82, .85, .87);
"""

HLSL_CRISTAL = """
float3 c = @SRGB@;
Rug = .04;
Opa = Color.a;
return c;
""".replace("@SRGB@", SRGB.format("Color.rgb"))

# Lluvia: el color dice de donde sale cada gota dentro del cubo; se recoloca alrededor de la camara, asi que no viaja con ella
HLSL_LLUVIA = """
float L = 1000;
float3 p = frac(Color.rgb + float3(0.02, -0.03, -1.05 - 0.25 * Color.r) * Reloj - Ojo / L);
float3 va = (p - Color.rgb) * L;
return Lluvia > 0.02 ? va : float3(0, 0, -50000);
"""

HLSL_HUMO = """
float2 q = UV * 2 - 1;
float r = length(q);
float a = Texture2DArraySample(Tex, TexSampler, float3(UV * 0.55 + Tono * 3.7 + Vivo * 0.12, 17)).r;
float b = Texture2DArraySample(Tex, TexSampler, float3(UV * 1.3 - Tono * 1.9 + Vivo * 0.2, 17)).r;
Opa = saturate((1 - smoothstep(0.15, 1.0, r + (0.5 - a) * 0.8)) * (0.45 + b)) * Vivo * 0.62;
return lerp(float3(0.022, 0.021, 0.020), float3(0.42, 0.40, 0.37), Tono);
"""

HLSL_FUEGO = """
float2 q = UV * 2 - 1;
float a = Texture2DArraySample(Tex, TexSampler, float3(UV * 0.5 + Tono * 5.1 + float2(0, Reloj * 0.35), 17)).r;
float b = Texture2DArraySample(Tex, TexSampler, float3(UV * 1.2 - Tono * 2.3 + float2(0, Reloj * 0.7), 17)).r;
float calor = saturate((1 - length(q)) * 1.5 + (a - 0.5) * 1.4 + (b - 0.5) * 0.5) * Vivo;
Opa = saturate(calor * 1.8);
Emi = lerp(float3(1.0, 0.13, 0.015), float3(1.0, 0.62, 0.20), smoothstep(0.25, 0.85, calor)) * calor * 26000;
return float3(0.02, 0.01, 0.005);
"""

# Senales de los encargos: se ven igual de dia que de noche porque su luz sigue a la exposicion de la camara
HLSL_SENAL = """
float3 c = @SRGB@;
Opa = Color.a;
Emi = c * lerp(9000, 14, smoothstep(0.1, 0.8, Noche));
return c * 0.2;
""".replace("@SRGB@", SRGB.format("Color.rgb"))

HLSL_LAMPARA = """
float3 c = @SRGB@;
Rug = .5;
Emi = c * Brillo;
return c;
""".replace("@SRGB@", SRGB.format("Color.rgb"))

# Hierba de verdad alrededor de la camara. La v va de la tierra a la punta; el verde y lo seco, con las mismas manchas que el cesped de debajo
HLSL_HIERBA = """
float me = Texture2DArraySampleLevel(Tex, TexSampler, float3(Mundo.yx / 1430 + .31, 17), 1).r;
float k = Texture2DArraySampleLevel(Tex, TexSampler, float3(Mundo.xy / 2310 + .57, 17), 1).r * .6 + me * .4;
float seca = saturate((k - .50) * 26 + (Tono - .5) * .9);
float3 c = lerp(float3(.060, .098, .022), float3(.185, .148, .062), seca) * lerp(.72, 1.28, frac(Tono * 7.7));
c *= lerp(.38, 1.22, UV.y);
Rug = .58;
Sub = c * float3(1.0, 1.05, .38);
return c;
"""
HLSL_MECE = """
float f = Mundo.x * .012 + Mundo.y * .009;
float r = sin(Reloj * 1.3 + f) * .6 + sin(Reloj * 2.9 + f * 2.7) * .4;
// a lo lejos se agacha hasta desaparecer: asi no se ve donde acaba
float quita = smoothstep(17, 25, length(Mundo.xy - Ojo.xy) / 100);
return float3(1, .45, 0) * (r * .5 + .3) * UV.y * UV.y * 1.7 + float3(0, 0, -UV.x * 125 * UV.y * quita);
"""

# Cumulos de buen tiempo, en kilometros. Cubre dice cuanto cielo tapan; Corre, lo que se los ha llevado el viento
HLSL_NUBES = """
float3 p = Mundo / 100000.0 + float3(Corre, Corre * .35, 0);
// Donde hay nube: tres ruidos lisos, cada uno girado respecto al anterior para que no se vea la cuadricula. Pasa de nada a todo poco a poco: el borde lo recorta el ruido con volumen
struct Liso
{
	float2 g(float2 i) { uint2 u = uint2(int2(i)) * uint2(1597334673u, 3812015801u); uint h = (u.x ^ u.y) * 1597334673u; h = (h ^ (h >> 15)) * 2246822519u; return float2(h & 0xffffu, h >> 16) / 32767.5 - 1; }
	float r(float2 q)
	{
		float2 i = floor(q), f = q - i, s = f * f * f * (f * (f * 6 - 15) + 10);
		return 1.6 * lerp(lerp(dot(g(i), f), dot(g(i + float2(1, 0)), f - float2(1, 0)), s.x), lerp(dot(g(i + float2(0, 1)), f - float2(0, 1)), dot(g(i + 1), f - 1), s.x), s.y);
	}
} z;
float w = z.r(float2(.87 * p.x + .5 * p.y, .87 * p.y - .5 * p.x) / 5.3) * .60 + z.r(float2(.8 * p.x - .6 * p.y, .6 * p.x + .8 * p.y) / 2.3 + 7) * .32 + z.r(float2(.28 * p.x + .96 * p.y, .28 * p.y - .96 * p.x) / .95) * .10;
w += (Cubre - .4) * 1.15;
if (w < -.36) return 0;                          // ni con el ruido a favor llega aqui la nube
// El ruido viene con gamma de color: la raiz se la quita
float a = sqrt(Texture3DSampleLevel(Ruido, RuidoSampler, p / 5.3, 0).r), b = sqrt(Texture3DSampleLevel(Ruido, RuidoSampler, p / 1.21 + a * .04, 0).r);
float e = sqrt(Texture3DSampleLevel(Ruido, RuidoSampler, p / .33 + b * .05, 0).r);
// El ruido con volumen mueve tambien el borde: sin eso, la nube tiene paredes rectas
float c = smoothstep(-.10, .32, w + (b - .76) * .50 + (e - .70) * .16);
if (c <= 0.001) return 0;
// Base plana y copa redonda, que sube deprisa por el borde; cada torre llega hasta donde le deja el ruido grande
float techo = lerp(.13, .62 + .34 * a, sqrt(c * (2 - c))) * (.72 + .36 * b);
float hay = saturate(c * 1.6) * saturate(Alto / .05) * saturate((techo - Alto) / (techo * .5));
float d = saturate(hay * 1.34 - (1 - a) * .62 - (1 - b) * .36 - (1 - e) * .20);
return d * Denso;
"""

# El Madrid de fuera del mapa: la foto aerea sobre el relieve y, en las casas, el tono de la pared con ventanas que de lejos se funden
HLSL_LEJOS = """
float l = dot(Foto, float3(.30, .59, .11));
return lerp(l.xxx, Foto, .92) * .60;
"""
HLSL_CASA = """
bool pared = Color.a > .4, torre = pared && Color.a < .9;
float3 tinte = @SRGB@;
Rug = .85;
Emi = 0;
if (!pared) return tinte * .60;
float2 paso = float2(torre ? 1.5 : 3.1, 3.05), c = UV / paso;
float lejos = saturate(max(length(DX / paso), length(DY / paso)) * 1.8 - .25);
float2 f = frac(c);
uint2 i = uint2(int2(floor(c)) + 4096);
uint h = (i.x * 73856093u) ^ (i.y * 19349663u);
h = h * 1664525u + 1013904223u;
h ^= h >> 15u;
float azar = (h & 1023u) / 1023.0, ancho = ((i.x * 2654435761u) >> 30u) == 0u ? .10 : .25;
float hueco = torre ? step(.08, f.x) * step(.25, f.y) : step(ancho, f.x) * step(f.x, 1 - ancho) * step(.28, f.y) * step(f.y, .80);
hueco = lerp(hueco, torre ? .69 : .30, lejos);
Emi = hueco * smoothstep(.35, .75, Noche) * lerp(step(azar, .3), .3, lejos) * float3(1, .70, .40) * 16;
Rug = lerp(.85, .25, hueco * (torre ? 1 : .5));
return lerp(tinte * .82, float3(.035, .042, .050), hueco * .82);
""".replace("@SRGB@", SRGB.format("Color.rgb"))

EN_EDITOR = r'''
import unreal

D = @DATOS@
R = "/Game/LatinaSur/Generado"
ed, lib = unreal.MaterialEditingLibrary, unreal.EditorAssetLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
E = lambda n: getattr(unreal, "MaterialExpression" + n)


def material(nombre):
    ruta = R + "/Materiales/" + nombre
    if lib.does_asset_exist(ruta):
        m = lib.load_asset(ruta)
        ed.delete_all_material_expressions(m)
        return m
    return tools.create_asset(nombre, R + "/Materiales", unreal.Material, unreal.MaterialFactoryNew())


def pon(m, clase, x, y, **props):
    e = ed.create_material_expression(m, E(clase), x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def serie(m, nombre, x, y):
    t = lib.load_asset(R + "/Texturas/" + nombre)
    e = pon(m, "TextureObjectParameter", x, y, parameter_name=nombre, texture=t)
    e.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR if t.get_editor_property("srgb") else unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    return e


def codigo(m, texto, entradas, salidas):
    """Nodo de HLSL con sus entradas ya conectadas. entradas: nombre -> (nodo, salida)."""
    e = pon(m, "Custom", 0, 0, code=texto, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="Latina Sur")
    lista = []
    for n in entradas:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", n)
        lista.append(i)
    e.set_editor_property("inputs", lista)
    fuera = []
    for n, t in salidas:
        o = unreal.CustomOutput()
        o.set_editor_property("output_name", n)
        o.set_editor_property("output_type", t)
        fuera.append(o)
    e.set_editor_property("additional_outputs", fuera)
    for n, (nodo, salida) in entradas.items():
        if not ed.connect_material_expressions(nodo, salida, e, n):
            raise RuntimeError("no se conecta " + n)
    return e


def derivadas(m, nodo, x, y):
    a, b = pon(m, "DDX", x, y), pon(m, "DDY", x, y + 80)
    ed.connect_material_expressions(nodo, "", a, "")
    ed.connect_material_expressions(nodo, "", b, "")
    return (a, ""), (b, "")


def coleccion():
    """Los valores que el juego cambia para todos los materiales a la vez: cuanto hay de noche y de lluvia."""
    ruta = R + "/Materiales/MPC_LS"
    if lib.does_asset_exist(ruta):
        return lib.load_asset(ruta)
    q = tools.create_asset("MPC_LS", R + "/Materiales", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    lista = []
    for n in ("Noche", "Lluvia"):
        s = unreal.CollectionScalarParameter()
        s.set_editor_property("parameter_name", n)
        s.set_editor_property("default_value", 0.0)
        lista.append(s)
    q.set_editor_property("scalar_parameters", lista)
    lib.save_loaded_asset(q, False)
    return q


def global_(m, nombre, x, y):
    e = pon(m, "CollectionParameter", x, y, collection=MPC)
    e.set_editor_property("parameter_name", nombre)
    return (e, "")


MPC = coleccion()
U = unreal.MaterialUsage
F1, F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT1, unreal.CustomMaterialOutputType.CMOT_FLOAT3
P = unreal.MaterialProperty
errores = []


def cierra(m, nodo, metal=False, brillo=None):
    ed.connect_material_property(nodo, "", P.MP_BASE_COLOR)
    ed.connect_material_property(nodo, "Rug", P.MP_ROUGHNESS)
    ed.connect_material_property(nodo, "Nor", P.MP_NORMAL)
    if brillo:
        ed.connect_material_property(brillo, "", P.MP_SPECULAR)
    if metal:
        ed.connect_material_property(nodo, "Met", P.MP_METALLIC)
    ed.set_material_usage(m, U.MATUSAGE_NANITE)
    ed.set_material_usage(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)
    ed.layout_material_expressions(m)
    ed.recompile_material(m)
    if ed.get_statistics(m).num_pixel_shader_instructions == 0:
        errores.append(m.get_name())
    lib.save_loaded_asset(m, False)


def junto(m, y):
    """Color del vertice con su alfa."""
    color, junta = pon(m, "VertexColor", -900, y), pon(m, "AppendVector", -700, y)
    ed.connect_material_expressions(color, "", junta, "A")
    ed.connect_material_expressions(color, "A", junta, "B")
    return (junta, "")


# --- Agua ---
m = material("M_LS_agua")
mundo = pon(m, "WorldPosition", -900, 300)
mdx, mdy = derivadas(m, mundo, -700, 300)
centro = pon(m, "VectorParameter", -500, 700, parameter_name="Centro", default_value=unreal.LinearColor(*D["surtidor"], 0, 0))
cierra(m, codigo(m, D["agua"], {"Tex": (serie(m, "T_LS_Superficies", -500, 100), ""), "Mundo": (mundo, ""), "MDX": mdx, "MDY": mdy, "Reloj": (pon(m, "Time", -500, 500), ""), "Centro": (centro, "")},
              [("Nor", F3), ("Rug", F1)]))
agua = m

# --- Suelo ---
m = material("M_LS_suelo")
uv = pon(m, "TextureCoordinate", -900, 0, coordinate_index=0)
dx, dy = derivadas(m, uv, -700, 0)
mundo = pon(m, "WorldPosition", -900, 300)
mdx, mdy = derivadas(m, mundo, -700, 300)
color = pon(m, "VertexColor", -900, 600)
junta = pon(m, "AppendVector", -700, 600)
ed.connect_material_expressions(color, "", junta, "A")
ed.connect_material_expressions(color, "A", junta, "B")
esc = lambda n, v, y: (pon(m, "ScalarParameter", -500, y, parameter_name=n, default_value=v), "")
base = pon(m, "VectorParameter", -500, 1500, parameter_name="Base", default_value=unreal.LinearColor(.2, .2, .2, 1))
tono = pon(m, "PerInstanceCustomData", -500, 1800, const_default_value=.5, data_index=0)
n = codigo(m, D["suelo"], {
    "Tex": (serie(m, "T_LS_Superficies", -500, 800), ""), "UV": (uv, ""), "DX": dx, "DY": dy, "Mundo": (mundo, ""), "MDX": mdx, "MDY": mdy, "Color": (junta, ""),
    "Capa": esc("Capa", 0, 1000), "Metros": esc("Metros", 2, 1100), "Tinte": esc("Tinte", .5, 1200), "Claridad": esc("Claridad", .8, 1300), "Relieve": esc("Relieve", 1, 1400), "Base": (base, ""),
    "Aspereza": esc("Aspereza", 1, 1600), "Metal": esc("Metal", 0, 1700), "Tono": (tono, ""), "Moja": esc("Moja", 0, 2000), "Lluvia": global_(m, "Lluvia", -500, 2100),
    "Tonos": (serie(m, "T_LS_Tonos", -500, 2200), ""), "Capa2": esc("Capa2", 0, 2300), "Metros2": esc("Metros2", 2, 2400), "Mezcla": esc("Mezcla", 0, 2500), "Suelta": esc("Suelta", 0, 2600), "Losa": esc("Losa", 0, 2700),
    "Base2": (pon(m, "VectorParameter", -500, 2800, parameter_name="Base2", default_value=unreal.LinearColor(.2, .2, .2, 1)), "")},
    [("Nor", F3), ("Rug", F1), ("Met", F1), ("Seca", F1)])
cierra(m, n, True, esc("Brillo", .35, 1900)[0])
suelo = m
hechos = ["M_LS_agua", "M_LS_suelo"]
for clase, (capa, metros, col, tinte, claridad, relieve, aspereza, metal) in D["suelos"].items():
    capa2, metros2, col2, mezcla, suelta, losa = D["mezclas"].get(clase, (0, 2.0, col, 0.0, 0.0, 0.0))
    nombre = "MI_LS_" + clase
    ruta = R + "/Materiales/" + nombre
    i = lib.load_asset(ruta) if lib.does_asset_exist(ruta) else tools.create_asset(nombre, R + "/Materiales", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    ed.set_material_instance_parent(i, agua if clase == "suelo_agua" else suelo)
    if clase == "suelo_agua":
        ed.update_material_instance(i)
        lib.save_loaded_asset(i, False)
        hechos.append(nombre)
        continue
    for p, v in (("Capa", capa), ("Metros", metros), ("Tinte", tinte), ("Claridad", claridad), ("Relieve", relieve), ("Aspereza", aspereza), ("Metal", metal), ("Capa2", capa2), ("Metros2", metros2), ("Mezcla", mezcla), ("Suelta", suelta), ("Losa", losa)):
        ed.set_material_instance_scalar_parameter_value(i, p, v)
    ed.set_material_instance_scalar_parameter_value(i, "Moja", 1.0 if clase.startswith("suelo_") and clase != "suelo_edificio" else 0.0)
    ed.set_material_instance_scalar_parameter_value(i, "Brillo", .12 if clase in ("seto", "suelo_jardin", "suelo_huerto") else .9 if clase == "vidrio" else .6 if clase in ("azulejo", "terrazo") else .35)
    ed.set_material_instance_vector_parameter_value(i, "Base", unreal.LinearColor(*col, 1))
    ed.set_material_instance_vector_parameter_value(i, "Base2", unreal.LinearColor(*col2, 1))
    ed.update_material_instance(i)
    lib.save_loaded_asset(i, False)
    hechos.append(nombre)

# --- Fachada ---
m = material("M_LS_fachada")
e = {}
for k in range(3):
    uv = pon(m, "TextureCoordinate", -900, k * 300, coordinate_index=k)
    e["UV%d" % k] = (uv, "")
    if k < 2:
        e["DX%d" % k], e["DY%d" % k] = derivadas(m, uv, -700, k * 300)
color = pon(m, "VertexColor", -900, 1000)
junta = pon(m, "AppendVector", -700, 1000)
ed.connect_material_expressions(color, "", junta, "A")
ed.connect_material_expressions(color, "A", junta, "B")
e["Color"] = (junta, "")
e["Muros"], e["Huecos"], e["HuecosN"] = ((serie(m, t, -500, 1200 + 200 * i), "") for i, t in enumerate(("T_LS_Superficies", "T_LS_Huecos", "T_LS_HuecosN")))
e["Noche"] = global_(m, "Noche", -500, 2000)
e["Tonos"] = (serie(m, "T_LS_Tonos", -500, 2200), "")
gira = pon(m, "Transform", -500, 2400, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_TANGENT)
ed.connect_material_expressions(pon(m, "CameraVectorWS", -700, 2400), "", gira, "")
e["Ojo"] = (gira, "")
n = codigo(m, D["fachada"], e, [("Nor", F3), ("Rug", F1), ("Vid", F1), ("Emi", F3), ("Bri", F1)])
ed.connect_material_property(n, "Emi", P.MP_EMISSIVE_COLOR)
ed.connect_material_property(n, "Bri", P.MP_SPECULAR)
cierra(m, n)
hechos.append("M_LS_fachada")

# --- Cubierta ---
m = material("M_LS_cubierta")
uv = pon(m, "TextureCoordinate", -900, 0, coordinate_index=0)
dx, dy = derivadas(m, uv, -700, 0)
color = pon(m, "VertexColor", -900, 600)
junta = pon(m, "AppendVector", -700, 600)
ed.connect_material_expressions(color, "", junta, "A")
ed.connect_material_expressions(color, "A", junta, "B")
cierra(m, codigo(m, D["cubierta"], {"Tex": (serie(m, "T_LS_Superficies", -500, 300), ""), "Tonos": (serie(m, "T_LS_Tonos", -500, 400), ""), "UV": (uv, ""), "DX": dx, "DY": dy, "Color": (junta, "")}, [("Nor", F3), ("Rug", F1)]))
hechos.append("M_LS_cubierta")


def sencillo(nombre, hlsl, mas, salidas, casa, uv=False):
    """Material de color por vertice: codigo propio, entradas de mas y a que pin va cada salida."""
    m = material(nombre)
    e = {"Color": (pon(m, "VertexColor", -900, 0), "")}
    if uv:
        e["UV"] = (pon(m, "TextureCoordinate", -900, -300, coordinate_index=0), "")
        e["DX"], e["DY"] = derivadas(m, e["UV"][0], -700, -300)
    for n, i, v in mas:
        e[n] = global_(m, i, -700, 700) if isinstance(i, str) else (pon(m, "PerInstanceCustomData", -700, 200 + 100 * i, const_default_value=v, data_index=i), "") if i >= 0 else (pon(m, "ScalarParameter", -700, 600, parameter_name=n, default_value=v), "")
    c = codigo(m, hlsl, e, salidas)
    for n, pin in casa.items():
        ed.connect_material_property(c, n, pin)
    ed.connect_material_property(c, "", P.MP_BASE_COLOR)
    return m, c


def usa(m, *para):
    for u in para:
        ed.set_material_usage(m, u)
    ed.layout_material_expressions(m)
    ed.recompile_material(m)
    if ed.get_statistics(m).num_pixel_shader_instructions == 0:
        errores.append(m.get_name())
    lib.save_loaded_asset(m, False)
    hechos.append(m.get_name())


m, c = sencillo("M_LS_hoja", D["hoja"], [("Tono", 0, .5)], [("Rug", F1), ("Sub", F3)], {"Rug": P.MP_ROUGHNESS, "Sub": P.MP_SUBSURFACE_COLOR}, True)
m.set_editor_property("two_sided", True)
m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
ed.connect_material_property(c, "Sub", P.MP_SUBSURFACE_COLOR)
usa(m, U.MATUSAGE_NANITE, U.MATUSAGE_INSTANCED_STATIC_MESHES)
DATO1, DATO2 = (getattr(P, "MP_CUSTOM_DATA" + k, None) or getattr(P, "MP_CUSTOM_DATA_" + k) for k in "01")
m = material("M_LS_coche")
m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
m, c = sencillo("M_LS_coche", D["coche"], [("Tono", 0, .5), ("Cual", 1, 2.0)], [("Rug", F1), ("Met", F1), ("Barniz", F1), ("Mate", F1)], {"Rug": P.MP_ROUGHNESS, "Met": P.MP_METALLIC, "Barniz": DATO1, "Mate": DATO2})
usa(m, U.MATUSAGE_NANITE, U.MATUSAGE_INSTANCED_STATIC_MESHES)
m, c = sencillo("M_LS_vidrio_claro", D["luz"], [("Brillo", -1, 5000.0), ("Noche", "Noche", 0)], [("Rug", F1), ("Emi", F3)], {"Rug": P.MP_ROUGHNESS, "Emi": P.MP_EMISSIVE_COLOR})
usa(m, U.MATUSAGE_NANITE, U.MATUSAGE_INSTANCED_STATIC_MESHES)

m, c = sencillo("M_LS_luz", D["lampara"], [("Brillo", -1, 2500.0)], [("Rug", F1), ("Emi", F3)], {"Rug": P.MP_ROUGHNESS, "Emi": P.MP_EMISSIVE_COLOR})
usa(m, U.MATUSAGE_NANITE, U.MATUSAGE_INSTANCED_STATIC_MESHES)

m, c = sencillo("M_LS_luz_suave", D["lampara"], [("Brillo", -1, 320.0)], [("Rug", F1), ("Emi", F3)], {"Rug": P.MP_ROUGHNESS, "Emi": P.MP_EMISSIVE_COLOR})
usa(m, U.MATUSAGE_NANITE, U.MATUSAGE_INSTANCED_STATIC_MESHES)

# --- Hierba ---
m = material("M_LS_hierba")
m.set_editor_property("two_sided", True)
m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
uv, mundo = (pon(m, "TextureCoordinate", -900, 0, coordinate_index=0), ""), (pon(m, "WorldPosition", -900, 300), "")
c = codigo(m, D["hierba"], {"Tex": (serie(m, "T_LS_Superficies", -500, 100), ""), "UV": uv, "Mundo": mundo, "Tono": (pon(m, "PerInstanceCustomData", -700, 200, const_default_value=.5, data_index=0), "")}, [("Rug", F1), ("Sub", F3)])
for salida, pin in (("", P.MP_BASE_COLOR), ("Rug", P.MP_ROUGHNESS), ("Sub", P.MP_SUBSURFACE_COLOR)):
    ed.connect_material_property(c, salida, pin)
ed.connect_material_property(codigo(m, D["mece"], {"UV": uv, "Mundo": mundo, "Reloj": (pon(m, "Time", -500, 500), ""), "Ojo": (pon(m, "CameraPositionWS", -500, 600), "")}, []), "", P.MP_WORLD_POSITION_OFFSET)
usa(m, U.MATUSAGE_NANITE, U.MATUSAGE_INSTANCED_STATIC_MESHES)

# --- Nubes ---
m = material("M_LS_nubes")
m.set_editor_property("material_domain", unreal.MaterialDomain.MD_VOLUME)
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
bulto = lib.load_asset("/Engine/EngineSky/VolumetricClouds/VT_PerlinWorley_Balanced")
print("ruido de las nubes:", bulto.get_editor_property("compression_settings"), bulto.get_editor_property("srgb"))
ruido = pon(m, "TextureObject", -700, 200, texture=bulto)
S, T = unreal.MaterialSamplerType, unreal.TextureCompressionSettings
ruido.set_editor_property("sampler_type", {T.TC_GRAYSCALE: S.SAMPLERTYPE_LINEAR_GRAYSCALE, T.TC_MASKS: S.SAMPLERTYPE_MASKS, T.TC_ALPHA: S.SAMPLERTYPE_ALPHA}.get(bulto.get_editor_property("compression_settings"), S.SAMPLERTYPE_COLOR if bulto.get_editor_property("srgb") else S.SAMPLERTYPE_LINEAR_COLOR))
suelto = lambda n, v, y: (pon(m, "ScalarParameter", -500, y, parameter_name=n, default_value=v), "")
c = codigo(m, D["nubes"], {"Ruido": (ruido, ""), "Mundo": (pon(m, "WorldPosition", -900, 300), ""), "Alto": (pon(m, "CloudSampleAttribute", -700, 0), "NormAltitudeInLayer"),
                           "Cubre": suelto("Cubre", .4, 500), "Corre": suelto("Corre", 0, 600), "Denso": suelto("Denso", .035, 700)}, [])
ed.connect_material_property(c, "", P.MP_SUBSURFACE_COLOR)
ed.connect_material_property(pon(m, "Constant", -300, 300, r=.99), "", P.MP_BASE_COLOR)
pon(m, "VolumetricAdvancedMaterialOutput", 300, 500, const_phase_g=.62, const_phase_g2=-.22, const_phase_blend=.35, multi_scattering_approximation_octave_count=2, const_multi_scattering_contribution=.62,
    const_multi_scattering_occlusion=.45, const_multi_scattering_eccentricity=.5, ground_contribution=True)
ed.set_base_material_usage(m, unreal.MaterialUsage.MATUSAGE_VOLUMETRIC_CLOUD)       # sin esto el motor deja a medias la luz del cielo y sale todo negro
ed.layout_material_expressions(m)
ed.recompile_material(m)
lib.save_loaded_asset(m, False)
hechos.append("M_LS_nubes")

# --- Madrid a lo lejos ---
m = material("M_LS_lejos_suelo")
foto = pon(m, "TextureSampleParameter2D", -500, 0, parameter_name="Foto")
c = codigo(m, D["lejos"], {"Foto": (foto, "")}, [])
ed.connect_material_property(c, "", P.MP_BASE_COLOR)
ed.connect_material_property(pon(m, "Constant", -300, 300, r=.95), "", P.MP_ROUGHNESS)
ed.connect_material_property(pon(m, "Constant", -300, 400, r=.10), "", P.MP_SPECULAR)
for nombre, (fichero, huella) in D["fotos"].items():
    ruta = R + "/Texturas/T_LS_" + nombre
    t = lib.load_asset(ruta) if lib.does_asset_exist(ruta) else None
    if not t or lib.get_metadata_tag(t, "LS_huella") != huella:
        q = unreal.AssetImportTask()
        for k, v in (("filename", fichero), ("destination_path", R + "/Texturas"), ("destination_name", "T_LS_" + nombre), ("automated", True), ("replace_existing", True), ("save", False)):
            q.set_editor_property(k, v)
        tools.import_asset_tasks([q])
        t = lib.load_asset(ruta)
        for k, v in (("srgb", True), ("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT), ("max_texture_size", 8192), ("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)):
            t.set_editor_property(k, v)
        lib.set_metadata_tag(t, "LS_huella", huella)
        lib.save_loaded_asset(t, False)
    foto.set_editor_property("texture", t)
usa(m, U.MATUSAGE_NANITE)
for nombre in D["fotos"]:
    ruta = R + "/Materiales/MI_LS_" + nombre
    i = lib.load_asset(ruta) if lib.does_asset_exist(ruta) else tools.create_asset("MI_LS_" + nombre, R + "/Materiales", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    ed.set_material_instance_parent(i, m)
    ed.set_material_instance_texture_parameter_value(i, "Foto", lib.load_asset(R + "/Texturas/T_LS_" + nombre))
    ed.update_material_instance(i)
    lib.save_loaded_asset(i, False)
    hechos.append("MI_LS_" + nombre)
m = material("M_LS_lejos_casa")
uv = pon(m, "TextureCoordinate", -900, 0, coordinate_index=0)
dx, dy = derivadas(m, uv, -700, 0)
c = codigo(m, D["casa"], {"UV": (uv, ""), "DX": dx, "DY": dy, "Color": junto(m, 600), "Noche": global_(m, "Noche", -700, 700)}, [("Rug", F1), ("Emi", F3)])
for salida, pin in (("", P.MP_BASE_COLOR), ("Rug", P.MP_ROUGHNESS), ("Emi", P.MP_EMISSIVE_COLOR)):
    ed.connect_material_property(c, salida, pin)
usa(m, U.MATUSAGE_NANITE)

# --- Agua en el aire ---
m = material("M_LS_chorro")
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
m.set_editor_property("opacity_mask_clip_value", .5)
m.set_editor_property("two_sided", True)
m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
uv = pon(m, "TextureCoordinate", -900, 0, coordinate_index=0)
dx, dy = derivadas(m, uv, -700, 0)
c = codigo(m, D["chorro"], {"Tex": (serie(m, "T_LS_Superficies", -500, 300), ""), "UV": (uv, ""), "DX": dx, "DY": dy, "Color": junto(m, 600), "Reloj": (pon(m, "Time", -500, 500), ""),
                            "N": (pon(m, "VertexNormalWS", -500, 700), ""), "V": (pon(m, "CameraVectorWS", -500, 800), "")}, [("Mas", F1), ("Rug", F1), ("Sub", F3)])
for salida, pin in (("", P.MP_BASE_COLOR), ("Rug", P.MP_ROUGHNESS), ("Mas", P.MP_OPACITY_MASK), ("Sub", P.MP_SUBSURFACE_COLOR)):
    ed.connect_material_property(c, salida, pin)
usa(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)

# --- Cristal por el que se ve ---
m = material("M_LS_cristal")
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
c = codigo(m, D["cristal"], {"Color": junto(m, 0)}, [("Rug", F1), ("Opa", F1)])
for salida, pin in (("", P.MP_BASE_COLOR), ("Rug", P.MP_ROUGHNESS), ("Opa", P.MP_OPACITY)):
    ed.connect_material_property(c, salida, pin)
usa(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)

# --- Particulas, lluvia y senales ---
def velo(nombre, hlsl, entradas, salidas, emite, luz=False):
    """Material translucido, por las dos caras. Color y opacidad salen del codigo."""
    m = material(nombre)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("two_sided", True)
    if not luz:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    e = {n: f(m) for n, f in entradas.items()}
    c = codigo(m, hlsl, e, salidas)
    if luz:
        ed.connect_material_property(c, "", P.MP_BASE_COLOR)
    if emite:
        ed.connect_material_property(c, "Emi", P.MP_EMISSIVE_COLOR)
    ed.connect_material_property(c, "Opa", P.MP_OPACITY)
    return m, c


de_uv = lambda m: (pon(m, "TextureCoordinate", -900, 0, coordinate_index=0), "")
de_tex = lambda m: (serie(m, "T_LS_Superficies", -500, 100), "")
dato = lambda k, v: lambda m: (pon(m, "PerInstanceCustomData", -700, 200 + 100 * k, const_default_value=v, data_index=k), "")
reloj = lambda m: (pon(m, "Time", -500, 500), "")
m, c = velo("M_LS_humo", D["humo"], {"UV": de_uv, "Tex": de_tex, "Tono": dato(0, .5), "Vivo": dato(1, 1.0)}, [("Opa", F1)], False, True)
usa(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)
m, c = velo("M_LS_fuego", D["fuego"], {"UV": de_uv, "Tex": de_tex, "Tono": dato(0, .5), "Vivo": dato(1, 1.0), "Reloj": reloj}, [("Opa", F1), ("Emi", F3)], True)
usa(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)
m, c = velo("M_LS_senal", D["senal"], {"Color": lambda m: junto(m, 0), "Noche": lambda m: global_(m, "Noche", -700, 700)}, [("Opa", F1), ("Emi", F3)], True)
usa(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)
m, c = sencillo("M_LS_chispa", D["lampara"], [("Brillo", -1, 60000.0)], [("Rug", F1), ("Emi", F3)], {"Rug": P.MP_ROUGHNESS, "Emi": P.MP_EMISSIVE_COLOR})
usa(m, U.MATUSAGE_INSTANCED_STATIC_MESHES)
m = material("M_LS_lluvia")
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
m.set_editor_property("two_sided", True)
llueve = global_(m, "Lluvia", -700, 700)
c = codigo(m, "Rug = 0.1; Opa = 0.30 * saturate(Lluvia * 1.3); return float3(0.62, 0.66, 0.70);", {"Lluvia": llueve}, [("Rug", F1), ("Opa", F1)])
for salida, pin in (("", P.MP_BASE_COLOR), ("Rug", P.MP_ROUGHNESS), ("Opa", P.MP_OPACITY)):
    ed.connect_material_property(c, salida, pin)
ed.connect_material_property(codigo(m, D["lluvia"], {"Color": (pon(m, "VertexColor", -900, 900), ""), "Reloj": reloj(m), "Ojo": (pon(m, "CameraPositionWS", -600, 1000), ""), "Lluvia": llueve}, []), "", P.MP_WORLD_POSITION_OFFSET)
usa(m)

# --- Pintura vial ---
m = material("M_LS_marca")
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
m.set_editor_property("opacity_mask_clip_value", .5)
uv = pon(m, "TextureCoordinate", -900, 0, coordinate_index=0)
dx, dy = derivadas(m, uv, -700, 0)
c = codigo(m, D["marca"], {"Tex": (serie(m, "T_LS_Superficies", -500, 300), ""), "UV": (uv, ""), "DX": dx, "DY": dy, "Color": (pon(m, "VertexColor", -900, 600), "")}, [("Mas", F1), ("Rug", F1)])
ed.connect_material_property(c, "", P.MP_BASE_COLOR)
ed.connect_material_property(c, "Rug", P.MP_ROUGHNESS)
ed.connect_material_property(c, "Mas", P.MP_OPACITY_MASK)
resta = pon(m, "Subtract", -300, 900)
ed.connect_material_expressions(pon(m, "CameraPositionWS", -600, 900), "", resta, "A")
ed.connect_material_expressions(pon(m, "WorldPosition", -600, 1000), "", resta, "B")
ed.connect_material_property(codigo(m, D["acerca"], {"D": (resta, "")}, []), "", P.MP_WORLD_POSITION_OFFSET)
usa(m, U.MATUSAGE_STATIC_MESH) if hasattr(U, "MATUSAGE_STATIC_MESH") else usa(m)
if errores:
    raise RuntimeError("no compilan: " + ", ".join(errores))
str(len(hechos)) + " materiales"
'''


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.monotonic()
    fotos = {}
    for n in ("lejos_cerca", "lejos_lejos"):
        q = Path(__file__).resolve().parents[2] / "Datos/procesados/texturas" / f"{n}.png"
        fotos[n] = (q.as_posix(), f"{q.stat().st_size}-{int(q.stat().st_mtime)}")
    mezclas = {f"suelo_{n}": (CAPA[v[0]], *v[1:]) for n, v in MEZCLAS.items()}
    datos = {"fotos": fotos, "mezclas": mezclas, "hierba": HLSL_HIERBA, "mece": HLSL_MECE, "lejos": HLSL_LEJOS, "casa": HLSL_CASA, "nubes": HLSL_NUBES, "suelo": HLSL_SUELO, "fachada": HLSL_FACHADA, "cubierta": HLSL_CUBIERTA, "marca": HLSL_MARCA, "acerca": HLSL_ACERCA, "hoja": HLSL_HOJA, "coche": HLSL_COCHE, "luz": HLSL_LUZ, "lampara": HLSL_LAMPARA, "agua": HLSL_AGUA, "chorro": HLSL_CHORRO, "cristal": HLSL_CRISTAL, "lluvia": HLSL_LLUVIA, "humo": HLSL_HUMO, "fuego": HLSL_FUEGO, "senal": HLSL_SENAL, "surtidor": (57800.0, 103850.0), "suelos": {k: (CAPA[v[0]], *v[1:]) for k, v in ({f"suelo_{n}": (*s, 1.0, 0.0) for n, s in SUELOS.items()} | OTROS).items()}}
    try:
        ue = espera_editor(espera=300, conexion=90)
        print(ue.llama(TOOLSET, "ImportaTexturas")["returnValue"], f"{time.monotonic() - t0:.0f} s")
        print(ue.python(EN_EDITOR.replace("@DATOS@", repr(datos))), f"{time.monotonic() - t0:.0f} s")
    except ErrorMCP as e:
        print(f"[FALLO] {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
