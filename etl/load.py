"""Etapa LOAD: exportação formatada das tabelas tratadas para Excel (.xlsx)."""

from pathlib import Path
import pandas as pd
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter


def load_to_excel(tabelas: dict[str, pd.DataFrame], out_xlsx: Path) -> None:
    """Grava as tabelas tratadas em um único arquivo Excel formatado."""
    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(out_xlsx, engine="openpyxl") as writer:
        for nome_aba, df_aba in tabelas.items():
            df_aba.to_excel(writer, sheet_name=nome_aba, index=False)
            ws = writer.sheets[nome_aba]
            ws.freeze_panes = "A2"               # Congela a linha de cabeçalho ao rolar
            ws.auto_filter.ref = ws.dimensions   # Habilita filtro nativo em todas as colunas
            for cell in ws[1]:
                cell.font = Font(bold=True)
            # Ativa quebra de linha (wrap_text) nas células para exibir notas multi-linha de forma legível
            for row_cells in ws.iter_rows(min_row=2):
                for cell in row_cells:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
            # Ajusta largura automática de cada coluna (limitada entre 10 e 55 caracteres)
            for ci, col_name in enumerate(df_aba.columns, 1):
                max_len = max(
                    len(str(col_name)),
                    int(
                        df_aba[col_name]
                        .astype("object")
                        .fillna("")
                        .astype(str)
                        .map(lambda t: max((len(x) for x in t.splitlines()), default=0))
                        .max()
                    ) if len(df_aba) else 0,
                )
                ws.column_dimensions[get_column_letter(ci)].width = max(10, min(55, max_len + 3))
