"""
Importa recetas desde TheMealDB (comidas) y TheCocktailDB (bebidas)
a la base de datos del proyecto, usando tus mismos modelos.

Uso (desde la carpeta del proyecto, con el entorno virtual activo):
    python importar_api.py

No necesita instalar nada extra: solo usa la librería estándar.
Las consultas a las APIs están en api_recetas.py.
"""
import urllib.parse

from app import app
from models import db, Receta, Categoria
from tiempos import a_minutos
from api_recetas import (
    ErrorAPI, MAPA_CATEGORIAS, URL_COMIDAS, URL_BEBIDAS,
    convertir_comida, convertir_bebida, normalizar, pedir_json,
)


# ---------------------------------------------------------------------------
# CONFIGURACIÓN (puedes editar esto)
# ---------------------------------------------------------------------------
# Cuántas recetas traer por cada categoría de la API
LIMITE_POR_CATEGORIA = 8
# Cuántas bebidas traer en total
LIMITE_BEBIDAS = 10
# Pausa entre peticiones (la clave "1" es compartida: mejor no abusar)
PAUSA_SEGUNDOS = 1.0


def consultar(url):
    """Igual que pedir_json, pero si falla avisa y devuelve None."""
    try:
        return pedir_json(url, pausa=PAUSA_SEGUNDOS)
    except ErrorAPI as error:
        print(f"  ! No se pudo consultar: {error}")
        return None


def descargar_comidas():
    recetas = []
    for categoria_api, categoria_local in MAPA_CATEGORIAS.items():
        print(f"Comidas: {categoria_api} -> {categoria_local}")
        lista = consultar(f"{URL_COMIDAS}/filter.php?c={urllib.parse.quote(categoria_api)}")
        if not lista or not lista.get("meals"):
            continue

        for resumen in lista["meals"][:LIMITE_POR_CATEGORIA]:
            detalle = consultar(f"{URL_COMIDAS}/lookup.php?i={resumen['idMeal']}")
            if not detalle or not detalle.get("meals"):
                continue
            receta = convertir_comida(detalle["meals"][0], categoria_local)
            if receta:
                recetas.append(receta)
    return recetas


def descargar_bebidas():
    recetas = []
    print("Bebidas: sin alcohol -> Bebida")
    lista = consultar(f"{URL_BEBIDAS}/filter.php?a=Non_Alcoholic")
    if not lista or not lista.get("drinks"):
        return recetas

    for resumen in lista["drinks"][:LIMITE_BEBIDAS]:
        detalle = consultar(f"{URL_BEBIDAS}/lookup.php?i={resumen['idDrink']}")
        if not detalle or not detalle.get("drinks"):
            continue
        receta = convertir_bebida(detalle["drinks"][0])
        if receta:
            recetas.append(receta)
    return recetas


def guardar(recetas):
    agregadas = 0
    omitidas = 0

    with app.app_context():
        categorias = {normalizar(c.nombre): c for c in Categoria.query.all()}
        existentes = {normalizar(r.nombre) for r in Receta.query.all()}

        for datos in recetas:
            categoria = categorias.get(normalizar(datos["categoria"]))
            clave = normalizar(datos["nombre"])

            if categoria is None or clave in existentes:
                omitidas += 1
                continue

            db.session.add(Receta(
                nombre=datos["nombre"],
                descripcion=datos["descripcion"],
                ingredientes=datos["ingredientes"],
                preparacion=datos["preparacion"],
                tiempo=datos["tiempo"],
                tiempo_minutos=a_minutos(datos["tiempo"]),
                dificultad=datos["dificultad"],
                imagen=datos["imagen"] or None,
                categoria_id=categoria.id,
            ))
            existentes.add(clave)
            agregadas += 1

        db.session.commit()

        print("\n===== RESULTADO =====")
        print(f"Recetas obtenidas de la API: {len(recetas)}")
        print(f"Agregadas: {agregadas}")
        print(f"Omitidas (duplicadas o sin categoría): {omitidas}")
        for nombre in ["Desayuno", "Almuerzo", "Cena", "Postre", "Bebida"]:
            categoria = categorias.get(normalizar(nombre))
            if categoria:
                total = Receta.query.filter_by(categoria_id=categoria.id).count()
                print(f"  {nombre}: {total}")


if __name__ == "__main__":
    print("Descargando recetas (puede tardar un poco por la pausa entre peticiones)...\n")
    todas = descargar_comidas() + descargar_bebidas()

    if todas:
        guardar(todas)
    else:
        print("No se obtuvo ninguna receta. Revisa tu conexión a internet.")
