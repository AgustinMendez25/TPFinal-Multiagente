"""La traza legible que muestran los notebooks."""
from harness import ver_traza
from trazas.registro import Registro


def _traza(carpeta, respuesta):
    r = Registro(carpeta, "mun-001")
    r.evento("corrida_inicio", modelo="qwen3:8b", config={"modelo": {"num_ctx": 8192}})
    r.evento("llamada_modelo", paso=1, modelo="qwen3:8b", num_ctx=8192, tokens_entrada=900, tokens_salida=40,
             duracion_ms=1200, texto="")
    r.evento("llamada_herramienta", paso=1, id="p1-1", nombre="goleadores", argumentos={"torneo": 1978})
    r.evento("resultado_herramienta", paso=1, id="p1-1", ok=True, truncado=False, caracteres=30, duracion_ms=4,
             contenido='[{"jugador": "Mario Kempes", "goles": 6}]')
    r.evento("corrida_fin", estado="respondida", respuesta=respuesta, pasos=1, motivo="goleadores 1978")
    return r.ruta


def test_resumen_muestra_cada_paso(tmp_path):
    texto = ver_traza.resumen(_traza(tmp_path, "6"))
    assert "modelo · 900 → 40 tokens · 1.2 s" in texto
    assert 'goleadores({"torneo": 1978})' in texto
    assert "Mario Kempes" in texto
    assert "FIN respondida · respuesta: '6' · motivo: goleadores 1978" in texto


def test_comparar_pone_dos_trazas_lado_a_lado(tmp_path):
    texto = ver_traza.comparar(_traza(tmp_path / "a", "5"), _traza(tmp_path / "b", "6"))
    assert "'5'" in texto and "'6'" in texto and " | " in texto


def _traza_recetas(carpeta, *, plan_ok=True):
    r = Registro(carpeta, "rec-016")
    if plan_ok:
        r.evento("plan", paso=1, ok=True, plan={"buscar": ["pollo"], "candidatas": "las de pollo",
                                                  "criterio": "la que deja menos por comprar",
                                                  "cuando_parar": "después de revisar todas"})
    else:
        r.evento("plan", paso=1, ok=False, error="el plan no es JSON válido", texto="{roto")
    r.evento("llamada_herramienta", paso=2, id="p2-1", nombre="faltantes", argumentos={"receta_id": 4053, "porciones": 4})
    r.evento("resultado_herramienta", paso=2, id="p2-1", ok=True, truncado=False, caracteres=200, duracion_ms=3,
             contenido='{"id": 4053, "nombre": "arroz con pollo", "porciones": 4, "ingredientes": ['
                       '{"ingrediente": "arroz", "alcanza": true}, {"ingrediente": "vino", "alcanza": false}, '
                       '{"ingrediente": "champinon", "alcanza": false}]}')
    r.evento("llamada_herramienta", paso=3, id="p3-1", nombre="faltantes", argumentos={"receta_id": 1, "porciones": 4})
    r.evento("resultado_herramienta", paso=3, id="p3-1", ok=True, truncado=True, caracteres=4000, duracion_ms=3,
             contenido='{"id": 1, "nombre": "recortada", "ingredientes": [{"ingrediente": "aj')
    r.evento("verificacion", paso=4, ok=False, problema="no comprobaste la dieta.", rechazada=True)
    r.evento("verificacion", paso=5, ok=True, problema=None, rechazada=False)
    return r.ruta


def test_resumen_muestra_plan_faltantes_y_verificacion(tmp_path):
    texto = ver_traza.resumen(_traza_recetas(tmp_path))
    assert "[1] plan\n    candidatas: las de pollo\n    criterio: la que deja menos por comprar\n" in texto
    assert "    cuándo parar: después de revisar todas" in texto
    assert "[2] ← ok · arroz con pollo: falta comprar 2: vino, champinon" in texto
    assert '[3] ← ok (recortado) 4000 car.: {"id": 1' in texto      # recortado: no se puede resumir, va crudo
    assert "[4] verificación: RECHAZÓ · no comprobaste la dieta." in texto
    assert "[5] verificación: aprobó" in texto


