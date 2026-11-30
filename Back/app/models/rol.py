from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import PrimaryKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.mysql import TINYINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.usuario import Usuario


class Rol(Base):
    __tablename__ = "rol"
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_rol"),
        UniqueConstraint("nombre", name="uq_rol_nombre"),
        {"mysql_engine": "InnoDB"},
    )

    id_rol: Mapped[int] = mapped_column(TINYINT(unsigned=True), primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(VARCHAR(30), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(VARCHAR(150), nullable=True)

    usuarios: Mapped[list[Usuario]] = relationship("Usuario", back_populates="rol", passive_deletes="all")
