# ExcelQueryBot

Web app che carica un file Excel e ti permette di interrogarlo in linguaggio naturale tramite chat. Le domande vengono tradotte in SQL da Claude (Anthropic) ed eseguite su un database SQLite locale.

## Setup

```bash
cd ExcelQueryBot
pip install -r requirements.txt
```

Imposta la tua API key Anthropic:
```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

## Avvio

```bash
# (opzionale) genera un file di esempio
python crea_sample.py

# avvia il server
python app.py
```

Apri il browser su **http://localhost:5050**

## Utilizzo

1. Clicca **+ Carica Excel** e seleziona il tuo file `.xlsx`
2. Il file viene caricato e importato nel DB locale
3. Scrivi domande in italiano nella chat, ad esempio:
   - *"mostrami tutti i prodotti con prezzo inferiore a 50€"*
   - *"quanti prodotti ha il fornitore TechPlus?"*
   - *"qual è il prodotto con la disponibilità più bassa?"*
   - *"dammi i prodotti della categoria Accessori ordinati per prezzo"*

## Struttura file Excel attesa

Il file può avere qualsiasi colonna. Esempi tipici:
| Codice Prodotto | Nome Prodotto | Prezzo | Disponibilita Magazzino | ... |

I nomi colonna vengono normalizzati automaticamente (lowercase, spazi → underscore).

## Stack

- **Flask** — server web
- **pandas + openpyxl** — lettura Excel
- **SQLite** — storage e query
- **Anthropic Claude Haiku** — traduzione NL → SQL
