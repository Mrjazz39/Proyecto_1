"""
Consultas a TheMealDB (comidas) y TheCocktailDB (bebidas).

Este módulo NO depende de Flask ni de la base de datos: solo pide datos a las
APIs y los convierte al formato de tu modelo Receta. Lo usan:
  - app.py            -> buscador y recomendaciones
  - importar_api.py   -> importación masiva a la base de datos

Se usa la clave de prueba "1" de ambas APIs (gratis, sin registro).
"""
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor


# ---------------------------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------------------------
CLAVE = "1"
URL_COMIDAS = f"https://www.themealdb.com/api/json/v1/{CLAVE}"
URL_BEBIDAS = f"https://www.thecocktaildb.com/api/json/v1/{CLAVE}"

TIEMPO_ESPERA = 8             # segundos máximos por petición
SEGUNDOS_CACHE = 300          # las recomendaciones se guardan 5 minutos

# Categoría de TheMealDB  ->  categoría de TU proyecto
MAPA_CATEGORIAS = {
    "Breakfast": "Desayuno",
    "Dessert": "Postre",
    "Beef": "Almuerzo",
    "Chicken": "Almuerzo",
    "Pork": "Almuerzo",
    "Lamb": "Almuerzo",
    "Goat": "Almuerzo",
    "Pasta": "Cena",
    "Seafood": "Cena",
    "Vegetarian": "Cena",
    "Vegan": "Cena",
}
CATEGORIA_POR_DEFECTO = "Almuerzo"   # para Starter, Side, Miscellaneous...

# Las APIs buscan en inglés: este mini diccionario traduce palabras comunes
DICCIONARIO = {
    "pollo": "chicken", "carne": "beef", "res": "beef", "cerdo": "pork",
    "cordero": "lamb", "pescado": "fish", "salmon": "salmon", "atun": "tuna",
    "camaron": "shrimp", "camarones": "shrimp", "mariscos": "seafood",
    "arroz": "rice", "huevo": "egg", "huevos": "egg", "pasta": "pasta",
    "espagueti": "spaghetti", "pan": "bread", "sopa": "soup",
    "ensalada": "salad", "papa": "potato", "papas": "potato",
    "patata": "potato", "tomate": "tomato", "queso": "cheese",
    "chocolate": "chocolate", "pastel": "cake", "torta": "cake",
    "tarta": "pie", "galleta": "cookie", "galletas": "cookie",
    "helado": "ice cream", "panqueque": "pancake", "panqueques": "pancake",
    "hamburguesa": "burger", "taco": "taco", "tacos": "taco",
    "lentejas": "lentil", "frijoles": "bean", "garbanzo": "chickpea",
    "garbanzos": "chickpea", "champinones": "mushroom", "hongos": "mushroom",
    "cebolla": "onion", "ajo": "garlic", "limon": "lemon",
    "naranja": "orange", "manzana": "apple", "fresa": "strawberry",
    "platano": "banana", "banano": "banana", "coco": "coconut",
    "cafe": "coffee", "te": "tea", "leche": "milk", "ron": "rum",
    "ginebra": "gin", "cerveza": "beer", "vino": "wine", "jugo": "juice",
    "batido": "shake", "coctel": "cocktail", "piña": "pineapple",
    "pina": "pineapple", "verduras": "vegetable", "vegetariano": "vegetarian",
    "desayuno": "breakfast", "postre": "dessert",
}


class ErrorAPI(Exception):
    """La API no respondió o devolvió algo inválido."""


# ---------------------------------------------------------------------------
# UTILIDADES
# ---------------------------------------------------------------------------
def normalizar(texto):
    return str(texto).strip().casefold()


def quitar_acentos(texto):
    descompuesto = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def traducir_busqueda(texto):
    """'pollo frito' -> 'chicken frito' (palabra por palabra, si está en el diccionario)."""
    palabras = quitar_acentos(texto).casefold().split()
    return " ".join(DICCIONARIO.get(p, p) for p in palabras)


def pedir_json(url, pausa=0.0):
    """GET a la API. Devuelve el JSON o lanza ErrorAPI si algo falla."""
    try:
        with urllib.request.urlopen(url, timeout=TIEMPO_ESPERA) as respuesta:
            contenido = respuesta.read().decode("utf-8")
        return json.loads(contenido) if contenido.strip() else {}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
        raise ErrorAPI(f"{url}: {error}") from error
    finally:
        if pausa:
            time.sleep(pausa)


def juntar_ingredientes(datos):
    """Une strIngredient1..20 con strMeasure1..20 -> 'medida ingrediente; ...'."""
    items = []
    for i in range(1, 21):
        ingrediente = (datos.get(f"strIngredient{i}") or "").strip()
        medida = (datos.get(f"strMeasure{i}") or "").strip()
        if ingrediente:
            items.append(f"{medida} {ingrediente}".strip())
    return "; ".join(items) + "." if items else ""


