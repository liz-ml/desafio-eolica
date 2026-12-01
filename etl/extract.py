"""Etapa EXTRACT: leitura do CSV bruto e validação de schema obrigatório."""

from pathlib import Path
import re
import pandas as pd

from etl.config import COL_HOP, COL_ID, COL_INSP, COL_MODELO, COL_POT, COL_PROD


def extract(csv_path: Path) -> pd.DataFrame:
    """Lê o CSV bruto preservando 'N/A' literal e valida colunas obrigatórias."""
    # encoding='utf-8-sig' remove eventual BOM UTF-8; dtype=str e keep_default_na=False
    # impedem que o pandas apague 'N/A' convertendo automaticamente para NaN
    df = pd.read_csv(csv_path, encoding="utf-8-sig", dtype=str, keep_default_na=False)

    # Limpa quebras de linha (\n) e espaços duplicados nos nomes das colunas;
    # também corrige o espaço extra antes de '_notes' (ex.: 'Motor Elétrico _notes')
    df.columns = [re.sub(r"\s+", " ", c).strip().replace(" _notes", "_notes") for c in df.columns]

    # Validação de schema: falha imediatamente se alguma coluna essencial do formulário faltar
    obrigatorias = [COL_ID, COL_INSP, COL_MODELO, COL_POT, COL_HOP, COL_PROD]
    faltantes = [c for c in obrigatorias if c not in df.columns]
    if faltantes:
        raise ValueError(f"Schema inválido em {csv_path.name}. Colunas ausentes: {faltantes}")

    # Ordena numericamente pelo ID da turbina (key=astype(int) evita '10' antes de '2')
    # e reset_index(drop=True) descarta o índice antigo bagunçado sem criar coluna 'index' extra
    return df.sort_values(COL_ID, key=lambda s: s.astype(int)).reset_index(drop=True)
