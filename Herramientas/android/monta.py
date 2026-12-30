"""Monta la aplicacion de Android con la version ligera del juego dentro.

No usa el SDK de Google: baja de sus repositorios publicos las piezas de codigo abierto que hacen falta (aapt2, d8 y apksig, Apache 2.0),
las clases de Android que publica Robolectric (AOSP, Apache 2.0) y el JDK de Eclipse Temurin (GPL 2 con excepcion de classpath).

Uso:  python -I Herramientas/android/monta.py [version]        deja Saved/Android/LatinaSur-<version>.apk
"""
import hashlib, os, secrets, shutil, subprocess, sys, zipfile
from pathlib import Path
from urllib.request import Request, urlopen

P = Path(__file__).resolve().parents[2]
OBRA, PIEZAS, FIRMA = P / "Saved/Android/obra", P / "Saved/Android/piezas", P / "Android/firma"
GOOGLE, CENTRAL = "https://dl.google.com/dl/android/maven2/com/android/tools/", "https://repo1.maven.org/maven2/"
FUENTE = {  # nombre: (direccion, SHA-256)
    "aapt2.jar": (GOOGLE + "build/aapt2/9.5.3-16666295/aapt2-9.5.3-16666295-windows.jar", "0cca28660dd8f8ac"),
    "r8.jar": (GOOGLE + "r8/9.6.3/r8-9.6.3.jar", "1b6a1ae2e088c782"),
    "apksig.jar": (GOOGLE + "build/apksig/9.5.3/apksig-9.5.3.jar", "7ae2e5980c77d853"),
    "android.jar": (CENTRAL + "org/robolectric/android-all/15-robolectric-14663667-2/android-all-15-robolectric-14663667-2.jar", "34ffc4b2ab328bb2"),
    "jdk.zip": ("https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_windows_hotspot_21.0.13.1_2.zip", "bbebea1469996b27"),
}
MINIMA, OBJETIVO = 26, 35
YA_COMPRIMIDO = {".bin", ".webp", ".png", ".mp3", ".woff", ".jpg"}


def baja() -> None:
    PIEZAS.mkdir(parents=True, exist_ok=True)
    for n, (u, h) in FUENTE.items():
        f = PIEZAS / n
        if not f.exists():
            with urlopen(Request(u, headers={"User-Agent": "open-data-client/1.0"}), timeout=600) as r, open(f, "wb") as s:
                shutil.copyfileobj(r, s)
        s = hashlib.sha256(f.read_bytes()).hexdigest()
        assert s.startswith(h), f"{n} no es el esperado: {s}"
    if not list(PIEZAS.glob("jdk-*")):
        zipfile.ZipFile(PIEZAS / "jdk.zip").extractall(PIEZAS)
    if not (PIEZAS / "aapt2.exe").exists():
        zipfile.ZipFile(PIEZAS / "aapt2.jar").extract("aapt2.exe", PIEZAS)


