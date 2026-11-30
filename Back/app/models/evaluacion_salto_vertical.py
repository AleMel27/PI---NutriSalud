from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, CheckConstraint, ForeignKey
from sqlalchemy.dialects.mysql import BIGINT, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
    from app.models.evaluacion import Evaluacion


class EvaluacionSaltoVertical(Base):
    __tablename__ = "evaluacion_salto_vertical"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_evaluacion_salto"),
        CheckConstraint("peso_kg BETWEEN 20 AND 300", name="ck_salto_peso"),
        CheckConstraint("alcance_salto_cm > alcance_pie_cm", name="ck_salto_alcances"),
        CheckConstraint("alcance_salto_cm - alcance_pie_cm <= 150", name="ck_salto_altura"),
        {"mysql_engine": "InnoDB"},
    )

    id_evaluacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("evaluacion.id_evaluacion", name="fk_salto_evaluacion", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    id_autorizacion: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("autorizacion_salto_vertical.id_autorizacion", name="fk_salto_autorizacion"), nullable=False)
    peso_kg: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), nullable=False)
    alcance_pie_cm: Mapped[Decimal] = mapped_column(DECIMAL(5, 1), nullable=False)
    alcance_salto_cm: Mapped[Decimal] = mapped_column(DECIMAL(5, 1), nullable=False)
    altura_salto_cm: Mapped[Decimal] = mapped_column(DECIMAL(5, 1), nullable=False)
    potencia_pico_w: Mapped[Decimal] = mapped_column(DECIMAL(8, 2), nullable=False)

    evaluacion: Mapped[Evaluacion] = relationship("Evaluacion", back_populates="detalle_salto_vertical")
    autorizacion: Mapped[AutorizacionSaltoVertical] = relationship("AutorizacionSaltoVertical", back_populates="evaluaciones_salto_vertical")
