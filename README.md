# Case Técnico — Análise e Engenharia de Dados: Inspeção Eletromecânica de Aerogeradores

> **Nota:** Este repositório apresenta um **case técnico** de Análise e Engenharia de Dados aplicado a dados reais de inspeção eletromecânica em uma frota de **9 aerogeradores**, cobrindo desde a auditoria exploratória em notebook até a persistência transacional em **PostgreSQL** com **Views analíticas para BI**.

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
```

---

## 2. Estrutura de Pastas e Arquivos

| Arquivo / Pasta | Função |
| :--- | :--- |
| [`01_analise_inspecao_aerogeradores.ipynb`](01_analise_inspecao_aerogeradores.ipynb) | Notebook estruturado passo a passo (Ingestão Bruta → Descoberta de Schema → Auditoria DQ → Normalização → Descoberta Textual e Visualizações). |
| [`etl_inspecao.py`](etl_inspecao.py) | Ponto de entrada CLI do ETL incremental (orquestra o pacote `etl/`). |
| `etl/` | Pacote modular do ETL (`config.py`, `utils.py`, `extract.py`, `transform.py`, `load.py`, `pipeline.py`). |
| [`db/models.py`](db/models.py) | Entidades ORM em **SQLAlchemy 2.0** (`Turbina`, `ControleIngestao`, `Inspecao`, `ItemInspecao`, `AlertaDQ`). |
| [`db/database.py`](db/database.py) | Classe `DatabaseManager` (conexão, criação de tabelas/views e persistência transacional). |
| [`docker-compose.yml`](docker-compose.yml) | Orquestração local do **PostgreSQL 16** (porta `5433`). |
| [`docs/BANCO_DE_DADOS.md`](docs/BANCO_DE_DADOS.md) | Documentação técnica do banco (Diagrama ER, Diagrama de Classes ORM e Views BI). |
| `entrada_csv/` | Pasta padrão monitorada pelo ETL e pelo notebook para entrada de arquivos CSV brutos. |
| `dados_tratados/` | Pasta única de saída para planilhas Excel tratadas (`.xlsx`) e controle local de ingestão (`controle_ingestao.json`). |

---

## 3. Como Executar

### 1) Subir o PostgreSQL
```bash
docker compose up -d
```

### 2) Rodar o ETL Incremental (até o Banco de Dados)
Coloque arquivos que seguem a estrutura padrão dos `.csv` já fornecidos na pasta `entrada_csv/` e execute:
```bash
# Carrega no PostgreSQL e gera Excel tratado em dados_tratados/ (padrão)
python etl_inspecao.py

# Ou carrega apenas no PostgreSQL
python etl_inspecao.py --destino postgres
```
- Arquivos já ingeridos (mesmo nome e hash **SHA-256**) são ignorados automaticamente.

### 3) Conectar sua Plataforma de BI ao PostgreSQL
- **Host:** `localhost` | **Porta:** `5433` | **Banco:** `eolica_inspecoes` | **Usuário:** `eolica_admin`
- Utilize diretamente as Views: `vw_resumo_inspecoes`, `vw_inspecao_detalhada`, `vw_itens_criticos`, `vw_pareto_secoes` e `vw_alertas_dq`.

---

## 4. Principais Resultados da Inspeção (9 Turbinas)
- **Itens efetivamente avaliados:** **1.685** *(com **710 não conformidades = 42,1%**)*.
- **Defeitos Graves encontrados:** **127** *(sendo 8 de ausência de balizamento aéreo com ressalva `"Verificar contrato"` em `NE.2.1`)*.
- **Ações Imediatas levantadas:** **44** *(concentradas em `T5 = 11` e `T3 = 8`; a `T3` encerrou a inspeção indisponível e com warnings ativos)*.
- **Concentração de criticidade (Pareto):** 5 seções concentram **77,8% (133/171)** dos itens críticos (`Q - HI`, `N - NI`, `H - SY`, `M - ST`, `L - GB`).
