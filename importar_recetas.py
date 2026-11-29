import json
from pathlib import Path

from app import app
from models import db, Receta, Categoria


RUTA_JSON = Path(__file__).parent / "data" / "recetas.json"


def normalizar(texto):
    return texto.strip().casefold()


def importar_recetas():
    if not RUTA_JSON.exists():
        print(f"No se encontró el archivo: {RUTA_JSON}")
        return

    with RUTA_JSON.open("r", encoding="utf-8") as archivo:
        recetas = json.load(archivo)

    if not isinstance(recetas, list):
        print("Error: el archivo JSON debe contener una lista de recetas.")
        return

    agregadas = 0
    omitidas = 0
    errores = []

    with app.app_context():
        categorias = {
            normalizar(categoria.nombre): categoria
            for categoria in Categoria.query.all()
        }

        nombres_existentes = {
            normalizar(receta.nombre)
            for receta in Receta.query.all()
        }

        for numero, datos in enumerate(recetas, start=1):
            try:
                campos_obligatorios = [
                    "categoria", "nombre", "descripcion",
                    "ingredientes", "preparacion", "tiempo", "dificultad"
                ]

                if not isinstance(datos, dict) or not all(
                    campo in datos and str(datos[campo]).strip()
                    for campo in campos_obligatorios
                ):
                    raise ValueError("Faltan campos obligatorios.")

                categoria = categorias.get(normalizar(datos["categoria"]))
                if categoria is None:
                    raise ValueError(
                        f"La categoría '{datos['categoria']}' no existe en la base de datos."
                    )

                nombre = datos["nombre"].strip()
                clave_nombre = normalizar(nombre)

                if clave_nombre in nombres_existentes:
                    omitidas += 1
                    continue

                receta = Receta(
                    nombre=nombre,
                    descripcion=datos["descripcion"].strip(),
                    ingredientes=datos["ingredientes"].strip(),
                    preparacion=datos["preparacion"].strip(),
                    tiempo=str(datos["tiempo"]).strip(),
                    dificultad=datos["dificultad"].strip(),
                    categoria_id=categoria.id
                )

                db.session.add(receta)
                nombres_existentes.add(clave_nombre)
                agregadas += 1

            except (ValueError, TypeError, KeyError) as error:
                errores.append(f"Receta #{numero}: {error}")

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            print(f"No se pudo completar la importación: {error}")
            return

        print("\n===== RESULTADO DE LA IMPORTACIÓN =====")
        print(f"Recetas leídas: {len(recetas)}")
        print(f"Recetas agregadas: {agregadas}")
        print(f"Recetas omitidas (ya existentes): {omitidas}")

        if errores:
            print(f"Registros con errores: {len(errores)}")
            for error in errores:
                print(f"- {error}")

        print("\n===== TOTAL POR CATEGORÍA =====")
        for nombre_categoria in ["Desayuno", "Almuerzo", "Cena", "Postre", "Bebida"]:
            categoria = categorias.get(normalizar(nombre_categoria))
            if categoria:
                total = Receta.query.filter_by(categoria_id=categoria.id).count()
                print(f"{nombre_categoria}: {total}")


if __name__ == "__main__":
    importar_recetas()
