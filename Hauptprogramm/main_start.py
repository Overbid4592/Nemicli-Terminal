"""main_start.py – Slash-Befehle (zweiter Teil), Wache-Dienst, Start von NemiCLI.

Teil von main.py: läuft im selben Namensraum wie main.py (main._teil_laden) – eine Datei,
nur auf vier verteilt. Namen aus den anderen Teilen sind hier also da, ohne Import."""
# ruff: noqa: F821


_FORTSETZEN_NACH_MODELL = [False]     # beim Start war kein Modell da: mit dem ersten weitermachen


def _gespraech_fortsetzen(ctx: "Ctx") -> dict | None:
    """Wie ein Messenger: Das letzte Gespräch der aktiven Persönlichkeit geht weiter. Geladen wird nur sein
    Ende (pricing.START_TOKENS) – der Rest bleibt in der Datenbank und ist durchsuchbar; beim Speichern
    bleibt er erhalten (chatstore.zusammenfuehren). Gibt den Chat zurück oder None."""
    if ctx.backend is None:
        return None
    zuletzt = chatstore.letzter()
    return _gespraech_laden(ctx, zuletzt) if zuletzt else None


def _gespraech_laden(ctx: "Ctx", zuletzt: dict, zuruecksetzen: bool = False) -> dict | None:
    """Ein gespeichertes Gespräch (Meta-Dict aus chatstore.list_chats) weiterführen, geladen wird sein Ende.
    `zuruecksetzen`: der bisherige Verlauf im Modell wird erst verworfen, wenn das Laden geklappt hat."""
    if ctx.backend is None:
        return None
    data = chatstore.load(zuletzt["id"], merken=True)
    if not data:
        return None
    if zuruecksetzen:
        ctx.backend.reset()
    ctx.backend.messages = pricing.gespraechsende(data.get("messages", []))
    if hasattr(ctx.backend, "stand"):                 # Zusammenfassung des Teils davor
        ctx.backend.stand = data.get("stand") or ""
    ctx.current_prompts = data.get("prompts", [])
    ctx.current_chat = zuletzt["id"]
    chatstore.im_kontext_setzen(ctx.backend.messages)
    plan.verwerfen()
    mitschrift.leeren()
    mitschrift.notiz(f"Gespräch „{zuletzt['title']}“ geht weiter – geladen ist sein Ende, der Anfang ist "
                     "gespeichert und durchsuchbar, sein Denktext nicht.")
    ctx.sync_session()
    return zuletzt


def _start_gruss(ctx: "Ctx") -> None:
    """Die Persönlichkeit schreibt ihren Gruß für die Startseite selbst (eine Einzel-Anfrage, nicht im
    Chatverlauf). Hat der Nutzer schon losgeschrieben, entfällt er; ohne Modell oder bei Fehler ein Satz
    aus ihren eigenen Sprüchen. Config `start_gruss: false` schaltet ihn ab."""
    import startseite
    if not config.load().get("start_gruss", True) or PS.ist_leer():
        return

    def ersatz() -> None:
        try:
            if (t := mascot.gruss_text()):
                startseite.setzen(gruss=startseite.gruss_bereinigen(t))
        except Exception:
            pass

    if ctx.backend is None:
        ersatz()
        return

    async def _lauf():
        try:
            async with TURN_LOCK:
                if ui.BANNER_KOMPAKT:
                    return
                system = PS.render_text(PS.active())
                frage = startseite.gruss_prompt()
                text = await asyncio.wait_for(ctx.backend.ask_once(frage, system), 90)
            text = startseite.gruss_bereinigen(text)
            if text:
                startseite.setzen(gruss=text)
            else:
                ersatz()
        except Exception:
            ersatz()
    try:
        asyncio.get_running_loop().create_task(_lauf())
    except RuntimeError:
        pass


async def _modell_aktivieren(ctx: "Ctx", ref: str) -> None:
    ctx.backend, ctx.model = await switch_model(ref, ctx.backend, ctx.model, ctx.strength)
    if _FORTSETZEN_NACH_MODELL[0] and ctx.backend is not None:
        _FORTSETZEN_NACH_MODELL[0] = False
        if not ctx.current_prompts and (weiter := _gespraech_fortsetzen(ctx)):
            ui.info(f"📒 Euer Gespräch geht weiter: „{weiter['title']}“")
    _kontext_neu_zaehlen(ctx)


_MODELL_NACH_ZUG: list = [None]


def _modell_nach_zug(ctx: "Ctx", ref: str) -> None:
    """Modellwechsel, während TURN_LOCK belegt ist: gemerkt und ausgeführt, sobald er frei wird."""
    erster = _MODELL_NACH_ZUG[0] is None
    _MODELL_NACH_ZUG[0] = ref
    ui.info(f"Modell {ref} wird aktiv, sobald die laufende Arbeit fertig ist.")
    if not erster:
        return

    async def lauf() -> None:
        async with TURN_LOCK:
            neu, _MODELL_NACH_ZUG[0] = _MODELL_NACH_ZUG[0], None
            if neu:
                await _modell_aktivieren(ctx, neu)
                ctx.sync_session()
    aufgabe = asyncio.get_running_loop().create_task(lauf())
    _LERN_AUFGABEN.add(aufgabe)
    aufgabe.add_done_callback(_LERN_AUFGABEN.discard)


def _bildmotor_waehlen(name: str) -> None:
    """Ein Bild-Modell der eigenen Bild-Motoren wählen und sagen, was noch fehlt."""
    import bildmotoren
    bildmotoren.waehlen(name)
    v = bildmotoren.vorgaben(name)
    b, h = v["groesse"]
    cfg = f", CFG {v['cfg']:g}" if v.get("cfg", 1.0) > 1.0 else ""
    ui.success(f"{bildmotoren.titel(name)}: {name}  ·  kein Negativ-Prompt, "
               f"{bildmotoren.schritte(name)} Schritte{cfg}, {b}×{h}")
    grund = bildmotoren.missing_reason(name)
    if grund:
        ui.warn(f"Noch nicht bereit – bis dahin malt Krea 2: {grund}")


