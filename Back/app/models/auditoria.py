from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import PrimaryKeyConstraint, ForeignKey, Index, text
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, INTEGER, JSON, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.usuario import Usuario


class Auditoria(Base):
    __tablename__ = "auditoria"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_auditoria"),
        Index("idx_auditoria_usuario_fecha", "id_usuario", "fecha"),
        Index("idx_auditoria_entidad", "entidad", "id_entidad"),
        {"mysql_engine": "InnoDB"},
    )

    id_auditoria: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    id_usuario: Mapped[int | None] = mapped_column(INTEGER(unsigned=True), ForeignKey("usuario.id_usuario", name="fk_auditoria_usuario", ondelete="SET NULL"), nullable=True)
    accion: Mapped[str] = mapped_column(VARCHAR(30), nullable=False)
    entidad: Mapped[str | None] = mapped_column(VARCHAR(50), nullable=True)
    id_entidad: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), nullable=True)
    detalle: Mapped[Any | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    direccion_ip: Mapped[str | None] = mapped_column(VARCHAR(45), nullable=True)
    fecha: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    usuario: Mapped[Usuario | None] = relationship("Usuario", back_populates="auditorias")
