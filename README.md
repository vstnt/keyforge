<div align="center">

<img src="ui/favicon.svg" alt="KeyForge Logo" width="76" height="76" />

# KeyForge

**Editor visual moderno, leve e portável para remapeamento de teclado por cima do AutoHotkey v2.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![AutoHotkey v2](https://img.shields.io/badge/Engine-AutoHotkey%20v2-334455?style=flat-square)](https://www.autohotkey.com/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)

*A modern, zero-dependency visual keyboard remapper built on top of pure AutoHotkey v2 — full keyboard layouts (ABNT2, US/ANSI, Compact 75%, Numpad Focus), generalized Hybrid Keys (Hold/Tap + Combos like Alt+Tab), physical key capture, per-app rules, profiles, and instant rollback.*

</div>

---

## Por que o KeyForge?

Ferramentas prontas de remapeamento no Windows costumam cair em um de dois extremos:
- **Muito limitadas** (troca 1:1 no Registro, sem atalhos compostos ou combos), ou
- **Pesadas / instáveis** em certos notebooks ou fechadas/pagas.

Enquanto isso, o **AutoHotkey v2** é extremamente leve e confiável — só falta uma interface visual prática para conferir e editar seus atalhos.

O **KeyForge** resolve isso mantendo o melhor dos dois mundos:

```mermaid
flowchart LR
    UI["KeyForge Visual Studio\n(abre sob demanda · fecha sem zumbis)"]
    CFG["config.json\n(perfis + snapshot aplicado)"]
    VAL["AutoHotkey64.exe /validate\n(validação obrigatória)"]
    AHK["remapeamentos.ahk\n(motor leve em 2º plano + bandeja + IPC)"]

    UI <-->|"HTTP localhost + token CSRF"| CFG
    CFG -->|"Gera script limpo"| VAL
    VAL -->|"Backup + escrita atômica"| AHK
    AHK -.->|"Duplo clique na bandeja"| UI
```

Quando você fecha a janela do KeyForge, **nenhum processo Python fica rodando em segundo plano** — só o seu `remapeamentos.ahk` puro no AutoHotkey v2 (< 5 MB de RAM).

---

## Recursos

### Teclado visual interativo e portável
- **4 layouts em 1 clique:** `ABNT2 100%` (com `Ç`, `´`, `[`, `]`, `~`, `\`, `/`), `US / ANSI`, `Notebook / 75%` e `Foco Numpad`.
- **Encaixe automático sem scroll horizontal:** as teclas escalam dinamicamente ao tamanho real da janela.
- **NumLock OFF / ON:** alterne a visualização do Numpad (`NumpadIns`..`NumpadClear` vs `Numpad0`..`Numpad9`), com indicador luminoso quando a tecla possui regra no estado oposto.
- **Qualquer teclado, hoje ou no futuro:** além das teclas desenhadas, o botão **Capturar tecla** e **+ Tecla extra** suportam `F13`–`F24`, teclas de mídia, botões laterais do mouse (`XButton1`/`XButton2`) e ScanCodes (`SC027`, `SC056`, `SC073`, `SC07E`, etc.).
- **Tema escuro e claro** com contraste conferido (WCAG AA).

### 6 tipos de comportamento (incluindo Teclas Híbridas)
1. **Atalho (`send`):** combinações como `Ctrl+C`, `Win+V`, `Shift+Enter`, `Ctrl+Enter`, `Delete`, `Backspace`, `Tab`.
2. **⚡ Tecla Híbrida (`hybrid`):** generalize o comportamento de camadas e combos para *qualquer* tecla do teclado (ex.: `Numpad 5`, `CapsLock`, `Space`):
   - **Segurar tecla (`hold_key`)** + combos (`TeclaBase + Parceira` → `AltTab`, `ShiftAltTab`, atalho, texto ou bloqueio)
   - **Toque simples (`tap_send`)** + combos
   - **Toque rápido vs. segurar (`tap_and_hold`)** com limiar configurável (`80`–`2000 ms`)
   - **Somente prefixo de combos (`combo_only`)** com opção de *passthrough* (`~`)
   - Ao passar o mouse ou editar uma tecla híbrida, todas as teclas parceiras acendem no teclado.
3. **Remap nativo (`remap`):** troca 1:1 (`CapsLock::LControl`) preservando modificadores.
4. **Texto (`text`):** envia snippets literais via `SendText(...)` com escape seguro.
5. **Especial (`special`):** `AltTab`, `ShiftAltTab`, mídia, volume, navegação, captura de tela, histórico de área de transferência e mais.
6. **Desativar (`disabled`):** bloqueia teclas indesejadas (`Insert`, `CapsLock`, etc.).

### Fluxo seguro de edição e operação
- **Captura física real (`scripts/capture_key.ahk`):** suspende temporariamente os remapeamentos via IPC, captura a tecla física exata via `InputHook` do AutoHotkey v2 (inclusive `NumpadClear`, `F12`, `Alt`, `Win`, ScanCodes) e retoma automaticamente.
- **Múltiplas regras na mesma tecla:** crie uma regra Global e variações por aplicativo (`#HotIf WinActive("ahk_exe Code.exe")`) na mesma tecla.
- **Perfis múltiplos:** crie, alterne, duplique e exclua perfis (ex.: escritório, notebook em viagem, edição de áudio, jogos).
- **Aplicar, Iniciar, Pausar e Descartar:**
  - Valida toda geração com `AutoHotkey64.exe /validate /ErrorStdOut=UTF-8` antes de tocar no arquivo ativo.
  - Gravação atômica + até **15 backups datados** do `.ahk` em `backups/`.
  - **Botão Descartar:** reverte alterações não aplicadas para o último snapshot aplicado (`config.applied.json`) sem perder tema/layout.
  - **Menu na bandeja + IPC ao vivo:** duplo clique no ícone do AutoHotkey na bandeja abre o KeyForge; pausar/retomar sincroniza em tempo real.
  - **Startup limpo:** gerencia um único atalho (`KeyForge Remapeamentos.lnk`) na pasta Inicializar e detecta/unifica cópias duplicadas antigas.

---

## Pré-requisitos

- **Windows 10 ou Windows 11**
- **Python 3.10+** *(apenas biblioteca padrão — zero `pip install`)*
- **AutoHotkey v2** (`AutoHotkey64.exe` ou `AutoHotkey32.exe`)

Instalação rápida via `winget`:

```powershell
winget install Python.Python.3.13
winget install AutoHotkey.AutoHotkey
```

> O editor abre em uma janela dedicada sem abas usando o Microsoft Edge (`--app`) com perfil isolado. Se o Edge não estiver disponível, abre no navegador padrão.

---

## Instalação rápida

### 1. Clonar o repositório
```powershell
git clone https://github.com/vstnt/keyforge.git
cd keyforge
```

### 2. Criar atalho no Menu Iniciar (`instalar.ps1`)
```powershell
.\instalar.ps1
```

Com atalho na Área de Trabalho e abertura imediata:
```powershell
.\instalar.ps1 -CriarAtalhoDesktop -AbrirAgora
```

### 3. Abrir diretamente (sem instalar atalhos)
- **Silencioso (sem janela de console):** duplo clique em `KeyForge.vbs`.
- **Pelo terminal:** `python run.py`.

### 4. Levar para outro notebook (Portabilidade)
- **Via JSON:** em **Ajustes → Exportar JSON** / **Importar JSON**, leve todos os perfis e regras para outra máquina (o caminho local do `.ahk` é preservado automaticamente).
- **Via `.ahk` existente:** importe qualquer script AutoHotkey v2 pela interface (**Importar .ahk**) ou via CLI (`python run.py --import-ahk seu-script.ahk --apply`).
- **Modo portável (pendrive / pasta sincronizada):** crie um arquivo vazio `keyforge.portable` (salva `config.json` e `backups/` em `./data/`) ou coloque `keyforge.config.json` ao lado de `run.py` (salva `backups/` em `./data/`). A variável `KEYFORGE_DATA_DIR`, quando definida, tem precedência sobre o modo portável.
- **Exemplo pronto:** veja [examples/numpad-productivity.json](examples/numpad-productivity.json).

---

## Uso via CLI

```powershell
# Abrir o editor desktop (reutiliza instância já aberta, se houver)
python run.py

# Rodar servidor local em porta fixa sem abrir janela
python run.py --port 8765 --no-browser --no-auto-shutdown

# Importar um script .ahk v2 para o perfil ativo e já aplicar/recarregar
python run.py --import-ahk .\meu-script.ahk --apply

# Apenas regenerar, validar e recarregar o script ativo
python run.py --apply

# Aplicar e unificar cópia duplicada antiga na pasta Startup (com backup prévio)
python run.py --apply --clean-legacy-startup
```

### Variáveis de ambiente opcionais

| Variável | Função |
|---|---|
| `KEYFORGE_DATA_DIR` | Diretório personalizado para `config.json`, `config.applied.json` e `backups/` |
| `KEYFORGE_AHK_PATH` | Caminho padrão do script `.ahk` gerado |
| `KEYFORGE_AHK_EXE` | Caminho explícito do `AutoHotkey64.exe` |
| `KEYFORGE_DEBUG` | Habilita logs HTTP do servidor local no console |

---

## Estrutura do projeto

```text
keyforge/
├── run.py                          # Launcher desktop e CLI
├── KeyForge.vbs                    # Inicializador silencioso (sem flash de console)
├── instalar.ps1                    # Instalador portável de atalhos no Windows
├── LICENSE                         # Licença MIT
├── keyforge/
│   ├── __init__.py                 # Versão do pacote
│   ├── keys.py                     # Catálogo canônico AHK v2, allowlists e escape seguro
│   ├── model.py                    # Schema, validação de conflitos, regras híbridas e avisos
│   ├── generator.py                # Gerador determinístico de AutoHotkey v2 + bandeja + IPC
│   ├── importer.py                 # Importador de scripts .ahk v2 (BOM, #HotIf, blocos híbridos)
│   ├── ahk_runtime.py              # /validate, execução desacoplada, IPC, backups, Startup .lnk e captura
│   ├── paths.py                    # Descoberta portável de caminhos (inclusive OneDrive Documents)
│   └── server.py                   # Servidor HTTP local endurecido (REST + SSE + snapshot aplicado)
├── ui/
│   ├── index.html                  # Interface principal e modais
│   ├── styles.css                  # Tema Mechanical Studio (escuro/claro, WCAG AA, auto-fit)
│   ├── layouts.js                  # Layouts ABNT2 100%, US/ANSI, Notebook 75% e Foco Numpad
│   ├── app.js                      # Estado, editor híbrido, captura física e rollback
│   ├── favicon.svg                 # Ícone vetorial da janela
│   └── keyforge.ico                # Ícone multi-resolução (Menu Iniciar e bandeja do Windows)
├── scripts/
│   └── capture_key.ahk             # Helper AHK v2 de captura física de tecla única
├── examples/
│   └── numpad-productivity.json    # Perfil de exemplo importável
└── tests/                          # Suíte completa unittest (195 testes, inclui AHK /validate real)
```

---

## Testes

```powershell
# Rodar toda a suíte (stdlib unittest + validação real com AutoHotkey64.exe /validate)
python -B -m unittest discover -s tests -t . -v

# Checagem de sintaxe JavaScript da UI (opcional, requer Node.js)
node --check ui/layouts.js
node --check ui/app.js
```

---

## Segurança

- Servidor local restrito a `127.0.0.1` em porta efêmera, com validação estrita de `Host`, `Origin` e token CSRF por sessão (`X-KeyForge-Token` e `?token=` no SSE via `secrets.compare_digest` em bytes UTF-8).
- Header `Content-Security-Policy` restritivo e proteção contra *path traversal* na entrega de arquivos estáticos.
- Allowlist rigorosa de teclas, modificadores, executáveis (`#HotIf WinActive`) e extensão `.ahk` (bloqueando fluxos alternativos NTFS `:`), com escape completo de strings e validação prévia obrigatória via `AutoHotkey64.exe /validate`.

---

## Licença

Distribuído sob a licença **MIT**. Veja [LICENSE](LICENSE) para mais detalhes.
