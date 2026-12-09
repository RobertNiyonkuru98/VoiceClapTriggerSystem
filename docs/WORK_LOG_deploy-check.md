# Work log: post-deploy check (`ci/deploy-healthcheck`)

**What:** `.github/workflows/deploy.yml` + `scripts/wait_for_deploy.py`. After CI passes on `main` it waits until
the backend on Render is (1) running the commit that was just pushed and (2) able to reach its database.
It can also be run by hand (Actions > deploy-check > Run workflow).

**How it knows the new version is live:** `GET /` now includes `"commit"` (Render's `RENDER_GIT_COMMIT`). A bare
"status: running" would also pass on the OLD version during a rollout, so the script compares commits.
**Database probe:** a login with wrong credentials. 401 = the users table was queried; 5xx = database problem.
(Each run adds one "failed login" line to the admin System Logs.)

**Setup you may want (optional)**
- Secret `RENDER_DEPLOY_HOOK_URL` (Render > service > Settings > Deploy Hook): lets the workflow trigger the deploy.
  Without it the workflow only waits, which is right when Render's auto-deploy is on.
- Repository variable `BACKEND_URL` to override the default `https://mteas-backend.onrender.com`.
- The workflow only runs for CI runs on `main`. If Render deploys another branch, change `branches:` in `deploy.yml`.

**Heads-up, not changed:** `render.yaml` still names the database `mteas-db`; your new one is `mteasdb`. If you ever
re-sync the Blueprint, Render may try to create a separate `mteas-db`. Rename it in `render.yaml` to match, or leave the
service's `DATABASE_URL` as set in the dashboard.

**Verified:** against the live service: plain health check passes (exit 0); asking for a commit the old version cannot
report keeps failing and exits 1 at timeout; 52 backend tests pass; both workflow files parse as YAML.
**Not verified:** the workflow itself has not run on GitHub yet (it needs a merge to `main`), and `RENDER_GIT_COMMIT`
being populated is Render's documented behaviour but not yet observed on this service.
