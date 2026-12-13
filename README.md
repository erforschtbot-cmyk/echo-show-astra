# Echo Show 5 · Astra über OpenClaw Voice

Alternative Sprachverarbeitung für einen TECHO5 Echo Show 5. Eindeutige Schaltbefehle bleiben lokal. Für andere Anfragen hört **GPT-6.3 Astra die Originalaufnahme innerhalb einer OpenClaw-Sitzung**. Neben den freigegebenen Agentenwerkzeugen kann es die vom Show angebotenen Funktionen nutzen, etwa Wecker abfragen oder Timer starten. Kein GPT-Live, kein Patch der OpenClaw-Installation. Kein vollständig lokaler Betrieb.

**Für Menschen und aufbauende KIs:** Bei Schritt 1 beginnen. Dieses Repository ersetzt den Sprachweg, nicht die Geräteverwaltung, Firmware oder Sprachausgabe. Es ist für **einen** Show pro Bridge ausgelegt. Getestete Kombination: Linux, OpenClaw 2026.12.10, TECHO5 Show 5 v1.6.74, ChatGPT-OAuth mit Zugriff auf `openai/gpt-6.3-astra`. Andere Versionen vor dem Einsatz prüfen.

## 1. Basis und Sicherheit

- Wer bei null beginnt, folgt zuerst der [Basisanleitung für den Echo Show](https://github.com/erforschtbot-cmyk/echo-dot-jarvis/blob/f0b0901f60c8852cd84c107c1902435b91ad0b58/docs/START-HERE.md). Erst weitermachen, wenn Wakeword, lokales STT, Piper, Geräteverwaltung, Raumzuordnung und reales Schalten am Show funktionieren. Andere Echos behalten ihre bisherigen Endpunkte.
- Vorherige Show-Einstellungen (STT, LLM-URL, Modell), Gateway-Konfiguration und Plugin-Listen privat sichern. Keine Schlüssel ins Repository kopieren. Der Show braucht einen eigenen eindeutigen Bearer unter `device_tokens` → `echo-show-5` in `~/.config/echo-dot-jarvis/proxy.json` (43–128 Zeichen aus Buchstaben, Ziffern, `_` und `-`, Modus 0600). Derselbe Geräteschlüssel bleibt im Show, niemals das Gateway-Token.
- **Nur im isolierten, vertrauenswürdigen Netz betreiben.** HTTP und Wyoming zwischen Show und Bridge sind unverschlüsselt; Wyoming ist nicht authentifiziert. Firewall vor Start auf den Show beschränken, keine Portfreigabe ins Internet. Die IP ordnet nur den Audiopuffer zu. Der Geräteschlüssel identifiziert keine sprechende Person. Wer am Show sprechen kann, kann Agentenwerkzeuge anfordern. Voice-Rechte auf das Nötige begrenzen, Freigaben nicht abschalten. Der Gateway-Bearer ist privilegiert. Das Plugin erhält technische Berechtigungen für Gesprächsdaten und Modellanfragen: Quelltext vor Aktivierung prüfen.
- Audio nicht lokal abgefangener Anfragen wird an OpenAI gesendet. Die Bridge verwendet kurzzeitig RAM und `/dev/shm` (bei Absturz können Dateien zurückbleiben). Die Sitzung speichert die vorläufige Parakeet-Mitschrift samt technischer Kennung und Antworten. Die Mitschrift kann vom Gehörten abweichen. Anbieter-, Protokoll- und Aufbewahrungseinstellungen separat prüfen.

## 2. Host vorbereiten

Gateway und Bridge müssen unter demselben Linux-Benutzer mit gemeinsamem `/dev/shm` laufen. Python 3.10+, Node wie für OpenClaw, systemd-Benutzerdienste. Keine zusätzlichen Python-Pakete für die Bridge; der bestehende Smart-Home-Resolver benötigt seine eigene Umgebung.

```sh
git clone https://github.com/erforschtbot-cmyk/echo-show-astra.git "$HOME/echo-show-astra"
cd "$HOME/echo-show-astra"
python3 -B -m unittest discover -s bridge
node test-hook.cjs
openclaw models list --provider openai
```

Die Offline-Tests verwenden keine echten Geräte. Parakeet muss auf `127.0.0.1:10302` laufen (Wyoming, PCM 16 kHz, 16 Bit, mono). `~/.local/share/alexa-direct` muss `deviceindex.py` und `smarthome_cli.py` enthalten. Standard-Interpreter für den Resolver: `~/.local/share/jarvis-realtime-bridge/.venv/bin/python`. Abweichungen in Schritt 4 eintragen.

## 3. OpenClaw einrichten

`voice` muss als Agent eingerichtet sein. ChatGPT-Anmeldung in OpenClaw und Modellzugriff **für Voice** prüfen. Die Bridge liest keinen Codex-Login. Sie nutzt `https://127.0.0.1:18789/v1/chat/completions`. Voraussetzung: `gateway.http.endpoints.chatCompletions.enabled` ist aktiv, `gateway.tls.certPath` verweist auf ein vertrauenswürdiges Zertifikat für 127.0.0.1, `gateway.auth.token` ist ein Token oder ein dateibasierter JSON-SecretRef in `~/.openclaw/openclaw.json`. Keine TLS-Prüfung abschalten.

Folgende Einstellungen **einzeln in die vorhandene Konfiguration integrieren**, keine Listen ersetzen. Absoluten Pfad anpassen. Falls eine Modell-Zulassungsliste verwendet wird, bisherige Voice-Modelle erhalten. Standardmodell anderer Sitzungen nicht ändern.

```text
plugins.load.paths                                      ergänzen um /ABSOLUT/echo-show-astra/plugin
plugins.allow                                           bei bestehender Positivliste show-voice-audio ergänzen
plugins.entries.show-voice-audio.enabled                true
plugins.entries.show-voice-audio.hooks.allowConversationAccess true
plugins.entries.show-voice-audio.hooks.allowPromptModification true
plugins.entries.show-voice-audio.hooks.allowModelRequest true
agents.entries.voice.models["openai/gpt-6.3-astra"].agentRuntime.id  "openclaw"
```

```sh
openclaw config validate
openclaw plugins inspect show-voice-audio --runtime --json
openclaw plugins reload show-voice-audio
```

`loaded` und `before_model_request` prüfen. Bei blockierter Freigabe den Betreiber einbeziehen. Die eingebettete Laufzeit ist entscheidend: Der [Hook](https://docs.openclaw.ai/plugins/hooks/prompt-and-session#final-model-request-policy) benötigt den strukturierten Request, nicht nur einen CLI-Prompt. Die Bridge wählt `agent:voice:echo-show-5` und Astra bei jeder Anfrage explizit. Nach der ersten Anfrage kann die Sitzung in der Oberfläche benannt und angeheftet werden. Verlauf, Komprimierung und Reset-Regeln verwaltet OpenClaw. Lokale Schaltungen erscheinen nicht automatisch darin.

## 4. Bridge starten und nur den Show umstellen

`~/.config/echo-dot-jarvis/astra.env` mit der **LAN-Adresse des Hosts** anlegen. Beispiel (Platzhalter ersetzen, keine Shell-Variablen in Pfaden):

```ini
SHOW_BIND=HOST_LAN_IP
# JARVIS_SMARTHOME_DIR=/absoluter/pfad/alexa-direct
# JARVIS_SMARTHOME_PY=/absoluter/pfad/venv/bin/python
```

```sh
cd "$HOME/echo-show-astra"
mkdir -p ~/.config/systemd/user
install -m 0644 echo-show-astra.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now echo-show-astra.service
systemctl --user status echo-show-astra.service
```

Bei Startfehlern nicht umstellen. Im TECHO5-Direktmodus des Shows STT auf `HOST_LAN_IP:10314`, LLM-Basis auf `http://HOST_LAN_IP:18794/v1`, Modell auf `openclaw/voice` setzen. Geräteschlüssel, Wakeword und Piper beibehalten. Beide Endpunkte gemeinsam ändern. Keine Änderungen an anderen Sprachgeräten.

## 5. Abnahme

`journalctl --user -u echo-show-astra -f -o cat` öffnen und in OpenClaw die Voice-Sitzung prüfen.

1. Rechenfrage stellen. `voice audio hook=` mit Zahl und `show voice audio` erwarten. Die Zahl ist die Anzahl der Werkzeugdefinitionen im Modellaufruf, kein Ausführungsnachweis. Bei `missing` Hook, Modell und Sitzung prüfen.
2. Eine Fantasiezahl nennen und später erneut abfragen. Ein freigegebenes OpenClaw-Werkzeug wie `session_status` anfordern; Aufruf und Ergebnis in der Sitzung kontrollieren.
3. „Welche Wecker sind eingestellt?“ mit der Anzeige vergleichen. `echo calls`, `echo results` und abschließende Antwort prüfen. Einen kurzen Testtimer nur nach Zustimmung starten und am Show kontrollieren. Bei Zeitüberschreitung zuerst am Gerät nachsehen, nicht blind wiederholen.
4. Freigegebenes Testlicht schalten, tatsächlichen Zustand prüfen und Ausgangszustand wiederherstellen. `local switch answered` bedeutet ohne Modellaufruf. Auch Statusfrage und normalen Dialog testen.

## Ablauf und Grenzen

`bridge/audio.py` reicht Wyoming an Parakeet weiter und puffert eine Aufnahme kurz. `relay.py` prüft den Geräteschlüssel und schnelle lokale Befehle. `voice_session.py` koppelt die Anfrage mit einer zufälligen Kennung an eine temporäre WAV. `plugin/index.js` ersetzt den aktuellen Marker samt Mitschrift vor dem Modellversand durch Audio und einen kurzen Hinweis. Kein durchgehender Live-Stream. Leeres STT kann die Anfrage schon in der Firmware beenden.

`device_tools.py` reicht die pro Anfrage angebotenen Funktionen mit Präfix `echo_` an OpenClaw. Nur angebotene Aufrufe gehen unter ihrem ursprünglichen Namen an den Show. Die Firmware führt sie aus. Ergebnisse müssen zu den offenen IDs passen und gehen ohne erneutes Audio in dieselbe Sitzung. Nur eine offene Geräteaktion pro Bridge-Runde, mehrere Aufrufe pro Antwort möglich. Nach 60 Sekunden verfällt die Zuordnung; der Schutz vor Wiederholungen ist nicht dauerhaft über Neustarts. Nicht jede Firmware bietet dieselben Werkzeuge. Dies ist keine Garantie für alle Funktionen der Basisversion, insbesondere eigene Erinnerungs- und Bildsteuerungs-Sonderwege. Bei Anbieterlimits, fehlendem Audio oder unklarem Status keine automatische erneute Schaltung veranlassen.

## Rückweg

Zuerst die gesicherten Show-Endpunkte und das Modell wiederherstellen und testen. Dann `systemctl --user disable --now echo-show-astra.service`. Nur die für diese Variante ergänzten Plugin- und Voice-Einstellungen zurücknehmen, Konfiguration validieren und Plugin-Status prüfen. Die lokale Basisinstallation bleibt getrennt.
