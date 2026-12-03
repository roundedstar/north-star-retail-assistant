# Northstar portfolio showcase

A lightweight, standalone English-language case study for the Northstar Retail Store Operations Assistant. It is plain HTML and CSS and is independent of the `frontend/` Next.js app and backend.

## Preview locally

From the repository root, start a static server:

```sh
python3 -m http.server 8080 --directory showcase
```

Then open <http://localhost:8080>. No build step or runtime dependencies are needed. The page uses system fallbacks if its optional Google Fonts cannot load.

To run the assistant itself, follow the setup and local-run instructions in the [project README](https://github.com/roundedstar/north-star-retail-assistant/blob/main/README.md). The assistant is not hosted by this showcase.

## Product screenshots

The showcase uses the supplied screenshots of the running local demo:

- `images/associate-qa.png` shows an associate asking about damaged stock, the generated answer, and its source citations.
- `images/knowledge-management.png` shows the document library, upload controls, version/effective-date/status metadata, indexing status, and replace/activate controls.

Both screenshots show illustrative policies and sample data developed for this industry-informed demo. The images open at full size when selected; descriptive alt text is included for assistive technology. Do not add credentials, real company documents, or personal/customer information to future captures.

## Deploy to GitHub Pages

The workflow at `.github/workflows/pages.yml` publishes only this directory when changes reach `main`, and can also be started manually from the Actions tab. It uses GitHub's Pages artifact and deployment actions. A pull request alone does not publish the site.

The repository owner must enable **Settings → Pages → Build and deployment → Source: GitHub Actions**. The workflow does not change repository settings or visibility. The page uses relative local links and root-independent assets, so it works at a project site path such as `https://<owner>.github.io/<repository>/`.

## Content boundaries

Northstar Apparel, its policies, and retrieval evaluation examples are fictional. No real interviews, deployments, accuracy claims, customer evidence, or business outcomes are represented. The underlying assistant is a local demo; its backend and Knowledge Management routes have no authentication or authorization and must not be exposed to a public network as-is.
