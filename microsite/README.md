# LarnTorHa microsite

Static bilingual presentation for the hackathon submission. It is intentionally separate from the live Next.js/FastAPI application, so presentation edits cannot break the demo.

## Structure

- `site/index.html` — one-page presentation shell and the live-demo handoff after slide 6
- `site/styles.css` — LarnTorHa red/cream theme, responsive layout
- `site/app.js` — TH/EN switch, slide navigation, keyboard arrows
- `site/img/slides/` — six web-optimised slides supplied by the team
- `tools/images.mjs` — regenerates slide and brand WebP files with `sharp`
- `tools/fonts.mjs` — copies the self-hosted fonts generated for the main site
- `tests/smoke.cjs` — Playwright check for all slides, both languages, the exact demo link, missing assets and horizontal overflow
- `../infra/deploy/microsite.yaml` — private S3 origin + CloudFront OAC and HTTPS distribution

## Run locally

From the repository root:

```powershell
python -m http.server 4173 --bind 127.0.0.1 --directory microsite/site
```

Then open <http://127.0.0.1:4173>.

## Important links

- Live demo: <https://la-9f0c86215a594b23b4c8d9bb2ea44061.ecs.ap-southeast-1.on.aws/demo>
- The microsite deployment URL is the `SiteUrl` output of the `larntorha-microsite` CloudFormation stack.

All people, phone numbers, calls and health information used by the demo are fictional seed data.
