"""Etapa TRANSFORM: limpeza, normalização (wide -> long) e regras de Data Quality."""

from datetime import datetime, timezone
import re
import pandas as pd

from etl.config import (
    COL_ALTURA, COL_COMM, COL_CONS, COL_DIAM, COL_DISP_FIM, COL_DISP_INI,
    COL_H_FIM, COL_H_INI, COL_HOP, COL_ID, COL_INSP, COL_MODELO, COL_POT,
    COL_PROD, COL_WARN_FIM, COL_WARN_INI, NOTAS_NEUTRAS, SECOES_META_FIM,
    SECOES_META_INI, STATUS_VALIDOS,
)


def _normalizar_itens(df_clean: pd.DataFrame, cols_tecnicas: list[str], arquivo_origem: str) -> pd.DataFrame:
    """Converte o checklist técnico de formato wide (centenas de colunas) para long (1 linha por turbina x item)."""
    linhas = []

    # Aqui 'c' é o NOME (cabeçalho) de cada coluna técnica principal
    for c in cols_tecnicas:
        c_note = c + "_notes"
        # Checa se a coluna de notas correspondente ainda existe em df_clean
        # (se estava 100% vazia, foi removida no passo anterior e tem_note será False)
        tem_note = c_note in df_clean.columns

        # Quebra o nome hierárquico da coluna pelo '_' para extrair Seção, Subseção e Item
        partes = c.split("_")
        secao = partes[0].strip()
        secao_cod = secao.split(" - ")[1].strip() if " - " in secao else secao
        subsecao = partes[1].strip() if len(partes) > 1 else ""
        item = " - ".join(p.strip() for p in partes[2:]) if len(partes) > 2 else c

        # Corrige o prefixo trocado descoberto na auditoria (NI.1.3 estava dentro da seção Q - HI)
        item = item.replace("NI.1.3 - Escotilha de acesso às pás", "HI.1.3 - Escotilha de acesso às pás")

        # Percorre cada linha (turbina) descartando o índice ('_') e pegando o conteúdo em 'row'
        for _, row in df_clean.iterrows():
            raw_val = row[c].strip()
            nota_bruta = row[c_note].strip() if tem_note else ""
            # Limpa espaços extras em cada linha da nota, preservando \n entre itens da lista
            nota_limpa = "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in nota_bruta.splitlines() if ln.strip())

            if raw_val == "" and nota_limpa == "":
                continue  # Ignora células completamente vazias (slots Outros não utilizados)

            # Padroniza o domínio da coluna 'status' para o BI/Banco:
            #   - Se estiver em STATUS_VALIDOS (incluindo 'Teste ok.'), usa direto;
            #   - Se for texto livre (Ping Test ou status desconhecido), padroniza 'status' e move o texto original para 'nota'
            if raw_val in STATUS_VALIDOS:
                status_final = raw_val
            else:
                status_final = "Texto Livre (Ping Test)" if "Ping Test" in item else "Outro Status (Revisar)"
                nota_limpa = f"{raw_val}\n{nota_limpa}".strip() if nota_limpa else raw_val

            linhas.append({
                "id_turbina": int(row[COL_ID]),
                "turbina": f"T{row[COL_ID]}",
                "data_inspecao": row[COL_INSP][:10],
                "secao_codigo": secao_cod,
                "secao": secao,
                "subsecao": subsecao,
                "item": item,
                "status": status_final,
                "nota": nota_limpa,
                "arquivo_origem": arquivo_origem,
            })

    return pd.DataFrame(linhas)