def numerar_pasos(instrucciones):
    """Devuelve la lista de pasos sin numeración previa."""
    texto = (instrucciones or "").replace("\r", "\n")
    pasos = [p.strip() for p in texto.split("\n") if p.strip()]

    # Si vino todo en un solo párrafo, separar por oraciones
    if len(pasos) <= 1:
        pasos = [p.strip() for p in re.split(r"(?<=[.!?])\s+", texto) if p.strip()]

    limpios = []
    for paso in pasos:
        paso = re.sub(r"^(step\s*)?\d+[\.\):\-]?\s*", "", paso, flags=re.I).strip()
        if len(paso) > 2:
            limpios.append(paso)
    return limpios


def estimar_dificultad(num_ingredientes, num_pasos):
    puntos = num_ingredientes + num_pasos
    if puntos <= 10:
        return "Fácil"
    if puntos <= 20:
        return "Media"
    return "Difícil"


def estimar_tiempo(num_pasos):
    minutos = max(10, min(120, 10 + num_pasos * 5))
    return f"{minutos} minutos"


# ---------------------------------------------------------------------------
# CONVERSIÓN API -> FORMATO DE TU MODELO
# ---------------------------------------------------------------------------
def convertir_comida(datos, categoria_local=None):
    pasos = numerar_pasos(datos.get("strInstructions"))
    ingredientes = juntar_ingredientes(datos)
    if not (datos.get("idMeal") and datos.get("strMeal") and pasos and ingredientes):
        return None

    categoria_api = datos.get("strCategory") or ""
    area = datos.get("strArea") or "internacional"

    return {
        "id": str(datos["idMeal"]),
        "tipo": "comida",
        "categoria": categoria_local or MAPA_CATEGORIAS.get(categoria_api, CATEGORIA_POR_DEFECTO),
        "nombre": datos["strMeal"].strip()[:100],
        "descripcion": f"Plato de cocina {area} (categoría original: {categoria_api}).",
        "ingredientes": ingredientes,
        "preparacion": "\n".join(f"{n}. {p}" for n, p in enumerate(pasos, start=1)),
        "tiempo": estimar_tiempo(len(pasos)),
        "dificultad": estimar_dificultad(ingredientes.count(";") + 1, len(pasos)),
        "imagen": (datos.get("strMealThumb") or "").strip()[:500],
    }


def convertir_bebida(datos):
    pasos = numerar_pasos(datos.get("strInstructions"))
    ingredientes = juntar_ingredientes(datos)
    if not (datos.get("idDrink") and datos.get("strDrink") and pasos and ingredientes):
        return None

    tipo = datos.get("strAlcoholic") or "Bebida"
    vaso = datos.get("strGlass") or "vaso"

    return {
        "id": str(datos["idDrink"]),
        "tipo": "bebida",
        "categoria": "Bebida",
        "nombre": datos["strDrink"].strip()[:100],
        "descripcion": f"Bebida ({tipo}) que se sirve en {vaso}.",
        "ingredientes": ingredientes,
        "preparacion": "\n".join(f"{n}. {p}" for n, p in enumerate(pasos, start=1)),
        "tiempo": "5 minutos",
        "dificultad": "Fácil" if ingredientes.count(";") < 4 else "Media",
        "imagen": (datos.get("strDrinkThumb") or "").strip()[:500],
    }


# Datos de cada tipo: dónde consultar, qué campo trae la lista y cómo convertir
TIPOS = {
    "comida": {"url": URL_COMIDAS, "campo": "meals", "convertir": convertir_comida},
    "bebida": {"url": URL_BEBIDAS, "campo": "drinks", "convertir": convertir_bebida},
}


def _convertir_lista(tipo, lista):
    convertir = TIPOS[tipo]["convertir"]
    resultados, vistos = [], set()
    for datos in lista or []:
        receta = convertir(datos)
        if receta and receta["id"] not in vistos:
            vistos.add(receta["id"])
            resultados.append(receta)
    return resultados


# ---------------------------------------------------------------------------
# BÚSQUEDA POR NOMBRE
# ---------------------------------------------------------------------------
def buscar_con_sugerencia(tipo, texto):
    """Busca por nombre. Prueba la versión traducida, la original y, si hace
    falta, cada palabra por separado. Lanza ErrorAPI si la API no responde."""
    info = TIPOS[tipo]
    traducido = traducir_busqueda(texto)
    original = quitar_acentos(texto).strip()

    principales = [traducido]
    if normalizar(original) != normalizar(traducido):
        principales.append(original)

    # Plan B: tras probar la frase, buscar cada palabra útil y conservar
    # también su forma original para poder explicar la sugerencia al usuario.
    sueltas = []
    for palabra in (texto or '').strip().split():
        palabra_traducida = traducir_busqueda(palabra)
        if len(palabra_traducida) > 2 and all(
            palabra_traducida != termino for _, termino in sueltas
        ):
            sueltas.append((palabra, palabra_traducida))
    if len(sueltas) <= 1:
        sueltas = []

    resultados, vistos = [], set()

    def consultar(termino):
        datos = pedir_json(f"{info['url']}/search.php?s={urllib.parse.quote(termino)}")
        for receta in _convertir_lista(tipo, (datos or {}).get(info["campo"])):
            if receta["id"] not in vistos:
                vistos.add(receta["id"])
                resultados.append(receta)

    for termino in principales:
        consultar(termino)
        if resultados:
            return resultados, None

    if not resultados:
        for palabra_original, termino in sueltas:
            consultar(termino)
            if resultados:
                return resultados, palabra_original

    # Muestra todos los resultados que devolvió la API para esta búsqueda.
    return resultados, None


