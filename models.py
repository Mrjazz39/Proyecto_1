from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Receta(db.Model):
    __tablename__ = 'Recetas'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text, nullable=False)
    ingredientes = db.Column(db.Text, nullable=False)
    preparacion = db.Column(db.Text, nullable=False)
    categoria = db.Column(db.String(50), nullable=False)
    tiempo = db.Column(db.String(50), nullable=False)
    dificultad = db.Column(db.String(30), nullable=False)


