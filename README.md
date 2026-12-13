# Chefsito

Gestor de recetas con búsqueda de información en TheMealDB. Las recetas guardadas por una cuenta se almacenan en SQLite y quedan asociadas a su usuario.

## Módulo de usuarios y favoritos

- `Usuario` guarda nombre, correo único y hash de contraseña. La contraseña original nunca se almacena.
- `Receta.usuario_id` implementa la relación de un usuario con sus recetas.
- `Favoritos` es la tabla de asociación entre usuarios y recetas guardadas.
- `auth.py` define registro, inicio y cierre de sesión, lista de favoritos y acción para marcar/quitar favoritos.
- Rutas: `/registro`, `/login`, `/logout`, `/favoritos`, y `POST /favoritos/<receta_id>`.
- Las recetas, edición y eliminación solo son accesibles a la cuenta propietaria.

Al iniciar, la aplicación crea las tablas nuevas y agrega `usuario_id` si se usa una base SQLite previa. Las recetas antiguas sin dueño se conservan en la base, pero no aparecen en las cuentas; los nuevos usuarios guardan sus propias recetas.

Para ejecutar en desarrollo, instala las dependencias que el proyecto ya utiliza (Flask, Flask-SQLAlchemy, Flask-WTF y WTForms) y ejecuta `python app.py`. En despliegues, configura una variable de entorno `SECRET_KEY` privada.
