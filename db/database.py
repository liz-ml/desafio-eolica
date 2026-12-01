"""
Gerenciador de Banco de Dados (DatabaseManager) para PostgreSQL usando SQLAlchemy 2.0.

Responsabilidades:
  - Criar tabelas (Base.metadata.create_all) e Views SQL prontas para BI.
  - Verificar idempotência (arquivo_ja_processado por SHA-256).
  - Persistir uma campanha inteira em uma única transação atômica (commit/rollback).
"""

from datetime import date
from typing import Optional
import os

from dotenv import load_dotenv
import pandas as pd
from sqlalchemy import create_engine, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from db.models import AlertaDQ, Base, ControleIngestao, Inspecao, ItemInspecao, Turbina


VIEWS_BI_SQL = [
    # 1) Equivalente à aba Resumo_Turbinas do Excel, porém consolidando todas as campanhas do histórico
    """
    CREATE OR REPLACE VIEW vw_resumo_inspecoes AS
    SELECT
        fi.id_inspecao,
        dt.id_turbina,
        dt.codigo_turbina AS turbina,
        dt.modelo,
        dt.potencia_nominal_kw,
        dt.diametro_rotor_m,
        dt.altura_cubo_m,
        dt.data_comissionamento,
        fi.data_inspecao,
        fi.hora_inicio,
        fi.hora_fim,
        fi.disp_inicio,
        fi.warnings_inicio,
        fi.disp_fim,
        fi.warnings_fim,
        fi.horas_operacao,
        fi.producao_energia,
        fi.consumo_energia,
        ci.arquivo_origem,
        COUNT(*) FILTER (WHERE it.status = 'Ação Imediata!') AS acao_imediata,
        COUNT(*) FILTER (WHERE it.status = 'Defeito Grave') AS defeito_grave,
        COUNT(*) FILTER (WHERE it.status = 'Defeito Ligeiro') AS defeito_ligeiro,
        COUNT(*) FILTER (WHERE it.status = 'Verificado') AS verificado,
        COUNT(*) FILTER (WHERE it.status = 'Teste ok.') AS teste_ok,
        COUNT(*) FILTER (WHERE it.status = 'Texto Livre (Ping Test)') AS ping_test_texto,
        COUNT(*) FILTER (WHERE it.status = 'N/A') AS nao_aplicavel,
        COUNT(*) FILTER (WHERE it.eh_critico) AS total_criticos,
        COUNT(*) FILTER (WHERE it.status IN ('Ação Imediata!', 'Defeito Grave', 'Defeito Ligeiro')) AS total_defeitos
    FROM fato_inspecoes fi
    JOIN dim_turbinas dt ON dt.id_turbina = fi.id_turbina
    JOIN controle_ingestao ci ON ci.id_ingestao = fi.id_ingestao
    LEFT JOIN fato_itens_inspecao it ON it.id_inspecao = fi.id_inspecao
    GROUP BY
        fi.id_inspecao, dt.id_turbina, dt.codigo_turbina, dt.modelo,
        dt.potencia_nominal_kw, dt.diametro_rotor_m, dt.altura_cubo_m, dt.data_comissionamento,
        fi.data_inspecao, fi.hora_inicio, fi.hora_fim, fi.disp_inicio, fi.warnings_inicio,
        fi.disp_fim, fi.warnings_fim, fi.horas_operacao, fi.producao_energia,
        fi.consumo_energia, ci.arquivo_origem;
    """,
    # 2) Equivalente à aba Inspecao_Detalhada com contexto completo de turbina e campanha
    """
    CREATE OR REPLACE VIEW vw_inspecao_detalhada AS
    SELECT
        it.id_registro,
        it.id_inspecao,
        dt.id_turbina,
        dt.codigo_turbina AS turbina,
        dt.modelo,
        it.data_inspecao,
        fi.disp_fim,
        it.secao_codigo,
        it.secao,
        it.subsecao,
        it.item,
        it.status,
        it.eh_critico,
        it.nota,
        ci.arquivo_origem
    FROM fato_itens_inspecao it
    JOIN fato_inspecoes fi ON fi.id_inspecao = it.id_inspecao
    JOIN dim_turbinas dt ON dt.id_turbina = it.id_turbina
    JOIN controle_ingestao ci ON ci.id_ingestao = fi.id_ingestao;
    """,
    # 3) Equivalente à aba Itens_Criticos (Ação Imediata! + Defeito Grave)
    """
    CREATE OR REPLACE VIEW vw_itens_criticos AS
    SELECT *
    FROM vw_inspecao_detalhada
    WHERE eh_critico = TRUE;
    """,
    # 4) Agregação pronta por seção para gráfico de Pareto no BI
    """
    CREATE OR REPLACE VIEW vw_pareto_secoes AS
    SELECT
        secao_codigo,
        secao,
        COUNT(*) FILTER (WHERE status = 'Ação Imediata!') AS acao_imediata,
        COUNT(*) FILTER (WHERE status = 'Defeito Grave') AS defeito_grave,
        COUNT(*) FILTER (WHERE eh_critico) AS total_criticos,
        COUNT(*) FILTER (WHERE status = 'Defeito Ligeiro') AS defeito_ligeiro
    FROM fato_itens_inspecao
    GROUP BY secao_codigo, secao;
    """,
    # 5) Top 12 itens mais críticos com nome curto (sem instruções longas entre parênteses) para gráfico limpo no BI
    """
    CREATE OR REPLACE VIEW vw_top_itens_criticos AS
    SELECT
        secao_codigo || ' | ' || TRIM(SPLIT_PART(item, '(', 1)) AS item_curto,
        COUNT(*) FILTER (WHERE status = 'Ação Imediata!') AS acao_imediata,
        COUNT(*) FILTER (WHERE status = 'Defeito Grave') AS defeito_grave,
        COUNT(*) AS total_criticos
    FROM fato_itens_inspecao
    WHERE eh_critico = TRUE
    GROUP BY secao_codigo, TRIM(SPLIT_PART(item, '(', 1))
    ORDER BY total_criticos DESC, acao_imediata DESC
    LIMIT 12;
    """,
    # 6) Fila de revisão humana de Data Quality (equivalente à aba Alertas_DQ_Revisao)
    """
    CREATE OR REPLACE VIEW vw_alertas_dq AS
    SELECT
        al.id_alerta,
        ci.arquivo_origem,
        ci.processado_em,
        al.regra_dq,
        al.escopo,
        al.coluna_ou_item,
        al.detalhe_para_revisao_humana,
        al.revisado_por_humano,
        al.observacao_revisao
    FROM fato_alertas_dq al
    JOIN controle_ingestao ci ON ci.id_ingestao = al.id_ingestao;
    """,
]

