from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Categoria(db.Model):
    __tablename__ = 'Categorias'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False, unique=True)

    # Relación con las recetas
    recetas = db.relationship('Receta', back_populates='categoria')


class Receta(db.Model):
    __tablename__ = 'Recetas'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text, nullable=False)
    ingredientes = db.Column(db.Text, nullable=False)
    preparacion = db.Column(db.Text, nullable=False)
    tiempo = db.Column(db.String(50), nullable=False)
    dificultad = db.Column(db.String(30), nullable=False)
    imagen = db.Column(db.String(500), nullable=True)

    # Clave foránea
    categoria_id = db.Column(
        db.Integer,
        db.ForeignKey('Categorias.id'),
        nullable=False
    )

    # Relación con la categoría
    categoria = db.relationship('Categoria', back_populates='recetas')