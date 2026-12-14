from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


favoritos = db.Table(
    'Favoritos',
    db.Column('usuario_id', db.Integer, db.ForeignKey('Usuarios.id'), primary_key=True),
    db.Column('receta_id', db.Integer, db.ForeignKey('Recetas.id'), primary_key=True),
)


class Usuario(db.Model):
    __tablename__ = 'Usuarios'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(80), nullable=False)
    correo = db.Column(db.String(160), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    recetas = db.relationship('Receta', back_populates='usuario', cascade='all, delete-orphan')
    favoritos = db.relationship('Receta', secondary=favoritos, back_populates='usuarios_favoritos')

    def establecer_password(self, password):
        self.password_hash = generate_password_hash(password)

    def verificar_password(self, password):
        return check_password_hash(self.password_hash, password)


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
    tiempo_minutos = db.Column(db.Integer, nullable=True)
    dificultad = db.Column(db.String(30), nullable=False)
    imagen = db.Column(db.String(500), nullable=True)

    # Nullable para conservar las filas antiguas de la base local; las recetas
    # creadas desde ahora siempre pertenecen al usuario autenticado.
    usuario_id = db.Column(db.Integer, db.ForeignKey('Usuarios.id'), nullable=True, index=True)

    # Clave foránea
    categoria_id = db.Column(
        db.Integer,
        db.ForeignKey('Categorias.id'),
        nullable=False
    )

    # Relación con la categoría
    categoria = db.relationship('Categoria', back_populates='recetas')
    usuario = db.relationship('Usuario', back_populates='recetas')
    usuarios_favoritos = db.relationship('Usuario', secondary=favoritos, back_populates='favoritos')
