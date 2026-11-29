# Metodologia de estimativa de carbono (RP-ALOM-01)

Metodologia **interna e preliminar**. Serve para planejar e acompanhar, não para certificar. O resultado tem sempre a natureza **ESTIMADO**.
Os coeficientes ficam no cadastro da metodologia (tela **Carbono → Metodologia**), e cada estimativa guarda a memória de cálculo árvore por árvore.

## Cálculo

1. Biomassa acima do solo por árvore (kg): `AGB = 0,0673 × (ρ × D² × H)^0,976`
   (Chave et al., 2014, equação pantropical; ρ = densidade da madeira em g/cm³, D = DAP em cm, H = altura em m).
2. Biomassa por hectare = soma das árvores vivas ÷ 1000 ÷ área amostrada.
3. Estoque (tCO₂e) = biomassa (t/ha) × área representada × 0,47 × 44/12.
   0,47 é a fração de carbono padrão do IPCC (2006, vol. 4, tabela 4.3); 44/12 é a razão das massas molares de CO₂ e C.
4. Remoção estimada = estoque atual − estoque do inventário anterior da mesma propriedade.

## Quando a estimativa é parcial ou indisponível

- Espécie sem densidade da madeira cadastrada: a árvore fica fora do cálculo e a estimativa vira **PARCIAL** (o pequi da base de demonstração está nesse caso).
- Nenhuma árvore com dados completos, ou área amostrada vazia: **INDISPONÍVEL**.
- Sem inventário anterior: a remoção é **indisponível**. Não se presume linha de base zero.

## Limitações (CONFERIR com especialista)

- Só biomassa acima do solo: raízes, solo, serapilheira e madeira morta ficam fora.
- A equação pantropical foi ajustada principalmente com árvores de floresta; a aplicação a mudas jovens e a espécies de Cerrado e Pantanal precisa ser avaliada.
- As densidades da madeira da base de demonstração são **valores demonstrativos**, a conferir no Global Wood Density Database.
- Não há cálculo de incerteza, de vazamento nem de risco de não permanência.
- A certificação usará a metodologia oficial do padrão escolhido, definida com a entidade validadora.

## Referências

- Chave, J. et al. (2014). Improved allometric models to estimate the aboveground biomass of tropical trees. *Global Change Biology*, 20(10), 3177–3190.
- IPCC (2006). *2006 IPCC Guidelines for National Greenhouse Gas Inventories*, vol. 4, cap. 4.
- Zanne, A. E. et al. (2009). Global Wood Density Database. Dryad.
