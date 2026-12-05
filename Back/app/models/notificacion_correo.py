from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, PrimaryKeyConstraint, ForeignKey, Index, text
from sqlalchemy.dialects.mysql import BIGINT, CHAR, DATETIME, ENUM, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import EstadoNotificacion, TipoErrorNotificacion, TipoNotificacion

if TYPE_CHECKING:
    from app.models.evaluacion import Evaluacion


class NotificacionCorreo(Base):
    __tablename__ = "notificacion_correo"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_notificacion"),
        CheckConstraint("(estado = 'ENVIADO' AND fecha_envio IS NOT NULL) OR (estado <> 'ENVIADO' AND fecha_envio IS NULL)", name="ck_notificacion_estado_fecha"),
        CheckConstraint("(estado = 'PROCESANDO' AND reserva_token IS NOT NULL AND fecha_ultimo_intento IS NOT NULL AND intentos > 0) OR (estado <> 'PROCESANDO' AND reserva_token IS NULL)", name="ck_notificacion_reserva"),
        CheckConstraint("tipo_error IS NULL OR estado = 'ERROR'", name="ck_notificacion_tipo_error"),
        Index("idx_notificacion_procesamiento", "estado", "fecha_ultimo_intento"),
        Index("idx_notificacion_evaluacion", "id_evaluacion"),
        {"mysql_engine": "InnoDB"},
    )

    id_notificacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    id_evaluacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("evaluacion.id_evaluacion", name="fk_notificacion_evaluacion", ondelete="CASCADE"), nullable=False)
    correo_destino: Mapped[str] = mapped_column(VARCHAR(120), nullable=False)
    asunto: Mapped[str] = mapped_column(VARCHAR(150), nullable=False)
    tipo: Mapped[TipoNotificacion] = mapped_column(ENUM(TipoNotificacion, validate_strings=True, values_callable=lambda enum: [item.value for item in enum]), nullable=False, server_default=text("'RESULTADO'"))
    estado: Mapped[EstadoNotificacion] = mapped_column(ENUM(EstadoNotificacion, values_callable=lambda enum: [item.value for item in enum]), nullable=False, server_default=text("'PENDIENTE'"))
    intentos: Mapped[int] = mapped_column(TINYINT(unsigned=True), nullable=False, server_default=text("0"))
    mensaje_error: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    fecha_creacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    fecha_envio: Mapped[datetime | None] = mapped_column(DATETIME(), nullable=True)

    fecha_ultimo_intento: Mapped[datetime | None] = mapped_column(DATETIME(), nullable=True)
    reserva_token: Mapped[str | None] = mapped_column(CHAR(32, charset="ascii", collation="ascii_bin"), nullable=True)
    tipo_error: Mapped[TipoErrorNotificacion | None] = mapped_column(ENUM(TipoErrorNotificacion, validate_strings=True, values_callable=lambda enum: [item.value for item in enum]), nullable=True)

    evaluacion: Mapped[Evaluacion] = relationship("Evaluacion", back_populates="notificaciones")
