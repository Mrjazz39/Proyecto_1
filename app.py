import os
import uuid

from flask import Flask, render_template, request, redirect, url_for, flash, abort, jsonify
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Length, InputRequired, NumberRange, ValidationError
from models import db, Receta, Categoria, Usuario
from auth import auth, login_required, usuario_actual
from sqlalchemy import func, inspect, text
from concurrent.futures import ThreadPoolExecutor
from dashboard import dashboard_bp
from api_recetas import (
    ErrorAPI, buscar_con_sugerencia, buscar_por_ingrediente, recomendaciones,
    buscar_por_letra, obtener_por_id, normalizar
)
from tiempos import a_minutos, mostrar_tiempo

app = Flask(__name__)
INTRO_RUN_ID = uuid.uuid4().hex
@app.context_processor
def exponer_identificador_de_intro():
    return {'intro_run_id': INTRO_RUN_ID}

@app.after_request
def evitar_reenvio_de_formularios(response):
    if request.endpoint in {'agregar', 'editar', 'auth.registro', 'auth.login'}:
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
    return response


def redirigir_con_errores(form, endpoint, **valores):
    for campo in form:
        for error in campo.errors:
            flash(error, 'error')
    return redirect(url_for(endpoint, **valores), code=303)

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
            DataRequired(message='La descripción es obligatoria.'),
            Length(max=2000, message='La descripción no puede superar 2000 caracteres.')
        ]
    )

    ingredientes = TextAreaField(
        'Ingredientes',
        validators=[
            DataRequired(message='Los ingredientes son obligatorios.'),
            Length(max=10000, message='Los ingredientes no pueden superar 10000 caracteres.')
        ]
    )

    preparacion = TextAreaField(
        'Preparación',
        validators=[
            DataRequired(message='La preparación es obligatoria.'),
            Length(max=20000, message='La preparación no puede superar 20000 caracteres.')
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

    def validate_tiempo(self, field):
        if field.data and a_minutos(field.data) is None:
            raise ValidationError('Escribe minutos o horas, por ejemplo: 30 minutos o 1 hora (máximo 24 horas).')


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

    # Guarda el tiempo en minutos para filtrar y calcular promedios directamente en SQL.
    if 'tiempo_minutos' not in columnas_receta:
        db.session.execute(text('ALTER TABLE "Recetas" ADD COLUMN tiempo_minutos INTEGER'))
        db.session.commit()

        filas_tiempo = db.session.execute(text(
            'SELECT id, tiempo FROM "Recetas" WHERE tiempo_minutos IS NULL'
        )).all()
        for fila in filas_tiempo:
            minutos = a_minutos(fila.tiempo)
            if minutos is not None:
                db.session.execute(text(
                    'UPDATE "Recetas" SET tiempo_minutos = :minutos WHERE id = :id'
                ), {'minutos': minutos, 'id': fila.id})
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
    filtro_tiempo = request.args.get('tiempo', '').strip()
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

    if filtro_tiempo == 'rapido':
        consulta = consulta.filter(Receta.tiempo_minutos <= 30)
    elif filtro_tiempo == 'medio':
        consulta = consulta.filter(Receta.tiempo_minutos.between(31, 60))
    elif filtro_tiempo == 'largo':
        consulta = consulta.filter(Receta.tiempo_minutos > 60)

    paginacion = consulta.order_by(Receta.nombre.asc()).paginate(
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
    form.categoria_id.choices = [(0, 'Selecciona una categoría')] + [(c.id, c.nombre) for c in categorias]

    if request.method == 'POST':
        if not form.validate_on_submit():
            return redirigir_con_errores(form, 'agregar')

        nombre = form.nombre.data.strip()
        duplicada = Receta.query.filter(
            Receta.usuario_id == usuario_actual().id,
            func.lower(Receta.nombre) == nombre.lower()
        ).first()
        if duplicada:
            flash('Ya tienes una receta con ese nombre en tu colección.', 'error')
            return redirect(url_for('listar'), code=303)

        categoria = db.session.get(Categoria, form.categoria_id.data)
        if not categoria:
            flash('La categoría seleccionada no es válida.', 'error')
            return redirect(url_for('agregar'), code=303)

        minutos = a_minutos(form.tiempo.data)
        nueva_receta = Receta(
            nombre=nombre,
            descripcion=form.descripcion.data.strip(),
            ingredientes=form.ingredientes.data.strip(),
            preparacion=form.preparacion.data.strip(),
            categoria_id=categoria.id,
            tiempo=mostrar_tiempo(minutos),
            tiempo_minutos=minutos,
            dificultad=form.dificultad.data,
            usuario_id=usuario_actual().id
        )
        db.session.add(nueva_receta)
        db.session.commit()
        flash('¡Receta guardada exitosamente!', 'exito')
        return redirect(url_for('listar'), code=303)

    return render_template('formulario.html', form=form, categorias=categorias)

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
    form.categoria_id.choices = [(0, 'Selecciona una categoría')] + [(c.id, c.nombre) for c in categorias]

    if request.method == 'GET':
        form.nombre.data = receta.nombre
        form.descripcion.data = receta.descripcion
        form.ingredientes.data = receta.ingredientes
        form.preparacion.data = receta.preparacion
        form.categoria_id.data = receta.categoria_id
        form.tiempo.data = receta.tiempo
        form.dificultad.data = receta.dificultad
        return render_template('formulario.html', form=form, categorias=categorias, receta=receta)

    if not form.validate_on_submit():
        return redirigir_con_errores(form, 'editar', id=receta.id)

    nombre = form.nombre.data.strip()
    duplicada = Receta.query.filter(
        Receta.usuario_id == usuario_actual().id,
        func.lower(Receta.nombre) == nombre.lower(),
        Receta.id != receta.id
    ).first()
    if duplicada:
        flash('Ya tienes otra receta con ese nombre en tu colección.', 'error')
        return redirect(url_for('editar', id=receta.id), code=303)

    categoria = db.session.get(Categoria, form.categoria_id.data)
    if not categoria:
        flash('La categoría seleccionada no es válida.', 'error')
        return redirect(url_for('editar', id=receta.id), code=303)

    minutos = a_minutos(form.tiempo.data)
    receta.nombre = nombre
    receta.descripcion = form.descripcion.data.strip()
    receta.ingredientes = form.ingredientes.data.strip()
    receta.preparacion = form.preparacion.data.strip()
    receta.categoria_id = categoria.id
    receta.tiempo = mostrar_tiempo(minutos)
    receta.tiempo_minutos = minutos
    receta.dificultad = form.dificultad.data
    db.session.commit()
    flash('Receta actualizada correctamente.', 'exito')
    return redirect(url_for('listar'), code=303)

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


def consultar_busqueda_sugerida(tipo, texto, modo='nombre'):
    """Preserva la forma (resultados, sugerencia) incluso ante un error API."""
    try:
        if modo == 'ingrediente':
            return buscar_por_ingrediente(tipo, texto), False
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
    modo_busqueda = request.args.get('modo', 'nombre')
    if modo_busqueda not in ('nombre', 'ingrediente'):
        modo_busqueda = 'nombre'

    if tipo not in ('todo', 'comida', 'bebida'):
        tipo = 'todo'

    quiere_comidas = tipo in ('todo', 'comida')
    quiere_bebidas = tipo in ('todo', 'bebida')

    comidas = []
    bebidas = []
    rec_comidas = []
    rec_bebidas = []
    error_api = False
    sugerencias = []
    hay_coincidencia_frase = False

    if q:
        # Las recetas de la colección se administran desde /listar.
        with ThreadPoolExecutor(max_workers=2) as pool:
            futuro_comidas = pool.submit(consultar_busqueda_sugerida, 'comida', q, modo_busqueda) if quiere_comidas else None
            futuro_bebidas = pool.submit(consultar_busqueda_sugerida, 'bebida', q, modo_busqueda) if quiere_bebidas else None

            if futuro_comidas:
                (comidas, sugerencia), fallo = futuro_comidas.result()
                error_api = error_api or fallo
                if sugerencia:
                    sugerencias.append(sugerencia)
                if comidas and not sugerencia and modo_busqueda == 'nombre':
                    hay_coincidencia_frase = True
            if futuro_bebidas:
                (bebidas, sugerencia), fallo = futuro_bebidas.result()
                error_api = error_api or fallo
                if sugerencia:
                    sugerencias.append(sugerencia)
                if bebidas and not sugerencia and modo_busqueda == 'nombre':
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
        modo_busqueda=modo_busqueda,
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
        'buscar.html', q='', tipo='todo', comidas=[], bebidas=[],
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
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    volver_a = request.referrer or url_for('explorar')

    if tipo not in ('comida', 'bebida'):
        abort(404)

    try:
        datos = obtener_por_id(tipo, id_api)
    except ErrorAPI:
        mensaje = 'No se pudo conectar con la API. Revisa tu conexión e inténtalo de nuevo.'
        if es_ajax:
            return jsonify(ok=False, mensaje=mensaje), 503
        flash(mensaje, 'error')
        return redirect(volver_a)

    if not datos:
        abort(404)

    existente = Receta.query.filter(
        func.lower(Receta.nombre) == datos['nombre'].lower(),
        Receta.usuario_id == usuario_actual().id
    ).first()
    if existente:
        mensaje = 'Esta receta ya está en tu colección.'
        if es_ajax:
            return jsonify(ok=True, ya_guardada=True, id=existente.id, mensaje=mensaje)
        flash(mensaje, 'exito')
        return redirect(volver_a)

    categoria = Categoria.query.filter_by(nombre=datos['categoria']).first()
    if not categoria:
        mensaje = 'No se encontró la categoría para esta receta.'
        if es_ajax:
            return jsonify(ok=False, mensaje=mensaje), 400
        flash(mensaje, 'error')
        return redirect(volver_a)

    nueva_receta = Receta(
        nombre=datos['nombre'],
        descripcion=datos['descripcion'],
        ingredientes=datos['ingredientes'],
        preparacion=datos['preparacion'],
        tiempo=datos['tiempo'],
        tiempo_minutos=a_minutos(datos['tiempo']),
        dificultad=datos['dificultad'],
        imagen=datos['imagen'] or None,
        categoria_id=categoria.id,
        usuario_id=usuario_actual().id
    )
    db.session.add(nueva_receta)
    db.session.commit()

    mensaje = 'Receta guardada en tu colección.'
    if es_ajax:
        return jsonify(ok=True, ya_guardada=False, id=nueva_receta.id, mensaje=mensaje)
    flash(mensaje, 'exito')
    return redirect(volver_a)


if __name__ == '__main__':
    app.run(debug=True)