def test_resumen_no_corta_lo_que_explica_una_decision(tmp_path):
    r = Registro(tmp_path, "rec-001")
    largo = "revisar todas las candidatas en orden, " * 8 + "y elegir la primera que no pida comprar"
    r.evento("plan", paso=1, ok=True, plan={"criterio": largo})
    r.evento("llamada_herramienta", paso=1, id="p1-1", nombre="buscar_recetas", argumentos={"contiene": ["huevo"]})
    r.evento("resultado_herramienta", paso=1, id="p1-1", ok=True, truncado=False, caracteres=300, duracion_ms=3,
             contenido='{"total": 1163, "recetas": [{"posicion": 1, "id": 4360, "nombre": "bolitas de carne", '
                       '"minutos": 10}, {"posicion": 2, "id": 8477, "nombre": "huevos mollet", "minutos": 12}]}')
    r.evento("llamada_herramienta", paso=2, id="p2-1", nombre="buscar_recetas", argumentos={"dieta": "x"})
    r.evento("resultado_herramienta", paso=2, id="p2-1", ok=False, truncado=False, caracteres=300, duracion_ms=3,
             contenido='{"error": "' + "argumento que no existe, " * 10 + 'final del mensaje"}')
    texto = ver_traza.resumen(r.ruta, ancho=80)
    assert all(len(linea) <= 80 for linea in texto.splitlines())
    assert "…" not in texto
    assert "elegir la primera que no pida comprar" in texto
    assert "[1] ← ok · 1163 recetas, se ven 2 (la 1 es la más rápida):" in texto
    assert "\n    2. huevos mollet · id 8477 · 12 min" in texto
    assert "[2] ← ERROR: argumento que no existe" in texto and "final del mensaje" in texto


def test_resumen_muestra_el_plan_entero(tmp_path):
    r = Registro(tmp_path, "rec-016")
    r.evento("llamada_modelo", paso=1, modelo="qwen3:8b", num_ctx=8192, tokens_entrada=1409, tokens_salida=215,
             duracion_ms=7923, rol="planificador", texto='{"buscar": ["pollo", "vino"], "pasos": ["buscar_rec')
    r.evento("plan", paso=1, ok=True, plan={
        "buscar": ["pollo", "vino"], "excluir": [], "dieta": None, "porciones": 4, "receta_id": None,
        "candidatas": "todas las recetas que contienen pollo y vino", "criterio": "elegir la de menos faltantes",
        "pasos": ["buscar_recetas(contiene=[pollo, vino], excluye=[])",
                  "para cada receta encontrada, llamar a faltantes(receta_id, 4)",
                  "elegir la que tenga menos ingredientes por comprar"],
        "cuando_parar": "cuando encontrar la receta que deja menos ingredientes por comprar",
        "se_puede_responder": True})
    texto = ver_traza.resumen(r.ruta)
    assert "[1] modelo · 1409 → 215 tokens · 7.9 s · escribió el plan" in texto
    assert "buscar_rec" not in texto.split("plan\n")[0]       # el JSON recortado no se repite
    assert "    pasos:\n      1. buscar_recetas(contiene=[pollo, vino], excluye=[])\n" in texto
    assert "      3. elegir la que tenga menos ingredientes por comprar" in texto
    assert "    busca: pollo, vino · excluye: — · dieta: — · porciones: 4 · receta: —" in texto
    assert "se puede responder" not in texto


def test_resumen_avisa_si_el_plan_no_salio(tmp_path):
    texto = ver_traza.resumen(_traza_recetas(tmp_path, plan_ok=False))
    assert "[1] plan: NO SALIÓ (el plan no es JSON válido) · sigue sin plan" in texto


def test_resumen_muestra_el_recordatorio_tras_una_respuesta_sin_llamadas(tmp_path):
    from harness.bucle import RECORDATORIO
    r = Registro(tmp_path, "rec-017")
    r.evento("corrida_inicio", modelo="qwen3:8b", config={"modelo": {"num_ctx": 8192}})
    r.evento("sin_llamadas", paso=3, texto="1")
    r.evento("corrida_fin", estado="respondida", respuesta="6", pasos=4, motivo="1 huevo por porción")
    texto = ver_traza.resumen(r.ruta, ancho=400)
    assert "[3] sin llamadas, escribió: 1" in texto
    assert f"← recordatorio: {RECORDATORIO}" in texto
