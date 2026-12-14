from functools import wraps
import re

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, ValidationError

from models import Usuario, db

auth = Blueprint('auth', __name__)


class RegistroForm(FlaskForm):
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=80)])
    correo = StringField('Correo electrónico', validators=[DataRequired(), Length(max=160)])
    password = PasswordField('Contraseña', validators=[DataRequired(), Length(min=8, max=128)])
    confirmar = PasswordField('Confirmar contraseña', validators=[DataRequired(), EqualTo('password', message='Las contraseñas no coinciden.')])
    submit = SubmitField('Crear cuenta')

    def validate_correo(self, field):
        correo = (field.data or '').strip()
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', correo):
            raise ValidationError('Escribe un correo electrónico válido.')


class LoginForm(FlaskForm):
    correo = StringField('Correo electrónico', validators=[DataRequired(), Length(max=160)])
    password = PasswordField('Contraseña', validators=[DataRequired()])
    submit = SubmitField('Iniciar sesión')


def usuario_actual():
    usuario_id = session.get('usuario_id')
    return db.session.get(Usuario, usuario_id) if usuario_id else None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if usuario_actual() is None:
            flash('Inicia sesión para continuar.', 'error')
            destino = request.referrer if request.method != 'GET' else request.full_path
            return redirect(url_for('auth.login', next=destino or url_for('listar')))
        return view(*args, **kwargs)
    return wrapped


@auth.route('/registro', methods=['GET', 'POST'])
def registro():
    if usuario_actual():
        return redirect(url_for('index'))
    form = RegistroForm()

    if request.method == 'POST':
        if not form.validate_on_submit():
            for campo in form:
                for error in campo.errors:
                    flash(error, 'error')
            return redirect(url_for('auth.registro'), code=303)

        correo = form.correo.data.strip().lower()
        if Usuario.query.filter_by(correo=correo).first():
            flash('Ya existe una cuenta con ese correo.', 'error')
            return redirect(url_for('auth.registro'), code=303)

        usuario = Usuario(nombre=form.nombre.data.strip(), correo=correo)
        usuario.establecer_password(form.password.data)
        db.session.add(usuario)
        db.session.commit()
        session.clear()
        session['usuario_id'] = usuario.id
        flash('Tu cuenta está lista.', 'exito')
        return redirect(url_for('listar'), code=303)

    return render_template('registro.html', form=form)

@auth.route('/login', methods=['GET', 'POST'])
def login():
    if usuario_actual():
        return redirect(url_for('index'))
    form = LoginForm()

    if request.method == 'POST':
        if form.validate_on_submit():
            correo = form.correo.data.strip().lower()
            usuario = Usuario.query.filter_by(correo=correo).first()
            if usuario and usuario.verificar_password(form.password.data):
                session.clear()
                session['usuario_id'] = usuario.id
                destino = request.args.get('next', '')
                if not destino.startswith('/') or destino.startswith('//'):
                    destino = url_for('listar')
                return redirect(destino, code=303)
            flash('Correo o contraseña incorrectos.', 'error')
        else:
            for campo in form:
                for error in campo.errors:
                    flash(error, 'error')
        return redirect(url_for('auth.login'), code=303)

    return render_template('login.html', form=form)

@auth.route('/logout', methods=['POST'])
def logout():
    session.clear()
    flash('Has cerrado sesión.', 'exito')
    return redirect(url_for('index'))


@auth.route('/favoritos')
@login_required
def mis_favoritos():
    return redirect(url_for('listar', favoritas=1))


@auth.route('/favoritos/<int:receta_id>', methods=['POST'])
@login_required
def alternar_favorito(receta_id):
    from models import Receta

    usuario = usuario_actual()
    receta = db.session.get(Receta, receta_id)
    if receta is None or receta.usuario_id != usuario.id:
        return ('Receta no encontrada.', 404)
    if receta in usuario.favoritos:
        usuario.favoritos.remove(receta)
        flash('Receta quitada de favoritos.', 'exito')
    else:
        usuario.favoritos.append(receta)
        flash('Receta agregada a favoritos.', 'exito')
    db.session.commit()
    return redirect(request.referrer or url_for('listar'))
