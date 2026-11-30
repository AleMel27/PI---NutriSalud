from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, PrimaryKeyConstraint, text
from sqlalchemy.dialects.mysql import BIGINT, CHAR, DATETIME, ENUM, INTEGER, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import EstadoVerificacionCorreo

if TYPE_CHECKING:
    from app.models.trabajador import Trabajador


class VerificacionCorreo(Base):
    __tablename__ = "verificacion_correo"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_verificacion_correo"),
        CheckConstraint("fecha_expiracion > fecha_creacion", name="ck_verificacion_expiracion"),
        CheckConstraint("(estado = 'VERIFICADO' AND fecha_verificacion IS NOT NULL) OR (estado <> 'VERIFICADO' AND fecha_verificacion IS NULL)", name="ck_verificacion_estado_fecha"),
        CheckConstraint("fecha_verificacion IS NULL OR (fecha_verificacion >= fecha_creacion AND fecha_verificacion < fecha_expiracion)", name="ck_verificacion_fecha"),
        Index("idx_verificacion_trabajador_estado", "id_trabajador", "estado"),
        Index("idx_verificacion_estado_expiracion", "estado", "fecha_expiracion"),
        {"mysql_engine": "InnoDB"},
    )

    id_verificacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    id_trabajador: Mapped[int] = mapped_column(INTEGER(unsigned=True), ForeignKey("trabajador.id_trabajador", name="fk_verificacion_trabajador"), nullable=False)
    correo_destino: Mapped[str] = mapped_column(VARCHAR(120), nullable=False)
    codigo_hash: Mapped[str] = mapped_column(CHAR(64, charset="ascii", collation="ascii_bin"), nullable=False)
    estado: Mapped[EstadoVerificacionCorreo] = mapped_column(ENUM(EstadoVerificacionCorreo, validate_strings=True, values_callable=lambda enum: [item.value for item in enum]), nullable=False, server_default=text("'PENDIENTE'"))
    intentos: Mapped[int] = mapped_column(TINYINT(unsigned=True), nullable=False, server_default=text("0"))
    fecha_creacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    fecha_expiracion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False)
    fecha_verificacion: Mapped[datetime | None] = mapped_column(DATETIME(), nullable=True)

    trabajador: Mapped[Trabajador] = relationship("Trabajador", back_populates="verificaciones_correo")
