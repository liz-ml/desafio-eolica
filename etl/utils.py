"""Funções auxiliares de hash e controle de ingestão incremental."""

from pathlib import Path
import hashlib
import json


def sha256_arquivo(caminho: Path) -> str:
    """Calcula hash SHA-256 do arquivo para detectar se é novo ou foi alterado."""
    h = hashlib.sha256()  # Cria o objeto calculador de hash vazio na memória

    # Abre em modo binário ('rb') para ler os bytes exatos sem alterar quebras de linha/encoding
    with open(caminho, "rb") as f:
        # Lê o arquivo em blocos de 64 KB (65536 bytes) até f.read() retornar b"" (fim do arquivo)
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)  # Alimenta o calculador de hash incrementalmente com cada bloco

    return h.hexdigest()  # Retorna a "impressão digital" em 64 caracteres hexadecimais


def carregar_controle(caminho_controle: Path) -> dict:
    """Lê o arquivo JSON de controle de arquivos já processados."""
    if caminho_controle.exists():
        # Lê o texto UTF-8 do disco e converte de JSON (string) para dict Python
        return json.loads(caminho_controle.read_text(encoding="utf-8"))
    # Na primeira execução (arquivo ainda não existe), retorna estrutura inicial vazia
    return {"arquivos_processados": {}}


def salvar_controle(caminho_controle: Path, controle: dict) -> None:
    """Persiste o arquivo JSON de controle no disco."""
    # Garante que a pasta pai exista antes de gravar (parents=True cria pastas intermediárias)
    caminho_controle.parent.mkdir(parents=True, exist_ok=True)
    # Converte o dict para string JSON legível (indent=2, acentos preservados) e grava no arquivo
    caminho_controle.write_text(json.dumps(controle, indent=2, ensure_ascii=False), encoding="utf-8")
