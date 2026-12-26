# Approach Brief

Approach Brief builds a three-day watch report from NASA's Near Earth Object Web Service. It gathers the source records, checks their date and orbiting body, deduplicates events, ranks by miss distance, and highlights the closest and fastest passes. Every object links to its NASA JPL record. The historical view also queries NASA through the same connector.

Approach Brief was built for Fly.io Hack-mas 2026. It runs on a Fly Sprite and uses a Custom API connector named `nasa-neows`. The connector adds the `api_key` query parameter outside the Sprite. The app needs no saved API credentials and uses Python's standard library.

## Run on a Sprite

1. Create a Custom API connector to `https://api.nasa.gov`, using query parameter authentication with the name `api_key` and a NASA API key. Grant it to the demo Sprite only.
2. Copy `app.py` to the Sprite and register an HTTP service on port 8080 running `python3 app.py`.
3. Open the Sprite's web URL. The current brief and historical example use a 30-minute in-memory cache per date window. The Sprite can idle between visits.

Run local tests with `python3 -m unittest -v`. For local live testing, set `NASA_GATEWAY` to a test gateway that already injects the API key.

Distance and speed describe close encounters. The briefing does not estimate impact probabilities or replace official NASA notices.
