"""Orquestrador do pipeline ETL incremental por pasta (Excel e/ou PostgreSQL)."""

from datetime import datetime, timezone
from pathlib import Path

from etl.extract import extract
from etl.load import load_to_excel
from etl.transform import transform
from etl.utils import carregar_controle, salvar_controle, sha256_arquivo


def processar_pasta(
    pasta_entrada: Path,
    pasta_saida: Path,
    caminho_controle: Path,
    destino: str = "ambos",
    forcar: bool = False,
) -> None:
    """Varre pasta_entrada em busca de CSVs novos e executa o ETL para Excel e/ou PostgreSQL."""
    pasta_entrada.mkdir(parents=True, exist_ok=True)
    pasta_saida.mkdir(parents=True, exist_ok=True)

    usa_pg = destino in ("postgres", "ambos")
    usa_excel = destino in ("excel", "ambos")

    # Se o destino incluir PostgreSQL, inicializa tabelas e Views de BI antes do loop
    db = None
    if usa_pg:
        from db import DatabaseManager
        db = DatabaseManager()
        db.inicializar_banco()

    controle = carregar_controle(caminho_controle)

    csvs = sorted(pasta_entrada.glob("*.csv"))
    if not csvs:
        print(f"Nenhum arquivo .csv encontrado em: {pasta_entrada}")
        return

    processados_agora = 0
    for csv_path in csvs:
        # Calcula a impressão digital (SHA-256) para saber se o arquivo é novo ou foi alterado
        file_hash = sha256_arquivo(csv_path)

        # Idempotência: se o mesmo nome + SHA-256 já foi ingerido, pula sem duplicar dados
        if not forcar:
            if usa_pg and db is not None and db.arquivo_ja_processado(csv_path.name, file_hash):
                print(f"[SKIP - Postgres] Já ingerido anteriormente: {csv_path.name}")
                continue
            reg_anterior = controle["arquivos_processados"].get(csv_path.name)
            if not usa_pg and reg_anterior and reg_anterior.get("sha256") == file_hash:
                print(f"[SKIP - JSON] Já processado anteriormente: {csv_path.name}")
                continue

        print(f"[PROCESSANDO] Novo CSV detectado: {csv_path.name}")
        df_raw = extract(csv_path)
        tabelas = transform(df_raw, arquivo_origem=csv_path.name)

        out_xlsx = pasta_saida / f"{csv_path.stem}_tratado.xlsx"
        if usa_excel:
            load_to_excel(tabelas, out_xlsx)
            print(f"  -> Excel salvo em: {out_xlsx}")

        if usa_pg and db is not None:
            id_ing = db.salvar_campanha_completa(csv_path.name, file_hash, tabelas)
            print(f"  -> PostgreSQL carregado com sucesso (id_ingestao={id_ing})")

        # Atualiza o registro JSON local com o resumo da ingestão
        controle["arquivos_processados"][csv_path.name] = {
            "sha256": file_hash,
            "processado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "saida_excel": str(out_xlsx) if usa_excel else "",
            "turbinas": int(len(tabelas["Resumo_Turbinas"])),
            "itens_detalhados": int(len(tabelas["Inspecao_Detalhada"])),
            "alertas_dq": int(len(tabelas["Alertas_DQ_Revisao"])),
        }
        salvar_controle(caminho_controle, controle)
        processados_agora += 1

        for aba, df_aba in tabelas.items():
            print(f"     • {aba:20s}: {df_aba.shape[0]} linhas x {df_aba.shape[1]} colunas")

    print(f"\nResumo da execução ({destino}): {processados_agora} arquivo(s) novo(s) processado(s) de {len(csvs)} encontrado(s).")
