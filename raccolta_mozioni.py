"""
Raccolta delle mozioni del Consiglio comunale di Bolzano
========================================================

Cosa fa:
  1. Interroga l'API open data del Comune (percorso /api/opendata/v2/, che il
     robots.txt del sito permette espressamente) e scarica l'elenco di tutte le
     mozioni: codice, titolo, proponente, data, link ai PDF (italiano e tedesco).
  2. Scarica il PDF "Riepilogo situazione mozioni" e ne legge la tabella, che
     contiene lo STATO DELL'ITER di ogni mozione (in commissione, approvata,
     respinta...) con le date delle varie fasi.
  3. Unisce i due elenchi e salva mozioni.json e mozioni.csv.

I dati del Comune sono pubblicati con licenza CC BY 4.0: se li ripubblichi,
cita sempre la fonte ("Comune di Bolzano, CC BY 4.0").

Installazione (una sola volta, dal terminale):
    pip install requests pdfplumber

Esecuzione:
    python raccolta_mozioni.py
"""

import csv
import io
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote

import pdfplumber
import requests

# ----------------------------------------------------------------------
# IMPOSTAZIONI
# ----------------------------------------------------------------------
BASE = "https://www.comune.bolzano.bz.it"
API_RICERCA = BASE + "/api/opendata/v2/content/search/"
PAUSA_SECONDI = 1            # pausa tra una richiesta e l'altra
RISULTATI_PER_PAGINA = 100
FILE_JSON = "mozioni.json"
FILE_CSV = "mozioni.csv"
FILE_DEBUG_PDF = "riepilogo_grezzo.txt"   # utile se il PDF cambia formato

# Ci presentiamo al sito dicendo chi siamo (e come contattarci, se vuoi).
INTESTAZIONI = {"User-Agent": "monitor-mozioni-bolzano/1.0 (progetto civico non commerciale)"}


# ----------------------------------------------------------------------
# Funzioni di utilità
# ----------------------------------------------------------------------
def cerca(query):
    """Esegue una ricerca sull'API e restituisce il JSON della risposta."""
    risposta = requests.get(API_RICERCA + quote(query), headers=INTESTAZIONI, timeout=30)
    risposta.raise_for_status()
    return risposta.json()


def solo_data(testo):
    """'2026-07-13T02:00:00+02:00' -> '2026-07-13'. Se vuoto, restituisce None."""
    if not testo:
        return None
    return str(testo)[:10]


def data_italiana_in_iso(testo):
    """'21.05.2025' -> '2025-05-21'. Se non è una data valida, restituisce None."""
    try:
        return datetime.strptime(testo.strip(), "%d.%m.%Y").date().isoformat()
    except (ValueError, AttributeError):
        return None


def normalizza_codice(numero, anno):
    """Rende uguali i codici dei due elenchi: '03', 2025 -> '3/2025'."""
    return f"{int(numero)}/{anno}"


def pulisci(testo):
    """Toglie a-capo e spazi doppi dentro una cella."""
    return re.sub(r"\s+", " ", testo or "").strip()


# ----------------------------------------------------------------------
# PARTE 1: l'elenco delle mozioni dall'API
# ----------------------------------------------------------------------
def estrai_proponente_e_oggetto(titolo):
    """
    I titoli hanno questa forma:
      'MOZIONE N. 21/2026 DELLA CONSIGLIERA COMUNALE CHIARA RABINI: INDUMENTI USATI...'
    Separiamo il nome del proponente dall'oggetto. Se il formato è diverso,
    restituiamo None per il proponente e il titolo intero come oggetto.
    """
    m = re.match(r"^MOZIONE\s+N\.?\s*[\d/]+\s+(.*?):\s*(.+)$", titolo or "", flags=re.IGNORECASE | re.DOTALL)
    if not m:
        return None, titolo
    chi = re.sub(r"^(DEL|DELLA|DEI|DELLE)\s+(CONSIGLIER[EAI]|CONSIGLIERI)\s+COMUNAL[EI]\s*", "", m.group(1), flags=re.IGNORECASE)
    return chi.strip().title() or None, m.group(2).strip()


