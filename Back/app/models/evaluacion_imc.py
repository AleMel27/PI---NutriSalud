from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, CheckConstraint, ForeignKey
from sqlalchemy.dialects.mysql import BIGINT, DECIMAL, TINYINT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.clasificacion_imc import ClasificacionIMC
    from app.models.evaluacion import Evaluacion


class EvaluacionIMC(Base):
    __tablename__ = "evaluacion_imc"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_evaluacion_imc"),
        CheckConstraint("peso_kg BETWEEN 20 AND 300", name="ck_imc_peso"),
        CheckConstraint("talla_m BETWEEN 1.00 AND 2.50", name="ck_imc_talla"),
        {"mysql_engine": "InnoDB"},
    )

    id_evaluacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("evaluacion.id_evaluacion", name="fk_imc_evaluacion", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    peso_kg: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), nullable=False)
    talla_m: Mapped[Decimal] = mapped_column(DECIMAL(3, 2), nullable=False)
    imc: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), nullable=False)
    id_clasificacion: Mapped[int] = mapped_column(TINYINT(unsigned=True), ForeignKey("clasificacion_imc.id_clasificacion", name="fk_imc_clasificacion"), nullable=False)

    evaluacion: Mapped[Evaluacion] = relationship("Evaluacion", back_populates="detalle_imc")
    clasificacion: Mapped[ClasificacionIMC] = relationship("ClasificacionIMC", back_populates="evaluaciones_imc")
