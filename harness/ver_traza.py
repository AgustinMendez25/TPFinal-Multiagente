"""Una traza JSONL en texto legible, para mirarla en los notebooks."""
import json
from itertools import zip_longest
from pathlib import Path


def _corto(texto, ancho: int) -> str:
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= ancho else texto[: ancho - 1] + "…"


def _faltantes(contenido: str) -> str | None:
    """El resultado de faltantes resumido en lo que hay que comprar; None si no se puede leer entero."""
    try:
        datos = json.loads(contenido)
        ingredientes = datos["ingredientes"]
    except (ValueError, TypeError, KeyError):
        return None
    comprar = [i["ingrediente"] for i in ingredientes if not i.get("alcanza", True)]
    if not comprar:
        return f"{datos.get('nombre', '')}: no falta comprar nada"
    return f"{datos.get('nombre', '')}: falta comprar {len(comprar)}: {', '.join(comprar)}"


def _plan(e: dict, ancho: int) -> str:
    if not e.get("ok"):
        return f"plan: NO SALIÓ ({_corto(e.get('error', ''), ancho)}) · sigue sin plan"
    plan = e.get("plan") or {}
    etiquetas = {"candidatas": "candidatas", "criterio": "criterio", "cuando_parar": "cuándo parar"}
    partes = [f"    {nombre}: {_corto(plan[clave], ancho - 20)}" for clave, nombre in etiquetas.items() if plan.get(clave)]
    return "\n".join(["plan"] + partes)   # una línea por campo: el criterio entero no entra en una sola


def _verificacion(e: dict, ancho: int) -> str:
    if e.get("ok"):
        return "verificación: aprobó"
    if e.get("rechazada"):
        return f"verificación: RECHAZÓ · {_corto(e.get('problema', ''), ancho)}"
    return f"verificación: objetó pero ya no quedan rechazos, termina igual · {_corto(e.get('problema', ''), ancho)}"


def _linea(e: dict, ancho: int, herramienta: str | None = None) -> str:
    tipo, paso = e["evento"], e.get("paso")
    pre = f"[{paso}] " if paso is not None else ""
    if tipo == "corrida_inicio":
        config = e.get("config", {})
        num_ctx = config.get("modelo", {}).get("num_ctx", config.get("num_ctx"))
        return f"INICIO {e['tarea']} · {e['modelo']} · num_ctx {num_ctx}"
    if tipo == "llamada_modelo":
        extra = f" · escribió: {_corto(e['texto'], ancho // 2)}" if e.get("texto") else ""
        return f"{pre}modelo · {e['tokens_entrada']} → {e['tokens_salida']} tokens · {e['duracion_ms'] / 1000:.1f} s{extra}"
    if tipo == "llamada_herramienta":
        argumentos = e["argumentos"] if isinstance(e["argumentos"], str) else json.dumps(e["argumentos"], ensure_ascii=False)
        return f"{pre}→ {e['nombre']}({argumentos})"
    if tipo == "resultado_herramienta":
        marca = "ok" if e["ok"] else "ERROR"
        recorte = " (recortado)" if e["truncado"] else ""
        resumen_faltantes = _faltantes(e.get("contenido", "")) if herramienta == "faltantes" and e["ok"] else None
        if resumen_faltantes:
            return f"{pre}← {marca}{recorte} · {_corto(resumen_faltantes, ancho)}"
        return f"{pre}← {marca}{recorte} {e['caracteres']} car.: {_corto(e.get('contenido', ''), ancho)}"
    if tipo == "reintento_modelo":
        return f"{pre}reintento {e['intento']}: {_corto(e['motivo'], ancho)}"
    if tipo == "sin_llamadas":
        return f"{pre}sin llamadas, escribió: {_corto(e['texto'], ancho)}"
    if tipo == "llamada_rescatada":
        return f"{pre}llamada rescatada del texto: {_corto(e['texto'], ancho)}"
    if tipo == "plan":
        return pre + _plan(e, ancho)
    if tipo == "verificacion":
        return pre + _verificacion(e, ancho)
    if tipo == "corrida_fin":
        return f"FIN {e['estado']} · respuesta: {e['respuesta']!r} · motivo: {e.get('motivo')}"
    return f"{pre}{tipo}"


def _lineas(ruta: Path, ancho: int) -> list[str]:
    eventos = [json.loads(l) for l in Path(ruta).read_text(encoding="utf-8").splitlines() if l.strip()]
    nombres = {e["id"]: e["nombre"] for e in eventos if e["evento"] == "llamada_herramienta" and "id" in e}
    return [linea for e in eventos for linea in _linea(e, ancho, nombres.get(e.get("id"))).split("\n")]


def resumen(ruta: Path, *, ancho: int = 160) -> str:
    return "\n".join(_lineas(ruta, ancho))


def comparar(ruta_a: Path, ruta_b: Path, *, ancho: int = 70) -> str:
    filas = zip_longest(_lineas(ruta_a, ancho), _lineas(ruta_b, ancho), fillvalue="")
    return "\n".join(f"{_corto(a, ancho):<{ancho}} | {_corto(b, ancho)}" for a, b in filas)
