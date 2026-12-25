# Parábolas para Edificação

Projeto pessoal e aberto em português para estudar e memorizar as parábolas de Jesus nos Evangelhos — incluindo narrativas dos Sinóticos e figuras clássicas de João — com o objetivo de lembrá-las **no meio da conversa** para colaborar na edificação dos irmãos com graça e fidelidade bíblica.

## Como funciona

O projeto parte de uma **fonte única de verdade** (`content/parabolas/*.json`) e gera dois artefatos complementares (veja [ADR 0001](docs/adr/0001-fonte-unica-web-e-anki.md)):

1. **App Web estático** (raiz do repositório, pronto para GitHub Pages):
   - **Para uma Conversa**: busca rápida por dor, tema ou Área da Vida, levando direto à Âncora, ao Gancho com Graça e ao Cuidado Pastoral.
   - **Estudo da Trilha**: começa com *Buscando Revelação* (link para leitura completa em ARA no Bible.com + perguntas de meditação) antes de revelar *Compreendendo Mais*.
   - **Treino de Conversa**: prática ativa a partir de falas reais de irmãos, com revelação em etapas e fila embaralhada.
   - **Acompanhamento local**: estágio de prática (*Não estudada / Conhecendo / Praticando / Pronta para edificar*) e anotações pessoais salvas no navegador com exportar/importar backup em JSON.

2. **Deck Anki (`downloads/parabolas.apkg`)**:
   - Sub-baralho `Parábolas::01 - Trilha Inicial` com **48 cartões** (24 *Situação de Conversa*, 12 *Âncora — Kerigma & Didaké*, 12 *Cena e Capítulo*).
   - IDs determinísticos por nota: ao reimportar versões atualizadas do `.apkg`, seu histórico de revisões no Anki é preservado.
   - Tags por trilha (`trilha::`), tipo (`tipo::`), forma (`forma::`), área da vida (`area::`) e evangelho (`evangelho::`).

## Estrutura do repositório

- `content/parabolas/` — Fonte canônica em JSON (1 arquivo por parábola).
- `scripts/build.py` — Validação do schema + geração de `data/parabolas.json`, `data/parabolas.js` e `downloads/parabolas.apkg` (apenas biblioteca padrão do Python 3).
- `scripts/test_build.py` — Testes automatizados de conteúdo, conformidade ARA, integridade SQLite do `.apkg` e determinismo de IDs.
- `index.html`, `styles.css`, `app.js` — App Web estático (tema claro editorial com alternância para modo escuro).
- `data/` — Bundles gerados para o App Web.
- `downloads/parabolas.apkg` — Deck Anki pronto para importar.
- `GLOSSARY.md` — Vocabulário canônico do domínio.
- `docs/adr/` — Decisões arquiteturais registradas.

## Comandos úteis

Reconstruir dados do App Web e o deck Anki:

```bash
python scripts/build.py
```

Rodar os testes automatizados:

```bash
python -m unittest discover -s scripts -p "test_*.py" -v
```

## Publicação no GitHub Pages

Como o App Web já está pronto na raiz do repositório, basta ativar **Settings → Pages → Build and deployment → Deploy from a branch → `main` / `(root)`**.

## Nota sobre a tradução bíblica (ARA)

Os **Versículos-Âncora** são citações curtas da tradução **Almeida Revista e Atualizada (ARA)**, Sociedade Bíblica do Brasil (SBB). Para respeitar a política de uso da SBB e incentivar a leitura direta das Escrituras (*Buscando Revelação*), o repositório não reproduz passagens integrais da ARA — cada estudo inclui um **Enredo em 1 Minuto** próprio e link direto para leitura completa no Bible.com (veja [ADR 0002](docs/adr/0002-versiculos-ancora-ara-sem-texto-integral.md)).
