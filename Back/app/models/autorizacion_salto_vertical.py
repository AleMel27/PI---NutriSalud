from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, PrimaryKeyConstraint, text
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, ENUM, INTEGER, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import EstadoAutorizacionSaltoVertical

if TYPE_CHECKING:
    from app.models.trabajador import Trabajador
    from app.models.usuario import Usuario
    from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical


class AutorizacionSaltoVertical(Base):
    __tablename__ = "autorizacion_salto_vertical"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_autorizacion_salto"),
        CheckConstraint("CHAR_LENGTH(TRIM(observacion)) > 0", name="ck_autorizacion_observacion"),
        CheckConstraint("fecha_vencimiento IS NULL OR (estado = 'AUTORIZADO' AND fecha_vencimiento > fecha_decision)", name="ck_autorizacion_vencimiento"),
        Index("idx_autorizacion_trabajador_fecha", "id_trabajador", "fecha_decision", "id_autorizacion"),
        {"mysql_engine": "InnoDB"},
    )

    id_autorizacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    id_trabajador: Mapped[int] = mapped_column(INTEGER(unsigned=True), ForeignKey("trabajador.id_trabajador", name="fk_autorizacion_trabajador"), nullable=False)
    id_medico: Mapped[int] = mapped_column(INTEGER(unsigned=True), ForeignKey("usuario.id_usuario", name="fk_autorizacion_medico"), nullable=False)
    estado: Mapped[EstadoAutorizacionSaltoVertical] = mapped_column(ENUM(EstadoAutorizacionSaltoVertical, validate_strings=True, values_callable=lambda enum: [item.value for item in enum]), nullable=False)
    observacion: Mapped[str] = mapped_column(VARCHAR(500), nullable=False)
    fecha_decision: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    fecha_vencimiento: Mapped[datetime | None] = mapped_column(DATETIME(), nullable=True)

    trabajador: Mapped[Trabajador] = relationship("Trabajador", back_populates="autorizaciones_salto_vertical")
    medico: Mapped[Usuario] = relationship("Usuario", back_populates="autorizaciones_salto_vertical")
    evaluaciones_salto_vertical: Mapped[list[EvaluacionSaltoVertical]] = relationship("EvaluacionSaltoVertical", back_populates="autorizacion", passive_deletes="all")