# funções para converter dados

def _parse_date(val: object) -> Optional[date]:
    if val is None or pd.isna(val) or str(val).strip() == "":
        return None
    return date.fromisoformat(str(val).strip()[:10])


def _to_int(val: object) -> Optional[int]:
    if val is None or pd.isna(val) or str(val).strip() == "":
        return None
    return int(float(val))


def _to_float(val: object) -> Optional[float]:
    if val is None or pd.isna(val) or str(val).strip() == "":
        return None
    return float(val)


class DatabaseManager:
    """Encapsula conexão, criação de schema/views e carga transacional no PostgreSQL."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        load_dotenv()
        url = database_url or os.getenv("DATABASE_URL")
        if not url:
            raise ValueError("DATABASE_URL não configurada no ambiente ou arquivo .env.")
        self.engine = create_engine(url, echo=False, future=True) #cria o engine do SQLAlchemy, gerenciador do pool de conexões com o PostgreSQL

    def inicializar_banco(self) -> None: #cria as tabelas do db/models.py
        """Cria tabelas ORM e (re)cria as Views SQL para consumo em BI."""
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as conn: #abre uma conexão com transação automática; se sair do bloco sem erros, faz COMMIT, se der erro ROLLBACK
            for ddl in VIEWS_BI_SQL: #percorre a lista com os 5 scripts SQL das Views
                conn.execute(text(ddl)) #text(ddl) avisa o SQLAlchemy que aquela string é um comando SQL literal.

    def arquivo_ja_processado(self, arquivo_origem: str, sha256: str) -> bool:
        """Consulta controle_ingestao para saber se este CSV (mesmo nome e hash) já foi carregado."""
        with Session(self.engine) as session: #abre uma sessão temporária usando o self.engine e garante que ela será fechada quando terminar o bloco
            stmt = select(ControleIngestao.id_ingestao).where( #monta a consulta SQL usando as classes python
                ControleIngestao.arquivo_origem == arquivo_origem,
                ControleIngestao.sha256 == sha256,
            )
            return session.execute(stmt).first() is not None #envia o SQL para o postgres, pega a primeira linha encontrada (ou None) e transforma em boolean(se encontrou True)

    def salvar_campanha_completa(
        self,
        arquivo_origem: str,
        sha256: str,
        tabelas: dict[str, pd.DataFrame],
    ) -> int:
        """Grava uma campanha completa em 1 transação atômica (rollback automático se houver erro)."""
        df_turbinas = tabelas["Resumo_Turbinas"]
        df_itens = tabelas["Inspecao_Detalhada"]
        df_dq = tabelas["Alertas_DQ_Revisao"]

        with Session(self.engine) as session:
            # 1) Registra o lote em controle_ingestao
            ingestao = ControleIngestao(
                arquivo_origem=arquivo_origem,
                sha256=sha256,
                qtd_turbinas=int(len(df_turbinas)),
                qtd_itens=int(len(df_itens)),
                qtd_alertas_dq=int(len(df_dq)),
            )
            session.add(ingestao)
            session.flush()  # Obtém id_ingestao antes do commit

            # 2) Upsert em dim_turbinas (insere turbina nova ou atualiza metadados cadastrais)
            for _, r in df_turbinas.iterrows():
                stmt_t = pg_insert(Turbina).values(
                    id_turbina=int(r["id_turbina"]),
                    codigo_turbina=str(r["turbina"]),
                    modelo=str(r["modelo"]),
                    potencia_nominal_kw=_to_int(r["potencia_nominal_kw"]),
                    diametro_rotor_m=_to_int(r["diametro_rotor_m"]),
                    altura_cubo_m=_to_int(r["altura_cubo_m"]),
                    data_comissionamento=_parse_date(r["data_comissionamento"]),
                ).on_conflict_do_update(
                    index_elements=["id_turbina"],
                    set_={
                        "modelo": str(r["modelo"]),
                        "potencia_nominal_kw": _to_int(r["potencia_nominal_kw"]),
                        "diametro_rotor_m": _to_int(r["diametro_rotor_m"]),
                        "altura_cubo_m": _to_int(r["altura_cubo_m"]),
                    },
                )
                session.execute(stmt_t)

            # 3) Insere cada inspeção em fato_inspecoes e guarda mapa (id_turbina, data_inspecao) -> id_inspecao
            mapa_inspecao: dict[tuple[int, date], int] = {}
            for _, r in df_turbinas.iterrows():
                tid = int(r["id_turbina"])
                dt_i = _parse_date(r["data_inspecao"])
                assert dt_i is not None
                insp = Inspecao(
                    id_turbina=tid,
                    id_ingestao=ingestao.id_ingestao,
                    data_inspecao=dt_i,
                    hora_inicio=str(r["hora_inicio"]),
                    hora_fim=str(r["hora_fim"]),
                    disp_inicio=str(r["disp_inicio"]),
                    warnings_inicio=str(r["warnings_inicio"]),
                    disp_fim=str(r["disp_fim"]),
                    warnings_fim=str(r["warnings_fim"]),
                    horas_operacao=_to_int(r["horas_operacao"]),
                    producao_energia=_to_int(r["producao_energia"]),
                    consumo_energia=_to_float(r["consumo_energia"]),
                )
                session.add(insp)
                session.flush()
                mapa_inspecao[(tid, dt_i)] = insp.id_inspecao

            # 4) Insere em lote todos os itens avaliados em fato_itens_inspecao
            objetos_itens = []
            for _, r in df_itens.iterrows():
                tid = int(r["id_turbina"])
                dt_i = _parse_date(r["data_inspecao"])
                assert dt_i is not None
                st = str(r["status"])
                objetos_itens.append(
                    ItemInspecao(
                        id_inspecao=mapa_inspecao[(tid, dt_i)],
                        id_turbina=tid,
                        data_inspecao=dt_i,
                        secao_codigo=str(r["secao_codigo"]),
                        secao=str(r["secao"]),
                        subsecao=str(r["subsecao"]),
                        item=str(r["item"]),
                        status=st,
                        eh_critico=(st in ("Ação Imediata!", "Defeito Grave")),
                        nota=str(r["nota"]),
                    )
                )
            session.add_all(objetos_itens)

            # 5) Insere alertas de Data Quality em fato_alertas_dq
            if len(df_dq) > 0:
                objetos_dq = [
                    AlertaDQ(
                        id_ingestao=ingestao.id_ingestao,
                        regra_dq=str(r["regra_dq"]),
                        escopo=str(r["escopo"]),
                        coluna_ou_item=str(r["coluna_ou_item"]),
                        detalhe_para_revisao_humana=str(r["detalhe_para_revisao_humana"]),
                    )
                    for _, r in df_dq.iterrows()
                ]
                session.add_all(objetos_dq)

            session.commit()
            return ingestao.id_ingestao
