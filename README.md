# MIDI Game Controller

Jogue Minecraft, Doom e outros jogos com uma controladora de DJ, ou com qualquer controladora MIDI. O programa lê os sinais MIDI e transforma em teclado e mouse.

Você escolhe um mapping salvo num menu. Se a sua controladora ainda não estiver lá, o programa aprende: você escolhe uma tecla e aperta o botão que quer usar pra ela. Não precisa programar.

| | Minecraft | Doom |
|---|---|---|
| **Pioneer XDJ-XZ** | ✅ | ✅ |
| **Pioneer XDJ-RX** | ✅ | ✅ |
| **Sua controladora** | [Adicione](#mapeie-a-sua-controladora) | [Adicione](#mapeie-a-sua-controladora) |

## Instalação

Você precisa do Python 3.8 ou mais novo.

```bash
git clone https://github.com/hPerezz/midi-game-controller
cd midi-game-controller
pip install -r requirements.txt
```

**macOS:** libere o seu terminal em Ajustes do Sistema → Privacidade e Segurança → Acessibilidade. Sem isso, o programa não consegue apertar teclas nem mexer o mouse.

## Como jogar

1. Conecte a controladora e feche programas de DJ, como o rekordbox.
2. Abra o programa, escolha um mapping com as setas e aperte Enter:

   ```bash
   python midi_game.py
   ```

   ```
    ❯ Minecraft  Pioneer XDJ-XZ  █████░░░░░░░░░░░  33%  ● conectada
      Doom       Pioneer XDJ-RX  ████████████████ 100%
   ```

   A barra mostra quantas ações do jogo já têm um controle. Os mappings da controladora conectada aparecem primeiro.
3. Escolha **Jogar** e vá pro jogo. Os controles acendem na tela quando você usa. Pra parar, aperte `Ctrl+C` no terminal.

Pra pular o menu, passe o nome do mapping:

```bash
python midi_game.py play pioneer-xdj-xz/minecraft
```

Pra conferir um mapping sem apertar nenhuma tecla, escolha **Testar sem enviar nada** no menu ou use `--dry-run`.

### Minecraft na XDJ-XZ

Aperte **LINK** e depois **LOAD 2** pra pôr o deck 2 em modo de controle. Carregar uma música no deck cancela esse modo.

| XDJ-XZ | Minecraft |
|---|---|
| Fader de volume pra cima / no zero | Andar pra frente / parar |
| Jog do deck 2, com a mão em cima | Olhar pros lados |
| CUE do deck 2 | Atacar / minerar |
| PLAY do deck 2 | Usar / colocar |
| CUE do mixer (fone) | Pular |

### Minecraft na XDJ-RX

| XDJ-RX | Minecraft |
|---|---|
| Slider de pitch | Andar pra frente / trás |
| Jog | Olhar pros lados |
| CUE | Atacar / minerar |
| PLAY | Pular |

## Mapeie a sua controladora

Conecte a controladora, abra `python midi_game.py` e escolha **Criar um mapping**. Escolha a porta MIDI e o jogo. Depois, pra cada coisa que quiser controlar:

1. Escolha uma ação da lista, como `Andar pra frente  w`. Ou escolha **Escrever uma tecla** e escreva a própria tecla: `w`, `espaço`, `shift`, `f5`, `clique esquerdo`, `mouse x`, `rolar pra cima`.
2. Use o controle que você quer pra ela: aperte o botão, mova o fader ou gire o jog. O programa reconhece sozinho, sem você dar nome a nada.

Na primeira vez que você usar um jog, o programa também pede pra girar devagar pra **direita**, pra aprender a direção.

A porcentagem sobe conforme você mapeia. Não precisa chegar a 100%. Escolha **Salvar** quando terminar, e o mapping aparece no menu.

- **Mudar depois:** escolha o mapping no menu e depois **Editar o mapping**.
- **Remover um controle ou escolher numa lista:** escolha a ação e aperte `Ctrl+C` quando o programa pedir pra mexer no controle.
- **O jogo não está na lista:** escolha **Outro jogo**, escreva o nome e adicione as teclas que precisar.

### Compartilhe

Abra um pull request com os seus arquivos novos em `controllers/`, `mappings/` e `games/`. Assim, quem tiver a mesma controladora também pode usar.

## Como é organizado

```
controllers/                 o que cada controladora envia
  pioneer-xdj-xz.json
games/                       as ações de cada jogo e as teclas delas
  minecraft.json
mappings/                    qual controle faz qual ação, e os ajustes
  pioneer-xdj-xz/
    minecraft.json
midigame/                    o programa
midi_game.py                 comece por aqui
```

Todos os `.json` são arquivos de texto que você pode editar. Os nomes dos campos são em inglês.

### Mudar os ajustes

Os ajustes ficam no mapping, por exemplo em `mappings/pioneer-xdj-xz/minecraft.json`:

```json
{"action": "look_x", "control": "deck2_jog", "sensitivity": 0.25}
```

Também dá pra usar uma tecla direto, sem uma ação do jogo: `{"key": "f5", "control": "deck2_cue"}`.

| Ajuste | Usado com | O que faz |
|---|---|---|
| `sensitivity` | Movimento do mouse | Maior é mais rápido, negativo inverte a direção |
| `above` / `below` | Fader | A ação fica ligada enquanto o fader (0 a 127) está acima / abaixo desse valor |
| `hysteresis` | Fader | Quanto o fader precisa voltar pra ação desligar. Evita que ela fique piscando |
| `turn` | Jog segurando uma tecla | `left` (esquerda) ou `right` (direita) |

### Adicionar um jogo

A opção **Outro jogo** do menu já basta pra jogar. Pra dar ao jogo uma lista de ações com nome, e uma porcentagem, crie um arquivo em `games/`, por exemplo `games/tetris.json`:

```json
{
  "name": "Tetris",
  "actions": {
    "left": {"label": "Mover pra esquerda", "key": "left"},
    "rotate": {"label": "Girar", "key": "up"}
  }
}
```

Depois rode `python midi_game.py new-mapping`. Cada ação faz uma destas coisas:

| Campo | Valores |
|---|---|
| `key` | Um caractere, como `"w"`, ou um [nome de tecla do pynput](https://pynput.readthedocs.io/en/latest/keyboard.html#pynput.keyboard.Key), como `"space"`, `"shift"` ou `"up"` |
| `mouse` | `"left"` (esquerdo), `"right"` (direito) ou `"middle"` (meio) |
| `mouse_move` | `"x"` ou `"y"` (precisa de um jog, fader ou knob) |
| `scroll` | `1` pra cima, `-1` pra baixo |

### Arquivos de controladora

O programa escreve esses arquivos pra você. Pra editar na mão:

| Campo | O que é |
|---|---|
| `ports` | Texto pra procurar no nome da porta MIDI |
| `setup` | Lembrete opcional, mostrado quando você começa a jogar |
| `type` | `button`, `fader` ou `jog` |
| `midi` | `note`, `cc` ou `pitch` |
| `channel` | 1 a 16, ou `null` pra qualquer um |
| `number` | Número da nota ou do CC |
| `encoding` | Só pra jog: `center64` (padrão) ou `twos_complement` |
| `inverted` | Só pra jog: `true` troca esquerda e direita |
| `fixed_step` | Só pra jog: `true` ignora a velocidade, e cada mensagem conta como um passo |

## Comandos

| Comando | O que faz |
|---|---|
| `python midi_game.py` | Abre o menu |
| `python midi_game.py play <mapping>` | Joga com um mapping salvo |
| `python midi_game.py edit <mapping>` | Muda um mapping salvo |
| `python midi_game.py list` | Mostra os mappings e quanto falta em cada um, as controladoras, os jogos e as portas conectadas |
| `python midi_game.py new-mapping` | Escolhe as teclas e o controle de cada uma |
| `python midi_game.py monitor` | Mostra tudo que a controladora envia |

## Problemas

- **Controladora não encontrada:** rode `python midi_game.py list` pra ver as portas conectadas. Se a sua tiver outro nome, use `play <mapping> --choose-port`.
- **Conectada, mas nada acontece:** rode `python midi_game.py monitor` e mexa em algo. Se nada aparecer, ponha a controladora em modo MIDI ou de controle e feche outros programas de DJ.
- **Os sinais aparecem, mas o jogo não reage:** clique na janela do jogo e confira a permissão de Acessibilidade no macOS.
- **A câmera está rápida ou lenta demais:** mude o `sensitivity` no mapping.

O programa foi usado no macOS. O código também tem suporte a Windows e Linux, mas ainda não foi testado neles.

## Desenvolvimento

```bash
python -m unittest
```
