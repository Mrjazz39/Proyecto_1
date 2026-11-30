from flask import Flask, render_template, request, redirect, url_for, flash
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Length, InputRequired, NumberRange
from models import db, Receta, Categoria

app = Flask(__name__)

app.config['SECRET_KEY'] = 'mi_clave_secreta_super_segura'

# Configuración de la base de datos
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///recetas.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)


# Formulario de recetas
class RecetaForm(FlaskForm):

    nombre = StringField(
        'Nombre',
        validators=[
            DataRequired(message='El nombre es obligatorio.'),
            Length(max=100, message='Máximo 100 caracteres.')
        ]
    )

    descripcion = TextAreaField(
        'Descripción',
        validators=[
            DataRequired(message='La descripción es obligatoria.')
        ]
    )

    ingredientes = TextAreaField(
        'Ingredientes',
        validators=[
            DataRequired(message='Los ingredientes son obligatorios.')
        ]
    )

    preparacion = TextAreaField(
        'Preparación',
        validators=[
            DataRequired(message='La preparación es obligatoria.')
        ]
    )

    categoria_id = SelectField(
        'Categoría',
        coerce=int,
        validators=[
            InputRequired(message='Selecciona una categoría.'),
            NumberRange(min=1, message='Selecciona una categoría válida.')
        ]
    )

    tiempo = StringField(
        'Tiempo',
        validators=[
            DataRequired(message='El tiempo es obligatorio.'),
            Length(max=50, message='Máximo 50 caracteres.')
        ]
    )

    dificultad = SelectField(
        'Dificultad',
        choices=[
            ('', 'Selecciona la dificultad'),
            ('Fácil', 'Fácil'),
            ('Media', 'Media'),
            ('Difícil', 'Difícil')
        ],
        validators=[
            DataRequired(message='Selecciona una dificultad.')
        ]
    )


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


# INICIO
@app.route('/')
def index():
    return render_template('index.html')


# LISTAR RECETAS
@app.route('/listar')
def listar():

    categoria_id = request.args.get('categoria_id', '').strip()
    pagina = request.args.get('pagina', 1, type=int)

    categorias = Categoria.query.order_by(Categoria.nombre.asc()).all()

    consulta = Receta.query.join(Categoria)

    if categoria_id:
        if categoria_id.isdigit():
            consulta = consulta.filter(
                Receta.categoria_id == int(categoria_id)
            )
        else:
            categoria_id = ''

    consulta = consulta.order_by(Receta.nombre.asc())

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

    form = RecetaForm()
    categorias = Categoria.query.order_by(Categoria.nombre).all()

    form.categoria_id.choices = [
        (0, 'Selecciona una categoría')
    ] + [
        (categoria.id, categoria.nombre)
        for categoria in categorias
    ]

    if form.validate_on_submit():

        categoria = db.session.get(Categoria, form.categoria_id.data)

        if not categoria:
            flash('La categoría seleccionada no es válida.', 'error')
            return render_template(
                'formulario.html',
                form=form,
                categorias=categorias
            )

        nueva_receta = Receta(
            nombre=form.nombre.data.strip(),
            descripcion=form.descripcion.data.strip(),
            ingredientes=form.ingredientes.data.strip(),
            preparacion=form.preparacion.data.strip(),
            categoria_id=categoria.id,
            tiempo=form.tiempo.data.strip(),
            dificultad=form.dificultad.data
        )

        db.session.add(nueva_receta)
        db.session.commit()

        flash('¡Receta guardada exitosamente!', 'exito')
        return redirect(url_for('listar'))

    return render_template(
        'formulario.html',
        form=form,
        categorias=categorias
    )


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

    form = RecetaForm()

    form.categoria_id.choices = [
        (0, 'Selecciona una categoría')
    ] + [
        (categoria.id, categoria.nombre)
        for categoria in categorias
    ]

    if request.method == 'GET':
        form.nombre.data = receta.nombre
        form.descripcion.data = receta.descripcion
        form.ingredientes.data = receta.ingredientes
        form.preparacion.data = receta.preparacion
        form.categoria_id.data = receta.categoria_id
        form.tiempo.data = receta.tiempo
        form.dificultad.data = receta.dificultad

    if form.validate_on_submit():

        categoria = db.session.get(Categoria, form.categoria_id.data)

        if not categoria:
            flash('La categoría seleccionada no es válida.', 'error')
            return render_template(
                'formulario.html',
                form=form,
                categorias=categorias,
                receta=receta
            )

        receta.nombre = form.nombre.data.strip()
        receta.descripcion = form.descripcion.data.strip()
        receta.ingredientes = form.ingredientes.data.strip()
        receta.preparacion = form.preparacion.data.strip()
        receta.categoria_id = categoria.id
        receta.tiempo = form.tiempo.data.strip()
        receta.dificultad = form.dificultad.data

        db.session.commit()

        flash('Receta actualizada correctamente.', 'exito')
        return redirect(url_for('listar'))

    return render_template(
        'formulario.html',
        form=form,
        categorias=categorias,
        receta=receta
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