# Roteiro de demonstração (cerca de 6 minutos)

Antes de começar: `python manage.py carregar_demo` (zera a base) e `python manage.py runserver`.
Deixe duas janelas abertas: uma normal (admin) e uma anônima (investidor). Os mapas de fundo precisam de internet; o resto funciona offline.

| # | Perfil | Onde clicar | O que dizer |
|---|---|---|---|
| 1 | — | Tela de login → **Ana Ribeiro** | "Quatro perfis, cada um vê só o que lhe cabe. Tudo marcado como DEMONSTRAÇÃO é fictício." |
| 2 | Admin | **Painel** | "6 propriedades em 6 municípios de MT, R$ 430 mil captados, R$ 275 mil aplicados. Carbono estimado separado de créditos emitidos, que são zero, porque nada foi verificado ainda." Mostre o gráfico de etapas de certificação. |
| 3 | Admin | **Propriedades → Sítio Vereda Nova → aba Mapa** | "100 ha, 30 destinados à restauração. Polígono e zonas de uso do solo sobre imagem de satélite." Ligue e desligue as camadas. |
| 4 | Admin | Aba **Diagnóstico ambiental** | Degradação alta, histórico de fogo, recomendação de SAF com baru, pequi e jatobá. |
| 5 | Admin | Aba **Monitoramento** | Série de NDVI subindo, com a queda da seca. "NDVI não é carbono." Mostre o alerta de queda de NDVI e **Comparar outras datas**. |
| 6 | Admin | Aba **Carbono** | Os quatro quadros: só ESTIMADO tem valor. A estimativa é *parcial* porque o pequi não tem densidade cadastrada: o sistema não inventa coeficiente. Abra o **Relatório preliminar** (PDF). |
| 7 | Admin | **Projetos de restauração → Recuperação de Capões e Matas Ciliares do Pantanal** | Projeto buscando apoio. |
| 8 | Admin | (mesma página) | "Precisa de R$ 260 mil, captado R$ 0." Mostre o plano de aplicação. |
| 9 | — | Janela anônima → login **Carla Menezes** (investidor) | Painel do investidor: "Seu apoio". Menu reduzido, sem dados pessoais. |
| 10 | Investidor | **Oportunidades → Pantanal → Registrar aporte** | Valor R$ 80.000, finalidade "Aquisição de mudas", marque a confirmação. Destaque o aviso: registro de apoio, sem captação pública nem promessa de retorno. |
| 11 | Admin | Volte à janela do admin e atualize o **Painel** | Captado foi para R$ 510 mil, o gráfico de investimentos subiu e chegou uma notificação no sino. Em **Transparência financeira**, o aporte aparece rastreado. |
| 12 | Admin | **Certificação → Carbono Corredor Verde** | Etapa 3 de 11. Em "Para avançar", os requisitos pendentes em vermelho: checklist, contrato da Bom Jardim, consentimento, validadora. Clique em **Avançar etapa** e mostre o bloqueio. Abas **Checklist** e **Direitos**. "A plataforma não certifica: organiza a evidência para a validadora independente." |

## Extras, se houver tempo

- Login como **José (agricultor)**: ele vê só o próprio sítio, o apoio recebido e o seu carbono estimado. Pode registrar uma atividade.
- Login como **Marina (técnica)**: abre o alerta de queda do NDVI e registra o tratamento ("Vistoria agendada").
- **Integrações e dados**: o que é real, o que depende de credencial e o que é demonstrativo.
- **Relatórios PDF**: prestação de contas do Corredor Verde, com o selo de dados demonstrativos em todas as páginas.

## Perguntas prováveis

- *Os dados de satélite são reais?* O mapa de fundo é real. As leituras NDVI da base são demonstrativas e marcadas assim. A consulta
  ao Sentinel-2 está implementada e liga com a credencial do Copernicus.
- *Vocês emitem crédito?* Não. Só registramos emissões feitas no registro oficial, com o extrato anexado e depois de verificação aprovada.
- *E se a estimativa estiver errada?* Ela é preliminar, mostra a metodologia, as referências e a memória de cálculo, e nunca é vendida.
