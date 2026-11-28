from flask import Flask, render_template, request, redirect, url_for
from models import db, Receta

app = Flask(__name__)

# Configuración de la base de datos
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///recetas.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# Crear la base de datos
with app.app_context():
    db.create_all()


# Página principal
@app.route('/')
def index():
    return render_template('index.html')


# Mostrar todas las recetas
@app.route('/listar')
def listar():
    recetas = Receta.query.all()
    return render_template('listar.html', recetas=recetas)


# Agregar una receta
@app.route('/agregar', methods=['GET', 'POST'])
def agregar():
    if request.method == 'POST':
        nueva_receta = Receta(
            nombre=request.form['nombre'],
            descripcion=request.form['descripcion'],
            ingredientes=request.form['ingredientes'],
            preparacion=request.form['preparacion'],
            categoria=request.form['categoria'],
            tiempo=request.form['tiempo'],
            dificultad=request.form['dificultad']
        )

        db.session.add(nueva_receta)
        db.session.commit()

        return redirect(url_for('listar'))

    return render_template('formulario.html')


# Mostrar los detalles de una receta
@app.route('/detalle/<int:id>')
def detalle(id):
    receta = Receta.query.get_or_404(id)
    return render_template('detalle.html', receta=receta)


# Editar una receta
@app.route('/editar/<int:id>', methods=['GET', 'POST'])
def editar(id):
    receta = Receta.query.get_or_404(id)

    if request.method == 'POST':
        receta.nombre = request.form['nombre']
        receta.descripcion = request.form['descripcion']
        receta.ingredientes = request.form['ingredientes']
        receta.preparacion = request.form['preparacion']
        receta.categoria = request.form['categoria']
        receta.tiempo = request.form['tiempo']
        receta.dificultad = request.form['dificultad']

        db.session.commit()

        return redirect(url_for('listar'))

    return render_template('formulario.html', receta=receta)


# Eliminar una receta
@app.route('/eliminar/<int:id>', methods=['POST'])
def eliminar(id):
    receta = Receta.query.get_or_404(id)

    db.session.delete(receta)
    db.session.commit()

    return redirect(url_for('listar'))


if __name__ == '__main__':
    app.run(debug=True)