from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.mysql import TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.evaluacion import Evaluacion


class TipoEvaluacion(Base):
    __tablename__ = "tipo_evaluacion"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_tipo_evaluacion"),
        UniqueConstraint("codigo", name="uq_tipo_evaluacion_codigo"),
        {"mysql_engine": "InnoDB"},
    )

    id_tipo_evaluacion: Mapped[int] = mapped_column(TINYINT(unsigned=True), primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(VARCHAR(20), nullable=False)
    nombre: Mapped[str] = mapped_column(VARCHAR(60), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(VARCHAR(150), nullable=True)

    evaluaciones: Mapped[list[Evaluacion]] = relationship("Evaluacion", back_populates="tipo_evaluacion", passive_deletes="all")
