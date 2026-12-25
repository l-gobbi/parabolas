# Fonte única de dados para App Web e Deck Anki

O projeto precisa tanto de consulta rápida e estudo estruturado no celular/desktop quanto de repetição espaçada diária (SRS) para fixar memória de longo prazo. Decidimos manter uma única base estruturada de **Parábolas** no repositório que gera tanto o App Web estático quanto um deck `.apkg` do Anki com IDs estáveis por nota, deixando toda a repetição espaçada a cargo do Anki.

## Opções consideradas

- **Motor próprio de SRS no App Web (descartada)**: exigiria duplicar algoritmo de agendamento, fila de revisões e sincronização entre dispositivos num projeto sem backend, competindo com o Anki que o usuário já usa.
- **Manter baralho Anki separado manualmente (descartada)**: causaria divergência rápida entre o conteúdo estudado no App Web e os cartões revisados no Anki.

## Consequências

- O App Web deliberadamente não implementa agendamento de revisões espaçadas, concentrando-se em consulta por situação, estudo (*Buscando Revelação*) e treino livre de conversas.
- Toda alteração em uma parábola requer regenerar o `.apkg` com IDs determinísticos para preservar o histórico de revisões ao reimportar no Anki.