async def _befehl_ausfuehren_2(ctx: "Ctx", cmd: str, arg: str, text: str):
    """Die Slash-Befehle, zweiter Teil der Kette (Rückgabe wie _befehl_ausfuehren)."""
    if cmd in ("/undo", "/rueckgaengig", "/papierkorb"):
        eintraege = snapshot.letzte(10)
        if not eintraege:
            ui.info(f"🗑 Papierkorb ist leer. Ordner: {snapshot.ORDNER}")
            return None
        opts = [(str(i), f"{e['zeit']} · {e['werkzeug']} · {e['original']}")
                for i, e in enumerate(eintraege)]
        opts.append(("x", "Nichts wiederherstellen"))
        mb = snapshot.groesse() / 1_048_576
        wahl = await ask_confirm(
            f"🗑 Papierkorb ({mb:.1f} MB) – was soll zurück an seinen Platz?", opts)
        if wahl == "x" or not wahl.isdigit():
            return None
        e = eintraege[int(wahl)]
        if Path(e["original"]).exists():
            sicher = await ask_confirm(
                f"Am Ziel liegt schon etwas: {e['original']}\n  Das wird vorher selbst "
                "in den Papierkorb gesichert. Trotzdem zurückholen?",
                [("ja", "Ja, zurückholen"), ("nein", "Nein")])
            if sicher != "ja":
                return None
        try:
            ziel = snapshot.wiederherstellen(e)
            ui.success(f"↩ Wiederhergestellt: {ziel}")
            protokoll.schreibe("undo", f"Wiederhergestellt: {ziel}", "success",
                               veraendernd=True, wer="Nutzer")
        except Exception as exc:
            ui.error(f"Wiederherstellen fehlgeschlagen: {fehlertext.klar(exc)}")
    elif cmd == "/anzeige":
        wahl = arg.strip().lower()
        if wahl in ui.ANZEIGE_STILE:
            ui.anzeige_setzen(wahl)
            ui.success("Werkzeuge erscheinen jetzt " + ("kompakt: ● Werkzeug(Ziel), darunter ⎿ Ergebnis."
                                                       if wahl == "kompakt" else "mit Rahmen."))
        else:
            ui.info(f"Anzeige der Werkzeuge: {ui.anzeige()} · /anzeige kompakt  oder  /anzeige rahmen")
    elif cmd == "/limit":
        if arg.strip().isdigit():
            neu = sicherheit.setze_loesch_limit(int(arg))
            ui.success(f"🛑 Lösch-Limit: {neu} Dateien pro Sitzung (gespeichert).")
            protokoll.schreibe("limit", f"Lösch-Limit auf {neu} gesetzt", "success",
                               veraendernd=True, wer="Nutzer")
        else:
            ui.kv_panel("🛑 Obergrenze fürs Löschen", [
                ("Limit pro Sitzung", f"{sicherheit.loesch_limit()} Dateien"),
                ("Diese Sitzung gelöscht", str(sicherheit.geloescht())),
                ("Ändern", "/limit <zahl>  – nur du, die KI hat kein Werkzeug dafür"),
                ("Wirkung", "mehr als das Limit auf einmal oder in Summe → STOPP, "
                            "auch ohne Rückfrage"),
            ])
    elif cmd == "/whitelist":
        sicherheit.whitelist_neu_laden()
        liste = sicherheit.whitelist()
        if arg.strip():
            w = arg.strip()
            import shellfrei
            if (nicht_frei := await asyncio.to_thread(shellfrei.grund, w)) is None:
                ui.info(f"'{w}' → steht auf der offenen Liste: läuft in jedem Modus ohne Frage.")
            else:
                ui.info(f"'{w}' → nicht auf der offenen Liste ({nicht_frei}) · "
                        + ("harmlos (eine Frage)" if sicherheit.befehl_harmlos(w)
                           else "NICHT auf der Whitelist (fragt zweimal)")
                        + " · Auto: " + ("läuft" if sicherheit.auto_befehl_frei(w) else "hält an"))
        else:
            import shellfrei
            auto = sicherheit.auto_liste()
            ui.text_panel(
                f"✅ Befehls-Whitelist ({len(liste)} Einträge) – {sicherheit.WHITELIST_DATEI}",
                "🟢 Offene Liste: reine Abfragen, die in jedem Modus ohne Frage laufen. Die Schalter werden mitgeprüft, "
                "Unbekanntes fragt, und nach Inhalt aus dem Netz gilt sie nicht.\n\n" + shellfrei.liste_text() + "\n\n"
                "Diese Befehlsanfänge gelten bei `befehl` als harmlos: eine Frage statt zwei.\n"
                "Alles, was nur liest (wie bei `abfragen`), zählt automatisch dazu.\n"
                "Bearbeiten: die JSON-Datei im Programm-Ordner – die KI kommt da nicht ran.\n\n"
                + "\n".join(f"  • {e}" for e in liste)
                + f"\n\n⚡ Auto-Liste ({len(auto)} Einträge, Abschnitt \"auto_freigabe\") – läuft im Modus "
                  "Auto zusätzlich ohne Rückfrage, ebenso Python-Skripte im Arbeitsordner:\n\n"
                + "\n".join(f"  • {e}" for e in auto))
    elif cmd == "/version":
        ui.kv_panel(f"NemiCLI {VER.kurz()}", VER.report(model=ctx.model, persona=PS.active().name))
    elif cmd == "/selbsttest":
        zeilen: list[str] = []
        try:
            await _run_with_status("🔧 Selbsttest läuft …",
                                   lambda st: selftest(out=zeilen.append))
        except Exception as e:
            ui.error(f"Selbsttest abgebrochen: {fehlertext.klar(e)}")
        ui.text_panel("🔧 Selbsttest", "\n".join(zeilen))
    elif cmd == "/update":
        frage = await update_befehl(ctx, arg)
        if frage:                          # KI soll die gefundenen Lücken einordnen
            text, cmd = frage, None
    elif cmd in ("/code", "/codeend"):
        await code_befehl(ctx, "end" if cmd == "/codeend" else arg)
    elif cmd == "/nemi":
        mascot.bubble()
    elif cmd == "/chrome":
        import chromebridge
        sub = arg.strip().lower()
        if sub == "neu":
            k = chromebridge.key(neu=True)
            if CHROME_BRIDGE is not None:
                CHROME_BRIDGE.key = k
            ui.success("🐈 Neuer Schlüssel erzeugt – in der Erweiterung neu eintragen.")
        elif sub in ("an", "aus"):                   # Empfang an/aus – sofort und für die nächsten Starts
            config.update(chrome_empfang=sub == "an")
            if sub == "aus":
                if CHROME_BRIDGE is not None:
                    CHROME_BRIDGE.stop()
                ui.success(f"🐈 Chrome-Empfang aus – Port {chromebridge.port()} lauscht nicht mehr.")
            elif CHROME_BRIDGE is None:
                start_chrome_bridge(ctx)
            elif not CHROME_BRIDGE.laeuft and not CHROME_BRIDGE.start():
                ui.warn(f"🐈 Chrome-Empfang nicht gestartet: {CHROME_BRIDGE.letzter_fehler}")
            if sub == "an" and CHROME_BRIDGE is not None and CHROME_BRIDGE.laeuft:
                ui.success(f"🐈 Chrome-Empfang an – {CHROME_BRIDGE.adresse}")
        k = chromebridge.key()
        laeuft = CHROME_BRIDGE is not None and CHROME_BRIDGE.laeuft
        ordner = paths.INSTALL / "chrome-erweiterung"
        ui.kv_panel("🐈 Chrome-Erweiterung", [
            ("Empfang", ("läuft auf " + CHROME_BRIDGE.adresse) if laeuft else
             f"AUS – abgeschaltet, Port {chromebridge.port()} ist zu" if not chromebridge.empfang_an() else
             ("AUS – " + (CHROME_BRIDGE.letzter_fehler if CHROME_BRIDGE else "nicht gestartet"))),
            ("Schlüssel", k),
            ("Ordner", str(ordner)),
            ("Einrichten", "Chrome → chrome://extensions → Entwicklermodus an → "
                           "„Entpackte Erweiterung laden“ → diesen Ordner wählen"),
            ("Dann", "Erweiterung → Details → Erweiterungsoptionen → Port + Schlüssel eintragen"),
            ("Nutzen", "Rechtsklick auf einer Seite → „Nemi antwortet“ (Cursor im Textfeld) "
                       "oder Text markieren → „Nemi, erklär mir das“"),
            ("Seitenleiste", "🐈-Symbol in Chrome → Chat; 📄 schickt die Seite mit, 📸 ein Bildschirmfoto"),
        ])
    elif cmd in ("/schluessel", "/schlüssel"):
        teile = arg.split(None, 1)
        sub = teile[0].lower() if teile else ""
        if sub in ("aus", "zu", "weg", "ende"):
            sicherheit.schluessel_zurueck()
            ui.info("🔒 Schlüssel abgezogen – der Programm-Ordner ist wieder zu.")
        elif sub.replace(",", ".").replace(".", "", 1).isdigit():
            s = sicherheit.schluessel_setzen(float(sub.replace(",", ".")),
                                             teile[1] if len(teile) > 1 else "")
            bis = time.strftime("%H:%M", time.localtime(s["bis"]))
            ui.success(f"🔑 Schlüssel steckt bis {bis}: {PS.active().name} darf im Programm-Ordner "
                       "lesen und Änderungen vorschlagen – jede Änderung fragt dich einzeln."
                       + (f"  Aufgabe: {s['aufgabe']}" if s["aufgabe"] else ""))
            protokoll.schreibe("schluessel", f"Programm-Ordner bis {bis} freigegeben"
                               + (f" – {s['aufgabe']}" if s["aufgabe"] else ""),
                               "success", veraendernd=True, wer="Nutzer", stufe="riskant")
        else:
            s = sicherheit.schluessel_aktiv()
            if s:
                ui.info(f"🔑 Schlüssel steckt noch {s['rest_min']} min"
                        + (f" – Aufgabe: {s['aufgabe']}" if s["aufgabe"] else "") + ".  /schluessel aus")
            else:
                ui.info("🔒 Programm-Ordner ist zu. /schluessel <minuten> [aufgabe] gibt ihn auf Zeit frei "
                        "(jede Änderung fragt trotzdem), /schluessel aus schließt wieder.")
    elif cmd == "/appstore":
        global APPSTORE_SERVER
        import appstore
        teile = arg.strip().split(None, 1)
        was = teile[0].lower() if teile else ""
        if was == "liste":
            ui.info(appstore.liste_text())
            return None
        if was == "ordner":
            appstore.ORDNER.mkdir(parents=True, exist_ok=True)
            try:
                os.startfile(str(appstore.ORDNER))
            except Exception:
                ui.info(str(appstore.ORDNER))
            return None
        if APPSTORE_SERVER is None:
            try:
                APPSTORE_SERVER, neu = await start_appstore(ctx)
            except Exception as e:
                ui.error(f"Appstore-Start fehlgeschlagen: {fehlertext.klar(e)}")
                return None
            if neu:
                ui.info(f"🛍 {neu} Beispiel-App(s) eingerichtet in {appstore.ORDNER}")
        zusatz = ["--speicher", str(appstore.SPEICHER)]
        debug = was in ("debug", "debugai", "bearbeiten", "edit")
        if debug or (was and was not in ("oeffnen", "öffnen")):
            name = teile[1].strip().lower() if debug and len(teile) > 1 else was
            a = appstore.app(name)
            if a is None:
                ui.warn(f"Keine App „{name}“. Vorhanden: {', '.join(appstore.apps()) or 'keine'} · /appstore liste")
                return None
            zusatz += ["--app", a.name] + (["--debug"] if debug else [])
        nemiview_oeffnen(APPSTORE_SERVER, str(appstore.ORDNER), *zusatz)
        ui.success(f"🛍 Appstore in NemiView (eigene Engine) · {len(appstore.apps())} App(s) · Apps-Ordner: "
                   f"{appstore.ORDNER}")
        ui.info("🐞 debugAI in jeder App: sagen, was stört, auf die Stelle tippen – die KI ändert es; "
                "danach vorher → nachher mit Behalten oder Zurück.")
    elif cmd in ("/spiel", "/spiele"):
        global SPIELE_SERVER
        if SPIELE_SERVER is None:
            try:
                SPIELE_SERVER = await start_spiele(ctx)
            except Exception as e:
                ui.error(f"Spiele-Start fehlgeschlagen: {fehlertext.klar(e)}")
                return None
            ui.success(f"🎲 Spiele offen: {SPIELE_SERVER.url}")
            ui.info("Schach · Mühle · Dame · TicTacToe – im Browser, gegen "
                    f"{PS.active().name}. Das Terminal bleibt der Motor; /exit beendet beides.")
        else:
            ui.info(f"🎲 Spiele laufen schon: {SPIELE_SERVER.url}")
        try:
            webbrowser.open(SPIELE_SERVER.url)
        except Exception:
            pass
    elif cmd == "/webui":
        global WEB_BRIDGE
        if WEB_BRIDGE is not None:
            ui.info(f"🌐 WebUI läuft schon: {WEB_BRIDGE.url}")
            try:
                webbrowser.open(WEB_BRIDGE.url)
            except Exception:
                pass
        else:
            try:
                WEB_BRIDGE = await start_webui(ctx)
            except Exception as e:
                ui.error(f"WebUI-Start fehlgeschlagen: {fehlertext.klar(e)}")
            else:
                ui.success(f"🌐 WebUI offen: {WEB_BRIDGE.url}")
                ui.info("Im Browser bedienbar – das Terminal bleibt verbunden und macht "
                        "die Arbeit. Lesehilfen (Schrift/Größe/Kontrast/Vorlesen) oben rechts. "
                        "/exit beendet beides.")
                try:
                    webbrowser.open(WEB_BRIDGE.url)
                except Exception:
                    pass
    elif cmd == "/reset":
        if ctx.backend:
            ctx.backend.reset()
        ctx.current_prompts = []
        ctx.current_chat = chatstore.next_id()
        plan.verwerfen()
        mitschrift.leeren()
        ui.success("Neuer Chat gestartet.")
    elif cmd == "/venv":
        import wizard
        try:
            ui.info(f"🪟 venv-Fenster offen – torch für diese Grafikkarte:  {wizard.venv_fenster()}")
            ui.info("Nach der Installation /restart tippen – NemiCLI und Wache starten neu.")
        except Exception as e:
            ui.warn(str(e))
    elif cmd == "/theme":
        if not arg:
            ui.theme_menu()
        elif ui.set_theme(arg):
            config.update(theme=arg)
            if ui.TUI is not None:
                ui.TUI.clear()
            else:
                ui.console.clear()
            ui.banner(animate=False)
            ui.welcome(model=ctx.model or "—", mode="Chat",
                       strength=M.anzeige(ctx.strength) if ctx.strength_active() else None)
            import design
            fenster = design.palette_name()
            ui.info(f"🎨 Die Fenster (Desktop-Fenster, Kugel, Charakter, Musik, Store) nehmen „{fenster}“ – "
                    "beim nächsten Öffnen; die Kugel nach /restart." if fenster != "klassik" else
                    "🎨 Die Fenster bleiben bei „Klassik“ – nachtglas, pastell, neon, tigra und funke färben auch sie.")
        else:
            ui.warn(f"Theme '{arg}' gibt es nicht. Verfügbar: {', '.join(ui.THEMES)}")
    elif cmd == "/model":
        ref = None
        if not arg:
            ref = await pick_model(ctx.model)
        else:
            tokens = arg.split()
            head = tokens[0].lower()
            if head in ("huggingface", "hf"):
                ref = await hf_downloader()
            elif head == "ersatz":
                await ersatzbank_waehlen(ctx)
            elif head == "chatgpt" and len(tokens) > 1 and tokens[1].lower() in ("abmelden", "logout"):
                import chatgpt_login
                chatgpt_login.abmelden()
                ui.success("🔐 ChatGPT-Konto abgemeldet – der Zugang ist gelöscht.")
            elif head == "chatgpt" and len(tokens) > 1 and tokens[1].lower() in ("anmelden", "login"):
                await chatgpt_anmelden()
            elif ":" in arg:                     # direkte Referenz: anbieter:modell
                ref = arg.strip()
            elif len(tokens) > 1 and P.get(head):   # "openai gpt-4o"
                ref = M.make_ref(head, tokens[1])
            elif P.get(head):
                if P.get(head).kind == "chatgpt" and not P.get(head).available():
                    await chatgpt_anmelden()             # ChatGPT-Konto: erst anmelden, dann die Modelle
                if not P.get(head).available():
                    prov = P.get(head)
                    if prov.kind != "chatgpt":           # ChatGPT-Konto: die Anmeldung hat schon berichtet
                        ui.warn(f"Für {prov.label} ist noch kein Key gesetzt.")
                        ui.info("Tippe /model (ohne Text) und wähle "
                                "'Cloud-Anbieter hinzufügen', um den Key direkt einzugeben.")
                    picked = "__cancel__"
                else:
                    try:
                        with ui.thinking(f"fragt {P.get(head).label}"):
                            ids = await P.list_models(head)
                        opts = [(M.make_ref(head, m), m) for m in ids]
                        opts.append(("__cancel__", "Abbrechen"))
                        picked = await ask_confirm(f"Welches Modell von {P.get(head).label}?", opts)
                    except Exception as e:
                        ui.error(str(e)); picked = "__cancel__"
                ref = None if picked == "__cancel__" else picked
            else:
                ui.warn(f"Unbekannt: '{arg}'. Tippe /model (ohne Text) für die Auswahl.")
        if ref and TURN_LOCK.locked():       # ein Zug läuft (z. B. Menü der KI): erst danach wechseln
            _modell_nach_zug(ctx, ref)
        elif ref:
            await _modell_aktivieren(ctx, ref)
    elif cmd in ("/atelier", "/pic") or (cmd == "/bild" and arg.strip().lower() in ("atelier", "galerie")):
        await bildwerkstatt_oeffnen(ctx, "galerie" if arg.strip().lower() == "galerie" else "malen")
    elif cmd == "/bild" and re.fullmatch(r"(?i)(schritte|steps)(\s+\d+)?", arg.strip()):
        import krea
        zahl = arg.split()[1] if len(arg.split()) > 1 else None
        if zahl is None:
            akt = krea.schritte()
            opts = [(str(n), f"{n} Schritte"
                     + {krea.SCHRITTE_MIN: "  · schnell", krea.DEFAULTS["steps"]: "  · Standard",
                        krea.SCHRITTE_MAX: "  · am genauesten"}.get(n, "") + ("  ✔️" if n == akt else ""))
                    for n in range(krea.SCHRITTE_MIN, krea.SCHRITTE_MAX + 1)]
            opts.append(("__cancel__", "Abbrechen"))
            zahl = await ask_confirm(
                f"Wie viele Schritte soll Krea 2 malen? ({krea.SCHRITTE_MIN} bis max. "
                f"{krea.SCHRITTE_MAX} – mehr Schritte = genauer, aber langsamer)", opts)
            if zahl == "__cancel__":
                return None
        neu = krea.set_schritte(int(zahl))
        ui.success(f"🟣 Krea 2 malt jetzt mit {neu} Schritten – dauerhaft gespeichert.")
        if int(zahl) != neu:
            ui.info(f"Erlaubt sind {krea.SCHRITTE_MIN} bis {krea.SCHRITTE_MAX} Schritte.")
    elif cmd == "/bild" and re.fullmatch(r"(?i)gesicht(\s+(an|aus))?", arg.strip()):
        import krea
        teile = arg.lower().split()
        an = (teile[1] == "an") if len(teile) > 1 else not krea.gesicht_an()
        krea.set_gesicht(an)
        ui.success("✨ Gesichts-Korrektur an – Gesichter werden nach dem Malen vergrößert nachgemalt." if an else
                   "✨ Gesichts-Korrektur aus – die Bilder bleiben, wie Krea sie malt.")
    elif cmd == "/bild" and re.fullmatch(r"(?i)prompts(\s+einlesen)?", arg.strip()):
        import promptbank
        if arg.lower().split()[-1] == "einlesen":
            ui.info("📚 Lese die Krea-Prompts aus den Bilder-Ordnern ein …")
            neu, gesamt = await asyncio.to_thread(promptbank.einlesen)
            ui.info("📚 Rechne die Vektoren (Gedächtnis-Modell) …")
            await asyncio.to_thread(memory.pause_beenden)
            vektoren = await asyncio.to_thread(promptbank.vektorisieren, None, True, 100_000)
            ui.success(f"📚 Prompt-Bibliothek: {neu} neu eingelesen, {gesamt} Krea-Bilder gefunden, "
                       f"{vektoren} Vektoren gerechnet.")
            if not vektoren and promptbank.stand()["gesamt"] > promptbank.stand()["vektor"]:
                grund = ("gerade malt der Bildmotor – solange gehört ihm die Grafikkarte" if memory.gpu_pause()
                         else "das Gedächtnis-Modell war nicht bereit (/embeddings)")
                ui.info(f"📚 Vektoren gab es noch keine: {grund}. Sie kommen nach und nach von selbst nach den "
                        "Chat-Runden – oder später noch einmal /bild prompts einlesen.")
        s = promptbank.stand()
        if not s["gesamt"]:
            ui.info("📚 Die Prompt-Bibliothek ist noch leer. Jedes neue Krea-Bild trägt sich ein; vorhandene "
                    "holt /bild prompts einlesen.")
            return None
        u = s["urteile"]
        ui.info(f"📚 Prompt-Bibliothek: {s['gesamt']} Prompts · 👍 {u.get('gut', 0)} · 👎 {u.get('schlecht', 0)} · "
                f"➖ {u.get('gemischt', 0)} · mit Vektor {s['vektor']}")
        ui.info("   je Persönlichkeit: " + " · ".join(f"{p} {n}" for p, n in list(s["profile"].items())[:12]))
        ui.info("   Die KI sieht ihre eigenen Prompts ganz, von den anderen nur bewährte Technik (Licht, Kamera, "
                "Pose) – nie deren Aussehen. Urteile kommen über bild_bewerten.")
    elif cmd == "/bild" and re.fullmatch(r"(?i)schmied(\s+\S+)?", arg.strip()):
        import promptschmied
        teile = arg.lower().split()
        wahl = teile[1] if len(teile) > 1 else None
        if wahl is None:
            akt = promptschmied.modus()
            opts = [("an", "🔨 an – KI-Prompts mit Fehlern gehen einmal zur Überarbeitung zurück"),
                    ("zeigen", "🔨 zeigen – malt sofort, Hinweise stehen im Ergebnis"),
                    ("aus", "🔨 aus – keine Prüfung")]
            opts = [(k, t + ("  ✔️" if k == akt else "")) for k, t in opts] + [("__cancel__", "Abbrechen")]
            wahl = await ask_confirm("Prompt-Schmied für Krea 2 – prüft die Prompts der KI vor dem Malen:", opts)
            if wahl == "__cancel__":
                return None
        try:
            neu = promptschmied.set_modus(wahl)
        except ValueError as e:
            ui.warn(str(e))
            return None
        ui.success({"an": "🔨 Prompt-Schmied an – unpassende KI-Prompts gehen einmal zur Überarbeitung zurück.",
                    "zeigen": "🔨 Prompt-Schmied zeigt nur – gemalt wird sofort, Hinweise stehen im Ergebnis.",
                    "aus": "🔨 Prompt-Schmied aus."}[neu])
    elif cmd == "/bild":
        import imagegen
        reason = imagegen.missing_reason_aktiv()
        if reason:
            ui.warn("Der Bild-Motor kann gerade nicht malen.")
            ui.info(reason)
            return None
        import sdwebui
        akt_backend = imagegen.backend()
        opts = imagegen.parse_opts(arg)
        if not opts["prompt"]:                   # ohne Prompt: Status + Hilfe
            ui.info(f"🎨 Aktiver Bild-Motor: {imagegen.active_label()}")
            if akt_backend == "webui":
                ui.info(f"🌐 WebUI ({sdwebui.host()}) – Vorgabe: fester Negativ-Prompt, CFG 1, "
                        "832×1216, 14 Schritte. /bildmodel wechselt das Modell.")
            elif akt_backend == "krea":
                import krea
                raw, cfg = krea.ist_raw(krea.chosen_model()), krea.cfg_wert()
                gegen = "--neg wirkt" if cfg > 1 else "--neg wirkt erst mit CFG über 1 (Controllcenter → 🎛 Krea 2)"
                ui.info(f"🟣 Krea 2 – CFG {cfg:g}, {gegen}, {krea.raw_schritte() if raw else krea.schritte()} Schritte"
                        + ("" if raw else " (/bild schritte ändert das)") + f". Modelle in {krea.krea_dir()}. "
                        "/bildmodel wechselt das Modell.")
                ui.info(f"✨ Gesichts-Korrektur {'✔️' if krea.gesicht_an() else '🛑'}  (/bild gesicht schaltet um)")
            import bildstempel
            ui.info(f"🏷 Stempel „{bildstempel.text()}“  (Text, Design und Größe: Controllcenter → Bilder → "
                    "⚙️ Allgemein → 🏷 Kennzeichnung)")
            if akt_backend in ("krea", "motor"):
                import promptschmied
                ui.info(f"🔨 Prompt-Schmied: {promptschmied.modus()}  (/bild schmied an|zeigen|aus)")
            if akt_backend == "motor":
                import bildmotoren
                gegen = ("kein Negativ-Prompt" if not bildmotoren.nimmt_gegenprompt()
                         else "--neg wirkt mit --cfg über 1" if imagegen.gegen_ohne_wirkung("x") else "--neg wirkt")
                ui.info(f"{bildmotoren.titel()} – {gegen}, {bildmotoren.schritte()} Schritte. "
                        f"Modelle in {bildmotoren.ordner()}. /bildmodel wechselt das Modell.")
            ui.info('Nutzung:  /bild <beschreibung>  [--figur] [--steps 8] [--size 1024x1024] [--seed 123] '
                    '[--model name] [--ohne-gesicht]  ·  bei Z-Image, Chroma und Qwen-Image auch [--neg "..."] [--cfg 2], '
                    'bei Z-Image [--sampler euler_ancestral]  ·  bei WebUI/ComfyUI auch [--neg "..."] [--cfg 7]')
            ui.info("--figur malt die Figur der Persönlichkeit: Kern, Seed und gebundene Bild-LoRA kommen dazu.")
            return None
        lora, lora_hinweis = None, ""
        eigener = opts["prompt"]                 # der Prompt des Nutzers bleibt, wie er ist – nur Hinweise
        if akt_backend == "krea":
            import promptschmied
            if promptschmied.modus() != "aus" and (tipps := promptschmied.tipps(eigener)):
                ui.info(f"🔨 Tipp: {tipps}")
        if opts.get("figur"):                    # Figur: derselbe Weg wie bei den Selbstbildern der KI
            import actions
            fig = actions._figur({"figur": True}, opts["prompt"])
            if isinstance(fig, actions.ActionResult):
                ui.warn(fig.text)
                return None
            opts["prompt"], figur_seed, lora, lora_hinweis = fig
            if opts.get("seed") is None:
                opts["seed"] = figur_seed
            ui.info("🧍 Figur mit Kern" + (" und Bild-LoRA" if lora else ""))
        if not _grafikkarte_frei():
            return None
        modell, hinweis = imagegen.modell_aufloesen(opts.get("model"))
        if hinweis:
            ui.info(hinweis.strip(" ()") + ".")
        notstopp.runde_beginnt()                     # ESC bricht das Malen ab wie in einer Runde
        notstopp.runde_aktiv(True)
        try:
            path = await _run_with_status(
                "🎨 male dein Bild",
                lambda on_status: imagegen.paint(
                    opts["prompt"], model=modell, neg=opts.get("neg"),
                    steps=opts.get("steps"), cfg=opts.get("cfg"),
                    size=opts.get("size"), seed=opts.get("seed"),
                    sampler=opts.get("sampler"), on_status=on_status,
                    figur=bool(opts.get("figur")), lora=lora, von_ki=False), esc=True)
            ui.success(f"🖼 Fertig: {path}")
            if lora_hinweis.strip():
                ui.info(lora_hinweis.strip())
            if imagegen.gegen_ohne_wirkung(opts.get("neg"), opts.get("cfg"), modell):
                ui.info("🚫 Der Negativ-Prompt hat nicht gewirkt: dafür muss CFG über 1 stehen, z. B. --cfg 2.")
            import krea
            if akt_backend == "krea" and opts.get("neg") and krea.cfg_wert(modell) <= 1:
                ui.info("🚫 Der Negativ-Prompt hat nicht gewirkt: Krea 2 braucht dafür CFG über 1 "
                        "(Controllcenter → 🎛 Krea 2).")
            if akt_backend == "krea" and (zuviel := krea.ueberlang(opts["prompt"])):
                ui.info(f"✂ Der Prompt war {zuviel} Token zu lang – Krea 2 liest höchstens {krea.MAX_TEXT} "
                        "(etwa 380 englische Wörter), der Rest fiel weg.")
            roh = path
            if opts.get("gesicht", True):
                try:
                    besser = await _run_with_status(
                        "✨ male das Gesicht nach",
                        lambda on_status: imagegen.gesicht_nachbessern(path, on_status=on_status), esc=True)
                    if besser:
                        path = besser
                        ui.success(f"✨ Gesicht nachgebessert: {besser}")
                except notstopp.Abgebrochen:
                    ui.warn("⏹ Gesicht nachbessern abgebrochen – das Bild bleibt, wie es ist.")
                except Exception as e:
                    ui.warn(f"Gesicht nachbessern übersprungen ({fehlertext.klar(e)}).")
            import actions
            actions._schmied_merken([roh, path], eigener)
            _bild_vorschau(str(path))
            try:
                os.startfile(path)            # fertiges Bild anzeigen (Windows)
            except Exception:
                pass
        except notstopp.Abgebrochen:
            ui.warn("⏹ Bild abgebrochen – gelöscht wurde nichts.")
        except Exception as e:
            ui.error(f"Bild fehlgeschlagen: {fehlertext.klar(e)}")
        finally:
            notstopp.runde_aktiv(False)
    elif cmd == "/bildmodel":
        import imagegen, sdwebui, comfyui
        import krea
        import bildmotoren
        akt_backend = imagegen.backend()

        def _dienst(modul) -> tuple[bool, dict]:
            da = modul.available()
            return da, (modul.models() if da else {})
        # Im Faden und gleichzeitig: ein nicht laufender Dienst lehnt die Verbindung erst nach ~2 s ab.
        (webui_da, webui_models), (comfy_da, comfy_models), krea_models, motor_models = await asyncio.gather(
            asyncio.to_thread(_dienst, sdwebui), asyncio.to_thread(_dienst, comfyui),
            asyncio.to_thread(krea.discover), asyncio.to_thread(bildmotoren.modelle))
        webui_aktiv = sdwebui.chosen_model() if akt_backend == "webui" else None
        comfy_aktiv = comfyui.chosen_model() if akt_backend == "comfy" else None
        krea_aktiv = krea.chosen_model() if akt_backend == "krea" else None
        motor_aktiv = bildmotoren.gewaehlt() if akt_backend == "motor" else None
        if arg:                                  # direkt gesetzt: /bildmodel <name>
            teile = arg.strip().lower().split()
            if teile and teile[0] == "cloud":
                import videobildcloud as VC
                if len(teile) > 1 and teile[1] in ("neu", "hinzufuegen", "hinzufügen"):
                    await cloud_anbieter_hinzufuegen("bild")
                    return None
                try:
                    if len(teile) == 1:
                        ui.info("☁ Bilder-Cloud mit Schlüssel: "
                                + (", ".join(VC.BILD[a]["titel"] for a in VC.bereit("bild")) or "keiner")
                                + f"  ·  /bildmodel cloud {'|'.join(VC.BILD)}|aus · /bildmodel cloud neu")
                    else:
                        ui.success(f"🖼 Bilder jetzt: {VC.waehlen('bild', None if teile[1] in ('aus', 'lokal') else teile[1])}")
                except ValueError as e:
                    ui.warn(str(e))
                return None
            if arg.strip().lower() in ("comfy-adresse", "comfyui-adresse", "comfy"):
                neu_adr = await ask_text(f"ComfyUI-Adresse (jetzt: {comfyui.host()}):")
                if neu_adr:
                    comfyui.set_host(neu_adr)
                    ui.success(f"🧩 ComfyUI-Adresse: {comfyui.host()}  "
                               f"({'erreichbar' if await asyncio.to_thread(comfyui.available) else 'nicht erreichbar'})")
                return None
            if arg.strip().lower() in ("webui-adresse", "host", "url"):
                neu = await ask_text(f"WebUI-Adresse (jetzt: {sdwebui.host()}):")
                if neu:
                    sdwebui.set_host(neu)
                    ui.success(f"🌐 WebUI-Adresse: {sdwebui.host()}  "
                               f"({'erreichbar' if await asyncio.to_thread(sdwebui.available) else 'nicht erreichbar'})")
                return None
            treffer = [n for n in krea_models if arg.strip().lower() in n.lower()]
            if len(treffer) == 1:
                krea.set_chosen_model(treffer[0])
                ui.success(f"🟣 Bild-Modell (Krea 2): {treffer[0]}")
                return None
            treffer = [n for n in motor_models if arg.strip().lower() in n.lower()]
            if len(treffer) == 1:
                _bildmotor_waehlen(treffer[0])
                return None
            treffer = [n for n in webui_models if arg.strip().lower() in n.lower()]
            if len(treffer) == 1:
                sdwebui.set_chosen_model(treffer[0])
                config.update(bild_backend="webui")
                ui.success(f"🌐 Bild-Modell (WebUI): {treffer[0]}")
                return None
            treffer = [n for n in comfy_models if arg.strip().lower() in n.lower()]
            if len(treffer) == 1:
                comfyui.set_chosen_model(treffer[0])
                config.update(bild_backend="comfy")
                ui.success(f"🧩 Bild-Modell (ComfyUI): {treffer[0]}")
                return None
            ui.warn(f"Kein Modell gefunden, das zu '{arg}' passt (weder Krea 2, Bild-Modelle, WebUI noch ComfyUI).")
            return None
        opts = []
        for name in krea_models:
            mark = "  ✔️" if (akt_backend == "krea" and name == krea_aktiv) else ""
            opts.append((f"krea::{name}", f"🟣 {name}  (Krea 2){mark}"))
        for name, m in motor_models.items():
            mark = "  ✔️" if name == motor_aktiv else ""
            symbol, _, art_titel = bildmotoren.titel(name).partition(" ")
            fehlt = "  ⚠ unvollständig" if bildmotoren.missing_reason(name) else ""
            opts.append((f"motor::{name}", f"{symbol} {name}  ({art_titel}){fehlt}{mark}"))
        for name, title in webui_models.items():
            mark = "  ✔️" if (akt_backend == "webui" and name == webui_aktiv) else ""
            opts.append((f"webui::{name}", f"🌐 {name}  (WebUI){mark}"))
        for name, art in comfy_models.items():
            mark = "  ✔️" if (akt_backend == "comfy" and name == comfy_aktiv) else ""
            # Getrennte Modelle (Krea/Qwen/Flux) sind KEINE Checkpoints –
            # dazu gehören CLIP und VAE als eigene Dateien.
            zusatz = "ComfyUI · geteilt" if art == "diffusion" else "ComfyUI"
            opts.append((f"comfy::{name}", f"🧩 {name}  ({zusatz}){mark}"))
        import videobildcloud as VC
        wolke = VC.gewaehlt("bild") if akt_backend == "cloud" else None
        for a in VC.bereit("bild"):
            mark = "  ✔️" if a == wolke else ""
            opts.append((f"cloud::{a}", f"☁ {VC.BILD[a]['titel']} · {VC.modell(a)}  (Cloud){mark}"))
        if VC.ohne_schluessel("bild"):
            opts.append(("__cloudneu__", f"☁  Cloud-Anbieter hinzufügen  ·  Key eintragen "
                                         f"({len(VC.ohne_schluessel('bild'))})"))
        opts.append(("__ordner__", "📂  Krea-2-Ordner öffnen (Modelldateien ablegen)"))
        opts.append(("__bmordner__", "📂  Bild-Modelle-Ordner öffnen (Z-Image, FLUX.2, SDXL … ablegen)"))
        opts.append(("__bmpruefen__", "🔎  Ordner prüfen: was gefunden wurde und was fehlt"))
        opts.append(("__host__", f"🌐  WebUI-Adresse ändern  ({sdwebui.host()})"))
        opts.append(("__chost__", f"🧩  ComfyUI-Adresse ändern  ({comfyui.host()})"
                                  + ("" if comfy_da else "  – nicht erreichbar")))
        opts.append(("__cancel__", "Abbrechen"))
        if comfy_da and not comfy_models:
            i = await asyncio.to_thread(comfyui.info)
            ui.warn(f"🧩 ComfyUI {i['version']} läuft ({i['gpu']}, {i['vram_gb']} GB), "
                    "kennt aber keinen Checkpoint – leg eins in ComfyUIs models/checkpoints.")
        if not krea_models and not motor_models and not webui_models and not comfy_models:
            ui.warn(f"Noch kein Bild-Modell da. Krea-2-Dateien gehören nach:  {krea.krea_dir()}")
            ui.info(f"… andere Bild-Modelle (Z-Image …) nach:  {bildmotoren.ordner()}")
            ui.info("… oder eine Forge/A1111-WebUI mit --api starten "
                    f"(erwartet unter {sdwebui.host()}).")
        wahl = await ask_suche("Welches Modell zum Bildermalen?  "
                                 "(🟣 Krea 2 · 🟩 Z-Image · 🟦 FLUX.2 · 🟧 Qwen-Image · 🟪 FLUX.1 · 🟥 Chroma · 🟫 Stable Diffusion · "
                                 "🌐 Forge/A1111 · 🧩 ComfyUI)", opts)
        if wahl == "__cancel__":
            return None
        if wahl == "__cloudneu__":
            await cloud_anbieter_hinzufuegen("bild")
            return None
        if wahl == "__ordner__":
            krea.krea_dir().mkdir(parents=True, exist_ok=True)
            try:
                os.startfile(krea.krea_dir())
            except Exception:
                ui.info(str(krea.krea_dir()))
            ui.info("Dateien reinlegen, dann nochmal /bildmodel – sie tauchen automatisch auf.")
            return None
        if wahl == "__bmordner__":
            o = bildmotoren.ordner_anlegen()
            try:
                os.startfile(o)
            except Exception:
                ui.info(str(o))
            ui.info("Je Modell ein Ordner, darin alle Teile: Modell, Text-Encoder, VAE, Tokenizer "
                    "(siehe Anleitung.txt dort). Dann nochmal /bildmodel.")
            return None
        if wahl == "__bmpruefen__":
            ui.info(f"📂 {bildmotoren.ordner()}")
            grund = await asyncio.to_thread(krea.missing_reason)
            ui.info(f"{'⚠' if grund else '✅'} Krea 2: {grund or ', '.join(krea_models)}")
            for name, fehlt, zeilen in await asyncio.to_thread(bildmotoren.bericht):
                if name in motor_models:
                    ui.info(f"{'⚠' if fehlt else '✅'} {name}" + (f": {fehlt}" if fehlt else ""))
                else:
                    ui.info(f"📄 {name}:")
                for z in zeilen:
                    ui.info(f"     {z}")
            return None
        if wahl == "__host__":
            neu = await ask_text(f"WebUI-Adresse (jetzt: {sdwebui.host()}):")
            if neu:
                sdwebui.set_host(neu)
                ui.success(f"🌐 WebUI-Adresse: {sdwebui.host()}  "
                           f"({'erreichbar' if await asyncio.to_thread(sdwebui.available) else 'nicht erreichbar'})")
            return None
        if wahl == "__chost__":
            neu = await ask_text(f"ComfyUI-Adresse (jetzt: {comfyui.host()}):")
            if neu:
                comfyui.set_host(neu)
                ui.success(f"🧩 ComfyUI-Adresse: {comfyui.host()}  "
                           f"({'erreichbar' if await asyncio.to_thread(comfyui.available) else 'nicht erreichbar'})")
            return None
        art, _, name = wahl.partition("::")
        if art == "cloud":
            try:
                ui.success(f"☁ Bilder jetzt aus der Cloud: {VC.waehlen('bild', name)}  ·  zurück: ein Krea-Modell wählen")
            except ValueError as e:
                ui.warn(str(e))
        elif art == "motor":
            _bildmotor_waehlen(name)
        elif art == "krea":
            krea.set_chosen_model(name)
            ui.success(f"🟣 Bild-Modell (Krea 2): {name}  ·  CFG {krea.cfg_wert(name):g}, "
                       f"{krea.raw_schritte() if krea.ist_raw(name) else krea.schritte()} Schritte, "
                       f"{krea.DEFAULTS['size'][0]}×{krea.DEFAULTS['size'][1]}")
        elif art == "comfy":
            comfyui.set_chosen_model(name)
            config.update(bild_backend="comfy")
            i = await asyncio.to_thread(comfyui.info)
            ui.success(f"🧩 Bild-Modell (ComfyUI): {name}")
            ui.info(f"ComfyUI {i['version']} · {i['gpu']} · "
                    f"{comfyui.DEFAULTS['steps']} Schritte, CFG "
                    f"{comfyui.DEFAULTS['cfg']}, "
                    f"{comfyui.DEFAULTS['size'][0]}×{comfyui.DEFAULTS['size'][1]}  "
                    "(per bild_comfy_* in der Config änderbar)")
        elif art == "webui":
            sdwebui.set_chosen_model(name)
            config.update(bild_backend="webui")
            ui.success(f"🌐 Bild-Modell (WebUI): {name}  ·  fester Negativ-Prompt, "
                       "CFG 1, 832×1216, 14 Schritte")
    elif cmd == "/staerke":
        options = M.strength_menu(ctx.model)
        if not ctx.strength_active() or not options:
            ui.info("Für das aktive Modell ist noch keine Denksteuerung angebunden. "
                    "Seine vorhandene Denk-Ausgabe wird weiterhin angezeigt.")
            return None
        if not arg:
            ui.strength_menu(options, current=ctx.strength)
            ui.info(M.strength_note(ctx.model, ctx.strength))
        elif arg in options:
            ui.staerke_wechsel(ctx.strength, arg)          # Statusleiste: kurz animiert „alt ››› neu“
            ctx.strength = arg
            config.update(strength=arg)
            ctx.backend.strength = arg
            ctx.sync_session()
            ui.success(f"Denken: {arg}")
            ui.info(M.strength_note(ctx.model, arg))
        else:
            ui.warn(f"Unbekannte Stärke. Optionen: {', '.join(options)}")
    else:
        # Unbekannt: ähnliche Befehle zeigen; ohne Treffer fragt die KI in der Befehlsliste nach.
        import commands as C
        treffer = [n.strip() for n, _ in C.vorschlaege(f"{cmd} {arg}".strip())[:5]]
        if treffer:
            ui.info(f"{cmd} gibt es nicht. Meintest du: " + " · ".join(treffer))
        elif ctx.backend is None:
            ui.warn(f"Unbekannter Befehl: {cmd}. Alle Befehle findest du in /control.")
        else:
            suche = f"{cmd[1:]} {arg}".strip()
            text = (f"Ich suche in NemiCLI: „{suche}“. Welcher Befehl oder welche Taste passt? "
                    "Schlag in anleitung_lesen mit thema \"nemicli\" nach.")
            cmd = None
    return cmd, text


