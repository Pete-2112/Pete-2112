- 👋 Hi, I’m @Pete-2112
- 👀 I’m interested in ...
- 🌱 I’m currently learning ...
- 💞️ I’m looking to collaborate on ...
- 📫 How to reach me ...

<!---
Pete-2112/Pete-2112 is a ✨ special ✨ repository because its `README.md` (this file) appears on your GitHub profile.
You can click the Preview link to take a look at your changes.
--->

---

## 🌮 Halal Catering Opportunity Finder

A single-page web app (`index.html`) that finds **potential catering
opportunities near a restaurant address** — built for halal Mexican
restaurants looking to grow their catering business.

Enter any restaurant address and the app maps the offices, hospitals,
campuses, mosques, and event venues within delivery range, then ranks them
as catering prospects. Mosques and Islamic centers are surfaced first,
because certified-halal Mexican is a rare offering — and that's the edge.

### How it works

Everything runs in the browser — **no API keys, no backend, no build step.**

1. **Geocoding** — the address is turned into coordinates by
   [OpenStreetMap Nominatim](https://nominatim.org/).
2. **Nearby places** — the [Overpass API](https://overpass-api.de/) returns
   real organizations within your chosen radius (1–4 km).
3. **Classification** — each place is sorted into one of five buckets:
   - 🟡 **Halal community** — mosques, Islamic centers (iftars, Eid, gatherings)
   - 🔴 **Hospital / Medical** — large recurring staff orders
   - 🔵 **Office / Corporate** — weekday team lunches
   - 🟣 **Campus** — student orgs and department events
   - 🟢 **Retail / Events** — malls, hotels, conference venues
4. **Output** — a clean opportunity brief with distances, map links, category
   filters, print-to-PDF, and CSV export.

### Run it

Open `index.html` in a browser, or serve the folder:

```bash
python3 -m http.server 8000   # then visit http://localhost:8000
```

### Notes

- Coverage depends on community-maintained OpenStreetMap data, so results are
  approximate — confirm details before outreach.
- Targets are prospects to approach, **not** existing accounts.
- Free public APIs are rate-limited; if a search fails, wait a moment and retry.
