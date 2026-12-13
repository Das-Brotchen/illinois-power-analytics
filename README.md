# CyberGIS Dashboard

A web app for exploring the power plants of Illinois on a map: what fuel they use, how large they are, who owns them and roughly how much CO₂ they emit. It is for students, researchers, policymakers and anyone curious who wants plant-level information in one place.

I built it by directing [Claude Code](https://claude.com/claude-code).

## What you can do

- Filter the map by fuel type, capacity and other measures, or search for a plant by name.
- Click the map to show only the plants within a chosen radius, or group plants by owner.
- Click a plant to compare its emissions with a solar replacement.
- View county CO₂ intensity, and zoom in to see each plant's generation from 2013 to 2019.
- See statewide statistics, trends, rankings and simple what-if scenarios.
- Estimate the emissions of a new data center.
- Export the plant data as CSV or GeoJSON.

Emissions are estimates based on typical emission factors for each fuel, not measurements. Plant data is from 2019 and earlier.

## Run it

You need [uv](https://docs.astral.sh/uv/), PostgreSQL with the [PostGIS](https://postgis.net/) extension, and an internet connection. These database commands are for Linux; replace `your-password` with your own.

```bash
sudo -u postgres psql -c "CREATE ROLE cybergis LOGIN PASSWORD 'your-password'"
sudo -u postgres createdb -O cybergis cybergis
sudo -u postgres psql -d cybergis -c "CREATE EXTENSION postgis"
```

Then, from the project folder:

```bash
uv sync
echo "DATABASE_URL=postgresql+psycopg2://cybergis:your-password@localhost:5432/cybergis" > .env
uv run python -m scripts.bootstrap_database   # creates tables and imports the data
uv run uvicorn app.main:app
```

Open http://localhost:8000. Run the tests with `uv run pytest`.

**Optional:** the forest carbon-sink estimate on the Stats page needs a Google Earth Engine account. Run `uv run earthengine authenticate` and add `GEE_PROJECT_ID=your-project-id` to `.env`.

To put it on a server, see [DEPLOYMENT.md](DEPLOYMENT.md).

## Built with

Python, FastAPI, PostgreSQL + PostGIS, SQLAlchemy and GeoAlchemy2, scikit-learn, and plain HTML and JavaScript with Leaflet.

## Data and license

Power plant data: [WRI Global Power Plant Database](https://github.com/wri/global-power-plant-database), CC BY 4.0. The code is under the [MIT License](LICENSE); the data keeps its own terms.