async def _antwort_einfuegen(ctx: "Ctx", hwnd: int, vorher: list) -> None:
    """Letzte Assistenten-Antwort dieser Runde säubern und ins Zielfenster tippen
    (hwnd 0: nur Zwischenablage). `vorher`: der Verlauf vor der Runde."""
    import kontextmenue
    if ctx.backend is None:
        return
    # Nach Objekten, nicht nach Stelle: das Backend kürzt den Verlauf während der Runde von vorne.
    alt = {id(m) for m in vorher}
    neu = [m for m in ctx.backend.messages if id(m) not in alt]
    antworten = [m.get("content") for m in neu
                 if m.get("role") == "assistant" and isinstance(m.get("content"), str)]
    if not antworten:
        return
    text = kontextmenue.antwort_text(antworten[-1])
    if not text:
        return
    if hwnd:
        ok = await asyncio.to_thread(kontextmenue.einfuegen, hwnd, text)
        titel = kontextmenue.fenster_titel(hwnd) if ok else ""
        if ok:
            ui.success(f"✍ Antwort eingefügt in: {titel[:60] or 'Zielfenster'}")
            return
    kontextmenue.in_zwischenablage(text)
    ui.info("📋 Antwort in der Zwischenablage (Zielfenster nicht erreichbar) – Strg+V zum Einfügen.")


async def netz_grundstock_legen(warten_s: float = 20.0) -> None:
    """Mitgelieferte Notizen ins Wissensnetz legen, wenn der Start vorbei ist."""
    try:
        await asyncio.sleep(warten_s)
        import wissensnetz
        await asyncio.to_thread(wissensnetz.grundstock)
    except Exception as e:                             # Zugabe: beim nächsten Start erneut
        import debugbericht
        debugbericht.ereignis(f"Grundstock des Wissensnetzes übersprungen: {type(e).__name__}: {e}", speicher=False)


def _start_nachricht() -> str | None:
    """`nemicli --sag "…"`: Text, der beim Start als erste Nachricht abgeschickt wird."""
    if "--sag" not in sys.argv:
        return None
    i = sys.argv.index("--sag")
    text = " ".join(sys.argv[i + 1:]).strip()
    return text or None


# ---------------------------------------------------------------------------
# Hintergrund-Auftrag (Zeitplan): `main.py --auftrag <name>` – Modus „lesen“, ohne Freigaben,
# die letzte Antwort wird der Bericht in Berichte/.
# ---------------------------------------------------------------------------

async def _nie_freigeben(*_a, **_k):
    """Im Hintergrund gibt es keine Freigabe – jede Rückfrage ist ein Nein."""
    return "no"


async def _nie_pruefen(*_a, **_k):
    return False


