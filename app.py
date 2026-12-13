import os

from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Length, InputRequired, NumberRange
from models import db, Receta, Categoria, Usuario
from auth import auth, login_required, usuario_actual
from sqlalchemy import func, inspect, text
from concurrent.futures import ThreadPoolExecutor
from dashboard import dashboard_bp
from api_recetas import (
    ErrorAPI, buscar_con_sugerencia, recomendaciones,
    buscar_por_letra, obtener_por_id, normalizar
)

app = Flask(__name__)

app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'chefsito-local-dev-key-change-before-deploy')

# Configuración de la base de datos
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///recetas.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
app.register_blueprint(auth)
app.jinja_env.globals['usuario_actual'] = usuario_actual

# Registrar el modulo del dashboard
app.register_blueprint(dashboard_bp)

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

    # db.create_all() no añade columnas a tablas existentes. Esta migración
    # conserva el catálogo local anterior y añade la nueva relación nullable.
    columnas_receta = {columna['name'] for columna in inspect(db.engine).get_columns('Recetas')}
    if 'usuario_id' not in columnas_receta:
        db.session.execute(text(
            'ALTER TABLE "Recetas" ADD COLUMN usuario_id INTEGER REFERENCES "Usuarios"(id)'
        ))
        db.session.commit()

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
    usuario = usuario_actual()
    resultado_api, error_api = consultar_api(recomendaciones, 3, 3)
    recetas_api = resultado_api.get('comidas', [])[:3] if resultado_api else []
    bebidas_api = resultado_api.get('bebidas', [])[:3] if resultado_api else []
    marcar_guardadas(recetas_api)
    marcar_guardadas(bebidas_api)

    recientes = []
    total_coleccion = 0
    total_favoritas = 0
    if usuario:
        total_coleccion = Receta.query.filter_by(usuario_id=usuario.id).count()
        total_favoritas = len(usuario.favoritos)
        recientes = (
            Receta.query.filter_by(usuario_id=usuario.id)
            .order_by(Receta.id.desc())
            .limit(3)
            .all()
        )

    return render_template(
        'index.html',
        recetas_api=recetas_api,
        bebidas_api=bebidas_api,
        recientes=recientes,
        total_coleccion=total_coleccion,
        total_favoritas=total_favoritas,
        error_api=error_api
    )


# LISTAR RECETAS
@app.route('/listar')
@login_required
def listar():
    categoria_id = request.args.get('categoria_id', '').strip()
    solo_favoritas = request.args.get('favoritas', '') == '1'
    filtro_tiempo = request.args.get('tiempo', '').strip() # NUEVO FILTRO
    pagina = request.args.get('pagina', 1, type=int)

    categorias = Categoria.query.order_by(Categoria.nombre.asc()).all()

    consulta = Receta.query.join(Categoria).filter(Receta.usuario_id == usuario_actual().id)

    if solo_favoritas:
        consulta = consulta.filter(
            Receta.usuarios_favoritos.any(Usuario.id == usuario_actual().id)
        )

    if categoria_id:
        if categoria_id.isdigit():
            consulta = consulta.filter(Receta.categoria_id == int(categoria_id))
        else:
            categoria_id = ''

    # Logica del filtro por tiempo
    if filtro_tiempo == 'rapido':
        consulta = consulta.filter(Receta.tiempo.like('%15%') | Receta.tiempo.like('%20%') | Receta.tiempo.like('%25%') | Receta.tiempo.like('%30%'))
    elif filtro_tiempo == 'medio':
        consulta = consulta.filter(Receta.tiempo.like('%40%') | Receta.tiempo.like('%45%') | Receta.tiempo.like('%50%') | Receta.tiempo.like('%60%'))
    elif filtro_tiempo == 'largo':
        consulta = consulta.filter(Receta.tiempo.like('%hora%') | Receta.tiempo.like('%90%') | Receta.tiempo.like('%120%'))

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
        categoria_seleccionada=categoria_id,
        solo_favoritas=solo_favoritas,
        filtro_tiempo=filtro_tiempo # Pasamos la variable al template
    )


