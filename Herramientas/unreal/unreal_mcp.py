"""Cliente minimo del servidor Unreal MCP (HTTP + JSON-RPC) para scripts y comprobaciones.

El editor tiene que estar abierto con el servidor MCP arrancado (ver CLAUDE.md).

Uso (dentro del entorno conda "latinasur"):
  python unreal_mcp.py estado
  python unreal_mcp.py herramientas
  python unreal_mcp.py toolsets [filtro]
  python unreal_mcp.py describe <toolset> [...]                 -> herramientas de cada toolset
  python unreal_mcp.py describe <toolset>.<herramienta> [...]   -> esquema completo de argumentos
  python unreal_mcp.py llama <toolset> <herramienta> [json-de-argumentos | @fichero.json]
"""
from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path
from typing import Any

import requests

URL = "http://127.0.0.1:8000/mcp"
PROTOCOLO = "2025-06-18"


class ErrorMCP(RuntimeError):
    """El servidor ha devuelto un error JSON-RPC o una herramienta ha fallado."""


class UnrealMCP:
    def __init__(self, url: str = URL, espera: float = 60.0) -> None:
        self.url = url
        self.espera = espera
        self.paciencia = 120.0                   # segundos que se insiste mientras el editor esta ocupado
        self.http = requests.Session()
        self.http.headers.update(
            {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        )
        self._id = 0
        self.servidor: dict[str, Any] = {}

    # -- transporte ---------------------------------------------------------
    def _envia(self, cuerpo: dict[str, Any], espera: float | None = None) -> requests.Response:
        r = self.http.post(self.url, data=json.dumps(cuerpo).encode("utf-8"), timeout=espera or self.espera)
        if r.status_code >= 400:
            raise ErrorMCP(f"HTTP {r.status_code}: {r.text[:500]}")
        return r

    @staticmethod
    def _extrae(r: requests.Response, peticion: int) -> dict[str, Any]:
        r.encoding = "utf-8"
        if "text/event-stream" not in r.headers.get("Content-Type", ""):
            return r.json()
        for linea in r.text.splitlines():
            if linea.startswith("data:"):
                mensaje = json.loads(linea[5:].strip())
                if mensaje.get("id") == peticion:
                    return mensaje
        raise ErrorMCP("El flujo SSE termino sin respuesta a la peticion")

    def pide(self, metodo: str, parametros: dict[str, Any] | None = None, espera: float | None = None) -> Any:
        self._id += 1
        cuerpo = {"jsonrpc": "2.0", "id": self._id, "method": metodo, "params": parametros or {}}
        respuesta = self._extrae(self._envia(cuerpo, espera), self._id)
        if "error" in respuesta:
            raise ErrorMCP(json.dumps(respuesta["error"], ensure_ascii=False))
        return respuesta["result"]

    # -- sesion -------------------------------------------------------------
    def conecta(self) -> "UnrealMCP":
        self._id += 1
        cuerpo = {
            "jsonrpc": "2.0",
            "id": self._id,
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOLO,
                "capabilities": {},
                "clientInfo": {"name": "unreal_mcp.py", "version": "1.0"},
            },
        }
        r = self._envia(cuerpo)
        respuesta = self._extrae(r, self._id)
        if "error" in respuesta:
            raise ErrorMCP(json.dumps(respuesta["error"], ensure_ascii=False))
        self.servidor = respuesta["result"]
        sesion = r.headers.get("Mcp-Session-Id")
        if sesion:
            self.http.headers["Mcp-Session-Id"] = sesion
        self.http.headers["MCP-Protocol-Version"] = self.servidor.get("protocolVersion", PROTOCOLO)
        self._envia({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    # -- herramientas -------------------------------------------------------
    def herramientas(self) -> list[dict[str, Any]]:
        return self.pide("tools/list").get("tools", [])

    def llama_directa(self, nombre: str, argumentos: dict[str, Any], espera: float | None = None) -> Any:
        """Llama a una metaherramienta del servidor (list_toolsets, describe_toolsets, call_tool...)."""
        res = self.pide("tools/call", {"name": nombre, "arguments": argumentos}, espera)
        if res.get("isError"):
            raise ErrorMCP(f"{nombre}: {_texto(res)[:2000]}")
        return res

    def llama(self, toolset: str, herramienta: str, argumentos: dict[str, Any] | None = None,
              espera: float | None = None) -> Any:
        """Llama a una herramienta de un toolset a traves de call_tool y devuelve su resultado.

        Si el editor esta con una tarea lenta (compilar shaders, por ejemplo) rechaza la llamada sin hacer nada: se reintenta."""
        fin = time.monotonic() + self.paciencia
        while True:
            try:
                res = self.llama_directa(
                    "call_tool",
                    {"toolset_name": toolset, "tool_name": herramienta, "arguments": argumentos or {}},
                    espera,
                )
                return res.get("structuredContent") or _texto(res)
            except ErrorMCP as e:
                if "slow task" not in str(e) or time.monotonic() > fin:
                    raise
                time.sleep(1)

    def captura(self, toolset: str, herramienta: str, argumentos: dict[str, Any], destino: str | Path,
                espera: float | None = None) -> Path:
        """Llama a una herramienta que devuelve una imagen y la guarda en disco (ajusta la extension)."""
        res = self.llama_directa(
            "call_tool", {"toolset_name": toolset, "tool_name": herramienta, "arguments": argumentos}, espera
        )
        for bloque in res.get("content", []):
            if bloque.get("type") == "image":
                extension = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(
                    bloque.get("mimeType", ""), ".bin"
                )
                ruta = Path(destino).with_suffix(extension)
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_bytes(base64.b64decode(bloque["data"]))
                return ruta
        raise ErrorMCP(f"{herramienta} no devolvio ninguna imagen: {_texto(res)[:500]}")

    def python(self, codigo: str, espera: float | None = None) -> str:
        """Ejecuta Python dentro del editor. La ultima expresion del codigo es el valor devuelto."""
        res = self.llama(
            "editor_toolset.toolsets.python_scripting.PythonScriptingTools",
            "execute_python",
            {"script": {"content": codigo, "language": "Python"}},
            espera,
        )
        return res["returnValue"] if isinstance(res, dict) else res


def espera_editor(espera: float = 60.0, conexion: float = 30.0, carga: float = 180.0) -> UnrealMCP:
    """Devuelve un cliente conectado cuando el editor ya acepta ordenes.

    Al abrir el editor, el servidor responde a los pocos segundos, pero rechaza las herramientas
    hasta que termina de cargar ("running a slow task"). Ese rechazo no cambia nada: se reintenta.
    """
    inicio = time.monotonic()
    while True:
        try:
            ue = UnrealMCP(espera=espera).conecta()
            ue.llama("EditorToolset.LevelToolset", "GetCurrentLevel")
            return ue
        except requests.ConnectionError:
            if time.monotonic() - inicio > conexion:
                raise
        except ErrorMCP as e:
            if "slow task" not in str(e) or time.monotonic() - inicio > carga:
                raise
        time.sleep(2)


def _texto(res: dict[str, Any]) -> str:
    return "\n".join(b.get("text", f"<{b.get('type')}>") for b in res.get("content", []))


def _muestra(valor: Any) -> None:
    print(valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, indent=1))


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not args:
        print(__doc__)
        return 2
    orden, resto = args[0], args[1:]
    try:
        ue = UnrealMCP().conecta()
        if orden == "estado":
            _muestra({k: ue.servidor.get(k) for k in ("serverInfo", "protocolVersion", "capabilities")})
        elif orden == "herramientas":
            _muestra(ue.herramientas())
        elif orden == "toolsets":
            texto = _texto(ue.llama_directa("list_toolsets", {}))
            filtro = resto[0].lower() if resto else ""
            print("\n".join(l for l in texto.splitlines() if filtro in l.lower()) if filtro else texto)
        elif orden == "describe":
            if "." in resto[0] and resto[0].count(".") >= 2:  # Modulo.Toolset.Herramienta
                print(_texto(ue.llama_directa("describe_tools", {"tool_names": resto})))
            else:
                print(_texto(ue.llama_directa("describe_toolsets", {"toolset_names": resto})))
        elif orden == "llama":
            bruto = resto[2] if len(resto) > 2 else "{}"
            if bruto.startswith("@"):
                with open(bruto[1:], encoding="utf-8-sig") as f:
                    bruto = f.read()
            _muestra(ue.llama(resto[0], resto[1], json.loads(bruto)))
        else:
            print(__doc__)
            return 2
    except requests.ConnectionError:
        print(f"SIN CONEXION con {URL}: abre el editor y comprueba el servidor MCP", file=sys.stderr)
        return 3
    except ErrorMCP as e:
        print(f"ERROR MCP: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
