# Sellbird (Ollama) su umbrelOS

Cold email che "pensa" con Ollama Cloud e si collega a Hermes Agent. Cosa cambia rispetto all'originale: [FORK.md](../FORK.md).

I comandi qui sotto vanno nel **terminale di Umbrel** (Impostazioni → Impostazioni avanzate → Terminale), non sul tuo computer. Non incollare chiavi o token in chat, issue o screenshot.

## 1. Installazione e aggiornamenti

1. App Store di Umbrel → menu in alto a destra → **Community App Stores** → aggiungi `https://github.com/tombino104/tombino104-store`.
2. Installa **Sellbird (Ollama)**.
3. Gli aggiornamenti compaiono nell'App Store: si installano con **Aggiorna**.

## 2. Sbloccare la dashboard

Apri l'app. La schermata **Dashboard locked** chiede il token:

```bash
cat ~/umbrel/app-data/tombino104-sellbird/data/state/data/dashboard-token
```

Incollalo e premi **Unlock**. Il browser lo ricorda: non serve rifarlo.

- In alternativa apri `http://umbrel.local:8483/#token=IL_TUO_TOKEN`.
- `umbrel.local:8483` e l'indirizzo IP sono due siti diversi per il browser: il token va inserito una volta per ognuno.
- Per **dimenticarlo** su un browser: cancella i dati del sito per quell'indirizzo.
- Per **cambiarlo** (se qualcuno lo ha visto): elimina il file, riavvia l'app, leggi quello nuovo.

```bash
rm ~/umbrel/app-data/tombino104-sellbird/data/state/data/dashboard-token
```

## 3. Ollama Cloud

1. Crea una chiave su <https://ollama.com/settings/keys>.
2. Salvala (il comando la chiede senza mostrarla), poi riavvia l'app:

```bash
read -rsp "Chiave Ollama: " K && echo "OLLAMA_API_KEY=$K" > ~/umbrel/app-data/tombino104-sellbird/data/sellbird.env
```

3. Il pay as you go non ha abbonamento: si compra credito in <https://ollama.com/settings/billing>. Prezzi: <https://ollama.com/pricing>. Senza credito è probabile che i modelli cloud non rispondano (non verificato): la dashboard funziona comunque, la scrittura delle email no.

### Modello e limite di spesa

File `~/umbrel/app-data/tombino104-sellbird/data/state/sellbird.yaml`, sezione `brain`:

| Voce | Predefinito | Significato |
| --- | --- | --- |
| `provider` | `ollama` | |
| `model` | `gpt-oss:120b` | Modello usato |
| `max_daily_usd` | `1.0` | Dollari in circa 24 ore, contando **tutto** l'account Ollama. `0` = nessun limite |
| `base_url` | vuoto | Vuoto = Ollama Cloud. Altrimenti l'indirizzo di un'API compatibile OpenAI, che finisce con `/v1` |

Riavvia l'app dopo le modifiche.

Per provare **gratis** si può indicare in `base_url` un Ollama sul server e in `model` un modello piccolo già scaricato. È più lento e scrive peggio; questa configurazione su Umbrel non è ancora stata provata.

## 4. Primo avvio

Completa le schermate in **Set up** (la tua attività, la casella email), poi avvia Sellbird. Di base non parte nulla senza la tua approvazione.

Su Umbrel usa una casella **SMTP**: l'accesso con Gmail o Microsoft 365 si aspetta che l'app giri sul tuo computer. Su `http` i pulsanti "copia" possono non funzionare.

## 5. Hermes Agent

1. In Sellbird apri **Set up → Your agent**. Nel riquadro **Connect Hermes Agent** premi **Copy commands**.
2. In Umbrel apri Impostazioni → Impostazioni avanzate → Terminale, scegli **Hermes Agent**, incolla e premi Invio.
3. Nella chat di Hermes scrivi `/reload mcp`, poi chiedigli: «Cosa c'è da fare in Sellbird?».

Ricaricando la pagina **Your agent** deve comparire **Connected**. I due comandi contengono il token dell'agente: non incollarli in chat.

Se **Copy commands** non copia, premi **Show token** e copia a mano. Se il terminale risponde che `hermes` non esiste, controlla di aver scelto l'app Hermes Agent. Se Hermes non vede Sellbird dopo `/reload mcp`, riavvia l'app Hermes Agent.

Hermes può leggere, preparare alcune bozze e proposte, spostare i contatti nella pipeline e mettere in pausa. **Non** può approvare, inviare, riprendere dopo una pausa, avviare una ricerca, cambiare impostazioni o cancellare.

## 6. Problemi

| Cosa vedi | Cosa fare |
| --- | --- |
| **Offline** / "can't reach the server" | Aggiorna l'app (corretto dalla 2026.12.5.1), ricarica la pagina. Se resta, controlla di aver fatto l'accesso a Umbrel e guarda i log. |
| "can't reach the server" solo in alcune schermate (es. **Your agent**) | Database rimasto a metà al primo avvio: aggiorna alla 2026.12.5.2, si ripara da solo. |
| **Dashboard locked** | Incolla il token (punto 2). |
| **Failed to start** | Leggi il messaggio; controlla chiave Ollama, credito e Set up, poi i log. |
| Modello non trovato | Controlla `brain.model` e `brain.base_url`. |
| Limite o credito esaurito | Controlla il credito su Ollama e `max_daily_usd`. |
| L'app non si aggiorna | La versione nuova arriva col controllo giornaliero dello store. |

I log sono nelle opzioni dell'app in Umbrel. Contengono il link con il token: **cancellalo prima di condividerli**.

## 7. Sicurezza

- Davanti alla dashboard restano il login di Umbrel e il token di Sellbird.
- Il token resta salvato nel browser: non farlo su un computer condiviso.
- Per funzionare dietro Umbrel, l'inoltro riscrive l'indirizzo della richiesta, quindi manca il controllo di Sellbird contro il "DNS rebinding".
- Gli altri container del server possono raggiungere le porte dell'app, ma senza token vengono rifiutati.
- I link di accesso per il pannello browser dell'agente sono disattivati.

## 8. Dove stanno i file

Tutto in `~/umbrel/app-data/tombino104-sellbird/data/`:

| File | Contenuto |
| --- | --- |
| `sellbird.env` | Chiave Ollama |
| `state/sellbird.yaml` | Configurazione |
| `state/data/` | Database e token |
| `state/prompts/`, `state/skills/` | Testi usati da Sellbird, modificabili |

**Disinstallare l'app cancella questi dati.**

## Non ancora provato

Una chiamata vera a Ollama Cloud, il collegamento di Hermes su Umbrel (i comandi sono ricavati dal codice di Hermes, non eseguiti), la qualità delle email col modello scelto e l'unione automatica di una nuova release dell'originale.
