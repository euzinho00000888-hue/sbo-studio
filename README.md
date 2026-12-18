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

Botão `+` no painel **Fontes** (ou arraste imagens/vídeos para a janela). Duplo clique em uma fonte abre as propriedades.

**Captura**
- **Captura de monitor** – escolhe o monitor.
- **Região da tela** – recorta uma área (X, Y, largura, altura) de um monitor.
- **Captura de janela** – captura uma janela específica de outro app (PrintWindow), mesmo coberta por outras.
- **Dispositivo de captura de vídeo** – webcam.

**Mídia**
- **Imagem** – PNG (com transparência), JPG, BMP, WebP, SVG e GIF/WebP animados.
- **Apresentação de slides** – todas as imagens de uma pasta, com tempo por imagem, ordem aleatória e transição suave.
- **Arquivo de vídeo** – MP4, MKV, AVI, MOV, WebM… com loop (sem áudio).

**Texto**
- **Texto** – várias linhas, qualquer fonte instalada, tamanho, cor, negrito/itálico, alinhamento, contorno, sombra e fundo. Pode ler de um arquivo `.txt` (atualiza sozinho a cada segundo).
- **Relógio** – data e hora ao vivo, com formato personalizável (`%H:%M:%S`, `%d/%m/%Y`…).
- **Cronômetro / Contagem regressiva** – com texto final configurável.

**Cores**
- **Cor sólida** (com opacidade) e **Gradiente** (duas cores + ângulo).

Em **Filtros** toda fonte tem ainda **Opacidade, Brilho, Contraste e Saturação**, além do Chroma Key.

Cada fonte tem 👁 (visibilidade) e 🔒 (trava posição e tamanho no preview). A ordem na lista é a ordem das camadas (topo = frente); use ↑ ↓.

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
