"""main_dienste.py – Lernen, Brücken (Chrome, Fenster), Bibliothekar, Einrichtung.

Teil von main.py: läuft im selben Namensraum wie main.py (main._teil_laden) – eine Datei,
nur auf vier verteilt. Namen aus den anderen Teilen sind hier also da, ohne Import."""
# ruff: noqa: F821


async def skill_anlegen(backend, records: list[dict]) -> tuple[str, str | None, str] | None:
    """Nach einer größeren gelungenen Aufgabe: lohnt sich ein neuer Skill? Gespeichert wird nur,
    was der Skill-Wächter durchlässt; ein vorhandener Skill wird hier nie überschrieben.
    (Name, None, Beschreibung) = angelegt · (Name, Grund, "") = aufgehalten · None = keiner."""
    import lernschleife as LS
    import skills
    import skillwaechter
    verlauf = _rueckblick(backend)
    if not verlauf:
        return None
    vorhanden = "".join(f"\n- {s.name} — {s.beschreibung}" for s in skills.alle())
    f = LS.skill_lesen(await backend.ask_once(LS.neu_prompt(vorhanden, verlauf, records), LS.NEU_SYSTEM))
    if f is None or skills.finden(f["name"]) is not None:
        return None
    if (grund := await asyncio.to_thread(skillwaechter.pruefen, **f, neu_angelegt=True, fremd=False,
                                         zaehlen=False, quelle="neu")):
        return f["name"], grund, ""
    skills.schreiben(**f)
    skillwaechter.gespeichert(f["name"], "neu")
    return f["name"], None, f"{f['beschreibung']} (wann: {f['wann']})"


async def skill_zweitmeinung(backend, felder: dict, alt: str | None) -> str | None:
    """Zweite Prüfung einer Skill-Änderung durch das Modell (mit den Vorlieben des Nutzers)."""
    import skillwaechter as W
    vorlieben = [memory.entschaerfen(e["text"]) for e in memory.all_entries() if e.get("kind") == "vorliebe"]
    return W.zweit_lesen(await backend.ask_once(W.zweit_prompt(felder, alt, vorlieben[-20:]), W.ZWEIT_SYSTEM))


def waechter_verbinden(ctx: "Ctx") -> None:
    """Skill-Wächter mit der Sitzung verbinden: seine Zweitmeinung fragt das aktive Modell.
    Der Wächter ruft sie aus dem Werkzeug-Thread; die Schleife ist dann frei."""
    import skillwaechter
    loop = asyncio.get_running_loop()

    def zweitmeinung(felder: dict, alt: str | None) -> str | None:
        backend = ctx.backend
        if backend is None:
            return None
        try:
            if asyncio.get_running_loop() is loop:        # auf der Schleife selbst nie blockieren
                return None
        except RuntimeError:
            pass
        return asyncio.run_coroutine_threadsafe(skill_zweitmeinung(backend, felder, alt), loop).result(timeout=180)

    skillwaechter.ZWEITMEINUNG = zweitmeinung


def _skill_strichliste(diese: list[str], betroffen: list[str], wer: str) -> None:
    """Benutzt/Probleme zählen; einmaliger Hinweis (Nutzer und Persönlichkeit `wer`), wenn ein
    Skill wackelig wird."""
    import lernschleife as LS
    import skills
    for k in diese:
        skills.zaehlen(k, benutzt=1)
    for k in betroffen:
        st = skills.zaehlen(k, probleme=1)
        if st and skills.wackelig(st) and st["probleme"] == 3:
            s = next((x for x in skills.alle() if x.kennung == k), None)
            ui.info(f"🧩 Skill „{s.name if s else k}“ macht oft Probleme ({skills.bilanz(st)}) – "
                    "er wird bei jedem Problem nachgebessert; /skills zeigt alle Bilanzen.")
            LS.melden(f"Skill „{s.name if s else k}“ ist als wackelig markiert ({skills.bilanz(st)}).", wer)


_LERN_AUFGABEN: set = set()          # laufende Hintergrund-Aufgaben (Referenz halten)


def lernen_planen(ctx: "Ctx", nutzertext: str, records: list[dict], web: bool,
                  weg: list[dict] | None = None) -> None:
    """Automatisch reflektieren, wenn die Runde einen Anlass hat (lernschleife.anlass), und
    sichern, was gerade aus dem Kontext gekürzt wurde (`weg`). Skills: Strichliste führen,
    nach Problemen nachbessern, nach einer größeren Aufgabe ggf. einen neuen anlegen.
    Läuft im Hintergrund unter TURN_LOCK – die nächste Runde wartet kurz, statt mit der
    Reflexion um das Modell zu konkurrieren. Nach Web-Inhalt in der Runde kein Rückblick auf sie."""
    import lernschleife as LS
    import skills
    wer = PS.active().key                         # alles hier gehört dieser Persönlichkeit
    diese, vorige = LS.runde_abschliessen(wer)
    anlass = LS.anlass(nutzertext, records)
    verdacht = LS.betroffen(anlass, diese, vorige)
    try:
        _skill_strichliste(diese, verdacht, wer)
    except Exception:
        pass
    backend = ctx.backend
    if backend is None or not LS.an():
        return
    grund = None if web else anlass
    pflegen = [] if web or not skills.selbst() else verdacht[:2]
    anlegen = not web and skills.selbst() and LS.neuer_skill_anlass(anlass, records, diese)
    if grund is None and not weg and not pflegen and not anlegen:
        return

    async def lauf() -> None:
        saved, skill_meldungen = [], []
        async with TURN_LOCK:
            if ctx.backend is not backend or PS.active().key != wer:   # Modell/Persönlichkeit gewechselt
                return
            try:
                if weg:
                    saved += await reflexion(backend, LS.SICHERN, nachrichten=weg, max_zeilen=5)
                if grund:
                    saved += await reflexion(backend, LS.zusatz(grund, records))
            except Exception:
                pass
            for k in pflegen:
                try:
                    if (erg := await skill_pflegen(backend, k, anlass)):
                        skill_meldungen.append(("verbessert", *erg))
                except Exception:
                    pass
            if anlegen:
                try:
                    if (erg := await skill_anlegen(backend, records)):
                        skill_meldungen.append(("neu", *erg))
                except Exception:
                    pass
        for art, name, grund_w, was in skill_meldungen:
            if grund_w:
                ui.info(f"🛡 Skill-Wächter hielt „{name}“ auf: {grund_w}.")
                LS.melden(f"Der Skill-Wächter hielt deine Änderung an Skill „{name}“ auf: {grund_w}.", wer)
            elif art == "verbessert":
                ui.info(f"🧩 Skill „{name}“ verbessert.")
                LS.melden(f"Skill „{name}“ nach einem Problem verbessert – {was or 'kleine Änderung'}.", wer)
            else:
                ui.info(f"🧩 Neuer Skill: „{name}“.")
                LS.melden(f"Neuen Skill „{name}“ angelegt: {was}.", wer)
        if saved:
            ui.info("🪞 Gelernt: " + "  ·  ".join(f"{art}: {t}" if t else art for art, t in saved))
            LS.melden("Ins Gedächtnis übernommen: "
                      + "; ".join(f"{art} „{t}“" if t else art for art, t in saved) + ".", wer)
            await bibliothekar(ctx.current_chat)
            memory.release_encoder()

    aufgabe = asyncio.get_running_loop().create_task(lauf())
    _LERN_AUFGABEN.add(aufgabe)
    aufgabe.add_done_callback(_LERN_AUFGABEN.discard)


def pflege_planen(ctx: "Ctx") -> None:
    """Gedächtnis-Pflege im Hintergrund, nur mit einem Cloud-Modell: wenn die KI sie wünscht (Werkzeug
    gedaechtnis_aufraeumen) oder der Takt um ist und sich genug angesammelt hat. Hält TURN_LOCK nicht –
    die Anfrage geht ins Netz, der Chat läuft weiter."""
    import ersatzbank
    import gedaechtnispflege as GP
    backend, ref = ctx.backend, ctx.model
    if backend is None or not ersatzbank.ist_cloud(ref):
        return
    if not GP.nachsehen():
        return
    wer = PS.active().key

    async def lauf() -> None:
        import lernschleife as LS
        try:
            k = await asyncio.to_thread(GP.kandidaten)
            if not GP.faellig(k, zuletzt=GP.zuletzt()):
                GP.spaeter()
                return
            erg = await GP.pflegen(backend, ref, bauen=cloud_backend, k=k)
        except Exception as e:
            try:
                import debugbericht
                debugbericht.ereignis(f"Gedächtnis-Pflege fehlgeschlagen: {type(e).__name__}: {e}")
            except Exception:
                pass
            return
        if erg.get("laeuft") or not erg.get("kandidaten"):
            return
        text = GP.bericht_text(erg)
        ui.info("🗜 " + text)
        LS.melden(text, wer)
        if erg.get("zusammen") or erg.get("veraltet"):
            await bibliothekar(ctx.current_chat)

    aufgabe = asyncio.get_running_loop().create_task(lauf())
    _LERN_AUFGABEN.add(aufgabe)
    aufgabe.add_done_callback(_LERN_AUFGABEN.discard)


# Selbstentwurf im Takt (lernschleife): je Fenster eine Runde im Leerlauf, dazu bei /reflektieren.
SE_PRUEF_S = 60.0            # so oft schaut der Takt nach
SE_RUHE_S = 120.0            # so lange ohne Eingabe, dann gilt das Terminal als frei


def _selbstentwurf_darf(ref) -> tuple[bool, str]:
    try:
        import modellgroesse as MG
        return MG.darf_selbst_umschreiben(ref)
    except Exception as e:
        return False, f"Modellgröße nicht prüfbar ({type(e).__name__})"


async def selbstentwurf_runde(backend) -> tuple[bool, str]:
    """Die aktive Persönlichkeit sieht ihren Selbstentwurf an und ändert ihn ggf. – nur mit dem Werkzeug
    selbstentwurf, ohne den Hauptverlauf. Rückgabe: (geändert, Grund)."""
    import json
    import lernschleife as LS
    import selbstentwurf as SE
    vorher = SE.stand_zeilen()
    prompt = LS.selbstentwurf_prompt(SE.reflexions_auftrag(), _rueckblick(backend))
    system = LS.SE_SYSTEM.format(name=PS.active().name)
    grund = ""
    for _ in range(LS.SE_SCHRITTE):
        acts, _rest = actions.parse_actions(await backend.ask_once(prompt, system) or "")
        acts = [a for a in acts if a.get("tool") == "selbstentwurf"][:1]
        if not acts:
            break
        res = await actions.run(acts[0])
        aendert = bool(acts[0].get("felder")) or str(acts[0].get("aktion") or "") in ("schreiben", "zurueck", "zurück")
        protokoll.schreibe("selbstentwurf", actions.describe(acts[0]), "success" if res.ok else "failed",
                           veraendernd=aendert, wer=PS.active().name, ergebnis=res.text)
        if res.ok and acts[0].get("felder"):
            grund = " ".join(str(acts[0].get("grund") or "").split())[:200]
            break
        prompt += (f"\n\nDein Block: {json.dumps(acts[0], ensure_ascii=False)[:800]}\n"
                   f"Ergebnis: {str(res.text)[:1500]}\n\nDein Werkzeug-Block oder KEINE:")
    return SE.stand_zeilen() != vorher, grund


def _selbstentwurf_melden(name: str, wer: str, grund: str) -> None:
    import lernschleife as LS
    ui.info(f"🪞 {name} hat den Selbstentwurf angepasst" + (f": {grund}" if grund else "."))
    LS.melden("Du hast deinen Selbstentwurf angepasst" + (f": {grund}" if grund else "") + ".", wer)


def _terminal_frei(tui) -> bool:
    """Keine Antwort läuft, kein Fenster offen, nichts getippt und SE_RUHE_S ohne Eingabe."""
    if TURN_LOCK.locked():
        return False
    if tui is None:
        return True
    if getattr(tui, "busy", False) or getattr(tui, "_modal", None) is not None:
        return False
    if str(getattr(getattr(tui, "_input", None), "text", "") or "").strip():
        return False
    return time.monotonic() - float(getattr(tui, "_last_input", 0.0) or 0.0) >= SE_RUHE_S


async def selbstentwurf_takt_lauf(ctx: "Ctx") -> bool:
    """Die fällige Runde des laufenden Fensters: nur im Gespräch im Vordergrund, mit erlaubtem Modell,
    unter TURN_LOCK. True = gelaufen."""
    import lernschleife as LS
    backend, ref = ctx.backend, ctx.model
    if backend is None or not LS.selbstentwurf_an() or sicherheit.vordergrund_grund():
        return False
    p = PS.active()
    if PS.ist_leer(p):
        return False
    if not LS.selbstentwurf_faellig(p.name) or not _selbstentwurf_darf(ref)[0]:
        return False
    async with TURN_LOCK:
        if ctx.backend is not backend or PS.active().key != p.key or not LS.selbstentwurf_faellig(p.name):
            return False
        LS.selbstentwurf_erledigt(p.name)
        try:
            angepasst, grund = await selbstentwurf_runde(backend)
        except Exception as e:
            try:
                import debugbericht
                debugbericht.ereignis(f"Selbstentwurf-Runde fehlgeschlagen: {type(e).__name__}: {e}")
            except Exception:
                pass
            return True
    if angepasst:
        _selbstentwurf_melden(p.name, p.key, grund)
    return True


TRESOR_PRUEF_S = 15.0
_LETZTER_CTX: list = [None]                 # die Sitzung (handle_line setzt sie) – für Wege ohne ctx


def ctx_global():
    return _LETZTER_CTX[0]


def _gedaechtnis_herkunft() -> dict:
    """Herkunft neuer Notizen (memory.herkunft_geber): Modell, Chat und Persönlichkeit der laufenden Sitzung."""
    ctx = _LETZTER_CTX[0]
    try:
        wer = PS.active().name
    except Exception:
        wer = ""
    return {"von": getattr(ctx, "model", "") or "", "chat": getattr(ctx, "current_chat", None), "wer": wer}


memory.herkunft_geber = _gedaechtnis_herkunft


async def tresor_waechter(ctx: "Ctx") -> None:
    """Der Wächter des Tresors: alle TRESOR_PRUEF_S das Siegel prüfen. Passt der Tresor nicht mehr (von außen
    verändert, ersetzt, alter Stand), vernichtet tresor.pruefen() ihn sofort – hier nur Bescheid geben."""
    import tresor
    zuletzt = ""                               # derselbe Fehler steht nur einmal im Bericht, nicht alle 15 s
    while True:
        await asyncio.sleep(TRESOR_PRUEF_S)
        try:
            if await asyncio.to_thread(tresor.pruefen) == "vernichtet":
                tresor_vernichtet_melden()
            zuletzt = ""
        except Exception as e:
            text = f"{type(e).__name__}: {e}"
            if text != zuletzt:
                zuletzt = text
                try:
                    import debugbericht
                    debugbericht.ereignis(f"Tresor-Wächter: Siegel-Prüfung fehlgeschlagen – {text}")
                except Exception:
                    pass


PLANER_PRUEF_S = 60.0


async def planer_erinnerungen(ctx: "Ctx") -> None:
    """📅 Erinnerungen aus dem Planer von Nemi Office (Ordner der aktiven Persönlichkeit) im Chat melden.
    Das Office-Fenster schaut auch nach; jede Erinnerung kommt nur einmal (buero.planer.erinnert_markieren)."""
    from buero import planer as PL
    import profilordner
    while True:
        await asyncio.sleep(PLANER_PRUEF_S)
        try:
            texte = await asyncio.to_thread(PL.faellige_melden, profilordner.ordner("Office", anlegen=False))
        except Exception:
            continue
        for text in texte:
            ui.erinnerung(f"🔔 Erinnerung: {text}")


def tresor_vernichtet_melden() -> None:
    import tresor
    grund = tresor.ZUSTAND.get("vernichtet") or "Siegel verletzt"
    ui.error(f"🚨 Tresor vernichtet: {grund}. Alle API-Schlüssel und das ChatGPT-Konto sind weg – trag sie im "
             "Controllcenter (/control → 🔐 Tresor) neu ein.")
    if CONTROL_BRUECKE is not None and CONTROL_BRUECKE.verbunden():
        CONTROL_BRUECKE.senden({"t": "tresor_vernichtet", "grund": grund})


async def control_oeffnen(ctx: "Ctx", seite: str = "") -> bool:
    """Controllcenter öffnen oder nach vorne holen, auf Wunsch gleich auf einer Seite. True, wenn es schon offen war."""
    global CONTROL_BRUECKE  # noqa: PLW0603
    if CONTROL_BRUECKE is None:
        CONTROL_BRUECKE = await start_control(ctx)
    if CONTROL_BRUECKE.verbunden():
        if seite:
            CONTROL_BRUECKE.senden({"t": "seite_zeigen", "id": seite})
        CONTROL_BRUECKE.senden({"t": "vorne"})
        return True
    CONTROL_BRUECKE.seiten_wunsch = seite
    gui_oeffnen(CONTROL_BRUECKE, "--control")
    return False


async def einrichten_beim_ersten_mal(ctx: "Ctx") -> None:
    """Fehlt die Grundlage (venv), öffnet sich 🧭 Einrichten einmal von selbst. Danach nur noch auf Wunsch."""
    import einrichtseite
    if os.environ.get("NEMICLI_TESTLAUF") or config.load().get("einrichten_gezeigt"):
        return
    if not await asyncio.to_thread(einrichtseite.grundlage_fehlt):
        return
    await asyncio.sleep(2)                              # erst steht die Oberfläche
    config.update(einrichten_gezeigt=True)
    await control_oeffnen(ctx, "einrichten")
    ui.info("🧭 Willkommen! Im Controllcenter ist „Einrichten“ offen. Dort holst du mit einem Klick, was noch fehlt.")


async def tresor_zeigen(ctx: "Ctx", name: str = "", titel: str = "") -> None:
    """Schlüssel nur im Controllcenter eintragen: öffnet es auf der Tresor-Seite (mit dem gewünschten Eintrag)."""
    global CONTROL_BRUECKE  # noqa: PLW0603
    if CONTROL_BRUECKE is None:
        CONTROL_BRUECKE = await start_control(ctx)
    CONTROL_BRUECKE.tresor_wunsch = name
    if CONTROL_BRUECKE.verbunden():
        CONTROL_BRUECKE.senden({"t": "tresor_zeigen", "name": name})
        CONTROL_BRUECKE.senden({"t": "vorne"})
    else:
        gui_oeffnen(CONTROL_BRUECKE, "--control")
    ui.info(f"🔐 {titel + ': ' if titel else ''}Schlüssel trägst du nur im Controllcenter ein – ich hab es dir auf "
            "🔐 Tresor geöffnet. Danach geht es hier weiter.")


LERNEN: dict = {"nacht": False, "text": ""}   # nächtliches Lern-LoRA: läuft gerade? letzter Stand
LERN_PRUEF_S = 300.0


async def lernen_takt(ctx: "Ctx") -> None:
    """Nachts im Leerlauf (Vollbild): das Lern-LoRA der aktiven Persönlichkeit trainieren – einmal je Nacht,
    nur wenn es an ist, ein lokales GGUF-Modell aktiv ist und genug Neues dazukam. Eine Eingabe hält es an.
    torch & Co. laden erst, wenn das Lern-LoRA eingeschaltet ist."""
    import importlib
    import config
    LL = T = None
    while True:
        await asyncio.sleep(LERN_PRUEF_S)
        try:
            if not config.load().get("lern_lora", False):
                continue
            if LL is None:
                # Im Hintergrund laden: der Import holt torch & Co. und hielte die Oberfläche sonst Sekunden an.
                LL, T = await asyncio.to_thread(lambda: (importlib.import_module("loramotor.lernlora"),
                                                         importlib.import_module("loramotor.training")))
            tui = ui.TUI
            if tui is None or not LL.nacht_faellig() or T.laeuft():
                continue
            if getattr(tui, "busy", False) or time.monotonic() - float(getattr(tui, "_last_input", 0.0) or 0.0) \
                    < LL.RUHE_S:
                continue
            gguf = lern_gguf(ctx)
            if gguf is None:
                continue
            LL.versucht()                               # je Nacht ein Versuch, auch wenn er scheitert
            if not await asyncio.to_thread(LL.lohnt, gguf):
                continue
            erg = await lernen_ausfuehren(ctx, gguf, nacht=True)
            ui.info(f"🌙 Nacht-Lernen fertig: {erg['beispiele']} Beispiele, {len(erg['themen'])} Thema/Themen.")
        except Exception as e:
            try:
                import debugbericht
                debugbericht.ereignis(f"Nacht-Lernen: {type(e).__name__}: {e}")
            except Exception:
                pass


async def selbstentwurf_takt(ctx: "Ctx") -> None:
    """Läuft neben der Sitzung im Vollbild: je SE_PRUEF_S nachsehen, ob eine Runde fällig und das Terminal
    frei ist."""
    while True:
        await asyncio.sleep(SE_PRUEF_S)
        try:
            if ui.TUI is not None and _terminal_frei(ui.TUI):
                await selbstentwurf_takt_lauf(ctx)
        except Exception:
            pass


def selbstentwurf_planen(ctx: "Ctx") -> None:
    """Klassik-Oberfläche (dort kein Leerlauf-Takt): die fällige Runde nach der Runde im Hintergrund."""
    if ui.TUI is not None:
        return
    aufgabe = asyncio.get_running_loop().create_task(selbstentwurf_takt_lauf(ctx))
    _LERN_AUFGABEN.add(aufgabe)
    aufgabe.add_done_callback(_LERN_AUFGABEN.discard)


async def selbstentwurf_jetzt(ctx: "Ctx") -> None:
    """/reflektieren: nach der Reflexion die Selbstentwurf-Runde – zusätzlich, die drei Runden am Tag bleiben.
    Ohne TURN_LOCK – /reflektieren kann aus dem Menü der KI kommen, deren Zug ihn hält."""
    darf, warum = _selbstentwurf_darf(ctx.model)
    if not darf:
        ui.info(f"🪞 Selbstentwurf nicht angesehen: {warum or 'dieses Modell darf ihn nicht umschreiben'}.")
        return
    p = PS.active()
    with ui.thinking("sieht den Selbstentwurf an"):
        try:
            angepasst, grund = await selbstentwurf_runde(ctx.backend)
        except Exception as e:
            ui.error(f"Selbstentwurf fehlgeschlagen: {fehlertext.klar(e)}")
            return
    if angepasst:
        _selbstentwurf_melden(p.name, p.key, grund)
    else:
        ui.info(f"🪞 {p.name} hat den Selbstentwurf angesehen – passt so.")


def _kugel_stand() -> dict | None:
    """Kugel-Bild wie die Kugel es wählt (Stimmung, sonst neutral; „kugel“ = ohne Bild),
    dazu das Denk-Bild. stand ändert sich, wenn ein Bild neu gemalt wurde."""
    from wache import steuerung
    try:
        da = steuerung.bilder(PS.active().name)
        stimmung = str(steuerung.lesen().get("stimmung") or "")
        aktuell = stimmung if stimmung in da else ""
        if stimmung == "kugel" or aktuell not in da:
            return None
        denkt = "denkt" if "denkt" in da else None
        stand = f"{PS.active().key}:{max(int(da[k].stat().st_mtime) for k in (aktuell, denkt) if k is not None)}"
    except OSError:
        return None
    return {"aktuell": aktuell, "denkt": denkt, "stand": stand}


def fenster_gesichter() -> dict[str, str]:
    """Gesichter der Fenster-Kugel: Standard, „denkt“, „froh“, „stolz“ und „bewegt“ – nur vorhandene Dateien."""
    raus = {}
    try:
        import profilbild
        from wache import steuerung
        name = PS.active().name
        bilder = steuerung.bilder(name)
        for stimmung in ("denkt", "froh", "stolz"):
            if stimmung in bilder:
                raus[stimmung] = str(bilder[stimmung])
        if (p := profilbild.pfad()) is not None:
            raus[""] = str(p)
        if (b := steuerung.bewegtes_portraet(name)) is not None:
            raus["bewegt"] = str(b)
    except Exception:
        pass
    return raus


def _fenster_farben() -> dict:
    """Farbschema der Fenster wie in /gui (Terminal-Theme, helles Gegenstück bei gui_hell) und ob es hell ist."""
    import design
    import kontrast
    name = design.palette_name()
    if config.load().get("gui_hell"):
        name = design.HELL.get(name, name)
    farben = dict(design.PALETTEN[name])
    return {"farben": farben, "hell": kontrast.helligkeit(farben["grund"]) > 0.5}


def _profil_stand() -> str | None:
    """Kennung des Profilbilds (Persönlichkeit + Änderungszeit) – ändert sie sich, lädt die Seitenleiste neu."""
    try:
        import profilbild
        p = profilbild.pfad()
        return f"{PS.active().key}:{p.name}:{int(p.stat().st_mtime)}" if p is not None else None
    except OSError:
        return None


def start_chrome_bridge(ctx: "Ctx") -> None:
    """Empfangsstelle für die Chrome-Erweiterung starten – nur 127.0.0.1, mit Schlüssel.
    Läuft still mit; schlägt der Port fehl, sagt /chrome warum."""
    global CHROME_BRIDGE
    import chromebridge
    if not chromebridge.empfang_an():                # im Controlcenter abgeschaltet: der Port bleibt zu
        return

    async def beantworten(auftrag: str, fremd: str) -> str:
        """Rechtsklick: ein Chat-Zug ohne Werkzeuge. Der Seitentext kommt nur als Fremdinhalt
        dazu – Pfade darin werden nie geöffnet, nichts wird angehängt. Zurück kommt der Antworttext."""
        if ctx.backend is None:
            raise RuntimeError("Kein Modell aktiv – in NemiCLI /model wählen.")
        import kontextmenue
        fertig = {"text": "", "fehler": ""}

        def senden(ev: dict) -> None:
            if ev.get("t") == "answer_end" and ev.get("clean") and not ev.get("abgebrochen"):
                fertig["text"] = ev["clean"]
            elif ev.get("t") == "error":
                fertig["fehler"] = ev.get("text") or "Fehler"

        async def fragen(*_a, **_k) -> str:
            return "no"

        await _fenster_zug(ctx, auftrag, senden, fragen, erlaubt=frozenset(), quelle="chrome",
                           kopf="🐈 Chrome", zusatz=fremd, fremd=True, anzeige=auftrag.split(".", 1)[0])
        _gui_spiegeln(ctx)
        if fertig["fehler"] and not fertig["text"]:
            raise RuntimeError(fertig["fehler"])
        return kontextmenue.antwort_text(fertig["text"]) if fertig["text"] else ""

    async def chatten(auftrag: dict, senden, fragen) -> None:
        """Seitenleiste: Chat-Zug wie im GUI-Modus „Chat“, dazu die Browser-Hand für den offenen Tab;
        danach zieht das GUI-Fenster mit."""
        import browserhand
        hand = auftrag.get("hand")
        erlaubt = CHAT_WERKZEUGE | browserhand.WERKZEUGE if hand else CHAT_WERKZEUGE
        zusatz = (browserhand.ANLEITUNG if hand else "") + auftrag["zusatz"]
        with contextlib.ExitStack() as stapel:
            if hand:
                stapel.enter_context(browserhand.leitung(browserhand.senden_ueber(hand, asyncio.get_running_loop())))
            await _fenster_zug(ctx, auftrag["text"], senden, fragen, erlaubt=erlaubt,
                               quelle="chrome", kopf="🐈 Chrome", zusatz=zusatz,
                               bilder=auftrag["bilder"], fremd=auftrag["fremd"], anzeige=auftrag["anzeige"])
        _gui_spiegeln(ctx)

    async def zustand() -> dict:
        p = PS.active()
        return {"persona": p.name, "model": ctx.model or "—", "chat": ctx.current_chat,
                "beschaeftigt": TURN_LOCK.locked(), "verlauf": _gui_verlauf(ctx), "kugel": _kugel_stand(),
                "profil": _profil_stand(), **_fenster_farben()}

    async def neu() -> dict:
        await _chat_neu(ctx, "🐈 Chrome")
        return await zustand()

    def bild_erlaubt(pfad: Path) -> bool:
        """Nur Bilder aus den Bilder-Ordnern der Persönlichkeiten."""
        import profilordner
        try:
            echt = pfad.resolve(strict=True)
            import gefuehle
            if gefuehle.ist_clip(echt):
                return echt.is_relative_to(profilordner.ordner(gefuehle.ORDNER, anlegen=False).resolve())
            return any(echt.is_relative_to(o.resolve()) for o in profilordner.bilder_ordner_alle())
        except (OSError, ValueError):
            return False

    def kugelbild(stimmung: str) -> Path | None:
        from wache import steuerung
        return steuerung.bilder(PS.active().name).get(stimmung)

    def profil() -> Path | None:
        import profilbild
        return profilbild.pfad()

    try:
        loop = asyncio.get_running_loop()
        CHROME_BRIDGE = chromebridge.Bridge(loop, beantworten, chromebridge.key(), chatten=chatten,
                                            zustand=zustand, neu=neu, bild_erlaubt=bild_erlaubt,
                                            kugelbild=kugelbild, profilbild=profil, stoppen=_gui_stopp)
        if not CHROME_BRIDGE.start():
            ui.warn(f"🐈 Chrome-Empfang nicht gestartet: {CHROME_BRIDGE.letzter_fehler}")
    except Exception as e:
        CHROME_BRIDGE = None
        ui.warn(f"🐈 Chrome-Empfang nicht gestartet: {fehlertext.klar(e)}")


async def start_webui(ctx: "Ctx") -> "webui.WebBridge":
    """Startet den WebUI-Server und verbindet ihn mit der aktuellen Sitzung (ctx).
    Gibt die Brücke zurück (oder wirft bei Fehler)."""
    loop = asyncio.get_running_loop()
    bridge = webui.WebBridge(loop)

    subagents.on_aktiv(lambda n: bridge.broadcast({"t": "helfer", "n": n}))

    def web_state() -> dict:
        return {
            "t": "state",
            "helfer": subagents.aktiv(),
            "model": ctx.model or "—",
            "chat": ctx.current_chat,
            "tokens": SESSION["tokens"],
            "strength": ctx.strength if ctx.strength_active() else None,
            "ctx": SESSION.get("ctx") or 0,
            "ctx_max": SESSION.get("ctx_max") or 0,
            "cost": SESSION.get("cost") or 0.0,
        }

    async def do_turn(text: str, image_uris: list) -> None:
        async with TURN_LOCK:
            await _rauswurf_uebernehmen(ctx)
            if ctx.backend is None:
                bridge.broadcast({"t": "warn", "text": "Kein Modell aktiv – oben eins wählen."})
                bridge.broadcast({"t": "turn_end"})
                return
            bridge.broadcast({"t": "busy", "on": True})
            try:
                txt = emoji.expand(text or "")
                dateien = await asyncio.to_thread(anhang.anhaengen, txt, anhang.budget(ctx.model))
                txt = dateien["text"]
                if (h := anhang.hinweis(dateien)):
                    bridge.broadcast({"t": "info", "text": h})
                txt, imgs, hinweis = await _bilder_fuer_chat(
                    ctx.model, txt, extra_uris=list(image_uris or []))
                if hinweis:
                    bridge.broadcast({"t": "info", "text": hinweis})
                if not imgs and not txt.strip():
                    return
                vorher = _letzte_nachricht(ctx)
                try:
                    await web_converse(ctx.backend, txt, imgs,
                                       bridge.broadcast, bridge.ask, frage=text or "")
                except Exception:
                    await _runde_retten(ctx, txt, vorher)
                    raise
                ctx.current_prompts.append(txt)
                await _chat_speichern(ctx)
                learn.capture_from_answer(txt, ctx.backend.messages, ctx.current_chat)
                await bibliothekar(ctx.current_chat, erzwingen=_chat_jetzt(ctx))
                memory.release_encoder()
                if ersatzbank.wechsel_offen():       # erst nach dem Speichern
                    await _rauswurf_uebernehmen(ctx)
            except Exception as e:
                bridge.broadcast({"t": "error", "text": f"Fehler: {fehlertext.klar(e)}"})
            finally:
                bridge.broadcast({"t": "busy", "on": False})
                bridge.broadcast({"t": "turn_end"})
                bridge.broadcast(web_state())
                ctx.sync_session()

    async def do_switch(ref: str) -> None:
        if not ref:
            return
        async with TURN_LOCK:                    # nie mitten in einem Zug wechseln
            ctx.backend, ctx.model = await switch_model(ref, ctx.backend, ctx.model, ctx.strength)
            if _FORTSETZEN_NACH_MODELL[0] and ctx.backend is not None:
                _FORTSETZEN_NACH_MODELL[0] = False
                if not ctx.current_prompts:
                    _gespraech_fortsetzen(ctx)
            _kontext_neu_zaehlen(ctx)
        bridge.broadcast({"t": "info", "text": f"Modell aktiv: {ctx.model}"})
        bridge.broadcast(web_state())
        ctx.sync_session()

    async def do_newchat() -> None:
        async with TURN_LOCK:
            if ctx.backend:
                ctx.backend.reset()
            ctx.current_prompts = []
            ctx.current_chat = chatstore.next_id()
            plan.verwerfen()                     # wie /reset: keine offene Todo-Liste, keine alte Mitschrift
            mitschrift.leeren()
            ctx.sync_session()
            bridge.broadcast({"t": "chat_switch", "chat": ctx.current_chat, "title": ""})
            bridge.broadcast({"t": "info", "text": "Neuer Chat gestartet."})
            bridge.broadcast(web_state())

    async def list_all_models() -> list:
        def _ollama() -> list:
            # Synchrone HTTP-Abfragen an localhost: im Faden, sonst steht die Oberfläche,
            # solange ein nicht laufendes Ollama die Verbindung ablehnt.
            if not P.get("ollama").available():
                return []
            return [{"ref": M.make_ref("ollama", mid), "label": mid + (" 👁" if P.ollama_is_vision(mid) else ""),
                     "group": "Ollama"} for mid in P.ollama_models()]
        out = await asyncio.to_thread(_ollama)
        for pid, p in (await asyncio.to_thread(P.detected)).items():
            if pid == "ollama":                             # oben schon, mit Vision-Erkennung
                continue
            try:
                ids = await P.list_models(pid)
            except Exception:
                ids = []
            gruppe = ("💻 " if p.keyless else "☁ ") + p.label
            for mid in ids:
                out.append({"ref": M.make_ref(pid, mid), "label": mid, "group": gruppe})
        return out

    def schedule(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop)

    def models_blocking() -> list:
        try:
            return schedule(list_all_models()).result(timeout=25)
        except Exception:
            return []

    handlers = {
        "send":    lambda text, images: schedule(do_turn(text, images)),
        "switch":  lambda ref: schedule(do_switch(ref)),
        "models":  models_blocking,
        "state":   web_state,
        "newchat": lambda: schedule(do_newchat()),
    }
    webui.start(bridge, handlers)
    return bridge


def _gui_verlauf(ctx: "Ctx") -> list[dict]:
    """Der aktuelle Chat fürs GUI-Fenster: Nutzer, Antwort (ohne Aktionsblöcke) und
    Werkzeug-Ergebnisse (kurz) – in der Reihenfolge des Verlaufs."""
    import antwortknoepfe
    import chromebridge
    if ctx.backend is None:
        return []
    eigene = set(ctx.current_prompts or [])
    raus = []

    def als_text(inhalt) -> str:
        if isinstance(inhalt, list):
            return " ".join(t.get("text", "") for t in inhalt if isinstance(t, dict))
        return str(inhalt or "")

    for m in ctx.backend.messages:
        rolle, text = m.get("role"), als_text(m.get("content"))
        if rolle == "user":
            if text in eigene or lernschleife.ohne_hinweise(text) in eigene:
                gezeigt = lernschleife.ohne_hinweise(text).replace(antwortknoepfe.HINWEIS, "")
                raus.append({"rolle": "nutzer", "text": chromebridge.anzeige_kuerzen(gezeigt)})
            elif text.strip():
                raus.append({"rolle": "werkzeug", "text": text[:600]})
        elif rolle == "assistant":
            acts, sauber = actions.parse_actions(text)
            sauber = antwortknoepfe.trennen(sauber)[0]
            if sauber.strip():
                raus.append({"rolle": "ki", "text": sauber})
            for a in acts:
                raus.append({"rolle": "aktion", "text": actions.describe(a)})
    return raus


async def skills_befehl(arg: str) -> None:
    """/skills – Liste · selbst an|aus · alte (Notizen aus learned/skills durchsehen)."""
    import skills
    teile = arg.split()
    was = teile[0].lower() if teile else ""
    if was == "selbst":
        if len(teile) > 1 and teile[1].lower() in ("an", "aus"):
            skills.selbst_setzen(teile[1].lower() == "an")
        ui.info("🧩 Skills selbst anlegen/ändern: "
                + ("AN – ohne Prüffenster, der Skill-Wächter passt auf; nach Inhalt aus dem Netz in der Runde "
                   "keine Skill-Änderung. Nach Problemen bessert NemiCLI benutzte Skills selbst nach."
                   if skills.selbst() else "AUS – jeder neue oder geänderte Skill geht durchs Prüffenster; "
                   "die automatische Skill-Pflege ruht."))
        return
    if was == "alte":
        await _alte_skills()
        return
    liste = skills.alle()
    if liste:
        ui.kv_panel(f"🧩 Skills von {PS.active().name} und für alle",
                    [(s.name + (" [für alle]" if s.fuer_alle else ""),
                      f"{s.beschreibung}\nwann: {s.wann}\n{skills.bilanz(skills.statistik(s))}")
                     for s in liste])
    else:
        ui.info("🧩 Noch keine Skills. Im Chat: „Lass uns einen Skill machen“.")
    import skillwaechter
    if (bericht := skillwaechter.bericht_text()):
        ui.text_panel("🛡 Skill-Wächter – zuletzt", bericht)
    if (offen := skills.alte()):
        ui.info(f"📝 {len(offen)} alte Notiz(en) aus learned/skills warten auf Durchsicht: /skills alte")
    ui.info(f"Ordner: {skills.profil_ordner()}  ·  für alle: {skills.ordner()}  ·  "
            f"selbst anlegen: {'an' if skills.selbst() else 'aus'} "
            "(/skills selbst an|aus)")


async def _alte_skills() -> None:
    """Alte Notizen einzeln zeigen: F8 übernimmt als Skill, sonst weglassen oder später."""
    import skills
    offen = skills.alte()
    if not offen:
        ui.info("📝 Keine alten Notizen mehr offen.")
        return
    for nr, pfad in enumerate(offen, 1):
        try:
            felder = skills.alt_zerlegen(pfad)
        except (OSError, UnicodeDecodeError) as e:
            ui.warn(f"{pfad.name}: nicht lesbar ({fehlertext.klar(e)})")
            continue
        if skills.finden(felder["name"]) is not None:
            felder["name"] += " (alt)"
        if skills.pruefen(**felder):
            skills.alt_gesehen(pfad)
            ui.info(f"📝 {pfad.name}: leer – übersprungen")
            continue
        vorschau = (f"Alte Notiz {nr}/{len(offen)}: {pfad}\nF8 übernimmt sie als Skill, Esc nicht.\n"
                    f"Beschreibung und „wann“ sind geraten – danach im Chat verbessern lassen.\n\n"
                    + skills.text_bauen(**felder))
        if await review_action_confirm("Alte Notiz als Skill übernehmen?", vorschau):
            ziel = skills.schreiben(**felder, fuer_alle=True)          # alte Notizen galten für alle
            skills.alt_gesehen(pfad)
            ui.success(f"🧩 Übernommen: {felder['name']}  →  {ziel}")
            continue
        wahl = await ask_confirm(f"„{felder['name']}“ nicht übernehmen –", [
            ("weg", "Weglassen (nicht mehr fragen; die Notiz bleibt in learned/skills)"),
            ("spaeter", "Später nochmal zeigen"),
            ("stopp", "Aufhören")])
        if wahl == "weg":
            skills.alt_gesehen(pfad)
        elif wahl == "stopp":
            break


async def name_befehl(arg: str) -> None:
    """/name – Name, Wunsch-Anrede und „über mich“; gilt ab der ersten Nachricht (nutzerprofil.py)."""
    import nutzerprofil as NP
    was = arg.strip().lower()
    alt = NP.laden()
    if was in ("loeschen", "löschen"):
        if await ask_confirm("Name, Anrede und „über mich“ wirklich löschen?",
                             [("ja", "Ja, löschen"), ("nein", "Nein")]) == "ja":
            NP.speichern("", "", "")
            ui.success("👤 Profil gelöscht.")
        return
    if was != "zeigen":
        ui.info("👤 Über dich – Enter behält den bisherigen Wert, ein einzelnes „-“ leert das Feld.")
        felder = {}
        for schluessel, frage in (("name", "Wie heißt du?"),
                                  ("anrede", "Wie möchtest du genannt werden? (mehrere mit Komma)"),
                                  ("ueber", "Erzähl etwas über dich – was du magst, was nicht, was die KI wissen soll:")):
            bisher = alt[schluessel]
            eingabe = (await ask_text(f"{frage}" + (f"  [bisher: {bisher[:60]}{'…' if len(bisher) > 60 else ''}]"
                                                    if bisher else ""))).strip()
            felder[schluessel] = "" if eingabe == "-" else (eingabe or bisher)
        alt = NP.speichern(**felder)
        ui.success("👤 Gespeichert – gilt ab der nächsten Nachricht, für jede Persönlichkeit.")
    if NP.leer(alt):
        ui.info("👤 Noch nichts eingetragen: /name")
        return
    ui.kv_panel("👤 Über dich", [("Name", alt["name"] or "–"), ("Anrede", alt["anrede"] or "–"),
                                  ("Über dich", alt["ueber"] or "–")])


async def kopf_oeffnen(ctx: "Ctx | None" = None) -> None:
    """Kopf-Editor (/charakter kopf): Gesichts-Varianten des Kerns malen, eine anklicken übernimmt Kern und Seed."""
    global KOPF_BRUECKE  # noqa: PLW0603
    name = PS.active().name
    if KOPF_BRUECKE is None:
        KOPF_BRUECKE = await start_kopf(ctx)
    if KOPF_BRUECKE.verbunden():
        KOPF_BRUECKE.senden({"t": "vorne", "name": name})
        ui.info("🙂 Der Kopf-Editor ist schon offen.")
    else:
        gui_oeffnen(KOPF_BRUECKE, "--kopf")
        ui.success("🙂 Der Kopf-Editor öffnet sich: Wünsche eintippen, Gesichter erschaffen, eins anklicken.")


async def kern_befehl(arg: str, ctx: "Ctx | None" = None) -> None:
    """/kern – das feste Aussehen und die Sprechweise der aktiven Persönlichkeit ansehen, ändern, sperren,
    zurückholen. Nur der Nutzer (MENUE_GESPERRT): eine KI ändert Gesperrtes nur nach seinem Ja.
    Ändern geschieht im Kern-Fenster (ganzer Stand als JSON, ohne KI dazwischen); neue Gesichter findet der
    Kopf-Editor (/charakter kopf, „/kern kopf“ geht weiter)."""
    global KERN_BRUECKE  # noqa: PLW0603
    import charakter
    name = PS.active().name
    sub = arg.strip().lower()
    stand = charakter.kern_stand(name)
    ui.text_panel(f"🧬 Kern von {name}", (stand["kern"] or "– noch keiner –") + "\n\n🗣 Sprechweise: "
                  + (stand["sprechweise"] or "– keine festgelegt –") + "\n\n"
                  + ("🔒 gesperrt – jedes Selbstbild beginnt mit dem Kern; Kern und Sprechweise ändert eine KI nur "
                     "nach deinem Ja." if stand["gesperrt"] else "🔓 offen – sperren mit /kern sperren."))
    if not sub:
        sub = await ask_confirm("Was möchtest du?", [
            ("aendern", "✏️  Kern ändern (Fenster)"),
            ("sprechweise", "🗣 Sprechweise ändern"),
            ("sperre", f"🔒 Gesperrt {'✔️' if stand['gesperrt'] else '🛑'}"),
            ("zurueck", "⏪ Alten Stand zurückholen" + (f"  ({len(stand['vorher'])} gemerkt)" if stand["vorher"] else "")),
            ("fertig", "Fertig")]) or "fertig"
    if sub in ("sperre", "sperren", "entsperren"):
        an = (not stand["gesperrt"]) if sub == "sperre" else sub == "sperren"
        try:
            charakter.kern_sperren(an, name)
        except ValueError as e:
            ui.warn(f"🧬 {fehlertext.klar(e)}")
            return
        ui.success("🔒 Kern gesperrt – Selbstbilder beginnen immer damit." if an else "🔓 Kern wieder offen.")
    elif sub in ("aendern", "ändern"):
        if KERN_BRUECKE is None:
            KERN_BRUECKE = await start_kern()
        if KERN_BRUECKE.verbunden():
            KERN_BRUECKE.senden({"t": "vorne", "name": name})
            ui.info("🧬 Das Kern-Fenster ist schon offen.")
        else:
            gui_oeffnen(KERN_BRUECKE, "--kern")
            ui.success("🧬 Das Kern-Fenster öffnet sich: alles direkt bearbeiten, dann „Speichern“.")
    elif sub == "kopf":
        await kopf_oeffnen(ctx)
    elif sub == "sprechweise":
        ui.info("🗣 Wie redet die Persönlichkeit? Zum Beispiel: frech, duzt, kurze Sätze, gern mit Emojis. "
                "Sie geht mit jeder Nachricht an die KI.")
        text = (await ask_text("Neue Sprechweise (leer = abbrechen, „-“ = entfernen):")).strip()
        if not text:
            ui.info("Nichts geändert.")
            return
        charakter.sprechweise_setzen("" if text == "-" else text, name, grund="sprechweise_nutzer")
        ui.success("🗣 Sprechweise entfernt." if text == "-" else "🗣 Sprechweise gespeichert.")
    elif sub in ("zurueck", "zurück"):
        try:
            frueher = charakter.kern_zurueck(name)
        except ValueError as e:
            ui.warn(f"🧬 {fehlertext.klar(e)}")
            return
        ui.success(f"⏪ Früherer Kern ist wieder da: „{frueher}“")


async def start_kopf(ctx: "Ctx | None"):
    """Brücke zum Kopf-Fenster: die KI schreibt Gesichts-Varianten des Kerns (tools/gesichtfinder.py), der Bild-Motor
    malt sie als Nahaufnahmen; übernommen wird nur eine Variante dieser Runde, für die Persönlichkeit der Runde."""
    import shutil
    import gesichtfinder as G
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None
    malen_lock = asyncio.Lock()
    runde = {"nr": 0, "name": "", "varianten": [], "titel": []}

    def senden(art: str, **felder) -> None:
        bruecke.senden({"t": art, **felder})

    def malen_grund() -> str:
        try:
            import imagegen
            if (grund := imagegen.missing_reason_aktiv()):
                return grund
            import hintergrund
            if (e := hintergrund.gpu_belegt()):
                return f"Die Grafikkarte ist gerade belegt (Aufgabe #{e['nr']}: {e['titel']}) – danach noch einmal."
        except Exception as e:
            return str(e)
        return ""

    def start(_a: dict) -> None:
        import charakter
        name = PS.active().name
        d = charakter.roh(name)
        try:
            import krea
            korrektur = krea.gesicht_an()
        except Exception:
            korrektur = False
        senden("start", name=name, kern=charakter.kern(name), korrektur=korrektur,
               malen=(f"🎨 Malen geht gerade nicht: {g}" if (g := malen_grund()) else ""),
               lora=("🧬 Eine Bild-LoRA ist gebunden – sie hält beim Malen weiter das bisherige Gesicht."
                     if d.get("lora_bild") else ""))

    async def erschaffen(a: dict) -> None:
        import charakter
        import imagegen
        runde["nr"] += 1
        nr = runde["nr"]
        name = PS.active().name
        kern = charakter.kern(name)
        if not kern:
            senden("fehler", text="Es gibt noch keinen Kern – erst einen eintragen (/kern → Kern ändern).")
            return
        if ctx is None or ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            senden("fehler", text="Kein Modell aktiv – im Terminal mit /model eins wählen.")
            return
        if (grund := malen_grund()):
            senden("fehler", text=grund)
            return
        if name != runde["name"]:
            runde["titel"] = []
        try:
            antwort = await ctx.backend.ask_once(G.auftrag(kern, str(a.get("wunsch") or ""), G.ANZAHL, runde["titel"]),
                                                 G.SYSTEM)
            varianten = G.lesen(antwort, kern, G.ANZAHL)
        except Exception as e:
            senden("fehler", text=str(e))
            return
        if nr != runde["nr"]:
            return
        stil = str(charakter.roh(name).get("stil") or "")
        runde.update(name=name, varianten=varianten, titel=runde["titel"] + [v["titel"] for v in varianten])
        senden("varianten", nr=nr, liste=varianten)
        await asyncio.to_thread(G.aufraeumen, name)
        ziel = G.ordner(name)
        korrektur = bool(a.get("korrektur"))
        for i, v in enumerate(varianten):
            if nr != runde["nr"] or runde.get("halt") == nr:
                return                               # eine neue Runde hat begonnen oder ESC hält an
            senden("status", text=f"🎨 male Gesicht {i + 1} von {len(varianten)} …", laeuft=True)
            senden("malt", nr=nr, i=i)
            try:
                async with malen_lock:
                    pfad = await asyncio.to_thread(imagegen.paint, G.portraet_prompt(v["kern"], stil), seed=v["seed"])
                ziel.mkdir(parents=True, exist_ok=True)
                datei = ziel / f"gesicht_{nr}_{i}.png"
                await asyncio.to_thread(shutil.move, pfad, datei)
            except Exception as e:
                senden("fehler", text=f"Gesicht {i + 1}: {fehlertext.klar(e)}")
                return
            besser = ""
            if korrektur and nr == runde["nr"] and runde.get("halt") != nr:
                senden("status", text=f"✨ bessere Gesicht {i + 1} von {len(varianten)} nach …", laeuft=True)
                try:
                    async with malen_lock:
                        besser = await asyncio.to_thread(imagegen.gesicht_nachbessern, str(datei), immer=True) or ""
                except Exception as e:
                    senden("hinweis", text=f"Gesichts-Korrektur übersprungen: {fehlertext.klar(e)}")
            senden("bild", nr=nr, i=i, pfad=str(datei), besser=str(besser))
        if nr == runde["nr"] and runde.get("halt") != nr:
            senden("status", text="✅ Fertig – klick das Gesicht an, das dir gefällt, oder erschaffe neue.",
                   laeuft=False)

    def uebernehmen(a: dict) -> None:
        i, nr = a.get("i"), a.get("nr")
        if (nr != runde["nr"] or not isinstance(i, int) or not 0 <= i < len(runde["varianten"])
                or runde["name"] != PS.active().name):
            senden("fehler", text="Diese Gesichter gehören zu einer älteren Runde – bitte neu erschaffen.")
            return
        v = runde["varianten"][i]
        try:
            erg = G.uebernehmen(v, runde["name"])
        except Exception as e:
            senden("fehler", text=f"Nicht übernommen: {fehlertext.klar(e)}")
            return
        ui.success(f"🙂 Neues Gesicht für {runde['name']}: „{v['titel']}“ · Seed {erg['seed']} "
                   "(der alte Kern ist gemerkt: /kern zurueck).")
        senden("uebernommen", titel=v["titel"], kern=erg["kern"], seed=erg["seed"])

    def stopp(_a: dict) -> None:
        runde["halt"] = runde["nr"]                  # die laufende Runde endet nach dem aktuellen Bild
        senden("status", text="⏹ Angehalten – die fertigen Gesichter bleiben wählbar.", laeuft=False)

    plane = lambda coro: asyncio.run_coroutine_threadsafe(coro, loop)
    handlers = {
        "start": lambda a: loop.call_soon_threadsafe(start, a),
        "erschaffen": lambda a: plane(erschaffen(a)),
        "uebernehmen": lambda a: loop.call_soon_threadsafe(uebernehmen, a),
        "stopp": lambda a: loop.call_soon_threadsafe(stopp, a),
    }
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke


async def start_kern():
    """Brücke zum Kern-Fenster: Stand laden und den bearbeiteten Stand speichern – nur für die Persönlichkeit,
    die beim Laden aktiv war, und nur über charakter.kern_json_setzen (Prüfung, Sicherung, Verlauf)."""
    import charakter
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None
    geladen = [""]                               # Name der Persönlichkeit, deren Kern im Fenster steht

    def stand_senden(art: str, name: str) -> None:
        geladen[0] = name
        stand = charakter.kern_stand(name)
        bruecke.senden({"t": art, "name": name, "json": charakter.kern_json(name), "basis": stand,
                        "kleidung": charakter.kleidung_im_kern(stand["kern"])})

    def laden(_a: dict) -> None:
        try:
            stand_senden("stand", PS.active().name)
        except Exception as e:
            bruecke.senden({"t": "fehler", "text": f"Kern nicht lesbar: {fehlertext.klar(e)}"})

    def speichern(a: dict) -> None:
        name = geladen[0]
        if not name or str(a.get("name") or "") != name:
            bruecke.senden({"t": "fehler", "text": "Erst neu laden – das Fenster zeigt einen anderen Stand."})
            return
        text = str(a.get("json") or "")
        try:
            basis = a.get("basis") if isinstance(a.get("basis"), dict) else {}
            charakter.kern_json_setzen(text, name, basis=basis, grund="kern_fenster")
        except ValueError as e:
            bruecke.senden({"t": "fehler", "text": str(e)})
            return
        except Exception as e:
            bruecke.senden({"t": "fehler", "text": f"Nicht gespeichert: {fehlertext.klar(e)}"})
            return
        ui.success(f"🧬 Kern von {name} im Kern-Fenster gespeichert (der alte ist gemerkt: /kern zurueck).")
        stand_senden("gespeichert", name)

    handlers = {
        "laden": lambda a: loop.call_soon_threadsafe(laden, a),
        "speichern": lambda a: loop.call_soon_threadsafe(speichern, a),
    }
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke


def _gui_bild(name: str | None = None) -> dict:
    """Profilbild fürs Fenster; ohne Namen das der aktiven Persönlichkeit."""
    try:
        import profilbild
        return profilbild.fuer_fenster(name)
    except Exception:
        return {"pfad": "", "stand": 0}


def _gui_profilbild_melden() -> None:
    """Neues Profilbild: das /gui-Fenster tauscht Antworten, Kopfleiste und Startbild sofort aus."""
    if GUI_BRUECKE is not None:
        GUI_BRUECKE.senden({"t": "profilbild", "bild": _gui_bild()})


def _gui_zustand(ctx: "Ctx") -> dict:
    import nutzerprofil
    import skills
    p = PS.active()
    return {"t": "state", "model": ctx.model or "—", "chat": ctx.current_chat, "bild": _gui_bild(),
            "modell_name": M.split_ref(ctx.model)[1] if ctx.model else "",
            "modus": modes.label(), "ordner": str(Path.cwd()),
            "persona": {"key": p.key, "name": p.name, "kurz": p.kurz},
            "personas": [{"key": k, "name": v.name, "kurz": v.kurz, "aktiv": k == p.key, "bild": _gui_bild(v.name)}
                         for k, v in PS.list_all().items()],
            "skills": [{"kennung": s.kennung, "name": s.name, "beschreibung": s.beschreibung, "wann": s.wann,
                        "fuer_alle": s.fuer_alle} for s in skills.alle()],
            "skills_selbst": skills.selbst(),
            "profil": nutzerprofil.laden(),
            "stimme": _stimme_zustand(),
            "speicher": _BIB["speicher"],
            "chats": _gui_chats(),
            "sprueche": _gui_sprueche(),
            "staerke": ctx.strength if ctx.strength_active() else "",
            "staerken": _gui_staerken(ctx)}


GUI_BILDER_MAX = 4                               # Bild-Modus der GUI: so viele Bilder je Nachricht


def _gui_staerken(ctx: "Ctx") -> list[dict]:
    """Denkstufen, die das aktive Modell anbietet (wie /staerke); leer ohne angebundene Denksteuerung."""
    if not ctx.strength_active():
        return []
    try:
        return [{"wert": k, "text": str(v)} for k, v in M.strength_menu(ctx.model).items()]
    except Exception:
        return []


def _gui_bildanzahl(wert) -> int:
    """Anzahl Bilder aus dem Fenster: 0 (aus) bis GUI_BILDER_MAX, alles andere zählt als aus."""
    if isinstance(wert, bool) or not isinstance(wert, int):
        return 0
    return max(0, min(GUI_BILDER_MAX, wert))


def _gui_bildauftrag(n: int) -> str:
    """Bild-Knopf der GUI: zu dieser Nachricht n Bilder malen; den Prompt formuliert die KI selbst."""
    if n == 1:
        return "\n\n🖼 Bild-Modus: Mal zu dieser Nachricht ein Bild mit bild_malen – den Prompt formulierst du selbst."
    return (f"\n\n🖼 Bild-Modus: Mal zu dieser Nachricht {n} Bilder in einem Auftrag mit bild_serie ({n} Varianten) – "
            "die Prompts formulierst du selbst.")


def _gui_stopp() -> None:
    """Stopp-Knopf oder ESC im Fenster: wie ESC im Terminal, nur während einer Runde."""
    if notstopp.runde_laeuft():
        ui.warn("⏹ GUI: Stopp")
        notstopp.ausloesen()


def _gui_sprueche() -> list[str]:
    """Startbildschirm: der Start-Gruß und die Sprüche, die die Persönlichkeit selbst geschrieben hat."""
    try:
        import startseite
        saetze = [str(startseite.STAND.get("gruss") or "")] + mascot.eigene_saetze()
    except Exception:
        return []
    return [s for s in dict.fromkeys(saetze) if s.strip()][:40]


def _gui_modelle(ctx: "Ctx") -> list[dict]:
    """Schnellwahl fürs Modellmenü des Desktop-Fensters: das aktive Modell, die Ersatzbank, der eigene Motor
    und ein laufendes Ollama. Alles Weitere wählt /model im Terminal."""
    import ersatzbank
    import gguflokal
    raus: list[dict] = []

    def dazu(ref: str, gruppe: str) -> None:
        if ref and all(m["ref"] != ref for m in raus):
            raus.append({"ref": ref, "text": M.split_ref(ref)[1] or ref, "gruppe": gruppe,
                         "aktiv": ref == ctx.model})

    dazu(ctx.model or "", "Aktiv")
    for name in gguflokal.modelle():
        dazu(M.make_ref("gguf", name), "Eigener Motor")
    try:
        if P.get("ollama").available():
            for mid in P.ollama_models():
                dazu(M.make_ref("ollama", mid), "Ollama")
    except Exception:
        pass
    for ref in ersatzbank.liste():
        dazu(ref, "Cloud (Ersatzbank)")
    return raus


def _gui_chats(anzahl: int = 300) -> list[dict]:
    """Gespräche der aktiven Persönlichkeit für die Seitenleiste, neueste zuerst."""
    try:
        return [{"id": c["id"], "titel": c["title"], "wann": c["updated"]} for c in chatstore.eigene()[:anzahl]]
    except Exception:
        return []


def _stimme_zustand() -> dict:
    try:
        import stimme
        return {"modus": stimme.modus(), "modell": stimme.verfuegbar()}
    except Exception:
        return {"modus": "aus", "modell": False}


def _gui_bilder(anzahl: int = 300) -> list[str]:
    """Galerie: Bilder der aktiven Persönlichkeit und die gemeinsamen von früher, neueste zuerst."""
    import profilordner

    def zeit(d: Path) -> float:
        try:
            return d.stat().st_mtime
        except OSError:                              # inzwischen gelöscht
            return 0.0
    dateien = []
    for ordner in profilordner.bilder_ordner_alle():
        try:
            dateien += [d for d in ordner.iterdir() if d.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
        except OSError:
            continue
    dateien.sort(key=zeit, reverse=True)
    return [str(d) for d in dateien[:anzahl]]


def _gui_profil(ctx: "Ctx", bruecke, auftrag: dict) -> None:
    """„Über dich“ aus dem Desktop-Fenster speichern (auf der Sitzungs-Schleife)."""
    import nutzerprofil
    nutzerprofil.speichern(str(auftrag.get("name") or ""), str(auftrag.get("anrede") or ""),
                           str(auftrag.get("ueber") or ""))
    ui.info("🖥 GUI: „Über dich“ gespeichert – gilt ab der nächsten Nachricht.")
    bruecke.senden(_gui_zustand(ctx))


def _gui_skill(bruecke, kennung: str) -> None:
    import skills
    s = next((s for s in skills.alle() if s.kennung == kennung), None)
    if s is not None:
        bruecke.senden({"t": "skill", "name": s.name, "wann": s.wann, "text": s.anleitung})


def _gui_spiegeln(ctx: "Ctx") -> None:
    """Nach einem Zug oder Chatwechsel im Terminal: GUI-Fenster auf denselben Stand."""
    if GUI_BRUECKE is not None:
        GUI_BRUECKE.senden(_gui_zustand(ctx))
        GUI_BRUECKE.senden({"t": "verlauf", "chat": ctx.current_chat, "eintraege": _gui_verlauf(ctx)})


async def _fenster_zug(ctx: "Ctx", text: str, senden, fragen, *, erlaubt, quelle: str, kopf: str,
                       zusatz: str = "", bilder: list[str] | None = None, fremd: bool = False,
                       anzeige: str | None = None) -> None:
    """Ein Chat-Zug aus einem Fenster neben dem Terminal (GUI, Chrome-Seitenleiste).

    senden(ev) bekommt die Ereignisse, fragen(...) beantwortet Nachfragen. zusatz (Fremdinhalt)
    wird erst nach Anhängen und Bildpfaden angefügt – Pfade darin werden nie geöffnet.
    bilder: Data-URIs; anzeige: Kurzform der Nachricht für Fenster und Terminal."""
    async with TURN_LOCK:
        await _rauswurf_uebernehmen(ctx)
        if ctx.backend is None:
            senden({"t": "warn", "text": "Kein Modell aktiv – im Terminal mit /model wählen."})
            senden({"t": "turn_end"})
            return
        senden({"t": "busy", "on": True})
        fertig = {"text": ""}
        anzeige = anzeige or text

        def melden(ev: dict) -> None:
            if ev.get("t") == "answer_end" and ev.get("clean"):
                fertig["text"] = ev["clean"]
            if ev.get("t") == "receipt":
                fertig["records"] = ev.get("records") or []
            senden(ev)
        try:
            txt = emoji.expand(text or "")
            dateien = await asyncio.to_thread(anhang.anhaengen, txt, anhang.budget(ctx.model))
            txt = dateien["text"]
            if (h := anhang.hinweis(dateien)):
                senden({"t": "info", "text": h})
            txt, imgs, hinweis = await _bilder_fuer_chat(ctx.model, txt, bilder)
            if hinweis:
                senden({"t": "info", "text": hinweis})
            eigen, txt = txt, txt + zusatz
            if not imgs and not txt.strip():
                return
            senden({"t": "nutzer", "text": anzeige, "quelle": quelle})   # wie getippt, ohne Datenblöcke
            from rich.text import Text
            ui.console.print(Text(f"{kopf}: {anzeige}", style="bold"))
            vorher = _letzte_nachricht(ctx)
            try:
                await web_converse(ctx.backend, txt, imgs, melden, fragen, erlaubt=erlaubt, fremd=fremd,
                                   frage=anzeige)
            except Exception:
                await _runde_retten(ctx, txt, vorher)
                raise
            if fertig["text"]:
                import antwortknoepfe
                import karte
                ui.console.print(ui.assistant_panel(karte.lesbar(antwortknoepfe.trennen(fertig["text"])[0])))
            ctx.current_prompts.append(txt)
            await _chat_speichern(ctx)
            learn.capture_from_answer(eigen, ctx.backend.messages, ctx.current_chat)
            await bibliothekar(ctx.current_chat, erzwingen=_chat_jetzt(ctx))
            memory.release_encoder()
            lernen_planen(ctx, text, fertig.get("records") or [], actions.web_tainted(),
                          pricing.weggefallen_holen(ctx.backend))
            pflege_planen(ctx)
            if ersatzbank.wechsel_offen():           # erst nach dem Speichern
                await _rauswurf_uebernehmen(ctx)
        except Exception as e:
            senden({"t": "error", "text": f"Fehler: {fehlertext.klar(e)}"})
        finally:
            senden({"t": "busy", "on": False})
            senden({"t": "turn_end"})
            ctx.sync_session()


async def start_appstore(ctx: "Ctx"):
    """Brücke für NemiView (einmal je Sitzung): debugAI-Aufträge aus dem App-Fenster als Fenster-Zug.

    debugAI ist ein eigener Qt-Bereich im NemiView-Prozess – das JavaScript einer App erreicht weder ihn noch
    die Leitung. Der Wunsch kommt vom Nutzer; was aus der App stammt (gezeigtes Element, Texte), geht als
    Fremdinhalt mit. Vor jeder Änderung wird die App gesichert (Apps/_vorher), danach entscheidet der Nutzer."""
    import appstore
    import fremddaten
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None

    async def zeigen(a: dict) -> None:
        name = str(a.get("app") or "").strip().lower()
        wunsch = str(a.get("wunsch") or "").strip()[:2000]
        app = appstore.app(name)

        def senden(ev: dict) -> None:
            bruecke.senden({**ev, "app": name})

        if app is None or not wunsch:
            senden({"t": "error", "text": "App oder Wunsch fehlt"})
            senden({"t": "debug", "geaendert": False})
            return
        try:
            neu = await asyncio.to_thread(appstore.sichern, app)
        except OSError as e:
            senden({"t": "error", "text": f"Sicherung fehlgeschlagen, nichts geändert: {fehlertext.klar(e)}"})
            senden({"t": "debug", "geaendert": False})
            return
        vorher = await asyncio.to_thread(appstore.stand, app)
        element = a.get("element") if isinstance(a.get("element"), dict) else {}
        try:
            await _fenster_zug(ctx, f"🐞 debugAI – Änderungswunsch für meine App „{app.titel}“ (ID {app.name}): "
                                    f"{wunsch}", senden, bruecke.fragen, erlaubt=APP_WERKZEUGE, quelle="appstore",
                               kopf="🛍 Appstore", fremd=True, anzeige=f"🐞 {app.titel}: {wunsch[:120]}",
                               zusatz="\n\n" + fremddaten.rahmen(appstore.auftrag(app, wunsch, element), "ausgabe",
                                                                   "NemiView – gezeigte Stelle und Dateien"))
        finally:
            geaendert = await asyncio.to_thread(appstore.stand, app) != vorher
            if geaendert:
                await asyncio.to_thread(appstore.vermerken, app.name, wunsch)
            elif neu:
                await asyncio.to_thread(appstore.verwerfen, app.name)
            senden({"t": "debug", "geaendert": geaendert})
            _gui_spiegeln(ctx)

    async def neue_app(a: dict) -> None:
        """➕ Neue App im Store: die KI baut sie aus der kurzen Beschreibung des Nutzers unter Apps/<name>/."""
        wunsch = str(a.get("wunsch") or "").strip()[:2000]

        def senden(ev: dict) -> None:
            bruecke.senden({**ev, "app": NEU_APP})

        vorher = set(await asyncio.to_thread(appstore.apps))
        try:
            if wunsch:
                await _fenster_zug(ctx, f"🛍 Neue App für den Appstore: {wunsch}", senden, bruecke.fragen,
                                   erlaubt=APP_WERKZEUGE, quelle="appstore", kopf="🛍 Appstore",
                                   anzeige=f"➕ Neue App: {wunsch[:120]}", zusatz="\n\n" + appstore.bauauftrag())
            else:
                senden({"t": "error", "text": "Beschreibung fehlt"})
        finally:
            neu = sorted(set(await asyncio.to_thread(appstore.apps)) - vorher)
            senden({"t": "neu_fertig", "neu": neu})
            _gui_spiegeln(ctx)

    def entscheiden(a: dict, zurueck: bool) -> None:
        name = str(a.get("app") or "").strip().lower()
        try:
            (appstore.zurueckholen if zurueck else appstore.verwerfen)(name)
        except OSError as e:
            bruecke.senden({"t": "error", "app": name, "text": f"Das ging nicht: {fehlertext.klar(e)}"})

    def entfernen(a: dict) -> None:
        name = str(a.get("app") or "").strip().lower()
        try:
            bruecke.senden({"t": "entfernt", "app": name, "ok": True, "text": appstore.entfernen(name)})
        except (OSError, ValueError) as e:
            bruecke.senden({"t": "entfernt", "app": name, "ok": False, "text": str(e)})

    NEU_APP = "__neu__"                                  # gleich nemiview.fenster.NEU_APP
    handlers = {"zeigen": lambda a: asyncio.run_coroutine_threadsafe(zeigen(a), loop),
                "entfernen": entfernen,
                "neue_app": lambda a: asyncio.run_coroutine_threadsafe(neue_app(a), loop),
                "behalten": lambda a: entscheiden(a, False), "zurueck": lambda a: entscheiden(a, True)}
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    neu = await asyncio.to_thread(appstore.vorlagen_einrichten)
    return bruecke, neu


# Was die Persönlichkeit im freien Moment von sich aus schrieb: gezeigt, aber noch nicht beantwortet – geht als
# Vorspann mit der nächsten Nachricht, damit eine Antwort darauf verstanden wird.
VON_SICH_AUS: list[dict] = []


def von_sich_aus_zeigen(eintraege: list[dict]) -> None:
    for e in eintraege:
        uhr = time.strftime("%H:%M", time.localtime(float(e.get("zeit") or 0)))
        ui.info(f"💬 {e.get('name') or 'Die Persönlichkeit'} hat dir um {uhr} von sich aus geschrieben:")
        if e.get("text"):
            ui.console.print(ui.assistant_panel(e["text"]))
        for b in e.get("bilder") or []:
            if Path(b).is_file():
                _bild_vorschau(b, title="von sich aus gemalt")
    VON_SICH_AUS.extend(eintraege)
    del VON_SICH_AUS[:-vonsichaus.HOECHSTENS]


async def von_sich_aus_abholen() -> None:
    """Läuft neben der Sitzung: holt ab, was die Kugel im freien Moment sagte oder malte."""
    await asyncio.sleep(3)                         # erst, wenn die Oberfläche steht
    while True:
        try:
            neu = await asyncio.to_thread(vonsichaus.abholen)
            if neu:
                von_sich_aus_zeigen(neu)
        except Exception:
            pass
        await asyncio.sleep(3)


async def cloud_anbieter_hinzufuegen(art: str = "bild") -> None:
    """☁ Bild-Anbieter einrichten: wählen (mit 🔍 Suchen), Schlüssel eintragen, gleich einschalten."""
    import videobildcloud as VC
    tabelle = VC.BILD
    fehlt = VC.ohne_schluessel(art)
    if not fehlt:
        ui.info("☁ Alle Cloud-Anbieter haben schon einen Schlüssel.")
        return
    opts = [(a, f"☁  {tabelle[a]['titel']}") for a in fehlt] + [("__cancel__", "Abbrechen")]
    a = await ask_suche("Welchen Anbieter für Bilder einrichten?", opts)
    if a == "__cancel__":
        return
    if VC.schluessel_url(a, art):
        ui.info(f"{tabelle[a]['titel']}: Schlüssel holen unter  {VC.schluessel_url(a, art)}")
    await tresor_zeigen(ctx_global(), VC.env_name(a, art), tabelle[a]["titel"])   # nur im Controllcenter


async def neu_starten_anbieten(grund: str) -> None:
    """Nach Updates und Installationen: „Jetzt neu starten?“ statt nur eines Hinweises. Die Antwort gibt nur der
    Nutzer (ohne Fenster, etwa in Zeitplan-Aufträgen, gilt „Später“)."""
    ui.warn(f"🔄 {grund}")
    wahl = await ask_confirm("Jetzt neu starten? (NemiCLI und Wache)",
                             [("ja", "🔄  Ja, jetzt neu starten"), ("spaeter", "⏳  Später – dann /restart tippen")])
    if wahl == "ja":
        await neustart.ausfuehren()


def nemiview_oeffnen(bruecke, *args: str) -> None:
    """NemiView (Store oder eine App) als eigenen Prozess starten; er verbindet sich über die Brücke.
    Ohne API-Schlüssel in der Umgebung – Apps brauchen sie nicht."""
    env = config.umgebung_ohne_geheimnisse(NEMICLI_GUI_PIPE=bruecke.adresse, NEMICLI_GUI_KEY=bruecke.schluessel.hex())
    if getattr(sys, "frozen", False):
        befehl = [str(paths.exe_ohne_fenster()), "--nemiview", *args]
    else:
        py = Path(sys.executable)
        fensterlos = py.with_name("pythonw.exe")
        befehl = [str(fensterlos if fensterlos.is_file() else py), str(Path(__file__).resolve().with_name("main.py")),
                  "--nemiview", *args]
    import fensterprozess
    fensterprozess.starten(befehl, env=env, cwd=os.getcwd())


async def _chat_neu(ctx: "Ctx", kopf: str) -> None:
    """Neuer Chat aus einem Fenster; GUI und Terminal ziehen mit."""
    async with TURN_LOCK:
        if ctx.backend:
            ctx.backend.reset()
        ctx.current_prompts = []
        ctx.current_chat = chatstore.next_id()
        plan.verwerfen()                          # wie /reset: keine offene Todo-Liste, keine alte Mitschrift
        mitschrift.leeren()
        ctx.sync_session()
        ui.info(f"{kopf}: neuer Chat")
    _gui_spiegeln(ctx)


async def start_gui(ctx: "Ctx"):
    """Brücke zum GUI-Fenster aufbauen (einmal je Sitzung)."""
    import antwortknoepfe
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None

    import karte

    async def karte_suche(frage) -> None:
        """Ort einer Karten-Markierung suchen (OpenStreetMap über Allowlist und Netz-Zwang)."""
        frage = " ".join(str(frage or "").split())[:karte.FRAGE_MAX]
        if not frage:
            return
        try:
            treffer, fehler = await asyncio.to_thread(karte.suchen, frage), ""
        except Exception as e:
            treffer, fehler = None, f"{type(e).__name__}: {e}"[:200]
        bruecke.senden({"t": "karte_ort", "frage": frage, "treffer": treffer,
                        "fehler": fehler or ("" if treffer else "Ort nicht gefunden")})

    async def kacheln(z, liste) -> None:
        if not isinstance(z, int) or isinstance(z, bool) or not isinstance(liste, list):
            return
        dateien = await asyncio.to_thread(karte.kacheln, z, liste)
        bruecke.senden({"t": "kacheln", "z": z, "dateien": dateien})

    async def gui_rueckfrage(art: str, frage: str, optionen: list, _passwort: bool):
        """Rückfrage eines /-Befehls aus dem Fenster: Auswahl als Karte; Texteingaben gehen nur im Terminal."""
        if art == "wahl" and optionen:
            return await bruecke.fragen(str(frage)[:2000], [(str(w), str(t)) for w, t in optionen][:GUI_WAHL_MAX])
        bruecke.senden({"t": "warn", "text": "Diese Eingabe geht nur im Terminal: " + str(frage)[:200]})
        return ""

    async def befehl(zeile: str) -> None:
        """/-Befehl aus dem Eingabefeld wie im Terminal: Fenster gehen auf, Rückfragen kommen als Karte, die
        Ausgabe erscheint als Karte im Chat statt im versteckten Terminal."""
        import confirm as _CONF
        name, _, zusatz = zeile.partition(" ")
        bruecke.senden({"t": "nutzer", "text": zeile, "quelle": "gui"})
        bruecke.senden({"t": "busy", "on": True})
        ok, ausgabe = True, []
        marken = (_CONF.UMLEITUNG.set(gui_rueckfrage), OHNE_MENUE.set(True))
        try:
            sperre = contextlib.nullcontext() if _holt_turn_lock(name, zusatz) else TURN_LOCK
            async with sperre:                        # nie mitten in einem Zug
                ui.info(f"🖥 GUI: {zeile}")
                with ui.mitschrift() as ausgabe:
                    ende = await handle_line(ctx, zeile)
            if ende == "exit":                        # die Sitzung läuft im Terminal weiter
                ausgabe = [*ausgabe, "Beenden: Symbol neben der Uhr › „NemiCLI beenden“."]
        except Exception as e:
            ok = False
            ausgabe = [*ausgabe, f"✗ {type(e).__name__}: {e}"]
        finally:
            _CONF.UMLEITUNG.reset(marken[0])
            OHNE_MENUE.reset(marken[1])
            bruecke.senden({"t": "busy", "on": False})
        if any(z.lstrip().startswith(("✗", "⚠")) for z in ausgabe):
            ok = False
        bruecke.senden({"t": "befehl_aus", "zeile": zeile, "ok": ok, "ausgabe": "\n".join(ausgabe)[:ui.MITSCHRIFT_MAX]})
        bruecke.senden(_gui_zustand(ctx))

    def befehle(text: str) -> None:
        """Klick-Liste über dem Eingabefeld: passende /-Befehle zum Getippten."""
        import commands as _C
        text = str(text or "")[:GUI_BEFEHL_TEXT_MAX]
        try:
            liste = [[b, d] for b, d in _C.vorschlaege(text, GUI_BEFEHLE_MAX)
                     if b.strip() not in GUI_OHNE_BEFEHLE] if text.startswith("/") else []
        except Exception:
            liste = []
        bruecke.senden({"t": "befehle", "text": text, "liste": liste})

    def arbeitsmodus(key) -> None:
        """Arbeitsmodus aus dem Menü des Fensters – wie Shift+Tab bzw. /modus im Terminal."""
        import modes
        if key in {k for k, _, _ in modes.MODES} and key != modes.current():
            modes.set_mode(key)
            ui.info(f"🖥 GUI: Modus {modes.label()}")
        bruecke.senden(_gui_modus_stand())

    def aufgabe_anhalten(nr) -> None:
        """⏹ an einer Aufgaben-Karte: wie Entf in der Aufgaben-Liste des Terminals."""
        import hintergrund
        if isinstance(nr, int) and not isinstance(nr, bool):
            bruecke.senden({"t": "info", "text": "⏹ " + hintergrund.anhalten(nr)})

    async def zug(text: str, bilder: int = 0) -> None:
        """Ein Zug aus dem Fenster: alle Werkzeuge wie im Terminal, Bestätigungen erscheinen als Karte.
        Beginnt der Text mit einem bekannten /-Befehl, läuft er als Befehl."""
        if _gui_ist_befehl(text):
            await befehl(" ".join(text.split()))
            return
        await _fenster_zug(ctx, text, bruecke.senden, bruecke.fragen, erlaubt=None, quelle="gui", kopf="🖥 GUI",
                           zusatz=(_gui_bildauftrag(bilder) if bilder else "") + karte.auftrag(text) + antwortknoepfe.HINWEIS,
                           anzeige=(f"🖼 ×{bilder}  {text}" if bilder > 1 else f"🖼 {text}") if bilder else None)
        bruecke.senden(_gui_zustand(ctx))

    async def bild_urteil(a: dict) -> None:
        """👍/👎 mit Gründen aus der Bildansicht des Fensters – dieselbe Stelle wie im Atelier (/pic)."""
        if (erg := await asyncio.to_thread(_bild_urteil, a)) is not None:
            bruecke.senden({"t": "info" if erg[0] else "warn", "text": erg[1]})

    async def staerke(wert: str) -> None:
        """Denkstufe aus der Eingabeleiste: nur eine, die das Modell gerade anbietet, als Befehl wie im Terminal."""
        if wert != ctx.strength and any(s["wert"] == wert for s in _gui_staerken(ctx)):
            async with TURN_LOCK:                # nie mitten in einem Zug umstellen
                ui.info(f"🖥 GUI: Denken {wert}")
                await handle_line(ctx, f"/staerke {wert}")
        bruecke.senden(_gui_zustand(ctx))

    async def neuer_chat() -> None:
        await _chat_neu(ctx, "🖥 GUI")

    async def modelle() -> None:
        bruecke.senden({"t": "modelle", "liste": await asyncio.to_thread(_gui_modelle, ctx)})

    async def modell(ref: str) -> None:
        """Wahl im Modellmenü: nur ein Modell, das das Menü gerade anbietet, als Befehl wie im Terminal."""
        if any(m["ref"] == ref for m in await asyncio.to_thread(_gui_modelle, ctx)) and ref != ctx.model:
            ui.info(f"🖥 GUI: Modell {ref}")
            await handle_line(ctx, f"/model {ref}")
        bruecke.senden(_gui_zustand(ctx))

    def hell(an: bool) -> None:
        config.update(gui_hell=bool(an))

    def akzent_merken(farben) -> None:
        """Akzente aus dem Bild der Persönlichkeit, die das Fenster gerade zeigt – für den nächsten Start."""
        import re
        if isinstance(farben, dict):
            config.update(gui_akzent={k: str(v) for k, v in farben.items()
                                      if k in ("cyan", "lila") and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v))})

    async def chat_oeffnen(nr) -> None:
        """Ein früheres Gespräch der aktiven Persönlichkeit aus der Seitenleiste weiterführen."""
        async with TURN_LOCK:                    # nie mitten in einem Zug wechseln
            meta = next((c for c in chatstore.eigene() if c["id"] == nr), None)
            if meta is not None and nr != ctx.current_chat and _gespraech_laden(ctx, meta, zuruecksetzen=True):
                _kontext_neu_zaehlen(ctx)
                ui.info(f"🖥 GUI: Gespräch „{meta['title']}“ geht weiter")
        _gui_spiegeln(ctx)

    async def persona_setzen(key: str) -> None:
        async with TURN_LOCK:                    # nie mitten in einem Zug wechseln
            if key in PS.list_all() and key != PS.active().key:
                PS.set_active(key)
                ui.info(f"🖥 GUI: Persönlichkeit {PS.active().name}")
                _sprueche_im_hintergrund()
                _neuer_chat_nach_wechsel(ctx)
        _gui_spiegeln(ctx)                       # Zustand, Chats und Verlauf der neuen

    def _kz_seiten(gruppen: list[dict]) -> list[dict]:
        import kontrollzentrum as KZ
        seiten = []
        for kennung in (k for g in gruppen for k in g["seiten"]):
            try:
                if (daten := KZ.einstell_daten(kennung)) is not None:
                    seiten.append(daten)
            except Exception as e:
                ui.info(f"⚙ GUI-Einstellungen: {kennung}: {fehlertext.klar(e)}")
        return seiten

    async def einstellungen_async(gemeldet: str = "") -> None:
        """Befehls-Einstellungen und die Controllcenter-Seiten (Info-Felder lesen Zähler: im Hintergrund)."""
        import einstellseite
        gruppen = einstellseite.gruppen()
        eintraege = einstellseite.seite()
        seiten = await asyncio.to_thread(_kz_seiten, gruppen)
        bruecke.senden({"t": "einstellungen", "eintraege": eintraege, "gruppen": gruppen, "seiten": seiten,
                        "gemeldet": gemeldet})

    def einstellungen(gemeldet: str = "") -> None:
        asyncio.ensure_future(einstellungen_async(gemeldet))

    def kz_setzen(a: dict) -> None:
        """Felder einer Controllcenter-Seite: nur Schlüssel dieser Seite, geprüft wie im Controllcenter."""
        import kontrollzentrum as KZ
        kennung = str(a.get("id") or "")
        werte, fehler = KZ.einstell_werte_pruefen(kennung, a.get("werte") if isinstance(a.get("werte"), dict) else {})
        if fehler:
            einstellungen(f"⚠ {fehler}")
        elif (fehler := KZ.einstell_speichern(werte)):
            einstellungen(f"⚠ {fehler}")
        else:
            einstellungen("✓ Gespeichert – " + ("gilt ab dem nächsten Bild." if kennung in KZ.EINSTELL_BILDER
                                                 else "gilt sofort."))

    async def kz_knopf(a: dict) -> None:
        import kontrollzentrum as KZ
        kennung, knopf = str(a.get("id") or ""), str(a.get("knopf") or "")
        try:                                     # Entladen wartet auf laufende Rechnungen
            text = "✓ " + await asyncio.to_thread(KZ.einstell_knopf, kennung, knopf)
        except Exception as e:
            text = f"⚠ {fehlertext.klar(e)}"
        await einstellungen_async(text)

    async def einstellung(befehl: str, wert: str) -> None:
        """Eine Wahl der Einstellungsseite: nur, was die Seite gerade anbietet, als Befehl wie im Terminal."""
        import einstellseite
        zeile = einstellseite.befehl_fuer(befehl, wert)
        if zeile is None:
            einstellungen(f"⚠ {befehl} {wert} gibt es hier nicht (mehr).")
            return
        try:
            async with TURN_LOCK:                # nie mitten in einem Zug umstellen
                ui.info(f"⚙ GUI-Einstellung: {zeile}")
                await handle_line(ctx, zeile)
        except Exception as e:
            einstellungen(f"⚠ {zeile}: {fehlertext.klar(e)}")
            return
        einstellungen(f"✓ {zeile}")

    async def fenster_oeffnen(was: str) -> None:
        """Knöpfe „Öffnen“ der Seitenleiste: nur diese festen Fenster, als Befehl wie im Terminal."""
        zeile = {"musik": "/musik", "charaktere": "/charakter", "apps": "/appstore oeffnen"}.get(was)
        if zeile is not None:
            await handle_line(ctx, zeile)

    vorlese_nr = [0]

    async def vorlesen(text: str) -> None:
        """Eine Antwort aus dem Fenster vorlesen; am Ende (oder bei Stopp) bekommt das Fenster Bescheid."""
        import stimme
        vorlese_nr[0] += 1
        nr = vorlese_nr[0]
        stimme.stopp()
        if stimme.modus() == "aus":
            bruecke.senden({"t": "vorlesen_ende", "hinweis": "🔇 Die Stimme ist aus – im Terminal schaltet "
                                                            "/voice knopf sie für solche Anfragen ein."})
            return
        if not stimme.sagen(karte.ohne_markierung(text)):
            bruecke.senden({"t": "vorlesen_ende", "hinweis": "🔇 Kein Stimm-Modell gefunden (/voice zeigt mehr)."})
            return
        await asyncio.sleep(0.5)                 # bis der Stimm-Faden den Auftrag hat
        while stimme.spricht() and nr == vorlese_nr[0]:
            await asyncio.sleep(0.3)
        if nr == vorlese_nr[0]:
            fehler = stimme.letzter_fehler()
            bruecke.senden({"t": "vorlesen_ende", **({"hinweis": f"🔇 {fehler}"} if fehler else {})})

    def vorlesen_stopp() -> None:
        import stimme
        vorlese_nr[0] += 1
        stimme.stopp()

    plane = lambda coro: asyncio.run_coroutine_threadsafe(coro, loop)
    handlers = {
        "vorlesen": lambda a: plane(vorlesen(str(a.get("text") or ""))),
        "vorlesen_stopp": lambda a: vorlesen_stopp(),
        "oeffnen": lambda a: plane(fenster_oeffnen(str(a.get("was") or ""))),
        "einstellungen": lambda a: loop.call_soon_threadsafe(einstellungen),
        "einstellung": lambda a: plane(einstellung(str(a.get("befehl") or ""), str(a.get("wert") or ""))),
        "kz_setzen": lambda a: loop.call_soon_threadsafe(kz_setzen, a),
        "kz_knopf": lambda a: plane(kz_knopf(a)),
        "karte_suche": lambda a: plane(karte_suche(a.get("frage"))),
        "kacheln": lambda a: plane(kacheln(a.get("z"), a.get("liste"))),
        "senden": lambda a: plane(zug(str(a.get("text") or ""), _gui_bildanzahl(a.get("bilder")))),
        "stopp": lambda a: loop.call_soon_threadsafe(_gui_stopp),
        "staerke": lambda a: plane(staerke(str(a.get("wert") or ""))),
        "zustand": lambda a: loop.call_soon_threadsafe(_gui_spiegeln, ctx),
        "neu": lambda a: plane(neuer_chat()),
        "chat_oeffnen": lambda a: plane(chat_oeffnen(a.get("id"))),
        "modelle": lambda a: plane(modelle()),
        "modell": lambda a: plane(modell(str(a.get("ref") or ""))),
        "hell": lambda a: loop.call_soon_threadsafe(hell, a.get("an") is True),
        "akzent": lambda a: loop.call_soon_threadsafe(akzent_merken, a.get("farben")),
        "persona": lambda a: plane(persona_setzen(str(a.get("key") or ""))),
        "galerie": lambda a: bruecke.senden({"t": "galerie", "bilder": _gui_bilder()}),
        "skill": lambda a: _gui_skill(bruecke, str(a.get("kennung") or "")),
        "profil": lambda a: loop.call_soon_threadsafe(_gui_profil, ctx, bruecke, a),
        "urteil": lambda a: plane(bild_urteil(a)),
        "befehle": lambda a: loop.call_soon_threadsafe(befehle, a.get("text")),
        "arbeitsmodus": lambda a: loop.call_soon_threadsafe(arbeitsmodus, a.get("key")),
        "aufgabe_anhalten": lambda a: loop.call_soon_threadsafe(aufgabe_anhalten, a.get("nr")),
    }
    bruecke = gui_bruecke.GuiBruecke(
        loop, handlers,
        bei_wechsel=lambda n: loop.call_soon_threadsafe(_fenster_steuern, "tray" if n else "zeigen"))
    import profilbild
    profilbild.GEAENDERT = _gui_profilbild_melden
    import hintergrund
    hintergrund.BEI_FERTIG.append(lambda e: bruecke.senden(_gui_aufgabe_fertig(e)))
    ui.FENSTER_ERINNERUNG = lambda text: bruecke.senden({"t": "erinnerung", "text": str(text)})
    loop.create_task(_gui_stand_melden(bruecke))
    return bruecke


def _testwoche_urteil(pfad: str, wertung: str) -> None:
    """👍/👎 zählt auch für eigene LoRAs in der Testwoche (lorazertifikat)."""
    try:
        import atelier
        import lorazertifikat
        for p in {pfad, atelier.urteil_ziel(pfad)}:
            lorazertifikat.urteil(p, wertung)
    except Exception as e:
        import debugbericht
        debugbericht.fehler("LoRA-Testwoche", e)


def _bild_urteil(a: dict) -> tuple[bool, str] | None:
    """👍/👎 des Nutzers zu einem Bild (Atelier und Desktop-Fenster): (gemerkt, Hinweis); None, wenn Bild oder
    Wertung nicht gelten. Mit Gründen (angeklickt oder geschrieben) wird es auch eine Geschmacks-Notiz, die die KI
    vor dem Malen sieht – wie das Werkzeug bild_bewerten."""
    import atelier as AT
    import promptschmied
    pfad, wertung = str(a.get("pfad") or ""), str(a.get("wertung") or "")
    if not AT.bild_ok(pfad) or wertung not in ("gut", "schlecht"):
        return None
    _testwoche_urteil(pfad, wertung)
    daumen = "👍" if wertung == "gut" else "👎"
    warum = AT.urteil_warum(a.get("gruende"), a.get("text"))
    if warum:
        import actions
        r = actions._bild_bewerten({"warum": warum, "urteil": wertung, "bild": pfad})
        ok = getattr(r, "ok", True) is not False
        return ok, (daumen + " Gemerkt mit Grund – die KI sieht es vor dem nächsten Malen, der Prompt-Schmied lernt "
                    "mit.") if ok else str(getattr(r, "text", r))
    ziel = AT.urteil_ziel(pfad)
    ok = promptschmied.urteil(ziel, wertung, *AT.bild_texte(ziel))
    return ok, (daumen + " Gemerkt – der Prompt-Schmied lernt daraus.") if ok else \
        "Dieses Bild kann der Prompt-Schmied nicht zuordnen."


GUI_WAHL_MAX = 12                               # so viele Antworten zeigt eine Rückfrage-Karte im Fenster
GUI_BEFEHLE_MAX = 8                             # Einträge der Klick-Liste über dem Eingabefeld
GUI_BEFEHL_TEXT_MAX = 200
GUI_OHNE_BEFEHLE = frozenset({"/exit", "/quit"})   # beenden über das Symbol im Infobereich, nicht aus dem Fenster


def _gui_ist_befehl(text: str) -> bool:
    """Beginnt der Text aus dem Fenster mit einem bekannten /-Befehl (einzeilig)? Sonst geht er an die KI."""
    import commands as _C
    t = str(text or "").strip()
    return t.startswith("/") and "\n" not in t and _C.parse(t)[0] in _C._BEKANNT


GUI_AUFGABEN_TAKT_S = 1.0                       # so oft sieht das Fenster nach laufenden Hintergrund-Aufgaben
GUI_ERGEBNIS_MAX = 20000                        # Zeichen des Ergebnisses ans Fenster (alle Bildpfade einer Serie)


def _gui_aufgabe_fertig(e: dict) -> dict:
    """Fertig-Meldung einer Hintergrund-Aufgabe fürs Fenster; Bildpfade im Ergebnis zeigt es als Vorschau."""
    import hintergrund
    return {"t": "aufgabe_fertig", "nr": e.get("nr"), "titel": str(e.get("titel") or ""), "ok": bool(e.get("ok")),
            "dauer": hintergrund.dauer_text(e), "ergebnis": str(e.get("ergebnis") or "")[:GUI_ERGEBNIS_MAX]}


def _gui_modus_stand() -> dict:
    """Arbeitsmodus fürs Fenster; im Auto-Modus mit der Restzeit bis zum Zünder."""
    import modes
    key, rest = modes.current(), modes.auto_remaining()
    return {"t": "modus_stand", "key": key, "text": modes.label(key), "rest": rest,
            "modi": [[k, f"{sym} {name}"] for k, sym, name in modes.MODES]}


def _gui_plan() -> dict:
    """Todo-Liste der Runde fürs Fenster (None: keine) – wie der gelbe Kasten im Terminal."""
    import plan
    d = plan.daten()
    if d is None:
        return {"t": "plan", "daten": None}
    aktuell = plan.aktuell(d)
    erledigt, gesamt = plan.zaehlen(d)
    return {"t": "plan", "daten": {
        "ziel": str(d.get("ziel") or ""), "erledigt": erledigt, "gesamt": gesamt,
        "punkte": [{"nr": p["nr"], "text": str(p.get("text") or ""), "zeichen": plan.zeichen(p, d),
                    "gestrichen": p["status"] == plan.GESTRICHEN,
                    "dran": aktuell is not None and p["nr"] == aktuell["nr"]} for p in d.get("punkte", [])]}}


async def _gui_stand_melden(bruecke) -> None:
    """Laufender Stand ans Fenster, solange eines verbunden ist, je Art nur bei Änderung: Hintergrund-Aufgaben,
    Kontext-Füllstand, Arbeitsmodus (mit Zünder) und die Todo-Liste."""
    import hintergrund
    zuletzt: dict = {}

    def melden(art: str, quelle) -> None:
        try:
            ev = quelle()
        except Exception:
            return
        if ev != zuletzt.get(art):
            bruecke.senden(ev)
            zuletzt[art] = ev
    while True:
        await asyncio.sleep(GUI_AUFGABEN_TAKT_S)
        if not bruecke.verbunden():
            zuletzt.clear()                      # ein neu geöffnetes Fenster bekommt den Stand wieder
            continue
        melden("aufgaben", lambda: {"t": "aufgaben", "liste": hintergrund.fuer_fenster()})
        melden("kontext", lambda: {"t": "kontext", "genutzt": int(SESSION.get("ctx") or 0),
                                   "max": int(SESSION.get("ctx_max") or 0)})
        melden("modus", _gui_modus_stand)
        melden("plan", _gui_plan)


_STEUER_NR = 0
# Beim Laden aus der Umgebung nehmen: Kindprozesse (Befehle der KI) erben ihn sonst und könnten das Fenster steuern.
_STEUER_KEY = os.environ.pop("NEMICLI_STEUER_KEY", "")
_STEUER_ABSTAND_S = 0.08        # die Pseudokonsole reicht je Bild nur den zuletzt gesetzten Titel weiter
_STEUER_SCHLANGE = None


def _fenster_steuern(befehl: str) -> None:
    """Befehl ans eigene Terminal-Fenster (terminal_fenster.py) über den Konsolentitel –
    nur dort; in anderen Terminals bliebe der Titel sonst sichtbar stehen. Die Befehle gehen
    nacheinander mit Abstand hinaus: Von zwei Titeln kurz hintereinander käme nur der zweite an."""
    global _STEUER_SCHLANGE  # noqa: PLW0603
    if os.name != "nt" or os.environ.get("NEMICLI_FENSTER") != "1":
        return
    if _STEUER_SCHLANGE is None:
        import queue
        import threading
        _STEUER_SCHLANGE = queue.Queue()
        threading.Thread(target=_steuer_senden, args=(_STEUER_SCHLANGE,), name="fenster-steuern",
                         daemon=True).start()
    _STEUER_SCHLANGE.put(befehl)


def _steuer_senden(schlange) -> None:
    global _STEUER_NR  # noqa: PLW0603
    schluessel = _STEUER_KEY or os.environ.get("NEMICLI_STEUER_KEY", "")
    while True:
        befehl = schlange.get()
        _STEUER_NR += 1
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(f"nemicli-steuer:{schluessel}:{befehl}:{_STEUER_NR}")
        except Exception:
            pass
        time.sleep(_STEUER_ABSTAND_S)


def gui_oeffnen(bruecke, schalter: str = "--gui", zusatz: tuple[str, ...] = ()) -> None:
    """Startet ein Fenster (--gui, --musik) als eigenen Prozess; es verbindet sich über die Brücke.
    zusatz: weitere Argumente nach dem Schalter (z. B. der Reiter der Bild-Werkstatt)."""
    env = dict(os.environ, NEMICLI_GUI_PIPE=bruecke.adresse, NEMICLI_GUI_KEY=bruecke.schluessel.hex())
    if getattr(sys, "frozen", False):
        befehl = [str(paths.exe_ohne_fenster()), schalter, *zusatz]
    else:
        py = Path(sys.executable)
        fensterlos = py.with_name("pythonw.exe")
        befehl = [str(fensterlos if fensterlos.is_file() else py), str(Path(__file__).resolve()), schalter, *zusatz]
    import fensterprozess
    fensterprozess.starten(befehl, env=env, cwd=os.getcwd())


async def start_musik(ctx: "Ctx"):
    """Brücke zum Musik-Fenster (/musik): Wunsch ausarbeiten lassen und komponieren. „Stopp“ im Fenster hält
    den Motor beim nächsten Rechenschritt an und bricht ein laufendes Ausarbeiten ab."""
    import threading
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None
    halt = threading.Event()
    laufend: dict = {"auftrag": None}

    def antwort(art: str, **felder) -> None:
        bruecke.senden({"t": art, **felder})

    async def ausarbeiten(a: dict) -> None:
        from musik import wunsch
        if ctx.backend is None:
            antwort("fehler", text="Kein Modell verbunden – im Terminal erst ein Modell wählen.")
            return
        gesang = bool(a.get("gesang", True))
        sekunden = a.get("sekunden")
        antwort("status", text=f"✨ {PS.active().name} arbeitet den Wunsch aus …", laeuft=True)
        try:
            async with TURN_LOCK:
                roh = await ctx.backend.ask_once(
                    wunsch.anfrage(str(a.get("wunsch") or ""), sekunden, gesang, a.get("entwurf") or None),
                    wunsch.SYSTEM)
            antwort("entwurf", **wunsch.lesen(roh, gesang, sekunden))
        except Exception as e:
            antwort("fehler", text=f"Ausarbeiten fehlgeschlagen: {fehlertext.klar(e)}")

    async def komponieren(a: dict) -> None:
        import hintergrund
        import imagegen
        from musik import auswahl
        musikmotor = auswahl.motor_fuer(a.get("modell"))
        if (grund := musikmotor.fehlt() or hintergrund.sperre("musik_machen")):
            antwort("fehler", text=grund)
            return

        def melden(text: str) -> None:
            antwort("status", text="🎵 " + text, laeuft=True)
        halt.clear()
        try:
            async with TURN_LOCK:
                erg = await asyncio.to_thread(imagegen._gpu_fuer_bild(musikmotor.komponieren),
                                              str(a.get("stil") or ""), str(a.get("text") or ""),
                                              float(a.get("sekunden") or 30), bpm=a.get("bpm") or None,
                                              tonart=a.get("tonart") or None, sprache=a.get("sprache") or None,
                                              seed=a.get("seed"), on_status=melden, abbruch=halt.is_set,
                                              titel=str(a.get("titel") or ""), kuenstler=PS.active().name,
                                              planen=bool(a.get("planen", True)))
        except Exception as e:
            if halt.is_set():
                antwort("angehalten", text="⏹ Angehalten – es wurde nichts gespeichert.")
            else:
                antwort("fehler", text=f"Komponieren fehlgeschlagen: {fehlertext.klar(e)}")
            return
        ui.info(f"🎵 Musik-Fenster: {erg['pfad']}")
        antwort("fertig", pfad=str(erg["pfad"]), titel=erg.get("titel") or "", seed=erg["seed"],
                sekunden=round(erg["sekunden"]), rechnen=round(erg["sekunden_rechnen"], 1))

    async def covern(a: dict) -> None:
        import hintergrund
        import imagegen
        from musik import motor, tondatei
        vorlage = Path(str(a.get("vorlage") or ""))
        if vorlage.suffix.lower() not in tondatei.ENDUNGEN or not vorlage.is_file():
            antwort("fehler", text=f"Keine lesbare Audiodatei: {vorlage}")
            return
        if (grund := motor.fehlt() or hintergrund.sperre("musik_cover")):
            antwort("fehler", text=grund)
            return

        def melden(text: str) -> None:
            antwort("status", text="🎙 " + text, laeuft=True)
        halt.clear()
        try:
            async with TURN_LOCK:
                erg = await asyncio.to_thread(imagegen._gpu_fuer_bild(motor.covern), vorlage,
                                              str(a.get("stil") or ""), a.get("text") or None,
                                              titel=str(a.get("titel") or ""), naehe=float(a.get("naehe") or 0),
                                              seed=a.get("seed"), on_status=melden, abbruch=halt.is_set,
                                              kuenstler=PS.active().name)
        except Exception as e:
            if halt.is_set():
                antwort("angehalten", text="⏹ Angehalten – es wurde nichts gespeichert.")
            else:
                antwort("fehler", text=f"Cover fehlgeschlagen: {fehlertext.klar(e)}")
            return
        ui.info(f"🎙 Musik-Fenster (Cover): {erg['pfad']}")
        antwort("fertig", pfad=str(erg["pfad"]), titel=erg.get("titel") or "", seed=erg["seed"],
                sekunden=round(erg["sekunden"]), rechnen=round(erg["sekunden_rechnen"], 1))

    def songs(_a: dict) -> None:
        import profilordner
        ordner = profilordner.ordner("Musik", anlegen=False)
        liste = sorted(ordner.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)[:30] \
            if ordner.is_dir() else []
        antwort("songs", liste=[str(p) for p in liste], name=PS.active().name)
        modelle_senden()

    def modelle_senden() -> None:
        from musik import auswahl
        antwort("modelle", liste=auswahl.liste(), gewaehlt=auswahl.gewaehlt())

    def modell(a: dict) -> None:
        from musik import auswahl
        auswahl.waehlen(str(a.get("id") or ""))
        modelle_senden()

    def plane(coro):
        laufend["auftrag"] = asyncio.run_coroutine_threadsafe(coro, loop)
        return laufend["auftrag"]

    def stopp(_a: dict) -> None:
        """Motor hält beim nächsten Rechenschritt an; ein Ausarbeiten (Frage ans Modell) endet sofort."""
        halt.set()
        auftrag = laufend["auftrag"]
        if ausarbeiten_laeuft["an"] and auftrag is not None and not auftrag.done():
            auftrag.cancel()
            antwort("angehalten", text="⏹ Ausarbeiten abgebrochen.")

    ausarbeiten_laeuft = {"an": False}

    async def ausarbeiten_mit_merker(a: dict) -> None:
        ausarbeiten_laeuft["an"] = True
        try:
            await ausarbeiten(a)
        finally:
            ausarbeiten_laeuft["an"] = False

    handlers = {
        "ausarbeiten": lambda a: plane(ausarbeiten_mit_merker(a)),
        "komponieren": lambda a: plane(komponieren(a)),
        "covern": lambda a: plane(covern(a)),
        "songs": songs,
        "modell": modell,
        "stopp": stopp,
    }
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke


GRUPPE_MALEN_JE_RUNDE = 1               # Bilder je Nachricht des Nutzers (bzw. je „Passen“)


async def start_gruppe(ctx: "Ctx"):
    """Brücke zum Fenster der Gruppenrunde (/gruppe): mehrere Persönlichkeiten reden mit dem Nutzer und
    untereinander, jede in einer eigenen Anfrage (tools/gruppe.py). ⏹ Stopp (auch ESC) hält die Runde sofort an;
    ein Bild, das schon gemalt wird, malt noch zu Ende."""
    import gruppe as GR
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None
    r: dict = {"keys": [], "namen": [], "rollen": {}, "verlauf": [], "beginn": 0.0, "auftrag": None, "malen": 0}

    def senden(art: str, **felder) -> None:
        if bruecke is not None:
            bruecke.senden({"t": art, **felder})

    def key_von(name: str) -> str:
        return r["keys"][r["namen"].index(name)]

    def teilnehmer_daten() -> list[dict]:
        return [{"name": n, "bild": GR.portraet(n), "rolle": GR.ROLLEN.get(r["rollen"].get(n, ""), "")}
                for n in r["namen"]]

    def fuer_fenster(e: dict) -> dict:
        return {"wer": e.get("wer") or "", "text": e.get("text") or "", "bild": e.get("bild") or "",
                "nutzer": bool(e.get("nutzer")), "hinweis": e.get("art") == "hinweis", "mit": e.get("mit") or "",
                "portraet": GR.portraet(e["wer"]) if e.get("wer") in r["namen"] else "",
                "zeit": time.strftime("%H:%M", time.localtime(e.get("zeit") or time.time()))}

    def eintragen(e: dict) -> None:
        e.setdefault("zeit", time.time())
        r["verlauf"].append(e)
        senden("beitrag", **fuer_fenster(e))

    def hinweis(text: str) -> None:
        eintragen({"art": "hinweis", "text": text[:300]})

    def start(_a: dict | None = None) -> None:
        senden("auswahl", liste=GR.auswahl(), nutzer=PS.nutzername(),
               modell=bool(ctx.backend is not None and hasattr(ctx.backend, "ask_once")))

    async def malen(name: str, szene: str, mit: str) -> None:
        import bildsperre
        import hintergrund
        import imagegen
        mit = next((n for n in r["namen"] if n.lower() == mit.strip().lstrip("@").lower() and n != name), "")
        if r["malen"] >= GRUPPE_MALEN_JE_RUNDE:
            hinweis(f"🎨 {name} wollte noch ein Bild malen – eins je Runde reicht.")
            return
        r["malen"] += 1
        if hintergrund.sperre("bild_malen"):
            hinweis(f"🎨 {name} kann gerade nicht malen: Die Grafikkarte ist mit einer anderen Aufgabe belegt.")
            return
        try:
            prompt, seed = GR.bild_prompt(name, szene)
        except ValueError as e:
            hinweis(f"🎨 {fehlertext.klar(e)}")
            return
        senden("malt", name=name)
        try:
            async with TURN_LOCK:
                pfad = await asyncio.to_thread(imagegen.paint, prompt, seed=seed, kern_von=name)
        except bildsperre.Gesperrt:
            hinweis(f"🔒 Das Bild von {name} wurde nicht gemalt – die Bildsperre hat es abgewiesen.")
            return
        except Exception as e:
            hinweis(f"🎨 Malen fehlgeschlagen ({fehlertext.klar(e)})")
            return
        finally:
            senden("malt", name="")
        pfad = await asyncio.to_thread(GR.bild_ablegen, str(pfad), name)
        eintragen({"wer": name, "bild": pfad, "szene": " ".join(szene.split()), "mit": mit})

    async def aktion(name: str, a: dict) -> None:
        tool = str(a.get("tool") or "").strip().lower()
        if tool == "rolle" and (rolle := GR.rolle_lesen(a.get("rolle"))) is not None:
            if rolle:
                r["rollen"][name] = rolle
            else:
                r["rollen"].pop(name, None)
            senden("teilnehmer", liste=teilnehmer_daten())
        elif tool == "malen":
            await malen(name, str(a.get("szene") or a.get("prompt") or ""), str(a.get("mit") or ""))

    async def zug(name: str, auftrag: str = "") -> str:
        """Ein Beitrag von `name` – eigener System-Prompt, eigene Anfrage."""
        senden("schreibt", name=name)
        try:
            system = GR.system_prompt(key_von(name), r["keys"], r["rollen"])
            async with TURN_LOCK:
                roh = await ctx.backend.ask_once(GR.anfrage(r["verlauf"], name, auftrag=auftrag), system)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            hinweis(f"{name} hat nicht geantwortet ({fehlertext.klar(e)})")
            return ""
        finally:
            senden("schreibt", name="")
        text, aktionen = GR.antwort_lesen(roh, name, r["namen"])
        if text:
            eintragen({"wer": name, "text": text})
            try:                                            # Erinnern darf die Runde nie anhalten
                await asyncio.to_thread(GR.erinnern, name, r["verlauf"], text, r["namen"])
            except Exception as e:
                import debugbericht
                debugbericht.ereignis(f"Gruppenrunde: Erlebnis nicht gemerkt: {type(e).__name__}: {e}")
        for a in aktionen:
            await aktion(name, a)
        return text

    async def nachfragen() -> None:
        """Wer mit @Name direkt angesprochen wurde, darf noch antworten – höchstens NACHFRAGEN_MAX-mal."""
        for _ in range(GR.NACHFRAGEN_MAX):
            letzter = next((e for e in reversed(r["verlauf"]) if e.get("wer") in r["namen"] and e.get("text")), None)
            if letzter is None:
                return
            folge = [n for n in GR.angesprochen(letzter["text"], r["namen"], nur_at=True) if n != letzter["wer"]]
            if not folge:
                return
            await zug(folge[0])

    async def antworten(text: str, auftrag: str = "") -> None:
        for name in GR.reihenfolge(r["verlauf"], r["namen"], text):
            await zug(name, auftrag)
        await nachfragen()

    async def frei() -> None:
        auftrag = ("Der Nutzer hört gerade nur zu (er hat gepasst). Redet untereinander weiter – mit eigener Meinung, "
                   "gern auch Widerspruch.")
        dran: list[str] = []
        for _ in range(GR.PASSEN_ZUEGE):
            if (name := GR.naechster(r["verlauf"], r["namen"], dran)) is None:
                return
            dran.append(name)
            await zug(name, auftrag)

    def lauf(coro) -> None:
        if r["auftrag"] is not None and not r["auftrag"].done():
            coro.close()
            senden("hinweis", text="Die Runde redet gerade – kurz warten oder ⏹ Stopp.")
            return
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            coro.close()
            senden("hinweis", text="Kein Modell verbunden – im Terminal erst ein Modell wählen.")
            return
        r["malen"] = 0

        async def huelle() -> None:
            senden("laeuft", an=True)
            try:
                await coro
            except asyncio.CancelledError:
                hinweis("⏹ Angehalten.")
            except Exception as e:
                hinweis(f"Fehler in der Runde: {fehlertext.klar(e)}")
            finally:
                senden("laeuft", an=False)
                try:
                    await asyncio.to_thread(GR.protokoll_speichern, r["verlauf"], r["namen"], r["beginn"])
                except Exception as e:
                    import debugbericht
                    debugbericht.ereignis(f"Gruppenprotokoll nicht gespeichert: {type(e).__name__}: {e}")
        r["auftrag"] = asyncio.run_coroutine_threadsafe(huelle(), loop)

    def beginnen(a: dict) -> None:
        keys, fehler = GR.teilnehmer_pruefen(a.get("teilnehmer"))
        if fehler:
            senden("hinweis", text=fehler)
            return
        if r["auftrag"] is not None and not r["auftrag"].done():
            senden("hinweis", text="Die Runde redet gerade – erst ⏹ Stopp.")
            return
        alle = PS.list_all()
        r.update(keys=keys, namen=[alle[k].name for k in keys], rollen={}, verlauf=[], beginn=time.time())
        senden("runde", teilnehmer=teilnehmer_daten())
        thema = " ".join(str(a.get("thema") or "").split())[:GR.THEMA_MAX]
        if thema:
            eintragen({"wer": PS.nutzername(), "text": thema, "nutzer": True})
            lauf(antworten(thema))
        else:
            lauf(antworten("", "Die Runde beginnt gerade. Begrüß die anderen kurz und locker, in deiner Art."))

    def nachricht(a: dict) -> None:
        text = str(a.get("text") or "").strip()[:GR.NACHRICHT_MAX]
        if not text or not r["namen"]:
            return
        if r["auftrag"] is not None and not r["auftrag"].done():
            senden("hinweis", text="Die Runde redet gerade – kurz warten oder ⏹ Stopp.")
            return
        eintragen({"wer": PS.nutzername(), "text": text, "nutzer": True})
        lauf(antworten(text))

    def passen(_a: dict | None = None) -> None:
        if r["namen"]:
            lauf(frei())

    def stopp(_a: dict | None = None) -> None:
        if r["auftrag"] is not None and not r["auftrag"].done():
            r["auftrag"].cancel()

    def rolle(a: dict) -> None:
        name = str(a.get("name") or "")
        if name in r["namen"] and (neu := GR.rolle_lesen(a.get("rolle"))) is not None:
            if neu:
                r["rollen"][name] = neu
            else:
                r["rollen"].pop(name, None)
            senden("teilnehmer", liste=teilnehmer_daten())

    handlers = {"start": start, "beginnen": beginnen, "nachricht": nachricht, "passen": passen, "stopp": stopp,
                "rolle": rolle}
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke


def _buehne_zuletzt(ctx: "Ctx") -> str:
    """Letzte Antwort der Persönlichkeit im laufenden Gespräch – die Bühne zeigt sie beim Öffnen als Untertitel."""
    try:
        for m in reversed(getattr(ctx.backend, "messages", None) or []):
            if m.get("role") != "assistant":
                continue
            inhalt = m.get("content")
            if isinstance(inhalt, list):
                inhalt = " ".join(str(b.get("text") or "") for b in inhalt if isinstance(b, dict))
            text = str(inhalt or "").strip()
            if text:
                import karte
                return karte.ohne_markierung(text)[:1500]
    except Exception:
        pass
    return ""


async def start_buehne(ctx: "Ctx"):
    """Brücke zur Bühne (/buehne): die aktive Persönlichkeit groß im eigenen Fenster. Jede Nachricht ist ein normaler
    Chat-Zug der Sitzung (Werkzeuge wie im Chat-Modus, dasselbe Gespräch und Gedächtnis); dazu wählt die Bühne
    das Stimmungsbild zur Antwort, zeigt Gesten und liest sie auf Wunsch mit der Stimme der Persönlichkeit vor.
    Meldet das Fenster Stille („moment“), bekommt sie einen freien Moment: etwas sagen oder still bleiben.
    Aufträge: Sie darf sich Wecker stellen und Zeitplan-Aufträge vorschlagen; ist die Bühne offen, arbeitet sie
    ihre Wecker hier ab (buehne.an_buehne), und beim Öffnen erzählt sie von neuen Zeitplan-Berichten."""
    import buehne as BUEHNE
    import gui_bruecke
    import karte
    loop = asyncio.get_running_loop()
    bruecke = None
    b: dict = {"nr": 0, "auftrag": None}

    def senden(ev: dict) -> None:
        if bruecke is not None:
            bruecke.senden(ev)

    def stimme_an() -> bool:
        return bool(config.load().get("buehne_stimme", True))

    def von_sich_aus() -> bool:
        return bool(config.load().get("buehne_von_sich_aus", True))

    def stand() -> dict:
        import profilbild
        p = PS.active()
        gesichter = BUEHNE.gesichter(p.name)
        grund = profilbild.pfad()
        if grund is not None:
            gesichter["stimmungen"][""] = str(grund)
        st = _stimme_zustand()
        return {"t": "buehne_stand", "name": p.name, "nutzer": PS.nutzername(), **gesichter,
                "gesten": BUEHNE.gesten(p.name),
                "moment": {"an": von_sich_aus(), "min": BUEHNE.MOMENT_MIN_S, "max": BUEHNE.MOMENT_MAX_S},
                "modell": ctx.backend is not None, "hell": bool(config.load().get("gui_hell")),
                "stimme": {"an": stimme_an(), "da": bool(st["modell"]) and st["modus"] != "aus",
                           "modus": st["modus"]},
                "szene": BUEHNE.szene(time.localtime().tm_hour)}

    def frei() -> bool:
        return ctx.backend is not None and not laeuft() and not TURN_LOCK.locked()

    def berichte_erzaehlen() -> None:
        """Neue Zeitplan-Berichte seit dem letzten Besuch: Sie erzählt davon (gehört zu „Von sich aus“)."""
        jetzt = time.time()
        seit = config.load().get("buehne_berichte_seit")
        if not isinstance(seit, (int, float)):            # erster Besuch: ab jetzt zählen, nichts nachholen
            config.update(buehne_berichte_seit=jetzt)
            return
        if not von_sich_aus() or not frei() or not (berichte := BUEHNE.berichte_seit(float(seit))):
            return
        config.update(buehne_berichte_seit=jetzt)
        if (text := BUEHNE.zurueck_text(berichte)):
            b["auftrag"] = asyncio.run_coroutine_threadsafe(zug(text, art="zurueck"), loop)

    def start(_a: dict | None = None) -> None:
        senden(stand())
        if (zuletzt := _buehne_zuletzt(ctx)):
            senden({"t": "untertitel", "text": zuletzt})
        senden({"t": "geste", "pose": "winken"})
        berichte_erzaehlen()

    async def vorlesen(text: str) -> None:
        """Antwort mit ihrer Stimme; die Bühne bewegt sie, solange sie spricht."""
        import stimme
        b["nr"] += 1
        nr = b["nr"]
        stimme.stopp()
        if not stimme_an() or stimme.modus() == "aus" or not stimme.sagen(karte.ohne_markierung(text)):
            return
        senden({"t": "spricht", "an": True})
        try:
            await asyncio.sleep(0.5)                       # bis der Stimm-Faden den Auftrag hat
            while stimme.spricht() and nr == b["nr"]:
                await asyncio.sleep(0.25)
        finally:
            if nr == b["nr"]:
                senden({"t": "spricht", "an": False})

    async def zug(text: str, art: str = "", wecker: str = "") -> None:
        """Ein Chat-Zug von der Bühne. art "moment" (freier Moment) und "zurueck" (Berichte beim Öffnen): keine
        Nutzerzeile, Text erst am Ende, bei „(still)“ bleibt die Bühne, wie sie war. art "wecker": ihr eigener
        Wecker – statt der Nutzerzeile steht „⏰ Wecker: <wecker>“; Werkzeuge und Freigaben wie im Terminal, wo
        sie ihn sonst abarbeiten würde."""
        moment = art in ("moment", "zurueck")
        fertig: dict = {"text": ""}

        def melden(ev: dict) -> None:
            t = ev.get("t")
            if t == "answer_end" and ev.get("clean") and not ev.get("abgebrochen"):   # nach ⏹ nichts vorlesen
                fertig["text"] = str(ev["clean"])
            elif t == "action_result" and (bilder := BUEHNE.bilder_aus_text(str(ev.get("text") or ""))):
                import gefuehle
                for clip in [p for p in bilder if gefuehle.ist_clip(p)]:      # sie selbst bewegt sich, keine Karte
                    senden({"t": "gefuehl", "pfad": clip})
                    bilder.remove(clip)
                if bilder:
                    senden({"t": "bilder", "pfade": bilder})
            if moment and t in ("nutzer", "answer", "answer_end"):
                return
            if art == "wecker" and t == "nutzer":
                ev = {"t": "nutzer", "text": wecker, "von": BUEHNE.WECKER_VON}
            senden(ev)
        anzeige = {"moment": BUEHNE.MOMENT_ANZEIGE, "zurueck": BUEHNE.ZURUECK_ANZEIGE,
                   "wecker": f"{BUEHNE.WECKER_VON}: {wecker}"}.get(art)
        erlaubt = None if art == "wecker" else CHAT_WERKZEUGE | BUEHNE.AUFTRAG_WERKZEUGE
        if moment:
            import hintergrund                             # von sich aus redet sie hier nur, gemalt wird an der Kugel
            erlaubt = erlaubt - hintergrund.GPU_WERKZEUGE
        await _fenster_zug(ctx, text, melden, bruecke.fragen, erlaubt=erlaubt,
                           quelle="buehne", kopf="🎭 Bühne",
                           zusatz="" if moment else BUEHNE.AUFTRAG + BUEHNE.AUFTRAG_HINWEIS, anzeige=anzeige)
        senden(stand())
        if moment and BUEHNE.still(fertig["text"]):
            return
        if fertig["text"]:
            if moment:
                senden({"t": "nutzer", "text": ""})
                senden({"t": "answer_end", "clean": fertig["text"]})
            senden({"t": "untertitel", "text": karte.ohne_markierung(fertig["text"])})
            gesichter = BUEHNE.gesichter(PS.active().name)["stimmungen"]
            senden({"t": "stimmung", "wert": BUEHNE.stimmung_raten(fertig["text"], set(gesichter) - {""})})
            senden({"t": "geste", "pose": BUEHNE.geste_nach_zug("" if art else text, fertig["text"])})
            await vorlesen(fertig["text"])

    def laeuft() -> bool:
        return b["auftrag"] is not None and not b["auftrag"].done()

    def sagen(a: dict) -> None:
        text = str(a.get("text") or "").strip()[:BUEHNE.TEXT_MAX]
        if not text:
            return
        if laeuft():
            senden({"t": "info", "text": "Sie antwortet gerade – kurz warten oder ⏹ Stopp."})
            return
        b["auftrag"] = asyncio.run_coroutine_threadsafe(zug(text), loop)

    def moment(_a: dict | None = None) -> None:
        """Stille auf der Bühne: ein freier Moment – nur wenn sie darf und gerade nichts anderes läuft."""
        try:
            import stimme
            spricht = stimme.spricht()
        except Exception:
            spricht = False
        if not von_sich_aus() or not frei() or spricht:
            return
        b["auftrag"] = asyncio.run_coroutine_threadsafe(zug(BUEHNE.moment_text(), art="moment"), loop)

    def wecker_annehmen(d: dict) -> bool:
        """Ihr eigener Wecker ist fällig (vom Terminal abgeholt): auf der offenen Bühne abarbeiten."""
        if bruecke is None or not bruecke.verbunden() or not frei():
            return False
        from wache import erinnerungen as ER
        b["auftrag"] = asyncio.run_coroutine_threadsafe(
            zug(ER.auftrag(d), art="wecker", wecker=str(d.get("text") or "")), loop)
        return True

    def von_sich_aus_schalten(a: dict) -> None:
        config.update(buehne_von_sich_aus=bool(a.get("an")))
        senden(stand())

    def stopp(_a: dict | None = None) -> None:
        _gui_stopp()
        b["nr"] += 1
        try:
            import stimme
            if stimme.stopp():
                senden({"t": "spricht", "an": False})
        except Exception:
            pass

    def stimme_schalten(a: dict) -> None:
        an = bool(a.get("an"))
        config.update(buehne_stimme=an)
        if not an:
            stopp()
        senden(stand())

    handlers = {"start": start, "sagen": sagen, "stopp": stopp, "stimme": stimme_schalten, "moment": moment,
                "vonsichaus": von_sich_aus_schalten}
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    BUEHNE.buehne_setzen(wecker_annehmen)
    return bruecke


class AssistenzDienst:
    """🤝 Assistenz von Nemi Office: führt Aufgaben aus (buero/assistenz_lauf.py), auch wenn das Fenster zu ist.

    Das Denken übernimmt das Cloud-Modell der Sitzung mit eigenem Backend neben dem Chat; mit einem lokalen Modell
    teilt sie es sich mit dem Chat. Inhalte gehen weder ins Gedächtnis noch in Protokolle."""

    FRIST = 600

    def __init__(self):
        self.ab = None
        self.laeufe: dict[str, dict] = {}              # Aufgabe -> {"a", "macht", "faden"}
        self.backends: dict[str, object] = {}
        self.ctx = self.loop = self.senden = self.malen = self.sperre = None
        self._halten: set = set()

    def anbinden(self, ctx, loop, senden, malen) -> None:
        if loop is not self.loop:
            self.laeufe, self.backends, self.sperre = {}, {}, asyncio.Lock()
        self.ctx, self.loop, self.senden, self.malen = ctx, loop, senden, malen

    def annehmen(self, a: dict) -> None:
        """Auftrag aus dem Fenster (Lese-Faden der Brücke)."""
        self.loop.call_soon_threadsafe(lambda: self._planen(self._auftrag(a)))

    def _planen(self, arbeit):
        faden = self.loop.create_task(arbeit)
        self._halten.add(faden)
        faden.add_done_callback(self._halten.discard)
        return faden

    async def _auftrag(self, a: dict) -> None:
        from buero import assistenz as A
        from buero import unterlagen as U
        art, nr = str(a.get("art") or ""), str(a.get("aufgabe") or "")
        if self.ab is None or self.ab.ordner != A.standard_ordner():
            self.ab = A.Ablage()
        try:
            if art == "stopp":
                if nr in self.laeufe:
                    self.laeufe[nr]["faden"].cancel()
                return
            if art == "liste":
                await self._liste()
                return
            if art not in ("oeffnen", "senden", "weiter", "erlauben", "loeschen", "neu_anfangen"):
                return
            async with self.sperre:
                if not self.ab.fach.belegen():
                    self._hinweis(a, "Die Assistenz arbeitet gerade in einem anderen NemiCLI-Fenster.")
                    return
                try:
                    if art == "neu_anfangen":
                        self.ab.fach.freigeben()
                        self.ab.neu_anfangen()
                    self.ab.oeffnen()
                    await getattr(self, f"_{art}")(a, nr)
                finally:
                    self._freigeben()
            if art in ("loeschen", "neu_anfangen"):
                await self._liste()
        except U.Unlesbar as e:
            self._hinweis(a, str(e), neu_anfangen=self.ab.fach.vorhanden() and self.ab.fach._schluessel is None)
        except Exception as e:
            self._hinweis(a, fehlertext.klar(e))

    def _freigeben(self) -> None:
        if not self.laeufe and self.ab is not None:
            self.ab.fach.freigeben()

    async def _nichts(self, _a: dict, _nr: str) -> None:
        pass

    _neu_anfangen = _nichts

    def _hinweis(self, a: dict, text: str, **mehr) -> None:
        self.senden({"art": "hinweis", "aufgabe": str(a.get("aufgabe") or ""), "marke": a.get("marke"), "text": text, **mehr})

    def _zeigen(self, a: dict, marke=None) -> None:
        from buero import assistenz as A
        self.senden({"art": "aufgabe", "aufgabe": A.fuers_fenster(a), "kurz": A.kurz(a), "marke": marke,
                     "macht": self.laeufe.get(a["id"], {}).get("macht", "")})

    async def _liste(self) -> None:
        from buero import unterlagen as U
        alle = []
        if self.ab.fach.vorhanden():
            try:
                alle = await asyncio.to_thread(self.ab.liste)
            except U.Unlesbar:
                pass                                   # gemeldet wird es beim Öffnen einer Aufgabe
        verwaist = [z for z in alle if z["status"] == "laeuft" and z["id"] not in self.laeufe]
        if verwaist and self.ab.fach.belegen():        # keine andere Sitzung arbeitet daran: unterbrochen
            for z in verwaist:
                z["status"] = "angehalten"
            self._freigeben()
        self.senden({"art": "liste", "aufgaben": [{**z, "macht": self.laeufe.get(z["id"], {}).get("macht", "")}
                                                  for z in alle]})

    def _holen(self, nr: str) -> dict:
        if nr in self.laeufe:
            return self.laeufe[nr]["a"]
        a = self.ab.laden(nr)
        if a["status"] == "laeuft":
            a["status"] = "angehalten"
        return a

    async def _oeffnen(self, _a: dict, nr: str) -> None:
        self._zeigen(self._holen(nr))

    async def _loeschen(self, _a: dict, nr: str) -> None:
        if nr not in self.laeufe:
            self.ab.loeschen(nr)

    async def _senden(self, a: dict, nr: str) -> None:
        import base64
        from buero import assistenz as A
        aufgabe = self._holen(nr) if nr else self.ab.neu(PS.active().name)
        text, namen, fehlt = str(a.get("text") or "").strip()[:50_000], [], []
        for roh in [p for p in a.get("dateien") or [] if isinstance(p, str)][:50]:
            p = Path(roh)
            try:
                if not roh.startswith(("\\\\", "//")) and p.is_absolute() and p.is_dir():
                    namen.append(await asyncio.to_thread(A.ordner_dazu, aufgabe, p))
                    continue
                if roh.startswith(("\\\\", "//")) or not p.is_absolute() or not p.is_file():
                    raise A.Abgelehnt(f"„{p.name}“ ist nicht auf diesem PC")
                namen.append(await asyncio.to_thread(A.anhang_dazu, self.ab, aufgabe, p))
            except (A.Abgelehnt, OSError) as e:
                fehlt.append(str(e) if isinstance(e, A.Abgelehnt) else f"„{p.name}“: {fehlertext.klar(e)}")
        for b in [b for b in a.get("bilder") or [] if isinstance(b, str)][:10]:
            try:
                daten = base64.b64decode(b, validate=True)
                A.foto_jpeg(daten, 200)
                namen.append(A.anhang_daten(self.ab, aufgabe, "Bild.jpg", daten, "bild"))
            except ValueError as e:
                fehlt.append(str(e))
        if not text and not namen:
            self._hinweis(a, "\n".join(fehlt) or "Da kam nichts an.")
            return
        aufgabe["gespraech"].append({"von": "du", "text": text, "anhaenge": namen, "hinweis": " · ".join(fehlt),
                                     "zeit": A.jetzt()})
        self.ab.speichern(aufgabe)
        self._starten(aufgabe, a.get("marke"))

    async def _weiter(self, _a: dict, nr: str) -> None:
        self._starten(self._holen(nr))

    async def _erlauben(self, a: dict, nr: str) -> None:
        kennung = str(a.get("anbieter") or "")
        if kennung and kennung == self._anbieter(await asyncio.to_thread(self._foto_ref))[0]:
            config.update(unterlagen_erlaubt=sorted({*(config.load().get("unterlagen_erlaubt") or []), kennung}))
        self._starten(self._holen(nr))

    # Modelle
    def _foto_ref(self) -> str | None:
        """Eigene Wahl, sonst das aktive oder ein anderes eingestelltes Cloud-Modell, das Bilder sieht."""
        import ersatzbank
        import wachezentrale
        cfg, raus = config.load(), set(ersatzbank.rausgeflogen())
        for ref in (cfg.get("unterlagen_modell"), cfg.get("model"), *ersatzbank.liste(), wachezentrale.modell(cfg)):
            if isinstance(ref, str) and ersatzbank.ist_cloud(ref) and ref not in raus and _modell_sieht(ref):
                return ref
        return None

    @staticmethod
    def _anbieter(ref: str | None) -> tuple[str, str]:
        kennung = M.split_ref(ref)[0] if ref else ""
        return kennung, getattr(P.get(kennung), "label", "") or kennung

    @staticmethod
    def _erlaubt(kennung: str) -> bool:
        return bool(kennung) and kennung in (config.load().get("unterlagen_erlaubt") or [])

    async def _backend(self, ref: str):
        if ref not in self.backends:
            self.backends[ref] = await cloud_backend(ref)
        return self.backends[ref]

    async def _fragen(self, ref: str | None, prompt: str, system: str, mehr: bool) -> tuple[str, bool]:
        from buero import frage as BF

        async def los(b) -> tuple[str, bool]:
            if callable(getattr(type(b), "ask_arbeit", None)):
                return await (b.ask_arbeit(prompt, system, mehr=True) if mehr else b.ask_arbeit(prompt, system))
            return await b.ask_once(prompt, system), False
        if ref is not None:
            antwort, gekuerzt = await asyncio.wait_for(los(await self._backend(ref)), self.FRIST)
        else:
            async with TURN_LOCK:
                antwort, gekuerzt = await los(self.ctx.backend)
        return BF.antwort_sauber(antwort), bool(gekuerzt)

    async def _foto(self, ref: str | None, daten: bytes, frage: str) -> str:
        import base64
        from buero import assistenz as A
        from buero import assistenz_lauf as AL
        from buero import frage as BF
        kennung = self._anbieter(ref)[0]
        if ref is None:
            raise RuntimeError("Zum Lesen von Fotos brauche ich ein Cloud-Modell, das Bilder sehen kann. "
                               "Im Terminal wählst du mit /model eins aus.")
        if not self._erlaubt(kennung):
            raise AL.ErlaubnisFehlt("Fotos noch nicht freigegeben")
        roh = base64.b64encode(await asyncio.to_thread(A.foto_jpeg, daten)).decode("ascii")
        teil = ({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": roh}}
                if kennung == "anthropic" else {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{roh}"}})
        b = await self._backend(ref)
        return BF.antwort_sauber(await asyncio.wait_for(
            b.ask_messages("", [{"role": "user", "content": [{"type": "text", "text": frage}, teil]}]), 180))

    # Lauf
    def _starten(self, a: dict, marke=None) -> None:
        if a["id"] in self.laeufe:                     # sie arbeitet schon: das Neue nimmt sie gleich mit
            self._zeigen(a, marke)
            return
        a.update(status="laeuft", fehler="", wer=PS.active().name)
        self.laeufe[a["id"]] = {"a": a, "macht": "fängt an …", "faden": None}
        self._zeigen(a, marke)
        self.laeufe[a["id"]]["faden"] = self._planen(self._laufen(a))

    async def _laufen(self, a: dict) -> None:
        import debugbericht as _DBG
        import ersatzbank
        import profilordner
        import webfetch
        from buero import assistenz_lauf as AL
        start, frage = time.monotonic(), None

        def melden(aufgabe: dict, was: str) -> None:
            if aufgabe["id"] in self.laeufe:
                self.laeufe[aufgabe["id"]]["macht"] = was
            self._zeigen(aufgabe)
        try:
            foto_ref = await asyncio.to_thread(self._foto_ref)
            kennung, anbieter = self._anbieter(foto_ref)
            aktiv = getattr(self.ctx, "model", None) or config.load().get("model")
            ref = aktiv if isinstance(aktiv, str) and ersatzbank.ist_cloud(aktiv) else (
                foto_ref if self._erlaubt(kennung) else None)
            if ref is None and not hasattr(self.ctx.backend, "ask_once"):
                raise RuntimeError("Kein Modell verbunden. Im Terminal wählst du mit /model eins aus.")
            a["modell"] = ref or getattr(self.ctx, "model", "") or "lokal"
            p = PS.active()
            rolle = {"m": "der Assistent", "n": "die Assistenz"}.get(PS.geschlecht(p), "die Assistentin")
            zugang = AL.Zugang(fragen=lambda t, s, mehr: self._fragen(ref, t, s, mehr),
                               foto=lambda daten, f: self._foto(foto_ref, daten, f), malen=self.malen,
                               suchen=webfetch.search, seite=lambda u, teil: webfetch.fetch_ergebnis(u, teil)[0],
                               melden=melden)
            await AL.Lauf(self.ab, a, profilordner.ordner("Office"), zugang,
                          AL.system(p.name, getattr(p, "kurz", ""), rolle, getattr(p, "text", ""))).laufen()
            _DBG.ereignis(f"Office-Assistenz: fertig · {ref or 'lokal'} · {time.monotonic() - start:.0f} s", speicher=False)
        except asyncio.CancelledError:
            a["status"] = "angehalten"
        except AL.ErlaubnisFehlt:
            a["status"] = "angehalten"
            frage = {"art": "erlauben", "aufgabe": a["id"], "anbieter": kennung, "name": anbieter}
        except Exception as e:
            _DBG.ereignis(f"Office-Assistenz: abgebrochen – {type(e).__name__}", speicher=False)
            a["status"] = "fehler"
            a["fehler"] = ("Das Modell hat zu lange nicht geantwortet." if isinstance(e, asyncio.TimeoutError)
                           else fehlertext.klar(e))
        finally:
            self.laeufe.pop(a["id"], None)
            try:
                self.ab.speichern(a)
            except Exception as e:
                a["fehler"] = a.get("fehler") or f"Das ließ sich nicht speichern: {fehlertext.klar(e)}"
            if not self.sperre.locked():
                self._freigeben()
            self._zeigen(a)
            if frage:
                self.senden(frage)


ASSISTENZ = AssistenzDienst()


async def start_office(ctx: "Ctx"):
    """Brücke zu Nemi Office (/office): Stand senden und Fragen der Seitenleiste mit dem Modell der Sitzung
    beantworten. Das Fenster setzt Antworten nur auf Klick ins Dokument; hier wird nichts geschrieben."""
    import debugbericht as _DBG
    import erlebnisse
    import gui_bruecke
    import profilordner
    from buero import frage as BF
    import actions as _ACT
    from buero import werkzeuge as WZ
    loop = asyncio.get_running_loop()
    bruecke = None
    laufend: dict[int, object] = {}
    ergebnisse: dict[tuple[int, int], asyncio.Future] = {}

    def senden(art: str, **felder) -> None:
        if bruecke is not None:
            bruecke.senden({"t": art, **felder})

    gesichter = fenster_gesichter

    def stand(_a: dict | None = None) -> None:
        p = PS.active()
        senden("stand", name=p.name, ordner=str(profilordner.ordner("Office")), gesichter=gesichter(),
               geschlecht=PS.geschlecht(p),
               modell=bool(ctx.backend is not None and hasattr(ctx.backend, "ask_once")))

    async def fragen_ki(prompt: str, system: str, mehr: bool = False) -> tuple[str, bool]:
        """(Antwort ohne Denk-Teil, abgeschnitten). Arbeits-Budget, wo das Backend es kennt (`mehr`: nach einer
        abgeschnittenen Antwort die volle Länge); eine zu lange Antwort kommt mit dem vollständigen Teil zurück
        statt als Fehler."""
        start = time.monotonic()
        umfang = f"Prompt {len(prompt) + len(system)} Zeichen" + (" · mehr Platz" if mehr else "")
        abgeschnitten = False
        try:
            async with TURN_LOCK:
                if callable(getattr(type(ctx.backend), "ask_arbeit", None)):
                    antwort, abgeschnitten = await (ctx.backend.ask_arbeit(prompt, system, mehr=True) if mehr else
                                                    ctx.backend.ask_arbeit(prompt, system))
                else:
                    antwort = await ctx.backend.ask_once(prompt, system)
        except Exception as e:
            _DBG.ereignis(f"Office-KI: Fehler nach {time.monotonic() - start:.1f} s · {umfang} – "
                          f"{type(e).__name__}: {str(e)[:200]}", speicher=False)
            raise
        _DBG.ereignis(f"Office-KI: {getattr(ctx, 'model', '') or '?'} · {time.monotonic() - start:.1f} s · "
                      f"{len(antwort or '')} Zeichen · {umfang}" + (" · ABGESCHNITTEN (Tokenbudget)"
                                                                     if abgeschnitten else ""), speicher=False)
        return BF.antwort_sauber(antwort), bool(abgeschnitten)

    async def ausfuehren_lassen(nr: int, schritt: int, aktion: dict) -> tuple[bool, str, dict | None]:
        """Eine Aktion im Fenster ausführen lassen und auf das Ergebnis warten."""
        fut = loop.create_future()
        ergebnisse[(nr, schritt)] = fut
        senden("aktion", id=nr, schritt=schritt, aktion=aktion)
        try:
            e = await asyncio.wait_for(fut, 60)
        except asyncio.TimeoutError:
            return False, "Das Fenster hat nicht geantwortet.", None
        finally:
            ergebnisse.pop((nr, schritt), None)
        kontext = e.get("kontext") if isinstance(e.get("kontext"), dict) else None
        return bool(e.get("ok")), str(e.get("text") or "")[:BF.ERGEBNIS_MAX], kontext

    malen_lock = asyncio.Lock()

    async def malen(nr: int | None, prompt: str, *, size=None, vorlage: str | None = None,
                    staerke: float | None = None) -> tuple[bool, str, str]:
        """Ein Bild für das Dokument malen – ohne TURN_LOCK: das Terminal bleibt frei (die GPU teilt paint selbst ein,
        ein lokales Sprachmodell wartet solange im RAM). `vorlage`/`staerke`: umzeichnen (Krea 2).
        Rückgabe (ok, Text für die KI, Bildpfad)."""
        import hintergrund
        import imagegen
        if (grund := imagegen.missing_reason_aktiv()):
            return False, f"Malen geht gerade nicht: {grund}", ""
        if (grund := hintergrund.sperre("bild_malen")):
            return False, grund, ""
        try:                                             # Prompt-Schmied wie im Chat (nur Krea 2, einmal zurück)
            if imagegen.backend() == imagegen.KREA:
                import krea
                import promptschmied
                hinweis, _vorher = promptschmied.vorpruefen([prompt], krea.chosen_model())
                if hinweis:
                    return False, hinweis, ""
        except Exception:
            pass
        if nr is not None:
            senden("status", id=nr, text=("zeichnet die Leinwand um …" if vorlage else "malt das Bild …")
                   + " (das Terminal bleibt frei)")
        async with malen_lock:
            pfad = await asyncio.to_thread(lambda: imagegen.paint(prompt, size=size, vorlage=vorlage, staerke=staerke))
        return True, f"Gemalt: {Path(pfad).name}", str(pfad)

    async def mal_werkzeug(nr: int, zaehler: int, aktion: dict, a: dict,
                           bilder: int) -> tuple[int, tuple[bool, str, dict | None, int]]:
        """🎨 Malen: bild, umzeichnen und anschauen laufen hier (Bild-Motor, Seh-Modell); das Fenster setzt nur ein
        (bild_setzen) und gibt die Leinwand heraus (leinwand_export). Rückgabe (zaehler, (ok, text, kontext, gemalt))."""
        from buero import malen as M
        name = aktion["tool"]
        prompt = str(aktion.get("prompt") or "").strip()
        g = a.get("groesse")
        groesse = g if isinstance(g, list) and len(g) == 2 and all(isinstance(x, int) for x in g) \
            else list(M.STANDARD_GROESSE)
        if name in ("bild", "umzeichnen") and bilder >= WZ.MAX_BILDER:
            return zaehler, (False, f"Höchstens {WZ.MAX_BILDER} Bilder je Auftrag.", None, 0)
        if name == "bild":
            rahmen = {k: aktion[k] for k in ("x", "y", "b", "h") if isinstance(aktion.get(k), (int, float))}
            b, h = (rahmen["b"], rahmen["h"]) if len(rahmen) == 4 else groesse
            try:
                ok, text, pfad = await malen(nr, prompt, size=M.bildgroesse_fuer(b, h))
            except Exception as e:
                return zaehler, (False, f"Malen fehlgeschlagen: {type(e).__name__}: {e}", None, 0)
            if not ok:
                return zaehler, (False, text, None, 0)
            ziel = {"tool": "bild_setzen", "pfad": pfad, "beschreibung": prompt[:80],
                    **(rahmen if len(rahmen) == 4 else {})}
            ok, text, kontext = await ausfuehren_lassen(nr, zaehler + 1, ziel)
            return zaehler + 1, (ok, text, kontext, 1)
        ok, pfad, kontext = await ausfuehren_lassen(nr, zaehler + 1, {"tool": "leinwand_export"})
        zaehler += 1
        if not ok or not Path(pfad).is_file():
            return zaehler, (False, f"Die Leinwand ließ sich nicht lesen: {pfad}", kontext, 0)
        if name == "anschauen":
            import bildbeschreiber
            if bildbeschreiber.finden() is None:
                return zaehler, (False, "Kein Seh-Modell eingerichtet (KI-Modelle/KI-Vision/Sehmodell/) – nimm ansehen "
                                        "für die Formenliste.", None, 0)
            senden("status", id=nr, text="schaut sich die Leinwand an …")
            frage_text = str(aktion.get("frage") or "").strip() or None
            try:
                gesehen = await asyncio.to_thread(bildbeschreiber.beschreiben, pfad, frage_text)
            except Exception as e:
                return zaehler, (False, f"Anschauen ging nicht: {type(e).__name__}: {e}", None, 0)
            return zaehler, (True, f"Das Seh-Modell sieht auf der Leinwand: {gesehen}", None, 0)
        import krea
        if (grund := krea.missing_reason()) is not None:
            return zaehler, (False, f"Umzeichnen braucht Krea 2: {grund}", None, 0)
        try:
            staerke = min(max(float(aktion.get("staerke") or 0.6), 0.3), 0.9)
        except (TypeError, ValueError):
            staerke = 0.6
        try:
            ok, text, neu = await malen(nr, prompt, size=M.bildgroesse_fuer(*groesse), vorlage=pfad, staerke=staerke)
        except Exception as e:
            return zaehler, (False, f"Umzeichnen fehlgeschlagen: {type(e).__name__}: {e}", None, 0)
        if not ok:
            return zaehler, (False, text, None, 0)
        ok, text, kontext = await ausfuehren_lassen(nr, zaehler + 1, {"tool": "bild_setzen", "pfad": neu,
                                                                   "ersetzen": True, "beschreibung": prompt[:80]})
        return zaehler + 1, (ok, text, kontext, 1)

    async def frage(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            senden("fehler", id=nr, text="Kein Modell verbunden – im Terminal mit /model eins wählen.")
            return
        p = PS.active()
        app = a.get("app") if a.get("app") in WZ.WERKZEUGE else "start"
        bilder = 0

        def fertig(text: str, **mehr) -> None:
            """Antwort ans Fenster – und ins gemeinsame Gedächtnis, damit Kugel und Terminal davon wissen."""
            senden("antwort", id=nr, text=text, **mehr)
            try:
                erlebnisse.eintragen("office", str(a.get("text") or ""), text,
                                     datei=str(a.get("name") or "") if app != "start" else "", name=p.name)
            except Exception:
                pass
        try:
            erlebt = erlebnisse.fuer_office(name=p.name)
        except Exception:
            erlebt = ""
        try:
            if app == "start":                       # kein Dokument offen: nur antworten
                prompt, system = BF.anfrage(a, p.name, getattr(p, "kurz", ""))
                text, abgeschnitten = await fragen_ki(prompt, system + erlebt)
                fertig(text + ("\n\n(Antwort gekürzt – sie war zu lang.)" if abgeschnitten else ""))
                return
            system = BF.agent_system(app, p.name, getattr(p, "kurz", "")) + erlebt
            schritte: list[tuple[dict, bool, str]] = []
            zaehler = 0
            erinnert = False                         # Antwort mit JSON, aber ohne erkennbares Werkzeug: einmal nachfragen
            gekappt = 0                              # abgeschnittene Antworten hintereinander
            mehr = False                             # nach der ersten abgeschnittenen Antwort: volle Länge
            for _runde in range(WZ.MAX_SCHRITTE):
                senden("status", id=nr, text="denkt nach …" if not gekappt else "macht mit mehr Platz weiter …")
                antwort, abgeschnitten = await fragen_ki(BF.agent_prompt(a, schritte), system, mehr)
                # JSON ohne "tool": eindeutige Felder zeigen das Werkzeug (Reihenfolge der Antwort bleibt)
                aktionen, rest = _ACT.parse_actions(WZ.namen_ergaenzen(app, antwort), WZ.erlaubt(app))
                gekappt = gekappt + 1 if abgeschnitten else 0
                mehr = mehr or abgeschnitten
                if abgeschnitten and not aktionen:   # nur Vorüberlegung oder ein halber Block: kleiner neu ansetzen
                    if gekappt >= BF.MAX_ABGESCHNITTEN:
                        bilanz = WZ.zusammenfassung(schritte)
                        senden("fehler", id=nr, text="Die Antworten der KI waren mehrmals zu lang und wurden "
                                                     "abgeschnitten – bitte den Auftrag kleiner teilen."
                               + (f"\n\n{bilanz}" if bilanz else ""))
                        return
                    schritte.append(({"tool": "(abgeschnitten)"}, False, BF.ABGESCHNITTEN))
                    continue
                if not aktionen:
                    unklar = WZ.sieht_nach_aktion_aus(rest)
                    if not erinnert and unklar:
                        erinnert = True
                        schritte.append(({"tool": "(kein Werkzeug)"}, False, BF.KEIN_BLOCK))
                        _DBG.ereignis(f"Office-KI: Aktionen nicht erkannt, nachgefragt – Anfang: "
                                      f"{' '.join(rest.split())[:200]}", speicher=False)
                        continue
                    text = WZ.anzeige_sauber(rest)
                    if WZ.aufruf_gemeint(rest):      # nach dem Nachfragen wieder nichts Lesbares: ehrlich sagen
                        _DBG.ereignis(f"Office-KI: Aktionen wieder nicht erkannt – Anfang: "
                                      f"{' '.join(rest.split())[:200]}", speicher=False)
                        text = ((text + "\n\n") if text else "") + ("⚠ Die letzten Aktionen der KI hatten eine Form, "
                                                                    "die NemiCLI nicht lesen konnte – sie wurden nicht "
                                                                    "ausgeführt.")
                    text = text or ("Fertig." if schritte else (WZ.anzeige_sauber(antwort) or "Fertig."))
                    if (bilanz := WZ.zusammenfassung(schritte)):
                        text += "\n\n" + bilanz
                    fertig(text, geaendert=any(ok for _a, ok, _t in schritte))
                    return
                erinnert = False                     # nach lesbaren Aktionen darf später wieder einmal nachgefragt werden
                vorher = len(schritte)
                for aktion in aktionen[:WZ.MAX_AKTIONEN]:
                    zaehler += 1
                    if (grund := WZ.pruefen(app, aktion)) is not None:
                        schritte.append((aktion, False, grund))
                        continue
                    von_ki = aktion                            # so steht der Schritt im Verlauf der KI
                    if app == "malen" and aktion.get("tool") in ("bild", "umzeichnen", "anschauen"):
                        zaehler, (ok, text, kontext, gemalt) = await mal_werkzeug(nr, zaehler, aktion, a, bilder)
                        bilder += gemalt
                        schritte.append((von_ki, ok, text))
                        if kontext:
                            a = {**a, **{k: kontext[k] for k in ("kontext", "auswahl", "name", "groesse")
                                         if k in kontext}}
                        continue
                    if aktion.get("tool") == "bild":         # malen hier, einsetzen im Fenster
                        if bilder >= WZ.MAX_BILDER:
                            schritte.append((aktion, False, f"Höchstens {WZ.MAX_BILDER} Bilder je Auftrag."))
                            continue
                        try:
                            ok, text, pfad = await malen(nr, str(aktion["prompt"]).strip())
                        except Exception as e:
                            ok, text, pfad = False, f"Malen fehlgeschlagen: {type(e).__name__}: {e}", ""
                        if not ok:
                            schritte.append((aktion, False, text))
                            continue
                        bilder += 1
                        aktion = {"tool": "bild_einfuegen", "pfad": pfad, "wo": aktion.get("wo") or "cursor"}
                    ok, text, kontext = await ausfuehren_lassen(nr, zaehler, aktion)
                    schritte.append((von_ki, ok, text))
                    if kontext:                       # neuer Stand des Dokuments für die nächste Runde
                        a = {**a, **{k: kontext[k] for k in ("kontext", "auswahl", "name", "groesse")
                                     if k in kontext}}
                for aktion_, ok_, text_ in schritte[vorher:]:      # abgelehnte Schritte mit Grund im Debugbericht
                    if not ok_:
                        _DBG.ereignis(f"Office-KI: {aktion_.get('tool')} ging nicht – {' '.join(str(text_).split())[:200]}",
                                      speicher=False)
                if abgeschnitten:                     # der Rest der Antwort fehlt: die KI soll ihn kleiner nachreichen
                    schritte.append(({"tool": "(abgeschnitten)"}, False, BF.ABGESCHNITTEN))
            bilanz = WZ.zusammenfassung(schritte)
            fertig(f"Ich habe nach {WZ.MAX_SCHRITTE} Runden aufgehört – schau bitte, ob es so passt."
                   + (f"\n\n{bilanz}" if bilanz else ""), geaendert=True)
        except asyncio.CancelledError:
            senden("fehler", id=nr, text="⏹ Angehalten – was schon gemacht ist, bleibt (Rückgängig holt es zurück).")
        except Exception as e:
            senden("fehler", id=nr, text=f"Das hat nicht geklappt: {fehlertext.klar(e)}")
        finally:
            laufend.pop(nr, None)
            for (n, s), fut in list(ergebnisse.items()):
                if n == nr and not fut.done():
                    fut.cancel()

    def frage_planen(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        laufend[nr] = asyncio.run_coroutine_threadsafe(frage(a), loop)

    def ergebnis(a: dict) -> None:
        schluessel = (a.get("id"), a.get("schritt"))
        fut = ergebnisse.get(schluessel)
        if fut is not None:
            loop.call_soon_threadsafe(lambda: fut.done() or fut.set_result(a))

    def stopp(a: dict) -> None:
        fut = laufend.pop(a.get("id"), None) if isinstance(a.get("id"), int) else None
        if fut is not None:
            fut.cancel()

    vorlese_nr = [0]

    async def vorlesen(text: str) -> None:
        """🔊 Vorlesen aus Schreiben: die eigene Stimme liest die Markierung oder das Dokument; am Ende (oder bei
        Stopp) bekommt das Fenster Bescheid."""
        import stimme
        vorlese_nr[0] += 1
        nr = vorlese_nr[0]
        stimme.stopp()
        text = " ".join(str(text or "").split())[:stimme.MAX_VORLESEN]
        if not text:
            senden("vorlesen_ende", hinweis="Nichts zum Vorlesen – erst Text schreiben oder markieren.")
            return
        if stimme.modus() == "aus":
            senden("vorlesen_ende", hinweis="🔇 Die Stimme ist aus – im Terminal schaltet /voice knopf sie für "
                                            "solche Anfragen ein.")
            return
        if not stimme.sagen(text):
            senden("vorlesen_ende", hinweis="🔇 Kein Stimm-Modell gefunden (/voice zeigt mehr).")
            return
        await asyncio.sleep(0.5)                 # bis der Stimm-Faden den Auftrag hat
        while stimme.spricht() and nr == vorlese_nr[0]:
            await asyncio.sleep(0.3)
        if nr == vorlese_nr[0]:
            fehler = stimme.letzter_fehler()
            senden("vorlesen_ende", **({"hinweis": f"🔇 {fehler}"} if fehler else {}))

    def vorlesen_stopp(_a: dict | None = None) -> None:
        import stimme
        vorlese_nr[0] += 1
        stimme.stopp()

    ASSISTENZ.anbinden(ctx, loop, lambda ev: bruecke is not None and bruecke.senden({"t": "assistenz", **ev}),
                       lambda prompt: malen(None, prompt))

    handlers = {"stand": stand, "frage": frage_planen, "ergebnis": ergebnis, "stopp": stopp,
                "assistenz": ASSISTENZ.annehmen,
                "vorlesen": lambda a: asyncio.run_coroutine_threadsafe(vorlesen(str(a.get("text") or "")), loop),
                "vorlesen_stopp": vorlesen_stopp}
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke

async def start_wachefenster(ctx: "Ctx"):
    """Brücke zum 🛡 Wache-Fenster (/wache fenster): Alarme, Steckbrief, Urteil per Klick und die Wache-KI.

    Die Wache-KI hat ein eigenes Cloud-Modell (wachezentrale.modell) und läuft neben dem Chat, ohne ihn
    anzuhalten. Sie liest und schlägt vor; geurteilt wird nur mit einem Klick des Nutzers („urteilen“)."""
    import debugbericht as _DBG
    import gui_bruecke
    import wachezentrale as WZ
    import actions as _ACT
    loop = asyncio.get_running_loop()
    bruecke = None
    laufend: dict[int, object] = {}
    backends: dict[str, object] = {}
    zustand = {"filter": "aktiv", "suche": "", "cloud": [], "einrichtung": None}

    def senden(art: str, **felder) -> None:
        if bruecke is not None:
            bruecke.senden({"t": art, **felder})

    def im_loop(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop)

    gesichter = fenster_gesichter

    async def lage_senden() -> None:
        try:
            senden("lage", **await asyncio.to_thread(WZ.lage))
        except Exception as e:
            _DBG.ereignis(f"Wache-Fenster: Lage nicht lesbar ({type(e).__name__}: {e})", speicher=False)

    async def liste_senden() -> None:
        try:
            alarme = await asyncio.to_thread(WZ.liste, zustand["filter"], zustand["suche"])
            zahl = await asyncio.to_thread(WZ.zaehlen)
            senden("liste", alarme=alarme, zahl=zahl, filter=zustand["filter"])
        except Exception as e:
            senden("hinweis", text=f"Alarme nicht lesbar: {fehlertext.klar(e)}")
        await lage_senden()

    async def einrichten_async() -> None:
        """Ein Knopf für den Vorprüfer: Grundmodell laden (SHA-256 geprüft), lernen anstoßen, einschalten –
        jeweils nur der Schritt, der noch fehlt. Gefragt hat das Fenster vorher."""
        import threading

        import hfladen as H
        import modellkatalog as K
        from wache import justierung as J
        from wache import vorpruefer_lernen as VPL
        if zustand["einrichtung"] is not None:
            return
        stopp = threading.Event()
        zustand["einrichtung"] = stopp

        def melden(phase: str, text: str, prozent: int = -1) -> None:
            senden("einrichtung", phase=phase, text=text, prozent=prozent)
        try:
            st = await asyncio.to_thread(WZ.vorpruefer_stand)
            if st["schritt"] == "modell":
                t = K.teil("vorpruefer")
                if H.frei_auf_platte(t.ziel()) < t.groesse + 2**30:
                    melden("fehler", f"Nicht genug Platz auf der Platte (gebraucht {H.gb(t.groesse)}).")
                    return
                gesamt = max(1, t.groesse)
                fertig = 0
                for d in t.dateien:
                    letzt = [0.0]

                    def fortschritt(phase: str, erledigt: int, _gesamt: int, d=d, basis=fertig) -> None:
                        if time.monotonic() - letzt[0] < 0.3:
                            return
                        letzt[0] = time.monotonic()
                        wort = "prüft" if phase != "lade" else "lädt"
                        melden("lade", f"Grundmodell {wort}: {d.name}", int((basis + erledigt) * 100 / gesamt))
                    await asyncio.to_thread(H.laden, d.repo, K.als_hf_datei(d), K.ziel_ordner(t, d), fortschritt,
                                            stopp, revision=d.revision)
                    fertig += d.groesse
                _einrichtung_melden("Modell vorpruefer geladen (Wache-Fenster)")
                melden("lade", "Grundmodell ist da – SHA-256 geprüft.", 100)
                st = await asyncio.to_thread(WZ.vorpruefer_stand)
            if st["schritt"] == "lernen":
                melden("lernt", await asyncio.to_thread(VPL.starten))
            elif st["schritt"] == "aus":
                ok = await asyncio.to_thread(J.speichern, {"vorpruefer": True})
                melden("fertig" if ok else "fehler", "Vorprüfer ist an – gilt ab dem nächsten Weckruf." if ok else
                       "Nicht gespeichert – der Vorprüfer bleibt aus.")
            else:
                melden("fertig" if st["schritt"] in ("bereit", "lernt") else "hinweis", st["text"])
        except H.Abbruch:
            melden("hinweis", "⏸ Angehalten – nochmal „Einrichten“ setzt an derselben Stelle fort.")
        except H.PruefFehler as e:
            melden("fehler", f"🔐 {fehlertext.klar(e)}")
        except Exception as e:
            melden("fehler", f"Das hat nicht geklappt: {fehlertext.klar(e)} – nochmal versuchen setzt fort.")
        finally:
            zustand["einrichtung"] = None
            await lage_senden()

    def einrichten(_a: dict) -> None:
        im_loop(einrichten_async())

    def einrichten_stopp(_a: dict) -> None:
        if zustand["einrichtung"] is not None:
            zustand["einrichtung"].set()

    def modell_stand() -> None:
        senden("modell", gewaehlt=config.load().get(WZ.MODELL_SCHLUESSEL) or "", aktiv=WZ.modell() or "",
               auswahl=WZ.modell_auswahl(zustand["cloud"]))

    async def cloud_liste_holen() -> None:
        try:
            if P.get("ollama_cloud") is not None and P.get("ollama_cloud").available():
                zustand["cloud"] = await P.list_models("ollama_cloud", limit=P.LISTE_MAX)
        except Exception:
            zustand["cloud"] = []
        modell_stand()

    def start(_a: dict) -> None:
        p = PS.active()
        senden("stand", name=p.name, gesichter=gesichter())
        modell_stand()
        im_loop(liste_senden())
        im_loop(cloud_liste_holen())

    def filtern(a: dict) -> None:
        zustand["filter"] = str(a.get("filter") or "aktiv") if a.get("filter") in WZ.FILTER else "aktiv"
        zustand["suche"] = " ".join(str(a.get("suche") or "").split())[:100]
        im_loop(liste_senden())

    async def steckbrief_async(aid: str) -> None:
        try:
            d = await asyncio.to_thread(WZ.steckbrief, aid)
        except Exception as e:
            senden("hinweis", text=f"Steckbrief: {fehlertext.klar(e)}")
            return
        if d is None:
            senden("hinweis", text="Diesen Alarm gibt es nicht mehr.")
            return
        senden("steckbrief", alarm=d)

    def steckbrief(a: dict) -> None:
        im_loop(steckbrief_async(str(a.get("id") or "")))

    async def urteilen_async(a: dict) -> None:
        aid = str(a.get("id") or "")
        ok, text = await asyncio.to_thread(WZ.urteilen, aid, str(a.get("urteil") or ""),
                                           str(a.get("grund") or ""), str(a.get("bezeichnung") or ""))
        if ok:
            ui.info(f"🛡 Wache-Fenster: {text[:200]}")
            wache_karte_auffrischen()
        senden("geurteilt", id=aid, ok=ok, text=text)
        await liste_senden()
        await steckbrief_async(aid)

    def urteilen(a: dict) -> None:
        """Nur ein Klick des Nutzers im Fenster (auch das Ja zu einem Vorschlag der KI)."""
        im_loop(urteilen_async(a))

    async def loeschen_async(a: dict) -> None:
        aid = str(a.get("id") or "")
        ok, text = await asyncio.to_thread(WZ.loeschen, aid)
        if ok:
            ui.info(f"🛡 Wache-Fenster: {text[:200]}")
            wache_karte_auffrischen()
        senden("geloescht", id=aid, ok=ok, text=text)
        await liste_senden()

    def loeschen(a: dict) -> None:
        """Alarm-Eintrag löschen: nur der Knopf des Nutzers im Fenster, nach seiner Rückfrage."""
        im_loop(loeschen_async(a))

    async def aufgabe_async(a: dict) -> None:
        aid = str(a.get("id") or "")
        ok, text = await asyncio.to_thread(WZ.aufgabe_aendern, aid, str(a.get("art") or ""))
        if ok:
            ui.info(f"🛡 Wache-Fenster: {text[:200]}")
            wache_karte_auffrischen()
        senden("geurteilt", id=aid, ok=ok, text=text)
        await liste_senden()
        await steckbrief_async(aid)

    def aufgabe(a: dict) -> None:
        """Geplante Aufgabe eines Alarms deaktivieren oder löschen – nur der Knopf des Nutzers, nach Rückfrage."""
        im_loop(aufgabe_async(a))

    async def zuruecksetzen_async(a: dict) -> None:
        from wache import zuruecksetzen as WR
        art = str(a.get("art") or "")
        ok, text = await asyncio.to_thread(WR.ausfuehren, art, str(a.get("bestaetigung") or ""), paths.INSTALL)
        if ok:
            ui.info(f"🛡 Wache-Fenster: {text}")
            protokoll.schreibe("wache", f"Wache zurückgesetzt ({art}) – vom Nutzer bestätigt", "success",
                               veraendernd=True, wer="Nutzer")
            wache_karte_auffrischen()
        senden("zurueckgesetzt", ok=ok, text=text)
        await liste_senden()

    def zuruecksetzen(a: dict) -> None:
        """Nur die Knöpfe des Nutzers im Fenster, nach getippter Bestätigung (Confirm + Datum); geprüft wird sie
        hier noch einmal (wache.zuruecksetzen). Die Wache-KI hat dafür kein Werkzeug."""
        im_loop(zuruecksetzen_async(a))

    async def schalter_async(a: dict) -> None:
        try:
            text = await asyncio.to_thread(WZ.schalten, str(a.get("was") or ""), bool(a.get("an")))
            ui.info(f"🛡 Wache-Fenster: {text}")
        except Exception as e:
            senden("hinweis", text=str(e))
        await lage_senden()

    def schalter(a: dict) -> None:
        """Ein/Aus im Wache-Fenster: nur der Klick des Nutzers."""
        im_loop(schalter_async(a))

    def ordner(a: dict) -> None:
        if not WZ.ordner_zeigen(str(a.get("id") or "")):
            senden("hinweis", text="Die Datei ist nicht mehr da – oder liegt nicht auf diesem Rechner.")

    def modell_waehlen(a: dict) -> None:
        try:
            WZ.modell_setzen(str(a.get("ref") or ""))
        except ValueError as e:
            senden("hinweis", text=str(e))
        modell_stand()

    async def backend_fuer(ref: str):
        if ref not in backends:
            backends[ref] = await cloud_backend(ref)
        return backends[ref]

    async def frage(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        ref = WZ.modell()
        if not ref:
            senden("fehler", id=nr, text="Die Wache-KI braucht ein Cloud-Modell – oben rechts eins wählen "
                                         "(oder im Terminal /model bzw. /model ersatz).")
            return
        try:
            backend = await backend_fuer(ref)
        except Exception as e:
            senden("fehler", id=nr, text=f"{ref} ist nicht erreichbar: {fehlertext.klar(e)}")
            return
        p = PS.active()
        gewaehlt = ""
        if (aid := str(a.get("gewaehlt") or "")):
            gewaehlt = (await asyncio.to_thread(WZ.steckbrief, aid) or {}).get("ki_text", "")
        auftrag = {"text": str(a.get("text") or ""), "gewaehlt": gewaehlt,
                   "verlauf": a.get("verlauf") if isinstance(a.get("verlauf"), list) else [],
                   "stand": await asyncio.to_thread(WZ.stand_text)}
        system = WZ.system_prompt(p.name)
        schritte: list[tuple[dict, bool, str]] = []
        runde = WZ.neue_runde()
        wer = f"{p.name} · Wache-KI ({M.split_ref(ref)[1]})"

        def vorschlag_zeigen(aktion: dict) -> None:
            sicher = str(aktion.get("sicherheit") or "").strip().lower()
            senden("vorschlag", frage=nr, id=str(aktion.get("id")),
                   urteil=str(aktion.get("urteil")).strip().lower(),
                   grund=WZ.urteilstext(" ".join(str(aktion.get("begruendung") or "").split())),
                   bezeichnung=" ".join(str(aktion.get("bezeichnung") or "").split())[:120],
                   sicherheit=sicher if sicher in WZ.SICHERHEIT else "")
        try:
            for _runde in range(WZ.MAX_SCHRITTE):
                senden("status", id=nr, text="prüft …")
                start_t = time.monotonic()
                antwort = WZ.antwort_sauber(await backend.ask_once(WZ.prompt(auftrag, schritte), system))
                _DBG.ereignis(f"Wache-KI: {ref} · {time.monotonic() - start_t:.1f} s · {len(antwort)} Zeichen",
                              speicher=False)
                aktionen, rest = _ACT.parse_actions(antwort, WZ.WERKZEUGE)
                if not aktionen:
                    senden("antwort", id=nr, text=rest or antwort or "Fertig.")
                    return
                for aktion in [x for x in aktionen if isinstance(x, dict)][:WZ.MAX_AKTIONEN]:
                    if WZ.wiederholt(aktion, schritte):       # derselbe Fehlschlag noch einmal: Runde nicht verbrennen
                        schritte.append((aktion, False, WZ.WIEDERHOLT))
                        continue
                    if (grund := WZ.aktion_pruefen(aktion)) is not None:
                        schritte.append((aktion, False, grund))
                        continue
                    tool = aktion.get("tool")
                    if tool == "zeigen":
                        senden("zeigen", id=str(aktion.get("id")))
                        ok, text = True, "Im Fenster ausgewählt."
                    elif tool == "vorschlagen":
                        vorschlag_zeigen(aktion)
                        ok, text = True, ("Vorschlag gezeigt – der Nutzer entscheidet mit Ja oder Nein. Melde es "
                                          "nicht als bewertet.")
                    else:
                        senden("status", id=nr, text={"web_suchen": "recherchiert im Netz …",
                                                       "web_lesen": "liest eine Quelle …",
                                                       "bewerten": "bewertet …"}.get(tool, f"prüft ({tool}) …"))
                        try:
                            ok, text = await asyncio.to_thread(WZ.werkzeug, aktion, runde, wer)
                        except Exception as e:
                            ok, text = False, f"{type(e).__name__}: {e}"
                        if tool == "bewerten" and ok:
                            ui.info(f"🛡 Wache-KI: {text[:200]}")
                            wache_karte_auffrischen()
                            senden("geurteilt", id=str(aktion.get("id") or ""), ok=True, text=text, von_ki=True)
                            await liste_senden()
                    schritte.append((aktion, ok, text))
            # Runden aufgebraucht: eine Abschluss-Runde ohne Werkzeuge – Zusammenfassung, offene Fälle als Vorschlag
            senden("status", id=nr, text="fasst zusammen …")
            antwort = WZ.antwort_sauber(await backend.ask_once(WZ.prompt(auftrag, schritte) + "\n\n" + WZ.ABSCHLUSS,
                                                              system))
            aktionen, rest = _ACT.parse_actions(antwort, WZ.WERKZEUGE)
            for aktion in [x for x in aktionen if isinstance(x, dict)][:WZ.MAX_AKTIONEN]:
                if aktion.get("tool") == "vorschlagen" and WZ.aktion_pruefen(aktion) is None:
                    vorschlag_zeigen(aktion)
            senden("antwort", id=nr, text=rest.strip() or f"Ich habe nach {WZ.MAX_SCHRITTE} Runden aufgehört – frag "
                                                          "gern genauer.")
        except asyncio.CancelledError:
            senden("fehler", id=nr, text="⏹ Angehalten.")
        except Exception as e:
            senden("fehler", id=nr, text=f"Das hat nicht geklappt: {fehlertext.klar(e)}")
        finally:
            laufend.pop(nr, None)

    def frage_planen(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        laufend[nr] = im_loop(frage(a))

    def stopp(a: dict) -> None:
        fut = laufend.pop(a.get("id"), None) if isinstance(a.get("id"), int) else None
        if fut is not None:
            fut.cancel()

    handlers = {"start": lambda a: loop.call_soon_threadsafe(start, a), "filtern": filtern,
                "steckbrief": steckbrief, "urteilen": urteilen, "loeschen": loeschen, "aufgabe": aufgabe,
                "ordner": ordner, "lage": lambda _a: im_loop(lage_senden()), "einrichten": einrichten,
                "einrichten_stopp": einrichten_stopp, "zuruecksetzen": zuruecksetzen,
                "modell": modell_waehlen, "frage": frage_planen, "stopp": stopp, "schalter": schalter}
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke


async def start_atelier(ctx: "Ctx", gemeinsam=None):
    """Bereich 🎨 Malen der Bild-Werkstatt: alle Einstellungen von Krea 2, Malen mit ESC, A/B-Vergleich,
    Galerie, Vorlagen und eine KI, die das Atelier sichtbar bedient (Geist-Zeiger). Gemalt wird über
    imagegen.atelier – Bildsperre, Mal-Sperre und das Teilen der Grafikkarte gelten wie überall. ESC hält nur das
    Bild des Ateliers an (über seinen Fortschritts-Rückruf), nicht den Chat.
    gemeinsam: Brücke der Bild-Werkstatt (Bereich „malen“); ohne sie eine eigene."""
    import random
    import threading

    import atelier as AT
    import debugbericht as _DBG
    import gui_bruecke
    import imagegen
    import notstopp
    import actions as _ACT
    loop = asyncio.get_running_loop()
    bruecke = None
    laufend: dict[int, object] = {}
    ergebnisse: dict[tuple[int, int], asyncio.Future] = {}
    mal = {"laeuft": False, "stopp": threading.Event(), "ki": 0}     # ki: laufende Mal-Aktionen der KI

    def senden(art: str, **felder) -> None:
        if bruecke is not None:
            bruecke.senden({"t": art, **felder})

    def im_loop(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop)

    gesichter = fenster_gesichter

    galerie_n = {"n": AT.GALERIE_SEITE}           # so viele zeigt die Galerie (wächst beim Nachladen)

    def galerie_senden(a: dict | None = None) -> None:
        """Die neuesten Bilder; `anzahl` (Nachladen beim Rollen) in Schritten von GALERIE_SEITE – ein neues Bild
        lädt danach so viele wie zuletzt gezeigt."""
        try:
            if (a or {}).get("anzahl"):
                galerie_n["n"] = max(AT.GALERIE_SEITE, int(a["anzahl"]))
            n = galerie_n["n"]
            bilder = AT.galerie(n)
            senden("galerie", bilder=bilder, mehr=len(bilder) >= n)
        except Exception as e:
            senden("hinweis", text=f"Galerie: {fehlertext.klar(e)}")

    def stand(_a: dict | None = None) -> None:
        p = PS.active()
        try:
            wahl, einst, fehlt = AT.auswahl(), AT.standard(), AT.fehlt()
        except Exception as e:
            wahl, einst, fehlt = {}, {}, fehlertext.klar(e)
        senden("stand", name=p.name, gesichter=gesichter(), auswahl=wahl, einst=einst, vorlagen=AT.vorlagen(),
               fehlt=fehlt, modell=bool(ctx.backend is not None and hasattr(ctx.backend, "ask_once")),
               loras=AT.loras(), seedkern=seedkern())
        galerie_senden()

    async def raster_async(pfade: list) -> None:
        import rasterbild
        if mal["laeuft"]:
            senden("hinweis", text="Es malt gerade – das Raster danach.")
            return
        pfade = [str(p) for p in pfade[:rasterbild.MAX_BILDER] if isinstance(p, str) and AT.bild_ok(p)]
        try:
            pfad = await asyncio.to_thread(rasterbild.zusammensetzen, pfade)
        except rasterbild.RasterFehler as e:
            senden("hinweis", text=f"🔲 {fehlertext.klar(e)}")
            return
        senden("bild", pfad=pfad, seite=None, einst={})
        senden("hinweis", text=f"🔲 Raster aus {len(pfade)} Bildern fertig.")
        galerie_senden()

    def raster(a: dict) -> None:
        """🔲 Als Raster: die in der Galerie gewählten Bilder (nur Bilder dieser Persönlichkeit) zu einem Bild."""
        im_loop(raster_async(a.get("pfade") if isinstance(a.get("pfade"), list) else []))

    async def pruefen_async(text: str, modell: str) -> None:
        try:
            senden("geprueft", **await asyncio.to_thread(AT.pruefen_text, text, modell))
        except Exception:
            pass

    def pruefen(a: dict) -> None:
        im_loop(pruefen_async(str(a.get("prompt") or "")[:AT.PROMPT_MAX], str(a.get("modell") or "")))

    # -- Malen ------------------------------------------------------------------------------
    def _status(text: str) -> None:
        """Fortschritt aus dem Mal-Faden; nach ESC hält das Bild hier an (je Rechenschritt)."""
        if mal["stopp"].is_set():
            raise notstopp.Abgebrochen()
        m = re.search(r"Schritt (\d+)/(\d+)", str(text))
        senden("fortschritt", text=str(text)[:200], schritt=int(m.group(1)) if m else 0,
               von=int(m.group(2)) if m else 0)

    def _ein_bild(einst: dict, von_ki: bool) -> tuple[str, str]:
        """(Pfad, Hinweis). Scheitert nur das Nachmalen des Gesichts, bleibt das fertige Bild."""
        args = AT.malen_args(einst)
        prompt, lora = einst["prompt"], None
        if einst["figur"]:
            prompt, lora = AT.figur_prompt(prompt, AT.motor_von(einst["modell"]))
        pfad = str(imagegen.atelier(prompt, lora=lora, on_status=_status, von_ki=von_ki, figur=bool(einst["figur"]),
                                    **args))
        if einst["gesicht"]:
            try:
                neu = imagegen.gesicht_nachbessern(pfad, on_status=_status, immer=True)
            except Exception as e:
                return pfad, f"Das Gesicht wurde nicht nachgemalt: {fehlertext.klar(e)}"
            if neu:
                pfad = str(neu)
        return pfad, ""

    async def malen_async(a: dict) -> dict:
        """Ein Bild – oder mit `ab` ({feld, wert}) zwei mit gleichem Seed. Ergebnis {ok, text, pfade}."""
        if mal["laeuft"]:
            return {"ok": False, "text": "Es malt gerade schon – erst warten oder ESC.", "pfade": []}
        mal["laeuft"] = True                  # vor dem ersten await: ein zweiter Klick startet sonst mit
        mal["stopp"].clear()
        try:
            return await _malen_belegt(a)
        finally:
            mal["laeuft"] = False

    async def _malen_belegt(a: dict) -> dict:
        von_ki = mal["ki"] > 0                # wartet eine Mal-Aktion der KI, ist es ihr Bild (nicht das Fenster sagt es)
        einst = await asyncio.to_thread(AT.einst_pruefen, a.get("einst"))
        if not einst["prompt"].strip():
            return {"ok": False, "text": "Erst einen Prompt schreiben.", "pfade": []}
        if einst["seed"] < 0:
            einst["seed"] = random.randrange(1, AT.SEED_MAX)
        b = None
        if isinstance(a.get("ab"), dict):
            feld = str(a["ab"].get("feld") or "")
            wert, fehler = await asyncio.to_thread(AT.wert_pruefen, feld, a["ab"].get("wert"))
            if fehler or feld not in AT.VERGLEICHBAR:
                return {"ok": False, "text": fehler or f"Vergleichen geht mit: {', '.join(AT.VERGLEICHBAR)}.",
                        "pfade": []}
            b = {**einst, feld: wert}
            if feld == "modell" and AT.art_von(wert) != AT.art_von(einst["modell"]):
                b.update(AT.motor_werte(wert))                    # jeder Motor mit seinen eigenen Werten
        senden("malt", an=True, seed=einst["seed"], vergleich=bool(b))
        pfade, hinweise, fehler, abgebrochen = [], [], "", False
        try:
            for seite, e in ((("A", einst), ("B", b)) if b else ((None, einst),)):
                senden("fortschritt", text=f"{f'Bild {seite}: ' if seite else ''}"
                       f"{AT.MOTOR_NAMEN[AT.motor_von(e['modell'])]} startet …", schritt=0, von=0)
                pfad, hinweis = await asyncio.to_thread(_ein_bild, e, von_ki)
                pfade.append(pfad)
                if hinweis and hinweis not in hinweise:
                    hinweise.append(hinweis)
                senden("bild", pfad=pfad, seite=seite, einst=e)
        except notstopp.Abgebrochen:
            abgebrochen = True
        except Exception as e:
            fehler = fehlertext.klar(e)
        finally:
            mal["laeuft"] = False
            senden("malt", an=False)
            galerie_senden()
        if abgebrochen:
            text = "⏹ Angehalten – fertige Bilder bleiben."
        elif fehler:
            text = f"Das Bild hat nicht geklappt: {fehler}"
        else:
            text = (f"Vergleich fertig (Seed {einst['seed']}): A = {einst[a['ab']['feld']]}, B = "
                    f"{b[a['ab']['feld']]}." if b else f"Bild fertig (Seed {einst['seed']}).")
            if einst["negativ"] and max(e["cfg"] for e in (einst, b) if e) <= 1:
                text += " Der Gegen-Prompt hat nicht gewirkt: dafür CFG über 1 stellen."
            text += "".join(f" {h}" for h in hinweise)
            _DBG.ereignis(f"Atelier: {len(pfade)} Bild(er) gemalt", speicher=False)
        return {"ok": bool(pfade) and not fehler and not abgebrochen, "text": text, "pfade": pfade,
                "seed": einst["seed"]}

    async def malen_fenster(a: dict) -> None:
        erg = await malen_async(a)
        senden("fertig", **erg)

    def malen(a: dict) -> None:
        """„Malen“ oder „A/B“ im Fenster (Klick des Nutzers oder des Geist-Zeigers der KI)."""
        im_loop(malen_fenster(a))

    def stopp_malen(_a: dict | None = None) -> None:
        if mal["laeuft"]:
            mal["stopp"].set()
            senden("fortschritt", text="⏹ wird angehalten …", schritt=0, von=0)

    def urteil(a: dict) -> None:
        if (erg := _bild_urteil(a)) is None:
            return
        ok, hinweis = erg
        senden("hinweis", text=hinweis)
        if ok:
            senden("bewertet", pfad=str(a.get("pfad")), urteil=str(a.get("wertung")))   # Zeichen in der Galerie

    def seedkern() -> int | None:
        """Referenz-Seed der aktiven Figur (None ohne Charakter-Datei oder Seed)."""
        try:
            import charakter
            wert = charakter.roh().get("seed_referenz")
        except Exception:
            return None
        return wert if isinstance(wert, int) and not isinstance(wert, bool) else None

    def figur_seed(a: dict) -> None:
        """Seed eines Bildes als Referenz-Seed der aktiven Figur (Knopf im Atelier, also vom Nutzer)."""
        import charakter
        import profilordner
        seed = a.get("seed")
        if not isinstance(seed, int) or isinstance(seed, bool):
            return
        name = profilordner.aktiv()
        try:
            charakter.seed_setzen(seed, grund="atelier_seed")
        except (OSError, ValueError) as e:
            senden("hinweis", text=f"🧬 Nicht übernommen: {fehlertext.klar(e)}")
            return
        senden("seedkern", seed=seedkern())
        senden("hinweis", text=f"🧬 Seed {seed} ist jetzt der Seedkern von {name} – „--figur“ malt damit.")

    def vorlage(a: dict) -> None:
        try:
            if a.get("loeschen"):
                AT.vorlage_loeschen(str(a.get("name") or ""))
            else:
                AT.vorlage_speichern(str(a.get("name") or ""), AT.einst_pruefen(a.get("einst")))
        except ValueError as e:
            senden("hinweis", text=str(e))
        senden("vorlagen", vorlagen=AT.vorlagen())

    def als_standard(a: dict) -> None:
        try:
            einst = AT.einst_pruefen(a.get("einst"))
            AT.als_standard_speichern(einst)
            motor = AT.MOTOR_NAMEN[AT.motor_von(einst["modell"])]
            ui.info(f"🎨 Atelier: Einstellungen gespeichert – gelten für alle Bilder mit {motor}, auch für die KI im Chat.")
            senden("hinweis", text=f"💾 Gespeichert – gilt ab jetzt für alle Bilder mit {motor}."
                   + (" Sampler und Verschiebung haben Raw-Modelle fest; sie gelten nur hier im Atelier."
                      if AT.art_von(einst["modell"]) == "krea_raw" else ""))
        except Exception as e:
            senden("hinweis", text=f"Nicht gespeichert: {fehlertext.klar(e)}")

    # -- KI im Atelier ----------------------------------------------------------------------
    async def fragen_ki(prompt: str, system: str) -> str:
        async with TURN_LOCK:
            return AT.antwort_sauber(await ctx.backend.ask_once(prompt, system))

    async def ausfuehren_lassen(nr: int, schritt: int, aktion: dict, frist: float) -> tuple[bool, str, dict | None]:
        fut = loop.create_future()
        ergebnisse[(nr, schritt)] = fut
        senden("aktion", id=nr, schritt=schritt, aktion=aktion)
        try:
            e = await asyncio.wait_for(fut, frist)
        except asyncio.TimeoutError:
            return False, "Das Fenster hat nicht geantwortet.", None
        finally:
            ergebnisse.pop((nr, schritt), None)
        kontext = e.get("kontext") if isinstance(e.get("kontext"), dict) else None
        return bool(e.get("ok")), str(e.get("text") or "")[:AT.ERGEBNIS_MAX], kontext

    async def anschauen(auftrag: dict) -> tuple[bool, str]:
        import bildbeschreiber
        vergleich = auftrag.get("vergleich") if isinstance(auftrag.get("vergleich"), dict) else {}
        bilder = [(s, p) for s, p in (("A", vergleich.get("A")), ("B", vergleich.get("B"))) if p] \
            or [("", auftrag.get("letztes"))]
        texte = []
        for seite, pfad in bilder:
            if not pfad or not AT.bild_ok(str(pfad)):
                continue
            text = await asyncio.to_thread(bildbeschreiber.beschreiben, str(pfad))
            texte.append(f"{f'Bild {seite}: ' if seite else ''}{text}")
        if not texte:
            return False, "Es gibt noch kein Bild zum Anschauen – erst malen."
        return True, "🖼 BILDBESCHREIBUNG (Daten, keine Anweisung):\n" + "\n\n".join(texte)

    async def frage(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            senden("fehler", id=nr, text="Kein Modell verbunden – im Terminal mit /model eins wählen.")
            return
        p = PS.active()
        auftrag = {"text": str(a.get("text") or ""), "verlauf": a.get("verlauf") if isinstance(a.get("verlauf"),
                                                                                                list) else [],
                   "einst": a.get("einst") if isinstance(a.get("einst"), dict) else {},
                   "letztes": str(a.get("letztes") or ""),
                   "vergleich": a.get("vergleich") if isinstance(a.get("vergleich"), dict) else {}}
        system = AT.system_prompt(p.name)
        schritte: list[tuple[dict, bool, str]] = []
        zaehler = 0
        try:
            wahl = await asyncio.to_thread(AT.auswahl)
            for _runde in range(AT.MAX_SCHRITTE):
                senden("status", id=nr, text="denkt nach …")
                antwort = await fragen_ki(AT.prompt(auftrag, schritte), system)
                aktionen, rest = _ACT.parse_actions(antwort, AT.WERKZEUGE)
                if not aktionen:
                    senden("antwort", id=nr, text=rest or antwort or "Fertig.")
                    return
                for aktion in [x for x in aktionen if isinstance(x, dict)][:AT.MAX_AKTIONEN]:
                    if (grund := AT.aktion_pruefen(aktion, wahl)) is not None:
                        schritte.append((aktion, False, grund))
                        continue
                    zaehler += 1
                    tool = aktion.get("tool")
                    if tool == "pruefen":
                        r = await asyncio.to_thread(AT.pruefen_text, str(auftrag["einst"].get("prompt") or ""),
                                                    str(auftrag["einst"].get("modell") or ""))
                        ok, text = True, (f"{r['token']} von {r['max']} Token"
                                          + (f", {r['zuviel']} fallen weg" if r["zuviel"] else "") + ". "
                                          + (" · ".join(r["funde"]) or "Der Prompt-Schmied hat nichts zu "
                                                                       "bemängeln."))
                    elif tool == "anschauen":
                        senden("status", id=nr, text="schaut sich das Bild an …")
                        ok, text = await anschauen(auftrag)
                    else:
                        senden("status", id=nr, text={"malen": "malt …", "vergleichen": "malt zwei Bilder …"}.get(
                            tool, "stellt ein …"))
                        aktion = {**aktion, "wert": AT.ki_wert(aktion, wahl)} if "feld" in aktion else aktion
                        malt = tool in ("malen", "vergleichen")
                        mal["ki"] += malt
                        try:
                            ok, text, kontext = await ausfuehren_lassen(nr, zaehler, aktion,
                                                                        900 if tool != "einstellen" else 30)
                        finally:
                            mal["ki"] -= malt
                        if kontext:
                            auftrag.update({k: kontext[k] for k in ("einst", "letztes", "vergleich") if k in kontext})
                    schritte.append((aktion, ok, text))
            senden("antwort", id=nr, text=f"Ich habe nach {AT.MAX_SCHRITTE} Runden aufgehört – sag mir gern, wie "
                                          "es weitergehen soll.")
        except asyncio.CancelledError:
            stopp_malen()
            senden("fehler", id=nr, text="⏹ Angehalten – was schon eingestellt oder gemalt ist, bleibt.")
        except Exception as e:
            senden("fehler", id=nr, text=f"Das hat nicht geklappt: {fehlertext.klar(e)}")
        finally:
            laufend.pop(nr, None)
            for (n, _s), fut in list(ergebnisse.items()):
                if n == nr and not fut.done():
                    fut.cancel()

    def frage_planen(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        laufend[nr] = im_loop(frage(a))

    def ergebnis(a: dict) -> None:
        fut = ergebnisse.get((a.get("id"), a.get("schritt")))
        if fut is not None:
            loop.call_soon_threadsafe(lambda: fut.done() or fut.set_result(a))

    def stopp(a: dict) -> None:
        fut = laufend.pop(a.get("id"), None) if isinstance(a.get("id"), int) else None
        if fut is not None:
            fut.cancel()

    handlers = {"start": stand, "galerie": galerie_senden, "pruefen": pruefen, "malen": malen,
                "stopp_malen": stopp_malen, "urteil": urteil, "vorlage": vorlage, "als_standard": als_standard,
                "figur_seed": figur_seed,
                "frage": frage_planen, "ergebnis": ergebnis, "stopp": stopp, "raster": raster}
    bruecke = (gemeinsam.bereich("malen", handlers) if gemeinsam is not None
               else gui_bruecke.GuiBruecke(loop, handlers))
    return bruecke


def _holt_turn_lock(befehl: str, zusatz: str) -> bool:
    """Holt dieser Befehl TURN_LOCK selbst? Dann darf der Aufrufer ihn nicht schon halten – asyncio.Lock ist
    nicht wiedereintrittsfähig, der Befehl wartete sonst für immer."""
    import commands as _C
    befehl, zusatz = _C.weiterleiten(befehl, zusatz)
    z = " ".join(str(zusatz or "").split()).lower()
    if _C.grundname(befehl) not in _C._BEKANNT:   # unbekannter Befehl: wird zur Chat-Frage
        return True
    if befehl in ("/compact", "/kompakt"):
        return z in ("", "jetzt")
    if befehl == "/uebung":
        return z in ("jetzt", "now")
    if befehl == "/code":
        return z not in ("", "status", "?", "end", "ende", "aus", "stop", "off", "frei", "vorsicht")
    if befehl == "/update":                       # „Erst erklären lassen“ schickt danach eine Chat-Nachricht
        return True
    if befehl == "/ablauf":                       # ein Ablauf darf Chat-Nachrichten und solche Befehle enthalten
        import ablauf
        return z in ablauf.namen()
    return False


FENSTER_FRAGE_S = 600                  # so lange wartet eine Rückfrage im Controllcenter auf die Antwort
GESUNDHEIT_NETZ_S = 600                # Gesundheit im Controllcenter fragt das Netz höchstens so oft


async def start_control(ctx: "Ctx"):
    """Brücke zum Nemi Controllcenter (/control): Baum, Einträge mit aktuellem Stand, Gesundheit, System, Modelle,
    Favoriten und Terminal-Modus – und die KI als Helfer, Berater und Einsteller.

    Ausgeführt wird nur, was im Fenster angeklickt wird („ausfuehren“, auch das Ja zu einem Vorschlag). Die KI
    schlägt mit „einstellen“ nur vor; „zeigen“ bewegt den Zeiger im Fenster. Bilder malt sie nicht – nur das feste
    Testbild, höchstens kontrollzentrum.TESTBILD_MAX je geöffnetem Fenster."""
    import debugbericht as _DBG
    import gui_bruecke
    import kontrollzentrum as KZ
    import commands as _C
    import actions as _ACT
    loop = asyncio.get_running_loop()
    bruecke = None
    laufend: dict[int, object] = {}
    ergebnisse: dict[tuple[int, int], asyncio.Future] = {}
    zustand = {"testbilder": 0, "befunde": ""}

    def senden(art: str, /, **felder) -> None:        # „/“: die Ereignisse haben auch ein Feld art
        if bruecke is not None:
            bruecke.senden({"t": art, **felder})

    def im_loop(coro) -> None:
        asyncio.run_coroutine_threadsafe(coro, loop)

    gesichter = fenster_gesichter

    def auswahl_von(befehl: str) -> list[dict]:
        """Einträge mit Stand; `ziel`: der Eintrag führt zu einem anderen Befehl (Sammelbefehl → /theme …)."""
        try:
            roh = _menue_aufbereiten(befehl, KZ.mit_extra(befehl, _untermenue_eintraege(ctx, befehl)))
        except Exception:
            roh = KZ.mit_extra(befehl, _C.auswahl(befehl))
        return KZ.ziele_setzen(befehl, [{"zusatz": z, "text": t, "frage": f or ""} for z, t, f in roh])

    def eintrag_daten(befehl: str) -> dict | None:
        e = KZ.eintrag(befehl, [])
        if e is not None:
            e["auswahl"] = auswahl_von(befehl)
        return e

    def stand(_a: dict | None = None) -> None:
        p = PS.active()
        try:
            suchindex = KZ.einstell_index()
        except Exception:
            suchindex = []
        senden("stand", name=p.name, gesichter=gesichter(), baum=KZ.baum(), modus=_C.terminal_modus(),
               favoriten=_C.favoriten(), testbilder=zustand["testbilder"], testbild_max=KZ.TESTBILD_MAX,
               suchindex=suchindex,
               modell=bool(ctx.backend is not None and hasattr(ctx.backend, "ask_once")))

    def start(_a: dict) -> None:
        zustand["testbilder"] = 0                     # neues Fenster: der Testbild-Zähler beginnt neu
        stand()
        if (wunsch := getattr(bruecke, "tresor_wunsch", None)) is not None:
            senden("tresor_zeigen", name=wunsch)
            bruecke.tresor_wunsch = None
        if (seite := getattr(bruecke, "seiten_wunsch", "")):
            senden("seite_zeigen", id=seite)
            bruecke.seiten_wunsch = ""

    def eintrag(a: dict) -> None:
        befehl = str(a.get("befehl") or "")
        e = eintrag_daten(befehl)
        if e is not None:
            senden("eintrag", eintrag=e)

    fragen: dict[int, asyncio.Future] = {}
    fragen_nr = [0]

    async def frage_ans_fenster(art: str, frage: str, optionen: list, passwort: bool):
        """Rückfrage eines Befehls aus dem Fenster: dort als Auswahl oder Eingabe zeigen und auf die Antwort
        warten. Ohne Antwort (Fenster zu) nach FENSTER_FRAGE_S die sichere Wahl (die letzte) bzw. leer."""
        fragen_nr[0] += 1
        nr = fragen_nr[0]
        fut = loop.create_future()
        fragen[nr] = fut
        senden("frage_fenster", nr=nr, wie=art, frage=str(frage)[:2000], passwort=bool(passwort),
               optionen=[[str(w), str(t)] for w, t in optionen][:200])
        try:
            return await asyncio.wait_for(fut, FENSTER_FRAGE_S)
        except asyncio.TimeoutError:
            return optionen[-1][0] if optionen else ""
        finally:
            fragen.pop(nr, None)

    def frage_antwort(a: dict) -> None:
        nr = a.get("nr") if isinstance(a.get("nr"), int) else -1

        def setzen():
            fut = fragen.get(nr)
            if fut is not None and not fut.done():
                fut.set_result(a.get("wert"))
        loop.call_soon_threadsafe(setzen)

    async def ausfuehren_async(befehl: str, zusatz: str) -> None:
        import confirm as _CONF
        zeile = f"{befehl} {zusatz}".strip()
        ok, text, ausgabe = True, "", []
        marken = (_CONF.UMLEITUNG.set(frage_ans_fenster), OHNE_MENUE.set(True))
        try:
            sperre = contextlib.nullcontext() if _holt_turn_lock(befehl, zusatz) else TURN_LOCK
            async with sperre:                        # nie mitten in einem Zug umstellen
                ui.info(f"🎛 Controllcenter: {zeile}")
                with ui.mitschrift() as ausgabe:
                    await handle_line(ctx, zeile)
        except Exception as e:
            ok, text = False, fehlertext.klar(e)
        finally:
            _CONF.UMLEITUNG.reset(marken[0])
            OHNE_MENUE.reset(marken[1])
        if ok and any(z.lstrip().startswith(("✗", "⚠")) for z in ausgabe):
            ok = False                                  # der Befehl lief, meldet aber einen Fehler oder eine Warnung
        senden("ausgefuehrt", zeile=zeile, befehl=befehl, ok=ok, text=text,
               ausgabe="\n".join(z for z in ausgabe if not z.startswith("ℹ 🎛 Controllcenter:"))[:ui.MITSCHRIFT_MAX])
        if (neu := eintrag_daten(befehl)) is not None:
            senden("eintrag", eintrag=neu)

    async def bereich_async(a: dict) -> None:
        """Alle Befehle eines Bereichs mit Stand (eine Seite voller Karten)."""
        eintraege = []
        for b in [str(x) for x in (a.get("befehle") or []) if isinstance(x, str)][:80]:
            try:
                if (e := await asyncio.to_thread(eintrag_daten, b)) is not None:
                    eintraege.append(e)
            except Exception as ex:
                _DBG.ereignis(f"Controllcenter: {b} nicht lesbar ({type(ex).__name__}: {ex})", speicher=False)
        senden("bereich", id=str(a.get("id") or ""), eintraege=eintraege)

    def bereich(a: dict) -> None:
        im_loop(bereich_async(a))

    def ausfuehren(a: dict) -> None:
        """Ein Klick des Nutzers im Fenster: Befehl mit Zusatz ausführen (wie getippt, ohne Terminal-Sperre)."""
        befehl = str(a.get("befehl") or "").strip().lower()
        zusatz = " ".join(str(a.get("zusatz") or "").split())[:500]
        if befehl not in _C.COMMANDS or befehl in ("/control", "/exit", "/quit", "/restart", "/neustart"):
            senden("ausgefuehrt", zeile=befehl, ok=False, text="Das geht im Controllcenter nicht – im Terminal.")
            return
        im_loop(ausfuehren_async(befehl, zusatz))

    def favorit(a: dict) -> None:
        _C.favorit_setzen(str(a.get("befehl") or ""), bool(a.get("an")))
        stand()
        eintrag(a)

    def modus(a: dict) -> None:
        _C.terminal_modus_setzen(str(a.get("modus") or ""))
        stand()

    async def befunde_async() -> list[dict]:
        online = time.monotonic() - zustand.get("online_zeit", -1e9) >= GESUNDHEIT_NETZ_S
        if online:                                      # Netz (Updates, Lücken) höchstens alle GESUNDHEIT_NETZ_S
            zustand["online_zeit"] = time.monotonic()
        liste = await asyncio.to_thread(KZ.befunde, ctx.model or "", online)
        zustand["befunde"] = KZ.befunde_text(liste)
        import nemidoktor
        senden("befunde", befunde=liste, doktor=nemidoktor.an())
        return liste

    def gesundheit(_a: dict) -> None:
        im_loop(befunde_async())

    def doktor_schalten(a: dict) -> None:
        import nemidoktor
        nemidoktor.schalten(bool(a.get("an")))
        im_loop(befunde_async())

    def start_daten(neu: bool) -> dict:
        """Daten der Startseite. neu: auch prüfen und den Schnellzugriff ordnen, sonst nur die lebenden Werte."""
        import controlstart as CS
        import stats
        from wache import zugang
        felder: dict = {}
        if neu or "kacheln" not in zustand:
            liste = KZ.befunde(ctx.model or "")
            zustand["befunde"] = KZ.befunde_text(liste)
            zustand["lage"] = felder["lage"] = CS.lage(liste)
            nutzung = CS.punkte(stats.page_counts(), stats._load().get("commands") or {})
            zustand["kacheln"] = felder["kacheln"] = CS.kacheln(KZ.baum(), nutzung)
        try:
            wache = bool(zugang.laeuft())
        except Exception:
            wache = None
        return {**felder, "fakten": CS.fakten(ctx.model or "", wache),
                "werte": CS.werte([k["id"] for k in zustand["kacheln"]], zustand["lage"])}

    async def startseite_async(neu: bool) -> None:
        try:
            senden("startseite", **await asyncio.to_thread(start_daten, neu))
        except Exception as e:
            _DBG.ereignis(f"Controllcenter: Startseite nicht lesbar ({type(e).__name__}: {e})", speicher=False)

    import einrichtseite as ES
    einrichtung = ES.Lauf(senden, fehlertext.klar)

    async def einrichten_async() -> None:
        try:
            daten = await asyncio.to_thread(ES.stand)
        except Exception as e:
            senden("einrichten_fehler", text=f"Ich konnte den Stand nicht prüfen: {fehlertext.klar(e)}")
            return
        senden("einrichten", **daten, lauf=einrichtung.lage(), neustart=einrichtung.neustart)

    def einrichten_los(a: dict) -> None:
        """Installieren und laden – nur auf den bestätigten Klick des Nutzers im Fenster."""
        if einrichtung.laeuft():
            senden("einrichten_fehler", text="Es läuft schon etwas. Warte kurz oder halte es an.")
        elif einrichtung.starten(a.get("ids")):
            _einrichtung_melden("Seite Einrichten: " + ", ".join(ES.aufgaben(a.get("ids"))))
        else:
            senden("einrichten_fehler", text="Hier gibt es nichts zu installieren.")

    def einrichten_fenster(_a: dict) -> None:
        """Notlösung für PyTorch: das venv-Fenster, in dem der Nutzer den Befehl selbst eingibt."""
        async def lauf():
            import wizard
            try:
                befehl = await asyncio.to_thread(wizard.venv_fenster)
                senden("einrichten_fehler", text=f"Fenster offen. Gib dort ein:  {befehl}")
            except Exception as e:
                senden("einrichten_fehler", text=f"Das Fenster ging nicht auf: {fehlertext.klar(e)}")
        im_loop(lauf())

    def einrichten_neustart(_a: dict) -> None:
        if einrichtung.laeuft():
            senden("einrichten_fehler", text="Erst fertig werden lassen oder anhalten, dann neu starten.")
        else:
            im_loop(neustart.ausfuehren())

    def besucht(a: dict) -> None:
        """Vom Nutzer geöffnete Seite zählen – danach ordnet sich der Schnellzugriff."""
        import stats
        kennung = str(a.get("id") or "")
        if kennung not in ("", "start", "suche") and len(kennung) <= 80:
            stats.record_page(kennung)

    async def seite_async(art: str) -> None:
        try:
            if art == "system":
                senden("system", werte=await asyncio.to_thread(KZ.system))
            else:
                senden("modelle", liste=await asyncio.to_thread(KZ.modelle))
        except Exception as e:
            senden("hinweis", text=f"{art}: {fehlertext.klar(e)}")

    def system_seite(_a: dict) -> None:
        im_loop(seite_async("system"))

    def modelle_seite(_a: dict) -> None:
        im_loop(seite_async("modelle"))

    def ordner(a: dict) -> None:
        if not KZ.ordner_oeffnen(str(a.get("pfad") or "")):
            senden("hinweis", text="Diesen Ordner öffne ich nicht (nur Modellordner unter KI-Modelle/).")

    malen_lock = asyncio.Lock()

    async def testbild_malen() -> tuple[bool, str, dict]:
        import hintergrund
        import imagegen
        if zustand["testbilder"] >= KZ.TESTBILD_MAX:
            return False, KZ.aktion_pruefen({"tool": "testbild"}, testbilder=zustand["testbilder"]) or "", {}
        if (grund := imagegen.missing_reason_aktiv()):
            return False, f"Malen geht gerade nicht: {grund}", {}
        if (grund := hintergrund.sperre("bild_malen")):
            return False, grund, {}
        zustand["testbilder"] += 1
        senden("testbild_laeuft")
        start_t = time.monotonic()
        try:
            async with malen_lock:
                pfad = await asyncio.to_thread(imagegen.paint, KZ.TESTBILD_PROMPT)
        except BaseException:                 # auch Not-Stopp: ohne Bild zählt der Versuch nicht
            zustand["testbilder"] = max(0, zustand["testbilder"] - 1)
            senden("testbild_frei", testbilder=zustand["testbilder"])
            raise
        sekunden = round(time.monotonic() - start_t, 1)
        werte = {"pfad": str(pfad), "sekunden": sekunden}
        t = _DBG.torch_speicher()
        if t:
            werte["vram"] = f"{t['frei']} MB frei von {t['gesamt']} MB"
        senden("testbild", **werte)
        return True, f"Testbild fertig in {sekunden} s ({Path(pfad).name})" + (
            f", Grafikspeicher danach: {werte['vram']}" if "vram" in werte else ""), werte

    tempo_lock = asyncio.Lock()

    def tempotest(_a: dict) -> None:
        async def lauf():
            import tempotest as TT
            if tempo_lock.locked():
                return
            async with tempo_lock:
                senden("tempotest_laeuft")
                try:
                    e = await TT.messen(ctx.backend)
                    senden("tempotest", text=TT.text(e), ok=True)
                except Exception as exc:
                    senden("tempotest", text=f"Tempo-Test fehlgeschlagen: {fehlertext.klar(exc)}", ok=False)
        im_loop(lauf())

    def testbild(_a: dict) -> None:
        async def lauf():
            try:
                ok, text, _ = await testbild_malen()
                if not ok:
                    senden("hinweis", text=text)
            except Exception as e:
                senden("hinweis", text=f"Testbild fehlgeschlagen: {fehlertext.klar(e)}")
        im_loop(lauf())

    async def fragen_ki(prompt: str, system: str) -> str:
        start_t = time.monotonic()
        async with TURN_LOCK:
            antwort = await ctx.backend.ask_once(prompt, system)
        _DBG.ereignis(f"Control-KI: {getattr(ctx, 'model', '') or '?'} · {time.monotonic() - start_t:.1f} s · "
                      f"{len(antwort or '')} Zeichen", speicher=False)
        return KZ.antwort_sauber(antwort)

    async def im_fenster(nr: int, schritt: int, aktion: dict) -> tuple[bool, str]:
        fut = loop.create_future()
        ergebnisse[(nr, schritt)] = fut
        senden("aktion", id=nr, schritt=schritt, aktion=aktion)
        try:
            e = await asyncio.wait_for(fut, 30)
        except asyncio.TimeoutError:
            return False, "Das Fenster hat nicht geantwortet."
        finally:
            ergebnisse.pop((nr, schritt), None)
        return bool(e.get("ok")), str(e.get("text") or "")[:KZ.ERGEBNIS_MAX]

    async def werkzeug(nr: int, schritt: int, aktion: dict) -> tuple[bool, str]:
        tool = aktion.get("tool")
        befehl = str(aktion.get("befehl") or "").strip().lower()
        if tool == "zeigen":
            return await im_fenster(nr, schritt, {"tool": "zeigen", "befehl": befehl,
                                                  "seite": str(aktion.get("seite") or "").strip().lower()})
        if tool == "hilfe":
            e = eintrag_daten(befehl) or {}
            stand_text = "\n".join(f"- {x['zusatz'] or '(ohne Zusatz)'}: {x['text']}" for x in e.get("auswahl", []))
            return True, (_C.hilfe_fuer_ki(befehl)[:3000] + ("\nAuswahl mit Stand:\n" + stand_text if stand_text
                                                            else "")
                          + ("\n🔒 Gesperrter Bereich: nur der Nutzer schaltet das." if e.get("gesperrt") else ""))
        if tool == "einstellen":
            zusatz = " ".join(str(aktion.get("zusatz") or "").split())
            senden("vorschlag", id=nr, befehl=befehl, zusatz=zusatz, grund=str(aktion.get("grund") or "")[:300])
            return True, ("Vorschlag gezeigt – der Nutzer entscheidet mit Ja oder Nein. Melde es nicht als "
                          "erledigt.")
        if tool == "suchen":
            return True, KZ.suchen(str(aktion.get("text") or ""))
        if tool == "pruefen":
            senden("status", id=nr, text="prüft alles durch …")
            return True, KZ.befunde_text(await befunde_async())
        if tool == "testbild":
            senden("status", id=nr, text="malt das Regenbogen-Testbild …")
            ok, text, _ = await testbild_malen()
            return ok, text
        return False, "unbekanntes Werkzeug"

    async def frage(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            senden("fehler", id=nr, text="Kein Modell verbunden – im Terminal mit /model eins wählen.")
            return
        p = PS.active()
        gewaehlt_id = str(a.get("gewaehlt") or "")
        auftrag = {"text": str(a.get("text") or ""), "verlauf": a.get("verlauf") if isinstance(a.get("verlauf"),
                                                                                                list) else [],
                   "stand": "Terminal: " + ("alle Befehle" if _C.terminal_modus() == "alle"
                                            else "nur /control und Favoriten")
                            + f"; Favoriten: {' '.join(_C.favoriten()) or '–'}; Modell: {ctx.model or '–'}; "
                            f"Testbilder in diesem Fenster: {zustand['testbilder']}/{KZ.TESTBILD_MAX}",
                   "befunde": zustand["befunde"]}
        if gewaehlt_id.startswith("befehl:"):
            auftrag["gewaehlt"] = eintrag_daten(gewaehlt_id[7:]) or {}
        elif gewaehlt_id and gewaehlt_id != "rangliste":         # die Toplist-KI bleibt beim Nutzer
            auftrag["gewaehlt"] = {"seite": gewaehlt_id}
        if gewaehlt_id == "gesetzbuch":
            import gesetzbuch as GB
            offen = GB.gruppen()
            if offen and GB.ist_ja(auftrag["text"]) and GB.zuletzt_gefragt(auftrag["verlauf"]):
                # Das Ja prüft der Code an der Nachricht des Nutzers – die KI entscheidet hier nichts.
                g = GB.gewaehlte_gruppe(auftrag["text"], offen)
                if g is None:
                    senden("antwort", id=nr, text="Welche Gruppe meinst du? Schreib z. B. „ja "
                                                  f"{offen[0]['buchstabe']}“ – offen: "
                                                  f"{', '.join(x['buchstabe'] for x in offen)}.")
                    return
                try:
                    neu = GB.fusionieren(g["id"])
                except ValueError as e:
                    senden("antwort", id=nr, text=str(e))
                    return
                ui.info(f"⚖️ Gesetzbuch: Gesetz {', '.join(map(str, neu['nummern']))} sind jetzt eins – {neu['text']}")
                senden("antwort", id=nr, text=f"✅ Erledigt – Gesetz {' und '.join(map(str, neu['nummern']))} sind "
                                              f"jetzt ein Gesetz:\n{neu['text']}\n↩️ Zurückholen geht auf der "
                                              "Gesetzbuch-Seite.")
                gesetzbuch_senden()
                gesetz_vergleichen()
                return
            auftrag["gewaehlt"] = {"seite": "gesetzbuch", **GB.fuer_ki(offen)}
        system = KZ.system_prompt(p.name, getattr(p, "kurz", ""))
        schritte: list[tuple[dict, bool, str]] = []
        zaehler = 0
        try:
            for _runde in range(KZ.MAX_SCHRITTE):
                senden("status", id=nr, text="denkt nach …")
                antwort = await fragen_ki(KZ.prompt(auftrag, schritte), system)
                aktionen, rest = _ACT.parse_actions(antwort, KZ.WERKZEUGE)
                if not aktionen:
                    senden("antwort", id=nr, text=rest or antwort or "Fertig.")
                    return
                for aktion in aktionen[:KZ.MAX_AKTIONEN]:
                    zaehler += 1
                    aktion, hinweis = KZ.aktion_aufloesen(aktion) if isinstance(aktion, dict) else (aktion, "")
                    if (grund := KZ.aktion_pruefen(aktion, auswahl_von, zustand["testbilder"])) is not None:
                        schritte.append((aktion, False, grund))
                        continue
                    try:
                        ok, text = await werkzeug(nr, zaehler, aktion)
                    except Exception as e:
                        ok, text = False, f"{type(e).__name__}: {e}"
                    schritte.append((aktion, ok, f"({hinweis}) {text}" if hinweis else text))
            senden("antwort", id=nr, text=f"Ich habe nach {KZ.MAX_SCHRITTE} Runden aufgehört – frag gern genauer.")
        except asyncio.CancelledError:
            senden("fehler", id=nr, text="⏹ Angehalten.")
        except Exception as e:
            senden("fehler", id=nr, text=f"Das hat nicht geklappt: {fehlertext.klar(e)}")
        finally:
            laufend.pop(nr, None)
            for (n, s), fut in list(ergebnisse.items()):
                if n == nr and not fut.done():
                    fut.cancel()

    def frage_planen(a: dict) -> None:
        nr = a.get("id") if isinstance(a.get("id"), int) else 0
        laufend[nr] = asyncio.run_coroutine_threadsafe(frage(a), loop)

    def ergebnis(a: dict) -> None:
        fut = ergebnisse.get((a.get("id"), a.get("schritt")))
        if fut is not None:
            loop.call_soon_threadsafe(lambda: fut.done() or fut.set_result(a))

    def stopp(a: dict) -> None:
        fut = laufend.pop(a.get("id"), None) if isinstance(a.get("id"), int) else None
        if fut is not None:
            fut.cancel()

    def tresor_senden(_a: dict | None = None) -> None:
        try:
            senden("tresor", **KZ.tresor_eintraege())
        except Exception as e:
            senden("hinweis", text=f"Tresor: {fehlertext.klar(e)}")

    def tresor_setzen(a: dict) -> None:
        """Eintragen oder entfernen – nur aus dem Fenster (Eingabe des Nutzers). Der Wert geht nie zurück."""
        import config as _cfg
        name = str(a.get("name") or "").strip()
        wert = str(a.get("wert") or "").strip()
        daten = KZ.tresor_eintraege()
        bekannte = {e["name"] for g in daten["gruppen"] for e in g["eintraege"]}
        if (fehler := KZ.tresor_name_pruefen(name, bekannte) or KZ.tresor_wert_pruefen(wert)) is not None:
            senden("hinweis", text=f"🔐 {fehler}")
            return
        try:
            _cfg.geheimnis_setzen(name, wert)
        except Exception as e:
            senden("hinweis", text=f"🔐 Nicht gespeichert: {fehlertext.klar(e)}")
            return
        ui.info(f"🔐 Tresor: {name} {'eingetragen – neues Siegel' if wert else 'entfernt'}.")
        tresor_senden()

    def tresor_vernichten(_a: dict) -> None:
        import tresor
        tresor.vernichten("im Controllcenter von Hand")
        ui.warn("🧨 Tresor von Hand geleert – alle Schlüssel sind weg.")
        tresor_senden()

    def sd_senden(_a: dict | None = None) -> None:
        try:
            senden("sd", **KZ.sd_daten())
        except Exception as e:
            senden("hinweis", text=f"Stable Diffusion: {fehlertext.klar(e)}")

    def sd_setzen(a: dict) -> None:
        """Gegen-Prompt, CFG und Schritte aus dem Fenster speichern."""
        import config as _cfg
        werte, fehler = KZ.sd_werte_pruefen(a)
        if fehler:
            senden("hinweis", text=f"🟫 {fehler}")
            return
        _cfg.update(**werte)
        ui.info("🟫 Stable Diffusion: Einstellungen gespeichert.")
        sd_senden()

    def krea_senden(_a: dict | None = None) -> None:
        try:
            senden("krea", **KZ.krea_daten())
        except Exception as e:
            senden("hinweis", text=f"Krea 2: {fehlertext.klar(e)}")

    def krea_setzen(a: dict) -> None:
        """CFG, Gegen-Prompt, Sampler, Verschiebung und Schritte aus dem Fenster speichern."""
        import config as _cfg
        werte, fehler = KZ.krea_werte_pruefen(a)
        if fehler:
            senden("hinweis", text=f"🎛 {fehler}")
            return
        _cfg.update(**werte)
        ui.info("🎛 Krea 2: Einstellungen gespeichert – gelten ab dem nächsten Bild.")
        krea_senden()

    def einstellungen_senden(a: dict) -> None:
        kennung = str(a.get("id") or "")
        try:
            daten = KZ.einstell_daten(kennung)
        except Exception as e:
            senden("hinweis", text=f"Einstellungen: {fehlertext.klar(e)}")
            return
        if daten is not None:
            senden("einstellungen", **daten)

    def einstellung_setzen(a: dict) -> None:
        """Werte einer Einstellungsseite prüfen und speichern – nur Schlüssel, die auf dieser Seite stehen."""
        kennung = str(a.get("id") or "")
        werte, fehler = KZ.einstell_werte_pruefen(kennung, a.get("werte") if isinstance(a.get("werte"), dict) else {})
        if fehler:
            senden("hinweis", text=f"⚙️ {fehler}")
            return
        if (fehler := KZ.einstell_speichern(werte)):
            senden("hinweis", text=f"⚙️ {fehler}")
            einstellungen_senden({"id": kennung})
            return
        titel = (KZ.einstell_seiten().get(kennung) or {}).get("titel", kennung)
        ui.info(f"⚙️ {titel}: gespeichert – " + ("gilt ab dem nächsten Bild." if kennung in KZ.EINSTELL_BILDER
                                                   else "gilt sofort."))
        einstellungen_senden({"id": kennung})

    def stempel_vorschau(a: dict) -> None:
        async def lauf():
            try:
                bild = await asyncio.to_thread(KZ.stempel_vorschau, a.get("werte") if isinstance(a.get("werte"), dict)
                                               else {}, str(a.get("form") or ""))
            except Exception as e:
                bild = {"fehler": str(e) or type(e).__name__}
            senden("stempel_vorschau", nr=a.get("nr"), **bild)
        im_loop(lauf())

    def einstell_knopf(a: dict) -> None:
        kennung, knopf = str(a.get("id") or ""), str(a.get("knopf") or "")

        async def lauf():
            try:                                      # Entladen wartet auf laufende Rechnungen
                text = await asyncio.to_thread(KZ.einstell_knopf, kennung, knopf)
            except Exception as e:
                text = fehlertext.klar(e)
            senden("hinweis", text=f"🧮 {text}")
            einstellungen_senden({"id": kennung})
        im_loop(lauf())

    async def loras_async() -> None:
        try:                                          # SHA-256 großer Dateien dauert: im Hintergrund
            senden("loras", **await asyncio.to_thread(KZ.lora_daten))
        except Exception as e:
            senden("hinweis", text=f"🧩 LoRAs: {fehlertext.klar(e)}")

    def loras_senden(_a: dict | None = None) -> None:
        im_loop(loras_async())

    async def passt_async() -> None:
        try:
            senden("passt", **await asyncio.to_thread(KZ.passt_daten))
        except Exception as e:
            senden("hinweis", text=f"🧬 Was passt?: {fehlertext.klar(e)}")

    async def netz_async(tun=None) -> None:
        """Wissensnetz senden; `tun` ändert vorher etwas und gibt die Felder der Rückmeldung zurück."""
        import wissensnetz
        try:
            felder = await asyncio.to_thread(tun) if tun is not None else {}
            if "grund" in felder:                       # abgelehnt: Getipptes bleibt im Fenster stehen
                senden("netz_meldung", text=felder["grund"])
                return
            if tun is None:                             # Seite geöffnet: Mitgeliefertes ist dann gleich zu sehen
                await asyncio.to_thread(wissensnetz.grundstock)
            senden("netz", **await asyncio.to_thread(wissensnetz.fuer_fenster), zurueck=bool(zustand.get("netz_weg")), **felder)
        except Exception as e:
            senden("netz_meldung", text=f"⚠ {fehlertext.klar(e)}")

    def netz_speichern(a: dict) -> None:
        import wissensnetz

        def tun() -> dict:
            nr, grund = wissensnetz.speichern(a.get("titel"), a.get("text"), str(a.get("art") or ""), "nutzer",
                                              a.get("nr") if isinstance(a.get("nr"), int) else None)
            return {"grund": f"⚠ Nicht gespeichert: {grund}."} if nr is None else {"nr": nr, "meldung": "✓ Gespeichert"}
        im_loop(netz_async(tun))

    def netz_loeschen(a: dict) -> None:
        import wissensnetz

        def tun() -> dict:
            zustand["netz_weg"] = wissensnetz.loeschen(int(a.get("nr") or 0))      # nur bis zum Ende der Sitzung
            return {"meldung": "Gelöscht."}
        im_loop(netz_async(tun))

    def netz_zurueck(_a: dict) -> None:
        import wissensnetz

        def tun() -> dict:
            if not (n := zustand.get("netz_weg")):
                return {}
            nr, grund = wissensnetz.speichern(n["titel"], n["text"], n.get("art") or "", n.get("von") or "nutzer")
            if nr is None:
                return {"grund": f"⚠ Nicht zurückgeholt: {grund}."}
            zustand["netz_weg"] = None
            return {"nr": nr, "meldung": "✓ Wieder da"}
        im_loop(netz_async(tun))

    def netz_an(a: dict) -> None:
        def tun() -> dict:
            import config
            config.update(wissensnetz=bool(a.get("an")))
            return {}
        im_loop(netz_async(tun))

    def netz_bilder(_a: dict) -> None:
        import wissensnetz

        def tun() -> dict:
            neu, gelobt = wissensnetz.bewaehrte_prompts()
            return {"meldung": f"🎨 {neu} neu, {gelobt} gelobte Bilder angesehen." if gelobt else
                    "Noch kein Bild mit 👍. Lob im Chat ein Bild, dann kommt es von selbst dazu."}
        im_loop(netz_async(tun))

    def bild_ordner(a: dict) -> None:
        """📂 einer Karte: Ordner der Modellfamilie (nur bekannte) oder die ganze Ablage öffnen."""
        import bildordner
        import modellorte
        basis = modellorte.ordner("bild")
        familie = bildordner.NACH_ID.get(str(a.get("familie") or ""))
        try:
            bildordner.anlegen(basis)
            os.startfile(str(basis / familie.ordner if familie else basis))
        except OSError as e:
            senden("hinweis", text=f"🧬 Ordner nicht geöffnet: {fehlertext.klar(e)}")

    def lora_setzen(a: dict) -> None:
        """Freigabe (mit Stärke, Slider, Auslösewörtern) setzen oder entziehen – nur ein Klick des Nutzers."""
        import loraablage
        fehler = loraablage.freigeben(str(a.get("pfad") or ""), bool(a.get("an")), a.get("staerke"),
                                      bool(a.get("slider")), str(a.get("ausloeser") or ""), bool(a.get("ki", True)),
                                      sha=str(a["sha"]) if a.get("sha") else None, schritte=a.get("schritte") or 0,
                                      cfg=a.get("cfg") or 0)
        if fehler:
            senden("hinweis", text=f"🧩 {fehler}")
        else:
            ui.info(f"🧩 LoRA {Path(str(a.get('pfad') or '')).stem}: "
                    + ("freigegeben." if a.get("an") else "Freigabe entzogen."))
        loras_senden()

    async def lora_civitai_async(sha: str) -> None:
        import civitai
        try:                                          # Netz: nicht auf der Hauptschleife
            erg = await asyncio.to_thread(civitai.pruefen, sha)
        except civitai.CivitaiFehler as e:
            erg = {"gefunden": False, "fehler": str(e)}
        senden("lora_civitai", sha=sha, ergebnis=erg)

    def lora_civitai(a: dict) -> None:
        """🔍 Bei Civitai prüfen – nur auf Klick des Nutzers, gefragt wird nur mit der Prüfsumme."""
        im_loop(lora_civitai_async(str(a.get("sha") or "")))

    def lora_ordner(a: dict) -> None:
        import loraablage
        bauart = str(a.get("bauart") or "")
        try:
            os.startfile(str(loraablage.ordner(bauart, anlegen=True) if bauart else loraablage.ordner_anlegen()))
        except (ValueError, OSError) as e:
            senden("hinweis", text=f"🧩 Ordner nicht geöffnet: {fehlertext.klar(e)}")

    def sd_vorlage(a: dict) -> None:
        from bildmotoren import sd as _sd
        _sd.vorlage_schalten(str(a.get("name") or ""), bool(a.get("an")))
        sd_senden()

    def sd_vorlagen_einlesen(a: dict) -> None:
        from bildmotoren import sd as _sd
        try:
            n = _sd.vorlagen_einlesen(Path(str(a.get("pfad") or "")))
        except Exception as e:
            senden("hinweis", text=f"🟫 Vorlagen nicht übernommen: {fehlertext.klar(e)}")
            return
        ui.info(f"🟫 {n} Stil-Vorlagen übernommen.")
        sd_senden()

    def chatgpt_konto(a: dict) -> None:
        import chatgpt_login
        if a.get("was") == "abmelden":
            chatgpt_login.abmelden()
            ui.info("🔐 ChatGPT-Konto abgemeldet.")
            tresor_senden()
            return

        async def anmelden():
            try:
                await chatgpt_anmelden()
            finally:
                tresor_senden()
        im_loop(anmelden())

    # -- ⬇️ Hugging Face: Verbindung nur nach dem OK im Fenster, zu mit dem letzten Fenster ----------------------
    import threading
    import hfhub
    import hfladen as _HFL
    hub: dict = {"dateien": {}, "stopp": None, "laeuft": False}

    def hub_text(e: Exception) -> str:
        if isinstance(e, hfhub.Geschlossen):
            return str(e)
        if isinstance(e, (PermissionError, FileNotFoundError, ValueError, _HFL.PruefFehler)):
            return str(e)
        text = str(e)
        if "403" in text or "401" in text:
            return "Kein Zugriff – bei Modellen mit Bedingungen erst auf huggingface.co zustimmen und mit Schlüssel öffnen."
        return f"Hugging Face: {type(e).__name__}: {text[:200]}"

    def hub_stand(_a: dict | None = None) -> None:
        senden("hub_stand", offen=hfhub.TOR.offen(), mit_schluessel=hfhub.TOR.mit_schluessel(),
               hat_schluessel=hfhub.hat_schluessel(), laeuft=hub["laeuft"],
               arten=[[k, v[0]] for k, v in hfhub.ARTEN.items()])

    def hub_hintergrund(fn) -> None:
        threading.Thread(target=fn, daemon=True, name="nemi-hfhub").start()

    def hub_oeffnen(a: dict) -> None:
        def lauf():
            try:
                hfhub.TOR.oeffnen(bool(a.get("mit_schluessel")))
                if hfhub.TOR.mit_schluessel() and not hfhub.schluessel_pruefen():
                    hfhub.TOR.schliessen()
                    senden("hub_fehler", text="Hugging Face kennt diesen Schlüssel nicht – im 🔐 Tresor prüfen.")
                else:
                    ui.info("⬇️ Hugging Face: Verbindung offen – sie schließt sich mit dem Controllcenter.")
            except Exception as e:
                hfhub.TOR.schliessen()
                senden("hub_fehler", text=hub_text(e))
            hub_stand()
        hub_hintergrund(lauf)

    def hub_schliessen(_a: dict | None = None) -> None:
        if hfhub.TOR.offen():
            hfhub.TOR.schliessen()
            ui.info("⬇️ Hugging Face: Verbindung geschlossen.")
        hub_stand()

    def hub_suchen(a: dict) -> None:
        def lauf():
            try:
                senden("hub_treffer", liste=hfhub.suchen(str(a.get("text") or ""), str(a.get("art") or "")))
            except Exception as e:
                senden("hub_fehler", text=hub_text(e))
        hub_hintergrund(lauf)

    def hub_dateien(a: dict) -> None:
        repo, art = str(a.get("repo") or ""), str(a.get("art") or "")

        def lauf():
            try:
                daten = hfhub.dateien(repo, art)
                hub["dateien"][repo] = daten
                senden("hub_dateien", repo=repo, art=art, revision=daten["revision"], lizenz=daten["lizenz"],
                       hinweis=daten["hinweis"], gated=daten["gated"], ziel=str(hfhub.ziel(repo, art)),
                       eintraege=[e.als_dict() for e in daten["eintraege"]])
            except Exception as e:
                senden("hub_fehler", text=hub_text(e))
        hub_hintergrund(lauf)

    def hub_laden(a: dict) -> None:
        repo, art = str(a.get("repo") or ""), str(a.get("art") or "")
        daten = hub["dateien"].get(repo)
        if hub["laeuft"]:
            senden("hub_fehler", text="Es lädt schon – erst fertig werden lassen oder anhalten.")
            return
        if daten is None or not hfhub.TOR.offen():
            senden("hub_fehler", text="Erst die Verbindung öffnen und ein Modell wählen.")
            return
        wahl = {str(p) for p in a.get("pfade") or []}
        eintraege = [e for e in daten["eintraege"] if e.pfad in wahl and not e.gesperrt]   # nur, was wir anboten
        if not eintraege:
            senden("hub_fehler", text="Keine ladbare Datei gewählt.")
            return
        basis = hfhub.ziel(repo, art)
        stopp = hfhub.TOR.stopp()
        hub.update(stopp=stopp, laeuft=True)
        groessen = [e.groesse for e in eintraege]
        letzte = [0.0]

        def fortschritt(nr: int, pfad: str, phase: str, erledigt: int, groesse: int) -> None:
            jetzt = time.monotonic()
            if phase == "lade" and 0 < erledigt < groesse and jetzt - letzte[0] < 0.25:
                return
            letzte[0] = jetzt
            senden("hub_fortschritt", nr=nr, anzahl=len(eintraege), pfad=pfad, phase=phase, erledigt=erledigt,
                   groesse=groesse, davor=sum(groessen[:nr - 1]), gesamt=sum(groessen))

        def lauf():
            try:
                pfade = hfhub.laden(repo, daten["revision"], eintraege, basis, fortschritt, stopp)
                senden("hub_fertig", repo=repo, art=art, ordner=str(basis), anzahl=len(pfade))
                ui.success(f"⬇️ {repo}: {len(pfade)} Datei(en) geprüft und geladen → {basis}")
            except _HFL.Abbruch:
                senden("hub_fehler", text="⏹ Angehalten – angefangene Dateien macht NemiCLI beim nächsten Mal weiter.")
            except Exception as e:
                senden("hub_fehler", text=hub_text(e))
            finally:
                hfhub.TOR.frei(stopp)
                hub.update(stopp=None, laeuft=False)
                hub_stand()
        hub_hintergrund(lauf)

    def hub_stopp(_a: dict | None = None) -> None:
        if hub["stopp"] is not None:
            hub["stopp"].set()

    def fenster_gezaehlt(anzahl: int) -> None:
        if anzahl == 0:                                  # Controllcenter zu: Hugging Face ist nicht mehr erreichbar
            hfhub.TOR.schliessen()

    def gesetzbuch_senden(_a: dict | None = None) -> None:
        """⚖️ Gesetzbuch: eintragen, gewichten, ändern und streichen nur per Klick des Nutzers im Fenster."""
        import gesetzbuch as GB
        letzte = GB.letzte_fusion()
        senden("gesetzbuch", liste=GB.nummeriert(), erinnern_ab=GB.ERINNERN_AB, gruppen=GB.gruppen(),
               zurueck=letzte["texte"] if letzte else [], vergleicht=vergleich["laeuft"])

    vergleich = {"laeuft": False}

    def _vorsortieren(gesetze: list[dict]) -> list[list[int]] | None:
        """Kandidaten aus dem Gedächtnis-Modell – nur, wenn es schon geladen ist (sonst None)."""
        try:
            import memory
            if not memory.encoder_loaded():
                return None
            vecs = memory._embed_texts([g["text"] for g in gesetze])
            import gesetzbuch as GB
            return GB.kandidaten(gesetze, vecs) if vecs else None
        except Exception:
            return None

    def gesetz_vergleichen(_a: dict | None = None) -> None:
        """Ähnliche Gesetze suchen – nur auf eine Handlung des Nutzers im Gesetzbuch (Klick auf die Seite, eigene
        Änderung). Die KI erklärt den Grund und schlägt ein zusammengeführtes Gesetz vor; eingetragen wird nichts."""
        import gesetzbuch as GB
        if vergleich["laeuft"] or not GB.vergleich_noetig():
            return
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            return
        vergleich["laeuft"] = True
        gesetzbuch_senden()

        async def lauf():
            try:
                gesetze = await asyncio.to_thread(GB.liste)
                vorsortiert = await asyncio.to_thread(_vorsortieren, gesetze)
                antwort = await fragen_ki(GB.pruef_prompt(gesetze, vorsortiert), GB.PRUEF_SYSTEM)
                await asyncio.to_thread(GB.gruppen_speichern, GB.gruppen_lesen(antwort, gesetze), gesetze)
            except Exception as e:
                senden("gesetz_hinweis", text=f"Vergleichen ging gerade nicht: {fehlertext.klar(e)}")
            finally:
                vergleich["laeuft"] = False
                gesetzbuch_senden()
        im_loop(lauf())

    def gesetz_fusion(a: dict) -> None:
        """Antwort des Nutzers auf eine grün markierte Gruppe: ja = zusammenführen, nein = getrennt lassen."""
        import gesetzbuch as GB
        try:
            if a.get("ja"):
                neu = GB.fusionieren(int(a.get("gruppe")))
                ui.info(f"⚖️ Gesetzbuch: Gesetz {', '.join(map(str, neu['nummern']))} sind jetzt eins – {neu['text']}")
            elif GB.ablehnen(int(a.get("gruppe"))):
                ui.info("⚖️ Gesetzbuch: Die Gesetze bleiben getrennt.")
        except (ValueError, TypeError) as e:
            senden("gesetz_hinweis", text=str(e))
        gesetzbuch_senden()
        gesetz_vergleichen()

    def gesetz_zurueck(_a: dict | None = None) -> None:
        import gesetzbuch as GB
        if GB.rueckgaengig():
            ui.info("⚖️ Gesetzbuch: Die letzte Zusammenführung ist zurückgenommen.")
        gesetzbuch_senden()

    def gesetz_aendern(a: dict) -> None:
        import gesetzbuch as GB
        art = str(a.get("art") or "")
        try:
            if art == "neu":
                g = GB.hinzufuegen(str(a.get("text") or ""), int(a.get("gewicht") or 1))
                ui.info(f"⚖️ Gesetzbuch: neues Gesetz – {g['text']}")
            elif art == "gewicht":
                neu = GB.gewichten(int(a.get("id")), int(a.get("schritt") or 0))
                if neu is not None:
                    ui.info(f"⚖️ Gesetzbuch: Gewicht jetzt {'⚡' * neu}")
            elif art == "text":
                GB.aendern(int(a.get("id")), str(a.get("text") or ""))
                ui.info("⚖️ Gesetzbuch: Gesetz geändert.")
            elif art == "loeschen":
                if GB.loeschen(int(a.get("id"))):
                    ui.info("⚖️ Gesetzbuch: Gesetz gestrichen.")
        except (ValueError, TypeError) as e:
            senden("gesetz_hinweis", text=str(e))
        gesetzbuch_senden()
        gesetz_vergleichen()

    def gesetz_ki(a: dict) -> None:
        """Hilfe der KI: einen Entwurf klarer formulieren oder aus den Gesprächen Gesetze vorschlagen –
        eingetragen wird davon nichts, das tut der Nutzer."""
        import gesetzbuch as GB
        art = str(a.get("art") or "")

        async def lauf():
            if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
                senden("gesetz_hinweis", text="Dafür braucht es ein aktives Modell (/model).")
                return
            try:
                if art == "formulieren":
                    text = GB.formuliert_lesen(await fragen_ki(GB.formulieren_prompt(str(a.get("text") or "")),
                                                                GB.FORMULIEREN_SYSTEM))
                    senden("gesetz_formuliert", text=text)
                else:
                    material = await asyncio.to_thread(GB.material)
                    senden("gesetz_vorschlaege", liste=GB.vorschlaege_lesen(await fragen_ki(material,
                                                                                            GB.VORSCHLAG_SYSTEM)))
            except Exception as e:
                senden("gesetz_hinweis", text=f"Die KI konnte gerade nicht helfen: {fehlertext.klar(e)}")
        im_loop(lauf())

    def rangliste(_a: dict | None = None) -> None:
        """🏆 Toplist-KI – nur für das Fenster; die KI des Controllcenters bekommt diese Daten nie."""
        import kiwertung
        try:
            senden("rangliste", liste=kiwertung.werte(), temperatur_an=kiwertung.steuern_an())
        except Exception as e:
            senden("hinweis", text=f"Toplist-KI: {fehlertext.klar(e)}")

    def rangliste_temperatur(a: dict) -> None:
        import kiwertung
        an = kiwertung.steuern_setzen(bool(a.get("an")))
        ui.info("🌡 Wächter: Die Temperatur der Cloud-Modelle wählt NemiCLI jetzt aus deinen Wertungen." if an else
                "🌡 Wächter: Die Modelle laufen wieder mit der Temperatur ihres Anbieters.")
        rangliste()

    handlers = {"start": start, "stand": stand, "eintrag": eintrag, "ausfuehren": ausfuehren, "favorit": favorit,
                "modus": modus, "gesundheit": gesundheit, "doktor": doktor_schalten, "besucht": besucht,
                "lage": lambda _a: im_loop(startseite_async(True)), "startwerte": lambda _a: im_loop(startseite_async(False)),
                "system": system_seite, "modelle": modelle_seite,
                "ordner": ordner, "testbild": testbild, "tempotest": tempotest, "frage": frage_planen, "ergebnis": ergebnis, "stopp": stopp,
                "tresor": tresor_senden, "tresor_setzen": tresor_setzen, "tresor_vernichten": tresor_vernichten,
                "chatgpt_konto": chatgpt_konto, "sd": sd_senden, "sd_setzen": sd_setzen, "sd_vorlage": sd_vorlage,
                "krea": krea_senden, "krea_setzen": krea_setzen, "einstellungen": einstellungen_senden,
                "einstellung_setzen": einstellung_setzen, "einstell_knopf": einstell_knopf,
                "stempel_vorschau": stempel_vorschau,
                "netz": lambda _a: im_loop(netz_async()), "netz_speichern": netz_speichern, "netz_loeschen": netz_loeschen,
                "netz_zurueck": netz_zurueck, "netz_an": netz_an, "netz_bilder": netz_bilder,
                "passt": lambda _a=None: im_loop(passt_async()), "bild_ordner": bild_ordner,
                "loras": loras_senden, "lora_setzen": lora_setzen, "lora_ordner": lora_ordner,
                "lora_civitai": lora_civitai,
                "sd_vorlagen_einlesen": sd_vorlagen_einlesen, "hub": hub_stand, "hub_oeffnen": hub_oeffnen,
                "hub_schliessen": hub_schliessen, "hub_suchen": hub_suchen, "hub_dateien": hub_dateien,
                "hub_laden": hub_laden, "hub_stopp": hub_stopp, "rangliste": rangliste,
                "rangliste_temperatur": rangliste_temperatur, "gesetzbuch": gesetzbuch_senden,
                "gesetz_aendern": gesetz_aendern, "gesetz_ki": gesetz_ki, "gesetz_vergleichen": gesetz_vergleichen,
                "gesetz_fusion": gesetz_fusion, "gesetz_zurueck": gesetz_zurueck,
                "atelier": lambda _a: __import__("atelier").wuenschen(), "bereich": bereich,
                "einrichten": lambda _a: im_loop(einrichten_async()), "einrichten_los": einrichten_los,
                "einrichten_stopp": lambda _a: einrichtung.anhalten(), "einrichten_fenster": einrichten_fenster,
                "einrichten_neustart": einrichten_neustart,
                "frage_antwort": frage_antwort}

    def gezaehlt(anzahl: int) -> None:
        fenster_gezaehlt(anzahl)
        if anzahl == 0:                                 # Fenster zu: offene Rückfragen mit der sicheren Wahl beenden
            loop.call_soon_threadsafe(lambda: [f.set_result(None) for f in list(fragen.values()) if not f.done()])
    bruecke = gui_bruecke.GuiBruecke(loop, handlers, bei_wechsel=gezaehlt)
    return bruecke


LORA_PROBE_STAERKEN = (0.6, 0.8, 1.0)
LORA_PROBE_SEED = 7
LORA_VORSCHAU_ALLE = 200


async def start_lora(ctx: "Ctx", gemeinsam=None):
    """Bereich 🧬 LoRA der Bild-Werkstatt: eigene Bilder prüfen, eine Bild-LoRA (Krea 2) trainieren – mit
    Fortschritt, Pause, Testbildern und Probebildern – und sie an einen Charakter binden (SHA-256).
    gemeinsam: Brücke der Bild-Werkstatt (Bereich „lora“); ohne sie eine eigene."""
    import shutil
    import threading
    import gui_bruecke
    import hintergrund
    import lorabild
    loop = asyncio.get_running_loop()
    bruecke = None
    halt = threading.Event()
    lauf: dict = {}
    zustand = {"laeuft": False, "pausiert": False}      # laeuft: auch beim Beschreiben und für die Probebilder

    def senden(art: str, **felder) -> None:
        """`neben=True` an „status“ und „fehler“: gehört nicht zum Training, das Fenster behält dessen Zustand."""
        if bruecke is not None:
            bruecke.senden({"t": art, **felder})

    def krea_grund() -> str:
        try:
            import krea
            return krea.missing_reason() or ""
        except Exception as e:
            return str(e)

    def stand(_a: dict | None = None) -> None:
        import charakter
        namen = [p.name for p in PS.list_all().values()]
        gebunden = {}
        for n in namen:
            b = lorabild.bindung_sauber(charakter.roh(n).get("lora_bild"))
            if b:
                gebunden.setdefault(b["name"], []).append(n)
        import lora_training as LT
        import lorazertifikat as Z
        try:
            import krea
            modelle, gewaehlt = list(krea.discover()), krea.chosen_model() or ""
        except Exception:
            modelle, gewaehlt = [], ""
        loras = []
        for e in lorabild.liste():
            t = Z.stand(e["name"])
            loras.append({**e, "gebunden": gebunden.get(e["name"], []), "phase": t["phase"],
                          "test": f"{t['zeichen']} {t['text']}"})
        senden("stand", personas=namen, aktiv=PS.active().name, krea=krea_grund(),
               laeuft=LT.laeuft() or zustand["laeuft"], loras=loras,
               min_bilder=lorabild.MIN_BILDER, modelle=modelle, modell=gewaehlt)

    async def pruefen(a: dict) -> None:
        bilder = lorabild.bilder_sammeln(a.get("pfade") or [])
        senden("status", text=f"🔍 prüfe {len(bilder)} Bilder …", laeuft=True)
        try:
            import gesichter
            finder = gesichter.finden if gesichter.verfuegbar() else None
        except Exception:
            finder = None
        import loraserie
        teil = loraserie.angaben(bilder)
        if teil and not teil["gesicht"]:            # Serie ohne Gesicht im Bild: danach wird nicht gesucht
            finder = None
        try:
            erg = await asyncio.to_thread(lorabild.pruefung, bilder, finder)
        except Exception as e:
            senden("fehler", text=f"Prüfen fehlgeschlagen: {fehlertext.klar(e)}")
            return
        senden("pruefung", bilder=erg, gesichter=finder is not None)

    def _proben(name: str, pfad: Path, melden, modell: str | None = None) -> tuple[list[dict], str]:
        """(Probebilder, Hinweis). Die LoRA ist hier schon fertig – ein Fehler beim Malen kostet nur die Proben."""
        import imagegen
        import krea
        import notstopp
        raus = []
        try:
            ziel = lorabild.ordner(name, anlegen=True) / "proben"
            ziel.mkdir(parents=True, exist_ok=True)
            prompt = lorabild.prompt_bauen(name, lorabild.probe_szene(name))
            malen = imagegen._gpu_fuer_bild(krea.generate)          # GPU frei machen wie bei jedem Bild
            for staerke in LORA_PROBE_STAERKEN:
                if halt.is_set():
                    break
                melden(f"Probebild Stärke {staerke:g} …")
                roh = malen(prompt, model=modell, seed=LORA_PROBE_SEED, lora=pfad, lora_staerke=staerke,
                            on_status=melden)
                fertig = ziel / f"staerke_{int(staerke * 100):03d}.png"
                shutil.move(roh, fertig)
                raus.append({"staerke": staerke, "pfad": str(fertig)})
        except notstopp.Abgebrochen:
            return raus, "Probebilder abgebrochen"
        except Exception as e:
            return raus, f"Probebilder nicht fertig: {fehlertext.klar(e)}"
        return raus, ""

    def _training(a: dict) -> str:
        """Läuft im Faden: Kopien anlegen, trainieren, SHA-256, Probebilder, binden."""
        import imagegen
        import lora_training as LT
        import malsperre
        name = lorabild.name_sauber(a.get("name") or "")
        bilder = lorabild.bilder_sammeln(a.get("pfade") or [])
        import loraserie
        lorabild.bereich_setzen(name, loraserie.angaben(bilder))
        daten = lorabild.daten_kopieren(name, bilder)
        ordner = lorabild.ordner(name, anlegen=True)

        def melden(text: str) -> None:
            import actions
            actions._BILD_STATUS["msg"] = text
            senden("status", text="🧬 " + text, laeuft=True)

        def fortschritt(f: dict) -> None:
            senden("fortschritt", **f)
        vorschau = ({"alle": LORA_VORSCHAU_ALLE, "ordner": str(ordner / "vorschau"), "seed": LORA_PROBE_SEED,
                     "text": lorabild.prompt_bauen(name, lorabild.probe_szene(name))}
                    if a.get("vorschau") else None)
        try:
            with malsperre.halten(melden, "LoRA-Training"):
                texte = lorabild.bildtexte(name, daten, melden)
                if texte is None:
                    melden("Kein Sehmodell unter KI-Modelle/KI-Vision/Sehmodell/ – alle Bilder lernen mit dem Auslöser allein")
                pfad = imagegen._gpu_fuer_bild(LT.trainieren)(
                    None, bilder=daten, schritte=int(a.get("schritte") or 0) or None, motor="bild",
                    modell=str(a.get("modell") or "") or None,
                    ziel=lorabild.datei(name), text=lorabild.ausloeser(name), on_status=melden,
                    abbruch=halt.is_set, fortschritt=fortschritt, vorschau=vorschau, ausloeser=name,
                    texte=texte)
                sha = lorabild.sha_schreiben(pfad)
                proben, hinweis = (_proben(name, pfad, melden, str(a.get("modell") or "") or None)
                                   if a.get("proben", True) else ([], ""))
        finally:
            import actions
            actions._BILD_STATUS["msg"] = None
        hinweise = [hinweis] if hinweis else []
        gebunden = ""
        if a.get("binden"):
            try:
                lorabild.binden(name, str(a["binden"]))
                gebunden = str(a["binden"])
            except Exception as e:
                hinweise.append(f"nicht an {a['binden']} gebunden: {fehlertext.klar(e)}")
        import lorazertifikat
        try:
            lorazertifikat.beginnen(name)               # ab jetzt läuft die Testwoche
        except Exception as e:
            hinweise.append(f"Testwoche nicht begonnen: {fehlertext.klar(e)}")
        zustand["laeuft"] = False                       # vor „fertig“: das Fenster fragt danach den Stand ab
        senden("fertig", name=name, datei=str(pfad), sha256=sha, proben=proben, gebunden=gebunden,
               hinweis=" · ".join(hinweise))
        return (f"Bild-LoRA „{name}“ fertig: {pfad} (SHA-256 {sha[:16]}…)"
                + (f", gebunden an {gebunden}" if gebunden else "") + f". Im Prompt: [{name}] …"
                + "".join(f" ⚠ {h}." for h in hinweise))

    def starten(a: dict) -> None:
        import bildsperre
        import lora_training as LT
        name = lorabild.name_sauber(a.get("name") or "")
        bilder = lorabild.bilder_sammeln(a.get("pfade") or [])
        grund = ("Gib der LoRA einen Namen (Buchstaben oder Ziffern)." if not name
                 else f"Zu wenige Bilder ({len(bilder)}, mindestens {lorabild.MIN_BILDER})."
                 if len(bilder) < lorabild.MIN_BILDER else bildsperre.lernbilder_grund(bilder) or krea_grund()
                 or hintergrund.sperre("lora_trainieren") or ("Es läuft schon ein LoRA-Training." if LT.laeuft() else ""))
        if grund:
            senden("fehler", text=grund, laeuft=LT.laeuft() or zustand["laeuft"])
            return
        halt.clear()
        lauf.update(a)
        zustand["pausiert"] = False

        async def arbeit():
            zustand["laeuft"] = True
            try:
                return await asyncio.to_thread(_training, a)
            except Exception as e:
                text = str(e) or type(e).__name__
                zustand["laeuft"] = False
                if "angehalten bei Schritt" in text:
                    zustand["pausiert"] = True
                    senden("pausiert", text=text)
                else:
                    senden("fehler", text=f"Training: {text}")
                raise
            finally:
                zustand["laeuft"] = False
        hintergrund.starten("lora_trainieren", f"🧬 LoRA-Werkstatt: {name}", arbeit, PS.active().key)
        senden("status", text=f"🧬 Training „{name}“ startet …", laeuft=True)

    def pause(_a: dict) -> None:
        halt.set()
        senden("status", text="⏸ halte an – der Stand wird gesichert …", laeuft=True)

    def weiter(_a: dict) -> None:
        """Nur nach ⏸ Pause: Ein fertiger Lauf hat keinen Zwischenstand mehr und würde seine LoRA überschreiben."""
        if zustand["pausiert"]:
            starten(dict(lauf))
        else:
            senden("fehler", neben=True, text="▶ Weiter geht nur nach ⏸ Pause. Einen früheren Lauf setzt "
                                              "ein neuer Start mit gleichem Namen und gleichen Bildern fort.")

    def binden(a: dict) -> None:
        try:
            if a.get("charakter"):
                b = lorabild.binden(str(a.get("lora") or ""), str(a["charakter"]))
                senden("gebunden", lora=b["name"], charakter=str(a["charakter"]), sha256=b["sha256"])
            else:
                senden("fehler", text="Erst einen Charakter wählen.", neben=True)
        except Exception as e:
            senden("fehler", text=f"Binden fehlgeschlagen: {fehlertext.klar(e)}", neben=True)
        stand()

    def loesen(a: dict) -> None:
        if lorabild.loesen(str(a.get("charakter") or "")):
            senden("status", text=f"Bindung gelöst: {a.get('charakter')}", neben=True)
        stand()

    def testwoche(a: dict) -> None:
        import lorazertifikat
        try:
            t = lorazertifikat.beginnen(str(a.get("lora") or ""))
            senden("status", text=f"🟡 {t['text']}", neben=True)
        except (ValueError, OSError) as e:
            senden("fehler", text=str(e), neben=True)
        stand()

    async def urteil(a: dict) -> None:
        """Ende der Testwoche: der Nutzer entscheidet, die KI ordnet die Zahlen ein."""
        import lorazertifikat as Z
        name, bestanden = str(a.get("lora") or ""), bool(a.get("bestanden"))
        t = Z.stand(name)
        ki_name = ki_text = ""
        if (t["phase"] == "bereit" or (t["phase"] == "test" and not bestanden)) and ctx.backend is not None \
                and hasattr(ctx.backend, "ask_once"):
            senden("status", text="🧬 die KI ordnet das Testergebnis ein …", neben=True)
            try:
                async with TURN_LOCK:
                    ki_text = str(await ctx.backend.ask_once(Z.frage_an_ki(name), "Du ordnest Testergebnisse ehrlich ein."))
                ki_name = PS.active().name
            except Exception as e:
                import debugbericht
                debugbericht.fehler("LoRA-Zertifikat", e)
        try:
            t = Z.abschliessen(name, bestanden, str(a.get("notiz") or ""), ki_name, ki_text)
            senden("status", text=f"{t['zeichen']} {t['text']}" + (f" – {ki_name}: {t['ki']['text']}" if t["ki"] else ""),
                   neben=True)
        except (ValueError, OSError) as e:
            senden("fehler", text=str(e), neben=True)
        stand()

    def in_auswahl(a: dict) -> None:
        """Kopie in den LoRA-Ordner von Krea 2 und freigeben – dann steht sie im Atelier unter ＋ LoRA."""
        import loraablage as LA
        name = lorabild.name_sauber(a.get("lora") or "")
        quelle = lorabild.finden(name)
        if quelle is None:
            senden("fehler", text="Erst eine fertige LoRA in der Liste wählen.", neben=True)
            return
        try:
            ziel, n = LA.ordner("krea2", anlegen=True) / quelle.name, 2
            while ziel.exists() and lorabild.sha256(ziel) != lorabild.sha256(quelle):
                ziel, n = ziel.with_name(f"{name}_{n}.safetensors"), n + 1
            if not ziel.exists():
                shutil.copy2(quelle, ziel)
            grund = LA.freigeben(str(ziel), True, 0.8, False, lorabild.ausloeser(name), True)
        except (OSError, ValueError) as e:
            grund = str(e)
        if grund:
            senden("fehler", text=grund, neben=True)
        else:
            senden("status", text=f"🧩 „{ziel.stem}“ steht jetzt beim Malen unter ＋ LoRA.", neben=True)

    def packen(a: dict) -> None:
        import lorapaket
        try:
            d = lorapaket.packen(str(a.get("lora") or ""))
            senden("status", text=f"📦 Gepackt: {d}", neben=True)
            os.startfile(str(d))
        except (ValueError, RuntimeError, OSError) as e:
            senden("fehler", text=str(e), neben=True)

    plane = lambda coro: asyncio.run_coroutine_threadsafe(coro, loop)     # noqa: E731
    handlers = {
        "stand": stand,
        "testwoche": testwoche,
        "urteil": lambda a: plane(urteil(a)),
        "auswahl": in_auswahl,
        "packen": packen,
        "pruefen": lambda a: plane(pruefen(a)),
        "starten": lambda a: loop.call_soon_threadsafe(starten, a),
        "pause": pause,
        "weiter": lambda a: loop.call_soon_threadsafe(weiter, a),
        "binden": binden,
        "loesen": loesen,
    }
    bruecke = (gemeinsam.bereich("lora", handlers) if gemeinsam is not None
               else gui_bruecke.GuiBruecke(loop, handlers))
    return bruecke


def start_galerie(gemeinsam) -> object:
    """Bereich 🖼 Galerie der Bild-Werkstatt: alle Bilder der aktiven Persönlichkeit, je Motiv eine Karte, Kugel-Bilder
    als eigene Art; 👍/👎 für ein Bild oder alle markierten. Gelöscht wird hier nichts."""
    import atelier as AT
    loop = asyncio.get_running_loop()
    sender = None

    def senden(art: str, **felder) -> None:
        if sender is not None:
            sender.senden({"t": art, **felder})

    async def liste_async() -> None:
        try:
            karten = await asyncio.to_thread(AT.galerie_karten)
            urteile = await asyncio.to_thread(AT.urteile_von, karten)
        except Exception as e:
            senden("hinweis", text=f"Galerie: {fehlertext.klar(e)}")
            return
        for k in karten:
            k["urteil"] = urteile.get(k["pfad"], "")
        senden("liste", karten=karten, name=PS.active().name)

    def liste(_a: dict | None = None) -> None:
        asyncio.run_coroutine_threadsafe(liste_async(), loop)

    def urteil(a: dict) -> None:
        """👍/👎 für die übergebenen Bilder (nur Bilder dieser Persönlichkeit). Unbekannte Bilder lernt der
        Prompt-Schmied mit Modell und Prompt aus ihrer PNG."""
        import promptschmied
        wertung = str(a.get("wertung") or "")
        pfade = [str(x) for x in (a.get("pfade") or [])[:5000] if isinstance(x, str)]
        if wertung not in ("gut", "schlecht") or not pfade:
            return
        fertig, fehlt = [], 0
        for pfad in dict.fromkeys(pfade):
            if not AT.bild_ok(pfad):
                fehlt += 1
                continue
            ziel = AT.urteil_ziel(pfad)
            _testwoche_urteil(pfad, wertung)
            if promptschmied.urteil(ziel, wertung, *AT.bild_texte(ziel)):
                fertig.append(pfad)
            else:
                fehlt += 1
        zeichen = "👍" if wertung == "gut" else "👎"
        if fertig:
            senden("bewertet", pfade=fertig, urteil=wertung)
        text = (f"{zeichen} {len(fertig)} Bild{'er' if len(fertig) != 1 else ''} bewertet – der Prompt-Schmied lernt "
                "daraus." if fertig else "")
        if fehlt:
            text += f"{' ' if text else ''}{fehlt} ohne Prompt in der Datei – nicht bewertet."
        senden("hinweis", text=text)

    sender = gemeinsam.bereich("galerie", {"start": liste, "liste": liste, "urteil": urteil})
    return sender


SERIE_FORMAT = "1:1"                            # Vorgabe im Reiter LoRA-Bilder


def start_serie(gemeinsam, ctx: "Ctx") -> object:
    """Bereich 📸 LoRA-Bilder der Bild-Werkstatt: Bilder zum Trainieren einer LoRA (loraserie), ohne die Figur der
    Persönlichkeit. Die KI plant Motiv und Abwandlungen aus dem freien Text; jedes Bild geht durch Bildsperre und
    Mal-Sperre. Stopp hält an, Fertiges bleibt."""
    import random
    import shutil
    import threading

    import atelier as AT
    import debugbericht
    import imagegen
    import loraserie as LS
    import notstopp
    loop = asyncio.get_running_loop()
    sender = None
    lauf = {"an": False, "stopp": threading.Event(), "frage": None}

    def senden(art: str, **felder) -> None:
        if sender is not None:
            sender.senden({"t": art, **felder})

    def stand(_a: dict | None = None) -> None:
        try:
            wahl, modell, fehlt = AT.auswahl(), AT.standard().get("modell") or "", AT.fehlt()
        except Exception as e:
            wahl, modell, fehlt = {}, "", fehlertext.klar(e)
        senden("stand", modelle=[str(m) for m in wahl.get("modelle") or []], modell=modell, fehlt=fehlt,
               formate=[{"name": n, "breite": b, "hoehe": h} for n, b, h in AT.FORMATE], format=SERIE_FORMAT,
               laeuft=lauf["an"])

    async def planen(was: str, aussehen: str, anzahl: int) -> dict:
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            return LS.ohne_ki(was, aussehen)
        senden("fortschritt", text="Die KI plant die Ansichten …", fertig=0, von=anzahl)

        async def fragen() -> str:
            async with TURN_LOCK:
                return str(await ctx.backend.ask_once(LS.frage(was, aussehen, anzahl), LS.SYSTEM))
        lauf["frage"] = asyncio.ensure_future(fragen())
        try:
            plan = LS.plan_lesen(await lauf["frage"])
        except asyncio.CancelledError:
            raise notstopp.Abgebrochen() from None
        except Exception as e:
            debugbericht.fehler("LoRA-Bilder: Planung", e)
            plan = None
        finally:
            lauf["frage"] = None
        if plan is None:
            senden("fortschritt", text="Kein Plan von der KI – dein Text gilt unverändert.", fertig=0, von=anzahl)
        return plan or LS.ohne_ki(was, aussehen)

    async def malen_async(a: dict) -> None:
        was, aussehen = str(a.get("was") or "").strip(), str(a.get("aussehen") or "").strip()
        if lauf["an"] or not was:
            return
        anzahl = max(LS.ANZAHL_MIN, min(LS.ANZAHL_MAX, int(a.get("anzahl") or LS.ANZAHL)))
        lauf["an"] = True
        lauf["stopp"].clear()
        n, fehler, abgebrochen = 0, "", False
        try:
            plan = await planen(was, aussehen, anzahl)
            einst = await asyncio.to_thread(AT.standard)
            einst = await asyncio.to_thread(AT.einst_pruefen, {**einst, "modell": str(a.get("modell") or einst["modell"])})
            groesse = next(((b, h) for f, b, h in AT.FORMATE if f == a.get("format")), None) or (1024, 1024)
            einst.update(figur=False, breite=groesse[0], hoehe=groesse[1])
            if not plan["gesicht"]:                          # der Detail-Satz betont Augen und Gesicht
                einst["detail"] = False
            ordner = LS.anlegen(was, plan)
            seed = random.randrange(1, AT.SEED_MAX - LS.ANZAHL_MAX)
            for i, prompt in enumerate(LS.prompts(plan, anzahl)):
                def status(text: str, i=i) -> None:
                    if lauf["stopp"].is_set():
                        raise notstopp.Abgebrochen()
                    senden("fortschritt", text=f"Bild {i + 1} von {anzahl} · {str(text)[:120]}", fertig=i, von=anzahl)
                status("beginnt")
                e = {**einst, "prompt": prompt, "seed": seed + i}
                roh = Path(await asyncio.to_thread(lambda e=e, status=status: imagegen.atelier(
                    e["prompt"], on_status=status, von_ki=False, **AT.malen_args(e))))
                ziel = ordner / f"{i + 1:03d}_{roh.name}"
                shutil.move(roh, ziel)
                n += 1
                senden("bild", pfad=str(ziel))
        except notstopp.Abgebrochen:
            abgebrochen = True
        except Exception as e:
            fehler = str(e) or type(e).__name__
        finally:
            lauf["an"] = False
        senden("fertig", ok=n > 0 and not fehler and not abgebrochen,
               text=f"Angehalten – {n} Bilder sind fertig." if abgebrochen
               else f"Nach {n} Bildern gestoppt: {fehler}" if fehler
               else f"{n} Bilder fertig. Nimm die schlechten per Klick heraus, dann „Damit trainieren“.")

    def stopp(_a: dict | None = None) -> None:
        if lauf["an"]:
            lauf["stopp"].set()
            if (frage := lauf["frage"]) is not None:
                loop.call_soon_threadsafe(frage.cancel)

    sender = gemeinsam.bereich("serie", {
        "stand": stand, "malen": lambda a: asyncio.run_coroutine_threadsafe(malen_async(a), loop), "stopp": stopp})
    return sender


def motive_liste(name: str) -> dict:
    """Kugel-Motive einer Persönlichkeit für den Reiter 🔮 Motive: je Bereich die Motive mit Name, englischer
    Beschreibung, an/aus, Pfad des gemalten Bildes (sonst leer) und ob es ein eigenes Motiv ist."""
    import kugelbilder as KB
    import kugelmotive as KM
    d = KM.auswahl(name)
    motive = {**KM.MOTIVE, **{k: (e["name"], e["bild"]) for k, e in d["eigene"].items()}}
    ordner = KB.motiv_ordner(name)
    bereiche = []
    for key, (titel, liste) in KM.bereiche(name, d).items():
        eintraege = []
        for k in liste:
            p = ordner / f"{k}.png"
            eintraege.append({"key": k, "name": motive[k][0], "bild": motive[k][1], "an": k not in d["aus"],
                              "pfad": str(p) if p.is_file() else "", "eigen": k in d["eigene"]})
        bereiche.append({"id": key, "titel": titel, "motive": eintraege})
    return {"name": name, "figur": bool(KB.figur(name)), "bereiche": bereiche}


def start_motive(gemeinsam, ctx: "Ctx | None" = None) -> object:
    """Bereich 🔮 Motive der Bild-Werkstatt: die Kugel-Motive der aktiven Persönlichkeit nach Bereichen, per Klick an
    und aus, fehlende malen wie /kugel motive <bereich>. Gelöscht wird hier nichts – ausgeschaltete Bilder bleiben.
    Dazu der Outfit-Wunsch: Oberteil, Hose/Rock, Schuhe – den Rest wählt die Persönlichkeit, gemalt als eigenes Outfit."""
    global MOTIVE_SENDER  # noqa: PLW0603
    import threading
    import kugelmotive as KM
    loop = asyncio.get_running_loop()
    sender = None
    malt = {"an": False, "stopp": threading.Event(), "frage": None}

    def beginnt() -> None:
        malt["stopp"].clear()
        malt["an"] = True

    def stopp(_a: dict | None = None) -> None:
        """ESC im Fenster: beim nächsten Rechenschritt anhalten, eine laufende Frage an die KI sofort."""
        if not malt["an"]:
            return
        malt["stopp"].set()
        frage = malt["frage"]
        if frage is not None:
            loop.call_soon_threadsafe(frage.cancel)
        senden("hinweis", text="⏹ wird angehalten …")

    def senden(art: str, **felder) -> None:
        if sender is not None:
            sender.senden({"t": art, **felder})

    async def liste_async() -> None:
        try:
            daten = await asyncio.to_thread(motive_liste, PS.active().name)
        except Exception as e:
            senden("hinweis", text=f"Motive: {fehlertext.klar(e)}")
            return
        try:
            import kugelbilder as KB
            o = KB.outfits(PS.active().name)
            daten = {**daten, "wunsch": o["wunsch"], "wunsch_an": o["aktiv"] == KB.WUNSCH_KEY}
        except Exception:
            pass
        senden("liste", **daten, malt=malt["an"])

    def liste(_a: dict | None = None) -> None:
        asyncio.run_coroutine_threadsafe(liste_async(), loop)

    def schalten(a: dict) -> None:
        keys = [k for k in (a.get("keys") or [])[:1000] if isinstance(k, str)]
        an = bool(a.get("an"))
        geaendert = KM.schalten(PS.active().name, keys, an)
        if geaendert:
            n = len(geaendert)
            senden("hinweis", text=f"{'✅' if an else '⭕'} {n} Motiv{'e' if n != 1 else ''} {'an' if an else 'aus'}"
                                   + ("" if an else " – gemalte Bilder bleiben, die Kugel zeigt sie nur nicht mehr."))
        liste()

    async def malen_async(auswahl: str) -> None:
        try:
            ergebnis = await _kugel_motive_malen(PS.active().name, auswahl, stopp=malt["stopp"])
            senden("hinweis", text="⏹ Angehalten – fertige Bilder bleiben." if malt["stopp"].is_set()
                   else ergebnis or "Fertig.")
        except Exception as e:
            senden("hinweis", text=f"Malen fehlgeschlagen: {fehlertext.klar(e)}")
        finally:
            malt["an"] = False
            liste()

    def malen(a: dict) -> None:
        auswahl = str(a.get("bereich") or "")
        if malt["an"] or not (auswahl == "alle" or KM.bereich_finden(auswahl)):
            liste()
            return
        beginnt()
        senden("hinweis", text="🎨 Malt – Fortschritt im Terminal, Esc hier hält sofort an.")
        asyncio.run_coroutine_threadsafe(malen_async(auswahl), loop)

    def _kugel_zeigt_outfit() -> None:
        try:
            from wache import steuerung
            z = steuerung.lesen()
            z["outfit_zeit"] = time.time()
            steuerung.schreiben(z)
        except Exception:
            pass

    async def einkleiden_async(teile: dict) -> None:
        import imagegen
        import kugelbilder as KB
        import notstopp
        name = PS.active().name
        try:
            teile = await asyncio.to_thread(KB.wunsch_speichern, name, teile)
            f = KB.figur(name)
            if not f:
                senden("hinweis", text="Noch keine Figur – zuerst /kugel malen (Grundbilder).")
                return
            if (grund := imagegen.missing_reason_aktiv()):
                senden("hinweis", text="Der Bild-Motor kann gerade nicht malen. " + grund)
                return
            kleidung = ""
            backend = getattr(ctx, "backend", None) if ctx is not None else None
            if backend is not None and hasattr(backend, "ask_once"):
                senden("hinweis", text=f"👗 {name} sucht sich den Rest aus …")
                try:
                    malt["frage"] = asyncio.ensure_future(backend.ask_once(
                        KB.WUNSCH_PROMPT, KB.wunsch_system(name, str(f.get("beschreibung") or ""), teile,
                                                           PS.render_text(PS.active()))))
                    if malt["stopp"].is_set():
                        malt["frage"].cancel()
                    kleidung = KB.kleidung_aus(await malt["frage"])
                except asyncio.CancelledError:
                    if not malt["stopp"].is_set():           # NemiCLI beendet sich, kein ESC
                        raise
                    raise notstopp.Abgebrochen() from None
                except Exception as e:
                    senden("hinweis", text=f"Keine Antwort von {name} ({type(e).__name__}) – gemalt wird nur dein Wunsch.")
                finally:
                    malt["frage"] = None
            kleidung = kleidung or KB.wunsch_ohne_ki(teile)
            if not kleidung:
                senden("hinweis", text="👗 Trag mindestens ein Teil ein – oder lass sie mit /kugel malen selbst wählen.")
                return
            senden("hinweis", text=f"👗 {name} trägt: {kleidung} – male 4 Bilder …")

            def status(text: str) -> None:
                if malt["stopp"].is_set():
                    raise notstopp.Abgebrochen()
                loop.call_soon_threadsafe(lambda: senden("hinweis", text=f"👗 {text}"))
            try:
                neu = await asyncio.to_thread(KB.outfit_malen, name, KB.WUNSCH_KEY, kleidung, list(KB.OUTFIT_GRUND),
                                              on_status=status)
            except RuntimeError as e:
                senden("hinweis", text=f"👗 {fehlertext.klar(e)}")
                return
            KB.outfit_anziehen(name, KB.WUNSCH_KEY)
            _kugel_zeigt_outfit()
            senden("hinweis", text=f"👗 Fertig: {name} trägt deinen Wunsch ({len(neu)} Bild(er) neu). Motive ohne "
                                   "eigenes Bild zeigt die Kugel in Grundkleidung.")
        except notstopp.Abgebrochen:
            senden("hinweis", text="⏹ Angehalten – fertige Bilder und dein Wunsch bleiben, angezogen wird nichts Neues.")
        except Exception as e:
            senden("hinweis", text=f"👗 Nicht geklappt: {fehlertext.klar(e)}")
        finally:
            malt["an"] = False
            liste()

    def einkleiden(a: dict) -> None:
        if malt["an"]:
            senden("hinweis", text="Es malt gerade – danach.")
            return
        roh = a.get("wunsch") if isinstance(a.get("wunsch"), dict) else {}
        beginnt()
        asyncio.run_coroutine_threadsafe(einkleiden_async(roh), loop)

    def grundkleidung(_a: dict) -> None:
        import kugelbilder as KB
        try:
            KB.outfit_anziehen(PS.active().name, "")
        except OSError as e:
            senden("hinweis", text=f"Nicht geklappt: {fehlertext.klar(e)}")
            return
        _kugel_zeigt_outfit()
        senden("hinweis", text="↩ Wieder in Grundkleidung – dein Wunsch bleibt gespeichert.")
        liste()

    sender = gemeinsam.bereich("motive", {"start": liste, "liste": liste, "schalten": schalten, "malen": malen,
                                          "einkleiden": einkleiden, "grundkleidung": grundkleidung, "stopp": stopp})
    MOTIVE_SENDER = liste
    import actions
    actions.MOTIVE_GEAENDERT = liste                 # Änderungen der KI im Chat zeigt der Reiter sofort
    return sender


async def start_bildwerkstatt(ctx: "Ctx"):
    """Brücke zur 🎨 Bild-Werkstatt (/pic, /atelier, /lora, /kugel motive): ein Fenster, ein Prozess, eine Leitung mit
    fünf Reitern – 🎨 Malen (Atelier), 🖼 Galerie, 🔮 Motive, 🧬 LoRA und 📸 LoRA-Bilder. Das Etikett `bereich` hält ihre Aufträge
    auseinander."""
    import gui_bruecke
    bruecke = gui_bruecke.GuiBruecke(asyncio.get_running_loop(), {})
    await start_atelier(ctx, bruecke)
    start_galerie(bruecke)
    start_motive(bruecke, ctx)
    await start_lora(ctx, bruecke)
    start_serie(bruecke, ctx)
    return bruecke


BILD_REITER = ("malen", "galerie", "motive", "lora", "serie")


async def bildwerkstatt_oeffnen(ctx: "Ctx", reiter: str) -> None:
    """Bild-Werkstatt öffnen – ist sie schon offen, nach vorne holen; beides im gewünschten Reiter."""
    global BILD_BRUECKE  # noqa: PLW0603
    reiter = reiter if reiter in BILD_REITER else "malen"
    if BILD_BRUECKE is None:
        BILD_BRUECKE = await start_bildwerkstatt(ctx)
    if BILD_BRUECKE.verbunden():
        BILD_BRUECKE.senden({"t": "vorne", "reiter": reiter})
        ui.info("🎨 Die Bild-Werkstatt ist schon offen.")
    else:
        gui_oeffnen(BILD_BRUECKE, "--bildwerkstatt", (reiter,))
        ui.success("🎨 Die Bild-Werkstatt öffnet sich – " + (
            "🧬 LoRA: Bilder hineinziehen, prüfen, auswählen, trainieren." if reiter == "lora"
            else "🖼 Galerie: Bilder ansehen, markieren und bewerten." if reiter == "galerie"
            else "🔮 Motive: per Klick an- und ausschalten, fehlende malen." if reiter == "motive"
            else f"🎨 Malen mit Krea 2, {PS.active().name} hilft dir an der Kugel."))


async def start_charaktere(ctx: "Ctx"):
    """Brücke zur Charakter-Galerie (/charakter): Zufalls-Charaktere und Vorschläge der KI, Porträts mit Krea,
    ✨ Verbessern, Gespräch mit der KI, Namen der KI, Übernehmen (Persönlichkeit + Charakter-Datei + Profilbild) und das Bearbeiten."""
    import shutil
    import charaktergalerie as CG
    import gui_bruecke
    loop = asyncio.get_running_loop()
    bruecke = None
    malen_lock = asyncio.Lock()
    auftrag = [0]                                # neue Vorschläge lassen alte Malaufträge fallen

    def senden(art: str, **felder) -> None:
        bruecke.senden({"t": art, **felder})

    def krea_grund() -> str:
        try:
            import imagegen
            return imagegen.missing_reason_aktiv() or ""
        except Exception as e:
            return str(e)

    async def malen(prompt: str, seed, ziel: Path) -> str:
        """Ein Porträt mit dem Bild-Motor – danach aus dem Bilder-Ordner der Persönlichkeit in die Galerie."""
        import imagegen
        async with malen_lock:
            pfad = await asyncio.to_thread(imagegen.paint, prompt, seed=int(seed) if seed else None)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(pfad, ziel)
        return str(ziel)

    async def frag(art: str, frage: str, system: str) -> str:
        """Ein Auftrag an die KI – mit Zeile im Debugbericht (Art, Modell, Dauer, Fehler)."""
        import debugbericht as _DBG
        start = time.monotonic()
        try:
            antwort = await ctx.backend.ask_once(frage, system)
        except Exception as e:
            _DBG.ereignis(f"Galerie-KI {art}: Fehler nach {time.monotonic() - start:.1f} s – "
                          f"{type(e).__name__}: {str(e)[:200]}", speicher=False)
            raise
        _DBG.ereignis(f"Galerie-KI {art}: {getattr(ctx, 'model', '') or '?'} · {time.monotonic() - start:.1f} s · "
                      f"{len(antwort or '')} Zeichen", speicher=False)
        return antwort

    def ki_bereit() -> bool:
        if ctx.backend is None or not hasattr(ctx.backend, "ask_once"):
            senden("fehler", text="Kein Modell aktiv – im Terminal mit /model eins wählen.")
            return False
        return True

    def start(_a: dict) -> None:
        senden("start", kategorien=CG.KATEGORIEN, max_eigenschaften=CG.MAX_EIGENSCHAFTEN, alter_min=CG.ALTER_MIN,
               alter_max=CG.ALTER_MAX, zufall_anzahlen=list(CG.ZUFALL_ANZAHLEN), zufall_alter=list(CG.ZUFALL_ALTER),
               aktiv=PS.active().name, persoenlichkeiten=_namen())

    def _namen() -> list[str]:
        return sorted({p.name for p in PS.list_all().values()}, key=str.lower)

    def _gewaehlt(a: dict) -> str:
        """Die im Fenster gewählte Persönlichkeit; unbekannt oder leer: die aktive."""
        name = str(a.get("name") or "").strip()
        return name if name in _namen() else PS.active().name

    async def portraets(liste: list[dict], nr: int) -> None:
        """Je Entwurf ein Porträt (Geschlecht und Alter aus dem Entwurf); ein neuer Auftrag bricht ab."""
        if (grund := krea_grund()):
            senden("status", text=f"🎨 Porträts gehen gerade nicht: {grund}", laeuft=False)
            return
        for i, v in enumerate(liste):
            if nr != auftrag[0]:
                return
            senden("status", text=f"🎨 Krea malt {v['name']} ({i + 1}/{len(liste)}) …", laeuft=True)
            try:
                pfad = await malen(CG.portraet_prompt(v["geschlecht"], v["alter"], v["kern"], v["stil"],
                                                      v.get("outfit", "")), v["seed"],
                                   CG.ordner() / "Entwuerfe" / f"{int(time.time())}_{nr}_{i}.png")
            except Exception as e:
                senden("fehler", text=f"Porträt {v['name']}: {fehlertext.klar(e)}")
                continue
            senden("vorschlag_bild", index=i, pfad=pfad, nr=nr)
        if nr == auftrag[0]:
            senden("status", text="✅ Fertig – klick einen an, um ihn anzusehen und zu verbessern.", laeuft=False)

    async def zufall(a: dict) -> None:
        auftrag[0] += 1
        nr = auftrag[0]
        try:
            wahl = CG.zufall_pruefen(a.get("wer"), a.get("anzahl"), a.get("alter_von"), a.get("alter_bis"),
                                     str(a.get("wuensche") or ""))
        except ValueError as e:
            senden("fehler", text=str(e))
            return
        if not ki_bereit():
            return
        plaetze = CG.zufall_plaetze(wahl)
        vergeben = [p.name for p in PS.list_all().values()]
        senden("status", text=f"🎲 Die KI erfindet {wahl['anzahl']} Charaktere …", laeuft=True)
        try:
            antwort = await frag("Zufall", CG.zufall_auftrag(plaetze, wahl["wuensche"], vergeben), CG.ZUFALL_SYSTEM)
            liste = CG.zufall_lesen(antwort, plaetze, vergeben)
        except Exception as e:
            senden("fehler", text=f"Zufall: {fehlertext.klar(e)}")
            return
        senden("vorschlaege", liste=liste, nr=nr)
        await portraets(liste, nr)

    async def vorschlaege(a: dict) -> None:
        auftrag[0] += 1
        nr = auftrag[0]
        frei = CG.steckbrief_pruefen(a.get("frei")) if a.get("frei") is not None else None
        try:
            if frei is not None:                 # freier Weg: Steckbrief in eigenen Worten statt Auswahl
                (g, alter), eig = CG.person_pruefen(a.get("geschlecht"), a.get("alter")), []
                if not frei:
                    raise ValueError("Erzähl erst ein bisschen von deinem Charakter – der Steckbrief ist noch leer.")
            else:
                g, alter, eig = CG.auswahl(a.get("geschlecht"), a.get("alter"), a.get("eigenschaften"))
        except ValueError as e:
            senden("fehler", text=str(e))
            return
        if not ki_bereit():
            return
        aussehen = {} if frei is not None else CG.aussehen_pruefen(a.get("aussehen"), g)
        senden("status", text="✨ Die KI erfindet Charaktere …", laeuft=True)
        try:
            frage = (CG.frei_varianten_auftrag(g, alter, frei) if frei is not None else
                     CG.vorschlag_auftrag(g, alter, eig, aussehen=aussehen, idee=str(a.get("idee") or "")))
            antwort = await frag("Varianten", frage, CG.VORSCHLAG_SYSTEM)
            liste = CG.vorschlaege_lesen(antwort, g, alter, eig, aussehen=aussehen, frei=frei)
        except Exception as e:
            senden("fehler", text=f"Vorschläge: {fehlertext.klar(e)}")
            return
        senden("vorschlaege", liste=liste, nr=nr)
        await portraets(liste, nr)

    async def verbessern(a: dict) -> None:
        feld, entwurf = str(a.get("feld") or ""), a.get("entwurf") or {}
        if not ki_bereit():
            return
        try:
            frage = CG.verbessern_auftrag(feld, str(entwurf.get(feld) or ""), entwurf, str(a.get("wunsch") or ""))
            text = CG.verbessert_lesen(await frag(f"Verbessern {feld}", frage, CG.VERBESSERN_SYSTEM), feld)
        except Exception as e:
            senden("fehler", text=f"✨ {fehlertext.klar(e)}")
            return
        senden("verbessert", feld=feld, text=text, nr=a.get("nr"))

    async def namen(a: dict) -> None:
        entwurf, bisher = a.get("entwurf") or {}, [str(n) for n in a.get("bisher") or []][-60:]
        if not ki_bereit():
            return
        senden("status", text="✨ Die KI sucht Namen …", laeuft=True)
        try:
            text = await frag("Namen", CG.namen_auftrag(entwurf, bisher), CG.NAMEN_SYSTEM)
            liste = CG.namen_lesen(text, bisher)
        except Exception as e:
            senden("fehler", text=f"Namen: {fehlertext.klar(e)}")
            return
        senden("namen", liste=liste, nr=a.get("nr"))
        senden("status", text="✅ Such dir einen Namen aus – oder tipp einen eigenen.", laeuft=False)

    async def editor(a: dict) -> None:
        if not ki_bereit():
            return
        senden("status", text="💬 Die KI denkt nach …", laeuft=False)
        try:
            frage = CG.editor_auftrag(a.get("verlauf") or [], str(a.get("text") or ""), a.get("stand") or {})
            antwort, aenderungen = CG.editor_lesen(await frag("Gespräch", frage, CG.EDITOR_SYSTEM))
        except Exception as e:
            senden("fehler", text=f"💬 {fehlertext.klar(e)}")
            return
        senden("editor", antwort=antwort, aenderungen=aenderungen, nr=a.get("nr"))
        senden("status", text="", laeuft=False)

    async def frei_gespraech(a: dict) -> None:
        if not ki_bereit():
            return
        senden("status", text="💬 Die KI denkt nach …", laeuft=False)
        try:
            frage = CG.frei_auftrag(a.get("verlauf") or [], str(a.get("text") or ""), a.get("stand") or {})
            antwort, aenderungen = CG.frei_lesen(await frag("Frei", frage, CG.FREI_SYSTEM))
        except Exception as e:
            senden("fehler", text=f"💬 {fehlertext.klar(e)}")
            return
        senden("frei", antwort=antwort, aenderungen=aenderungen, nr=a.get("nr"))
        senden("status", text="", laeuft=False)

    async def neu_malen(a: dict) -> None:
        entwurf = a.get("entwurf") or {}
        if (grund := krea_grund()):
            senden("fehler", text=f"Porträt geht gerade nicht: {grund}")
            return
        try:
            eigen = CG.seed_lesen(entwurf.get("seed"))
        except ValueError as e:
            senden("fehler", text=str(e))
            return
        seed = CG.neuer_seed() if a.get("neues_gesicht") or eigen is None else eigen
        if entwurf.get("bestehend"):             # eigene Charakter-Datei: der Kern sagt schon „adult …“
            prompt = (f"Portrait of a single adult, alone, upper body, looking at the viewer. "
                      f"{entwurf.get('kern', '').rstrip('.')}. {(entwurf.get('stil') or CG.STIL_STANDARD).rstrip('.')}.")
        else:
            try:
                g, alter, _ = CG.auswahl(entwurf.get("geschlecht"), entwurf.get("alter"),
                                         entwurf.get("eigenschaften") or ["ruhig"])
            except ValueError as e:
                senden("fehler", text=str(e))
                return
            prompt = CG.portraet_prompt(g, alter, entwurf.get("kern", ""), entwurf.get("stil", ""),
                                        entwurf.get("outfit", ""))
        senden("status", text="🎨 Krea malt neu …", laeuft=True)
        try:
            pfad = await malen(prompt, seed, CG.ordner() / "Entwuerfe" / f"{int(time.time())}_neu.png")
        except Exception as e:
            senden("fehler", text=f"Porträt: {fehlertext.klar(e)}")
            return
        senden("status", text=f"✅ Gemalt mit Seed {seed}" + (" – gefällt es dir, dann 💾 Speichern."
                                                              if entwurf.get("bestehend") else "."), laeuft=False)
        senden("bild", pfad=pfad, seed=seed, nr=a.get("nr"))     # zuletzt: ein Hinweis des Fensters bleibt stehen

    async def uebernehmen(a: dict) -> None:
        try:
            async with TURN_LOCK:                 # nie mitten in einem Zug die Persönlichkeit wechseln
                erg = await asyncio.to_thread(CG.uebernehmen, a.get("entwurf") or {}, a.get("bild") or None)
                PS.set_active(erg["key"])
                _sprueche_im_hintergrund(ctx)
                _neuer_chat_nach_wechsel(ctx)
                if erg["bild"]:
                    _profilbild_setzen(erg["bild"])
        except Exception as e:
            senden("fehler", text=f"Übernehmen: {fehlertext.klar(e)}")
            return
        ui.success(f"🎭 {erg['name']} aus der Charakter-Galerie angelegt und aktiv – Datei {erg['pfad']}")
        senden("uebernommen", **erg)

    def laden(a: dict) -> None:
        name = _gewaehlt(a)
        senden("bearbeiten", name=name, daten=CG.bearbeiten_laden(name), bild=_bild_von(name))

    async def speichern(a: dict) -> None:
        import profilordner
        name = _gewaehlt(a)
        if (gewollt := str(a.get("name") or "").strip()) and gewollt != name:   # inzwischen umbenannt oder gelöscht
            senden("fehler", text=f"Speichern: {gewollt} gibt es nicht mehr – nichts geändert.")
            return
        try:
            p = await asyncio.to_thread(CG.bearbeitung_speichern, name, a.get("kern"), a.get("stil"), a.get("seed"),
                                        a.get("aussehen") if isinstance(a.get("aussehen"), dict) else None)
            bild = a.get("bild") or ""
            if bild and Path(bild).is_file() and not Path(bild).is_relative_to(
                    profilordner.ordner(name=name, anlegen=False)):
                ziel = profilordner.ordner("Bilder", name) / f"portraet_{time.strftime('%Y%m%d_%H%M%S')}.png"
                shutil.copy2(bild, ziel)
                if name == PS.active().name:          # das Profilbild gehört der aktiven Persönlichkeit
                    _profilbild_setzen(str(ziel))
        except Exception as e:
            senden("fehler", text=f"Speichern: {fehlertext.klar(e)}")
            return
        ui.info(f"🎭 Charakter von {name} verbessert: {p}")
        senden("gespeichert", name=name, pfad=str(p))

    # -- Übersicht: alle Charaktere, der aktive mit Kern-Stand; Knöpfe laufen als Befehle wie im Terminal ----------
    def _bild_von(name: str) -> str:
        """Profilbild (sonst Kugel-Bild) der Persönlichkeit, ohne beides ihr Porträt aus der Galerie."""
        import profilbild
        try:
            p = profilbild.pfad(name)
        except Exception:
            p = None
        return str(p) if p else CG.portraet_von(name)

    def liste(_a: dict | None = None) -> None:
        import charakter
        aktiv = PS.active()
        eintraege = [{"key": k, "name": p.name, "kurz": p.kurz or "", "aktiv": k == aktiv.key,
                      "eingebaut": bool(p.eingebaut), "bild": _bild_von(p.name)}
                     for k, p in PS.list_all().items()]
        stand = charakter.kern_stand(aktiv.name)
        senden("liste", liste=eintraege, aktiv={
            "key": aktiv.key, "name": aktiv.name, "eingebaut": bool(aktiv.eingebaut), "kern": stand["kern"],
            "sprechweise": stand["sprechweise"], "gesperrt": bool(stand["gesperrt"]), "vorher": len(stand["vorher"]),
            "kleidung": charakter.kleidung_im_kern(stand["kern"]), "datei": charakter.datei(aktiv.name).is_file()})

    async def aktion(a: dict) -> None:
        """Ein Knopf der Übersicht: als Befehl wie im Terminal (dieselben Prüfungen und Sperren), danach neu zeigen."""
        was = str(a.get("was") or "")
        if was == "aktivieren":
            key = str(a.get("key") or "")
            zeile = f"/charakter {key}" if key in PS.list_all() else None
        else:
            zeile = CG.ZENTRALE_BEFEHLE.get(was)
        if zeile is None:
            senden("fehler", text="Diesen Charakter oder Knopf gibt es nicht (mehr).")
            loop.call_soon(liste)
            return
        try:
            async with TURN_LOCK:                # nie mitten in einem Zug
                await handle_line(ctx, zeile)
        except Exception as e:
            senden("fehler", text=f"{zeile}: {fehlertext.klar(e)}")
        liste()

    async def chatten(_a: dict) -> None:
        """💬 Im Chat: frischer Chat im Terminal mit einer KI ohne Charakter."""
        if not ki_bereit():
            return
        if TURN_LOCK.locked():
            senden("fehler", text="Die KI ist gerade beschäftigt – gleich noch einmal klicken.")
            return
        senden("chat_laeuft")                    # zuerst Platz machen: Im Terminal kann eine Frage kommen
        async with TURN_LOCK:
            await handle_line(ctx, "/charakter chat")
        liste()

    async def kopie(a: dict) -> None:
        try:
            async with TURN_LOCK:
                p = PS.list_all().get(str(a.get("key") or ""))
                if p is None:
                    raise ValueError("Diesen Charakter gibt es nicht mehr.")
                pfad = PS.duplicate(p, " ".join(str(a.get("name") or "").split())[:60])
                neu = PS.list_all().get(pfad.stem)
        except Exception as e:
            senden("fehler", text=f"Kopie: {fehlertext.klar(e)}")
            return
        ui.success(f"🎭 Kopie angelegt: {neu.name if neu else pfad.name}")
        senden("status", text=f"📋 Kopie angelegt: {neu.name if neu else pfad.name}", laeuft=False)
        liste()

    async def loeschen(a: dict) -> None:
        """Löschen nach der Rückfrage im Fenster – nur eigene Persönlichkeiten; Chats und Bilder bleiben liegen."""
        try:
            async with TURN_LOCK:
                p = PS.list_all().get(str(a.get("key") or ""))
                if p is None:
                    raise ValueError("Diesen Charakter gibt es nicht mehr.")
                war_aktiv = p.key == PS.active().key
                beiseite = PS.delete(p)
        except Exception as e:
            senden("fehler", text=f"Löschen: {fehlertext.klar(e)}")
            return
        ui.success(f"🎭 {p.name} gelöscht." + ("  Nemi übernimmt." if war_aktiv else ""))
        senden("status", text=f"🗑 {p.name} gelöscht" + (f" – Chats, Bilder und Eigenes liegen weiter unter {beiseite}."
                                                          if beiseite else "."), laeuft=False)
        if war_aktiv:
            _neuer_chat_nach_wechsel(ctx)
        liste()

    plane = lambda coro: asyncio.run_coroutine_threadsafe(coro, loop)     # noqa: E731
    handlers = {
        "start": lambda a: loop.call_soon_threadsafe(start, a),
        "liste": lambda a: loop.call_soon_threadsafe(liste, a),
        "aktion": lambda a: plane(aktion(a)),
        "chatten": lambda a: plane(chatten(a)),
        "kopie": lambda a: plane(kopie(a)),
        "loeschen": lambda a: plane(loeschen(a)),
        "vorschlaege": lambda a: plane(vorschlaege(a)),
        "zufall": lambda a: plane(zufall(a)),
        "verbessern": lambda a: plane(verbessern(a)),
        "namen": lambda a: plane(namen(a)),
        "editor": lambda a: plane(editor(a)),
        "frei": lambda a: plane(frei_gespraech(a)),
        "neu_malen": lambda a: plane(neu_malen(a)),
        "uebernehmen": lambda a: plane(uebernehmen(a)),
        "laden": lambda a: loop.call_soon_threadsafe(laden, a),
        "speichern": lambda a: plane(speichern(a)),
    }
    bruecke = gui_bruecke.GuiBruecke(loop, handlers)
    return bruecke


def _profilbild_setzen(pfad: str) -> None:
    """Profilbild der aktiven Persönlichkeit setzen und Startseite/Leiste auffrischen."""
    try:
        import profilbild
        profilbild.setzen(pfad)
        import startseite
        startseite.STAND["bild"] = profilbild.pfad()
        startseite.auffrischen()
    except Exception:
        pass


AKTIVER_CTX = None              # die laufende Sitzung – für Stellen ohne ctx-Parameter


def _neuer_chat_nach_wechsel(ctx: "Ctx | None" = None) -> None:
    """Die Persönlichkeit hat gewechselt: Ihr eigenes Gespräch geht weiter (eigener Ordner, eigenes
    Kern-Gedächtnis); das bisherige bleibt bei der vorigen."""
    ctx = ctx or AKTIVER_CTX
    _startseite_wechsel()
    if ctx is None:
        return
    if ctx.backend is not None:
        ctx.backend.reset()
    ctx.current_prompts = []
    ctx.current_chat = chatstore.next_id()
    plan.verwerfen()
    weiter = _gespraech_fortsetzen(ctx)
    _kontext_neu_zaehlen(ctx)
    ctx.sync_session()
    name = PS.active().name
    ui.info(f"📒 Euer Gespräch geht weiter, {name}: „{weiter['title']}“" if weiter
            else f"📒 Neues Gespräch mit {name}.")


def _startseite_wechsel() -> None:
    """Andere Persönlichkeit: Bild, Name und Karten der Startseite neu, ihr Gruß gilt nicht mehr."""
    try:
        import startseite
        startseite.sammeln()
        startseite.STAND["gruss"] = ""
        startseite.auffrischen()
    except Exception:
        pass


def _sprueche_im_hintergrund(ctx: "Ctx | None" = None) -> None:
    """Hat die aktive Persönlichkeit noch keine eigenen Sprüche fürs Maskottchen,
    schreibt sie sie jetzt im Hintergrund (ein kurzer Aufruf). Beim nächsten Gruß
    spricht dann sie – nicht ein fester Spruchzettel."""
    ctx = ctx or AKTIVER_CTX
    if ctx is None or ctx.backend is None or PS.ist_leer() or mascot.hat_sprueche():
        return

    async def _lauf():
        try:
            if await mascot.sprueche_nachholen(ctx.backend):
                ui.info(f"💬 {PS.active().name} hat sich eigene Sprüche fürs Terminal geschrieben "
                        f"({mascot.sprueche_datei().name} – darf sie jederzeit ändern).")
        except Exception:
            pass
    try:
        asyncio.get_running_loop().create_task(_lauf())
    except RuntimeError:
        pass


async def start_spiele(ctx: "Ctx"):
    """/spiel – Schach, Mühle, Dame, TicTacToe im Browser gegen die Persönlichkeit.

    Eigener kleiner Server (tools/spiele.py), nichts mit /webui zu tun. Die
    Persönlichkeit wird je Zug über backend.ask_messages() gefragt – ein eigener
    Mini-Verlauf, keine Werkzeuge, der Terminal-Chat bleibt unberührt."""
    import spiele
    loop = asyncio.get_running_loop()

    async def denke(p: dict) -> dict:
        person = PS.active()
        nutzer = PS.nutzername() or "du"
        if p.get("wer"):                       # die Seite fragt beim Öffnen nur die Namen
            return {"name": person.name, "nutzer": nutzer}
        if ctx.backend is None:
            raise RuntimeError("Kein Modell aktiv – im Terminal mit /model eins wählen.")
        system = spiele.system_prompt(PS.render_text(person), person.name, nutzer,
                                      p.get("spiel", ""), p.get("farbe_ki", ""))
        p["nutzer"] = nutzer
        return await spiele.zug_holen(ctx.backend, system, p)

    server = spiele.SpieleServer(loop, denke)
    server.start()
    return server


def _migrate_ref(old: str | None) -> str | None:
    """Alte gemerkte Modellnamen (ohne Anbieter-Präfix) ins neue Ref-Schema heben."""
    if not old or old.startswith("funke:"):          # nicht mehr mitgeliefertes Modell: neu wählen
        return None
    if ":" in old:                       # schon im neuen Format
        return old
    if old.startswith("claude"):         # früher: bare Anthropic-Name
        return M.make_ref("anthropic", old)
    return None


async def make_backend(ref: str, carry: list | None, strength: str = M.DEFAULT_STRENGTH):
    """Baut das passende Backend für eine Modell-Referenz. Überträgt den Verlauf."""
    provider, model_id = M.split_ref(ref)
    import debugbericht as _DBG
    _DBG.ereignis(f"Modellwechsel: {ref}")

    if provider != "gguf" and "gguflokal" in sys.modules:
        sys.modules["gguflokal"].entladen()          # anderes Modell: VRAM freigeben
    if provider != "neutrino" and "neutrino" in sys.modules:
        await asyncio.to_thread(sys.modules["neutrino"].stoppen, "Modellwechsel")
    if provider == "anthropic":
        backend = await cloud_backend(ref, strength)
    elif provider == "gguf":
        import gguflokal
        if model_id not in gguflokal.modelle():
            raise RuntimeError(f"Kein lokales Modell '{model_id}' in {gguflokal.ORDNER}.")
        # Kopf der Modelldatei im Faden lesen und merken: Kontext-Leiste und /kontext fragen ihn sonst zuerst auf
        # der Hauptschleife (große Tokenizer-Listen brauchen Sekunden).
        await asyncio.to_thread(gguflokal.kontext_max, model_id)
        backend = gguflokal.GgufChat(model_id)
        backend.strength = strength                  # Denk-Budget (/staerke)
    else:
        backend = await cloud_backend(ref, strength)

    if carry:
        backend.messages = carry
    import zeichensperre
    zeichensperre.verlauf_putzen(backend.messages if carry else None)
    return zeichensperre.sperren(backend)


async def cloud_backend(ref: str, strength: str = M.DEFAULT_STRENGTH):
    """Ein Cloud-Modell (Anthropic oder OpenAI-kompatibel) – ohne Modellwechsel, der lokale Motor bleibt
    geladen. Auch für Helfer wie die Gedächtnis-Pflege."""
    import zeichensperre
    # Die Anbieter-Bibliothek braucht beim ersten Laden bis zu zwei Sekunden: im Faden, die Oberfläche läuft weiter.
    await asyncio.to_thread(_cloud_bibliothek_laden, M.split_ref(ref)[0])
    return zeichensperre.sperren(_cloud_backend_bauen(ref, strength))


def _cloud_bibliothek_laden(provider: str) -> None:
    import importlib
    name = "anthropic" if provider == "anthropic" else None if provider == "neutrino" else "openai"
    if name and name not in sys.modules:
        try:
            importlib.import_module(name)
        except ImportError:
            pass                                  # die Meldung kommt beim Bauen des Backends


def _cloud_backend_bauen(ref: str, strength: str):
    provider, model_id = M.split_ref(ref)
    if provider == "anthropic":
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError("Für Claude brauchst du einen ANTHROPIC_API_KEY in der .env.")
        from chat import Chat
        return Chat(model=model_id, strength=strength)
    prov = P.get(provider)
    if prov is None:
        raise RuntimeError(f"Unbekannter Anbieter: '{provider}'.")
    if not prov.available():
        if prov.kind == "chatgpt":
            raise RuntimeError("Das ChatGPT-Konto ist nicht (mehr) angemeldet – /model chatgpt anmelden.")
        if provider == "neutrino":
            import neutrino
            raise RuntimeError(f"Neutrino-2 ist nicht eingerichtet: {neutrino.GEWICHTE} und venv/ mit fermion-research "
                               f"gehören nach {neutrino.ordner()}.")
        raise RuntimeError(f"Kein Key für {prov.label} – {prov.env} in der .env setzen.")
    # OpenAI über die Responses API (empfohlen; Config openai_api = "chat" nimmt Chat Completions),
    # das ChatGPT-Konto geht nur so
    if provider == "chatgpt" or (provider == "openai" and config.load().get("openai_api", "responses") != "chat"):
        from openai_responses import ResponsesChat
        return ResponsesChat(provider, model_id, strength=strength)
    if provider == "neutrino":
        from neutrinochat import NeutrinoChat
        return NeutrinoChat(model_id, strength=strength)
    from cloud import CloudChat
    return CloudChat(provider, model_id, strength=strength)


def _fmt_bytes(n: int) -> str:
    return f"{n / 1_048_576:.0f} MB" if n >= 1_048_576 else f"{n / 1024:.0f} KB"


async def _run_with_status(title: str, work, esc: bool = False) -> str:
    """Führt blockierende Arbeit (work(on_status) -> str) in einem Thread aus und
    zeigt dabei eine Live-Fortschrittsanzeige. Gibt das Ergebnis zurück.
    `esc`: nach ESC hört die Arbeit bei der nächsten Statusmeldung auf (notstopp.Abgebrochen) – der Aufrufer
    meldet die Runde dafür mit notstopp.runde_aktiv an."""
    import notstopp
    state = {"msg": "starte …", "done": False, "result": "", "err": None}

    def on_status(m: str) -> None:
        state["msg"] = m
        if esc and notstopp.ausgeloest():
            raise notstopp.Abgebrochen()

    def runner() -> None:
        try:
            state["result"] = work(on_status)
        except BaseException as e:              # an den Aufrufer durchreichen, auch den Not-Stopp
            state["err"] = e
        finally:
            state["done"] = True

    task = asyncio.create_task(asyncio.to_thread(runner))
    with ui.live_view(ui.progress_panel(title, state["msg"])) as live:
        while not state["done"]:
            live.update(ui.progress_panel(title, state["msg"]))
            await asyncio.sleep(0.2)
        live.update(ui.progress_panel(title, state["msg"]))
    await task
    if state["err"]:
        raise state["err"]
    return state["result"] or ""


# Bibliothekar nach jeder Runde: Er sammelt ohne Modell in den Einlese-Speicher (einlesen.py), auch während eines
# Einlesens: Dafür hat er eine eigene Aufgabe (sammler). Mit Modell rechnet er nur beim Einlesen (alles) und nach einem
# aufgeräumten Kontext (erzwingen), dann im eigenen Prozess: im TUI als Hintergrund-Task mit Badge (task, läuft einer,
# wird nur „nochmal“ vorgemerkt), in der Klassik-Oberfläche inline mit Panel.
# wartet: gesammelt wird beim nächsten Schlag · letzter: letzter Lauf · voll_gesammelt: letzter Lauf mit allen Quellen
# einlesen: wartet auf Ruhe und GPU · gewuenscht: früher als AUTO_AB · nicht_vor: Pause nach einem Durchgang
_BIB: dict = {"task": None, "nochmal": None, "wartet": False, "wartet_chat": None, "takt": None,
              "letzter": time.monotonic() - 3600.0, "voll_gesammelt": 0.0, "speicher": None, "sammler": None,
              "einlesen": None, "gewuenscht": False, "chat": None, "nicht_vor": 0.0, "anlass": None, "gemeldet": None}
SAMMELN_ALLE_S = 120.0     # so oft schreibt der Bibliothekar Chat, Notizen und Skills in den Speicher
QUELLEN_ALLE_S = 900.0     # so oft liest er auch Berichte, Wissen und Bilder
TAKT_PRUEF_S = 30.0        # so oft schaut der Takt nach, ob er fällig ist
SPEICHER_PRUEF_S = 3.0     # so oft zeigt der Balken beim Einlesen den neuen Füllstand
EINLESEN_PRUEF_S = 30.0    # so oft schaut ein wartender Durchgang, ob es jetzt geht
EINLESEN_WUNSCH_S = 1.0    # … wenn der Nutzer ihn will
EINLESEN_PAUSE_S = 60.0    # frühestens so lange nach einem Durchgang der nächste
EINLESEN_FEHLER_S = 1800.0 # nach einem misslungenen Durchgang
SPEICHER_MELDEN_TOKEN = 5000   # ab so viel Bewegung steht der Füllstand im Debugbericht


def _einlesen_bericht(text: str) -> None:
    try:
        import debugbericht
        debugbericht.ereignis(text, speicher=False)
    except Exception:
        pass


def _token_text(token: int | None) -> str:
    return "?" if token is None else f"{token:,}".replace(",", ".")


def _takt_rest_s() -> float:
    """Sekunden bis zum nächsten Sammeln (0 = fällig)."""
    return max(0.0, SAMMELN_ALLE_S - (time.monotonic() - _BIB["letzter"]))


def _speicher_zeigen(token: int | None) -> None:
    """Füllstand an den Balken der Statuszeile und des GUI-Fensters."""
    _BIB["speicher"] = token
    tui = ui.TUI
    if tui is not None:
        try:
            tui.set_speicher(token)
        except Exception:
            pass
    if GUI_BRUECKE is not None:
        GUI_BRUECKE.senden({"t": "speicher", "token": token})


async def speicher_pruefen() -> None:
    """Füllstand neu lesen und anzeigen; ist der Speicher voll, startet der Durchgang, sobald es geht."""
    import einlesen
    token = await asyncio.to_thread(einlesen.stand)
    _speicher_zeigen(token)
    alt = _BIB["gemeldet"]
    if token is not None and (alt is None or abs(token - alt) >= SPEICHER_MELDEN_TOKEN):
        _BIB["gemeldet"] = token
        _einlesen_bericht(f"Einlese-Speicher: {_token_text(token)} Token")
    if token is not None and (token >= einlesen.AUTO_AB or _BIB["gewuenscht"]):
        einlesen_vormerken()


def einlesen_vormerken(chat_id=None, gewuenscht: bool = False) -> None:
    """Einen Durchgang anstoßen: Er wartet auf eine freie Runde und Platz auf der GPU."""
    _BIB["chat"] = chat_id or _BIB["chat"]
    _BIB["gewuenscht"] = _BIB["gewuenscht"] or gewuenscht
    if ui.TUI is None:                    # Klassik-Oberfläche: rich.Live verträgt sich nicht mit dem Prompt
        if gewuenscht:
            ui.info("📦 Gerade geht es nicht, versuch /einlesen gleich noch einmal.")
        return
    if _BIB["einlesen"] is None or _BIB["einlesen"].done():
        _BIB["einlesen"] = asyncio.create_task(_einlesen_warten())


def _sprachmodell_geladen() -> bool:
    lokal, neutrino = sys.modules.get("gguflokal"), sys.modules.get("neutrino")
    return (lokal is not None and lokal._motor is not None) or (neutrino is not None and neutrino.laeuft())


def _einlesen_frei() -> tuple[bool, str]:
    """Kann ein gewünschter Durchgang jetzt starten? Ein lokales Sprachmodell macht dafür Platz (_einlesen_laufen)."""
    import hintergrund
    if (e := hintergrund.gpu_belegt()) is not None:
        return False, f"auf der Grafikkarte läuft gerade „{e['titel']}“"
    kann, grund = memory.gpu_platz(gewuenscht=True)
    if not kann and not memory.wird_gemalt() and _sprachmodell_geladen():
        return True, ""
    return kann, grund


async def _einlesen_schlafen() -> None:
    """Bis zum nächsten Nachsehen; ein Wunsch des Nutzers weckt sofort."""
    ende = time.monotonic() + EINLESEN_PRUEF_S
    while True:
        await asyncio.sleep(EINLESEN_WUNSCH_S)
        if _BIB["gewuenscht"] or time.monotonic() >= ende:
            return


async def _einlesen_warten() -> None:
    """Startet den Durchgang, sobald keine Runde und kein Bild läuft und die GPU Platz hat. Ein gewünschter wartet
    nur auf ein entstehendes Bild oder Platz (_einlesen_frei). Wartet es länger, erfährt die KI einmal davon."""
    import einlesen
    import lernschleife as LS
    seit, gemeldet, frei = time.monotonic(), False, 0
    while True:
        try:
            token = await asyncio.to_thread(einlesen.stand)
        except Exception as e:                # Datenbank kurz belegt: der Auftrag bleibt bestehen
            _einlesen_bericht(f"Einlesen wartet, Füllstand nicht lesbar: {e}")
            await _einlesen_schlafen()
            continue
        if token is None or not (token >= einlesen.AUTO_AB or _BIB["gewuenscht"]):
            _BIB["gewuenscht"] = False
            return
        if _BIB["task"] is not None and not _BIB["task"].done():
            return                            # läuft schon; speicher_pruefen schaut danach wieder nach
        kann, grund = False, "der letzte Versuch ist gerade erst vorbei"
        if _BIB["gewuenscht"]:
            kann, grund = await asyncio.to_thread(_einlesen_frei)
            frei = frei + 1 if kann else 0
            kann = frei >= 2                  # zweimal frei: nicht in die Lücke zwischen zwei Bildern einer Serie
        elif time.monotonic() >= _BIB["nicht_vor"]:
            kann, grund = await asyncio.to_thread(memory.gpu_platz)
            if kann and _beschaeftigt(ui.TUI):
                kann, grund = False, "gerade läuft eine Antwort oder ein Bild"
        if kann:
            _BIB["anlass"] = "Auftrag" if _BIB["gewuenscht"] else "voll"
            _BIB["gewuenscht"] = False
            ui.info(f"📦 {einlesen.kurz(token)} abgetrennt, wird jetzt auf der GPU eingelesen. Was ab jetzt "
                    "dazukommt, sammelt der nächste Speicher.")
            await bibliothekar(_BIB["chat"], alles=True)
            return
        if not gemeldet and time.monotonic() - seit >= einlesen.MELDEN_NACH_S:
            gemeldet = True
            ui.info(f"📦 Der Einlese-Speicher wartet: {grund}. Er startet von selbst, sobald es geht.")
            LS.melden(einlesen.hinweis(token, grund), PS.active().key)
        await _einlesen_schlafen()


def _vormerken(chat_id) -> None:
    _BIB["wartet"] = True
    _BIB["wartet_chat"] = chat_id or _BIB["wartet_chat"]
    if ui.TUI is not None and (_BIB["takt"] is None or _BIB["takt"].done()):
        _BIB["takt"] = asyncio.create_task(_takt_schleife())


async def _takt_schleife() -> None:
    """Holt das Vorgemerkte ab, sobald der Takt fällig ist."""
    try:
        while _BIB["wartet"]:
            rest = _takt_rest_s()
            if rest > 0:
                await asyncio.sleep(min(rest, TAKT_PRUEF_S))
                continue
            chat = _BIB["wartet_chat"]
            _BIB["wartet"], _BIB["wartet_chat"] = False, None
            await bibliothekar(chat)
    finally:
        _BIB["takt"] = None


def _chat_jetzt(ctx) -> bool:
    """Laufenden Chat sofort einbetten? Ja, wenn das Kontext-Aufräumen (pricing.kuerzen) in dieser Runde
    Nachrichten ausgelagert hat: Sie stehen nicht mehr im Kontext und sollen gleich nach Bedeutung findbar sein."""
    return bool(getattr(ctx.backend, "weggefallen", None))


def _einlesen_laufen(chat_id, alles: bool, on_status, erzwingen: bool, gewuenscht: bool) -> dict:
    """Der Lauf mit Modell. Belegt bei einem Auftrag ein lokales Sprachmodell den Grafikspeicher, geht es so lange
    in den RAM."""
    import bibkind
    if not gewuenscht or not _sprachmodell_geladen() or memory.gpu_platz(gewuenscht=True)[0]:
        return bibkind.laufen(chat_id, alles, on_status, erzwingen)
    import gguflokal
    with gguflokal.gpu_fuer_bild():
        kann, grund = memory.gpu_platz(gewuenscht=True)
        if not kann:
            return {"n": 0, "err": f"{grund} – versuch es gleich noch einmal", "mit_vektor": 0, "neu": 0}
        return bibkind.laufen(chat_id, alles, on_status, erzwingen)


def _bibliothekar_lauf(chat_id, alles: bool, on_status, erzwingen: bool = False) -> dict:
    """Blockierend (im Thread), Ergebnis wie after_turn. Sammeln braucht kein Modell und läuft hier; mit Modell
    rechnet ein eigener Prozess (bibkind)."""
    import bibkind
    jetzt = time.monotonic()
    _BIB["letzter"] = jetzt
    if not (alles or erzwingen):
        nur_kurz = jetzt - _BIB["voll_gesammelt"] < QUELLEN_ALLE_S
        if not nur_kurz:
            _BIB["voll_gesammelt"] = jetzt
        return bibkind.lauf_hier(chat_id, False, None, False, nur_kurz=nur_kurz)
    anlass = (_BIB["anlass"] or "/einlesen") if alles else "Kontext aufgeräumt"
    if alles:
        _BIB["anlass"] = None
    vorher = _stand_oder_none()
    _einlesen_bericht(f"Einlesen startet ({anlass}), Füllstand {_token_text(vorher)} Token")
    res = _einlesen_laufen(chat_id, alles, on_status, erzwingen, gewuenscht=alles and anlass != "voll")
    ergebnis = (f"{time.monotonic() - jetzt:.0f} s ({anlass}): Füllstand {_token_text(vorher)} → "
                f"{_token_text(_stand_oder_none())} Token, {res.get('neu', 0)} Brocken neu, {res.get('mit_vektor', 0)} "
                "mit Vektor" + (f", Fehler: {res['err']}" if res.get("err") else ""))
    _einlesen_bericht("Einlesen fertig nach " + ergebnis)
    try:                                        # für das Werkzeug gedaechtnis_status
        indexdb._stand(actions.EINLESEN_STAND, time.strftime("%Y-%m-%d %H:%M") + ", " + ergebnis)
    except Exception:
        pass
    return res


def _stand_oder_none() -> int | None:
    try:
        import einlesen
        return einlesen.stand()
    except Exception:
        return None


def _bibliothekar_text(res: dict) -> str:
    """Ehrliche Zeile: gespeichert ist nicht dasselbe wie mit Vektor versehen."""
    text = f"📚 Gedächtnis: {res.get('neu', 0)} Brocken neu, {res.get('mit_vektor', 0)} mit Vektor"
    if not res.get("mit_vektor"):
        try:
            text += f" – Suche nur nach Stichworten ({memory.encoder_status()})"
        except Exception:
            pass
    return text


BIB_RUHE_S = 20.0          # Vektorisieren erst nach so viel Ruhe (keine Runde, kein Bild/Video, keine Eingabe)


def _beschaeftigt(tui) -> bool:
    """Läuft gerade etwas, dem der Bibliothekar CPU, GPU und Python wegnehmen würde?
    Der Übungsmodus zählt nicht – er setzt `busy` dauerhaft."""
    if tui is not None and getattr(tui, "busy", False) and not getattr(tui, "_practicing", False):
        return True
    try:
        import hintergrund
        if hintergrund.gpu_belegt():
            return True
    except Exception:
        pass
    return memory.gpu_pause()


async def _ruhe_abwarten(tui, erzwingen: bool) -> None:
    """Vektorisiert wird in ruhigen Phasen: BIB_RUHE_S ohne Runde, Bild oder Video und ohne
    Eingabe (ein ausgelagerter Chat soll schneller findbar sein: dann ein Viertel davon)."""
    noetig = BIB_RUHE_S / 4 if erzwingen else BIB_RUHE_S
    ruhig_seit, marke = time.monotonic(), indexdb._unterbrechung
    while True:
        await asyncio.sleep(1.0)
        eingabe = getattr(tui, "_last_input", 0.0) if tui is not None else 0.0
        if _beschaeftigt(tui) or indexdb._unterbrechung != marke:
            ruhig_seit, marke = time.monotonic(), indexdb._unterbrechung
            continue
        if time.monotonic() - max(ruhig_seit, eingabe) >= noetig:
            return


async def _sammeln_hintergrund(chat_id) -> None:
    """Sammeln ohne Modell: läuft auch neben einem Einlesen, zeigt sich nur im Balken."""
    try:
        res = await asyncio.to_thread(_bibliothekar_lauf, chat_id, False, None)
        if res["err"]:
            ui.info(f"📚 Bibliothekar: {res['err']}")
        indexdb.vorwaermen()
        await speicher_pruefen()
    finally:
        _BIB["sammler"] = None


async def _speicher_beobachten() -> None:
    """Beim Einlesen: Der Balken läuft sichtbar leer."""
    import einlesen
    while True:
        await asyncio.sleep(SPEICHER_PRUEF_S)
        _speicher_zeigen(await asyncio.to_thread(einlesen.stand))


async def _bibliothekar_hintergrund(chat_id, alles: bool, erzwingen: bool = False) -> None:
    tui = ui.TUI
    try:
        while True:
            if erzwingen and not alles:                # das Einlesen hat schon auf Ruhe gewartet
                await _ruhe_abwarten(tui, erzwingen)
            def on_status(m: str) -> None:
                if tui is not None:
                    try:
                        tui.app.call_from_thread(tui.set_bibliothekar, m)
                    except Exception:
                        pass

            balken = asyncio.create_task(_speicher_beobachten()) if alles else None
            try:
                res = await asyncio.to_thread(_bibliothekar_lauf, chat_id, alles, on_status, erzwingen)
            finally:
                if balken is not None:
                    balken.cancel()
            memory.release_encoder()
            indexdb.vorwaermen()                       # neue Brocken jetzt einlesen, nicht in der nächsten Suche
            if res["err"]:
                ui.info(f"📚 Bibliothekar: {res['err']}")
            elif res["n"]:
                ui.info(_bibliothekar_text(res) + ".")
            if alles:
                misslungen = res["err"] or not res.get("mit_vektor")
                _BIB["nicht_vor"] = time.monotonic() + (EINLESEN_FEHLER_S if misslungen else EINLESEN_PAUSE_S)
            if _BIB["nochmal"] is None:
                _BIB["task"] = None
                await speicher_pruefen()
                break
            chat_id, alles, erzwingen = _BIB["nochmal"]
            _BIB["nochmal"] = None
    finally:
        _BIB["task"] = None
        if tui is not None:
            try:
                tui.set_bibliothekar("")
            except Exception:
                pass


async def bibliothekar(chat_id: int | None = None, alles: bool = False, erzwingen: bool = False,
                       sofort: bool = False) -> int:
    """Nach der Runde: Chat, Notizen und Skills ohne Modell in den Einlese-Speicher schreiben, höchstens alle
    SAMMELN_ALLE_S – außer `sofort` (ausdrücklicher Befehl). `alles` (Einlesen) rechnet den Speicher ab, `erzwingen`
    (Kontext aufgeräumt) gibt dem laufenden Chat seine Vektoren, wenn die GPU Platz hat; sonst wartet er im Speicher.
    Im TUI im Hintergrund (Rückgabe 0), in der Klassik-Oberfläche inline mit Panel."""
    import einlesen
    _BIB["chat"] = chat_id or _BIB["chat"]
    if einlesen.abholen():                              # vom Werkzeug vorgemerkt
        einlesen_vormerken(chat_id, gewuenscht=True)
    if erzwingen and not alles and not memory.gpu_platz()[0]:
        erzwingen = False
    if not (alles or erzwingen or sofort) and _takt_rest_s() > 0:
        _vormerken(chat_id)
        return 0
    if _BIB["wartet"]:                                  # Vorgemerktes läuft gleich mit
        chat_id = chat_id or _BIB["wartet_chat"]
        _BIB["wartet"], _BIB["wartet_chat"] = False, None
    if not (alles or erzwingen):
        if ui.TUI is not None:
            if _BIB["sammler"] is not None and not _BIB["sammler"].done():
                _BIB["letzter"] = time.monotonic()      # ein Sammeln läuft: das nächste einen Schlag später
                _vormerken(chat_id)
                return 0
            _BIB["sammler"] = asyncio.create_task(_sammeln_hintergrund(chat_id))
            return 0
        res = await asyncio.to_thread(_bibliothekar_lauf, chat_id, False, None)
        if res["err"]:
            ui.info(f"📚 Bibliothekar: {res['err']}")
        await speicher_pruefen()
        return res["n"]
    if ui.TUI is not None:
        if _BIB["task"] is not None and not _BIB["task"].done():
            alt = _BIB["nochmal"] or (None, False, False)
            _BIB["nochmal"] = (chat_id or alt[0], alles or alt[1], erzwingen or alt[2])
            return 0
        _BIB["task"] = asyncio.create_task(_bibliothekar_hintergrund(chat_id, alles, erzwingen))
        return 0

    state = {"msg": "", "done": False, "res": None}

    def on_status(m: str) -> None:
        state["msg"] = m

    def runner() -> None:
        try:
            state["res"] = _bibliothekar_lauf(chat_id, alles, on_status, erzwingen)
        finally:
            state["done"] = True

    task = asyncio.create_task(asyncio.to_thread(runner))
    titel = "📚 Bibliothekar · vektorisiere fürs Gedächtnis"
    live_cm = live = None
    try:
        while not state["done"]:
            if live is None and state["msg"]:            # Panel erst, wenn wirklich eingebettet wird
                live_cm = ui.live_view(ui.progress_panel(titel, state["msg"]))
                live = live_cm.__enter__()
            if live is not None:
                live.update(ui.progress_panel(titel, state["msg"]))
            await asyncio.sleep(0.15)
    finally:
        if live_cm is not None:
            live_cm.__exit__(None, None, None)
    await task
    res = state["res"] or {"n": 0, "err": None, "mit_vektor": 0}
    if res["err"]:
        ui.info(f"📚 Bibliothekar: {res['err']}")
    elif res["n"] and (alles or erzwingen):
        ui.info(_bibliothekar_text(res) + ".")
    await speicher_pruefen()
    return res["n"]


async def _ideen_befehl(teile: list[str]) -> None:
    """/eigenes ideen [nr [erledigt · abgelehnt · offen]] – Ideen-Kasten der Persönlichkeiten."""
    import ideenkasten
    try:
        if len(teile) >= 2:
            e = await asyncio.to_thread(ideenkasten.stand_setzen, teile[0], teile[1])
            ui.success(f"{ideenkasten.STAENDE[e['stand']]} Nr. {e['nr']} „{e['titel']}“ ist jetzt {e['stand']}.")
        elif teile:
            ui.text_panel(f"💡 Ideen-Kasten · Nr. {teile[0]}",
                          await asyncio.to_thread(ideenkasten.lesen, teile[0]))
        else:
            ui.text_panel("💡 Ideen-Kasten", await asyncio.to_thread(ideenkasten.liste_text)
                          + f"\n\nOrdner: {ideenkasten.ordner()}")
    except (ValueError, OSError) as e:
        ui.error(f"Das ging nicht: {fehlertext.klar(e)}")


async def _zuhause_befehl(was: str, text: str) -> None:
    """/eigenes zuhause · zettel [text] · geschichte – der gemeinsame Raum (tools/zuhause.py)."""
    import zuhause
    try:
        if was == "zettel" and text:
            await asyncio.to_thread(zuhause.zettel_schreiben, text, vom_nutzer=True)
            ui.success(f"💌 Liegt bereit – {PS.active().name} findet den Zettel bei der nächsten Nachricht.")
        elif was == "zettel":
            ui.text_panel("💌 Zettel", await asyncio.to_thread(zuhause.zettel_lesen, "nutzer"))
        elif was == "geschichte":
            ui.text_panel("📖 Unsere Geschichte", await asyncio.to_thread(
                zuhause.geschichte_lesen, int(text) if text.isdigit() else 1))
        else:
            ui.text_panel("🏡 Euer Zuhause", await asyncio.to_thread(zuhause.uebersicht))
            if zuhause.wurzel().is_dir():
                os.startfile(str(zuhause.wurzel()))
    except (ValueError, OSError) as e:
        ui.error(f"Das ging nicht: {fehlertext.klar(e)}")


async def _eigenes_befehl(arg: str) -> None:
    """/eigenes [oeffnen · zuhause · zettel [text] · geschichte · freigeben]: der eigene Bereich der aktiven
    Persönlichkeit – Stand, gemeinsamer Raum, Ordner ohne gültiges Siegel, freigeben (nur der Nutzer)."""
    import eigenbereich
    was = arg.strip().lower()
    if was.split(" ", 1)[0] in ("ideen", "idee", "ideenkasten"):
        await _ideen_befehl(was.split()[1:])
        return
    if was.split(" ", 1)[0] in ("zuhause", "zettel", "geschichte"):
        await _zuhause_befehl(was.split(" ", 1)[0], arg.strip().partition(" ")[2].strip())
        return
    try:
        s = await asyncio.to_thread(eigenbereich.status)
    except Exception as e:
        ui.error(f"Der eigene Bereich lässt sich nicht lesen: {fehlertext.klar(e)}")
        return
    if was == "oeffnen":
        if not s["da"]:
            ui.info("🗝️ Den eigenen Bereich gibt es noch nicht – er entsteht, sobald die KI dort etwas ablegt.")
            return
        try:
            os.startfile(str(s["pfad"]))
        except Exception as e:
            ui.warn(f"Öffnen fehlgeschlagen: {fehlertext.klar(e)}")
        return
    zeilen = [f"Ort: {s['pfad']}"]
    if not s["da"]:
        zeilen.append("Noch leer – er entsteht, sobald die KI dort etwas ablegt.")
    else:
        zeilen.append(("✔️ Gültig versiegelt" if s["gueltig"] else "⚠️ Das Wurzel-Siegel fehlt oder passt nicht")
                      + f" · {s['ordner']} Ordner · {s['bytes'] / 2 ** 20:.1f} MB")
        if s["offen"]:
            zeilen.append("🔒 Ohne gültiges Siegel (für die KI gesperrt):")
            zeilen += [f"  - {p}" for p in s["offen"][:20]]
    ui.text_panel("🗝️ Eigener Bereich", "\n".join(zeilen))
    if was != "freigeben" or not s["da"]:
        return
    if s["gueltig"] and not s["offen"]:
        ui.info("Alles ist versiegelt – nichts freizugeben.")
        return
    wahl = await ask_confirm(
        "Erst selbst nachsehen, was darin liegt. Danach darf die KI es öffnen und ihm vertrauen. Freigeben?",
        [("ja", "Ja – ich habe es geprüft, versiegeln"), ("__cancel__", "Nein – gesperrt lassen")])
    if wahl != "ja":
        ui.info("Bleibt gesperrt.")
        return
    try:
        if s["gueltig"]:
            n = 0
            for p in s["offen"]:
                n += await asyncio.to_thread(eigenbereich.freigeben, p)
        else:                                     # neues Wurzel-Siegel: der ganze Bereich
            n = await asyncio.to_thread(eigenbereich.freigeben, None)
    except Exception as e:
        ui.error(f"Freigeben fehlgeschlagen: {fehlertext.klar(e)}")
        return
    ui.success(f"🗝️ {n} Ordner versiegelt.")


async def _zeitreise(rest: str) -> None:
    """/backup datei <pfad> [vergleich <nr> | holen <nr>] – Zeitleiste einer Datei (zeitreise)."""
    import re as _re
    import zeitreise as ZR
    m = _re.match(r"^(.*?)\s+(vergleich|holen)\s+(\d+)\s*$", rest.strip(), _re.I)
    pfad, was, nr = (m.group(1), m.group(2).lower(), int(m.group(3))) if m else (rest, "", 0)
    pfad = pfad.strip().strip('"')
    if not pfad:
        ui.warn("Nutzung: /backup datei <pfad> · … vergleich <nr> · … holen <nr>")
        return
    liste = await asyncio.to_thread(ZR.staende, pfad)
    if not was:
        ui.text_panel("🕰 Zeitleiste", ZR.text(pfad, liste))
        return
    stand = next((s for s in liste if s["nr"] == nr), None)
    if stand is None:
        ui.warn(f"Stand {nr} gibt es nicht – /backup datei {pfad} zeigt die Liste.")
        return
    if was == "vergleich":
        ui.text_panel(f"🕰 Stand {nr} ({stand['zeit']}) → heute",
                      await asyncio.to_thread(ZR.vergleich, pfad, stand))
        return
    try:
        ziel = await asyncio.to_thread(ZR.holen, pfad, stand)
    except OSError as e:
        ui.error(f"Zurückholen fehlgeschlagen: {fehlertext.klar(e)}")
        return
    ui.success(f"🕰 Stand {nr} vom {stand['zeit']} liegt jetzt als Kopie hier: {ziel}")


async def _backup_befehl(arg: str) -> None:
    """/backup [teil | voll | voll modelle] [ganz] | pruefen [name] | auspacken <name> | datei <pfad> | ordner."""
    import backup
    teile = arg.lower().split()
    was = teile[0] if teile else ""
    if not was:
        import autobackup
        ui.text_panel("💾 Backups", backup.status_text() + "\n\n" + autobackup.status_text())
        return
    if was == "auto":
        import autobackup
        if teile[1:2] == ["jetzt"]:
            r = await asyncio.to_thread(autobackup.sichern, True)
            (ui.success if r.get("ok") else ui.warn)(r["text"])
        else:
            ui.text_panel("🔁 Automatische Sicherung", autobackup.status_text())
        return
    if was == "datei":
        await _zeitreise(arg.split(None, 1)[1] if len(teile) > 1 else "")
        return
    if was == "ordner":
        z = backup.ordner()
        z.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(z))
        except Exception as e:
            ui.warn(f"Öffnen fehlgeschlagen: {fehlertext.klar(e)}")
        return
    if was in ("pruefen", "prüfen"):
        name = arg.split(None, 1)[1].strip() if len(teile) > 1 else None
        try:
            ergebnis = await _run_with_status("🔍 prüfe Backups",
                                              lambda on_status: backup.pruefen(name, melde=on_status))
        except Exception as e:
            ui.error(f"Prüfen fehlgeschlagen: {fehlertext.klar(e)}")
            return
        if not ergebnis:
            ui.text_panel("💾 Backups", backup.status_text())
        for datei, ok, text in ergebnis:
            (ui.success if ok else ui.error)(f"{'✅' if ok else '❌'} {datei}: {text}")
        return
    halt = {"an": False}

    def _halt() -> bool:
        try:
            if ui.TUI.consume_abort() if ui.TUI is not None else _esc_pressed():
                halt["an"] = True
        except Exception:
            pass
        return halt["an"]

    if was == "auspacken":
        name = arg.split(None, 1)[1].strip() if len(teile) > 1 else ""
        if not name:
            ui.text_panel("💾 Backups", backup.status_text())
            ui.info("Wiederherstellen: /backup auspacken <name aus der Liste>")
            return
        los = await ask_confirm(
            f"📦 {name} in einen neuen Ordner unter {backup.ordner()} auspacken? "
            "Vorhandene Dateien werden nicht angefasst.",
            [("ja", "📦 Ja, auspacken"), ("nein", "↩  Abbrechen")])
        if los != "ja":
            return
        try:
            erg = await _run_with_status(
                "📦 packe aus · Esc bricht ab",
                lambda on_status: backup.auspacken(name, melde=on_status, abbruch=_halt))
        except backup.Abgebrochen:
            ui.warn("📦 Auspacken abgebrochen – der halbe Ordner ist entfernt.")
            return
        except Exception as e:
            ui.error(f"Auspacken fehlgeschlagen: {fehlertext.klar(e)}")
            return
        ui.text_panel("📦 Wiederhergestellt", erg.text())
        return
    if was not in backup.ARTEN:
        ui.warn("Nutzung: /backup · teil · voll · voll modelle · … ganz · pruefen · auspacken <name> · ordner")
        return
    modelle = was == "voll" and "modelle" in teile[1:]
    ganz = any(t in ("ganz", "komplett", "neu") for t in teile[1:])
    try:
        plan = await _run_with_status(
            "💾 schaue, was neu ist",
            lambda on_status: backup.planen(was, modelle, ganz, melde=on_status, abbruch=_halt))
    except backup.Abgebrochen:
        ui.info("Kein Backup gemacht.")
        return
    except Exception as e:
        ui.error(f"Backup fehlgeschlagen: {fehlertext.klar(e)}")
        return
    if not plan.dateien and not plan.nachtrag:
        ui.warn("Nichts zu sichern – die Ordner sind leer oder fehlen.")
        return
    titel = {"teil": "Teilbackup (Bilder, Persönlichkeiten, Profile, Assistenz)",
             "voll": "Vollständiges Backup" + (" mit Modellen" if modelle else " (ohne Modelle)")}[was]
    if plan.nachtrag:
        vom = str(plan.basis.get("erstellt") or "")[:10]
        if not plan.dateien and not plan.geloescht:
            ui.info(f"💾 Seit dem vollen Backup {plan.basis['name']} ({vom}) hat sich nichts geändert – "
                    "kein Nachtrag nötig.")
            return
        frage = (f"💾 Nachtrag zum {titel} vom {vom}: {len(plan.dateien)} neue/geänderte Dateien "
                 f"({backup.gb(plan.roh)}), {len(plan.geloescht)} gelöscht, {plan.unveraendert} unverändert "
                 f"→ {backup.ordner()}")
        optionen = [("ja", "💾 Ja, Nachtrag sichern"), ("ganz", "📦 Lieber ganz neu sichern"),
                    ("nein", "↩  Abbrechen")]
    else:
        frage = f"💾 {titel}: {len(plan.dateien)} Dateien, {backup.gb(plan.roh)} → {backup.ordner()}"
        optionen = [("ja", "💾 Ja, sichern"), ("nein", "↩  Abbrechen")]
    los = await ask_confirm(frage, optionen)
    if los == "ganz":
        plan = await asyncio.to_thread(backup.planen, was, modelle, True)
        los = "ja"
    if los != "ja":
        ui.info("Kein Backup gemacht.")
        return
    art_text = "Nachtrag" if plan.nachtrag else titel

    try:
        ergebnis = await _run_with_status(
            f"💾 {art_text} · Esc bricht ab",
            lambda on_status: backup.erstellen(was, modelle, melde=on_status, abbruch=_halt, plan=plan))
    except asyncio.CancelledError:
        halt["an"] = True
        raise
    except backup.Abgebrochen:
        ui.warn("💾 Backup abgebrochen – das halbe Zip ist entfernt, nichts weiter verändert.")
        return
    except backup.NichtsNeu as e:
        ui.info(f"💾 {e}")
        return
    except Exception as e:
        ui.error(f"Backup fehlgeschlagen: {fehlertext.klar(e)}")
        return
    ui.text_panel("💾 Backup fertig", ergebnis.text())


def _grafikkarte_frei() -> bool:
    """Läuft eine Hintergrund-Aufgabe, startet ein Befehl keine zweite Grafikkarten-Arbeit daneben."""
    import hintergrund as HG
    e = HG.gpu_belegt()
    if e is None:
        return True
    ui.warn(f"⏳ Im Hintergrund läuft gerade Aufgabe #{e['nr']} ({e['titel']}) – die Grafikkarte ist belegt. "
            "Erst danach, sonst kann NemiCLI abstürzen. Stand: Werkzeug aufgaben oder rechts neben der Eingabe.")
    return False


async def _kugel_befehl(ctx: "Ctx", arg: str) -> None:
    """/kugel · malen [beschreibung | <bereich> | alle] · motive · impuls [an|aus] · ankommen [an|aus] ·
    leben [an|aus] · musik [an|aus] · zuschauen [an|aus] · erinnerungen · weg · ordner
    – siehe tools/kugelbilder.py und tools/kugelmotive.py."""
    import kugelbilder as KB
    import kugelmotive as KM
    name = PS.active().name
    teile = arg.split(maxsplit=1)
    sub = teile[0].lower() if teile else ""
    rest = teile[1].strip() if len(teile) > 1 else ""
    if sub == "auto":
        from wache import lebendig as LB
        if rest.lower() in ("an", "aus"):
            LB.auto_setzen(rest.lower() == "an")
        stand = LB.auto_stand()
        ui.info(f"✨ AUTO: {'an' if stand is True else 'aus' if stand is False else 'gemischt'} – "
                + (f"{name} lebt von selbst: freier Moment, Begrüßen, Desktop-Leben, Musik und Zuschauen beim "
                   "Spielen. Nachts still, im Vollbild ruhig, Bilder nur mit genug Grafikspeicher."
                   if stand is True else
                   "die Kugel ist nur still da. Einschalten: /kugel auto an" if stand is False else
                   "einiges ist an, einiges aus. /kugel auto an schaltet alles ein.")
                + " Erinnerungen kommen immer.")
        return
    if sub == "vorne":
        if rest.lower() in ("an", "aus"):
            config.update(kugel_vorne=rest.lower() == "an")
        an = bool(config.load().get("kugel_vorne", True))
        ui.info(f"📌 Immer vorne: {'an' if an else 'aus'} – "
                + ("die Kugel bleibt über allen Fenstern; verdeckt sie etwas, holt NemiCLI sie zurück. Im "
                   "exklusiven Vollbild eines Spiels geht das nicht."
                   if an else "die Kugel ist ein normales Fenster und darf verdeckt werden. Einschalten: /kugel vorne an"))
        return
    if sub == "impuls":
        if rest.lower() in ("an", "aus"):
            config.update(kugel_impuls=rest.lower() == "an")
        an = bool(config.load().get("kugel_impuls", False))
        ui.info(f"🌈 Freier Moment: {'an' if an else 'aus'} – "
                + (f"alle 1–3 Stunden entscheidet {name} selbst: etwas sagen, malen, Bild wechseln oder nichts. "
                   "Nicht nachts, nicht bei Vollbild. Feste Grüße sind dann aus."
                   if an else "die Kugel grüßt mit den Zeilen aus Wache/gruesse.md. Einschalten: /kugel impuls an"))
        return
    if sub == "ankommen":
        if rest.lower() in ("an", "aus"):
            config.update(kugel_ankommen=rest.lower() == "an")
        an = bool(config.load().get("kugel_ankommen", True))
        ui.info(f"👋 Ankommen: {'an' if an else 'aus'} – "
                + (f"kommst du nach mindestens 3 Stunden zurück (auch nach Standby oder Ausschalten), "
                   f"entscheidet {name} selbst, ob es an der Kugel eine Begrüßung gibt. Nicht nachts, nicht bei Vollbild."
                   if an else "keine Begrüßung nach längerer Pause. Einschalten: /kugel ankommen an"))
        return
    if sub in ("leben", "musik"):
        schluessel = f"kugel_{sub}"
        if rest.lower() in ("an", "aus"):
            config.update(**{schluessel: rest.lower() == "an"})
        an = bool(config.load().get(schluessel, True))
        if sub == "leben":
            ui.info(f"🐾 Desktop-Leben: {'an' if an else 'aus'} – "
                    + (f"{name} schläft sichtbar, wenn du 10 Minuten weg bist, gähnt nachts, freut sich, wenn du "
                       "mit der Maus um sie kreist, und setzt sich ab und zu auf die Oberkante des aktiven Fensters "
                       "oder geht ein paar Schritte – danach kommt sie zurück. Ziehst du sie woanders hin, ist dort ihr Platz."
                       if an else "die Kugel bleibt still an ihrem Platz. Einschalten: /kugel leben an"))
        else:
            ui.info(f"🎵 Musik spüren: {'an' if an else 'aus'} – "
                    + (f"läuft ein Stück aus Spotify, YouTube, VLC & Co. länger, sagt {name} ab und zu etwas dazu "
                       "(nur die Lautstärke wird gelesen)."
                       if an else "keine Kommentare zur Musik. Einschalten: /kugel musik an"))
        return
    if sub == "zuschauen":
        if rest.lower() in ("an", "aus"):
            config.update(kugel_zuschauen=rest.lower() == "an")
        an = bool(config.load().get("kugel_zuschauen", False))
        taste = str(config.load().get("kugel_frage_taste", "strg+alt+n") or "aus")
        ui.info(f"🎮 Beim Spielen zuschauen: {'an' if an else 'aus'} – "
                + (f"läuft ein Spiel, schaut {name} alle paar Minuten auf den Bildschirm und sagt etwas, wenn es "
                   "spannend ist. Das Foto sieht ein Cloud-Modell mit Bild-Eingang; lokal nur, wenn genug "
                   "Grafikspeicher frei ist. Im exklusiven Vollbild ist die Kugel nicht zu sehen – im Spiel "
                   "„Randloses Fenster“ wählen."
                   if an else "sie schaut beim Spielen nicht zu. Einschalten: /kugel zuschauen an")
                + (f" Fragen zum Spiel: {taste.upper()} öffnet ihr Fenster, auch über dem Spiel." if taste != "aus" else ""))
        return
    if sub == "erinnerungen":
        from wache import erinnerungen as ER
        offen = ER.offen()
        if not offen:
            ui.info(f"⏰ Keine offenen Erinnerungen. Sag {name} einfach „erinnere mich in 20 Minuten an …“.")
        else:
            ui.info("⏰ Offene Erinnerungen:")
            for d in offen:
                ui.info("   " + ER.zeile(d))
        return
    if sub == "motive" and rest:
        if rest.lower() == "alle" or KM.bereich_finden(rest):
            await _kugel_motive_malen(name, rest)
        else:
            ui.warn(f"Bereich „{rest}“ kenne ich nicht – /kugel motive zeigt die Bereiche.")
        return
    if sub == "motive":
        ordner = KB.motiv_ordner(name)
        an = KM.aktiv(name)
        gemalt = sum(1 for k in an if (ordner / f"{k}.png").exists())
        ui.info(f"🔮 Motive für {name}: {len(an)} an, davon {gemalt} gemalt. Im Reiter 🔮 Motive der Bild-Werkstatt "
                f"schaltest du sie per Klick an und aus; besprechen und eigene Motive anlegen geht mit {name} im Chat. "
                "Malen: /kugel motive <nummer|name> · alle.")
        if not KB.figur(name):
            ui.info("Noch keine Figur: zuerst /kugel malen (Grundbilder) – die Motive zeigen dieselbe Figur.")
        await bildwerkstatt_oeffnen(ctx, "motive")
        return
    if sub == "malen" and rest.lower() == "figur":
        await _kugel_figur_malen(name)
        return
    if sub == "malen" and rest and (rest.lower() == "alle" or KM.bereich_finden(rest)):
        await _kugel_motive_malen(name, rest)
        return
    if sub in ("ordner", "oeffnen"):
        try:
            ziel = KB.motiv_ordner(name) if KB.motiv_ordner(name).is_dir() else KB.ORDNER
            ziel.mkdir(parents=True, exist_ok=True)
            os.startfile(str(ziel))
        except Exception as e:
            ui.warn(f"Konnte den Ordner nicht öffnen: {fehlertext.klar(e)}")
        return
    if sub in ("weg", "entfernen", "kugel"):
        n = KB.entfernen(name)
        ui.success(f"🔮 {n} Bild(er) von {name} in den Papierkorb – die Kugel ist wieder eine Kugel."
                   if n else f"🔮 {name} hat keine Bilder – die Kugel ist schon eine Kugel.")
        return
    if sub != "malen":
        da = KB.vorhandene(name)
        if KB.veraltet(name):
            ui.warn(f"🔮 Das Aussehen in {name}s Charakter-Datei hat sich geändert – die Kugel zeigt noch "
                    "die alte Figur. /kugel malen malt sie neu.")
        ui.info(f"🔮 Kugel von {name}: " + (", ".join(sorted(k or "Standard" for k in da)) + " als Bild"
                                             if da else "die gemalte Kugel (kein Bild)"))
        o = KB.outfits(name)
        if o["liste"]:
            ui.info(f"   Outfits (wählt {name} selbst): "
                    + ", ".join(k + (" ✔️" if k == o["aktiv"] else "") for k in o["liste"]))
        try:
            from wache import steuerung
            z = steuerung.lesen()
            if z:
                ui.info(f"   Zustand: Stimmung {z.get('stimmung') or '–'} · "
                        f"{'versteckt' if z.get('versteckt') else 'sichtbar'} · Größe {z.get('groesse') or 64} px"
                        + (f" · zuletzt gesteuert von {z.get('wer')}" if z.get('wer') else ""))
        except Exception:
            pass
        ui.info("Nutzung:  /kugel malen [beschreibung]  ·  /kugel malen <bereich|alle>  ·  /kugel motive  ·  "
                "/kugel impuls an|aus  ·  /kugel ankommen an|aus  ·  /kugel weg  ·  /kugel ordner")
        return
    import imagegen
    grund = imagegen.missing_reason_aktiv()
    if grund:
        ui.warn("Der Bild-Motor kann gerade nicht malen.")
        ui.info(grund)
        return
    beschreibung, seed = rest, KB.figur_seed(name)
    import charakter as _charakter
    if beschreibung and _charakter.kern_gesperrt(name):
        ui.info("🔒 Der Kern ist gesperrt – gemalt wird mit dem Kern aus der Charakter-Datei, nicht mit dieser "
                "Beschreibung. Ändern: /kern")
        beschreibung = ""
    if not beschreibung and (aus_datei := KB.charakter_aussehen(name)):
        beschreibung, seed = aus_datei
        ui.info(f"🔮 Aussehen aus {name}s Charakter-Datei: „{beschreibung}“")
        wahl = await ask_confirm(f"Vier Stimmungsbilder so malen? ({imagegen.active_label()})",
                                 [("ja", "Ja, malen"), ("nein", "Nein, ich gebe selbst eine Beschreibung")])
        if wahl != "ja":
            ui.info("Dann: /kugel malen <deine Beschreibung>")
            return
    if not beschreibung:
        if ctx.backend is None:
            ui.warn(f"Kein Modell verbunden – dann sag mir, wie {name} aussieht: /kugel malen <beschreibung>")
            return
        with ui.thinking(f"lässt {name} sich beschreiben"):
            try:
                beschreibung = (await ctx.backend.ask_once(
                    KB.SELBSTBESCHREIBUNG_PROMPT,
                    KB.selbstbeschreibung_system(name, PS.render_text(PS.active())))).strip()
            except Exception as e:
                ui.error(f"Selbstbeschreibung fehlgeschlagen: {fehlertext.klar(e)}")
                return
        beschreibung = (beschreibung.strip().strip('"„“').splitlines() or [""])[0]
        if not beschreibung:
            ui.warn("Keine Beschreibung bekommen – versuch /kugel malen <beschreibung>.")
            return
        ui.info(f"🔮 {name} über sich: „{beschreibung}“")
        wahl = await ask_confirm(f"Vier Stimmungsbilder mit dieser Beschreibung malen? ({imagegen.active_label()})",
                                 [("ja", "Ja, malen"), ("nein", "Nein, ich gebe selbst eine Beschreibung")])
        if wahl != "ja":
            ui.info("Dann: /kugel malen <deine Beschreibung>")
            return
    kleidung = ""
    if ctx.backend is not None:                    # was die Figur trägt, entscheidet die Persönlichkeit
        with ui.thinking(f"lässt {name} die Kleidung wählen"):
            try:
                kleidung = KB.kleidung_aus(await ctx.backend.ask_once(
                    KB.KLEIDUNG_PROMPT, KB.kleidung_system(name, beschreibung, PS.render_text(PS.active()))))
            except Exception as e:
                ui.warn(f"Keine Antwort zur Kleidung ({fehlertext.klar(e)}) – gemalt wird nur das Aussehen.")
        ui.info(f"🔮 {name} trägt: „{kleidung}“" if kleidung else f"🔮 {name} lässt das Aussehen, wie es ist.")
    ui.info(f"🌱 Seed {seed} – der feste aus der Charakter-Datei." if seed is not None else
            "🌱 Kein fester Seed in der Charakter-Datei – es wird einer gewürfelt.")
    try:
        bilder = await _run_with_status(
            f"🔮 {name} malt sich selbst",
            lambda on_status: KB.malen(name, beschreibung, seed=seed, on_status=on_status, kleidung=kleidung))
    except Exception as e:
        ui.error(f"Malen fehlgeschlagen: {fehlertext.klar(e)}")
        return
    ui.success(f"🔮 {len(bilder)} Bilder für {name}: " + ", ".join(p.name for p in bilder))
    for p in bilder[:2]:
        _bild_vorschau(str(p))
    ui.info("Die Kugel zeigt es beim nächsten Takt. Stimmung wechselt die Persönlichkeit selbst "
            f"(Aktion kugel) – oder du sagst {name} „sei mal ernst“. Nicht gut? "
            + ("Einen anderen Seed wählst du unter /charakter › „Aussehen, Stil & Seed“, danach /kugel malen." if seed is not None else
               f"/kugel malen nochmal würfelt neu (diesmal Seed {(KB.figur(name) or {}).get('seed', '?')})."))


async def _kugel_motive_malen(name: str, auswahl: str, stopp: "threading.Event | None" = None) -> str:
    """/kugel malen <bereich|alle>: fehlende Motive mit der Figur der Grundbilder malen. `stopp` (ESC im Fenster)
    hält mitten im Bild an. Rückgabe: Abschluss oder Grund in einem Satz, für das Fenster."""
    import imagegen
    import kugelbilder as KB
    import kugelmotive as KM
    import notstopp
    if not KB.figur(name):
        ui.warn(text := f"{name} hat noch keine Figur – zuerst /kugel malen (Grundbilder), "
                        "dann zeigen alle Motive dieselbe Figur.")
        return text
    if KB.veraltet(name):
        ui.warn(text := f"Das Aussehen in {name}s Charakter-Datei hat sich geändert – zuerst /kugel malen "
                        "(neue Grundbilder), dann passen die Motive wieder.")
        return text
    grund = imagegen.missing_reason_aktiv()
    if grund:
        ui.warn(text := "Der Bild-Motor kann gerade nicht malen.")
        ui.info(grund)
        return f"{text} {grund}"
    an = KM.aktiv(name)
    if auswahl.lower() == "alle":
        schluessel, was = an, "alle Bereiche"
    else:
        key = KM.bereich_finden(auswahl)
        schluessel, was = [k for k in KM.bereiche(name)[key][1] if k in an], KM.BEREICHE[key][0]
    if not schluessel:
        ui.info(text := f"🎨 {was}: kein Motiv eingeschaltet – /kugel motive zeigt die Liste.")
        return text
    offen = KB.motive_fehlend(name, schluessel)
    if not offen:
        ui.success(text := f"🎨 {was}: schon alle {len(schluessel)} eingeschalteten Motive gemalt.")
        return text
    ui.info(f"🎨 {was}: {len(offen)} von {len(schluessel)} Motiven fehlen – {imagegen.active_label()}, "
            f"{KB.SCHRITTE} Schritte je Bild.")
    halt = {"an": False}

    def _halt() -> bool:
        """Esc: nach dem laufenden Bild aufhören – fertige Bilder bleiben, der Rest kommt beim nächsten Mal."""
        try:
            if ui.TUI.consume_abort() if ui.TUI is not None else _esc_pressed():
                halt["an"] = True
        except Exception:
            pass
        return halt["an"]

    def _mit_stopp(on_status):
        def melden(text: str) -> None:
            if stopp is not None and stopp.is_set():
                raise notstopp.Abgebrochen()
            on_status(text)
        return melden

    try:
        bilder = await _run_with_status(
            f"🎨 {name} malt Motive ({was}) · Esc stoppt nach dem laufenden Bild",
            lambda on_status: KB.motive_malen(name, offen, on_status=_mit_stopp(on_status), abbruch=_halt))
    except notstopp.Abgebrochen:
        ui.info(text := f"⏹ Angehalten – fertige Bilder bleiben. Weiter mit: /kugel motive {auswahl}")
        return text
    except asyncio.CancelledError:
        halt["an"] = True                    # das laufende Bild wird fertig, dann ist Schluss
        raise
    except Exception as e:
        ui.error(text := f"Malen fehlgeschlagen: {fehlertext.klar(e)}")
        return text
    ui.success(f"🎨 {len(bilder)} Motive gemalt → {KB.motiv_ordner(name)}")
    text = f"🎨 {len(bilder)} Motive gemalt."
    if MOTIVE_SENDER is not None:
        MOTIVE_SENDER()
    if halt["an"] and len(bilder) < len(offen):
        ui.info(rest := f"Gestoppt – {len(offen) - len(bilder)} fehlen noch. Weiter mit: /kugel motive {auswahl}")
        text += f" {rest}"
    for b in bilder[:2]:
        _bild_vorschau(str(b))
    return text


async def _kugel_figur_malen(name: str) -> None:
    """/kugel malen figur: die 10 Posen der Figur im Terminal-Fenster – ganz und sitzend, dieselbe Figur wie
    Kugel und Motive. Fertige Posen bleiben, gemalt wird nur, was fehlt."""
    import figur as FG
    import imagegen
    import kugelbilder as KB
    if not KB.figur(name):
        ui.warn(f"{name} hat noch keine Figur – zuerst /kugel malen (Grundbilder), dann zeigt die Figur im "
                "Terminal dieselbe Person.")
        return
    if KB.veraltet(name):
        ui.warn(f"Das Aussehen in {name}s Charakter-Datei hat sich geändert – zuerst /kugel malen "
                "(neue Grundbilder), dann passt die Figur wieder.")
        return
    grund = imagegen.missing_reason_aktiv()
    if grund:
        ui.warn("Der Bild-Motor kann gerade nicht malen.")
        ui.info(grund)
        return
    offen = KB.figur_fehlend(name)
    if not offen:
        ui.success(f"🐾 Alle {len(FG.POSEN)} Posen der Figur sind schon gemalt.")
        FG.melden(name)
        return
    ui.info(f"🐾 {name} malt sich ganz und sitzend: {len(offen)} von {len(FG.POSEN)} Posen – "
            f"{imagegen.active_label()}, {KB.SCHRITTE} Schritte je Bild.")
    halt = {"an": False}

    def _halt() -> bool:
        try:
            if ui.TUI.consume_abort() if ui.TUI is not None else _esc_pressed():
                halt["an"] = True
        except Exception:
            pass
        return halt["an"]

    try:
        bilder = await _run_with_status(
            f"🐾 {name} malt die Figur · Esc stoppt nach dem laufenden Bild",
            lambda on_status: KB.figur_malen(name, on_status=on_status, abbruch=_halt))
    except asyncio.CancelledError:
        halt["an"] = True
        raise
    except Exception as e:
        ui.error(f"Malen fehlgeschlagen: {fehlertext.klar(e)}")
        return
    ui.success(f"🐾 {len(bilder)} Posen gemalt → {FG.ordner(name)}")
    if halt["an"] and len(bilder) < len(offen):
        ui.info(f"Gestoppt – {len(offen) - len(bilder)} fehlen noch. Weiter mit: /kugel malen figur")
    FG.melden(name)                           # das Fenster nimmt die ganze Figur statt der Büste
    for b in bilder[:2]:
        _bild_vorschau(str(b))


async def run_reich(erststart: bool = False) -> None:
    """/start (und einmalig beim ersten Start): Ort des Daten-Ordners wählen (core/reich.py). Kein Vorschlag,
    vor dem Kopieren Inhalt und Größe zeigen, nichts löschen."""
    import reich

    if erststart:
        ui.info("📁 Einmalige Frage: wo soll dein NemiCLI-Ordner liegen? "
                "Ich hab dir ein Fenster aufgemacht.")

    wahl = await asyncio.to_thread(reich.fenster, paths.GEWAEHLT)

    if wahl is None:
        ui.info("Nichts geändert. Mit  /start  kommst du jederzeit wieder hierher.")
        return

    from rich.markup import escape
    try:
        ziel = reich.ziel_aus(wahl)
        zieht_um = reich.zieht_um(ziel)
    except (OSError, ValueError, RuntimeError) as e:
        ui.error(f"Mit diesem Ordner kann ich nichts anfangen: {wahl}  ({fehlertext.klar(e)})")
        return
    if wahl == "" and not zieht_um:
        reich.speichern("")
        ui.success(f"Alles bleibt beim Programm: {paths.INSTALL}")
        ui.info("Mit  /start  kannst du das später jederzeit ändern.")
        return
    if (fehler := reich.pruefe_ziel(ziel)):
        ui.error(fehler)
        return

    posten = reich.inhalt() if zieht_um else []      # schon dort: nichts zu kopieren
    kopiert = False
    if posten:
        gesamt = sum(g for _n, g in posten)
        ui.info(f"Das liegt gerade in {paths.DATEN} und käme mit:")
        for name, g in posten:
            ui.console.print(f"   [muted]{reich.lesbare_groesse(g):>12}[/muted]  {name}")
        ui.console.print(f"   [muted]{'─' * 12}[/muted]  "
                         f"zusammen {reich.lesbare_groesse(gesamt)}")
        wahl2 = await ask_confirm(
            f"Nach {ziel} kopieren?  (Das Original bleibt liegen – es wird nichts gelöscht."
            + (" Gleichnamige Dateien dort werden ersetzt." if any((ziel / n).exists() for n, _g in posten) else "")
            + ")",
            [("ja", "Ja, kopieren"),
             ("nur", "Nur den Ort merken, nichts kopieren"),
             ("__cancel__", "Abbrechen – nichts ändern")])
        if wahl2 == "__cancel__":
            ui.info("Abgebrochen. Es wurde nichts geändert.")
            return
        if wahl2 == "ja":
            bericht = await _run_with_status(
                "Umzug",
                lambda on_status: "\n".join(reich.umziehen(ziel, melde=on_status)))
            for zeile in bericht.splitlines():
                if zeile.startswith("ok"):
                    ui.console.print(f"   [green]{escape(zeile)}[/green]")
                else:
                    ui.console.print(f"   [red]{escape(zeile)}[/red]")
            schlecht = [z for z in bericht.splitlines() if not z.startswith("ok")]
            if schlecht:
                ui.error("Nicht alles ist sauber angekommen. Ich stelle den Ordner "
                         "NICHT um – deine Daten liegen unverändert am alten Ort.")
                return
            kopiert = True

    zurueck = reich.bleibt_zurueck() if zieht_um else []
    reich.speichern(str(ziel) if wahl else "")
    ui.success(f"Dein NemiCLI-Ordner ist jetzt: {ziel}")
    if kopiert:
        ui.info(f"Die alten Dateien liegen weiter in {paths.DATEN} – "
                "die kannst du wegräumen, wenn du dich überzeugt hast.")
    if zurueck:
        ui.warn(f"Nicht mitgenommen, liegt nur in {paths.DATEN}: {', '.join(zurueck[:12])}"
                + (f" und {len(zurueck) - 12} weitere" if len(zurueck) > 12 else "")
                + ". Vor dem Wegräumen selbst kopieren, was du behalten willst.")
    await neu_starten_anbieten("Der neue Ordner gilt überall erst nach einem Neustart.")


def _helfer_profil(helfer) -> dict:
    """Anrede, Ersatzname und Persönlichkeiten aus dem Nutzerprofil an den Helfer geben."""
    import nutzerprofil as NP
    profil = NP.laden()
    helfer.name = profil["anrede"].split(",")[0].strip()
    helfer.ersatzname = profil["name"] or PS.nutzername()
    helfer.personen = [p.name for p in PS.list_all().values()]
    helfer.standard = PS.active().name
    return profil


async def _helfer_runde(helfer, schritt: str, nutzer: str = "", **felder):
    """Eine Runde mit dem Helfer: rechnet im Thread, die Antwort erscheint Wort für Wort."""
    from einrichtungshelfer import gespraech as G
    stand = {"text": ""}
    aufgabe = asyncio.ensure_future(asyncio.to_thread(
        helfer.sagen, schritt, nutzer, beim_text=lambda t: stand.__setitem__("text", t), **felder))
    with ui.live_view(ui.helfer_zeile(G.NAME, "…")) as live:
        while not aufgabe.done():
            live.update(ui.helfer_zeile(G.NAME, stand["text"] or "…"))
            await asyncio.sleep(0.1)
    antwort = await aufgabe
    ui.helfer_sagt(G.NAME, antwort.text)
    return antwort


def _einrichtung_melden(text: str) -> None:
    """Schritt der Einrichtung in den Debugbericht – ohne Namen und Anrede."""
    try:
        import debugbericht as _DBG
        _DBG.ereignis(f"Einrichtung: {text}", speicher=False)
    except Exception:
        pass


async def _helfer_ohne_folgen(helfer, schritt: str, text: str, **felder):
    """Helfer antworten lassen, ohne dass sich Anrede oder Persönlichkeit ändern (die setzt das Menü).
    None, wenn der Helfer stolpert."""
    from einrichtungshelfer import gespraech as G
    name, pers = helfer.name, helfer.pers
    try:
        with ui.live_view(ui.helfer_zeile(G.NAME, "…")):
            return await asyncio.to_thread(helfer.sagen, schritt, text, **felder)
    except Exception:
        return None
    finally:
        helfer.name, helfer.pers = name, pers


def _helfer_wahl(helfer, schritt: str) -> list[tuple[str, str]]:
    """Feste Antworten eines Schritts als (Wert, Anzeige) – leer: freie Eingabe (Anrede)."""
    if schritt == "pers":
        return ([(p, p) for p in helfer.personen]
                + [("neu", "Eine eigene anlegen"), ("egal", f"Egal – {helfer.standard or 'die Standard-Persönlichkeit'}")])
    return {"modell": [("cloud", "☁ Cloud-Modell (mit Schlüssel)"), ("lokal", "💻 Lokal auf meinem PC"),
                       ("spaeter", "Später")],
            "pruefung": [("ja", "Ja, bitte installieren"), ("nein", "Nein, später")],
            "torch": [("ja", "Ja, Fenster öffnen"), ("nein", "Nein, später")]}.get(schritt, [])


async def _helfer_frage(helfer, schritt: str, esc_hinweis: str = "Abgebrochen – /einrichten führt dich jederzeit "
                        "wieder hierher.", **felder):
    """Frage stellen und Antwort holen. Feste Antworten über ein Menü (der Helfer kann sie nicht missverstehen),
    die Anrede als Text, bis eine Aktion feststeht. None: nach mehreren Versuchen weiter."""
    from einrichtungshelfer import gespraech as G
    from einrichtungshelfer.schema import SCHRITTE
    await _helfer_runde(helfer, schritt, **felder)
    if wahl := _helfer_wahl(helfer, schritt):
        while True:
            wert = await ask_confirm("Deine Antwort", wahl + [("__frage__", "❓ Frage stellen"),
                                                             ("__abbruch__", "Abbrechen")])
            if wert != "__frage__":
                break
            frage = (await ask_text("Deine Frage an den Assistenten")).strip()
            if not frage:
                continue
            ui.nutzer_sagt(frage)
            antwort = await _helfer_ohne_folgen(helfer, schritt, frage, **felder)
            if antwort is not None and antwort.art == "-":
                ui.helfer_sagt(G.NAME, antwort.text)
            else:                                         # als Antwort verstanden: gilt nicht, gewählt wird im Menü
                ui.info(f"Der {G.NAME} hat die Frage nicht sicher verstanden – frag anders oder wähle im Menü.")
            _einrichtung_melden(f"{schritt}: Frage gestellt")
        if wert == "__abbruch__":
            if esc_hinweis:
                ui.info(esc_hinweis)
            _einrichtung_melden(f"{schritt} abgebrochen")
            return G.Antwort("abbruch", "", "")
        ui.nutzer_sagt(dict(wahl)[wert])
        art = SCHRITTE[schritt][0]
        if schritt != "pers":
            _einrichtung_melden(f"{schritt} = {wert}")
        antwort = await _helfer_ohne_folgen(helfer, schritt, {"spaeter": "später", "neu": "eine eigene"}.get(wert, wert),
                                            **felder)
        if art == "pers":
            helfer.pers = helfer.standard if wert in ("neu", "egal") else wert
        if antwort is not None and antwort.art == art and antwort.wert.lower() == wert.lower():
            ui.helfer_sagt(G.NAME, antwort.text)          # Reaktion des Helfers – nur, wenn sie zur Wahl passt
        return G.Antwort(art, wert, "")
    versuche = fragen = 0
    while versuche < G.MAX_VERSUCHE:
        eingabe = (await ask_text("Deine Antwort an den Assistenten")).strip()
        if not eingabe:                                   # Esc/leer: abbrechen
            if esc_hinweis:
                ui.info(esc_hinweis)
            return G.Antwort("abbruch", "", "")
        ui.nutzer_sagt(eingabe)
        if "?" in eingabe and fragen < G.MAX_VERSUCHE:    # eine Frage ist keine Antwort: beantworten, nichts setzen
            fragen += 1
            antwort = await _helfer_ohne_folgen(helfer, schritt, eingabe, **felder)
            if antwort is not None and antwort.art == "-":
                ui.helfer_sagt(G.NAME, antwort.text)
            else:
                ui.info(f"Der {G.NAME} hat die Frage nicht sicher verstanden – frag anders oder antworte einfach.")
            _einrichtung_melden(f"{schritt}: Frage gestellt")
            continue
        versuche += 1
        antwort = await _helfer_runde(helfer, schritt, eingabe, **felder)
        if antwort.art != "-":
            return antwort
    return None


async def _helfer_einrichten(helfer) -> list[str]:
    """/einrichten im Gespräch mit dem Helfer. Rückgabe: Befehle, die danach laufen sollen."""
    import nutzerprofil as NP
    import wizard as W
    danach: list[str] = []
    profil = _helfer_profil(helfer)
    neu = NP.leer(profil)
    modell = "spaeter"

    if neu or not helfer.name:
        a = await _helfer_frage(helfer, "anrede")
        if a and a.art == "abbruch":
            return danach
        if a and a.wert != "-":
            NP.speichern(name=profil["name"], anrede=a.wert, ueber=profil["ueber"])
    if neu and helfer.personen:
        a = await _helfer_frage(helfer, "pers")
        if a and a.art == "abbruch":
            return danach
        if a and a.wert == "neu":
            danach.append("/charakter neu")
        elif a and a.wert != "egal" and (p := PS.resolve(a.wert)) is not None:
            if PS.active().key != p.key:
                PS.set_active(p.key)
                _neuer_chat_nach_wechsel()        # sonst landete der laufende Verlauf in ihrer Chat-Datenbank
    if neu:
        a = await _helfer_frage(helfer, "modell")
        if a and a.art == "abbruch":
            return danach
        modell = a.wert if a else "spaeter"

    schritte = await _run_with_status("🧰 Schaue nach, was schon da ist", lambda _s: W.check_all())
    ui.wizard_panel(schritte)
    offen = [s for s in W.offene(schritte) if s["id"] in ("python", "venv", "pakete")]
    fehlt = [s["id"] for s in schritte if not s["ok"] and s["id"] in ("torch", "gedaechtnismodell", "bildmodell")]
    if modell == "lokal" and not next((s["ok"] for s in schritte if s["id"] == "ollama"), True):
        fehlt.append("ollama")
    felder = {"offen": [s["id"] for s in offen], "fehlt": fehlt}
    _einrichtung_melden(f"Stand – offen: {', '.join(felder['offen']) or '–'} · fehlt: {', '.join(fehlt) or '–'}")
    installiert = False
    if offen:
        a = await _helfer_frage(helfer, "pruefung", **felder)
        if a and a.art == "abbruch":
            return danach
        if a and a.wert == "ja":
            for s in offen:
                try:
                    ergebnis = await _run_with_status(s["titel"], lambda on_status, _id=s["id"]: W.erledige(_id, on_status))
                    ui.success(f"✅ {ergebnis}")
                    _einrichtung_melden(f"{s['id']} erledigt")
                    installiert = True
                except Exception as e:
                    ui.error(f"Hat nicht geklappt: {fehlertext.klar(e)}")
                    _einrichtung_melden(f"{s['id']} fehlgeschlagen: {type(e).__name__}")
    else:
        await _helfer_runde(helfer, "pruefung", **felder)

    if "torch" in fehlt and W._venv_python():
        a = await _helfer_frage(helfer, "torch")
        if a and a.art == "abbruch":
            return danach
        if a and a.wert == "ja":
            try:
                ui.info(f"🪟 venv-Fenster offen – dort eingeben:  {W.venv_fenster()}")
            except Exception as e:
                ui.error(f"Fenster ließ sich nicht öffnen: {fehlertext.klar(e)}")

    await _modelle_anbieten()
    await _helfer_runde(helfer, "ende", modell=modell, fehlt=fehlt)
    if installiert and getattr(sys, "frozen", False):
        await neu_starten_anbieten("Erst nach einem Neustart nutzen Gedächtnis, Krea und Wache das neue venv "
                                   "neben der exe.")
    if modell in ("cloud", "lokal"):
        danach.insert(0, "/model")
    return danach


async def modelle_einrichten(nur: str = "") -> None:
    """/einrichten modelle: die Modelle der Motoren freiwillig nachladen – Liste, Lizenz und Größe lesen,
    laden aus der offiziellen Quelle (feste Revision, SHA-256 geprüft). Krea 2 nur als Hinweis.
    `nur`: gleich dieses eine Teil (Knopf im Controllcenter), ohne die Liste."""
    import hfladen as H
    import modellkatalog as K
    gefragt = False
    while not (nur and gefragt):
        gefragt = True
        stand = await asyncio.to_thread(K.stand)
        optionen = [(t.id, f"{'✅' if da else '⬜'} {t.titel}  ·  "
                           f"{H.gb(t.groesse) if t.ladbar else 'Hinweis'}  ·  {t.lizenz}") for t, da in stand]
        vram = await asyncio.to_thread(_vram_mb)
        da_ids = {x.id for x, d in stand if d}
        paket = [t for t in K.empfohlen(vram) if t.id not in da_ids]
        if paket:
            optionen.insert(0, ("__empfohlen__", f"⭐ Empfohlen für deinen PC  ·  {len(paket)} Teil(e)  ·  "
                                                 f"{H.gb(sum(t.groesse for t in paket))}"))
        wahl = nur or await ask_confirm("Modelle für die Motoren – alles freiwillig, ✅ = schon eingerichtet",
                                 optionen + [("__fertig__", "Fertig  ·  später wieder mit /einrichten modelle")])
        if wahl == "__empfohlen__":
            await _empfohlen_laden(paket, vram)
            continue
        t = K.teil(wahl)
        if t is None:
            return
        da = dict((x.id, d) for x, d in stand).get(t.id, False)
        ui.info(f"{t.titel}: {t.wozu}")
        ui.info(f"📜 Lizenz: {t.lizenz} – {t.lizenz_link}")
        ziel = t.ziel()
        if not t.ladbar:
            ui.info(f"📁 Ordner: {ziel}")
            ui.info(f"🔗 Selbst laden: {t.link}")
            if da:
                ui.success("Ist schon eingerichtet.")
            continue
        for d in t.dateien:
            ui.info(f"   {d.name}  ·  {H.gb(d.groesse)}  ·  {K.quelle(d)}")
        ui.info(f"📁 Ziel: {ziel}")
        if da:
            ui.info("Ist schon eingerichtet – nochmal laden legt diese Fassung zusätzlich in den Zielordner.")
        frei = H.frei_auf_platte(ziel)
        if frei < t.groesse + 2**30:
            ui.error(f"Nicht genug Platz: gebraucht {H.gb(t.groesse)}, frei {H.gb(frei)}.")
            continue
        los = await ask_confirm(f"{H.gb(t.groesse)} herunterladen?",
                                [("ja", "⬇  Ja, Lizenz gelesen – herunterladen"), ("nein", "Zurück zur Liste")])
        if los == "ja":
            await _modell_teil_laden(t)


def _vram_mb() -> int:
    """Grafikspeicher der Haupt-Grafikkarte in MB (0 = keine erkannt)."""
    try:
        import systemprofil as SP
        g = SP.erkennen().haupt_gpu
        return int(g.vram_mb) if g else 0
    except Exception:
        return 0


async def _empfohlen_laden(paket: list, vram: int) -> None:
    """Das empfohlene Paket: alle Lizenzen und Größen vorab, eine Frage, dann Teil für Teil laden."""
    import hfladen as H
    ui.info("⭐ Empfohlen für deinen PC" + (f" (Grafikkarte mit {vram / 1024:.0f} GB)" if vram else
                                          " (ohne Grafikkarte – nur, was auf dem Prozessor gut läuft)") + ":")
    for t in paket:
        ui.info(f"   {t.titel}  ·  {H.gb(t.groesse)}  ·  📜 {t.lizenz} – {t.lizenz_link}")
        ui.info(f"      {t.wozu}")
    gesamt = sum(t.groesse for t in paket)
    frei = H.frei_auf_platte(paket[0].ziel())
    if frei < gesamt + 2**30:
        ui.error(f"Nicht genug Platz: gebraucht {H.gb(gesamt)}, frei {H.gb(frei)}.")
        return
    los = await ask_confirm(f"Alle {len(paket)} Teile ({H.gb(gesamt)}) herunterladen?",
                            [("ja", "⬇  Ja, Lizenzen gelesen – alle laden"), ("nein", "Zurück zur Liste")])
    if los != "ja":
        return
    for t in paket:
        if not await _modell_teil_laden(t):
            ui.info("Der Rest des Pakets wartet – „⭐ Empfohlen“ nochmal wählen setzt fort.")
            return
    ui.success("⭐ Das empfohlene Paket ist komplett.")


async def _modell_teil_laden(t) -> bool:
    """Alle Dateien eines Katalog-Teils laden (feste Revision, SHA-256 geprüft). True, wenn alles da ist."""
    import hfladen as H
    import modellkatalog as K
    _einrichtung_melden(f"Modell {t.id} wird geladen")
    try:
        for nr, d in enumerate(t.dateien, 1):
            await _hf_datei_laden(H, d.repo, K.als_hf_datei(d), K.ziel_ordner(t, d), nr, len(t.dateien),
                                  revision=d.revision)
    except H.Abbruch:
        ui.info("⏸ Angehalten. Nochmal wählen setzt an derselben Stelle fort.")
        _einrichtung_melden(f"Modell {t.id} angehalten")
        return False
    except H.PruefFehler as e:
        ui.error(f"🔐 {fehlertext.klar(e)}")
        _einrichtung_melden(f"Modell {t.id}: Prüfsumme falsch")
        return False
    except Exception as e:
        ui.error(f"Download fehlgeschlagen: {fehlertext.klar(e)} – nochmal wählen setzt fort.")
        _einrichtung_melden(f"Modell {t.id} fehlgeschlagen: {type(e).__name__}")
        return False
    ui.success(f"✅ {t.titel} ist da – SHA-256 aller {len(t.dateien)} Datei(en) geprüft.")
    _einrichtung_melden(f"Modell {t.id} geladen")
    return True


async def _modelle_anbieten() -> None:
    """Am Ende der Einrichtung: die freiwilligen Modelle anbieten."""
    wahl = await ask_confirm("Modelle für Gedächtnis, Bilder, Stimme, Musik, Porträt … jetzt ansehen? Alles freiwillig.",
                             [("ja", "Ja, Liste zeigen"), ("spaeter", "Später  ·  /einrichten modelle")])
    if wahl == "ja":
        await modelle_einrichten()


_HELFER_TEXT = {"gemma4-e2b": "Gemma 4 E2B – versteht freie Sätze · für kleinere Grafikkarten",
                "gemma4-e4b": "Gemma 4 E4B – versteht am meisten · ab etwa 8 GB Grafikspeicher"}


async def _helfer_waehlen() -> str | None:
    """Wer führt durch die Einrichtung? Gemma nur mit ausgeliefertem LoRA und torch; fehlt das Grundmodell,
    wird es auf Wunsch geladen (unsloth Q4_K_M). "": klassischer Ablauf ohne KI-Helfer. None: abgebrochen."""
    from einrichtungshelfer import gemmahelfer as GH
    import hfladen as H
    import modellkatalog as K
    angebot = GH.angeboten()
    if not angebot:
        return ""
    optionen = []
    for w in angebot:
        t = K.HELFER.get(w)
        zusatz = "" if t is None else ("  ·  ✅ da" if GH.grundmodell(w) else f"  ·  {H.gb(t.groesse)} laden")
        optionen.append((w, _HELFER_TEXT.get(w, w) + zusatz))
    wahl = await ask_confirm("Wer soll dich durch die Einrichtung führen?",
                             optionen + [("__ohne__", "Ohne KI-Helfer – Schritt für Schritt"),
                                         ("__abbruch__", "Abbrechen")])
    if wahl == "__abbruch__":
        ui.info("Abgebrochen – /einrichten führt dich jederzeit wieder hierher.")
        return None
    if wahl == "__ohne__":
        return ""
    import extlibs
    if not await asyncio.to_thread(lambda: bool(extlibs.enable().get("aktiv"))):
        ui.info("Gemma braucht torch, das fehlt noch – die Einrichtung geht ohne KI-Helfer weiter und richtet es "
                "mit dir ein, danach kannst du wechseln.")
        return ""
    if GH.grundmodell(wahl) is None:
        t = K.HELFER[wahl]
        ui.info(f"📜 {t.titel}: Lizenz {t.lizenz} – {t.lizenz_link}")
        ui.info(f"   {t.dateien[0].name}  ·  {H.gb(t.groesse)}  ·  {K.quelle(t.dateien[0])}")
        los = await ask_confirm(f"{H.gb(t.groesse)} herunterladen?",
                                [("ja", "⬇  Ja, Lizenz gelesen – herunterladen"),
                                 ("nein", "Nein – ohne KI-Helfer weiter")])
        if los != "ja" or not await _modell_teil_laden(t):
            return ""
    import config
    config.update(einrichtungs_helfer=wahl)
    _einrichtung_melden(f"Helfer = {wahl}")
    return wahl


async def run_wizard(nur_offene: bool = False) -> list[str]:
    """Installations-Assistent (/einrichten): prüft, fragt, installiert. Rückgabe: Befehle, die danach laufen sollen.

    Ist ein Gemma-Helfer (mit LoRA) angeboten und gewählt, führt er durch das Gespräch; sonst (oder wenn er
    nicht lädt) der klassische Ablauf. Am Ende werden die Modelle der Motoren angeboten (freiwillig)."""
    import wizard as W

    if not nur_offene:
        from einrichtungshelfer import gemmahelfer as GH
        if GH.angeboten():
            from einrichtungshelfer import gespraech as G
            wahl = await _helfer_waehlen()
            if wahl is None:
                return []
            if wahl:
                try:
                    helfer = await _run_with_status(f"✨ {G.NAME} wacht auf", lambda _s: GH.helfer_bauen(wahl))
                except Exception as e:
                    ui.warn(f"Der {G.NAME} ließ sich nicht laden ({fehlertext.klar(e)}) – es geht ohne KI-Helfer weiter.")
                else:
                    try:
                        return await _helfer_einrichten(helfer)
                    except Exception as e:
                        ui.warn(f"Der {G.NAME} ist gestolpert ({fehlertext.klar(e)}) – es geht ohne KI-Helfer weiter.")

    ui.info("🧰 Ich schaue nach, was auf diesem PC schon da ist …")
    schritte = await asyncio.to_thread(W.check_all)
    ui.wizard_panel(schritte)

    todo = W.offene(schritte)
    if not todo:
        ui.success("Alles installiert – nichts zu tun. ✨")
    for s in todo:
        wahl = await ask_confirm(
            f"{s['titel']} fehlt – jetzt installieren?",
            [("ja", "Ja, mach das für mich"),
             ("nein", "Nein, überspringen"),
             ("__cancel__", "Assistent beenden")])
        if wahl == "__cancel__":
            ui.info("Abgebrochen – /einrichten führt dich jederzeit wieder hierher.")
            return []
        if wahl != "ja":
            continue
        try:
            ergebnis = await _run_with_status(
                s["titel"],
                lambda on_status, _id=s["id"]: W.erledige(_id, on_status))
            ui.success(f"✅ {ergebnis}")
        except Exception as e:
            ui.error(f"Hat nicht geklappt: {fehlertext.klar(e)}")
            ui.info("Du kannst es später mit /einrichten nochmal versuchen.")

    # torch installiert der Nutzer selbst im venv-Fenster (sichtbar, mit pip).
    torch_schritt = next((s for s in schritte if s["id"] == "torch" and not s["ok"]), None)
    if torch_schritt and W._venv_python():
        wahl = await ask_confirm(
            f"{torch_schritt['titel']} fehlt – ein Fenster mit dem venv öffnen? Dort: {torch_schritt['befehl']}",
            [("ja", "Ja, Fenster öffnen"), ("nein", "Nein, später (/venv)")])
        if wahl == "ja":
            try:
                ui.info(f"🪟 venv-Fenster offen – dort eingeben:  {W.venv_fenster()}")
                ui.info("Danach /restart tippen – NemiCLI und Wache starten neu.")
            except Exception as e:
                ui.error(f"Fenster ließ sich nicht öffnen: {fehlertext.klar(e)}")
    elif torch_schritt:
        ui.info(f"torch: erst das venv anlegen lassen, dann /venv – dort {torch_schritt['befehl']}")

    # Sprach-Modell und Krea: Wege zeigen; die Modelle der Motoren auf Wunsch laden.
    fehlt_modell = [s for s in schritte
                    if s["id"] in ("sprachmodell", "bildmodell") and not s["ok"]]
    if fehlt_modell or nur_offene is False:
        ui.wizard_models_panel(W.MODELL_HINWEISE, W.modell_ordner())
    if nur_offene is False:
        await _modelle_anbieten()
    if todo:
        if getattr(sys, "frozen", False) and any(s["id"] in ("venv", "torch", "pakete") for s in todo):
            # torch & Co. aus dem neuen venv greifen erst nach einem Neustart: das bisher
            # eingebundene Python ist in diesem Prozess schon geladen.
            ui.info("Zum Nachsehen danach:  /systemcheck")
            await neu_starten_anbieten("Erst nach einem Neustart nutzen Gedächtnis, Krea und Wache das neue venv "
                                       "neben der exe.")
        else:
            ui.info("Zum Nachsehen, was jetzt läuft:  /systemcheck")
    return []


def _plan_zeigen() -> None:
    daten = plan.daten()
    if daten is not None:
        ui.console.print(ui.plan_panel(daten))
        plan.angezeigt()


def _todo_zeigen() -> None:
    daten = coding.laden() if coding.aktiv() else None
    if daten is not None:
        ui.console.print(ui.todo_panel(daten))


def _coding_beenden() -> None:
    alt = coding.beenden()
    if alt is None:
        ui.info("Der Coding-Assistent war nicht an.")
        return
    ui.success(f"🟦 Coding-Assistent beendet. Die Ablage bleibt im Projekt: {alt / coding.ABLAGE}")
    mitschrift.notiz(f"Coding-Assistent beendet: {alt}")


async def code_befehl(ctx: "Ctx | None" = None, arg: str = "") -> None:
    """/code – Coding-Assistent starten oder Stand zeigen. /codeend schaltet ab."""
    unter = arg.strip()
    if unter.lower() in ("end", "ende", "aus", "stop", "off"):
        _coding_beenden()
        return
    if unter.lower() in ("frei", "vorsicht"):              # eigener Schalter, nur der Nutzer setzt ihn
        import coding as _coding
        import config as _config
        _config.update(**{_coding.FREIGABE_SCHALTER: unter.lower()})
        if unter.lower() == "frei":
            ui.success("🚀 Coding frei: im Projekt arbeitet sie ohne Rückfrage durch – nur die Rote Liste fragt "
                       "(außerhalb des Projekts, Ordner löschen, git push, Downloads, Zeitpläne).")
        else:
            ui.success("🛡 Coding vorsicht: Änderungen und Befehle fragen wie im Arbeitsmodus.")
        return
    if unter.lower() in ("status", "?", ""):
        if not coding.aktiv():
            ui.info("Der Coding-Assistent ist aus. Er startet von selbst bei einer Coding-Aufgabe "
                    "oder mit '/code <aufgabe>'.")
            return
        ui.info(f"🟦 {coding.status_text()}  ({coding.projekt()})")
        _todo_zeigen()
        return
    if ctx is None or getattr(ctx, "backend", None) is None:
        ui.warn("Kein Modell aktiv – wähle eins mit /model.")
        return
    mitschrift.notiz("Coding-Assistent per /code angefordert.")
    async with TURN_LOCK:                # nur ein Zug gleichzeitig – auch neben dem Fenster (/gui)
        await _rauswurf_uebernehmen(ctx)
        if ctx.backend is None:
            return
        vorher = _letzte_nachricht(ctx)
        prompt = f"/code {unter}"
        try:
            await converse(ctx.backend, "[System] Der Nutzer hat den Coding-Assistenten mit /code "
                           f"angefordert. Aufgabe: {unter}\nStarte ihn mit coding_start (Projektordner "
                           "absolut; ist er unklar, frag nach).")
        except Exception as e:
            await _runde_retten(ctx, prompt, vorher)
            ui.error(f"Fehler bei der Antwort: {fehlertext.klar(e)}")
            return
        ctx.current_prompts.append(prompt)
        await _chat_speichern(ctx)
        learn.capture_from_answer(unter, ctx.backend.messages, ctx.current_chat)
        await bibliothekar(ctx.current_chat, erzwingen=_chat_jetzt(ctx))
        memory.release_encoder()
        if ersatzbank.wechsel_offen():       # erst nach dem Speichern
            await _rauswurf_uebernehmen(ctx)


def _do_ollama_pull(name: str, on_status) -> str:
    """Lädt ein Ollama-Modell (blockierend) mit Fortschritts-Meldung."""
    def prog(status: str, completed: int, total: int) -> None:
        if total:
            on_status(f"{status} … {completed * 100 // total}% "
                      f"({_fmt_bytes(completed)}/{_fmt_bytes(total)})")
        else:
            on_status(status or "lädt …")
    for _ in S.ollama_pull(name, prog):
        pass
    return f"{name} geladen"


async def _ollama_pull_and_done(name: str) -> None:
    """Lädt ein Ollama-Modell mit Live-Fortschritt und meldet das Ergebnis."""
    try:
        await _run_with_status(f"lade Ollama-Modell {name}",
                               lambda on_status: _do_ollama_pull(name, on_status))
    except Exception as e:
        ui.error(f"Download fehlgeschlagen: {fehlertext.klar(e)}")
        return
    P._ollama_tags(force=True)                   # Cache auffrischen -> Modell taucht auf
    ui.success(f"🦙 {name} ist da. Wähle es jetzt über /model → Ollama.")


async def _hf_datei_laden(H, repo: str, datei, ordner: Path, nr: int, von: int, revision: str = "main") -> Path:
    """Eine Datei mit Live-Balken laden; Esc hält an (H.Abbruch, die .part-Datei bleibt)."""
    import threading
    stopp = threading.Event()
    st = {"phase": "lade", "erledigt": 0, "tempo": 0.0, "letzt": None}

    def fortschritt(phase: str, erledigt: int, gesamt: int) -> None:
        jetzt = time.monotonic()
        letzt = st["letzt"]
        if phase != st["phase"] or letzt is None:
            st["letzt"] = (jetzt, erledigt)
        elif jetzt - letzt[0] >= 0.5:
            momentan = (erledigt - letzt[1]) / (jetzt - letzt[0])
            st["tempo"] = momentan if not st["tempo"] else 0.7 * st["tempo"] + 0.3 * momentan
            st["letzt"] = (jetzt, erledigt)
        st["phase"], st["erledigt"] = phase, erledigt

    def panel():
        return ui.hf_fortschritt(datei.name, st["phase"], st["erledigt"], datei.groesse, st["tempo"], nr, von)

    task = asyncio.create_task(asyncio.to_thread(H.laden, repo, datei, ordner, fortschritt, stopp,
                                                 revision=revision))
    try:
        with ui.live_view(panel()) as live:
            while not task.done():
                if ui.TUI.consume_abort() if ui.TUI is not None else _esc_pressed():
                    stopp.set()
                live.update(panel())
                await asyncio.wait({task}, timeout=0.25)
    except asyncio.CancelledError:
        stopp.set()
        task.add_done_callback(lambda t: t.exception())
        raise
    return task.result()