def _gerar_alertas_dq(
    df_clean: pd.DataFrame,
    cols_tecnicas: list[str],
    df_turbinas: pd.DataFrame,
    df_inspecao: pd.DataFrame,
    arquivo_origem: str,
) -> pd.DataFrame:
    """Aplica regras objetivas de Data Quality (DQ01–DQ06) para fila de revisão humana."""
    ts_exec = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    alertas = []

    def add_alerta(regra: str, escopo: str, alvo: str, detalhe: str) -> None:
        alertas.append({
            "executado_em": ts_exec,
            "arquivo_origem": arquivo_origem,
            "regra_dq": regra,
            "escopo": escopo,
            "coluna_ou_item": alvo,
            "detalhe_para_revisao_humana": detalhe,
        })

    # DQ01: Coluna traz '- N/A' no cabeçalho, mas possui pelo menos 1 valor real diferente de '' e 'N/A'
    for c in cols_tecnicas:
        if "N/A" in c and (~df_clean[c].str.strip().isin(["", "N/A"])).any():
            add_alerta("DQ01_CABECALHO_NA_PREENCHIDO", "Frota", c.split("_")[-1], "Coluna traz '- N/A' no título, mas possui inspeções preenchidas.")

    # DQ02: Suspeita de erro de unidade [kWh] vs [MWh] quando a potência média é < 100 em turbina >= 1.000 kW
    for _, linha in df_turbinas.iterrows():
        if pd.notna(linha["producao_energia"]) and pd.notna(linha["horas_operacao"]) and linha["horas_operacao"] > 0:
            p_media = linha["producao_energia"] / linha["horas_operacao"]
            if linha["potencia_nominal_kw"] >= 1000 and p_media < 100:
                add_alerta(
                    "DQ02_UNIDADE_PRODUCAO_SUSPEITA", linha["turbina"], COL_PROD,
                    f"Produção={linha['producao_energia']:.0f} em {linha['horas_operacao']:.0f}h -> média={p_media:.2f} (provável MWh apesar do rótulo [kWh])."
                )

    # DQ03: Status marcado como 'Verificado', mas a nota não está na lista de notas neutras (possível defeito escondido)
    for _, linha in df_inspecao[df_inspecao["status"] == "Verificado"].iterrows():
        nt_low = re.sub(r"\s+", " ", linha["nota"]).strip().lower()
        if nt_low not in NOTAS_NEUTRAS and not ("apenas registro" in nt_low and "defeito" not in nt_low):
            add_alerta("DQ03_VERIFICADO_COM_NOTA_NAO_NEUTRA", linha["turbina"], linha["item"], f"Nota: {linha['nota']!r}")

    # DQ04: Nota menciona 'contrato' (exige validação contratual, como luzes de balizamento NE.2.1)
    for _, linha in df_inspecao[df_inspecao["nota"].str.lower().str.contains("contrato", na=False)].iterrows():
        add_alerta("DQ04_RESSALVA_CONTRATUAL", linha["turbina"], linha["item"], f"Status={linha['status']!r} | Nota={linha['nota']!r}")

    # DQ05: Apareceu um status fora da lista padrão (o texto original foi salvo em 'nota' e !r mostra com aspas)
    for _, linha in df_inspecao[df_inspecao["status"] == "Outro Status (Revisar)"].iterrows():
        add_alerta("DQ05_STATUS_DESCONHECIDO", linha["turbina"], linha["item"], f"Valor encontrado: {linha['nota']!r}")

    # DQ06: Defeito registrado sem nenhuma observação em _notes (seja por omissão ou porque a _notes vazia foi descartada)
    mask_def_sem_nota = df_inspecao["status"].isin(["Ação Imediata!", "Defeito Grave", "Defeito Ligeiro"]) & (df_inspecao["nota"].str.strip() == "")
    for _, linha in df_inspecao[mask_def_sem_nota].iterrows():
        add_alerta("DQ06_DEFEITO_SEM_NOTA", linha["turbina"], linha["item"], f"Status={linha['status']!r} sem descrição na coluna _notes.")

    return pd.DataFrame(alertas)


