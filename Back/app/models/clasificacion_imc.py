from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.mysql import DECIMAL, TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.evaluacion_imc import EvaluacionIMC


class ClasificacionIMC(Base):
    __tablename__ = "clasificacion_imc"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_clasificacion_imc"),
        UniqueConstraint("nombre", name="uq_clasificacion_imc_nombre"),
        CheckConstraint("imc_minimo < imc_maximo", name="ck_clasificacion_imc_rango"),
        {"mysql_engine": "InnoDB"},
    )

    id_clasificacion: Mapped[int] = mapped_column(TINYINT(unsigned=True), primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(VARCHAR(40), nullable=False)
    imc_minimo: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), nullable=False)
    imc_maximo: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), nullable=False)
    orden: Mapped[int] = mapped_column(TINYINT(unsigned=True), nullable=False)

    evaluaciones_imc: Mapped[list[EvaluacionIMC]] = relationship("EvaluacionIMC", back_populates="clasificacion", passive_deletes="all")
