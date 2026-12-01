"""Constantes de domínio e mapeamento de colunas esperadas no CSV de inspeção."""

SECOES_META_INI = {"Página de Título", "A - DG - Dados Gerais", "B - DD - Dados Turbina"}
SECOES_META_FIM = {"start", "lastUpdate", "completed", "score", "totalScore"}

# Status padronizados válidos no checklist (inclui 'Teste ok.')
STATUS_VALIDOS = {"Ação Imediata!", "Defeito Grave", "Defeito Ligeiro", "Verificado", "Teste ok.", "N/A"}

# Notas neutras conhecidas que não indicam defeito quando o status é 'Verificado'
NOTAS_NEUTRAS = {
    "",
    "apenas registro.",
    "apenas registro",
    "aapenas registro.",
    "placa de identificação.",
    "registro das coletas.",
    "registro de coleta das amostras.",
    "apenas registro das bobinas.",
    "sistema de refrigeração.",
}

COL_ID       = "Página de Título_ID/Nº Turbina"
COL_INSP     = "Página de Título_Realizado em"
COL_H_INI    = "A - DG - Dados Gerais_Parada e Energização da Turbina_Início da atividade e Parada da turbina"
COL_H_FIM    = "A - DG - Dados Gerais_Parada e Energização da Turbina_Fim da atividade e operação da turbina"
COL_DISP_INI = "A - DG - Dados Gerais_Parada e Energização da Turbina_Início: Turbina operacional/disponível ?"
COL_WARN_INI = "A - DG - Dados Gerais_Parada e Energização da Turbina_Início: Avisos / Warnings presentes ?"
COL_DISP_FIM = "A - DG - Dados Gerais_Parada e Energização da Turbina_Fim: Turbina operacional/disponível ?"
COL_WARN_FIM = "A - DG - Dados Gerais_Parada e Energização da Turbina_Fim: Avisos / Warnings presentes ?"
COL_MODELO   = "B - DD - Dados Turbina_DD.1 - Dados gerais_DD.1.1 - Modelo da turbina"
COL_POT      = "B - DD - Dados Turbina_DD.1 - Dados gerais_DD.1.2 - Potência Nominal [kW]"
COL_DIAM     = "B - DD - Dados Turbina_DD.1 - Dados gerais_DD.1.3 - Diâmetro Rotor [m]"
COL_ALTURA   = "B - DD - Dados Turbina_DD.1 - Dados gerais_DD.1.4 - Altura Cubo [m]"
COL_COMM     = "B - DD - Dados Turbina_DD.1 - Dados gerais_DD.1.5 - Data Comissionamento"
COL_HOP      = "B - DD - Dados Turbina_DD.2 - Estado atuais no momento da inspeção_DD.2.1 - Total Horas de Produção [h] (Out_GridOperationTime)"
COL_PROD     = "B - DD - Dados Turbina_DD.2 - Estado atuais no momento da inspeção_DD.2.2 - Total Produção Energia [kWh] (Out_TotalProduction)"
COL_CONS     = "B - DD - Dados Turbina_DD.2 - Estado atuais no momento da inspeção_DD.2.3 - Total Consumo de Energia [kWh] Out_TotalConsumption)"
