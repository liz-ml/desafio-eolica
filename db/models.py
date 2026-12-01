"""
Modelos ORM (SQLAlchemy 2.0) para o banco PostgreSQL de Inspeções Eletromecânicas.

Entidades:
  - Turbina (dim_turbinas): cadastro único de cada aerogerador (PK id_turbina).
  - ControleIngestao (controle_ingestao): histórico de CSVs ingeridos (hash SHA-256).
  - Inspecao (fato_inspecoes): 1 campanha/visita por (id_turbina, data_inspecao).
  - ItemInspecao (fato_itens_inspecao): 1 item do checklist por inspeção.
  - AlertaDQ (fato_alertas_dq): alertas automáticos de Data Quality para revisão humana.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Turbina(Base):
    """Dimensão de ativos: cada aerogerador possui um ID único permanente."""

    __tablename__ = "dim_turbinas"

    id_turbina: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    codigo_turbina: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    modelo: Mapped[str] = mapped_column(String(120), nullable=False)
    potencia_nominal_kw: Mapped[Optional[int]] = mapped_column(Integer)
    diametro_rotor_m: Mapped[Optional[int]] = mapped_column(Integer)
    altura_cubo_m: Mapped[Optional[int]] = mapped_column(Integer)
    data_comissionamento: Mapped[Optional[date]] = mapped_column(Date)

    # Relacionamento 1:N -> uma turbina tem várias inspeções ao longo do tempo
    inspecoes: Mapped[list["Inspecao"]] = relationship(back_populates="turbina", cascade="all, delete-orphan")


class ControleIngestao(Base):
    """Controle de lote do ETL no banco: evita reprocessar o mesmo arquivo CSV."""

    __tablename__ = "controle_ingestao"
    __table_args__ = (
        UniqueConstraint("arquivo_origem", "sha256", name="uq_arquivo_sha256"),
    )

    id_ingestao: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    arquivo_origem: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    processado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    qtd_turbinas: Mapped[int] = mapped_column(Integer, nullable=False)
    qtd_itens: Mapped[int] = mapped_column(Integer, nullable=False)
    qtd_alertas_dq: Mapped[int] = mapped_column(Integer, nullable=False)

    inspecoes: Mapped[list["Inspecao"]] = relationship(back_populates="ingestao")
    alertas: Mapped[list["AlertaDQ"]] = relationship(back_populates="ingestao", cascade="all, delete-orphan")


class Inspecao(Base):
    """Fato de inspeções: chave natural única (id_turbina, data_inspecao) impede duplicidade."""

    __tablename__ = "fato_inspecoes"
    __table_args__ = (
        UniqueConstraint("id_turbina", "data_inspecao", name="uq_turbina_data_inspecao"),
    )

    id_inspecao: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_turbina: Mapped[int] = mapped_column(ForeignKey("dim_turbinas.id_turbina", ondelete="RESTRICT"), nullable=False)
    id_ingestao: Mapped[int] = mapped_column(ForeignKey("controle_ingestao.id_ingestao", ondelete="CASCADE"), nullable=False)
    data_inspecao: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hora_inicio: Mapped[Optional[str]] = mapped_column(String(10))
    hora_fim: Mapped[Optional[str]] = mapped_column(String(10))
    disp_inicio: Mapped[Optional[str]] = mapped_column(String(16))
    warnings_inicio: Mapped[Optional[str]] = mapped_column(String(16))
    disp_fim: Mapped[Optional[str]] = mapped_column(String(16))
    warnings_fim: Mapped[Optional[str]] = mapped_column(String(16))
    horas_operacao: Mapped[Optional[int]] = mapped_column(Integer)
    producao_energia: Mapped[Optional[int]] = mapped_column(Integer)
    consumo_energia: Mapped[Optional[float]] = mapped_column(Numeric(12, 2))

    turbina: Mapped["Turbina"] = relationship(back_populates="inspecoes")
    ingestao: Mapped["ControleIngestao"] = relationship(back_populates="inspecoes")
    itens: Mapped[list["ItemInspecao"]] = relationship(back_populates="inspecao", cascade="all, delete-orphan")


class ItemInspecao(Base):
    """Fato granular: 1 linha por item do checklist dentro de uma inspeção."""

    __tablename__ = "fato_itens_inspecao"
    __table_args__ = (
        Index("ix_itens_status_secao", "status", "secao_codigo"),
    )

    id_registro: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_inspecao: Mapped[int] = mapped_column(ForeignKey("fato_inspecoes.id_inspecao", ondelete="CASCADE"), nullable=False, index=True)
    id_turbina: Mapped[int] = mapped_column(ForeignKey("dim_turbinas.id_turbina", ondelete="RESTRICT"), nullable=False, index=True)
    data_inspecao: Mapped[date] = mapped_column(Date, nullable=False)
    secao_codigo: Mapped[str] = mapped_column(String(16), nullable=False)
    secao: Mapped[str] = mapped_column(String(120), nullable=False)
    subsecao: Mapped[str] = mapped_column(String(160), nullable=False)
    item: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    eh_critico: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    nota: Mapped[str] = mapped_column(Text, nullable=False, default="")

    inspecao: Mapped["Inspecao"] = relationship(back_populates="itens")


class AlertaDQ(Base):
    """Alertas automáticos de Data Quality gerados pelo ETL para fila de revisão humana."""

    __tablename__ = "fato_alertas_dq"

    id_alerta: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_ingestao: Mapped[int] = mapped_column(ForeignKey("controle_ingestao.id_ingestao", ondelete="CASCADE"), nullable=False, index=True)
    regra_dq: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    escopo: Mapped[str] = mapped_column(String(32), nullable=False)
    coluna_ou_item: Mapped[str] = mapped_column(Text, nullable=False)
    detalhe_para_revisao_humana: Mapped[str] = mapped_column(Text, nullable=False)
    revisado_por_humano: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    observacao_revisao: Mapped[Optional[str]] = mapped_column(Text)

    ingestao: Mapped["ControleIngestao"] = relationship(back_populates="alertas")
