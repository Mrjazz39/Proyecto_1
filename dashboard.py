from flask import Blueprint, render_template
from models import db, Receta, Categoria, Usuario
from auth import login_required, usuario_actual

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/dashboard')
@login_required
def ver_dashboard():
    usuario_id = usuario_actual().id
    
    total_recetas = Receta.query.filter_by(usuario_id=usuario_id).count()
    tiempo_promedio_sql = db.session.query(db.func.avg(Receta.tiempo_minutos)).filter(
        Receta.usuario_id == usuario_id
    ).scalar()
    tiempo_promedio = round(float(tiempo_promedio_sql), 1) if tiempo_promedio_sql is not None else 0

    # Estadisticas por categoria
    stats_categorias = db.session.query(
        Categoria.nombre, db.func.count(Receta.id)
    ).join(Receta, Categoria.id == Receta.categoria_id).filter(
        Receta.usuario_id == usuario_id
    ).group_by(Categoria.nombre).all()
    
    # Convertimos a listas asegurando que los numeros sean enteros
    categorias_labels = [str(cat[0]) for cat in stats_categorias]
    categorias_data = [int(cat[1]) for cat in stats_categorias]

    # Total de recetas favoritas
    total_favoritos = Receta.query.filter(
        Receta.usuario_id == usuario_id,
        Receta.usuarios_favoritos.any(Usuario.id == usuario_id)
    ).count()

    total_categorias = sum(categorias_data)
    colores = ['#ff6b35', '#ffad42', '#ffd166', '#f27d42', '#d95d39', '#a94b35']
    categorias = [
        {'nombre': nombre, 'cantidad': cantidad, 'color': colores[indice % len(colores)],
         'porcentaje': round(cantidad * 100 / total_categorias) if total_categorias else 0}
        for indice, (nombre, cantidad) in enumerate(zip(categorias_labels, categorias_data))
    ]
    segmentos = []
    inicio = 0.0
    for categoria in categorias:
        fin = inicio + categoria['cantidad'] * 100 / total_categorias
        segmentos.append(f"{categoria['color']} {inicio:.2f}% {fin:.2f}%")
        inicio = fin
    grafico_gradiente = ', '.join(segmentos) or '#292929 0% 100%'

    return render_template('dashboard.html',
                           total_recetas=total_recetas,
                           tiempo_promedio=tiempo_promedio,
                           total_favoritos=total_favoritos,
                           categorias=categorias,
                           total_categorias=total_categorias,
                           grafico_gradiente=grafico_gradiente)
