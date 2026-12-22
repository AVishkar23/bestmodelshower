# Best Model Today

The best AI model in every category, checked every day.

A GitHub Actions job pulls public rankings, records any change of first place, builds a static site and publishes it to GitHub Pages. There is no server and no database.

## Setup

1. **Settings > Pages > Source:** choose **GitHub Actions**.
2. **Optional:** create a free key at [artificialanalysis.ai](https://artificialanalysis.ai/) and save it under **Settings > Secrets and variables > Actions** as `AA_API_KEY`. This turns on second opinions, voice, transcription, music and speed. Without it, those parts are left out.
3. **Actions > Refresh and publish > Run workflow.**

To use your own domain, add it under **Settings > Pages > Custom domain**.

## Files

| File | What it does |
| --- | --- |
| `fields.py` | The categories, their wording and their sources |
| `artworks.json`, `site/art/` | The museum piece shown for each category |
| `tools/` | One-off scripts that cut out those pictures and build the fonts. The daily job never needs them |
| `update.py` | Fetches today's rankings into `data/` |
| `build.py`, `site/` | Turns `data/` into the site in `dist/` |
| `names.py` | Tidies model names and groups settings of one model |
| `seed_history.py` | One-off: rebuilds past title changes from Arena's archive |

Run it locally: `pip install -r requirements.txt && python update.py && python build.py && python -m http.server -d dist`

## New releases

New models come from [OpenRouter](https://openrouter.ai/models)'s public model list and are shown as Just released until a ranking lists them. Only makers named in `ORG_NAMES` in `fields.py` are included.

## When a source fails

The affected fields keep their last good ranking, with its date. If nothing can be fetched, the job fails, the live site stays as it was and GitHub emails you.

## Data

- [Arena leaderboard dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset), CC BY 4.0. Credit must stay on the site.
- [Artificial Analysis](https://artificialanalysis.ai/) API. Credit must stay on the site. Ask them about redistribution rights before running ads or charging for the site.
- Pictures: [The Met Open Access](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access), public domain works.
- Typefaces: Gloock (condensed and renamed), Instrument Sans and Pinyon Script, SIL Open Font License.