def transform(df_raw: pd.DataFrame, arquivo_origem: str) -> dict[str, pd.DataFrame]:
    """Executa limpeza, normalização e retorna um dict com as 4 tabelas tratadas."""
    # Remove apenas colunas 100% vazias que sejam campos opcionais de comentário ou _notes
    cols_vazias = df_raw.columns[(df_raw.apply(lambda s: s.str.strip()) == "").all()]
    cols_descartar = [
        c for c in cols_vazias
        if c.endswith("_notes") or any(k in c for k in ["Comentário Geral", "Outros comentários", "Outros dados relevantes"])
    ]
    df_clean = df_raw.drop(columns=cols_descartar)

    # Seleciona apenas os nomes das colunas principais técnicas (exclui metadados iniciais/finais e _notes)
    secoes = pd.Series(df_clean.columns).str.split("_").str[0].str.strip()
    cols_tecnicas = [
        c for c, s in zip(df_clean.columns, secoes)
        if (s not in SECOES_META_INI) and (s not in SECOES_META_FIM) and not c.endswith("_notes")
    ]

    # Constrói a tabela detalhada em formato long (1 linha por turbina x item)
    df_inspecao = _normalizar_itens(df_clean, cols_tecnicas, arquivo_origem)

    # Filtra apenas Ação Imediata! e Defeito Grave; como 'A...' < 'D...', ordena direto por 'status'
    df_criticos = (
        df_inspecao[df_inspecao["status"].isin(["Ação Imediata!", "Defeito Grave"])]
        .sort_values(["status", "id_turbina", "data_inspecao", "secao_codigo"])
        .reset_index(drop=True)
    )

    # Tabela cruzada (turbina x status) garantindo todas as colunas de status mesmo se alguma tiver 0 ocorrências
    cols_status_resumo = ["Ação Imediata!", "Defeito Grave", "Defeito Ligeiro", "Verificado", "Teste ok.", "Texto Livre (Ping Test)", "N/A"]
    ct_status = pd.crosstab(df_inspecao["id_turbina"], df_inspecao["status"]).reindex(columns=cols_status_resumo, fill_value=0)

    # Monta tabela resumo por turbina (converte '---' em consumo para NaN via errors='coerce')
    df_turbinas = pd.DataFrame({
        "id_turbina": df_clean[COL_ID].astype(int),
        "turbina": "T" + df_clean[COL_ID],
        "data_inspecao": df_clean[COL_INSP].str.slice(0, 10),
        "hora_inicio": df_clean[COL_H_INI] if COL_H_INI in df_clean else "",
        "hora_fim": df_clean[COL_H_FIM] if COL_H_FIM in df_clean else "",
        "disp_inicio": df_clean[COL_DISP_INI] if COL_DISP_INI in df_clean else "",
        "warnings_inicio": df_clean[COL_WARN_INI] if COL_WARN_INI in df_clean else "",
        "disp_fim": df_clean[COL_DISP_FIM] if COL_DISP_FIM in df_clean else "",
        "warnings_fim": df_clean[COL_WARN_FIM] if COL_WARN_FIM in df_clean else "",
        "modelo": df_clean[COL_MODELO],
        "potencia_nominal_kw": pd.to_numeric(df_clean[COL_POT], errors="coerce"),
        "diametro_rotor_m": pd.to_numeric(df_clean[COL_DIAM], errors="coerce") if COL_DIAM in df_clean else pd.NA,
        "altura_cubo_m": pd.to_numeric(df_clean[COL_ALTURA], errors="coerce") if COL_ALTURA in df_clean else pd.NA,
        "data_comissionamento": df_clean[COL_COMM].str.slice(0, 10) if COL_COMM in df_clean else "",
        "horas_operacao": pd.to_numeric(df_clean[COL_HOP], errors="coerce"),
        "producao_energia": pd.to_numeric(df_clean[COL_PROD], errors="coerce"),
        "consumo_energia": pd.to_numeric(df_clean[COL_CONS], errors="coerce") if COL_CONS in df_clean else pd.NA,
        "acao_imediata": df_clean[COL_ID].astype(int).map(ct_status["Ação Imediata!"]),
        "defeito_grave": df_clean[COL_ID].astype(int).map(ct_status["Defeito Grave"]),
        "defeito_ligeiro": df_clean[COL_ID].astype(int).map(ct_status["Defeito Ligeiro"]),
        "verificado": df_clean[COL_ID].astype(int).map(ct_status["Verificado"]),
        "teste_ok": df_clean[COL_ID].astype(int).map(ct_status["Teste ok."]),
        "ping_test_texto": df_clean[COL_ID].astype(int).map(ct_status["Texto Livre (Ping Test)"]),
        "nao_aplicavel": df_clean[COL_ID].astype(int).map(ct_status["N/A"]),
        "arquivo_origem": arquivo_origem,
    })
    df_turbinas["total_criticos"] = df_turbinas["acao_imediata"] + df_turbinas["defeito_grave"]
    df_turbinas["total_defeitos"] = df_turbinas["total_criticos"] + df_turbinas["defeito_ligeiro"]

    df_dq = _gerar_alertas_dq(df_clean, cols_tecnicas, df_turbinas, df_inspecao, arquivo_origem)

    return {
        "Resumo_Turbinas": df_turbinas,
        "Inspecao_Detalhada": df_inspecao,
        "Itens_Criticos": df_criticos,
        "Alertas_DQ_Revisao": df_dq,
    }
