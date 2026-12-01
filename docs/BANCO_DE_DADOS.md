# Documentação Técnica do Banco de Dados (PostgreSQL + SQLAlchemy 2.0)

Banco relacional **`eolica_inspecoes`** projetado para armazenar histórico multi-campanha de inspeções eletromecânicas em aerogeradores, garantindo **integridade referencial**, **idempotência na ingestão de CSVs** e **Views SQL prontas para plataformas de BI**.

---

## 1. Diagrama Entidade-Relacionamento (DER)

```mermaid
erDiagram
    dim_turbinas ||--o{ fato_inspecoes : "possui"
    controle_ingestao ||--o{ fato_inspecoes : "origina"
    controle_ingestao ||--o{ fato_alertas_dq : "gera"
    fato_inspecoes ||--o{ fato_itens_inspecao : "contem"
    dim_turbinas ||--o{ fato_itens_inspecao : "referencia"

    dim_turbinas {
        int id_turbina PK
        varchar codigo_turbina UK
        varchar modelo
        int potencia_nominal_kw
        int diametro_rotor_m
        int altura_cubo_m
        date data_comissionamento
    }

    controle_ingestao {
        int id_ingestao PK
        varchar arquivo_origem
        varchar sha256
        timestamptz processado_em
        int qtd_turbinas
        int qtd_itens
        int qtd_alertas_dq
    }

    fato_inspecoes {
        int id_inspecao PK
        int id_turbina FK
        int id_ingestao FK
        date data_inspecao
        varchar hora_inicio
        varchar hora_fim
        varchar disp_inicio
        varchar warnings_inicio
        varchar disp_fim
        varchar warnings_fim
        int horas_operacao
        int producao_energia
        numeric consumo_energia
    }

    fato_itens_inspecao {
        int id_registro PK
        int id_inspecao FK
        int id_turbina FK
        date data_inspecao
        varchar secao_codigo
        varchar secao
        varchar subsecao
        text item
        varchar status
        boolean eh_critico
        text nota
    }

    fato_alertas_dq {
        int id_alerta PK
        int id_ingestao FK
        varchar regra_dq
        varchar escopo
        text coluna_ou_item
        text detalhe_para_revisao_humana
        boolean revisado_por_humano
        text observacao_revisao
    }
```

### Regras de Integridade Chave
1. **`dim_turbinas.id_turbina` (PK explícita):** cada aerogerador possui um ID permanente e único (`1..9`, `10..12`, etc.).
2. **`fato_inspecoes` (`UNIQUE(id_turbina, data_inspecao)`):** impede que a mesma turbina tenha duas inspeções duplicadas na mesma data; em campanhas futuras (nova data), o PostgreSQL gera automaticamente um novo `id_inspecao`.
3. **`controle_ingestao` (`UNIQUE(arquivo_origem, sha256)`):** garante que o ETL reconheça CSVs já processados sem depender apenas de arquivos JSON locais.

---

## 2. Diagrama de Classes (SQLAlchemy ORM + Camada de Serviço)

```mermaid
classDiagram
    class Turbina {
        +int id_turbina
        +str codigo_turbina
        +str modelo
        +int potencia_nominal_kw
        +int diametro_rotor_m
        +int altura_cubo_m
        +date data_comissionamento
        +list~Inspecao~ inspecoes
    }

    class ControleIngestao {
        +int id_ingestao
        +str arquivo_origem
        +str sha256
        +datetime processado_em
        +int qtd_turbinas
        +int qtd_itens
        +int qtd_alertas_dq
        +list~Inspecao~ inspecoes
        +list~AlertaDQ~ alertas
    }

    class Inspecao {
        +int id_inspecao
        +int id_turbina
        +int id_ingestao
        +date data_inspecao
        +str disp_inicio
        +str disp_fim
        +str warnings_fim
        +int horas_operacao
        +int producao_energia
        +float consumo_energia
        +Turbina turbina
        +list~ItemInspecao~ itens
    }

    class ItemInspecao {
        +int id_registro
        +int id_inspecao
        +int id_turbina
        +date data_inspecao
        +str secao_codigo
        +str secao
        +str subsecao
        +str item
        +str status
        +bool eh_critico
        +str nota
    }

    class AlertaDQ {
        +int id_alerta
        +int id_ingestao
        +str regra_dq
        +str escopo
        +str coluna_ou_item
        +str detalhe_para_revisao_humana
        +bool revisado_por_humano
        +str observacao_revisao
    }

    class DatabaseManager {
        +Engine engine
        +inicializar_banco() void
        +arquivo_ja_processado(arquivo_origem, sha256) bool
        +salvar_campanha_completa(arquivo_origem, sha256, tabelas) int
    }

    Turbina "1" --> "0..*" Inspecao : inspecoes
    ControleIngestao "1" --> "0..*" Inspecao : inspecoes
    ControleIngestao "1" --> "0..*" AlertaDQ : alertas
    Inspecao "1" --> "0..*" ItemInspecao : itens
    DatabaseManager ..> Turbina : upsert
    DatabaseManager ..> ControleIngestao : registra lote
    DatabaseManager ..> Inspecao : insere campanha
    DatabaseManager ..> ItemInspecao : bulk insert
    DatabaseManager ..> AlertaDQ : registra alertas
```

---

## 3. Views SQL Prontas para BI

Para facilitar a construção de dashboards sem precisar montar `JOINs` manuais na sua plataforma de BI, `DatabaseManager.inicializar_banco()` cria automaticamente 5 Views:

| View | Equivalente no Excel | Uso no BI |
| :--- | :--- | :--- |
| **`vw_resumo_inspecoes`** | `Resumo_Turbinas` | KPIs por turbina e campanha (disponibilidade, horas, produção e contagens por status). |
| **`vw_inspecao_detalhada`** | `Inspecao_Detalhada` | Tabela completa para filtros dinâmicos, matrizes e *drill-down*. |
| **`vw_itens_criticos`** | `Itens_Criticos` | Lista direta de todas as `Ação Imediata!` e `Defeito Grave` com contexto do ativo. |
| **`vw_pareto_secoes`** | *(Agregado)* | Gráfico de Pareto pronto por seção (`Q - HI`, `N - NI`, `H - SY`, etc.). |
| **`vw_alertas_dq`** | `Alertas_DQ_Revisao` | Fila de revisão humana de qualidade de dados com campo `revisado_por_humano`. |
