from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, PrimaryKeyConstraint, FetchedValue, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.dialects.mysql import DATE, DATETIME, ENUM, INTEGER, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import Sexo, TipoDocumento

if TYPE_CHECKING:
    from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
    from app.models.verificacion_correo import VerificacionCorreo
    from app.models.empresa import Empresa
    from app.models.evaluacion import Evaluacion


class Trabajador(Base):
    __tablename__ = "trabajador"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_trabajador"),
        CheckConstraint("(correo_verificado = 0 AND fecha_verificacion_correo IS NULL) OR (correo_verificado = 1 AND fecha_verificacion_correo IS NOT NULL)", name="ck_trabajador_correo_verificado"),
        UniqueConstraint("tipo_documento", "numero_documento", name="uq_trabajador_documento"),
        UniqueConstraint("correo", name="uq_trabajador_correo"),
        Index("idx_trabajador_empresa", "id_empresa"),
        Index("idx_trabajador_apellidos", "apellidos", "nombres"),
        {"mysql_engine": "InnoDB"},
    )

    id_trabajador: Mapped[int] = mapped_column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    id_empresa: Mapped[int] = mapped_column(INTEGER(unsigned=True), ForeignKey("empresa.id_empresa", name="fk_trabajador_empresa"), nullable=False)
    tipo_documento: Mapped[TipoDocumento] = mapped_column(ENUM(TipoDocumento, values_callable=lambda enum: [item.value for item in enum]), nullable=False, server_default=text("'DNI'"))
    numero_documento: Mapped[str] = mapped_column(VARCHAR(15), nullable=False)
    nombres: Mapped[str] = mapped_column(VARCHAR(80), nullable=False)
    apellidos: Mapped[str] = mapped_column(VARCHAR(80), nullable=False)
    fecha_nacimiento: Mapped[date] = mapped_column(DATE(), nullable=False)
    sexo: Mapped[Sexo] = mapped_column(ENUM(Sexo, values_callable=lambda enum: [item.value for item in enum]), nullable=False)
    correo: Mapped[str] = mapped_column(VARCHAR(120), nullable=False)
    correo_verificado: Mapped[int] = mapped_column(TINYINT(display_width=1), nullable=False, server_default=text("0"))
    fecha_verificacion_correo: Mapped[datetime | None] = mapped_column(DATETIME(), nullable=True)
    telefono: Mapped[str | None] = mapped_column(VARCHAR(20), nullable=True)
    cargo: Mapped[str | None] = mapped_column(VARCHAR(80), nullable=True)
    area: Mapped[str | None] = mapped_column(VARCHAR(80), nullable=True)
    activo: Mapped[int] = mapped_column(TINYINT(display_width=1), nullable=False, server_default=text("1"))
    fecha_creacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    fecha_actualizacion: Mapped[datetime] = mapped_column(DATETIME(), nullable=False, server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"), server_onupdate=FetchedValue())

    empresa: Mapped[Empresa] = relationship("Empresa", back_populates="trabajadores")
    evaluaciones: Mapped[list[Evaluacion]] = relationship("Evaluacion", back_populates="trabajador", passive_deletes="all")
    verificaciones_correo: Mapped[list[VerificacionCorreo]] = relationship("VerificacionCorreo", back_populates="trabajador", passive_deletes="all")
    autorizaciones_salto_vertical: Mapped[list[AutorizacionSaltoVertical]] = relationship("AutorizacionSaltoVertical", back_populates="trabajador", passive_deletes="all")
