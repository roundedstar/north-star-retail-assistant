# Northstar portfolio showcase

A lightweight, standalone English-language case study for the Northstar Retail Store Operations Assistant. It is plain HTML and CSS and is independent of the `frontend/` Next.js app and backend.

## Preview locally

From the repository root, start a static server:

```sh
python3 -m http.server 8080 --directory showcase
```

Then open <http://localhost:8080>. No build step or runtime dependencies are needed. The page uses system fallbacks if its optional Google Fonts cannot load.

To run the assistant itself, follow the setup and local-run instructions in the [project README](https://github.com/roundedstar/north-star-retail-assistant/blob/main/README.md). The assistant is not hosted by this showcase.

## Product screenshots to capture

The repository does not currently contain screenshots of the running product. The showcase marks both spaces as **Product screenshot needed** rather than drawing a mock interface or presenting the concept illustration as the app.

Please capture these two views from the running local demo, using fictional content only:

1. `showcase/images/associate-answer.png` — the associate chat showing a question, the generated answer, and its expanded source citation with title, section, version, and effective date.
2. `showcase/images/knowledge-library.png` — the Knowledge Management library showing document upload, a document's version/effective date/status metadata, and replace plus activate/deactivate controls.

Once genuine screenshots are available, replace the corresponding placeholder in `index.html` with an `<img>` using descriptive alternative text. Do not include credentials, real company documents, or personal/customer information in the captures.

## Deploy to GitHub Pages

The workflow at `.github/workflows/pages.yml` publishes only this directory when changes reach `main`, and can also be started manually from the Actions tab. It uses GitHub's Pages artifact and deployment actions. A pull request alone does not publish the site.

The repository owner must enable **Settings → Pages → Build and deployment → Source: GitHub Actions**. The workflow does not change repository settings or visibility. The page uses relative local links and root-independent assets, so it works at a project site path such as `https://<owner>.github.io/<repository>/`.

## Content boundaries

Northstar Apparel, its policies, and retrieval evaluation examples are fictional. No real interviews, deployments, accuracy claims, customer evidence, or business outcomes are represented. The underlying assistant is a local demo; its backend and Knowledge Management routes have no authentication or authorization and must not be exposed to a public network as-is.
