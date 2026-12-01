"""
Ponto de entrada (CLI) do ETL Incremental de Inspeção Eletromecânica.

Os módulos reais ficam organizados por responsabilidade dentro do pacote `etl/`:
  - etl/config.py    : constantes de domínio e nomes de colunas
  - etl/utils.py     : hash SHA-256 e leitura/escrita do JSON de controle
  - etl/extract.py   : leitura e validação de schema do CSV
  - etl/transform.py : limpeza, normalização wide -> long e regras DQ01–DQ06
  - etl/load.py      : exportação formatada para Excel (.xlsx)
  - etl/pipeline.py  : orquestração incremental por pasta (Excel e/ou PostgreSQL)

Uso:
    .venv/bin/python etl_inspecao.py
    .venv/bin/python etl_inspecao.py --destino postgres
"""

import argparse
from pathlib import Path

from etl import processar_pasta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ETL Incremental por Pasta — Inspeção Eletromecânica")
    parser.add_argument("--pasta-entrada", type=Path, default=Path("entrada_csv"), help="Pasta monitorada para novos CSVs")
    parser.add_argument("--pasta-saida", type=Path, default=Path("dados_tratados/processados"), help="Pasta de saída dos Excels tratados")
    parser.add_argument("--controle", type=Path, default=Path("dados_tratados/controle_ingestao.json"), help="Arquivo JSON de controle local")
    parser.add_argument("--destino", choices=["postgres", "excel", "ambos"], default="ambos", help="Destino da carga do ETL")
    parser.add_argument("--forcar", action="store_true", help="Reprocessa todos os CSVs da pasta mesmo os já registrados")
    args = parser.parse_args()

    processar_pasta(args.pasta_entrada, args.pasta_saida, args.controle, destino=args.destino, forcar=args.forcar)
