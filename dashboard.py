from flask import Blueprint, render_template
from models import db, Receta, Categoria, Usuario
from auth import login_required, usuario_actual
import re

dashboard_bp = Blueprint('dashboard', __name__)

def extraer_minutos(texto_tiempo):
    if not texto_tiempo: 
        return 0
    numeros = re.findall(r'\d+', str(texto_tiempo))
    if not numeros: 
        return 0
    minutos = int(numeros[0])
    if 'hora' in texto_tiempo.lower():
        minutos *= 60
    return minutos

@dashboard_bp.route('/dashboard')
@login_required
def ver_dashboard():
    usuario_id = usuario_actual().id
    
    # Obtenemos solo las recetas del usuario actual
    recetas = Receta.query.filter_by(usuario_id=usuario_id).all()
    total_recetas = len(recetas)
    
    # Estadisticas por categoria
    stats_categorias = db.session.query(
        Categoria.nombre, db.func.count(Receta.id)
    ).join(Receta, Categoria.id == Receta.categoria_id).filter(
        Receta.usuario_id == usuario_id
    ).group_by(Categoria.nombre).all()
    
    # Convertimos a listas asegurando que los numeros sean enteros
    categorias_labels = [str(cat[0]) for cat in stats_categorias]
    categorias_data = [int(cat[1]) for cat in stats_categorias]

    # Tiempo promedio
    tiempos = [extraer_minutos(r.tiempo) for r in recetas if extraer_minutos(r.tiempo) > 0]
    tiempo_promedio = round(sum(tiempos) / len(tiempos), 1) if tiempos else 0

    # Total de recetas favoritas
    total_favoritos = Receta.query.filter(
        Receta.usuario_id == usuario_id,
        Receta.usuarios_favoritos.any(Usuario.id == usuario_id)
    ).count()

    return render_template('dashboard.html', 
                           total_recetas=total_recetas, 
                           tiempo_promedio=tiempo_promedio,
                           total_favoritos=total_favoritos,
                           categorias_labels=categorias_labels,
                           categorias_data=categorias_data)