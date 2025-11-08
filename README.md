# Cloudflare Worker Bot

Automated tool to deploy Cloudflare Workers with OAuth authentication. Creates a worker, uploads the worker.js file, sets up UUID and PROXY_IP secrets, and deploys everything automatically.

## Features

- ✅ **OAuth Authentication** - Secure login using Cloudflare OAuth (no API tokens needed)
- ✅ **Fully Automated** - Downloads files, creates worker, configures secrets, and deploys
- ✅ **Standalone Executable** - No Python/Node.js/Wrangler installation required for end users
- ✅ **User-Friendly** - Simple double-click to run

## Files to Upload to GitHub

### Essential Files:
- `worker_bot_simple.py` - Main source code
- `WorkerBot.spec` - PyInstaller specification file
- `create_exe.bat` - Build script for Windows
- `requirements.txt` - Python dependencies
- `README.md` - This file
- `HOW_TO_USE.txt` - Simple user guide
- `.gitignore` - Git ignore file

### Do NOT Upload:
- `WorkerBot.exe` - Executable (too large, build it locally)
- `build/` directory - Build artifacts
- `dist/` directory - Build output
- `worker.js` - Downloaded automatically
- `proxy_ip.txt` - Downloaded automatically
- `foxcloud-*/` directories - Created during execution

## Building the Executable

### Prerequisites:
- Python 3.7 or higher
- pip

### Steps:

1. **Install dependencies:**
```bash
pip install -r requirements.txt
pip install pyinstaller
```

2. **Build the executable:**
```bash
create_exe.bat
```

Or manually:
```bash
pyinstaller --onefile --console --name WorkerBot --clean --noconfirm --hidden-import=requests --hidden-import=urllib3 --hidden-import=certifi --hidden-import=charset_normalizer --hidden-import=idna worker_bot_simple.py
```

3. **Find the executable:**
The executable will be in `dist/WorkerBot.exe`

## Usage for End Users

End users only need:
1. `WorkerBot.exe` (the executable)
2. `HOW_TO_USE.txt` (optional instructions)

**No installation required!** Just double-click and run.

See `HOW_TO_USE.txt` for detailed user instructions.

## How It Works

1. **OAuth Login** - Opens browser for Cloudflare authentication
2. **File Download** - Automatically downloads `worker.js` and `proxy_ip.txt` from GitHub
3. **Worker Creation** - Creates a new Cloudflare Worker with unique name
4. **Upload** - Uploads worker.js to Cloudflare
5. **Configuration** - Sets UUID (generated) and PROXY_IP (from downloaded file) as secrets
6. **Deployment** - Deploys the worker and creates subdomain
7. **Output** - Displays the subscription URL (`/sub` endpoint)

## Requirements

### For Building:
- Python 3.7+
- pip
- PyInstaller

### For Running (End Users):
- Windows (Windows 7 or later)
- Internet connection
- Cloudflare account (free account works)

## Project Structure

```
.
├── worker_bot_simple.py    # Main source code
├── WorkerBot.spec          # PyInstaller spec file
├── create_exe.bat          # Build script
├── requirements.txt        # Python dependencies
├── README.md              # This file
├── HOW_TO_USE.txt         # User guide
└── .gitignore             # Git ignore file
```

## Notes

- Each run creates a new worker with a unique name (format: `foxcloud-xxxxxxxx`)
- The worker.js file is downloaded from: https://github.com/code3-dev/foxcloud/releases/download/v1.0.0/worker.js
- The proxy IP list is downloaded from: https://raw.githubusercontent.com/code3-dev/code3-dev/main/proxy_ip
- Files are automatically downloaded if they don't exist locally
- OAuth uses PKCE (Proof Key for Code Exchange) for security

## License

[Your License Here]

## Contributing

[Your Contributing Guidelines Here]
