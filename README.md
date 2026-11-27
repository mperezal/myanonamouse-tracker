# MyAnonaMouse — búsqueda y descarga (.torrent)

Clon del programa `proyectos-generales/torrents/`, adaptado al tracker privado
https://www.myanonamouse.net/ (audiobooks / ebooks / musicology / radio).

Stdlib-only Python CLI (sin dependencias — funciona en cualquier Python 3.10+,
incluido el NAS). Usa **solo la API JSON oficial de MAM** con cookie `mam_id`:

- Búsqueda: `GET /tor/js/loadSearchJSONbasic.php`
- Estado/cuenta: `GET /jsonLoad.php`
- Descarga: `GET /tor/download.php/<dl-hash>` o `?tid=<id>` (con la misma cookie)

## Regla importante de MAM (1.7 — bots y scraping)

MAM prohíbe automatizar el login con usuario/clave y el scraping de la web.
Lo único permitido es:

1. Crear la sesión **a mano en el navegador** (Preferences → Security).
2. Usar esa `mam_id` en este script, que solo llama a los endpoints de la API.

Por eso este programa **nunca te pedirá tu email/clave de MAM** y no hay código
de login en `mam/`. Si ves `MAM_USER` / `MAM_PASSWORD` en `nas/.env`, es el
método antiguo: no lo uses para scripts, consigue una `mam_id` como se explica
abajo. Una sesión por herramienta (no reutilices la de Prowlarr/seedbox).

## Cómo conseguir tu `mam_id` (5 pasos, en el navegador)

No me pegues tu `mam_id` en el chat. Guárdala solo en tu `nas/.env` o variable
de entorno.

1. Entra a https://www.myanonamouse.net/ con tu usuario y clave (en el navegador,
   como siempre).
2. Arriba a la derecha: **Preferences → Security** (o `My Prefs → Security`).
3. Abajo del todo verás **Create session** / **Create API session**:
   - **IP / ASN**: pon la IP pública del equipo que ejecutará el script.
     Averíguala con `curl icanhazip.com` desde ese equipo (NAS, seedbox, VPN).
     Si tu IP cambia a menudo, elige `ASN` en vez de IP fija.
   - **Dynamic Seedbox**: déjalo en `No` salvo que MAM te lo pida para seedbox.
   - **Label**: p. ej. `mam-cli-NAS`.
4. Pulsa crear y copia el valor **`mam_id`** (cadena larga; si termina en `%3D`,
   el script lo convierte a `=` solo).
5. Expórtala sin guardarla en el repo:

```bash
export MAM_SESSION="pega-aqui-tu-mam_id"
# opcional: base alternativa
export MAM_BASE_URL="https://www.myanonamouse.net"
```

Para el NAS, añádela a `nas/.env` (no versionado): `MAM_SESSION=...`.
El script también acepta `--session <mam_id>` y rota la cookie a
`~/.cache/mam/state.json` (o `$MAM_STATE_FILE`) cuando MAM la renueva.

## Quick start

```bash
cd proyectos-generales/myanonamouse-tracker
python3 -m mam test                                  # verifica tu mam_id
python3 -m mam search "dune" --cat ebooks             # buscar
python3 -m mam info 1                                # detalle del nº 1
python3 -m mam get 1 -o ~/dl                         # baja el .torrent nº 1
python3 -m mam save 1 2 3                            # baja varios a para-miguel/
```

Enviar el .torrent descargado a tu cliente:

```bash
python3 -m mam send 1 --to qb --url http://NAS:8080 --user admin --password xxx
python3 -m mam send 1 --to tr --url http://NAS:9091/transmission/rpc
```

URLs/claves también por env: `QB_URL QB_USER QB_PASS QB_SAVEPATH`,
`TR_URL TR_USER TR_PASS TR_DIR`.

## Flujo completo (buscar → guardar → añadir al NAS)

Igual que en `torrents/`:

```bash
cd proyectos-generales/myanonamouse-tracker
python3 -m mam search "la vida es bella" --cat audiobooks
python3 -m mam save 1
```

`save` crea **un `.torrent` por resultado** en `para-miguel/`
(`save 1 2 3` para varios, `-o DIR` para otra carpeta). Esa carpeta está también
en el NAS (`/volume1/docker/opencode2/proyectos-generales/myanonamouse-tracker/para-miguel/`):
súbelo al descargador con "añadir torrent" (MAM es tracker privado: no hay
magnets públicos, siempre es `.torrent` + tu cuenta haciendo seed).

Ojo: MAM exige seed 72 h por torrent (H&R). Vigila tu ratio en la web.

## Más opciones

```bash
python3 -m mam search "asimov" --cat audiobooks --sort seeders --limit 25
python3 -m mam search "python" --cat ebooks --fl-only        # solo freeleech
python3 -m mam search "dune" --cat all --active-only         # sin muertos
python3 -m mam search "le guin" --offset 25                 # página siguiente
```

Los resultados se guardan (`~/.cache/mam/last.json`), así `info/get/send` usan
los números del último `search`. Caché separada de `torrents/`.

Categorías: `all, audiobooks, ebooks, music, radio`.
Sort: `default, seeders, newest, oldest, size, snatched, title`.

## Estructura

```
myanonamouse-tracker/
  mam/
    __main__.py   # CLI (test/search/info/get/save/send)
    api.py        # search + download contra la API JSON de MAM
    base.py       # sesión mam_id, HTTP stdlib, tamaños
    clients.py    # envío de .torrent a qBittorrent / Transmission
    store.py      # recuerda el último search
  para-miguel/    # destino de `save` (.torrent)
  pyproject.toml
```

Solo se descargan contenidos con derechos. MAM rota la `mam_id` cada cierto
tiempo: si `test` falla, crea una sesión nueva en Preferences → Security.
