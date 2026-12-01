# tiktok-transcriber

Pipeline CLI per la ricerca contenuti: prende fino a N video dai profili TikTok indicati (via ScrapeCreators),
li scarica senza watermark, li trascrive e li analizza con Gemini, ed esporta un CSV + JSON unico
con metriche, `outlier_ratio` (views / mediana del profilo) e campi strutturati (hook, tema, formato, CTA, stile visivo).

## Setup

Codespaces: aggiungi i secret `SCRAPECREATORS_API_KEY`, `GEMINI_API_KEY` (e `OPENAI_API_KEY` solo se usi Whisper)
in GitHub → Settings → Codespaces → Secrets, poi apri il Codespace: ffmpeg e dipendenze si installano da soli.

Locale: installa `ffmpeg` e `uv`, poi `uv sync` ed esporta le tre variabili d'ambiente (vedi `.env.example`).

## Uso

```bash
# analisi completa (audio + visivo) degli ultimi 100 video di due profili
uv run tiktok-transcriber run @profilo1 @profilo2

# solo audio, più economico
uv run tiktok-transcriber run @profilo1 --mode audio

# solo audio con Whisper per la trascrizione (Gemini compila gli altri campi)
uv run tiktok-transcriber run @profilo1 --mode audio --audio-engine whisper

# i 30 video più popolari, tenendo i file scaricati in data/media
uv run tiktok-transcriber run @profilo1 --sort popular --limit 30 --keep-files

# rigenera CSV/JSON senza nuove chiamate API
uv run tiktok-transcriber export profilo1 profilo2
```

## Comportamento da conoscere

1. Ogni `run` rilegge la lista video da ScrapeCreators: circa 1 credito ogni ~10 video (100 video ≈ 10-12 crediti per profilo), anche se poi i video sono già stati analizzati.
2. I link MP4 scadono dopo circa 24 ore: per questo si processano solo i video della lettura appena fatta.
3. I video già analizzati vengono saltati (stato in `data/state.db`). Rilanciare in `--mode full` un video analizzato in `audio` lo rianalizza; il contrario no.
4. I video falliti restano in `data/state.db` con l'errore e vengono ritentati al run successivo. Exit code 1 se qualcosa è fallito.
5. "100" significa "fino a 100": ScrapeCreators non garantisce la copertura completa del profilo. I video fissati in cima al profilo e i caroselli di foto sono esclusi.
6. Il CSV è UTF-8 con BOM e separatore virgola: si apre correttamente in Google Sheets; in Excel con locale italiano usa Dati → Da testo/CSV.
