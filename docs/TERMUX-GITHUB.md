# Enviar o SBO Studio para o GitHub pelo Termux

A pasta do projeto fica em `Download/sbo-studio` (armazenamento do celular), não dentro do Termux.

## 1. Preparar o Termux (só na primeira vez)

```bash
pkg update -y && pkg upgrade -y
pkg install -y git gh
termux-setup-storage          # aceite a permissão; cria ~/storage/downloads
```

## 2. Configurar o git

```bash
git config --global user.name  "Seu Nome"
git config --global user.email "seu-email@exemplo.com"
git config --global init.defaultBranch main
# A pasta Download pertence a outro usuário do Android; sem isto o git
# responde "dubious ownership":
git config --global --add safe.directory '*'
```

## 3. Entrar no GitHub com o `gh`

```bash
gh auth login -s workflow
```

Escolha: **GitHub.com → HTTPS → Yes (autenticar o git) → Login with a web browser**.
O `gh` mostra um código de 8 caracteres; abra https://github.com/login/device no navegador do
celular, cole o código e autorize. O `-s workflow` é obrigatório: sem essa permissão o GitHub
recusa o push da pasta `.github/workflows`.

Conferir: `gh auth status`

## 4. Enviar as alterações (o repositório já está ligado ao GitHub)

A pasta já tem um `.git` com `origin` apontando para
`https://github.com/euzinho00000888-hue/sbo-studio.git`. Confira com `git remote -v`.

```bash
cd ~/storage/downloads/sbo-studio
git status                      # mostra o que mudou
git add -A
git commit -m "v1.1: ícones, captura de janela, novos recursos"
git push origin main
```

Se o `push` disser `rejected ... fetch first`, rode `git pull --rebase origin main` e tente de novo.

Se a pasta **não** tivesse `.git` (ou o repositório não existisse), seria assim:

```bash
git init
git add -A && git commit -m "SBO Studio"
gh repo create sbo-studio --private --source=. --remote=origin --push
```

## 5. GitHub Actions (build do .exe)

O push na branch `main` já dispara o workflow **Build Windows**.

```bash
gh run list                    # ver as execuções
gh run watch                   # acompanhar a atual até terminar
gh run view --log-failed       # ver o erro, se falhar
gh release list                # releases criadas
gh release download --pattern "SBO-Studio.exe"   # baixar o .exe mais recente
```

Também dá para baixar pelo navegador: repositório → **Releases** (ou **Actions → run → Artifacts**).
Para rodar o build sem fazer push: `gh workflow run "Build Windows"`.

## 6. Próximas atualizações

Depois de substituir/editar os arquivos na pasta:

```bash
cd ~/storage/downloads/sbo-studio
git add -A
git commit -m "o que mudou"
git push
gh run watch
```

Ou, de uma vez só: `bash scripts/termux-push.sh "o que mudou"`

## Problemas comuns

| Mensagem | Solução |
|---|---|
| `detected dubious ownership` | `git config --global --add safe.directory '*'` |
| `refusing to allow an OAuth App to create or update workflow` | `gh auth refresh -s workflow` |
| `Permission denied` ao acessar `~/storage` | rode `termux-setup-storage` de novo e aceite a permissão |
| `fatal: not a git repository` | você não está na pasta certa: `cd ~/storage/downloads/sbo-studio` |
| `rejected ... fetch first` | `git pull --rebase` e depois `git push` |
| O workflow não aparece em Actions | confira se `.github/workflows/build-windows.yml` foi para o commit (`git ls-files .github`) |