def scarica_mozioni_api():
    """Scarica tutte le mozioni (a blocchi di 100) e restituisce una lista di dizionari."""
    mozioni = {}
    offset = 0
    while True:
        query = (
            "classes [document] and document_type = 'Mozione' "
            f"sort [published=>desc] limit {RISULTATI_PER_PAGINA} offset {offset}"
        )
        dati = cerca(query)
        blocco = dati.get("searchHits", [])
        print(f"  API: ricevute {len(blocco)} schede (da {offset}, totale {dati.get('totalCount')})")

        for scheda in blocco:
            d = scheda["data"].get("ita-IT", {})
            codice = d.get("has_code")
            if not codice:
                continue      # scarta schede che non sono vere mozioni (es. il documento di riepilogo)
            numero, anno = codice.split("/")
            titolo = d.get("abstract") or ""
            proponente, oggetto = estrai_proponente_e_oggetto(titolo)

            # Ogni mozione ha due PDF: versione italiana e tedesca ("Beschlussantrag")
            pdf_it, pdf_de = None, None
            for allegato in d.get("attachments") or []:
                if "beschluss" in (allegato.get("filename") or "").lower():
                    pdf_de = allegato.get("url")
                else:
                    pdf_it = pdf_it or allegato.get("url")

            codice_norm = normalizza_codice(numero, anno)
            mozioni[codice_norm] = {
                "codice": codice_norm,
                "anno": int(anno),
                "numero": int(numero),
                "titolo": titolo,
                "proponente": proponente,
                "oggetto": oggetto,
                "data_presentazione": solo_data(d.get("data_di_firma")),
                "pubblicata_il": solo_data(d.get("publication_start_time")),
                "pdf_it": pdf_it,
                "pdf_de": pdf_de,
            }

        offset += RISULTATI_PER_PAGINA
        if not blocco or offset >= dati.get("totalCount", 0):
            break
        time.sleep(PAUSA_SECONDI)
    return mozioni


# ----------------------------------------------------------------------
# PARTE 2: lo stato dell'iter dal PDF "Riepilogo situazione mozioni"
# ----------------------------------------------------------------------
def trova_url_riepilogo():
    """Cerca nell'API la scheda del riepilogo e restituisce (url del PDF, data di aggiornamento)."""
    dati = cerca("classes [document] and q = 'Riepilogo situazione mozioni' sort [published=>desc] limit 5")
    for scheda in dati.get("searchHits", []):
        d = scheda["data"].get("ita-IT", {})
        if "riepilogo situazione mozioni" in (d.get("name") or "").lower():
            allegati = d.get("attachments") or []
            if allegati:
                return allegati[0]["url"], (d.get("name") or "")
    return None, None


def separa_it_de(etichetta):
    """
    Le etichette sono bilingui: 'Respinta/Abgelehnt' oppure 'In traduzione-In Übersetzung'.
    Teniamo solo la parte italiana.
    """
    etichetta = pulisci(etichetta)
    if "/" in etichetta:
        return etichetta.split("/", 1)[0].strip()
    m = re.match(r"^(.*?)-(?=[A-ZÄÖÜ])", etichetta)
    return (m.group(1) if m else etichetta).strip()


def leggi_fasi(testo_stato):
    """
    Trasforma il testo dello stato in una lista di fasi. Esempio:
      'In Comm.ne per istruttoria/Zur Vertiefung in Ratskomm.: 17.07.2025;
       Respinta/Abgelehnt: 13.01.2026'
    -> [{'fase': 'In Comm.ne per istruttoria', 'data': '2025-07-17'},
        {'fase': 'Respinta', 'data': '2026-01-13'}]
    """
    testo = pulisci(testo_stato)
    fasi = []
    for m in re.finditer(r"(?P<etichetta>[^:;]+?)\s*:\s*(?P<data>\d{2}\.\d{2}\.\d{4})", testo):
        fasi.append({
            "fase": separa_it_de(m.group("etichetta").strip(" ;")),
            "data": data_italiana_in_iso(m.group("data")),
        })
    if not fasi and testo:
        # nessuna data riconoscibile: teniamo comunque il testo
        fasi.append({"fase": separa_it_de(testo), "data": None})
    return fasi


def classifica_esito(fase):
    """Riduce l'ultima fase a 4 categorie semplici, utili per i filtri del sito."""
    f = (fase or "").lower()
    if f.startswith("approvata"):
        return "Approvata"
    if f.startswith("respinta"):
        return "Respinta"
    if f.startswith("ritirata"):
        return "Ritirata"
    return "In corso"


