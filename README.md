# SBO Studio

Aplicativo desktop de **gravação de tela e transmissão** para Windows, com visual escuro inspirado no OBS Studio, **Chroma Key (Tela Verde)** e **manipulação interativa das fontes com o mouse direto no preview**.

Stack: Python 3.11+, PySide6, mss, pywin32, OpenCV + NumPy, sounddevice, PyAudioWPatch e FFmpeg.

## Executar

```bash
pip install -r requirements.txt
# coloque o ffmpeg.exe ao lado de main.py (ou deixe no PATH)
python main.py
```

Ou baixe o `SBO-Studio.exe` na aba **Releases** (o FFmpeg já vem embutido).

## Fontes

Botão `+` no painel **Fontes**:

- **Captura de monitor** – escolhe o monitor.
- **Captura de janela** – captura uma janela específica de outro app (PrintWindow), mesmo coberta por outras.
- **Dispositivo de captura de vídeo** – webcam.

- **Imagem** – PNG/JPG/BMP/WEBP (PNG com transparência é respeitado).
- **Cor sólida** – preenche a tela com uma cor (fundos).
- **Texto** – qualquer fonte instalada, cor, fundo, alinhamento, várias linhas.

Cada fonte tem os botões de olho (visibilidade) e cadeado (trava posição e tamanho no preview).

### Captura de janela

Por padrão captura **somente o conteúdo** da janela: sem barra de título/ícone e sem a moldura preta
que o Windows 10/11 adiciona. Em *Propriedades* dá para desligar isso, cortar bordas pretas
automaticamente ou usar a cópia da tela como plano B. Se ainda sobrar faixa preta por a janela ter
proporção diferente da tela, use **Editar → Ajustar tela ao tamanho da fonte**. A ordem na lista é a ordem das camadas (topo = frente); use ↑ ↓.

## Controles no preview

| Ação | Como |
|---|---|
| Selecionar | Clique na fonte (preview ou lista). Aparece a borda vermelha com 8 alças |
| Mover | Arraste dentro da caixa selecionada |
| Redimensionar | Arraste uma das 8 alças. Cantos mantêm a proporção; **Shift** estica livremente. Lados esticam livremente |
| Ajuste fino | Setas do teclado = 1 px (com Shift = 10 px) |
| Ajustar à tela | `Ctrl+F` (botão direito → Transformar) |
| Centralizar na tela | `Ctrl+D` (botão direito → Transformar) |
| Travar | Cadeado na lista de Fontes: bloqueia mover e redimensionar |
| Ímã e guias | Ao mover, a fonte gruda nas bordas/centro da tela e de outras fontes (**Ctrl** desliga) |
| Duplicar / remover | `Ctrl+Shift+D` / `Delete` |

## Filtros

Além do Chroma Key: **Corte e espelhamento** (esquerda/topo/direita/baixo, espelhar H/V) e
**Cor e opacidade** (brilho, contraste, saturação, opacidade).

## Atalhos

`F9` gravar · `F10` transmitir · `F12` capturar tela (PNG em `Vídeos/Capturas`) ·
`Ctrl+F` ajustar à tela · `Ctrl+D` centralizar.

## Chroma Key (Tela Verde)

1. Selecione a fonte (ex.: *Captura de janela*) e clique em **Filtros** (ou botão direito → Filtros).
2. Marque **Chroma Key (Tela Verde)**.
3. Escolha o **Tipo de cor chave**: Verde, Azul, Magenta ou Personalizado (seletor de cor ou **Conta-gotas**, que mostra o frame atual da fonte para você clicar na cor do fundo).
4. Ajuste em tempo real:
   - **Similaridade**: tolerância da faixa de cor removida.
   - **Suavidade**: suaviza as bordas do recorte.
   - **Redução de derramamento de cor**: tira o reflexo da cor-chave nas bordas.

O fundo removido fica 100% transparente e revela as camadas de baixo (por exemplo, a *Captura de monitor*), no preview e também na gravação e na transmissão.

Dica: coloque a *Captura de janela* **acima** da *Captura de monitor* na lista de Fontes.

## Gravar e transmitir

- **Iniciar gravação** salva em `Vídeos` (pasta configurável) em `.mp4` ou `.mkv`.
- **Iniciar transmissão** pede URL RTMP e chave de transmissão.
- **Configurações**: resolução base/saída, FPS, codificador (x264, NVENC, QuickSync, AMF), bitrates, pasta, microfone e áudio do desktop.
- **Modo estúdio**: dois previews (Preview editável e Programa); a cena só vai ao ar ao clicar em **Transição** (Corte ou Esmaecer).

Logs do FFmpeg: `~/.sbo_studio/ffmpeg_rec.log` e `ffmpeg_live.log`.

## Build

O workflow `.github/workflows/build-windows.yml` roda a cada push na `main` (ou manualmente), embute o `ffmpeg.exe`, gera `SBO-Studio.exe` com PyInstaller (`--noconsole --onefile`), publica o artefato e anexa em uma Release.

## Enviar para o GitHub pelo Termux

Veja [docs/TERMUX-GITHUB.md](docs/TERMUX-GITHUB.md).
