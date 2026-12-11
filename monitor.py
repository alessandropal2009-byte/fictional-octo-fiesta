import re
import os
import json
import time
import requests
from bs4 import BeautifulSoup

# Legge i dati segreti da GitHub
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
URL_SITO = "https://currencystrengthmeter.org/"

SOGLIA_DIFFERENZA = 4.0   # Differenza minima tra valuta forte e debole (scala 0-10)
COOLDOWN_ORE = 3          # Ore di pausa prima di ri-notificare la stessa coppia
FILE_MEMORIA = "storico.json"


def invia_telegram(messaggio):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": messaggio, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, data=payload, timeout=15)
        print("Risposta Telegram:", r.status_code, r.text)
        time.sleep(0.5)
    except Exception as e:
        print("Errore invio Telegram:", e)


def leggi_forza_valute():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        risposta = requests.get(URL_SITO, headers=headers, timeout=15)
        risposta.raise_for_status()
    except Exception as e:
        print("Errore caricamento sito:", e)
        return {}

    soup = BeautifulSoup(risposta.text, "html.parser")
    forze = {}

    contenitori = soup.find_all("div", class_="str-container")
    for box in contenitori:
        titolo = box.find("p", class_="title")
        barra = box.find("div", class_="level")
        if titolo and barra and barra.has_attr("style"):
            valuta = titolo.get_text(strip=True)
            match = re.search(r"height:\s*([\d.]+)%", barra["style"])
            if match:
                percentuale = float(match.group(1))
                forze[valuta] = round(percentuale / 10, 2)
    return forze


def carica_memoria():
    if os.path.exists(FILE_MEMORIA):
        try:
            with open(FILE_MEMORIA, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"ultime_forze": {}, "ultimi_alert": {}}


def salva_memoria(dati):
    with open(FILE_MEMORIA, "w") as f:
        json.dump(dati, f, indent=4)


def controlla():
    forze_attuali = leggi_forza_valute()
    if not forze_attuali:
        print("Nessun dato estratto dal sito.")
        return

    print("Valori estratti:", forze_attuali)
    memoria = carica_memoria()
    forze_precedenti = memoria.get("ultime_forze", {})
    ultimi_alert = memoria.get("ultimi_alert", {})
    ora_attuale = time.time()

    valute = list(forze_attuali.keys())
    for i in range(len(valute)):
        for j in range(i + 1, len(valute)):
            v1, v2 = valute[i], valute[j]
            diff_attuale = abs(forze_attuali[v1] - forze_attuali[v2])

            if diff_attuale >= SOGLIA_DIFFERENZA:
                forte = v1 if forze_attuali[v1] > forze_attuali[v2] else v2
                debole = v2 if forte == v1 else v1
                coppia = f"{forte}/{debole}"

                # Filtro anti-ritardo: verifica se la forbice si sta allargando
                if forte in forze_precedenti and debole in forze_precedenti:
                    diff_precedente = abs(forze_precedenti[forte] - forze_precedenti[debole])
                    delta = round(diff_attuale - diff_precedente, 2)
                else:
                    delta = 0.1

                ultimo_invio = ultimi_alert.get(coppia, 0)
                ore_passate = (ora_attuale - ultimo_invio) / 3600

                if delta > 0 and ore_passate >= COOLDOWN_ORE:
                    msg = (
                        f"🚨 *Segnale Forza Valute: {coppia}*\n\n"
                        f"🟢 *{forte}*: {forze_attuali[forte]} / 10\n"
                        f"🔴 *{debole}*: {forze_attuali[debole]} / 10\n"
                        f"📊 *Differenza*: {diff_attuale:.1f} (Delta: +{delta:.1f} 📈)\n\n"
                        f"⚠️ _Verifica ADR giornaliero e livelli chiave prima di operare._"
                    )
                    invia_telegram(msg)
                    ultimi_alert[coppia] = ora_attuale

    memoria["ultime_forze"] = forze_attuali
    memoria["ultimi_alert"] = ultimi_alert
    salva_memoria(memoria)


if __name__ == "__main__":
    controlla()