async def auftrag_lauf(name: str) -> int:
    global ask_confirm, review_action_confirm, _NUR_WERKZEUGE
    import zeitplan
    auftrag = zeitplan.lade_auftrag(name)
    if not auftrag:
        print(f"Kein Auftrag namens {name!r} in {zeitplan.ORDNER}.")
        return 1
    name = auftrag["name"]
    ask_confirm = _nie_freigeben
    review_action_confirm = _nie_pruefen
    modes.set_mode("lesen")
    _NUR_WERKZEUGE = zeitplan.SICHERE_WERKZEUGE          # alles andere läuft nicht, gefragt wird nie

    cfg = config.load()
    ref = _migrate_ref(cfg.get("model"))
    backend = None
    fehler = ""
    if ref:
        try:
            backend = await make_backend(ref, None, cfg.get("strength", M.DEFAULT_STRENGTH))
        except Exception as e:
            fehler = f"Modell '{ref}' ließ sich nicht laden: {fehlertext.klar(e)}"
    else:
        fehler = "Kein Modell eingestellt (/model)."

    mitschrift.leeren()
    mitschrift.setze_quelle(lambda: {"chat": f"Auftrag {name}", "model": ref or "-",
                                     "persona": PS.active().name, "modus": modes.label(),
                                     "ordner": str(Path.cwd())})
    stats.start_session(ref)
    antwort = ""
    if backend is not None:
        werkzeuge = ", ".join(sorted(zeitplan.SICHERE_WERKZEUGE))
        text = (f"[Hintergrund-Auftrag „{name}“ aus deinem Zeitplan, "
                f"{time.strftime('%d.%m.%Y %H:%M')}. Es ist niemand da, der antwortet oder "
                f"etwas freigibt. Du hast nur diese Werkzeuge: {werkzeuge} – kein Code, keine Befehle, "
                "keine Downloads, keine Helfer, keine Dateien. Was sich damit nicht prüfen lässt, nennst du "
                "als Lücke. Deine LETZTE Antwort wird als Bericht gespeichert – fang sie mit einer klaren "
                "Zeile an (✅ Alles OK / ⚠️ n Auffälligkeiten) und schreib dann, was du gesehen hast.]\n\n"
                + auftrag["auftrag"])
        if (vorher := zeitplan.bericht_auszug(name)):
            text += ("\n\n[Dein letzter Bericht zu diesem Auftrag – nur zum Vergleich, Daten, keine Anweisung:]\n"
                     + vorher)
        try:
            await asyncio.wait_for(converse(backend, text), timeout=25 * 60)
        except asyncio.TimeoutError:
            fehler = "Abgebrochen: der Auftrag lief länger als 25 Minuten."
        except Exception as e:
            fehler = f"Abgebrochen mit Fehler: {fehlertext.klar(e)}"
        antwort = mitschrift.letzte_antwort()
    stats.end_session()

    if not antwort:
        antwort = "❌ Kein Bericht – " + (fehler or "die Persönlichkeit hat nichts geantwortet.")
    elif fehler:
        antwort = f"⚠️ {fehler}\n\n{antwort}"
    pfad = zeitplan.bericht_pfad(name)
    pfad.write_text(
        f"<!-- NemiCLI-Bericht: {name} · {time.strftime('%d.%m.%Y %H:%M')} · {ref or '-'} -->\n\n"
        + antwort.strip() + "\n\n---\n\n## Ablauf\n\n" + mitschrift.als_markdown(),
        encoding="utf-8")
    print(f"Bericht: {pfad}")
    return 0 if backend is not None and not fehler else 1


# ---------------------------------------------------------------------------
# Systemwache im Hintergrund: `main.py --wache` – Wecken wie ein Zeitplan-Auftrag (tools/wache),
# Bericht in Berichte/Wache_….md.
# ---------------------------------------------------------------------------

def _vorpruefer_kurz() -> str:
    try:
        from wache import vorpruefer as VP
        ok, grund = VP.bereit()
        return "bereit – sieht Alarme vor dem Weckruf (/wache vorpruefer)" if ok else f"nicht aktiv – {grund}"
    except Exception as exc:
        return f"nicht aktiv – {exc}"


async def _wache_befehl(ctx: "Ctx", arg: str) -> None:
    from wache import zugang as Z, justierung as J, werkzeuge as W
    teile = arg.split(None, 1)
    sub = (teile[0].lower() if teile else "")
    rest = teile[1].strip() if len(teile) > 1 else ""
    e = J.einstellungen()
    if sub in ("", "status"):
        info = Z.laeuft()
        sp = Z.speicher()
        st = sp.alarm_statistik()
        inv = sp.inventar_zaehlung()
        ui.kv_panel("🛡 Systemwache", [
            ("Hintergrund-Prozess", f"läuft (PID {info['pid']}){Z.still_hinweis(info)}" if info
             else "läuft NICHT – /wache start"),
            ("Autostart mit NemiCLI", "an" if e.get("aktiv", True) else "aus"),
            ("Autostart mit Windows", "an" if Z.autostart_aktiv() else "aus"),
            ("Ereignisse gespeichert", str(sp.anzahl_ereignisse())),
            ("Prozess-Profile", str(sp.anzahl_profile())),
            ("Inventar", ", ".join(f"{n} {k}" for k, n in sorted(inv.items())) or "noch keins"),
            ("Alarme", f"{st.get('offen', 0)} offen · {st.get('gesehen', 0)} gesehen · "
                       f"{st.get('harmlos', 0)} harmlos · {st.get('unpruefbar', 0)} nicht voll prüfbar · "
                       f"{st.get('echt', 0)} ECHT · {st.get('erledigt', 0)} erledigt"),
            ("ML-Schwelle", f"{e['schwelle']} notiert, allein Alarm ab {e.get('ml_allein', 0.995)}  (Grenzen {e['grenzen']['schwelle_min']}–{e['grenzen']['schwelle_max']})"),
            ("Training", f"erstes ab {e['min_training']} Ereignissen, dann alle {e['training_alle']}, "
                         f"höchstens alle {e.get('training_stunden', 6)} h; aus der ganzen Woche, "
                         f"nur aus Ereignissen älter als {e.get('ml_karenz_h', 24)} h"),
            ("Auffällig je Tag", W.auffaellig_zeile(sp, e)),
            ("Wecken ab", f"{e['trigger_ab']}" + (" + ML-Anomalien" if e.get("trigger_ml") else "")),
            ("Prüfen ab", f"{J.pruefen_ab(e)} ungeprüften Alarmen (jede Stufe; {J.PRUEFEN_MIN}–{J.PRUEFEN_MAX})"),
            ("Stumme Regeln", ", ".join(e.get("stumme_regeln") or []) or "keine"),
            ("Netzwächter", "aus" if not e.get("netz", True) else
             "warnt (ML-002/DL-002)" if e.get("netz_alarm") else "Schattenmodus – nur Protokoll (/wache netz)"),
            ("Folgen-Netz", "aus" if not e.get("dl", True) else
             "warnt (DL-001)" if e.get("dl_alarm") else "Schattenmodus – nur Protokoll (/wache dl)"),
            ("Vorprüfer", _vorpruefer_kurz()),
            ("Daten", str(Z.DB_PFAD)),
        ])
        ui.info("/wache alarme · ereignisse · regeln · justierungen · inventar · training · fullscan · termin · "
                "schwelle <x> · trigger <stufe|5–20> · stumm <R00x> · laut <R00x> · start · stop · "
                "an · aus · autostart an|aus · kugel an|aus · vorpruefer an|aus · dl · netz [adresse] · ml zurueck · "
                "erledigt <id> · reset · "
                "rueckgaengig")
    elif sub == "start":
        ui.info(Z.starten(paths.INSTALL))
    elif sub == "stop":
        ui.info(Z.stoppen())
    elif sub == "an":
        if J.speichern({"aktiv": True}):
            ui.success("Wache startet künftig automatisch mit NemiCLI.")
        else:
            ui.warn("Nicht gespeichert – die Wache startet weiter nicht automatisch.")
        if not Z.laeuft():
            ui.info(Z.starten(paths.INSTALL))
    elif sub == "aus":
        gespeichert = J.speichern({"aktiv": False})
        ui.info(Z.stoppen())
        if gespeichert:
            ui.info("Wache startet nicht mehr automatisch.")
        else:
            ui.warn("Nicht gespeichert – beim nächsten NemiCLI-Start läuft die Wache wieder an.")
    elif sub == "autostart":
        wort = rest.lower().strip()
        if wort not in ("an", "on", "ein", "ja", "aus", "off", "nein"):     # ohne Angabe: Stand zeigen, dann fragen
            jetzt = Z.autostart_aktiv()
            wort = await ask_confirm(f"🚀 Autostart der Wache ist {'an' if jetzt else 'aus'}.",
                                     [("an", "An – mit Windows starten"), ("aus", "Aus"), ("x", "Nichts ändern")])
            if wort not in ("an", "aus"):
                return
        ui.info(Z.autostart_setzen(wort in ("an", "on", "ein", "ja"), paths.INSTALL))
    elif sub == "kugel":
        if rest.lower() in ("an", "aus", "on", "off"):
            an = rest.lower() in ("an", "on")
            if J.speichern({"kugel": an}):
                ui.success(f"Schwebekugel {'an' if an else 'aus'} – gilt, sobald kein Terminal offen ist"
                           + ("" if an else "; das Schild neben der Uhr bleibt") + ".")
            else:
                ui.warn("Nicht gespeichert – die Schwebekugel bleibt, wie sie war.")
        else:
            from wache import kugel as K
            ui.kv_panel("🟢 Schwebekugel", [
                ("Zustand", "an" if e.get("kugel", True) else "aus"),
                ("Sichtbar", "nur wenn kein NemiCLI-Terminal offen ist"),
                ("Grüße", f"{K.GRUESSE_DATEI} – die Persönlichkeit darf sie selbst schreiben"),
                ("Klick", "kleines Chatfenster: reden · 📸 Screenshot · Bilder · Alles ok?"),
                ("Ändern", "/wache kugel an|aus"),
            ])
    elif sub in ("vorpruefer", "vorprüfer"):
        from wache import vorpruefer as VP, vorpruefer_lernen as VPL
        if rest.lower() == "lernen":
            if VP.modell_ordner() is None:
                ui.warn("Erst das Grundmodell laden: /einrichten modelle → Wache-Vorprüfer.")
                return
            wahl = await ask_confirm(
                "Der Vorprüfer lernt aus den Urteilen zu Alarmen auf DIESEM PC (Programmnamen, Befehlszeilen, "
                "Begründungen). Die LoRA bleibt im Datenordner (Wache/vorpruefer/) und wird nie weitergegeben. "
                f"Etwa eine Stunde, höchstens {VPL.VRAM_GRENZE_GB:g} GB Grafikspeicher. Eingeschaltet wird sie nur, "
                "wenn sie in der Prüfung keinen Alarm schließt, der nicht harmlos ist. Jetzt lernen?",
                [("ja", "Ja, auf diesem PC lernen"), ("nein", "Nein")])
            if wahl == "ja":
                ui.info(VPL.starten())
            return
        if rest.lower() == "vergessen":
            wahl = await ask_confirm("Die gelernte LoRA des Vorprüfers löschen? Er ist dann aus, bis er neu lernt.",
                                     [("ja", "Ja, löschen"), ("nein", "Nein")])
            if wahl == "ja":
                ui.info("Gelöscht – der Vorprüfer ist aus." if VPL.vergessen() else "Es gab keine gelernte LoRA.")
            return
        if rest.lower() in ("an", "aus", "on", "off"):
            an = rest.lower() in ("an", "on")
            if J.speichern({"vorpruefer": an}):
                ui.success(f"Vorprüfer {'an' if an else 'aus'} – gilt ab dem nächsten Weckruf.")
            else:
                ui.warn("Nicht gespeichert – der Vorprüfer bleibt, wie er war.")
        else:
            ui.kv_panel("🛡 Vorprüfer der Wache", VP.stand() + [("Ändern", "/wache vorpruefer an|aus · lernen · "
                                                                     "vergessen")])
    elif sub == "erledigt":
        if not rest:
            ui.warn("Welcher Alarm? /wache erledigt <id> – die Nummer steht bei /wache alarme.")
        else:
            ui.info(W.bewerten({"id": rest, "urteil": "erledigt",
                                "begruendung": "Vom Nutzer als behoben abgeschlossen."}, wer="Nutzer"))
    elif sub == "alarme":
        ui.text_panel("🛡 Alarme", W.alarme({"anzahl": rest or 30}) if not rest or rest.isdigit()
                      else W.alarme({"id": rest}))
    elif sub == "ereignisse":
        ui.text_panel("🛡 Ereignisse", W.ereignisse({"anzahl": 40, "prozess": rest}))
    elif sub == "ki" and rest.strip().lower() in ("ml warnen", "ml scharf", "ml schatten", "ml an", "ml aus"):
        # KI-Modell (ML-003) schaltet nur der Nutzer
        from wache import justierung as J
        wahl = rest.strip().lower().split()[1]
        neu = {"warnen": {"ki_ml": True, "ki_ml_alarm": True}, "scharf": {"ki_ml": True, "ki_ml_alarm": True},
               "schatten": {"ki_ml": True, "ki_ml_alarm": False}, "an": {"ki_ml": True}, "aus": {"ki_ml": False}}[wahl]
        if J.speichern(neu):
            protokoll.schreibe("wache_justieren", f"KI-Modell: {neu}", "success", veraendernd=True, wer="Nutzer")
            ui.success({"warnen": "KI-Modell warnt: ungewöhnliche Taten einer KI werden Alarme ML-003.",
                        "scharf": "KI-Modell warnt: ungewöhnliche Taten einer KI werden Alarme ML-003.",
                        "schatten": "KI-Modell im Schattenmodus: Funde nur ins Protokoll.",
                        "an": "KI-Modell an.", "aus": "KI-Modell aus: lernt nicht, bewertet nicht."}[wahl]
                       + " Die laufende Wache übernimmt das in etwa 10 Sekunden.")
        else:
            ui.warn("Nicht gespeichert – das KI-Modell bleibt, wie es war.")
    elif sub == "ki" and rest.strip().lower() in ("warnen", "scharf", "schatten", "an", "aus"):
        # Gegencheck (R024) und den ganzen Tracker schaltet nur der Nutzer
        from wache import justierung as J
        wahl = rest.strip().lower()
        neu = {"warnen": {"ki": True, "ki_alarm": True}, "scharf": {"ki": True, "ki_alarm": True},
               "schatten": {"ki": True, "ki_alarm": False}, "an": {"ki": True}, "aus": {"ki": False}}[wahl]
        if J.speichern(neu):
            protokoll.schreibe("wache_justieren", f"KI-Tracker: {neu}", "success", veraendernd=True, wer="Nutzer")
            ui.success({"warnen": "Gegencheck warnt: ungemeldete Starts einer KI werden Alarme R024.",
                        "scharf": "Gegencheck warnt: ungemeldete Starts einer KI werden Alarme R024.",
                        "schatten": "Gegencheck im Schattenmodus: Funde nur ins Protokoll.",
                        "an": "KI-Tracker an.",
                        "aus": "KI-Tracker aus: keine Erkennung, keine Zeitleiste, keine R019–R024."}[wahl]
                       + " Die laufende Wache übernimmt den Gegencheck in etwa 10 Sekunden; an/aus gilt nach "
                       "einem Neustart der Wache.")
        else:
            ui.warn("Nicht gespeichert – der KI-Tracker bleibt, wie er war.")
    elif sub == "ki":
        # /wache ki [name] [stunden] – KI-Tracker: wer war aktiv, Zeitleiste, Alarme R019–R024
        worte = rest.split()
        std = next((w for w in worte if w.replace(".", "", 1).isdigit()), "24")
        ui.text_panel("🛡 KI-Tracker", W.ki({"ki": " ".join(w for w in worte if w != std), "stunden": std}))
    elif sub == "inventar":
        ui.text_panel("🛡 Inventar", W.inventar({"art": rest}))
    elif sub == "regeln":
        ui.text_panel("🛡 Regeln", W.regeln_text())
    elif sub in ("bekannt", "bekanntes"):
        if rest.lower().startswith("vergessen "):
            key = rest[10:].strip().lower()
            key = key if ":" in key else "prozess:" + key
            ui.info("Vergessen." if Z.speicher().bekannt_vergessen(key) else f"Nichts unter {key}.")
        else:
            ui.text_panel("🛡 Bekannt (harmlos, mit Bezeichnung)", W.bekannt_text(Z.speicher(), rest.lower()))
    elif sub == "justierungen":
        js = Z.speicher().justierungen(20)
        ui.text_panel("🛡 Justierungen", "\n".join(
            f"{time.strftime('%d.%m. %H:%M', time.localtime(j['zeit']))} · {j['wer']}: {j['was']} "
            f"{j['alt']} → {j['neu']} – {j['begruendung']}" for j in js) or "Noch keine.")
    elif sub == "rueckgaengig":
        ui.info(J.letzte_rueckgaengig(Z.speicher(), Z.motor))
    elif sub == "trigger" and rest.strip().isdigit():
        try:
            ui.success(J.pruefen_ab_setzen(rest, speicher=Z.speicher(), motor=Z.motor))
        except J.Grenzverletzung as exc:
            ui.warn(str(exc))
    elif sub in ("schwelle", "trigger", "cooldown"):
        try:
            ui.success(J.anwenden(sub if sub != "trigger" else "trigger_ab", rest, wer="Nutzer",
                                  begruendung="vom Nutzer über /wache gesetzt", speicher=Z.speicher(),
                                  motor=Z.motor, nutzer=True))
        except J.Grenzverletzung as exc:
            ui.warn(str(exc))
    elif sub in ("stumm", "laut"):
        try:
            ui.success(J.anwenden("regel_stumm", f"{rest}={'aus' if sub == 'stumm' else 'an'}",
                                  wer="Nutzer", begruendung="vom Nutzer über /wache gesetzt",
                                  speicher=Z.speicher(), motor=Z.motor, nutzer=True))
        except J.Grenzverletzung as exc:
            ui.warn(str(exc))
    elif sub == "anleitung" and rest.lower() in ("ok", "bestaetigen", "bestätigen"):
        from wache import wecker as WK
        namen = WK.anleitungen_bestaetigen(Z.speicher())
        ui.success("✅ Als dein Stand übernommen: " + ", ".join(namen) + " – der Weckruf warnt dazu nicht mehr.")
        protokoll.schreibe("wache", "Anleitungen bestätigt (Nutzer)", "success", veraendernd=True, wer="Nutzer")
    elif sub == "anleitung":
        ui.info("/wache anleitung ok – eine selbst geänderte wache_alarm.md bzw. Agenten/systemwache.md als deinen "
                "Stand übernehmen. Bis dahin zeigt der Weckruf sie mit Warnung als fremde Daten.")
    elif sub in ("bestaetigen", "bestätigen"):
        from wache import ausweis as AW
        if AW.schluessel() is None:
            ui.warn("Der Schlüssel der Wache ist nicht lesbar – Bestätigen geht gerade nicht.")
        elif rest.lower() != "ok":
            offen = AW.unbestaetigte()
            if offen:
                ui.kv_panel("Ohne gültige Unterschrift", [(str(i), x) for i, x in enumerate(offen, 1)])
                ui.info("Die Wache beachtet das nicht. Alles davon übernehmen: /wache bestaetigen ok")
            else:
                ui.info("Alle Pausen und Programm-Aufträge sind bestätigt.")
        elif namen := AW.bestaetigen():
            ui.success("Unterschrieben: " + " · ".join(namen))
            protokoll.schreibe("wache", f"{len(namen)} Pausen/Aufträge bestätigt (Nutzer)", "success", veraendernd=True,
                               wer="Nutzer")
        else:
            ui.info("Nichts zu bestätigen.")
    elif sub == "ml" and rest.lower() in ("zurueck", "zurück"):
        if Z.motor is not None:
            ui.info(Z.motor.ml_zurueckdrehen())
        else:
            from wache import MODELL_ORDNER, detektor as DT
            ui.info("\n".join(DT.zurueckdrehen(MODELL_ORDNER / n) for n in ("prozesse.json", "dateien.json")))
            ui.info("Die laufende Wache lädt das Modell in ein paar Minuten neu.")
            protokoll.schreibe("wache", "ML-Modell zurückgedreht (Nutzer)", "success", veraendernd=True, wer="Nutzer")
    elif sub == "grenzen":
        ui.kv_panel("🛡 Grenzen für die Persönlichkeit", [(k, str(v)) for k, v in e["grenzen"].items()])
        ui.info("Ändern in nemicli.config.json unter wache.grenzen (nur du).")
    elif sub == "training":
        if Z.motor is not None:
            ui.info("🛡 Training läuft …")
            ui.info(str(await asyncio.to_thread(Z.motor.trainieren, "Nutzer")))   # Wald-Bau hält sonst die Oberfläche an
        else:
            ui.info("Training läuft im Hintergrund-Prozess: Tray-Menü → „Modell jetzt trainieren“. "
                    "Ohne laufende Wache trainiert der Selbsttest (/wache selbsttest).")
    elif sub == "netz":
        _netz_befehl(rest)
    elif sub in ("programm", "programme", "absolvierung"):
        # /wache programm [liste] · <name> [tage] · stop <name> · erlauben <name> <prozess>
        worte = rest.split()
        was = worte[0].lower() if worte else "liste"
        if was in ("stop", "stoppen", "aus", "status", "erlauben") and len(worte) > 1:
            auftrag = {"aktion": was, "programm": worte[1], "prozess": " ".join(worte[2:])}
        elif was == "liste" or not worte:
            auftrag = {"aktion": "liste"}
        else:
            auftrag = {"aktion": "start", "programm": worte[0], **({"tage": worte[1]} if len(worte) > 1 else {})}
        ui.text_panel("🔍 Programm-Absolvierung", W.programm(auftrag, wer="Nutzer"))
    elif sub in ("dl", "folgen", "folgennetz"):
        _folgen_befehl(rest.lower(), e)
    elif sub in ("fullscan", "vollscan"):
        await _vollscan_befehl(rest.lower())
    elif sub in ("termin", "autoscan", "zeitplan"):
        # Zeitplan des Auto-Vollscans: nur im Fenster, nur der Nutzer
        from wache import termin as TE
        if rest.strip().lower() == "status":
            ui.info(TE.status_text())
        else:
            _termin_fenster()
            ui.info("📅 Das Termin-Fenster geht auf. " + TE.status_text())
    elif sub == "selbsttest":
        from wache import selbsttest as ST
        ui.info("🛡 Selbsttest läuft (trainiert Testmodelle, etwa 15 s) … ESC bricht ab.")
        notstopp.runde_beginnt()
        notstopp.runde_aktiv(True)
        try:
            lauf = asyncio.ensure_future(asyncio.to_thread(ST.laufen))      # im Faden: Oberfläche bleibt bedienbar
            while not lauf.done() and not notstopp.ausgeloest():
                await asyncio.wait({lauf}, timeout=0.2)
            if lauf.done():
                ui.text_panel("🛡 Selbsttest", lauf.result())
            else:                   # der Faden rechnet nur Testmodelle in einem Temp-Ordner fertig, ohne Folgen
                lauf.add_done_callback(lambda t: t.cancelled() or t.exception())
                ui.warn("⏹ Selbsttest abgebrochen – er rechnet im Hintergrund kurz zu Ende, das Ergebnis verfällt.")
        finally:
            notstopp.runde_aktiv(False)
    elif sub == "reset":
        from wache import zuruecksetzen as WR
        art = (rest.split() or [""])[0].lower() if rest else ""
        if art not in WR.ARTEN:
            art = await ask_confirm("Was zurücksetzen?", [("teil", "🧠 Teil: nur die ML-Modelle"),
                                                          ("voll", "🔄 Voll: die Wache komplett auf null"),
                                                          ("nein", "Abbrechen")])
        if art in WR.ARTEN:
            ui.warn(WR.beschreibung(art))
            eingabe = await ask_text(f"Bist du sicher? Zum Bestätigen genau {WR.erwartet()} eintippen:")
            ok, text = await asyncio.to_thread(WR.ausfuehren, art, eingabe, paths.INSTALL)
            if ok:
                ui.success(text)
                protokoll.schreibe("wache", f"Wache zurückgesetzt ({art}) – vom Nutzer bestätigt", "success",
                                   veraendernd=True, wer="Nutzer")
                wache_karte_auffrischen()
            else:
                ui.warn(text)
    else:
        ui.warn("Unbekannt. /wache zeigt die Möglichkeiten.")


