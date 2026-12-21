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
- **Captura de janela** – captura uma janela específica de outro app (PrintWindow), mesmo coberta por outras. Agora captura apenas a **área de cliente** (sem barra de título nem bordas da janela).
- **Dispositivo de captura de vídeo** – webcam.
- **Imagem** – carrega um arquivo estático (png/jpg/bmp/webp…) como uma fonte.
- **Texto** – renderiza um texto estático com tamanho configurável.

Cada fonte tem ◉/○ (visibilidade) e █/□ (trava posição e tamanho no preview). Cada fonte também tem **Preenchimento**:

- **Ajustar (com bordas)**: mantém a proporção; pode sobrar borda ao redor.
- **Preencher tela (cortar)**: preenche o canvas inteiro cortando as bordas (sem área preta).
- **Esticar**: distorce para preencher o canvas.

A ordem na lista é a ordem das camadas (topo = frente); use ↑ ↓.

## Controles no preview

| Ação | Como |
|---|---|
| Selecionar | Clique na fonte (preview ou lista). Aparece a borda vermelha com 8 alças |
| Mover | Arraste dentro da caixa selecionada |
| Redimensionar | Arraste uma das 8 alças. Cantos mantêm a proporção; **Shift** estica livremente. Lados esticam livremente |
| Ajuste fino | Setas do teclado = 1 px (com Shift = 10 px) |
| Ajustar à tela | `Ctrl+F` (botão direito → Transformar) |
| Centralizar na tela | `Ctrl+D` (botão direito → Transformar) |
| Travar | Cadeado 🔒 na lista de Fontes: bloqueia mover e redimensionar |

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
- **Configurações**: resolução base/saída, FPS, bitrates, pasta, microfone e áudio do desktop.
- **Modo estúdio**: dois previews (Preview editável e Programa); a cena só vai ao ar ao clicar em **Transição** (Corte ou Esmaecer).

Logs do FFmpeg: `~/.sbo_studio/ffmpeg_rec.log` e `ffmpeg_live.log`.

## Build

O workflow `.github/workflows/build-windows.yml` roda a cada push na `main` (ou manualmente), embute o `ffmpeg.exe`, gera `SBO-Studio.exe` com PyInstaller (`--noconsole --onefile`), publica o artefato e anexa em uma Release.
