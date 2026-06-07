# Cloudflare Pages Deployment

Alternative deployment target for one-click-travel generated HTML pages.

## Prerequisites

```bash
# Install Wrangler CLI
npm install -g wrangler

# Login to Cloudflare
wrangler login
```

## Usage

```bash
python scripts/deploy_cloudflare.py --html output/chengdu-travel.html --project-name chengdu-travel
```

## How It Works

1. Copies the generated HTML to `output/cloudflare/<project-name>/index.html`
2. Runs `wrangler pages deploy <publish-dir> --project-name <name>`
3. Returns the public `*.pages.dev` URL

## First-time Setup

On first deploy, Wrangler will create a new Cloudflare Pages project automatically.
You can also create it manually via the Cloudflare Dashboard.

## EdgeOne vs Cloudflare Comparison

| Feature | EdgeOne | Cloudflare Pages |
|---------|---------|-----------------|
| CLI | `edgeone` | `wrangler` |
| Free tier | Limited | Yes (500 builds/month) |
| Custom domain | Requires EdgeOne DNS | Free *.pages.dev or custom domain |
| Token preview URL | Yes (expires) | No (permanent per deploy) |
| Chinese mainland | Yes (EdgeOne nodes in China) | No direct mainland access |

## Troubleshooting

- **"not logged in"**: Run `wrangler login` and complete browser auth
- **"project not found"**: Run with `--branch` or create project manually in dashboard
- **"unauthorized"**: Check wrangler authentication status with `wrangler whoami`