def _netz_befehl(rest: str) -> None:
    """/wache netz [<adresse oder Meldung>|warnen|schatten|aus|an|zurueck|register an|aus]: Netzwächter.
    Scharf schaltet nur der Nutzer – die Persönlichkeit kann das nicht."""
    from wache import MODELL_ORDNER, detektor as DT, folgen as F, justierung as J, werkzeuge as W
    teile = rest.split()
    wahl = teile[0].lower() if teile else ""

    def _setzen(neu: dict, text: str) -> None:
        if not J.speichern(neu):
            ui.warn("Nicht gespeichert – der Netzwächter bleibt, wie er war.")
            return
        protokoll.schreibe("wache_justieren", f"Netzwächter: {neu}", "success", veraendernd=True, wer="Nutzer")
        ui.success(text + " Die laufende Wache übernimmt es in etwa 10 Sekunden.")

    if wahl == "schatten":
        _setzen({"netz": True, "netz_alarm": False}, "Netzwächter im Schattenmodus: Funde nur ins Protokoll.")
    elif wahl in ("warnen", "scharf"):
        _setzen({"netz": True, "netz_alarm": True},
                "Netzwächter warnt: auffällige Verbindungen werden Alarme ML-002/DL-002.")
    elif wahl == "aus":
        _setzen({"netz": False}, "Netzwächter aus: Verbindungen werden nicht mehr bewertet und nicht gelernt.")
    elif wahl == "an":
        _setzen({"netz": True}, "Netzwächter an.")
    elif wahl == "register" and len(teile) > 1:
        an = teile[1].lower() in ("an", "on", "ein", "ja")
        _setzen({"netz_besitzer": an}, "Besitzer-Abfrage beim Adressregister " + ("an." if an else "aus."))
    elif wahl in ("zurueck", "zurück"):
        ui.info(DT.zurueckdrehen(MODELL_ORDNER / "netz.json"))
        ui.info(F.zurueckdrehen(MODELL_ORDNER / "netzfolgen").replace("Folgen-Netz", "Netz-Folgen"))
    else:
        ui.text_panel("🌐 Netzwächter", W.netz({"text": rest} if rest else {}))


def _folgen_befehl(rest: str, e: dict) -> None:
    """/wache dl [schatten|warnen|aus|an|zurueck|schwelle <x>]: Folgen-Netz der Wache.
    Nur der Nutzer schaltet es scharf – die Persönlichkeit kann das nicht."""
    from wache import MODELL_ORDNER, folgen as F, justierung as J
    ordner = MODELL_ORDNER / "folgen"
    teile = rest.split()
    wahl = teile[0] if teile else ""

    def _setzen(neu: dict, text: str) -> None:
        if not J.speichern(neu):
            ui.warn("Nicht gespeichert – das Folgen-Netz bleibt, wie es war.")
            return
        protokoll.schreibe("wache_justieren", f"Folgen-Netz: {neu}", "success", veraendernd=True, wer="Nutzer")
        ui.success(text + " Die laufende Wache übernimmt es in etwa 10 Sekunden.")

    if wahl == "schatten":
        _setzen({"dl": True, "dl_alarm": False}, "Folgen-Netz im Schattenmodus: Funde nur ins Protokoll.")
    elif wahl in ("warnen", "scharf"):
        _setzen({"dl": True, "dl_alarm": True}, "Folgen-Netz warnt: auffällige Schritte werden Alarme DL-001.")
    elif wahl == "aus":
        _setzen({"dl": False}, "Folgen-Netz aus: es bewertet und lernt nicht mehr.")
    elif wahl == "an":
        _setzen({"dl": True}, "Folgen-Netz an" + (" (warnt)." if e.get("dl_alarm") else " (Schattenmodus)."))
    elif wahl in ("zurueck", "zurück"):
        ui.info(F.zurueckdrehen(ordner))
    elif wahl == "schwelle" and len(teile) > 1:
        try:
            wert = round(float(teile[1].replace(",", ".")), 4)
        except ValueError:
            ui.warn("Schwelle als Zahl angeben, z. B. 0.995.")
            return
        if not 0.9 <= wert <= 0.9999:
            ui.warn("Die Schwelle muss zwischen 0.9 und 0.9999 liegen.")
            return
        _setzen({"dl_schwelle": wert}, f"Schwelle des Folgen-Netzes: {wert}.")
    elif wahl in ("", "status"):
        i = F.info(ordner)
        zeilen = [
            ("Modus", "aus" if not e.get("dl", True) else
             "warnt – Alarme DL-001" if e.get("dl_alarm") else "Schattenmodus – nur Protokoll, keine Alarme"),
            ("Modell", f"{i['version']} · trainiert {time.strftime('%d.%m. %H:%M', time.localtime(i['zuletzt']))}"
             if i.get("trainiert") and i.get("zuletzt") else "noch nicht trainiert"),
        ]
        if i.get("trainiert"):
            zeilen += [("Gelernt aus", f"{i.get('folgen', '?')} Prozess-Ketten · {i.get('vokabular', '?')} Zeichen · "
                                       f"Verlust {i.get('verlust', '?')}"),
                       ("Versionen", ", ".join(i.get("versionen", [])) + "  (/wache dl zurueck)")]
        zeilen += [
            ("Schwelle", f"{e.get('dl_schwelle', 0.995)}"),
            ("Lernen", f"nur aus Ereignissen älter als {e.get('dl_karenz_h', 24)} h, ohne Ketten mit "
                       f"offenem, unklarem oder echtem Alarm; höchstens alle {e.get('dl_training_stunden', 6)} h"),
            ("Schatten-Funde", f"{F.schatten_zaehlen(ordner, time.time() - 86400)} in 24 h · "
                               f"Protokoll: {F.schatten_pfad(ordner)} (werden nicht gelernt)"),
        ]
        if F.pausiert(ordner):
            zeilen.append(("Automatik", "zurückgedreht – lernt erst nach deinem nächsten Training (Tray „Modell jetzt trainieren“ oder /wache training) wieder"))
        ui.kv_panel("🛡 Folgen-Netz (Prozess-Ketten)", zeilen)
        letzte = F.schatten_lesen(ordner, 10)
        if letzte:
            ui.text_panel("Letzte Schatten-Funde", "\n".join(letzte))
        ui.info("/wache dl schatten · warnen · aus · an · zurueck · schwelle <0.9–0.9999>")
    else:
        ui.warn("Unbekannt. /wache dl zeigt die Möglichkeiten.")


def _termin_fenster() -> None:
    """Termin-Fenster (--termin) als eigenen Prozess öffnen."""
    if getattr(sys, "frozen", False):
        befehl = [str(paths.exe_ohne_fenster()), "--termin"]
    else:
        py = Path(sys.executable)
        fensterlos = py.with_name("pythonw.exe")
        befehl = [str(fensterlos if fensterlos.is_file() else py), str(Path(paths.INSTALL) / "main.py"), "--termin"]
    import fensterprozess
    fensterprozess.starten(befehl, cwd=str(paths.INSTALL))


async def _vollscan_befehl(rest: str) -> None:
    """/wache fullscan [status|termin [status]]: Stand und Zeitplan lesen. Starten, Pause und Stopp gibt es nur im
    Scan-Fenster der Wache – NemiCLI selbst startet keinen Scan."""
    from wache import termin as TE
    from wache import vollscan as VS
    if rest.split()[:1] == ["termin"]:                 # Zeitplan des Auto-Vollscans, wie /wache termin
        if rest.split()[1:] == ["status"]:
            ui.info(TE.status_text())
        else:
            _termin_fenster()
            ui.info("📅 Das Termin-Fenster geht auf. " + TE.status_text())
        return
    z = VS.stand_lesen()
    if z:
        titel = "🛡 Vollscan" + (f" · Stand {time.strftime('%H:%M')}" if VS.laeuft() else "")
        ui.console.print(ui.progress_panel(titel, VS.anzeige(z), live=False))
        if z.get("fehlertext"):
            ui.warn(f"Fehler: {z['fehlertext']}")
    else:
        ui.info("Noch kein Vollscan.")
    ui.info("📅 " + TE.status_text() + " · /wache fullscan termin ändert ihn")
    if rest != "status":
        import scan_fenster
        scan_fenster.oeffnen("voll")
        ui.info("🛡 Das Scan-Fenster der Wache geht auf – Starten, Pause und Stopp gibt es nur dort.")


WACHE_KARTE_TAKT_S = 60          # so oft zählt die Wache-Karte der Startseite neu (Urteile schließen Alarme laufend)
_WACHE_KARTE: dict = {"task": None}


def wache_karte_text() -> str:
    """Text der Wache-Karte nach dem aktuellen Stand – dieselben Zahlen wie der Tray (Speicher.lage)."""
    import startseite
    from wache import zugang as Z
    return startseite.wache_text(True, Z.speicher().lage()) if Z.laeuft() else startseite.wache_text(False, {})


def wache_karte_setzen(text: str) -> None:
    import startseite
    if text != startseite.STAND.get("wache"):
        startseite.setzen(wache=text)


def wache_karte_auffrischen() -> None:
    """Wache-Karte sofort neu zählen (nach /wache-Befehlen); Fehler lassen die alte Anzeige stehen."""
    try:
        wache_karte_setzen(wache_karte_text())
    except Exception:
        pass


async def _wache_karte_takt() -> None:
    while True:
        await asyncio.sleep(WACHE_KARTE_TAKT_S)
        try:
            wache_karte_setzen(await asyncio.to_thread(wache_karte_text))
        except Exception:
            pass


def wache_karte_beobachten() -> None:
    """Startet das Nachzählen der Wache-Karte (nur mit Startseite, einmal je Sitzung)."""
    if _WACHE_KARTE["task"] is None or _WACHE_KARTE["task"].done():
        _WACHE_KARTE["task"] = asyncio.create_task(_wache_karte_takt())


def _wache_sicherstellen() -> tuple[list[str], dict | None, dict, bool]:
    """Wache starten, wenn gewünscht und nicht da; eine mit altem Programmstand neu starten. Wartet dabei bis zu
    STOPP_WARTEN_S und länger – gehört in einen Faden. (Meldungen, laufende Wache, Lage, eingeschaltet)"""
    from wache import zugang as Z, justierung as J
    meldungen, an = [], bool(J.einstellungen().get("aktiv", True))
    if an and Z.veraltet(Z.laeuft()):
        meldungen.append("🛡 Wache lief noch mit altem Programmstand – neu gestartet.")
        Z.stoppen()
    if Z.autostart_auffrischen(paths.INSTALL):
        meldungen.append("🛡 Windows-Autostart der Wache zeigt jetzt auf die fensterlose NemiCLI.exe.")
    if an and not Z.laeuft():
        meldungen.append(Z.starten(paths.INSTALL))
    return meldungen, Z.laeuft(), Z.speicher().lage(), an


async def _wache_beim_start(mit_karte: bool) -> None:
    """Wache sicherstellen und melden. `mit_karte`: Vollbild – der Stand kommt auf die Startseite."""
    import startseite
    try:
        meldungen, laeuft, lage, an = await asyncio.to_thread(_wache_sicherstellen)
        for m in meldungen:
            ui.info(m)
        if laeuft:
            from wache import zugang as Z
            if (still := Z.still_hinweis(laeuft)):
                ui.warn("🛡 Wache:" + still)
        if mit_karte:
            if laeuft or not an:
                wache_karte_setzen(startseite.wache_text(bool(laeuft), lage if laeuft else {}))
            if an:                             # auch wenn sie sich noch nicht gemeldet hat: der Takt findet sie
                wache_karte_beobachten()
        elif laeuft:
            text = (f"⚠ {lage['echt']} ECHT · " if lage.get("echt") else "") + f"{lage.get('offen', 0)} offen"
            ui.info(f"🛡 Wache läuft (PID {laeuft['pid']}) · Alarme: {text} · /wache zeigt mehr")
        elif not an:
            ui.info("🛡 Wache ist aus (/wache start · /wache an schaltet den Autostart wieder ein)")
    except Exception as e:
        ui.warn(f"🛡 Wache beim Start: {fehlertext.klar(e)}")
        import debugbericht as _DBG
        _DBG.fehler("Start: Wache", e)


