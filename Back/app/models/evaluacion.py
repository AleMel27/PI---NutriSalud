from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, ForeignKey, Index, text
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, INTEGER, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.evaluacion_imc import EvaluacionIMC
    from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
    from app.models.notificacion_correo import NotificacionCorreo
    from app.models.tipo_evaluacion import TipoEvaluacion
    from app.models.trabajador import Trabajador
    from app.models.usuario import Usuario


class Evaluacion(Base):
    __tablename__ = "evaluacion"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_evaluacion"),
        Index("idx_evaluacion_trabajador_fecha", "id_trabajador", "fecha_evaluacion"),
        Index("idx_evaluacion_tipo_fecha", "id_tipo_evaluacion", "fecha_evaluacion"),
        {"mysql_engine": "InnoDB"},
    )

    id_evaluacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    id_trabajador: Mapped[int] = mapped_column(INTEGER(unsigned=True), ForeignKey("trabajador.id_trabajador", name="fk_evaluacion_trabajador"), nullable=False)
    id_tipo_evaluacion: Mapped[int] = mapped_column(TINYINT(unsigned=True), ForeignKey("tipo_evaluacion.id_tipo_evaluacion", name="fk_evaluacion_tipo"), nullable=False)
    id_usuario_registro: Mapped[int] = mapped_column(INTEGER(unsigned=True), ForeignKey("usuario.id_usuario", name="fk_evaluacion_usuario"), nullable=False)
    fecha_evaluacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False)
    observaciones: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    fecha_registro: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    trabajador: Mapped[Trabajador] = relationship("Trabajador", back_populates="evaluaciones")
    tipo_evaluacion: Mapped[TipoEvaluacion] = relationship("TipoEvaluacion", back_populates="evaluaciones")
    usuario_registro: Mapped[Usuario] = relationship("Usuario", back_populates="evaluaciones")
    detalle_imc: Mapped[EvaluacionIMC | None] = relationship("EvaluacionIMC", back_populates="evaluacion", uselist=False, passive_deletes="all")
    detalle_salto_vertical: Mapped[EvaluacionSaltoVertical | None] = relationship("EvaluacionSaltoVertical", back_populates="evaluacion", uselist=False, passive_deletes="all")
    notificaciones: Mapped[list[NotificacionCorreo]] = relationship("NotificacionCorreo", back_populates="evaluacion", passive_deletes="all")
