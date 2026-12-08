"""Una traza JSONL en texto legible, para mirarla en los notebooks."""
import json
import textwrap
from itertools import zip_longest
from pathlib import Path

from harness.bucle import RECORDATORIO


def _corto(texto, ancho: int) -> str:
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= ancho else texto[: ancho - 1] + "…"


def _partido(texto, ancho: int, sangria: str = "    ", inicio: str = "") -> str:
    """Un texto largo partido en varias líneas, sin cortarlo: lo que explica una decisión se lee entero."""
    texto = " ".join(str(texto).split())
    return "\n".join(textwrap.wrap(texto, width=ancho, initial_indent=inicio, subsequent_indent=sangria)) or texto


def _buscar(contenido: str) -> str | None:
    """El resultado de buscar_recetas como una línea por candidata, en orden; None si no se puede leer entero."""
    try:
        datos = json.loads(contenido)
        recetas = datos["recetas"]
    except (ValueError, TypeError, KeyError):
        return None
    lineas = [f"{datos.get('total', len(recetas))} recetas, se ven {len(recetas)} (la 1 es la más rápida):"]
    lineas += [f"    {r.get('posicion', '?')}. {r.get('nombre', '')} · id {r.get('id')} · {r.get('minutos')} min"
               for r in recetas]
    return "\n".join(lineas)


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

    def campo(nombre, valor):          # una línea por campo, partida si no entra
        return _partido(f"{nombre}: {valor}", ancho, inicio="    ", sangria=" " * (6 + len(nombre)))

    partes = [campo(n, plan[c]) for c, n in (("candidatas", "candidatas"), ("criterio", "criterio")) if plan.get(c)]
    pasos = plan.get("pasos")
    if isinstance(pasos, list) and pasos:
        partes.append("    pasos:")
        partes += [_partido(f"{i}. {p}", ancho, inicio="      ", sangria="         ") for i, p in enumerate(pasos, 1)]
    elif pasos:
        partes.append(campo("pasos", pasos))
    if plan.get("cuando_parar"):
        partes.append(campo("cuándo parar", plan["cuando_parar"]))

    def valor(v):
        if v is None or v == []:
            return "—"
        return ", ".join(map(str, v)) if isinstance(v, list) else str(v)

    campos = [(n, plan[c]) for c, n in (("buscar", "busca"), ("excluir", "excluye"), ("dieta", "dieta"),
                                        ("porciones", "porciones"), ("receta_id", "receta")) if c in plan]
    if campos:
        partes.append(_partido(" · ".join(f"{n}: {valor(v)}" for n, v in campos), ancho, inicio="    ", sangria="      "))
    if plan.get("se_puede_responder") is False:
        partes.append("    se puede responder: no")
    return "\n".join(["plan"] + partes)


def _verificacion(e: dict, ancho: int) -> str:
    if e.get("ok"):
        return "verificación: aprobó"
    if e.get("rechazada"):
        return _partido(f"verificación: RECHAZÓ · {e.get('problema', '')}", ancho)
    return _partido(f"verificación: objetó pero ya no quedan rechazos, termina igual · {e.get('problema', '')}", ancho)


def _linea(e: dict, ancho: int, herramienta: str | None = None) -> str:
    tipo, paso = e["evento"], e.get("paso")
    pre = f"[{paso}] " if paso is not None else ""
    if tipo == "corrida_inicio":
        config = e.get("config", {})
        num_ctx = config.get("modelo", {}).get("num_ctx", config.get("num_ctx"))
        return f"INICIO {e['tarea']} · {e['modelo']} · num_ctx {num_ctx}"
    if tipo == "llamada_modelo":
        cabeza = f"{pre}modelo · {e['tokens_entrada']} → {e['tokens_salida']} tokens · {e['duracion_ms'] / 1000:.1f} s"
        if e.get("rol") == "planificador":   # el texto es el plan en JSON (recortado a 500): el evento plan lo trae entero
            return f"{cabeza} · escribió el plan"
        if not e.get("texto"):
            return cabeza
        return cabeza + " · escribió:\n" + _partido(e["texto"], ancho, inicio="    ")
    if tipo == "llamada_herramienta":
        argumentos = e["argumentos"] if isinstance(e["argumentos"], str) else json.dumps(e["argumentos"], ensure_ascii=False)
        return f"{pre}→ {e['nombre']}({argumentos})"
    if tipo == "resultado_herramienta":
        marca = "ok" if e["ok"] else "ERROR"
        recorte = " (recortado)" if e["truncado"] else ""
        contenido = e.get("contenido", "")
        if not e["ok"]:      # un error explica qué corregir: va entero
            try:
                mensaje = json.loads(contenido).get("error", contenido)
            except (ValueError, AttributeError):
                mensaje = contenido
            return _partido(f"{pre}← ERROR: {mensaje}", ancho)
        resumido = {"faltantes": _faltantes, "buscar_recetas": _buscar}.get(herramienta, lambda _: None)(contenido)
        if resumido:
            return f"{pre}← {marca}{recorte} · {resumido}"
        return f"{pre}← {marca}{recorte} {e['caracteres']} car.: {_corto(e.get('contenido', ''), ancho)}"
    if tipo == "reintento_modelo":
        return f"{pre}reintento {e['intento']}: {_corto(e['motivo'], ancho)}"
    if tipo == "sin_llamadas":
        # la traza no guarda el recordatorio, pero el loop lo manda siempre justo después (harness/bucle.py)
        return (f"{pre}sin llamadas, escribió: {_corto(e['texto'], ancho)}\n"
                + _partido(f"{pre}← recordatorio: {RECORDATORIO}", ancho))
    if tipo == "llamada_rescatada":
        return f"{pre}llamada rescatada del texto: {_corto(e['texto'], ancho)}"
    if tipo == "plan":
        return pre + _plan(e, ancho)
    if tipo == "verificacion":
        return pre + _verificacion(e, ancho)
    if tipo == "corrida_fin":
        return _partido(f"FIN {e['estado']} · respuesta: {e['respuesta']!r} · motivo: {e.get('motivo')}", ancho)
    return f"{pre}{tipo}"


def _lineas(ruta: Path, ancho: int) -> list[str]:
    eventos = [json.loads(l) for l in Path(ruta).read_text(encoding="utf-8").splitlines() if l.strip()]
    nombres = {e["id"]: e["nombre"] for e in eventos if e["evento"] == "llamada_herramienta" and "id" in e}
    return [linea for e in eventos for linea in _linea(e, ancho, nombres.get(e.get("id"))).split("\n")]


def resumen(ruta: Path, *, ancho: int = 160) -> str:
    return "\n".join(_lineas(ruta, ancho))


def comparar(ruta_a: Path, ruta_b: Path, *, ancho: int = 70) -> str:
    def celda(linea: str) -> str:      # _corto junta los espacios: la sangría se separa antes
        sangria = len(linea) - len(linea.lstrip(" "))
        return " " * sangria + _corto(linea, ancho - sangria)

    filas = zip_longest(_lineas(ruta_a, ancho), _lineas(ruta_b, ancho), fillvalue="")
    return "\n".join(f"{celda(a):<{ancho}} | {celda(b)}" for a, b in filas)
