<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/logo-dark.png">
    <img src="images/logo.png" alt="Filament Tracker" width="420">
  </picture>
</p>

<p align="center"><i>Il consumo di filamento della tua stampante 3D, bobina per bobina, dentro Home Assistant</i></p>

<p align="center">
  <a href="https://github.com/ivhazu/ha-filament-tracker/releases"><img alt="Release" src="https://img.shields.io/github/v/release/ivhazu/ha-filament-tracker?style=flat-square"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/ivhazu/ha-filament-tracker?style=flat-square"></a>
  <img alt="Home Assistant" src="https://img.shields.io/badge/Home%20Assistant-2025.11%2B-41BDF5?style=flat-square&logo=homeassistant&logoColor=white">
  <a href="https://github.com/ivhazu/ha-filament-tracker/actions/workflows/validate.yml"><img alt="Validate" src="https://img.shields.io/github/actions/workflow/status/ivhazu/ha-filament-tracker/validate.yml?branch=main&label=validate&style=flat-square"></a>
  <a href="https://github.com/ivhazu/ha-filament-tracker/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/ivhazu/ha-filament-tracker/tests.yml?branch=main&label=tests&style=flat-square"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=ivhazu&repository=ha-filament-tracker&category=integration"><img alt="Add to Marketplace" src="https://img.shields.io/badge/Add%20to-Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white"></a>
</p>

<p align="center"><a href="README.md">🇬🇧 Read in English</a></p>

Filament Tracker legge il sensore del materiale usato che la tua stampante ha già in Home Assistant e lo scala dalla bobina caricata. Niente Spoolman, niente server in più, niente cloud. È pensato per le stampanti che usano **una bobina alla volta**.

### Cosa serve

Un sensore con la lunghezza di filamento usata, in qualsiasi unità di lunghezza (mm, cm, m...). È sviluppato con una Creality Ender-3 V3 KE e [ha_creality_ws](https://github.com/3dg1luk43/ha_creality_ws), i cui sensori vengono proposti in automatico, ma non dipende da quella. Sono gestiti due tipi di sensore:

- **per stampa**: torna a zero a ogni stampa;
- **cumulativo**: cresce sempre.

Il sensore di stato della stampa è opzionale: indica quando una stampa finisce.

### Installazione

1. Premi **Add to Marketplace** qui sopra, oppure apri **Impostazioni → Marketplace**, usa **Aggiungi da link** e incolla `https://github.com/ivhazu/ha-filament-tracker` (categoria **Integrazione**).
2. Scarica **Filament Tracker** e, se te lo chiede, riavvia Home Assistant.
3. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Filament Tracker*, con la stampante accesa.
4. Nella pagina dell'integrazione, *Aggiungi bobina* per ogni bobina. Se è già iniziata, indica la quantità rimasta ora.
5. Scegli la **Bobina caricata** della stampante. Se non ne scegli una, il consumo non viene scalato da nessuna bobina.

Requisiti: Home Assistant **2025.11** o successivo. Sulle versioni precedenti alla 2026.11 si usa HACS allo stesso modo (repository personalizzato).

### Entità

| Dispositivo | Entità | |
|---|---|---|
| Stampante | Bobina caricata | Da cambiare quando cambi bobina, anche durante una stampa |
| Stampante | Lunghezza / peso ultima stampa | Con ora di fine e bobina negli attributi |
| Bobina | Lunghezza usata | m |
| Bobina | Lunghezza / peso / percentuale rimanente | m, g, % |
| Bobina | Filamento in esaurimento | Attivo alla soglia o sotto |
| Bobina | Bobina nuova | Pulsante: stessa bobina, di nuovo piena |
| Bobina | Correggi peso rimanente | Scrivi i grammi rimasti, per esempio dopo averla pesata |

Durante la stampa i valori si aggiornano circa una volta al minuto, e poi a fine stampa.

### Azioni ed evento

- `filament_tracker.add_usage`: scala filamento usato altrove (`device_id` della bobina, con `length` in m o `weight` in g).
- `filament_tracker.set_remaining`: imposta quanto ne resta (stessi campi).
- Evento `filament_tracker_low_filament`: inviato una sola volta quando una bobina raggiunge la soglia, con `device_id`, `printer`, `spool`, `material`, `remaining_m`, `remaining_g` e `remaining_percent`.

### Esempi

Gli ID delle entità dipendono dai tuoi nomi e dalla lingua: controlla i tuoi.

```yaml
type: entities
title: Filamento
entities:
  - entity: select.ender3v3ke_bobina_caricata
  - entity: sensor.pla_nero_peso_rimanente
  - entity: sensor.pla_nero_lunghezza_rimanente
  - entity: sensor.ender3v3ke_peso_ultima_stampa
  - entity: button.pla_nero_bobina_nuova
```

```yaml
type: gauge
entity: sensor.pla_nero_rimanente
name: PLA nero
needle: true
segments:
  - from: 0
    color: var(--error-color)
  - from: 10
    color: var(--warning-color)
  - from: 25
    color: var(--success-color)
```

Notifica quando una bobina sta finendo:

```yaml
triggers:
  - trigger: event
    event_type: filament_tracker_low_filament
actions:
  - action: notify.send_message
    target:
      entity_id: notify.il_mio_telefono
    data:
      message: >-
        {{ trigger.event.data.spool }}: {{ trigger.event.data.remaining_g }} g
        ({{ trigger.event.data.remaining_m }} m) rimasti.
```

Il sensore della stampante può scrivere centinaia di righe nel database a ogni stampa. A Filament Tracker lo storico non serve, quindi puoi escluderlo (poi riavvia Home Assistant):

```yaml
recorder:
  exclude:
    entities:
      - sensor.ender3v3ke_used_material_length
```

### Come conta

Viene contato solo l'aumento rispetto all'ultimo valore visto, che è salvato insieme alle bobine. Quindi:

- contano anche le stampe interrotte o fallite;
- se spegni la stampante prima che il contatore torni a zero, non si perde nulla;
- se Home Assistant si riavvia durante una stampa, il filamento usato nel frattempo viene contato, una volta sola. Se nel frattempo è partita un'*altra* stampa, una parte può sfuggire;
- il valore trovato alla prima configurazione è un punto di partenza, non un consumo.

Peso = lunghezza × sezione × densità. Densità predefinite (g/cm³): PLA 1.24, PETG 1.27, ABS 1.04, ASA 1.07, TPU 1.21. Un chilo di PLA da 1.75 mm sono circa 335 m.

### Licenza

[MIT](LICENSE)
