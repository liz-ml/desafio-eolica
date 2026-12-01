# Análise e Engenharia de Dados — Inspeção Eletromecânica de Aerogeradores

Pipeline completo desenvolvido a partir do Desafio Técnico (Processo Seletivo 2027/1 — 8.2 Renewables Brasil), evoluindo de uma análise exploratória em notebook para uma arquitetura de dados com **ETL incremental**, **PostgreSQL**, **Views para BI** e base preparada para um **Agente RAG**.

---

## 1. Arquitetura do Projeto

```mermaid
flowchart LR
    CSV["CSVs de Inspeção<br/>(entrada_csv/*.csv)"] --> ETL["ETL Incremental<br/>(etl_inspecao.py)"]
    ETL -->|"SHA-256 novo?"| CTRL[("controle_ingestao<br/>(PostgreSQL)")]
    ETL -->|"Carga Transacional<br/>(SQLAlchemy 2.0)"| PG[("PostgreSQL 16<br/>dim_turbinas + fatos")]
    ETL -->|"Exportação opcional<br/>(--destino ambos)"| XLSX["Excel Tratado (.xlsx)<br/>dados_tratados/"]
    PG --> VIEWS["5 Views Analíticas<br/>(vw_resumo_inspecoes, vw_itens_criticos...)"]
    VIEWS --> BI["Plataforma de BI<br/>(Conexão PostgreSQL :5433)"]
    PG -.->|"Próximo Passo"| RAG["Agente RAG Especializado<br/>(SQL + Manuais Técnicos)"]
```

---

## 2. Estrutura de Pastas e Arquivos

| Arquivo / Pasta | Função |
| :--- | :--- |
| [01_analise_inspecao_aerogeradores.ipynb](file:///home/liz/Downloads/55261123-00-BR-PS_APRESENTACAO_DESAFIO_V01/01_analise_inspecao_aerogeradores.ipynb) | Notebook exploratório passo a passo (Descoberta → Padrão → Auditoria → Tratamento → Gráficos). |
| [etl_inspecao.py](file:///home/liz/Downloads/55261123-00-BR-PS_APRESENTACAO_DESAFIO_V01/etl_inspecao.py) | Ponto de entrada CLI do ETL incremental (chama o pacote `etl/`). |
| `etl/` | Pacote modular do ETL (`config.py`, `utils.py`, `extract.py`, `transform.py`, `load.py`, `pipeline.py`). |
| [db/models.py](file:///home/liz/Downloads/55261123-00-BR-PS_APRESENTACAO_DESAFIO_V01/db/models.py) | Entidades ORM em **SQLAlchemy 2.0** (`Turbina`, `ControleIngestao`, `Inspecao`, `ItemInspecao`, `AlertaDQ`). |
| [db/database.py](file:///home/liz/Downloads/55261123-00-BR-PS_APRESENTACAO_DESAFIO_V01/db/database.py) | Classe `DatabaseManager` (conexão, criação de tabelas/views e persistência transacional). |
| [docker-compose.yml](file:///home/liz/Downloads/55261123-00-BR-PS_APRESENTACAO_DESAFIO_V01/docker-compose.yml) | Orquestração local do **PostgreSQL 16** (porta `5433`). |
| [docs/BANCO_DE_DADOS.md](file:///home/liz/Downloads/55261123-00-BR-PS_APRESENTACAO_DESAFIO_V01/docs/BANCO_DE_DADOS.md) | Documentação técnica do banco (Diagrama ER, Diagrama de Classes ORM e Views BI). |
| `entrada_csv/` | Pasta monitorada pelo ETL para entrada de novos arquivos CSV. |
| `dados_tratados/` | Saídas Excel tratadas e controle local de ingestão. |
| `graficos/` | Gráficos PNG gerados pelo notebook para o relatório. |

---

## 3. Como Executar

### Subir o PostgreSQL
```bash
docker compose up -d
```

### Conectar sua Plataforma de BI ao PostgreSQL
- **Host:** `localhost` | **Porta:** `5433` | **Banco:** `eolica_inspecoes` | **Usuário:** `eolica_admin`
- Utilize diretamente as Views `vw_resumo_inspecoes`, `vw_inspecao_detalhada`, `vw_itens_criticos`, `vw_pareto_secoes` e `vw_alertas_dq`.

### Rodar o ETL Incremental
Coloque qualquer novo arquivo `.csv` na pasta `entrada_csv/` e execute:
```bash
# Carrega no PostgreSQL e gera Excel tratado (padrão)
.venv/bin/python etl_inspecao.py

# Ou carrega apenas no PostgreSQL
.venv/bin/python etl_inspecao.py --destino postgres
```
- Arquivos já ingeridos (mesmo nome e hash **SHA-256**) são ignorados automaticamente (`[SKIP]`).

---

## 4. Principais Resultados da Inspeção Oficial (9 Turbinas)
- **Defeitos Graves encontrados:** **127** *(sendo 8 de ausência de balizamento aéreo com ressalva `"Verificar contrato"` em `NE.2.1`)*.
- **Ações Imediatas levantadas:** **44** *(concentradas em `T5 = 11` e `T3 = 8`; a `T3` encerrou a inspeção indisponível e com warnings ativos)*.
- **Concentração de criticidade (Pareto):** 5 seções concentram **77,8%** dos 171 itens críticos (`Q - HI`, `N - NI`, `H - SY`, `M - ST`, `L - GB`).
