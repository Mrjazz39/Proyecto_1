from flask import Flask, render_template, request, redirect, url_for, flash
from models import db, Receta, Categoria

app = Flask(__name__)
app.secret_key = 'mi_clave_secreta_super_segura'

# Configuración de la base de datos
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///recetas.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

with app.app_context():
    db.create_all()

    categorias_iniciales = [
        'Desayuno',
        'Almuerzo',
        'Cena',
        'Postre',
        'Bebida'
    ]

    for nombre in categorias_iniciales:
        existe = Categoria.query.filter_by(nombre=nombre).first()

        if not existe:
            db.session.add(Categoria(nombre=nombre))

    db.session.commit()


@app.route('/')
def index():
    return render_template('index.html')


# LISTAR RECETAS
@app.route('/listar')
def listar():

    # Obtener el filtro de categoría y el número de página
    categoria_id = request.args.get('categoria_id', '').strip()
    pagina = request.args.get('pagina', 1, type=int)

    # Obtener las categorías para el filtro
    categorias = Categoria.query.order_by(Categoria.nombre.asc()).all()

    # Consulta de recetas con JOIN
    consulta = Receta.query.join(Categoria)

    # Filtrar por categoría si se seleccionó una válida
    if categoria_id:
        if categoria_id.isdigit():
            consulta = consulta.filter(
                Receta.categoria_id == int(categoria_id)
            )
        else:
            categoria_id = ''

    # Ordenar alfabéticamente por nombre
    consulta = consulta.order_by(Receta.nombre.asc())

    # Mostrar máximo 12 recetas por página
    paginacion = consulta.paginate(
        page=max(1, pagina),
        per_page=12,
        error_out=False
    )

    return render_template(
        'listar.html',
        recetas=paginacion.items,
        categorias=categorias,
        paginacion=paginacion,
        categoria_seleccionada=categoria_id
    )


# CREAR RECETA
@app.route('/crear', methods=['GET', 'POST'])
@app.route('/agregar', methods=['GET', 'POST'])
def agregar():

    categorias = Categoria.query.order_by(Categoria.nombre).all()

    if request.method == 'POST':

        nombre = request.form.get('nombre', '').strip()
        descripcion = request.form.get('descripcion', '').strip()
        ingredientes = request.form.get('ingredientes', '').strip()
        preparacion = request.form.get('preparacion', '').strip()
        categoria_id = request.form.get('categoria_id', '').strip()
        tiempo = request.form.get('tiempo', '').strip()
        dificultad = request.form.get('dificultad', '').strip()

        # Validar campos obligatorios
        if not all([
            nombre, descripcion, ingredientes, preparacion,
            categoria_id, tiempo, dificultad
        ]):
            flash('¡Error! Todos los campos son obligatorios.', 'error')
            return redirect(url_for('agregar'))

        # Comprobar que la categoría exista
        categoria = db.session.get(Categoria, categoria_id)

        if not categoria:
            flash('La categoría seleccionada no es válida.', 'error')
            return redirect(url_for('agregar'))

        nueva_receta = Receta(
            nombre=nombre,
            descripcion=descripcion,
            ingredientes=ingredientes,
            preparacion=preparacion,
            categoria_id=categoria.id,
            tiempo=tiempo,
            dificultad=dificultad
        )

        db.session.add(nueva_receta)
        db.session.commit()

        flash('¡Receta guardada exitosamente!', 'exito')
        return redirect(url_for('listar'))

    return render_template('formulario.html', categorias=categorias)


# DETALLE DE UNA RECETA
@app.route('/detalle/<int:id>')
def detalle(id):

    receta = Receta.query.join(Categoria).filter(
        Receta.id == id
    ).first_or_404()

    return render_template('detalle.html', receta=receta)


# ACTUALIZAR RECETA
@app.route('/actualizar/<int:id>', methods=['GET', 'POST'])
@app.route('/editar/<int:id>', methods=['GET', 'POST'])
def editar(id):

    receta = Receta.query.get_or_404(id)
    categorias = Categoria.query.order_by(Categoria.nombre).all()

    if request.method == 'POST':

        nombre = request.form.get('nombre', '').strip()
        descripcion = request.form.get('descripcion', '').strip()
        ingredientes = request.form.get('ingredientes', '').strip()
        preparacion = request.form.get('preparacion', '').strip()
        categoria_id = request.form.get('categoria_id', '').strip()
        tiempo = request.form.get('tiempo', '').strip()
        dificultad = request.form.get('dificultad', '').strip()

        # Validar campos obligatorios
        if not all([
            nombre, descripcion, ingredientes, preparacion,
            categoria_id, tiempo, dificultad
        ]):
            flash('¡Error! Todos los campos son obligatorios.', 'error')
            return redirect(url_for('editar', id=id))

        # Comprobar que la categoría exista
        categoria = db.session.get(Categoria, categoria_id)

        if not categoria:
            flash('La categoría seleccionada no es válida.', 'error')
            return redirect(url_for('editar', id=id))

        receta.nombre = nombre
        receta.descripcion = descripcion
        receta.ingredientes = ingredientes
        receta.preparacion = preparacion
        receta.categoria_id = categoria.id
        receta.tiempo = tiempo
        receta.dificultad = dificultad

        db.session.commit()

        flash('Receta actualizada correctamente.', 'exito')
        return redirect(url_for('listar'))

    return render_template(
        'formulario.html',
        receta=receta,
        categorias=categorias
    )


# ELIMINAR RECETA
@app.route('/eliminar/<int:id>', methods=['POST'])
def eliminar(id):

    receta = Receta.query.get_or_404(id)

    db.session.delete(receta)
    db.session.commit()

    flash('La receta ha sido eliminada.', 'exito')
    return redirect(url_for('listar'))


if __name__ == '__main__':
    app.run(debug=True)