from flask import Flask, render_template, request, redirect, url_for, flash
from models import db, Receta

app = Flask(__name__)
app.secret_key = 'mi_clave_secreta_super_segura' # Necesario para los mensajes flash

# Configuración de la base de datos
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///recetas.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/listar')
def listar():
    recetas = Receta.query.all()
    return render_template('listar.html', recetas=recetas)

@app.route('/agregar', methods=['GET', 'POST'])
def agregar():
    if request.method == 'POST':
        # VALIDACIÓN MANUAL (Requisito de la rúbrica)
        nombre = request.form.get('nombre')
        descripcion = request.form.get('descripcion')
        ingredientes = request.form.get('ingredientes')
        preparacion = request.form.get('preparacion')
        categoria = request.form.get('categoria')
        tiempo = request.form.get('tiempo')
        dificultad = request.form.get('dificultad')

        if not nombre or not descripcion or not ingredientes or not preparacion or not categoria or not tiempo or not dificultad:
            flash('¡Error! Todos los campos son obligatorios.', 'error')
            return redirect(url_for('agregar'))

        nueva_receta = Receta(
            nombre=nombre, descripcion=descripcion, ingredientes=ingredientes,
            preparacion=preparacion, categoria=categoria, tiempo=tiempo, dificultad=dificultad
        )

        db.session.add(nueva_receta)
        db.session.commit()
        flash('¡Receta guardada exitosamente!', 'exito')
        return redirect(url_for('listar'))

    return render_template('formulario.html')

@app.route('/detalle/<int:id>')
def detalle(id):
    receta = Receta.query.get_or_404(id)
    return render_template('detalle.html', receta=receta)

@app.route('/editar/<int:id>', methods=['GET', 'POST'])
def editar(id):
    receta = Receta.query.get_or_404(id)

    if request.method == 'POST':
        # Validación manual para edición
        if not request.form.get('nombre') or not request.form.get('descripcion'):
            flash('¡Error! El nombre y la descripción no pueden estar vacíos.', 'error')
            return redirect(url_for('editar', id=id))

        receta.nombre = request.form['nombre']
        receta.descripcion = request.form['descripcion']
        receta.ingredientes = request.form['ingredientes']
        receta.preparacion = request.form['preparacion']
        receta.categoria = request.form['categoria']
        receta.tiempo = request.form['tiempo']
        receta.dificultad = request.form['dificultad']

        db.session.commit()
        flash('Receta actualizada correctamente.', 'exito')
        return redirect(url_for('listar'))

    return render_template('formulario.html', receta=receta)

@app.route('/eliminar/<int:id>', methods=['POST'])
def eliminar(id):
    receta = Receta.query.get_or_404(id)
    db.session.delete(receta)
    db.session.commit()
    flash('La receta ha sido eliminada.', 'exito')
    return redirect(url_for('listar'))

if __name__ == '__main__':
    app.run(debug=True)