# CREAR RECETA
@app.route('/crear', methods=['GET', 'POST'])
@app.route('/agregar', methods=['GET', 'POST'])
@login_required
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
            dificultad=form.dificultad.data,
            usuario_id=usuario_actual().id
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
@login_required
def detalle(id):

    receta = Receta.query.join(Categoria).filter(
        Receta.id == id,
        Receta.usuario_id == usuario_actual().id
    ).first_or_404()

    return render_template('detalle.html', receta=receta)


# ACTUALIZAR RECETA
@app.route('/actualizar/<int:id>', methods=['GET', 'POST'])
@app.route('/editar/<int:id>', methods=['GET', 'POST'])
@login_required
def editar(id):

    receta = Receta.query.filter_by(id=id, usuario_id=usuario_actual().id).first_or_404()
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
@login_required
def eliminar(id):

    receta = Receta.query.filter_by(id=id, usuario_id=usuario_actual().id).first_or_404()

    db.session.delete(receta)
    db.session.commit()

    flash('La receta ha sido eliminada.', 'exito')
    return redirect(url_for('listar'))


# BUSCADOR (recomendaciones + búsqueda en mis recetas y en la API)
def consultar_api(funcion, *args):
    """Ejecuta una consulta a la API; si falla devuelve ([], True)."""
    try:
        return funcion(*args), False
    except ErrorAPI:
        return [], True


def consultar_busqueda_sugerida(tipo, texto):
    """Preserva la forma (resultados, sugerencia) incluso ante un error API."""
    try:
        return buscar_con_sugerencia(tipo, texto), False
    except ErrorAPI:
        return ([], None), True


def marcar_guardadas(recetas_api):
    """Agrega 'local_id' a cada receta de la API que ya esté en mi base."""
    existentes = {
        normalizar(nombre): id_receta
        for id_receta, nombre in db.session.query(Receta.id, Receta.nombre)
        .filter(Receta.usuario_id == usuario_actual().id).all()
    } if usuario_actual() else {}
    for receta in recetas_api:
        receta['local_id'] = existentes.get(normalizar(receta['nombre']))
    return recetas_api


@app.route('/buscar')
@app.route('/explorar', endpoint='explorar')
def buscar():

    q = request.args.get('q', '').strip()[:60]
    tipo = request.args.get('tipo', 'todo')

    if tipo not in ('todo', 'comida', 'bebida'):
        tipo = 'todo'

    quiere_comidas = tipo in ('todo', 'comida')
    quiere_bebidas = tipo in ('todo', 'bebida')

    locales = []
    comidas = []
    bebidas = []
    rec_comidas = []
    rec_bebidas = []
    error_api = False
    sugerencias = []
    hay_coincidencia_frase = False

    if q:
        # Los resultados de búsqueda vienen de las APIs; las recetas guardadas
        # por el usuario se administran en /listar y no se mezclan aquí.
        with ThreadPoolExecutor(max_workers=2) as pool:
            futuro_comidas = pool.submit(consultar_busqueda_sugerida, 'comida', q) if quiere_comidas else None
            futuro_bebidas = pool.submit(consultar_busqueda_sugerida, 'bebida', q) if quiere_bebidas else None

            if futuro_comidas:
                (comidas, sugerencia), fallo = futuro_comidas.result()
                error_api = error_api or fallo
                if sugerencia:
                    sugerencias.append(sugerencia)
                if comidas and not sugerencia:
                    hay_coincidencia_frase = True
            if futuro_bebidas:
                (bebidas, sugerencia), fallo = futuro_bebidas.result()
                error_api = error_api or fallo
                if sugerencia:
                    sugerencias.append(sugerencia)
                if bebidas and not sugerencia:
                    hay_coincidencia_frase = True

        sugerencias = list(dict.fromkeys(sugerencias))

        marcar_guardadas(comidas)
        marcar_guardadas(bebidas)

    # 3) Recomendaciones: al entrar sin buscar, o si no se encontró nada
    if not (comidas or bebidas):
        datos, fallo = consultar_api(recomendaciones)
        error_api = error_api or fallo

        if datos:
            if quiere_comidas:
                rec_comidas = marcar_guardadas(datos['comidas'])
            if quiere_bebidas:
                rec_bebidas = marcar_guardadas(datos['bebidas'])

    return render_template(
        'buscar.html',
        q=q,
        tipo=tipo,
        locales=locales,
        comidas=comidas,
        bebidas=bebidas,
        rec_comidas=rec_comidas,
        rec_bebidas=rec_bebidas,
        error_api=error_api,
        sugerencias=sugerencias,
        hay_coincidencia_frase=hay_coincidencia_frase
    )


