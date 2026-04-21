# IIS PM2 Next.js Deployment Guide

This repository contains the setup script and IIS `web.config` required to seamlessly deploy a Next.js application (using NextAuth) behind an IIS Reverse Proxy (Application Request Routing), with PM2 managing the Node.js standalone build process.

## Prerequisites

On the Windows server running IIS, ensure the following are installed:
1. **Node.js** & **npm**
2. **PM2** installed globally (`npm install -g pm2`)
3. **IIS** enabled with the **URL Rewrite** module installed
4. **IIS Application Request Routing (ARR)** module installed
5. **Git** for Windows
6. **Python** (to run the setup script)

## 1. Initial IIS Configuration (Run Once)

Before running the app, IIS must be configured to allow proxying, preserve headers, and allow URL Rewrite to inject the secure headers NextAuth requires.

Open an **Administrator PowerShell** and execute the following commands:

```powershell
# 1. Enable ARR Proxy
%windir%\system32\inetsrv\appcmd.exe set config -section:system.webServer/proxy /enabled:"True" /commit:apphost

# 2. Preserve Host Headers
%windir%\system32\inetsrv\appcmd.exe set config -section:system.webServer/proxy /preserveHostHeader:"True" /commit:apphost

# 3. Disable Response Buffering (Critical for Next.js SSR / Streaming)
%windir%\system32\inetsrv\appcmd.exe set config -section:system.webServer/proxy /responseBufferThreshold:"0" /commit:apphost

# 4. Increase Timeout for slow queries
%windir%\system32\inetsrv\appcmd.exe set config -section:system.webServer/proxy /timeout:"00:05:00" /commit:apphost

# 5. Whitelist NextAuth Forwarded Variables (Prevents 500.50 Error in web.config)
%windir%\system32\inetsrv\appcmd.exe set config -section:system.webServer/rewrite/allowedServerVariables /+[name='HTTP_X_FORWARDED_PROTO'] /commit:apphost
%windir%\system32\inetsrv\appcmd.exe set config -section:system.webServer/rewrite/allowedServerVariables /+[name='HTTP_X_FORWARDED_HOST'] /commit:apphost

# 6. Restart IIS to apply changes
iisreset
```

## 2. Setting Up the Deployment Environment

1. Create a directory for your application on the server (e.g. `C:\inetpub\wwwroot\your-app`).
2. Copy the `setup.py`, `web.config`, and `.env` template into this folder.
3. Configure the `.env` file for your deployment.

### `.env` Configuration
This config is read by `setup.py` to clone the repo and dynamically inject environment variables into the PM2 runtime, fixing NextAuth loopback issues.

```dotenv
GITHUB_REPO=https://github.com/your-org/your-repo.git
BRANCH=main
PERSONAL_ACCESSTOKEN=your_github_pat
ENV=staging
PORT=3001
HOST=your-domain.edu.ph

# NextAuth Secrets
NEXTAUTH_SECRET=your_nextauth_secret
SESSION_SECRET=your_session_secret
```

*Note: `setup.py` automatically derives the `NEXTAUTH_URL` from the `HOST` variable (e.g. `https://your-domain.edu.ph`) and injects it into the PM2 ecosystem.*

## 3. Deploying / Updating the App

Run the Python setup script to automatically pull the latest code, build the standalone Next.js app, copy the required files to the `/dist` directory, and restart the PM2 process.

```powershell
python setup.py
```

### What `setup.py` does:
1. Clones/pulls the selected branch from GitHub.
2. Runs `npm install` and `npm run prod-build`.
3. Copies the Next.js `.next/standalone`, `public`, and static files into `/dist/EdusyncUI`, safely bypassing Windows long-path limitations using `robocopy`.
4. Creates an `ecosystem.config.js` file with all critical Next.js & NextAuth environment variables baked in.
5. Starts/Restarts the app daemon using `pm2`.

## 4. Troubleshooting

**IIS returns 404.4 Not Found or 502 Bad Gateway:**
- Ensure the `PORT` in your `.env` matches the port specified in `web.config` (`http://localhost:3001/{R:1}`).
- Verify PM2 is running the app: `pm2 list`
- Verify ARR proxy is actually enabled via the step 1 appcmd script.

**NextAuth Login Redirects to localhost:3001:**
- This means the IIS outbound rewrite rule is missing from `web.config`. Ensure your `web.config` contains the `<outboundRules>` section rewriting `RESPONSE_LOCATION`.

**`useSession()` data fails to fetch or CSRF errors:**
- This happens when NextAuth thinks it's being served over plain HTTP or the Host header mismatches. Ensure the whitelisting script for `HTTP_X_FORWARDED_PROTO` and `HTTP_X_FORWARDED_HOST` was run without errors.

**Long Path Errors during build (`[WinError 206]`):**
- Handled automatically; `setup.py` uses `robocopy` and `robocopy /MIR` (for cleanup) to bypass `shutil` limitations gracefully.