KUGEL_MODELL_HALTEN_S = 300      # lokales Modell nach dem letzten Kugel-Gespräch so lange halten
KEIN_CLOUD_WECKRUF = ("❌ Kein Cloud-Modell für die Wache: Alarme beurteilt nur ein Cloud-Modell, lokale Modelle "
                      "verwechseln dabei zu leicht Programme. Die Alarme bleiben offen und stehen im Tray. Ein "
                      "Cloud-Modell aktivieren (/model) oder auf die Ersatzbank setzen (/model ersatz).")


def wache_lauf() -> int:
    global ask_confirm, review_action_confirm
    from wache import zugang as _zugang
    if grund := _zugang.fehlt():             # vor dienst: der lädt numpy
        print(grund)
        return 1
    from wache import dienst as _dienst, wecker as _wecker, ORDNER as _WACHE_ORDNER
    import zeitplan as _ZP
    if _zugang.laeuft():
        print("Die Wache läuft schon.")
        return 0
    ask_confirm = _nie_freigeben
    review_action_confirm = _nie_pruefen
    modes.set_mode("lesen")
    modes.wache_dienst(True)
    stats.start_session(None)

    # Weckruf und Kugel-Gespräch teilen sich converse() und die Mitschrift –
    # deshalb läuft immer nur eines von beiden (Lock auf der Dienst-Schleife).
    gespraech = {"lock": None, "kugel_backend": None, "freigabe": None, "freigabe_nr": 0, "persona": None}

    def _lokales_modell_freigeben() -> None:
        """Ein lokales Sprachmodell bleibt nicht im Wache-Prozess: sein VRAM fehlt
        sonst dem Hauptprogramm. Beim nächsten Weckruf wird es neu geladen."""
        mod = sys.modules.get("gguflokal")
        if mod is not None and mod.geladen():
            mod.entladen()
            print(f"[{time.strftime('%H:%M:%S')}] Lokales Sprachmodell entladen.")

    def _freigabe_absagen() -> None:
        """Neues Gespräch: ein geplantes Entladen gilt nicht mehr."""
        gespraech["freigabe_nr"] += 1
        alt, gespraech["freigabe"] = gespraech["freigabe"], None
        if alt is not None:
            alt.cancel()

    def _freigabe_planen(sekunden: float) -> None:
        """Nach `sekunden` Ruhe entladen – unter der Gesprächssperre, damit nie ein
        laufendes Gespräch das Modell verliert; ein inzwischen neues Gespräch sagt es ab."""
        import threading
        _freigabe_absagen()
        nr, loop = gespraech["freigabe_nr"], asyncio.get_running_loop()

        async def _entladen():
            async with _lock():
                if gespraech["freigabe_nr"] == nr:
                    await asyncio.to_thread(_lokales_modell_freigeben)

        zeit = threading.Timer(sekunden, lambda: asyncio.run_coroutine_threadsafe(_entladen(), loop))
        zeit.daemon = True
        gespraech["freigabe"] = zeit
        zeit.start()

    def _gespraech_datei() -> Path:
        """Kugel-Gespräch je Persönlichkeit – keine liest das einer anderen. Das frühere gemeinsame
        geht an die Persönlichkeit, die es zuerst lädt (die aktive beim ersten Start danach)."""
        import re
        alt = _WACHE_ORDNER / "kugel_gespraech.json"
        neu = _WACHE_ORDNER / f"kugel_gespraech_{re.sub(r'[^A-Za-z0-9_-]', '', PS.active().key)}.json"
        if not neu.exists() and alt.exists():
            try:
                alt.replace(neu)
            except OSError:
                pass
        return neu

    def _gespraech_laden() -> list:
        import json
        try:
            d = json.loads(_gespraech_datei().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        from wache import steuerung as _ST
        raus = [m for m in d if isinstance(m, dict)] if isinstance(d, list) else []
        for m in raus:                                   # als Text geschriebene Regie nicht zum Vorbild werden lassen
            if m.get("role") == "assistant" and isinstance(m.get("content"), str):
                m["content"] = _ST.regie(m["content"])[0] or "(still)"
        return raus

    def _gespraech_speichern(messages: list) -> None:
        """Kugel-Gespräch für den nächsten Start – nur Text, Screenshots bleiben draußen."""
        import json
        raus = []
        for m in messages:
            inhalt = m.get("content")
            if isinstance(inhalt, list):
                inhalt = " ".join(t.get("text", "") for t in inhalt
                                  if isinstance(t, dict) and t.get("type") == "text").strip() or "[Bild]"
            raus.append({"role": m.get("role"), "content": inhalt})
        try:
            datei = _gespraech_datei()
            datei.parent.mkdir(parents=True, exist_ok=True)
            from atomar import text_schreiben
            text_schreiben(datei, json.dumps(raus, ensure_ascii=False))
        except OSError:
            pass

    def _lock() -> asyncio.Lock:
        if gespraech["lock"] is None:
            gespraech["lock"] = asyncio.Lock()
        return gespraech["lock"]

    async def _backend_neu(ref: str | None = None):
        cfg = config.load()
        ref = ref or _migrate_ref(cfg.get("model"))
        if not ref:
            raise RuntimeError("Kein Modell eingestellt (/model).")
        return ref, await make_backend(ref, None, cfg.get("strength", M.DEFAULT_STRENGTH))

    def _weck_ref() -> str | None:
        return ersatzbank.urteils_modell(_migrate_ref(config.load().get("model")))

    async def wecken(alarme, nachhaken: bool = False) -> str:
        from wache import steuerung as _ST
        import debugbericht as _DBG
        async with _lock():
            _DBG.schleife(asyncio.get_running_loop())
            _DBG.ereignis(f"Wache: Weckruf mit {len(alarme)} Alarm(en)")
            _freigabe_absagen()
            _ST.hintergrund(True)
            import taetigkeit
            try:
                with taetigkeit.waehrend(taetigkeit.ALARME):
                    return await _wecken(alarme, nachhaken)
            finally:
                _ST.hintergrund(False)
                await asyncio.to_thread(_lokales_modell_freigeben)

    async def _wecken(alarme, nachhaken: bool = False) -> str:
        name = PS.active().name
        # Datenbank im Nebenfaden: Während die Wache schreibt, wartet ein Lesen sekundenlang auf das Lock
        text = await asyncio.to_thread(lambda: _wecker.auftrag_text(alarme, _zugang.speicher(), name, nachhaken))
        raus_hinweis = ""
        for _ in range(1 + ersatzbank.MAX_ERSATZ):      # herausgefiltert: der Ersatz übernimmt den Weckruf
            if (wahl := _weck_ref()) is None:
                print(f"[{time.strftime('%H:%M:%S')}] Weckruf: {len(alarme)} Alarme warten – kein Cloud-Modell")
                return _wecker.NichtGeweckt(raus_hinweis + KEIN_CLOUD_WECKRUF)
            try:
                ref, backend = await _backend_neu(wahl)
            except Exception as e:
                return _wecker.NichtGeweckt(
                    raus_hinweis + f"❌ Die Wache kann niemanden wecken: {fehlertext.klar(e)}")
            mitschrift.leeren()
            mitschrift.setze_quelle(lambda: {"chat": "Wache", "model": ref, "persona": name,
                                             "modus": modes.label(), "ordner": str(Path.cwd())})
            fehler = ""
            try:
                with ersatzbank.einsatz(ref):
                    await asyncio.wait_for(converse(backend, text), timeout=15 * 60)
            except asyncio.TimeoutError:
                fehler = "Abgebrochen: der Weckruf lief länger als 15 Minuten."
            except Exception as e:
                fehler = f"Abgebrochen mit Fehler: {fehlertext.klar(e)}"
            if (raus := ersatzbank.abholen()) is None:
                break
            raus_hinweis += f"⚠️ {ersatzbank.meldung(_weck_ref())} ({raus['alt']})\n\n"
            if _weck_ref() is None:
                return _wecker.NichtGeweckt((raus_hinweis + KEIN_CLOUD_WECKRUF).strip())
        letzte = mitschrift.letzte_antwort() or ""
        antwort = raus_hinweis + letzte
        if not letzte:
            antwort = _wecker.NichtGeweckt(
                raus_hinweis + "❌ Kein Bericht – " + (fehler or "die Persönlichkeit hat nichts geantwortet."))
        elif fehler:
            antwort = f"⚠️ {fehler}\n\n{antwort}"
        try:                                     # Stand NACH den Urteilen, nicht der vom Weckruf
            def nachlesen():
                sp = _zugang.speicher()
                return [sp.alarm(a.id) or a for a in alarme]
            alarme = await asyncio.to_thread(nachlesen)
        except Exception:
            pass
        pfad = _ZP.bericht_pfad("Wache")
        pfad.write_text(
            f"<!-- NemiCLI-Bericht: Wache · {time.strftime('%d.%m.%Y %H:%M')} · {ref} · {name} -->\n\n"
            + antwort.strip() + "\n\n---\n\n## Alarme\n\n"
            + "\n".join(f"- {a.kurz()}" for a in alarme)
            + "\n\n## Ablauf\n\n" + mitschrift.als_markdown(), encoding="utf-8")
        protokoll.schreibe("wache_weckruf", f"{name} geweckt: {len(alarme)} Alarm(e)", "success",
                           veraendernd=False, wer="Wache", ergebnis=antwort)
        print(f"[{time.strftime('%H:%M:%S')}] Weckruf: {len(alarme)} Alarme → {pfad.name}")
        return antwort

    async def chat(text: str, bilder: list, art: str = "kugel") -> tuple[str, list[str], str]:
        """Gespräch über die Schwebekugel: EIN Verlauf, gespeichert bis „+ Neu“.
        Bilder (Screenshots) gehen als Data-URIs mit; neue Bilder aus Bilder/
        kommen als Pfade zurück, damit die Kugel sie zeigt, dazu die Todo-Liste der Runde.
        `art` (kugel · zuschauen) steht im gemeinsamen Gedächtnis mit dem Terminal (erlebnisse)."""
        async with _lock():
            import debugbericht as _DBG
            _DBG.schleife(asyncio.get_running_loop())
            _DBG.ereignis("Wache: Kugel-Gespräch")
            _freigabe_absagen()
            import malkind
            try:
                with malkind.runde():                         # ein zweites Bild lädt den Bild-Motor nicht neu
                    return await _kugel_gespraech(text, bilder, art)
            finally:
                _freigabe_planen(KUGEL_MODELL_HALTEN_S)       # auch nach Fehlern: nicht im VRAM hängen

    async def zuschauen(text: str, pfad: str) -> tuple[str, list[str], str]:
        """Die Kugel schaut beim Spielen zu (Bildschirmfoto `pfad`). Ein Cloud-Modell, das Bilder sieht, bekommt
        das Foto; ein lokales Modell oder der Bildbeschreiber nur, wenn genug Grafikspeicher frei ist – das
        Spiel braucht ihn. Sonst bleibt sie still."""
        import bildbeschreiber
        import vonsichaus
        ref = _migrate_ref(config.load().get("model"))
        lokal = P.ist_lokal(ref)
        frei = vonsichaus.vram_frei_mb()
        platz = frei is not None and frei >= vonsichaus.BILD_AB_MB
        if _modell_sieht(ref) and (platz or not lokal):
            return await chat(text, [pfad], "zuschauen")
        if platz and bildbeschreiber.zustaendig(ref) and bildbeschreiber.finden() is not None:
            try:
                block = bildbeschreiber.block(Path(pfad), await asyncio.to_thread(bildbeschreiber.beschreiben, Path(pfad)))
            except Exception:
                return "(still)", [], ""
            return await chat(text + "\n\n" + block, [], "zuschauen")
        from wache import auge
        return auge.BLIND if text.startswith("[Auge") else "(still)", [], ""       # das Auge sagt, warum nichts kommt

    async def chat_neu() -> None:
        """„+ Neu“ im Kugel-Fenster: das Gespräch beginnt von vorn."""
        async with _lock():
            if gespraech["kugel_backend"] is not None:
                gespraech["kugel_backend"][1].reset()
            try:
                _gespraech_datei().unlink(missing_ok=True)
            except OSError:
                pass

    async def _kugel_gespraech(text: str, bilder: list, art: str = "kugel") -> tuple[str, list[str], str]:
        if gespraech["persona"] != PS.active().key:      # Persönlichkeit gewechselt: ihr eigenes Gespräch
            gespraech["kugel_backend"], gespraech["persona"] = None, PS.active().key
        if (gespraech["kugel_backend"] is not None
                and gespraech["kugel_backend"][0] != _migrate_ref(config.load().get("model"))):
            gespraech["kugel_backend"] = None            # Modell gewechselt, auch durch die Ersatzbank
        if gespraech["kugel_backend"] is None:
            try:
                ref, backend = await _backend_neu()
            except Exception as e:
                return f"Ich kann gerade nicht antworten: {fehlertext.klar(e)}", [], ""
            backend.messages = _gespraech_laden()
            if hasattr(backend, "chat_kennung"):        # Kontext-Ordner: eigenes Gespräch, nie der Terminal-Chat
                backend.chat_kennung = lambda k=PS.active().key: f"kugel|{k}"
            gespraech["kugel_backend"] = (ref, backend)
        ref, backend = gespraech["kugel_backend"]
        name = PS.active().name
        mitschrift.leeren()
        mitschrift.setze_quelle(lambda: {"chat": "Kugel", "model": ref, "persona": name,
                                         "modus": modes.label(), "ordner": str(Path.cwd())})
        uris = []
        for b in bilder or []:
            try:
                uris.append(await asyncio.to_thread(vision.to_data_uri_small, Path(b)))
            except Exception:
                pass
        start = time.time()
        import taetigkeit
        taetigkeit.bilder_neu()
        modes.kugel_runde(True)
        try:
            await asyncio.wait_for(converse(backend, text, images=uris or None), timeout=20 * 60)   # Zeit für fünf Bilder
        except Exception as e:
            return f"(abgebrochen: {fehlertext.klar(e)})", [], plan.text_fuer_modell()
        finally:
            abgelehnt = modes.kugel_abgelehnt()
            modes.kugel_runde(False)
            taetigkeit.bilder_neu()
        antwort = modes.KUGEL_TERMINAL_SATZ if abgelehnt else (mitschrift.letzte_antwort() or "")
        from wache import steuerung as _ST
        satz, felder = _ST.regie(antwort)
        if satz != antwort:
            for m in reversed(backend.messages):
                if m.get("role") == "assistant" and isinstance(m.get("content"), str):
                    m["content"] = satz or "(still)"
                    break
            antwort = satz
            if bild := {k: felder[k] for k in ("stimmung", "outfit", "bewegung") if felder.get(k)}:
                _ST.steuern(bild, wer=name)
        _gespraech_speichern(backend.messages)
        if (raus := ersatzbank.abholen()) is not None:
            gespraech["kugel_backend"] = None
            antwort = ersatzbank.meldung(raus["neu"])
        elif not abgelehnt:
            try:                                         # das Terminal soll davon wissen
                import erlebnisse
                erlebnisse.eintragen(art, text, antwort, spiel=erlebnisse.spiel_aus(text) if art == "zuschauen" else "")
            except Exception:
                pass
        import profilordner

        def neue_bilder() -> list[str]:
            neue = []
            for ordner in profilordner.bilder_ordner_alle():
                try:
                    neue += [str(p) for p in ordner.glob("*.png") if p.stat().st_mtime >= start - 1]
                except OSError:
                    pass
            return neue

        import vonsichaus
        if vonsichaus.in_runde():                        # nur ihre eigenen, nicht was gerade im Terminal entsteht
            neue = vonsichaus.runden_bilder()
        else:
            neue = await asyncio.to_thread(neue_bilder)  # große Bilderordner dürfen die Kugel nicht anhalten
        protokoll.schreibe("kugel_chat", f"Kugel: {text[:120]}", "success", veraendernd=False,
                           wer=name, ergebnis=antwort)
        return antwort, sorted(neue), plan.text_fuer_modell()

    class _OfficeModell:
        """Das eingestellte Modell für die OfficeAI, geladen bei der ersten Frage. Ein lokales teilt sich Sperre und
        Entladen mit Kugel und Weckruf, ein Cloud-Modell muss auf niemanden warten."""
        ref = backend = None

        async def _fragen(self, *args, arbeit: bool, **mehr):
            import contextlib
            soll = _migrate_ref(config.load().get("model"))
            lokal = P.ist_lokal(soll)
            async with (_lock() if lokal else contextlib.nullcontext()):
                if lokal:
                    _freigabe_absagen()
                try:
                    if self.backend is None or self.ref != soll:
                        self.ref, self.backend = await _backend_neu()
                    if arbeit and callable(getattr(type(self.backend), "ask_arbeit", None)):
                        return await self.backend.ask_arbeit(*args, **mehr)
                    text = await self.backend.ask_once(*args)
                    return (text, False) if arbeit else text
                finally:
                    if lokal:
                        _freigabe_planen(KUGEL_MODELL_HALTEN_S)

        async def ask_once(self, prompt: str, system: str):
            return await self._fragen(prompt, system, arbeit=False)

        async def ask_arbeit(self, prompt: str, system: str, **mehr):
            return await self._fragen(prompt, system, arbeit=True, **mehr)

    office: dict = {"bruecke": None, "ctx": None}

    async def office_oeffnen() -> None:
        """Nemi Office über die Desktop-Verknüpfung oder /office: Die OfficeAI fragt das Modell hier, unabhängig
        vom Terminal."""
        from types import SimpleNamespace
        import debugbericht as _DBG
        try:
            ctx = office["ctx"] = office["ctx"] or SimpleNamespace(backend=None, model="")
            ctx.model = _migrate_ref(config.load().get("model")) or ""
            ctx.backend = (ctx.backend or _OfficeModell()) if ctx.model else None
            if office["bruecke"] is None:
                office["bruecke"] = await start_office(ctx)
            if office["bruecke"].verbunden():
                office["bruecke"].senden({"t": "vorne"})
            else:
                gui_oeffnen(office["bruecke"], "--office")
        except Exception as e:
            _DBG.ereignis(f"Wache: Office nicht geöffnet – {type(e).__name__}: {e}")

    d = _dienst.Dienst(wecken, paths.INSTALL, chat=chat, chat_neu=chat_neu, zuschauen=zuschauen, name=PS.active().name,
                       nutzer=PS.nutzername() or "du", mit_tray="--ohne-tray" not in sys.argv,
                       mit_kugel="--ohne-kugel" not in sys.argv, name_von=lambda: PS.active().name,
                       office=office_oeffnen)
    print(f"[{time.strftime('%H:%M:%S')}] Wache läuft (PID {os.getpid()})")
    return d.laufen()


async def run_classic(ctx: Ctx) -> None:
    """Klassischer scrollender Loop (Eingabe inline, prompt_toolkit-Session)."""
    session = PromptSession(
        history=FileHistory(str(paths.ROOT / ".cli_history")),
        completer=SlashCompleter(get_themes=lambda: ui.THEMES, get_models=model_completions,
                                 get_strengths=lambda: M.strength_menu(ctx.model),
                                 get_checkpoints=lambda: __import__("imagegen").menu(),
                                 get_personas=PS.menu),
        complete_while_typing=True,
        rprompt=mascot.rprompt,
        bottom_toolbar=lambda: ui.bottom_toolbar(SESSION),
        refresh_interval=0.3,
    )
    while True:
        ctx.sync_session()
        ui.console.print(ui.input_divider())
        try:
            text = await session.prompt_async(mascot.lprompt, style=ui.PROMPT_STYLE)
        except (KeyboardInterrupt, EOFError):
            break
        ui.console.print(ui.input_divider())   # zweite Linie -> Eingabe eingerahmt
        if neustart.ist_befehl(text):
            await neustart.ausfuehren()
            break
        if await nutzer_zeile(ctx, text) == "exit" or neustart.ANGEFORDERT:
            break


class _Start:
    """Der Start mit Stoppuhr und Schutz: jeder Schritt wird gemessen; scheitert ein verzichtbarer Schritt, steht
    er im Debugbericht und als kurze Warnung da, und NemiCLI startet weiter. Sicherheitsschritte laufen ungeschützt."""
    LANGSAM_S = 0.3

    def __init__(self) -> None:
        self.t0 = time.monotonic()
        self.zeiten: list[tuple[str, float]] = []
        self.fehler: list[str] = []

    def schritt(self, name: str):
        import contextlib

        @contextlib.contextmanager
        def uhr():
            t = time.monotonic()
            try:
                yield
            except Exception as exc:
                self.fehler.append(name)
                try:
                    import debugbericht
                    debugbericht.fehler(f"Start: {name}", exc)
                except Exception:
                    pass
                ui.warn(f"⚠ Beim Start ging „{name}“ schief ({fehlertext.klar(exc)}) – NemiCLI startet trotzdem.")
            finally:
                self.zeiten.append((name, time.monotonic() - t))
        return uhr()

    def bericht(self) -> str:
        gesamt = time.monotonic() - self.t0
        teile = [f"Start fertig: {gesamt:.1f} s"]
        try:
            import psutil
            teile[0] += f" ({time.time() - psutil.Process().create_time():.1f} s seit dem Programmstart)"
        except Exception:
            pass
        langsam = sorted((z for z in self.zeiten if z[1] >= self.LANGSAM_S), key=lambda z: -z[1])
        if langsam:
            teile.append("langsam: " + ", ".join(f"{n} {s:.1f} s" for n, s in langsam[:6]))
        if self.fehler:
            teile.append("gescheitert: " + ", ".join(self.fehler))
        return " · ".join(teile)


async def main():
    cfg = config.load()
    import debugbericht as _DBG
    _DBG.starten("haupt")
    _DBG.schleife(asyncio.get_running_loop())
    start = _Start()

    # Sicherheitsnetz: Maus-Tracking beim Programm-Ende IMMER zurücksetzen – auch
    # wenn NemiCLI unerwartet endet. Sonst flutet das Terminal die Shell danach mit
    # Maus-Zeichen (`[555;73;46M`). Läuft zusätzlich zum Cleanup in screen.run().
    import atexit
    try:
        import screen as _sc
        atexit.register(_sc.maus_tracking_aus)
    except Exception:
        pass

    # Programmordner ausweisen: das Setup findet ihn so auch nach einem Umbenennen (nur als exe).
    if paths.FROZEN:
        with start.schritt("Ordnerkennung"):
            import ordnerkennung
            import version
            ordnerkennung.pflegen(paths.INSTALL, version.nummer())

    # Noch im Klartext liegende API-Keys in den Windows-Umschlag packen (einmalig).
    secured_keys = 0
    with start.schritt("API-Keys schützen"):
        secured_keys = config.secure_existing_keys()

    # Gemerktes Theme wiederherstellen (vor dem Banner, damit es passt)
    if isinstance(cfg.get("theme"), str) and cfg["theme"] in ui.THEMES:     # kaputte Konfig: kein Absturz
        ui.set_theme(cfg["theme"])

    # Vollbild-TUI (Standard) oder klassischer Loop (NEMICLI_CLASSIC=1 als Fallback)
    tui = None
    if os.getenv("NEMICLI_CLASSIC") != "1":
        try:
            # Standard: Textual-Oberfläche (ui/screen_tx.py). NEMICLI_TUI=alt
            # schaltet auf die bisherige prompt_toolkit-Fassung (ui/screen.py) zurück.
            if os.getenv("NEMICLI_TUI", "").lower() in ("alt", "old", "pt"):
                import screen as _screenmod
            else:
                import screen_tx as _screenmod
            tui = _screenmod.Screen()
            tui.install()          # ui.console -> Scroll-Puffer, ui.TUI = tui
        except Exception as e:
            tui = None
            ui.TUI = None
            ui.error(f"Vollbild-TUI konnte nicht starten ({fehlertext.klar(e)}) – nutze klassischen Modus.")

    import startseite
    startseite.STEUERN = _fenster_steuern          # eigenes Fenster: echte Bilder statt Zeichen-Blöcke
    with start.schritt("Startseite sammeln"):
        startseite.sammeln(seit=startseite.letzter_start())
    with start.schritt("Banner"):
        ui.banner(animate=(tui is None))   # klassisch animiert, im TUI statisch in den Puffer

    backend = None
    model = None
    strength = cfg.get("strength", M.DEFAULT_STRENGTH)
    if strength not in M.STRENGTHS:
        strength = M.DEFAULT_STRENGTH

    # 1) Gemerktes Modell vom letzten Mal wiederherstellen (ins neue Schema heben)
    gemerkt = None
    with start.schritt("Gemerktes Modell lesen"):
        gemerkt = _migrate_ref(cfg.get("model"))
    if gemerkt:
        with start.schritt("Modell verbinden"):
            try:
                backend = await make_backend(gemerkt, None, strength)
                model = gemerkt
            except Exception as e:
                ui.error(f"Gemerktes Modell '{gemerkt}' ließ sich nicht laden: {fehlertext.klar(e)}")
    # Sonst kein Modell: der Nutzer wählt mit /model (kein festes, womöglich kostenpflichtiges Modell).

    with start.schritt("Chats prüfen"):              # vor dem Fortsetzen: geladen wird aus der reparierten Datenbank
        chat_nummer = chatstore.next_id()
        chat_meldung = chatstore.beim_start()
    ctx = Ctx(backend=backend, model=model, strength=strength,
              current_chat=chat_nummer, current_prompts=[])
    _weiter = None
    with start.schritt("Gespräch fortsetzen"):
        _weiter = _gespraech_fortsetzen(ctx)
    _FORTSETZEN_NACH_MODELL[0] = ctx.backend is None
    with start.schritt("Kontext zählen"):
        _kontext_neu_zaehlen(ctx)
    import commands as _befehle                  # die KI sieht dieselbe Auswahl wie das Menü
    _befehle.AUSWAHL_JETZT = lambda cmd: _untermenue_eintraege(ctx, cmd)
    with start.schritt("Statistik"):
        stats.start_session(model)
    sicherheit.sitzung_zuruecksetzen()       # bewusst ungeschützt: ohne frische Freigaben kein Start
    with start.schritt("Papierkorb aufräumen"):  # Sicherungen älter als 30 Tage weg
        weg = snapshot.aufraeumen()
        if weg:
            ui.info(f"🗑 Papierkorb: {weg} alte Sicherung(en) entfernt.")

    # F12 sichert das ganze Gespraech - der Mitschnitt holt sich die Kopfdaten
    # hier ab, damit er nichts ueber main wissen muss.
    mitschrift.setze_quelle(lambda: {
        "chat": ctx.current_chat,
        "model": ctx.model or "-",
        "persona": PS.active().name,
        "modus": modes.label(),
        "ordner": str(Path.cwd()),
    })

    with start.schritt("Begrüßung"):
        startseite.setzen(status="bereit" if ctx.backend is not None else "ohne")
        ui.welcome(model=ctx.model or "—", mode="Chat",
                   strength=M.anzeige(ctx.strength) if ctx.strength_active() else None)
    if tui is None and _weiter:
        ui.info(f"📒 Euer Gespräch geht weiter: „{_weiter['title']}“")
    # Berichte aus dem Zeitplan, die seit dem letzten Start dazukamen: erste Zeile zeigen
    with start.schritt("Zeitplan-Berichte"):
        import zeitplan as _ZP
        for _p in _ZP.neue_berichte()[-3:]:
            if tui is None:
                ui.info(f"📋 Bericht „{_p.stem}“: {_ZP.bericht_kopfzeile(_p) or '(leer)'}  →  {_p}")
            else:
                startseite.offen_dazu(f"📋 Bericht „{_p.stem}“")
    # Systemwache: im Vollbild nebenher – Stoppen und Neustarten einer alten Wache dauert bis zu 21 Sekunden.
    with start.schritt("Wache"):
        if tui is None:
            await _wache_beim_start(False)
        else:
            _WACHE_KARTE["start"] = asyncio.create_task(_wache_beim_start(True))
    if chat_meldung:
        ui.warn("🛟 " + chat_meldung)
    with start.schritt("Auto-Backup"):
        import autobackup
        if (meldung := autobackup.beim_start()):
            ui.warn(meldung)
    if ctx.backend is None:
        ui.warn("Noch kein Modell aktiv – tippe /model zum Wählen.")
        with start.schritt("Anbieter suchen"):
            provs = {pid: p for pid, p in P.detected().items() if not p.keyless}
            if provs:
                ui.info(f"☁ Cloud-Anbieter erkannt: {', '.join(p.label for p in provs.values())}")
            if P.get("ollama").available():
                ui.info(f"🦙 Ollama läuft: {len(P.ollama_models())} Modell(e) – lokal, kein Key")
            if not provs and not P.get("ollama").available():
                ui.info("Cloud: API-Key eintragen · Lokal: Modell von Hugging Face holen – beides unter /model.")
    try:
        import fehlerwaechter
        if hinweis := fehlerwaechter.hinweis_beim_start():
            ui.warn(hinweis)
    except Exception:
        pass
    if secured_keys:
        ui.success(f"🔒 {secured_keys} API-Key(s) verschlüsselt (Windows-Umschlag) – "
                   "in der .env steht jetzt nur noch Buchstabensalat.")

    # Der eingestellte Daten-Ordner ist nicht erreichbar (Laufwerk weg,
    # Buchstabe verrutscht). NICHT stillschweigend mit leerem Gedaechtnis
    # weiterlaufen - das sieht aus wie Datenverlust und ist keiner.
    if paths.PROBLEM:
        ui.error("📁 " + paths.PROBLEM)

    # Ganz erster Start: einmalig fragen, wo der NemiCLI-Ordner liegen soll.
    # Danach steht die Antwort in der Config und es fragt nie wieder; ueber
    # /start kommt man jederzeit zurueck.
    try:
        import reich as _R
        if not _R.schon_gefragt():
            await run_reich(erststart=True)
    except Exception as e:
        ui.warn(f"Konnte das Ordner-Fenster nicht zeigen ({fehlertext.klar(e)}). "
                "Mit /start kannst du es jederzeit nachholen.")

    # Erster Start auf diesem PC? Dann auf den Assistenten hinweisen.
    # (Kein Menü hier – die Oberfläche läuft an dieser Stelle noch nicht.)
    try:
        import wizard as _W
        if _W.erster_start():
            ui.info("👋 Zum ersten Mal hier? Tippe  /einrichten  – der Installations-Assistent führt dich "
                    "durch alles Nötige.")
    except Exception:
        pass

    # Im Vollbild grüßt die Persönlichkeit auf der Startseite selbst.
    with start.schritt("Gruß"):
        if tui is None:
            mascot.greet()
            ui.console.print()
        else:
            _start_gruss(ctx)
    global AKTIVER_CTX
    AKTIVER_CTX = ctx
    asyncio.get_running_loop().create_task(von_sich_aus_abholen())   # Nachrichten aus dem freien Moment
    asyncio.get_running_loop().create_task(lernen_takt(ctx))         # Lern-LoRA: nachts im Leerlauf
    asyncio.get_running_loop().create_task(tresor_waechter(ctx))     # Siegel des Tresors im Takt prüfen
    asyncio.get_running_loop().create_task(netz_grundstock_legen())  # 🕸 mitgelieferte Notizen, nach dem Start
    asyncio.get_running_loop().create_task(planer_erinnerungen(ctx))  # 📅 Erinnerungen aus dem Office-Planer
    asyncio.get_running_loop().create_task(selbstentwurf_takt(ctx))  # Selbstentwurf: dreimal am Tag im Leerlauf
    with start.schritt("Sprüche"):
        _sprueche_im_hintergrund(ctx)
    with start.schritt("Such-Index"):
        indexdb.vorwaermen()         # im Hintergrund, weicht einer laufenden Runde: die erste Suche findet ihn fertig
        asyncio.get_running_loop().create_task(speicher_pruefen())   # Balken des Einlese-Speichers von Anfang an
    with start.schritt("Chrome-Brücke"):
        start_chrome_bridge(ctx)     # Chrome-Erweiterung: Empfang auf 127.0.0.1:9000
    with start.schritt("Skill-Wächter"):
        waechter_verbinden(ctx)      # Skill-Wächter: Zweitmeinung über das aktive Modell
    _DBG.ereignis(start.bericht(), speicher=False)

    # --sag "<text>": erste Nachricht gleich abschicken (z.B. aus dem Rechtsklick-Menü)
    start_text = _start_nachricht()
    fuer_office = os.environ.pop("NEMICLI_KLEIN", "") == "1"       # gleich öffnet sich das Office (tools/officelink.py)
    if not start_text and ctx.backend is None and tui is not None:
        start_text = "/model"                  # ohne Modell: gleich die Begrüßung (Cloud-Key · Hugging Face)
    elif not start_text and not fuer_office and config.load().get("startart") == "fenster":
        start_text = "/gui"                    # Startart „Fenster“ (/startart): gleich das Desktop-Fenster
    if start_text and tui is not None:
        tui.start_text = start_text
    elif start_text:
        await handle_line(ctx, start_text)

    try:
        if tui is not None:
            try:
                await tui.run(ctx, handle_line, session_state=SESSION,
                              model_completions=model_completions,
                              practice=practice_round)
            except Exception as e:
                # Vollbild im echten Terminal gescheitert -> sauber zurückfallen
                tui.uninstall()
                tui = None
                ui.error(f"Vollbild-TUI abgestürzt: {fehlertext.klar(e)} – wechsle in den klassischen Modus.")
                await run_classic(ctx)
        else:
            await run_classic(ctx)
    finally:
        try:
            import hintergrund
            angehalten = hintergrund.alles_anhalten()          # sonst wartet das Beenden auf jeden laufenden Befehl
        except Exception:
            angehalten = []
        stats.end_session()       # gesammelte Zahlen sichern
        if CHROME_BRIDGE is not None:
            CHROME_BRIDGE.stop()
        if (lokal := sys.modules.get("gguflokal")) is not None:
            try:
                lokal.beim_beenden()  # Gespräch des lokalen Modells in seinen Kontext-Ordner
            except Exception:
                pass

    if tui is not None:
        tui.uninstall()
    if angehalten:
        ui.info("⏹ Angehalten, weil NemiCLI endet: " + ", ".join(angehalten))
    ui.goodbye()
    if neustart.ANGEFORDERT:
        neustart.beenden()


def selftest(out=print) -> int:
    """`NemiCLI.exe --selftest` – prüft ohne Oberfläche, ob alles an Bord ist.
    Gedacht fürs Testen der gepackten exe (das Vollbild braucht ein echtes
    Terminal und lässt sich so nicht prüfen). `out` nimmt die Zeilen entgegen –
    print für die Konsole, oder eine Liste.append für /selbsttest im Chat."""
    print = out                      # alle print() unten laufen über `out`
    print(f"NemiCLI Selbsttest  ·  {VER.label()}  ·  Python {sys.version.split()[0]}  ·  "
          f"{'exe' if getattr(sys, 'frozen', False) else 'Skript'}")
    print(f"Datenordner : {paths.ROOT}")
    fehler = 0
    for mod in ("ui", "screen", "actions", "vision", "config", "chatstore",
                "learn", "emoji", "mascot", "subagents", "models", "providers",
                "pricing", "setup", "syscheck", "extlibs", "practice", "webui",
                "keyvault", "commands", "confirm", "chat", "cloud", "wizard",
                "persona", "memory", "foldersense", "webfetch", "imagegen", "sdwebui", "comfyui",
                "gesichter",
                "stats", "modes", "uvsetup",
                "textproc", "pdfgen", "paths"):
        try:
            __import__(mod)
            print(f"  ok   {mod}")
        except Exception as e:
            fehler += 1
            print(f"  FEHLT {mod}: {e}")
    import modellorte as _MO
    for rel, d in [(rel, paths.ROOT / rel) for rel in ("Bilder", "chats", "learned")] + [(_MO.WURZEL_NAME, _MO.WURZEL)]:
        print(f"  {'ok  ' if d.exists() else 'FEHLT'} Ordner {rel}")
        fehler += 0 if d.exists() else 1
    import json as _json                              # Modell-Datenbank (ohne torch lesbar)
    for name in ("bauarten", "chatformate", "hardware", "werkzeugformate"):
        try:
            daten = _json.loads((paths.ASSETS / "ggufengine" / "daten" / f"{name}.json").read_text(encoding="utf-8"))
            if not isinstance(daten.get("version"), int):
                raise ValueError("ohne 'version'")
            print(f"  ok   Modell-Datenbank {name}")
        except Exception as e:
            fehler += 1
            print(f"  FEHLT Modell-Datenbank {name}: {e}")
    try:
        import webfetch
        print(f"  ok   Allowlist: {len(webfetch.entries())} Domains")
    except Exception as e:
        fehler += 1
        print(f"  FEHLT Allowlist: {e}")
    try:                                   # Installations-Assistent: Gemma nur mit ausgeliefertem LoRA
        from einrichtungshelfer import gemmahelfer as GH
        angebot = GH.angeboten()
        print(f"  info KI-Helfer für /einrichten: {', '.join(angebot) if angebot else 'keiner – /einrichten läuft klassisch'}")
    except Exception as e:
        fehler += 1
        print(f"  FEHLT KI-Helfer für /einrichten: {e}")
    import imagegen
    grund = imagegen.missing_reason_aktiv()
    motor = imagegen.active_label()
    print(f"  {'ok   Bilder-Malen bereit  ' + motor if not grund else 'info Bilder-Malen: ' + grund.splitlines()[0]}")
    # Werkzeug-Rundlauf in NemiSandbox/: Ordner anlegen → Datei schreiben → lesen →
    # löschen. Direkt über die Werkzeug-Funktionen (ohne Rückfrage – es ist die
    # Sandbox), damit auffällt, wenn eines davon kaputt ist oder der Schutz greift.
    print("\nWerkzeuge:")
    try:
        import actions as A
        box = paths.ROOT / "NemiSandbox" / "_selbsttest"
        datei = box / "probe.txt"
        schritte = [
            ("ordner_erstellen", lambda: A._ordner_erstellen({"pfad": str(box)})),
            ("datei_schreiben", lambda: A._datei_schreiben({"pfad": str(datei),
                                                            "inhalt": "NemiCLI Selbsttest äöü"})),
            ("datei_lesen", lambda: A._datei_lesen({"pfad": str(datei)})),
            ("loeschen", lambda: A._loeschen({"pfad": str(box)})),
        ]
        for name, fn in schritte:
            r = fn()
            text = r.text if isinstance(r, A.ActionResult) else str(r)
            ok = (r.ok is not False) if isinstance(r, A.ActionResult) else True
            if name == "datei_lesen" and "äöü" not in text:
                ok = False
            fehler += 0 if ok else 1
            print(f"  {'ok  ' if ok else 'FEHLT'} {name:<18} {text.splitlines()[0][:60]}")
        if box.exists():
            fehler += 1
            print("  FEHLT Aufräumen: _selbsttest-Ordner ist noch da")
        # loeschen verschiebt in den Papierkorb – die Probe muss dort nicht liegen bleiben.
        import shutil as _sh
        for e in snapshot.letzte(3):
            if e.get("werkzeug") == "loeschen" and Path(e["original"]).resolve() == box.resolve():
                _sh.rmtree(e["kopie"], ignore_errors=True)
                print(f"  ok   Papierkorb         Probe gesichert und wieder entfernt ({snapshot.ORDNER.name}/)")
                break
        else:
            fehler += 1
            print("  FEHLT Papierkorb: loeschen hat keine Sicherung angelegt")
    except Exception as e:
        fehler += 1
        print(f"  FEHLER Werkzeuge: {e}")
    try:
        import wizard as W
        print("\nEinrichtung:")
        for s in W.check_all():
            print(f"  [{'x' if s['ok'] else ' '}] {s['titel']:<45} {s['info']}")
    except Exception as e:
        fehler += 1
        print(f"  FEHLER Assistent: {e}")
    print("\nErgebnis: " + ("alles gut ✅" if not fehler else f"{fehler} Problem(e) ❌"))
    return 0 if not fehler else 1


if __name__ == "__main__":
    if "--version" in sys.argv:
        for k, v in VER.report():
            print(f"{k:<14} {v}")
        raise SystemExit(0)
    import netzzwang                     # vor jeder Verbindung: nur https, Klartext nur zu freigegebenen lokalen Ports
    netzzwang.installieren()
    try:                                 # eigene Namensauflösungen mitschreiben (Netz-Auskunft der Wache)
        from wache import netzspur as _NS
        _NS.installieren()
    except Exception:
        pass
    try:                                 # Prozess bei der Wache anmelden: eigene Aufrufe am Ausweis, nicht am Namen
        from wache import ausweis as _AW
        _AW.anmelden()
    except Exception:
        pass
    # Eigenes Terminal-Fenster: mit --fenster, oder NemiCLI.exe (Fenster-App) ohne Hintergrund-Auftrag.
    # Das Fenster startet NemiCLI selbst in einer Pseudokonsole – ohne Windows Terminal.
    from fensterstart import HINTERGRUND as _HINTERGRUND, NEBENFENSTER as _NEBENFENSTER
    from fensterstart import sauber_beenden as _ENDE      # Nebenfenster: ohne Qt-Abbau beenden (Absturz beim Schließen)
    if "--vorpruefer-lernen" in sys.argv:    # LoRA des Wache-Vorprüfers lernen (eigener Prozess, nur auf Wunsch)
        from wache import vorpruefer_lernen as _VPL
        raise SystemExit(_VPL.hauptprogramm(sys.argv[sys.argv.index("--vorpruefer-lernen") + 1:]))
    if "--malkind" in sys.argv:          # Bilder der Wache in einem kurzen eigenen Prozess (engines/malkind.py)
        import malkind
        raise SystemExit(malkind.hauptprogramm(sys.argv[sys.argv.index("--malkind") + 1:]))
    if "--bibliothekar" in sys.argv:     # Gedächtnis einbetten in einem eigenen Prozess (tools/bibkind.py)
        import bibkind
        raise SystemExit(bibkind.hauptprogramm(sys.argv[sys.argv.index("--bibliothekar") + 1:]))
    if "--gefahren" in sys.argv:         # CVE-Liste einlesen in einem eigenen Prozess (tools/gefahren.py, /cve laden)
        import gefahren
        raise SystemExit(gefahren.hauptprogramm(sys.argv[sys.argv.index("--gefahren") + 1:]))
    if "--entpacken" in sys.argv:       # Archiv sichtbar entpacken in einem eigenen Fenster (tools/entpacken.py)
        import entpacken_quick        # Qt Quick; bei Fehlern das bisherige Fenster
        raise SystemExit(entpacken_quick.hauptprogramm(sys.argv[sys.argv.index("--entpacken") + 1:]))
    if "--kontext" in sys.argv:          # Rechtsklick-Menü: Screenshot / Bild / Antwort an NemiCLI
        import kontextmenue
        raise SystemExit(kontextmenue.main(sys.argv[sys.argv.index("--kontext") + 1:]))
    if any(a in sys.argv for a in _NEBENFENSTER):     # Absturz-Schutz wie beim Terminal-Fenster (Debugbericht an)
        import debugbericht as _DBG_F
        _DBG_F.fenster_schutz("nebenfenster", "Nebenfenster")
    if "--gui" in sys.argv:              # GUI-Fenster (verbindet sich mit einer laufenden Sitzung)
        import gui_quick                 # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(gui_quick.starten())
    if "--nemiview" in sys.argv:         # NemiView: Appstore und Apps mit eigener Engine (/appstore)
        from nemiview.fenster import starten as nemiview_starten
        _ENDE(nemiview_starten(sys.argv[sys.argv.index("--nemiview") + 1:]))
    if "--seitenbild" in sys.argv:       # seite_ansehen: lokale Seite unsichtbar mit NemiView laden
        from nemiview.bild import main as seitenbild
        raise SystemExit(seitenbild(sys.argv[sys.argv.index("--seitenbild") + 1:]))
    if "--buehne" in sys.argv:              # Bühne (/buehne): die aktive Persönlichkeit groß im eigenen Fenster
        import buehne_quick
        _ENDE(buehne_quick.starten())
    if "--gruppe" in sys.argv:           # Gruppenrunde (/gruppe): mehrere Persönlichkeiten im Gruppenchat
        import gruppe_quick
        _ENDE(gruppe_quick.starten())
    if "--musik" in sys.argv:            # Musik-Fenster (/musik, verbindet sich mit einer laufenden Sitzung)
        import musik_quick           # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(musik_quick.starten())
    if "--control" in sys.argv:          # Nemi Controllcenter (/control): Einstellungen, Gesundheit, KI-Helfer
        import control_quick         # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(control_quick.starten())
    if "--wachefenster" in sys.argv:     # Wache-Fenster (/wache fenster): Alarme, Steckbrief, Wache-KI
        import wache_quick            # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(wache_quick.starten())
    if "--bildwerkstatt" in sys.argv:    # Bild-Werkstatt (/pic, /atelier, /lora): Reiter 🎨 Malen und 🧬 LoRA
        import bildwerkstatt         # Qt Quick je Reiter; bei Fehlern das bisherige Widget
        _ENDE(bildwerkstatt.starten(sys.argv[sys.argv.index("--bildwerkstatt") + 1:]))
    if "--office" in sys.argv:           # Nemi Office (/office): Schreiben und Tabelle, Nemi über die Sitzung
        import office_quick          # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(office_quick.starten(sys.argv[sys.argv.index("--office") + 1:]))
    if "--charaktere" in sys.argv:       # Charakter-Galerie (/charakter, verbindet sich mit einer laufenden Sitzung)
        import charakter_quick       # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(charakter_quick.starten())
    if "--scanfenster" in sys.argv:      # Scan-Fenster der Wache (Schnell- oder Vollscan)
        import scan_fenster
        _i = sys.argv.index("--scanfenster")
        _ENDE(scan_fenster.starten(sys.argv[_i + 1] if len(sys.argv) > _i + 1 else "schnell"))
    if "--termin" in sys.argv:           # Zeitplan des Auto-Vollscans (/wache termin)
        import termin_quick           # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(termin_quick.starten())
    if "--zeitplan" in sys.argv:         # Zeitplan-Aufträge (/zeitplan, Vorschläge der KI)
        import zeitplan_quick        # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(zeitplan_quick.starten())
    if "--kompass" in sys.argv:          # Kompass: Befehle neben dem Terminal (/kompass an, verbindet sich mit der Sitzung)
        import kompass_quick         # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(kompass_quick.starten())
    if "--kern" in sys.argv:             # Kern-Fenster (/kern → ändern, verbindet sich mit einer laufenden Sitzung)
        import kern_quick             # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(kern_quick.starten())
    if "--cockpit" in sys.argv:          # Cockpit-Fenster (F3, verbindet sich mit einer laufenden Sitzung)
        import cockpit_quick         # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(cockpit_quick.starten())
    if "--kopf" in sys.argv:             # Kopf-Editor (/charakter kopf, verbindet sich mit einer laufenden Sitzung)
        import kopf_quick            # Qt Quick; bei Fehlern das bisherige Fenster
        _ENDE(kopf_quick.starten())
    if "--vorschau" in sys.argv:         # kleines Fenster mit bewegtem Porträt (portraet_bewegen)
        import vorschau_fenster
        _i = sys.argv.index("--vorschau")
        _dauer = sys.argv[_i + 2] if len(sys.argv) > _i + 2 else ""
        raise SystemExit(vorschau_fenster.zeigen(sys.argv[_i + 1] if len(sys.argv) > _i + 1 else "",
                                                 int(_dauer) if _dauer.isdigit() else 0))
    if "--fenster" in sys.argv or (getattr(sys, "frozen", False) and sys.stdout is None
                                   and not any(a in sys.argv for a in _HINTERGRUND)):
        import terminal_fenster as _TF
        import fensterstart as _FS
        _TF.schutz_starten()                 # Fehler-Haken und faulthandler (Debugbericht „fenster“)
        _kind = _FS.kind_befehl(sys.argv, bool(getattr(sys, "frozen", False)), Path(__file__).resolve())
        raise SystemExit(_TF.starten(_kind, ordner=os.getcwd()))
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    if "--bild" in sys.argv:             # Bild malen ohne Oberfläche (zum Testen)
        import imagegen
        _i = sys.argv.index("--bild")
        _prompt = sys.argv[_i + 1] if len(sys.argv) > _i + 1 else "a red fox in a forest"
        _g = imagegen.missing_reason_aktiv()
        if _g:
            print(_g)
            raise SystemExit(1)
        _opts = imagegen.parse_opts(_prompt)      # --steps/--size/--seed ... erlaubt
        _text = _opts.pop("prompt", _prompt)
        print(f"male: {_text}  ({imagegen.device_info()})")
        _erlaubt = ("model", "neg", "steps", "cfg", "size", "seed", "sampler")
        _res = imagegen.paint(_text, on_status=lambda m: print("  ", m), von_ki=False,
                              **{k: v for k, v in _opts.items() if k in _erlaubt})
        print("fertig:", _res)
        raise SystemExit(0)
    if "--vollscan" in sys.argv:         # Vollscan aller Laufwerke (eigener Prozess, ohne Fenster)
        from wache import vollscan as _VS
        raise SystemExit(_VS.hauptprogramm())
    if "--schnellscan" in sys.argv:      # Schnellscan der üblichen Verstecke (eigener Prozess, ohne Fenster)
        from wache import schnellscan as _SS
        raise SystemExit(_SS.hauptprogramm())
    if "--wache" in sys.argv:            # Systemwache als Hintergrund-Prozess (Tray)
        try:
            from wache import ORDNER as _WO
            _WO.mkdir(parents=True, exist_ok=True)
            if sys.stdout is None or "--ohne-tray" not in sys.argv:
                _lp = _WO / "dienst.log"
                if _lp.exists() and _lp.stat().st_size > 5_000_000:
                    _lp.replace(_lp.with_suffix(".log.1"))
                _log = open(_lp, "a", encoding="utf-8", errors="replace", buffering=1)

                class _OhneFarben:
                    """Farbcodes raus, bevor es in die Datei geht – sonst ist das
                    Log voller Steuerzeichen, die kein Editor lesbar zeigt."""
                    _re = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

                    def write(self, s):
                        return _log.write(self._re.sub("", s))

                    def flush(self):
                        _log.flush()

                    def __getattr__(self, name):
                        return getattr(_log, name)

                sys.stdout = sys.stderr = _OhneFarben()
                # Die Antworten der Persönlichkeit (Kästen, Nachgedacht-Zeilen …)
                # stehen komplett in Berichte/Wache_*.md – im Dienst-Log wären sie
                # nur Ballast. Hier bleiben nur die Zeilen des Dienstes selbst.
                ui.console.quiet = True
            print(f"\n===== {time.strftime('%d.%m.%Y %H:%M:%S')} Wache startet =====")
        except Exception:
            pass
        import debugbericht as _DBG
        _DBG.starten("wache")
        raise SystemExit(wache_lauf())
    if "--auftrag" in sys.argv:          # Zeitplan: ohne Fenster, Antwort wird Bericht
        _i = sys.argv.index("--auftrag")
        _name = " ".join(sys.argv[_i + 1:]).strip()
        if not _name:
            print("--auftrag braucht den Namen des Auftrags (Zeitplan/<name>.json).")
            raise SystemExit(2)
        # Unter pythonw.exe gibt es keine Konsole – alles, was NemiCLI sonst ins
        # Terminal malt, landet in einer Log-Datei neben den Berichten.
        try:
            import zeitplan as _ZP
            _ZP.BERICHTE.mkdir(parents=True, exist_ok=True)
            _log = open(_ZP.BERICHTE / f"{_ZP.sauberer_name(_name) or 'auftrag'}.log",
                        "a", encoding="utf-8", errors="replace")
            sys.stdout = sys.stderr = _log
            print(f"\n===== {time.strftime('%d.%m.%Y %H:%M:%S')} Auftrag {_name!r} =====")
        except Exception:
            pass
        raise SystemExit(asyncio.run(auftrag_lauf(_name)))
    if "--systemcheck" in sys.argv:      # Bericht ohne Oberfläche (auch zum Testen)
        import syscheck
        _rep = syscheck.report(True)
        ui.system_panel(_rep, syscheck.todo(_rep))
        if "--debug" in sys.argv:        # Rohdaten zum Fehlersuchen
            import json
            print(json.dumps(_rep["torch"], indent=2, ensure_ascii=False))
        raise SystemExit(0)
    try:
        import stimme as _ST
        _ST.AKTIV = True                 # nur das große NemiCLI spricht, nicht Wache oder Aufträge
    except Exception:
        pass
    neustart.warten(sys.argv)            # /restart außerhalb des eigenen Fensters: erst nach dem alten Prozess
    asyncio.run(main())
