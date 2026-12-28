"""Bot: pilnuje przedsprzedaży na luxuryforless.pl i wysyła maila o nowościach."""
import json
import os
import re
import smtplib
import sys
import time
import urllib.request
from email.message import EmailMessage
from html.parser import HTMLParser
from urllib.parse import urljoin

URL = "https://luxuryforless.pl/przedsprzedaz"
PLIK = "widziane.json"
PRODUKT = re.compile(r"/p/\d+/(\d+)/")
CENA = re.compile(r"\d[\d \xa0]*,\d{2}\s*(?:PLN|zł)")


class Parser(HTMLParser):
    """Zbiera produkty oraz tekst, który występuje po każdym z nich."""

    def __init__(self):
        super().__init__()
        self.produkty = {}
        self.aktualny = None
        self.pomijaj = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.pomijaj += 1
        if tag != "a":
            return
        a = dict(attrs)
        link = a.get("href") or ""
        m = PRODUKT.search(link)
        if not m:
            return
        self.aktualny = m.group(1)
        p = self.produkty.setdefault(
            self.aktualny, {"nazwa": "", "link": urljoin(URL, link), "tekst": ""})
        if not p["nazwa"]:
            p["nazwa"] = " ".join((a.get("title") or "").split())

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.pomijaj:
            self.pomijaj -= 1

    def handle_data(self, data):
        if self.aktualny and not self.pomijaj:
            self.produkty[self.aktualny]["tekst"] += " " + data


def czytaj_produkty(html):
    parser = Parser()
    parser.feed(html)
    for p in parser.produkty.values():
        ceny = CENA.findall(p.pop("tekst"))
        p["cena"] = " ".join(ceny[0].split()) if ceny else "sprawdź na stronie"
        p["nazwa"] = p["nazwa"] or p["link"]
    return parser.produkty


def pobierz():
    zapytanie = urllib.request.Request(URL, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36",
        "Accept-Language": "pl-PL,pl;q=0.9",
    })
    for proba in range(3):
        try:
            with urllib.request.urlopen(zapytanie, timeout=30) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception:
            if proba == 2:
                raise
            time.sleep(10)


def wyslij(temat, tresc):
    adres = os.environ["EMAIL"].strip()
    haslo = os.environ["HASLO"].strip()
    mail = EmailMessage()
    mail["From"] = adres
    mail["To"] = adres
    mail["Subject"] = temat
    mail.set_content(tresc)
    with smtplib.SMTP("smtp.mail.me.com", 587, timeout=30) as s:
        s.starttls()
        s.login(adres, haslo)
        s.send_message(mail)


def opis(lista):
    return "\n\n".join(f"{p['nazwa']}\nCena: {p['cena']}\n{p['link']}" for p in lista)


def main():
    produkty = czytaj_produkty(pobierz())
    if not produkty:
        sys.exit("BŁĄD: nie znaleziono produktów. Strona mogła się zmienić.")

    pierwszy_raz = not os.path.exists(PLIK)
    widziane = set()
    if not pierwszy_raz:
        with open(PLIK, encoding="utf-8") as f:
            widziane = set(json.load(f))

    nowe = [p for i, p in produkty.items() if i not in widziane]
    print(f"Na stronie: {len(produkty)}, nowych: {len(nowe)}")

    if pierwszy_raz:
        wyslij("Bot perfumowy działa!",
               f"Zapamiętałem {len(produkty)} produktów. Od teraz napiszę tylko o nowych.\n\n"
               "Przykładowe pozycje:\n\n" + opis(nowe[:5]))
    elif nowe:
        temat = (f"NOWOŚĆ: {nowe[0]['nazwa']} - {nowe[0]['cena']}" if len(nowe) == 1
                 else f"Nowości w przedsprzedaży: {len(nowe)}")
        wyslij(temat, opis(nowe))
    else:
        return

    # Zapis dopiero po udanej wysyłce, żeby żadna nowość nie przepadła.
    with open(PLIK, "w", encoding="utf-8") as f:
        json.dump(sorted(widziane | set(produkty)), f)


if __name__ == "__main__":
    main()