def corre(*a) -> str:
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit(f"falla {Path(str(a[0])).name}:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return r.stdout + r.stderr


def iconos() -> None:
    from PIL import Image
    a = Image.open(P / "Web/img/icono-512.png").convert("RGBA")
    a.resize((144, 144), Image.LANCZOS).save(P / "Android/res/mipmap-xxhdpi/icono.png", optimize=True)
    sys.path.insert(0, str(P / "Herramientas/web"))
    import icono
    n = 432                                                     # el dibujo va en el centro: el sistema recorta los bordes con la forma de cada marca
    d = icono.icono(1024, .001).resize((n, n), Image.LANCZOS)   # con su fondo del mismo color que el del icono
    q = int(n * .62)
    f = Image.new("RGBA", (n, n), (0x14, 0x20, 0x2B, 255))
    f.alpha_composite(d.resize((q, q), Image.LANCZOS), ((n - q) // 2, (n - q) // 2))
    f.save(P / "Android/res/drawable-nodpi/icono_dibujo.png", optimize=True)


def firma(java: Path) -> None:
    """La clave se crea una vez y no se versiona. Sin ella no se pueden publicar actualizaciones: hay que guardar una copia."""
    if (FIRMA / "clave.p12").exists():
        return
    FIRMA.mkdir(parents=True, exist_ok=True)
    (FIRMA / "contrasena.txt").write_text(secrets.token_urlsafe(24), encoding="ascii")
    corre(java / "keytool.exe", "-genkeypair", "-alias", "latinasur", "-keyalg", "RSA", "-keysize", "3072", "-validity", "12000", "-storetype", "PKCS12",
          "-keystore", FIRMA / "clave.p12", "-storepass:file", FIRMA / "contrasena.txt", "-dname", "CN=Latina Sur")


def main() -> None:
    version = sys.argv[1] if len(sys.argv) > 1 else "0.1.0"
    codigo = sum(int(x) * k for x, k in zip(version.split("."), (10000, 100, 1)))
    baja()
    java = next(PIEZAS.glob("jdk-*")) / "bin"
    if OBRA.exists():
        shutil.rmtree(OBRA)
    (OBRA / "gen").mkdir(parents=True); (OBRA / "clases").mkdir(); (OBRA / "dex").mkdir(); (OBRA / "firma").mkdir()
    iconos(); firma(java)
    aapt, lib = PIEZAS / "aapt2.exe", PIEZAS / "android.jar"
    corre(aapt, "compile", "--dir", P / "Android/res", "-o", OBRA / "res.zip")
    corre(aapt, "link", "-I", lib, "--manifest", P / "Android/AndroidManifest.xml", "--java", OBRA / "gen", "--min-sdk-version", MINIMA, "--target-sdk-version", OBJETIVO,
          "--version-code", codigo, "--version-name", version, "-o", OBRA / "base.apk", OBRA / "res.zip")
    corre(java / "javac.exe", "-nowarn", "-encoding", "UTF-8", "-source", "11", "-target", "11", "-classpath", lib, "-d", OBRA / "clases", *(P / "Android/java").rglob("*.java"), *(OBRA / "gen").rglob("*.java"))
    corre(java / "java.exe", "-cp", PIEZAS / "r8.jar", "com.android.tools.r8.D8", "--release", "--min-api", MINIMA, "--lib", lib, "--lib", java.parent, "--output", OBRA / "dex", *(OBRA / "clases").rglob("*.class"))
    n = 0
    with zipfile.ZipFile(OBRA / "base.apk") as b, zipfile.ZipFile(OBRA / "junto.apk", "w") as z:
        for i in b.infolist():
            z.writestr(zipfile.ZipInfo(i.filename), b.read(i), zipfile.ZIP_STORED if i.filename == "resources.arsc" or i.filename.endswith(".png") else zipfile.ZIP_DEFLATED)
        z.write(OBRA / "dex/classes.dex", "classes.dex", zipfile.ZIP_DEFLATED)
        for c in ("juego", "img", "fuentes"):
            for f in sorted((P / "Web" / c).rglob("*")):
                if f.is_file() and f.name not in ("sw.js", "prueba.js", "portada.webp", "portada-movil.webp", "trailer.webp") and not (c == "img" and not f.name.startswith(("rotulo", "icono"))):
                    z.write(f, "assets/web/" + f.relative_to(P / "Web").as_posix(), zipfile.ZIP_STORED if f.suffix in YA_COMPRIMIDO else zipfile.ZIP_DEFLATED)
                    n += 1
    corre(java / "javac.exe", "-encoding", "UTF-8", "-cp", PIEZAS / "apksig.jar", "-d", OBRA / "firma", P / "Herramientas/android/Firma.java")
    sale = P / f"Saved/Android/LatinaSur-{version}.apk"
    print(corre(java / "java.exe", "-cp", f"{PIEZAS / 'apksig.jar'}{os.pathsep}{OBRA / 'firma'}", "Firma", OBRA / "junto.apk", sale, FIRMA / "clave.p12", FIRMA / "contrasena.txt").strip())
    print(corre(aapt, "dump", "badging", sale).strip()[:1500])
    print(f"{n} ficheros del juego, {sale.stat().st_size / 1e6:.1f} MB: {sale}")


if __name__ == "__main__":
    main()
