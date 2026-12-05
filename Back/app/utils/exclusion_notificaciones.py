"""Exclusión local de notificaciones; archivo persistente, nunca unlink ni reemplazo."""
import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
import errno
import os
from pathlib import Path
import stat
from threading import get_ident

from app.core.exceptions import AppError


RUTA_BLOQUEO = Path(__file__).resolve().parents[2] / '.notificaciones.lock'
_actual = ContextVar('guardia_notificaciones', default=None)
_abiertas = set()


def _error():
    return AppError(503, 'No se pudo comprobar la exclusión del emisor', 'EXCLUSION_NO_DISPONIBLE')


def _bloquear(descriptor):
    if os.name == 'nt':
        import msvcrt
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
    elif os.name == 'posix':
        import fcntl
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:
        raise _error()


class GuardiaNotificaciones:
    def __init__(self):
        self._fd = None
        self._pid, self._hilo = os.getpid(), get_ident()
        self._reserva, self._consumida = None, False
        self._transportes = set()
        self._cierre_incierto = False

    def __enter__(self):
        if self._fd is not None or self._pid != os.getpid() or self._hilo != get_ident():
            raise _error()
        intento_lock = False
        try:
            self._fd = os.open(RUTA_BLOQUEO, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            _abiertas.add(self)
            os.set_inheritable(self._fd, False)
            self._comprobar_archivo()
            intento_lock = True
            _bloquear(self._fd)
        except BaseException as error:
            self.liberar()
            if isinstance(error, OSError):
                if intento_lock and error.errno in (errno.EACCES, errno.EAGAIN):
                    raise AppError(409, 'Hay otro emisor o recuperación activo', 'EMISOR_OCUPADO') from None
                raise _error() from None
            raise
        self._contexto = _actual.set(self)
        return self

    def _comprobar_archivo(self):
        abierto, ruta = os.fstat(self._fd), os.lstat(RUTA_BLOQUEO)
        if (not stat.S_ISREG(abierto.st_mode) or stat.S_ISLNK(ruta.st_mode)
            or (abierto.st_dev, abierto.st_ino) != (ruta.st_dev, ruta.st_ino)
            or os.get_inheritable(self._fd)):
            raise _error()

    def comprobar(self, *, sin_transporte=True):
        if (self._fd is None or self._pid != os.getpid() or self._hilo != get_ident()
            or _actual.get() is not self or (sin_transporte and self._transportes)):
            raise _error()
        try:
            self._comprobar_archivo()
        except OSError:
            raise _error() from None
        return self

    def vincular_reserva(self, reserva):
        self.comprobar()
        self._reserva, self._consumida = reserva, False

    def invalidar_reserva(self):
        self.comprobar()
        self._reserva = None

    @contextmanager
    def transporte(self, reserva):
        self.comprobar()
        if self._reserva is not reserva or self._consumida:
            raise _error()
        self._consumida = True
        tarea = asyncio.current_task()
        self._transportes.add(tarea)
        try:
            yield
        finally:
            if not self._cierre_incierto:
                self._transportes.remove(tarea)

    def retener_por_cierre_incierto(self):
        self.comprobar(sin_transporte=False)
        self._cierre_incierto = True

    def liberar(self):
        # Ante uso incorrecto o fallo de close, retener el descriptor y fallar cerrado.
        if self._transportes or self._pid != os.getpid() or self._hilo != get_ident():
            raise _error()
        if self._fd is not None:
            try:
                os.close(self._fd)  # El OS libera el lock, también tras muerte del proceso.
            except OSError:
                raise _error() from None
            self._fd = None
        self._reserva = None
        _abiertas.discard(self)

    def __exit__(self, *args):
        try:
            self.liberar()
        finally:
            _actual.reset(self._contexto)


def exigir_guardia(*, sin_transporte=True):
    guardia = _actual.get()
    if guardia is None:
        raise _error()
    return guardia.comprobar(sin_transporte=sin_transporte)


def exigir_transporte():
    guardia = exigir_guardia(sin_transporte=False)
    if asyncio.current_task() not in guardia._transportes:
        raise _error()


def _cerrar_heredadas():
    # CLOEXEC no cubre fork sin exec. Cerrar copia sin flock(LOCK_UN) del padre.
    for guardia in _abiertas:
        os.close(guardia._fd)
        guardia._fd = None
    _abiertas.clear()
    _actual.set(None)


if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_cerrar_heredadas)
