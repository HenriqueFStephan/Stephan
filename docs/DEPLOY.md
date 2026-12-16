# Deploy — steps that need your accounts

The agent cannot log into GitHub or AWS, and it must not copy tokens from another project.

## 1. Create the GitHub repository

1. Open https://github.com/new
2. Name: `Stephan` (owner `HenriqueFStephan`,)
3. Do not add a README
4. From this folder:

```powershell
git init
git add .
git commit -m "Initial shell: frontend, backend, studio, and deploy wiring"
git branch -M main
git remote add origin https://github.com/HenriqueFStephan/Stephan.git
git push -u origin main
```

Use a GitHub personal access token if Git asks for a password.

## 2. Deploy to Lightsail

The site and the API both run on the São Paulo Lightsail instance behind `https://stephan.net.br`. `.github/workflows/deploy-lightsail.yml` builds the Angular site and copies it, with the API, to the instance when `frontend/**` or `backend/**` lands on `main`. See `docs/workflows/deploy-lightsail.md`.

GitHub → `Stephan` → **Settings** → **Secrets and variables** → **Actions** → New secret:

| Secret | Value |
|--------|--------|
| `LIGHTSAIL_HOST` | the instance address |
| `LIGHTSAIL_SSH_KEY` | the `stephan-deploy` private key |
| `CURSOR_API_KEY` | from https://cursor.com/dashboard?tab=integrations |

`GITHUB_TOKEN` is provided by Actions. Do not create it.

Install the Cursor GitHub App on this repository from the same integrations page. Without it, the weekly report and the issue solver cannot open cloud agents.

## 3. Check

Open https://stephan.net.br. The home card should say the connection is ok. `/studio` should load the same page inside a frame with the note panel (localhost skips the gate; production asks for `STUDIO_ACCESS_TOKEN`).