# Frontend deployment on a VDS

This guide deploys only the React/Vite frontend. Backend and AI installation are covered by the backend/agent deployment work and must be ready before the end-to-end checks below.

## Assumptions

- Ubuntu 22.04 VDS with a `deploy` user and sudo access.
- The repository checkout is at `/var/www/lispolis/site`; the Nginx config serves `/var/www/lispolis/site/dist`.
- Node.js 22 is installed for the `deploy` user through `nvm`. The repository uses Vite 8, whose current engine requirement is `^20.19.0 || >=22.12.0`; Node 18 is not sufficient to build this frontend.
- Nginx serves the built frontend on port 80. The agreed user-test deployment is HTTP by VDS IP.
- Shop API is listening on `127.0.0.1:8000`; the backend can reach the agent on `127.0.0.1:8001`.
- The browser uses the same origin for the frontend and API (`/api/v1`), so this setup does not require CORS headers.

Keep SSH reachable when adjusting UFW. For this same-origin setup, expose port 80 publicly and keep API/agent ports 8000/8001 bound to loopback or otherwise restricted unless the team explicitly approves external access.

## 1. Check backend and agent readiness

Run these checks on the VDS before deploying the frontend. If either service is not healthy, stop and coordinate with its owner.

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8001/health
```

Both should return the expected healthy response, for example `{"status":"ok"}`.

## 2. Build the frontend

Run the commands as the `deploy` user (not with `sudo npm`). Make sure the checkout is at the path used by the Nginx config.

```bash
cd /var/www/lispolis/site
nvm install 22
nvm use 22
node --version
npm ci
VITE_API_BASE_URL=/api/v1 npm run build
```

The build creates `dist/`. `VITE_API_BASE_URL` is compiled into the frontend bundle; keep it relative as `/api/v1` so requests go through the same-origin Nginx proxy. Node is needed for building, not for serving the resulting static files.

If the 1 GB VDS runs out of memory during the build, add swap or build on a workstation/CI with Node 22 and copy the resulting `dist/` to the same server path.

## 3. Install and enable Nginx

Install Nginx if it is not already installed:

```bash
sudo apt update
sudo apt install -y nginx
```

Install the repository config and enable the site:

```bash
sudo install -m 0644 deploy/nginx/lispolis.conf /etc/nginx/sites-available/lispolis
sudo ln -sfn /etc/nginx/sites-available/lispolis /etc/nginx/sites-enabled/lispolis
```

The config uses `default_server` because the VDS IP is not known in the repository. If Ubuntu's packaged default site is enabled, disable that site to avoid a duplicate default server on port 80. Then validate and reload Nginx:

```bash
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

Ensure the VDS firewall/provider firewall permits inbound TCP port 80. Do not expose ports 8000/8001 publicly just to make the frontend proxy work; Nginx proxies API requests locally.

## 4. Smoke checks

On the VDS:

```bash
curl -fsSI http://127.0.0.1/
curl -fsSI http://127.0.0.1/cart
curl -fsS http://127.0.0.1/api/v1/products
```

From a browser or another host, open `http://<VDS_IP>/` and verify the API proxy at `http://<VDS_IP>/api/v1/products`. A direct page load or refresh on `/cart` should return the SPA rather than an Nginx 404.

For Nginx logs:

```bash
sudo tail -f /var/log/nginx/lispolis.access.log /var/log/nginx/lispolis.error.log
```

## 5. Joint end-to-end verification

After the smoke checks pass, run these with the frontend and backend owners and record the results:

1. Open the catalog and load products.
2. Add a product to the cart and confirm the cart is synchronized with the Shop API.
3. Complete checkout and confirm a policy is returned.
4. In the admin panel, submit a claim and verify the verdict and clause citation.
5. Confirm useful behavior when the API is unavailable and check that expected flows do not produce HTTP 500 errors or timeouts.

The VDS deployment does not complete the later migration to the mentor's server; that remains a separate follow-up task.