@app.route('/recetas')
def recetas_catalogo():
    letra = request.args.get('letra', 'a').strip()[:1].lower()
    if not letra.isalpha():
        letra = 'a'

    with ThreadPoolExecutor(max_workers=2) as pool:
        futura_comida = pool.submit(consultar_api, buscar_por_letra, 'comida', letra)
        futura_bebida = pool.submit(consultar_api, buscar_por_letra, 'bebida', letra)
        comidas, error_comidas = futura_comida.result()
        bebidas, error_bebidas = futura_bebida.result()

    marcar_guardadas(comidas)
    marcar_guardadas(bebidas)
    return render_template(
        'buscar.html', q='', tipo='todo', locales=[], comidas=[], bebidas=[],
        rec_comidas=[], rec_bebidas=[], error_api=error_comidas or error_bebidas,
        catalogo=True, letra=letra, catalogo_comidas=comidas,
        catalogo_bebidas=bebidas
    )


# VER UNA RECETA DE LA API (antes de guardarla)
@app.route('/receta-api/<tipo>/<int:id_api>')
def detalle_api(tipo, id_api):

    if tipo not in ('comida', 'bebida'):
        abort(404)

    try:
        receta = obtener_por_id(tipo, id_api)
    except ErrorAPI:
        flash('No se pudo conectar con la API. Revisa tu conexión a internet.', 'error')
        return redirect(url_for('explorar'))

    if not receta:
        abort(404)

    marcar_guardadas([receta])

    return render_template('detalle_api.html', receta=receta)


# GUARDAR UNA RECETA DE LA API EN MI BASE DE DATOS
@app.route('/guardar-api/<tipo>/<int:id_api>', methods=['POST'])
@login_required
def guardar_api(tipo, id_api):

    if tipo not in ('comida', 'bebida'):
        abort(404)

    try:
        datos = obtener_por_id(tipo, id_api)
    except ErrorAPI:
        flash('No se pudo conectar con la API. Revisa tu conexión a internet.', 'error')
        return redirect(url_for('explorar'))

    if not datos:
        abort(404)

    existente = Receta.query.filter(
        func.lower(Receta.nombre) == datos['nombre'].lower(),
        Receta.usuario_id == usuario_actual().id
    ).first()

    if existente:
        flash('Esa receta ya está en tus recetas.', 'exito')
        return redirect(url_for('detalle', id=existente.id))

    categoria = Categoria.query.filter_by(nombre=datos['categoria']).first()

    if not categoria:
        flash('No se encontró la categoría para esta receta.', 'error')
        return redirect(url_for('explorar'))

    nueva_receta = Receta(
        nombre=datos['nombre'],
        descripcion=datos['descripcion'],
        ingredientes=datos['ingredientes'],
        preparacion=datos['preparacion'],
        tiempo=datos['tiempo'],
        dificultad=datos['dificultad'],
        imagen=datos['imagen'] or None,
        categoria_id=categoria.id,
        usuario_id=usuario_actual().id
    )

    db.session.add(nueva_receta)
    db.session.commit()

    flash('¡Receta guardada en tus recetas!', 'exito')
    return redirect(url_for('detalle', id=nueva_receta.id))


if __name__ == '__main__':
    app.run(debug=True)
