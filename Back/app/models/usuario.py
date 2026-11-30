from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, FetchedValue, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.mysql import DATETIME, INTEGER, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
    from app.models.auditoria import Auditoria
    from app.models.evaluacion import Evaluacion
    from app.models.rol import Rol


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_usuario"),
        UniqueConstraint("correo", name="uq_usuario_correo"),
        UniqueConstraint("nombre_usuario", name="uq_usuario_nombre_usuario"),
        {"mysql_engine": "InnoDB"},
    )

    id_usuario: Mapped[int] = mapped_column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    id_rol: Mapped[int] = mapped_column(TINYINT(unsigned=True), ForeignKey("rol.id_rol", name="fk_usuario_rol"), nullable=False)
    nombres: Mapped[str] = mapped_column(VARCHAR(80), nullable=False)
    apellidos: Mapped[str] = mapped_column(VARCHAR(80), nullable=False)
    correo: Mapped[str] = mapped_column(VARCHAR(120), nullable=False)
    nombre_usuario: Mapped[str] = mapped_column(VARCHAR(40), nullable=False)
    password_hash: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    activo: Mapped[int] = mapped_column(TINYINT(display_width=1), nullable=False, server_default=text("1"))
    ultimo_acceso: Mapped[datetime | None] = mapped_column(DATETIME(), nullable=True)
    fecha_creacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    fecha_actualizacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"), server_onupdate=FetchedValue())

    rol: Mapped[Rol] = relationship("Rol", back_populates="usuarios")
    auditorias: Mapped[list[Auditoria]] = relationship("Auditoria", back_populates="usuario", passive_deletes="all")
    evaluaciones: Mapped[list[Evaluacion]] = relationship("Evaluacion", back_populates="usuario_registro", passive_deletes="all")
    autorizaciones_salto_vertical: Mapped[list[AutorizacionSaltoVertical]] = relationship("AutorizacionSaltoVertical", back_populates="medico", passive_deletes="all")
