# KAVACH - Causal Safety Brain
## ET AI Hackathon 2026 Prototype

### What is this?
KAVACH is India's first neuro-symbolic industrial safety intelligence platform. It detects **compound risk conditions** that no single sensor can catch — exactly what was missing in the Visakhapatnam Steel Plant tragedy (Jan 2025).

### How to run in 2 minutes:

**Terminal 1 - Backend:**
```bash
cd backend
pip install -r requirements.txt
python app.py
```
Backend runs on http://localhost:8000

**Terminal 2 - Frontend:**
```bash
cd frontend
python -m http.server 3000
```
Then open http://localhost:3000 in Chrome

### What you'll see:
1. **Real-time compound risk scores** for 4 plant zones
2. **Causal Safety Graph** showing cause-effect relationships
3. **Geospatial Safety Twin** with live risk heatmap
4. **Permit DNA Analysis** detecting toxic combinations
5. **Safety Time Machine** for counterfactual simulations
6. **Auto-generated OISD-compliant incident reports** (PDF)

### Demo flow for judges:
1. Let it run for 30 seconds to see normal operation
2. Click "Sim: COB3 Confined+Gas" to trigger Visakhapatnam-like scenario
3. Watch risk score jump to CRITICAL in 5-10 seconds
4. Click the red zone card to see causal explanation
5. Check the Alerts panel for auto-generated critical alert
6. Check backend/reports/ folder for auto-generated PDF report

### Tech Stack:
- Python FastAPI (backend)
- Vanilla HTML/CSS/JS (frontend - no build step!)
- NetworkX (causal graph)
- ReportLab (PDF generation)
- 100% software - no hardware needed
