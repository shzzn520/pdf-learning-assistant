# PDF Intelligent Learning Assistant
Entering ***"http://8.148.72.215/"*** in the browser allows direct access and has been placed on the cloud server

WeChat Mini Program: Upload course materials, then the backend analyzes and calls AI to generate knowledge points, questions, explanations, review tasks, and Q&A.
Based on Flask + MySQL + PyMuPDF + OpenAI-compatible API (supports mocking), frontend Vue3 + uni-app + TypeScript + Wot Design Uni.

**Navigation:** [Project Structure] (#目录结构) · [Quick Start] (#快速开始) · [Features] (#功能mvp) · [Acceptance] (#验收) · [More Documents] (#更多文档)

## Environmental Requirements

- Python 3.11+
- Node.js 18+ and npm
- WeChat Developer Tools (required to run mini programs)

## Directory Structure

```
AGENTS.md / PRD.md / TechDesign.md / spec.md Project Manual (the sole source of demand for this project)
backend/Flask backend (api/services/models/schemas/tests/tools/sql)
frontend/src/uni-app frontend (api / stores / pages / styles / utils / types)
  ├─ pages/study-tools/ Learning Toolbox 7 pages (cards/charts/mock tests/tutoring/notes/focus/entry)
  └─ pages/social/ Friends and leaderboard (friend confirmation, points, leaderboard)
docs/API.md interface documentation (interface list, error codes, and business rules)
docs/DEPLOY.md Instructions for deploying and debugging real machines
docs/UI Manifest.md Visual Implementation Checklist and Self-Test Record
docs/On-site Defense Manual.md Defense Presentation Process, Scripts, and Quick Troubleshoot
docs/H5 Browser Experience.md Browser Version Experience Instructions (One-Click Start, Login Methods, Differences from Mini Programs)
Mini Program Project Archive.md Development Documentation (Cross-Session Continuation)
```

For interface lists and deployment details, see [API documentation] (docs/API.md) and [Deployment Guide] (docs/DEPLOY.md).

## Get Started Quickly
See [docs/DEPLOY.md](docs/DEPLOY.md). One-sentence version:

```sh
# Backend: SQLite + Mock AI, can run the entire chain without MySQL or Keys
cd backend
python -m pip install -r requirements.txt
python run_demo.py
```

Build the frontend on another terminal:

```sh
# Frontend: After building, import dist/build/mp-weixin using WeChat Developer Tools
cd frontend
npm install --legacy-peer-deps
npm run build:mp-weixin
```

The backend defaults to using local SQLite and Mock AI; For detailed real-machine debugging, AI services, MySQL, and production configurations, please refer to the deployment guide. Do not submit '.env', real keys, database files, or upload files.

After entering the mini program, first log in with "Test Login," then create a new course → Upload a text-based PDF (≤20MB) → Key Points → Question Creation → Answer → Wrong Questions → Review.

**Want to open directly in the browser (no need for WeChat Developer Tools)**: The project also provides H5 web version construction, with one command to launch the backend + web service:

```bash
python tools/start_h5.py
```

Then open **http://localhost:5173/** in your browser, enter your nickname "Defense Presentation→ and click "Test Login."
H5 shares the same backend and data with mini-programs, resulting in consistent presentation effects; The difference is that the H5 version does not have WeChat one-click login (only test login), nor can it call WeChat to subscribe to messages. See [docs/H5 Browser Experience.md] (docs/H5 Browser Experience.md).
