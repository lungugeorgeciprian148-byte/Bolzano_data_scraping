# Monitor delle mozioni – Consiglio comunale di Bolzano

Questo progetto raccoglie ogni settimana le mozioni del Consiglio comunale di Bolzano e le pubblica in una pagina web con ricerca e filtri. Una volta configurato, **non devi fare più nulla**.

## Come funziona

1. Ogni lunedì GitHub avvia in automatico `raccolta_mozioni.py` (file `.github/workflows/aggiorna.yml`).
2. Lo script legge l'API open data del Comune e il PDF "Riepilogo situazione mozioni", e scrive `mozioni.json` e `mozioni.csv`.
3. I dati aggiornati vengono salvati nel repository e la pagina `index.html` li mostra (GitHub Pages).

## Configurazione (una volta sola, circa 10 minuti)

1. Crea un account gratuito su github.com.
2. Crea un nuovo repository **pubblico** (pulsante "New"), per esempio `mozioni-bolzano`.
3. Nel repository scegli "uploading an existing file" e trascina **tutto il contenuto di questa cartella**, compresa la cartella nascosta `.github`. Se il browser non carica le cartelle nascoste, crea il file a mano: "Add file → Create new file", scrivi come nome `.github/workflows/aggiorna.yml` e incolla il contenuto del file. Poi premi "Commit changes".
4. Vai su **Settings → Pages**. In "Build and deployment" scegli *Deploy from a branch*, branch `main`, cartella `/ (root)`, e salva.
5. Vai su **Actions → Aggiorna mozioni → Run workflow** per la prima raccolta dati (1–2 minuti). Se GitHub chiede di abilitare i workflow, accetta.
6. Dopo qualche minuto il sito è online all'indirizzo `https://TUO-NOME-UTENTE.github.io/mozioni-bolzano/`.

## Se qualcosa non funziona

- **Il workflow fallisce (pallino rosso in Actions):** apri l'esecuzione e copia l'errore. GitHub ti avvisa anche via email.
- **Il sito dice "Dati non ancora disponibili":** il workflow non è ancora stato eseguito, oppure è fallito.
- **Compare il file `riepilogo_grezzo.txt`:** significa che il Comune ha cambiato il formato del PDF di riepilogo. Le mozioni vengono comunque raccolte dall'API, ma senza lo stato dell'iter: manda il file a chi mantiene lo script per aggiornarlo.
- Per cambiare giorno o frequenza modifica la riga `cron` in `aggiorna.yml`.

## Provarlo sul proprio computer

```
pip install -r requirements.txt
python raccolta_mozioni.py
```

Apri poi `index.html` tramite un piccolo server locale (`python -m http.server`, poi vai su `http://localhost:8000`), perché il browser non carica `mozioni.json` aprendo il file direttamente.

## Note

- I dati del Comune sono pubblicati con licenza CC BY 4.0: citare sempre la fonte (già indicata nel piè di pagina del sito).
- Lo script usa solo l'API pubblica permessa dal `robots.txt` del Comune e fa poche richieste a settimana. Non aumentare la frequenza senza motivo.
- Il progetto non è ufficiale e non è collegato al Comune di Bolzano.
