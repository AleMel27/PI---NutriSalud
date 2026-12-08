"""Carga inicial explícita de desarrollo; no crea tablas ni modifica filas existentes."""
from decimal import Decimal
from getpass import GetPassWarning, getpass
from pathlib import Path
import sys
import warnings

# Permite ejecutar python scripts/seed.py desde el entorno existente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, dispose_engine, get_engine
from app.core.security import hash_password
from app.models import ClasificacionIMC, Rol, TipoEvaluacion, Usuario
from app.models.enums import RolNombre, TipoEvaluacionCodigo


DATABASE = 'nutrisalud_db'
TIPOS = (
    (TipoEvaluacionCodigo.IMC, 'Índice de masa corporal'),
    (TipoEvaluacionCodigo.SALTO_VERTICAL, 'Salto vertical'),
)
CLASIFICACIONES = (
    ('Bajo peso', Decimal('0.00'), Decimal('18.50'), 1),
    ('Peso normal', Decimal('18.50'), Decimal('25.00'), 2),
    ('Sobrepeso', Decimal('25.00'), Decimal('30.00'), 3),
    ('Obesidad grado I', Decimal('30.00'), Decimal('35.00'), 4),
    ('Obesidad grado II', Decimal('35.00'), Decimal('40.00'), 5),
    ('Obesidad grado III', Decimal('40.00'), Decimal('999.99'), 6),
)


class SeedError(ValueError):
    """Mensaje controlado, sin parámetros ni errores del controlador MySQL."""


def seed(db: Session) -> tuple[list[str], list[str], str]:
    settings = get_settings()
    if settings.APP_ENV != 'development' or settings.DB_NAME != DATABASE:
        raise SeedError('Solo se permite development con DB_NAME=nutrisalud_db.')
    if settings.MAIL_ENABLED:
        raise SeedError('La carga requiere MAIL_ENABLED=False; no se cambió la configuración.')
    if db.scalar(select(func.database())) != DATABASE:
        raise SeedError('La base conectada no es nutrisalud_db; carga cancelada.')

    nuevos_roles, nuevos_catalogos = [], []
    roles = {}
    for nombre in RolNombre:
        rol = db.scalar(select(Rol).where(Rol.nombre == nombre))
        if rol is None:
            rol = Rol(nombre=nombre)
            db.add(rol)
            nuevos_roles.append(nombre.value)
        roles[nombre] = rol

    for codigo, nombre in TIPOS:
        if db.scalar(select(TipoEvaluacion).where(TipoEvaluacion.codigo == codigo)) is None:
            db.add(TipoEvaluacion(codigo=codigo, nombre=nombre))
            nuevos_catalogos.append(codigo.value)

    catalogo = db.scalars(select(ClasificacionIMC)).all()
    for nombre, minimo, maximo, orden in CLASIFICACIONES:
        existente = db.scalar(select(ClasificacionIMC).where(ClasificacionIMC.nombre == nombre))
        if existente is not None and (
            existente.imc_minimo, existente.imc_maximo, existente.orden
        ) != (minimo, maximo, orden):
            raise SeedError('El catálogo IMC existente difiere del aprobado; no se sobrescribe.')
        if any(fila is not existente and fila.imc_minimo < maximo and fila.imc_maximo > minimo
               for fila in catalogo):
            raise SeedError('Existen intervalos IMC solapados; no se modifica el catálogo.')
        if existente is None:
            db.add(ClasificacionIMC(nombre=nombre, imc_minimo=minimo, imc_maximo=maximo, orden=orden))
            nuevos_catalogos.append(nombre)

    usuarios = db.scalars(select(Usuario).where(or_(
        Usuario.nombre_usuario == 'admin', Usuario.correo == 'admin@nutrisalud.pe',
    ))).all()
    if usuarios:
        if (len(usuarios) != 1 or usuarios[0].nombre_usuario != 'admin'
            or usuarios[0].correo != 'admin@nutrisalud.pe'
            or usuarios[0].id_rol != roles[RolNombre.ADMINISTRADOR].id_rol or not usuarios[0].activo):
            raise SeedError('Usuario o correo inicial ocupado por una cuenta incompatible; no se modifica.')
        administrador = 'existente conservado; contraseña y datos intactos'
    else:
        # Si no hay terminal segura, getpass no debe recurrir a entrada con eco.
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            password = getpass('Contraseña del administrador inicial: ')
            confirmacion = getpass('Confirmar contraseña: ')
        if password != confirmacion:
            raise SeedError('Las contraseñas no coinciden; carga cancelada.')
        password_hash = hash_password(password)
        del password, confirmacion
        db.add(Usuario(nombres='Administrador', apellidos='NutriSalud', nombre_usuario='admin',
                       correo='admin@nutrisalud.pe', rol=roles[RolNombre.ADMINISTRADOR],
                       password_hash=password_hash, activo=True))
        administrador = 'creado'
    return nuevos_roles, nuevos_catalogos, administrador


def main() -> int:
    try:
        with SessionLocal(bind=get_engine()) as db:
            try:
                roles, catalogos, administrador = seed(db)
                db.commit()
            except BaseException:
                db.rollback()
                raise
        print('Roles nuevos: ' + (', '.join(roles) or 'ninguno; existentes conservados'))
        print('Catálogos nuevos: ' + (', '.join(catalogos) or 'ninguno; existentes conservados'))
        print('Administrador: ' + administrador)
        return 0
    except SeedError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt):
        print('No se pudo confirmar la carga inicial. Revise el entorno y vuelva a ejecutar.', file=sys.stderr)
        return 1
    finally:
        dispose_engine()


if __name__ == '__main__':
    raise SystemExit(main())
