from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, CheckConstraint, FetchedValue, UniqueConstraint, text
from sqlalchemy.dialects.mysql import CHAR, DATETIME, INTEGER, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.trabajador import Trabajador


class Empresa(Base):
    __tablename__ = "empresa"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_empresa"),
        UniqueConstraint("ruc", name="uq_empresa_ruc"),
        CheckConstraint("ruc REGEXP '^[0-9]{11}$'", name="ck_empresa_ruc"),
        {"mysql_engine": "InnoDB"},
    )

    id_empresa: Mapped[int] = mapped_column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    ruc: Mapped[str] = mapped_column(CHAR(11), nullable=False)
    razon_social: Mapped[str] = mapped_column(VARCHAR(150), nullable=False)
    nombre_contacto: Mapped[str | None] = mapped_column(VARCHAR(100), nullable=True)
    correo_contacto: Mapped[str | None] = mapped_column(VARCHAR(120), nullable=True)
    telefono: Mapped[str | None] = mapped_column(VARCHAR(20), nullable=True)
    direccion: Mapped[str | None] = mapped_column(VARCHAR(200), nullable=True)
    activo: Mapped[int] = mapped_column(TINYINT(display_width=1), nullable=False, server_default=text("1"))
    fecha_creacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    fecha_actualizacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"), server_onupdate=FetchedValue())

    trabajadores: Mapped[list[Trabajador]] = relationship("Trabajador", back_populates="empresa", passive_deletes="all")