def buscar(tipo, texto):
    """Busca sin cambiar la interfaz de lista para los callers existentes."""
    resultados, _ = buscar_con_sugerencia(tipo, texto)
    return resultados


def buscar_comidas(texto):
    return buscar("comida", texto)


def buscar_bebidas(texto):
    return buscar("bebida", texto)


def buscar_por_ingrediente(tipo, texto):
    """Busca recetas por ingrediente y carga los detalles para las primeras opciones."""
    info = TIPOS[tipo]
    palabras = [p for p in quitar_acentos(texto).casefold().split()
                if p not in {"de", "del", "la", "el", "con", "y", "en"}]
    if not palabras:
        return [], None

    # Prioriza ingredientes reconocidos para que frases como "tasajo de pollo"
    # puedan sugerir pollo cuando el ingrediente compuesto no exista en la API.
    palabras.sort(key=lambda p: p not in DICCIONARIO)
    for palabra in palabras:
        ingrediente = DICCIONARIO.get(palabra, palabra)
        url = f"{info['url']}/filter.php?i={urllib.parse.quote(ingrediente)}"
        datos = pedir_json(url)
        candidatos = (datos or {}).get(info["campo"]) or []
        if not isinstance(candidatos, list):
            continue
        candidatos = [item for item in candidatos if isinstance(item, dict)]
        if not candidatos:
            continue

        ids = [item.get("idMeal" if tipo == "comida" else "idDrink") for item in candidatos]
        ids = [identificador for identificador in ids if identificador][:12]

        def cargar(identificador):
            try:
                return obtener_por_id(tipo, identificador)
            except ErrorAPI:
                return None

        with ThreadPoolExecutor(max_workers=5) as pool:
            resultados = [r for r in pool.map(cargar, ids) if r]
        sugerencia = None if len(palabras) == 1 and palabra == palabras[0] else palabra
        return resultados, sugerencia

    return [], None


def buscar_por_letra(tipo, letra):
    """Devuelve todas las comidas o bebidas de la API que empiezan con letra."""
    letra = (letra or "a").strip()[:1].lower()
    if not letra.isalpha():
        letra = "a"
    info = TIPOS[tipo]
    datos = pedir_json(f"{info['url']}/search.php?f={urllib.parse.quote(letra)}")
    return _convertir_lista(tipo, (datos or {}).get(info["campo"]))


# ---------------------------------------------------------------------------
# UNA RECETA POR ID
# ---------------------------------------------------------------------------
def obtener_por_id(tipo, id_api):
    """Devuelve la receta convertida, o None si no existe."""
    info = TIPOS[tipo]
    datos = pedir_json(f"{info['url']}/lookup.php?i={int(id_api)}")
    lista = (datos or {}).get(info["campo"])
    if not lista:
        return None
    return info["convertir"](lista[0])


# ---------------------------------------------------------------------------
# RECOMENDACIONES (recetas al azar, guardadas unos minutos en memoria)
# ---------------------------------------------------------------------------
_cache = {"hora": 0.0, "datos": None}


def _aleatorias(tipo, cantidad):
    info = TIPOS[tipo]

    def una(_):
        try:
            datos = pedir_json(f"{info['url']}/random.php")
        except ErrorAPI:
            return None
        lista = (datos or {}).get(info["campo"])
        return info["convertir"](lista[0]) if lista else None

    intentos = cantidad + 2   # unas cuantas de sobra por si salen repetidas
    with ThreadPoolExecutor(max_workers=intentos) as pool:
        obtenidas = list(pool.map(una, range(intentos)))

    unicas, vistos = [], set()
    for receta in obtenidas:
        if receta and receta["id"] not in vistos:
            vistos.add(receta["id"])
            unicas.append(receta)

    if not unicas:
        raise ErrorAPI(f"Sin respuesta de {info['url']}")
    return unicas[:cantidad]


def recomendaciones(cantidad_comidas=4, cantidad_bebidas=4, forzar=False):
    """Devuelve {'comidas': [...], 'bebidas': [...]} con recetas al azar.
    Lanza ErrorAPI si ninguna de las dos APIs responde."""
    ahora = time.time()
    if not forzar and _cache["datos"] and ahora - _cache["hora"] < SEGUNDOS_CACHE:
        return _cache["datos"]

    datos = {"comidas": [], "bebidas": []}
    errores = 0

    for tipo, clave, cantidad in (
        ("comida", "comidas", cantidad_comidas),
        ("bebida", "bebidas", cantidad_bebidas),
    ):
        try:
            datos[clave] = _aleatorias(tipo, cantidad)
        except ErrorAPI:
            errores += 1

    if errores == 2:
        raise ErrorAPI("Ninguna API respondió")

    _cache["hora"] = ahora
    _cache["datos"] = datos
    return datos