def leggi_riepilogo_pdf(contenuto_pdf):
    """Legge il PDF e restituisce un dizionario {codice: dati}."""
    righe_lette = {}
    testo_debug = []
    anno_corrente = None

    with pdfplumber.open(io.BytesIO(contenuto_pdf)) as pdf:
        for pagina in pdf.pages:
            testo_debug.append(pagina.extract_text() or "")
            for tabella in pagina.extract_tables():
                for riga in tabella:
                    celle = [pulisci(c) for c in riga]
                    unita = " ".join(celle)

                    # Righe-titolo del tipo "ANNO / JAHR 2025": ci dicono a che anno appartengono le righe successive
                    m_anno = re.search(r"ANNO\s*/\s*JAHR\s*(\d{4})", unita, flags=re.IGNORECASE)
                    if m_anno:
                        anno_corrente = int(m_anno.group(1))
                        continue

                    # Righe di dati: 5 colonne, la prima è il numero
                    if len(celle) >= 5 and celle[0].isdigit():
                        numero, firmatario, presentata, assessore, stato = celle[:5]
                        data_pres = data_italiana_in_iso(presentata)
                        anno = anno_corrente or (int(data_pres[:4]) if data_pres else None)
                        if anno is None:
                            continue
                        fasi = leggi_fasi(stato)
                        ultima = fasi[-1] if fasi else {"fase": None, "data": None}
                        codice = normalizza_codice(numero, anno)
                        righe_lette[codice] = {
                            "primo_firmatario": firmatario or None,
                            "assessore_competente": separa_it_de(assessore) or None,
                            "stato_iter_testo": stato,
                            "fasi": fasi,
                            "stato_attuale": ultima["fase"],
                            "data_ultimo_aggiornamento": ultima["data"],
                            "esito": classifica_esito(ultima["fase"]),
                            "data_presentazione_riepilogo": data_pres,
                        }

    if not righe_lette:
        # Se non troviamo nulla, salviamo il testo grezzo per capire cosa è cambiato nel PDF
        with open(FILE_DEBUG_PDF, "w", encoding="utf-8") as f:
            f.write("\n\n--- PAGINA ---\n\n".join(testo_debug))
        print(f"  ATTENZIONE: nessuna riga letta dal PDF. Testo salvato in '{FILE_DEBUG_PDF}' per controllo.")
    return righe_lette


def scarica_riepilogo():
    url, nome = trova_url_riepilogo()
    if not url:
        print("  Riepilogo non trovato: salvo solo i dati dell'API.")
        return {}, None
    print(f"  Scarico il riepilogo: {nome}")
    risposta = requests.get(url, headers=INTESTAZIONI, timeout=60)
    risposta.raise_for_status()
    return leggi_riepilogo_pdf(risposta.content), nome


# ----------------------------------------------------------------------
# PARTE 3: unire i dati e salvare
# ----------------------------------------------------------------------
def unisci(mozioni_api, riepilogo):
    """Parte dall'elenco API e aggiunge lo stato dell'iter, quando disponibile."""
    risultato = []
    for codice, m in mozioni_api.items():
        riga = dict(m)
        extra = riepilogo.get(codice)
        if extra:
            riga.update(extra)
        else:
            riga.update({"esito": "Non disponibile"})   # mozioni vecchie, non presenti nel riepilogo
        risultato.append(riga)

    # Mozioni presenti nel riepilogo ma non (ancora) nell'API
    for codice, extra in riepilogo.items():
        if codice not in mozioni_api:
            anno, numero = int(codice.split("/")[1]), int(codice.split("/")[0])
            risultato.append({"codice": codice, "anno": anno, "numero": numero,
                              "data_presentazione": extra.get("data_presentazione_riepilogo"), **extra})

    risultato.sort(key=lambda r: (r["anno"], r["numero"]), reverse=True)
    return risultato


def salva(mozioni, nome_riepilogo):
    pacchetto = {
        "generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fonte": "Comune di Bolzano - Attività del Consiglio comunale",
        "licenza": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "riepilogo_usato": nome_riepilogo,
        "totale": len(mozioni),
        "mozioni": mozioni,
    }
    with open(FILE_JSON, "w", encoding="utf-8") as f:
        json.dump(pacchetto, f, ensure_ascii=False, indent=2)

    colonne = ["codice", "anno", "numero", "proponente", "primo_firmatario", "oggetto",
               "data_presentazione", "assessore_competente", "esito", "stato_attuale",
               "data_ultimo_aggiornamento", "stato_iter_testo", "pdf_it", "pdf_de"]
    with open(FILE_CSV, "w", newline="", encoding="utf-8-sig") as f:
        scrittore = csv.DictWriter(f, fieldnames=colonne, extrasaction="ignore")
        scrittore.writeheader()
        scrittore.writerows(mozioni)
    print(f"Salvate {len(mozioni)} mozioni in '{FILE_JSON}' e '{FILE_CSV}'.")


def main():
    print("1) Scarico l'elenco delle mozioni dall'API...")
    mozioni_api = scarica_mozioni_api()
    time.sleep(PAUSA_SECONDI)

    print("2) Scarico il riepilogo con lo stato dell'iter...")
    riepilogo, nome_riepilogo = scarica_riepilogo()

    print("3) Unisco i dati e salvo...")
    mozioni = unisci(mozioni_api, riepilogo)
    salva(mozioni, nome_riepilogo)

    senza_stato = sum(1 for m in mozioni if m.get("esito") == "Non disponibile")
    print(f"   Con stato dell'iter: {len(mozioni) - senza_stato} - senza (mozioni più vecchie): {senza_stato}")


if __name__ == "__main__":
    main()
