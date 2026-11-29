# Set up AutoCorp on another PC

Works on Windows, macOS and Linux. No packages to install: Python standard library only.

## 1. Install the tools (once)
- **Python 3.10 or newer**: https://www.python.org/downloads/ (Windows: tick "Add python.exe to PATH").
- **Git**: https://git-scm.com/downloads
- Optional, for the live LLM: **Ollama** (https://ollama.com/download), then:
  ```
  ollama pull qwen2.5:1.5b     # agent reasoning (about 1 GB)
  ollama pull qwen2.5:0.5b     # reader for unclear emails (about 400 MB)
  ```
  No internet on the demo PC? Copy the folder `C:\Users\<you>\.ollama\models` from a PC that has them.

## 2. Get the project
The repository is private (https://github.com/youssef-rnj/hackthon-0.6): only the youssef-rnj account can see, clone, pull, push or merge. Git asks you to sign in the first time, in the browser.
```
git clone https://github.com/youssef-rnj/hackthon-0.6.git
cd hackthon-0.6
```
No Git or no access? Copy the project folder (or a zip of it) instead. Keep the `models/` folder: it holds our
reader model and the cache of the LLM's decisions.

## 3. Check it works (about 10 seconds)
```
py run.py --ablation          # Windows (on macOS/Linux: python3 run.py --ablation)
```
Expected: with the Gateway 12,061.01 DT cash, net profit +1,750.66 DT, 10.84 DT lost, 37/39 scenarios; without it 8,465.70 DT,
net profit −1,663.88 DT, 4,306.84 DT lost, 21/39. Then run `py run_audit.py`: 7/7 checks must pass.
Without Ollama it still works: the LLM decisions already in `models/decision_cache.json` are replayed,
new ones fall back to the agents' rules.

## 4. Run the demo
```
py console.py                 # opens http://127.0.0.1:8800 (HQ, Board, Desk, Office, Dashboard)
py console.py --lan           # also prints a link for a phone on the same Wi-Fi
py try_email.py --email examples/ceo_fraud.txt --compare      # live test with any email
py run_security_tests.py --real-orders                         # the 20 security tests
```

## 5. Keep PCs in sync
```
git pull                      # get the latest version before working
git add -A
git commit -m "what you changed"
git push                      # send your changes
```
Only the owner's account can push, pull or merge: the repository is private and has no collaborators.

## Troubleshooting
- `py` not found: use `python` (Windows) or `python3` (macOS/Linux).
- Port 8800 busy: another console is running; close it or run `py console.py --port 8801`.
- Slow first run with Ollama: each new LLM decision takes a few seconds on a CPU; later runs use the cache.
